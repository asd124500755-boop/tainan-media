"""Offline browser checks. Install Playwright for Python and run python tests/site_flow.py."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

# Never load Firebase, the production service worker or the upload endpoint.
SITE = (Path(__file__).resolve().parents[1] / 'index.html').read_text(encoding='utf-8')
HTML = SITE.split('<script type="module">')[0] + '</html>'
FIXTURE = """() => {
 window.cloudMode=true;
 window.tmAdminReady=window.attendanceReadable=window.attendanceWritable=()=>true;
 window.cloudLiveCommit=async()=>{};
 window.duesAPI={createMany:async()=>{}};
 const d=structuredClone(seed);
 d.games[0].us=4;d.games[0].them=10;d.attendance=[];d.totals=[];d.league=[];
 d.stats=d.players.slice(0,12).map((p,i)=>({gid:'1',pid:p.id,AB:3,H:i%4,PG:i<4?1:0,OUT:i<4?i+2:0,PSO:i<4?4-i:0,ER:i<4?i:0}));
 cloudReceive(d);
 window.messages=[];window.alert=s=>messages.push(s);window.confirm=()=>false;
}"""
ADMIN = """() => {
 cloudAdmin(true,true,'測試','測試');cloudDues([],'已同步雲端繳費');
 cloudFinance([{id:'past',type:'income',date:'2026-11-02',item:'過去帳目',amount:500}],'已同步雲端經費');
 cloudAttachments([],'已同步附件');
 cloudAttachmentConfig('https://script.google.com/macros/s/example/exec','已同步設定');
 window.attachmentAPI={token:async()=>'mock',confirm:async()=>false};
 window.writes=0;window.uploads=0;
 window.financeAPI={save:async(id,stamp,v)=>{
  writes++;
  window.echo=()=>cloudFinance([...financeRows,{id:'saved',...v}],'已同步雲端經費');
  return 'saved';
 }};
 window.fetch=async(url,options)=>{
  if(options.body){
   const q=JSON.parse(options.body);uploads++;
   cloudAttachments([{id:q.attachmentId,financeId:q.financeId,name:'receipt.pdf',size:12}],'已同步附件');
  }
  return new Response(JSON.stringify({ok:true,service:'tm-receipt-650',project:'tainan-media'}))
 };
}"""


def check_schedule(p):
    run = p.evaluate
    run(FIXTURE)
    # The league entry has reversed teams, no time and a doubleheader index.
    run("""tmToday=()=> '2026-12-19';
        D.games[1].us=2;D.games[1].them=17;
        D.games[1].replayIds=['abcdefghijk'];
        D.league=[{id:'existing',slot:2,season,date:'2026-12-14',a:'效果',b:'世茂',x:2,y:1}];
        window.beforeSchedule=JSON.stringify(D);go('賽程')""")
    assert p.locator('.tmCalItem').count() == 12
    assert '01/04' in p.locator('.tmCalNext').inner_text()
    assert p.locator('.tmCalRest').inner_text().split()[1:] == ['12/21','01/11','02/15','03/15']
    assert '媒體聯隊2:17效果' in ''.join(p.locator('.tmCalDuel').nth(1).inner_text().split())
    p.locator('.tmCalNext').click()
    assert run("document.activeElement.id==='tmCalDay-2027-01-04'")
    p.locator('#tmAllGames').click()
    assert p.url.endswith('?view=league-schedule')
    assert p.locator('.tmCalItem').count() == 30 and p.locator('.tmCalDay').count() == 10
    assert not p.get_by_text('編輯比分', exact=True).count()
    assert '輪空' in p.locator('.tmCalNext').inner_text()
    assert p.locator('.tmCalItem.our .tmCalAction').count() == 1
    assert run("tmLgData().matches.length===3 && JSON.stringify(D)===beforeSchedule")
    assert run("tmScheduleRows().slice(0,3).map(m=>[m.x,m.y])") == [[4,10],[1,2],[17,2]]
    draw = run("""() => [...document.querySelectorAll('.tmCalDay')].map(day=>{
        const id=t=>['','聖晟','阿姆姆','媒體聯隊','世茂','效果'].indexOf(t);
        const games=[...day.querySelectorAll('.tmCalDuel')].map(d=>[...d.querySelectorAll('span')].map(s=>id(s.textContent)).join(''));
        const byes=day.querySelector('.tmCalBar span').textContent.slice(2).trim().split('、').map(id).join('');
        return [day.querySelector('time').dateTime,...games,byes].join(' ')
    })""")
    assert draw == [
        '2026-12-14 34 45 53 12', '2026-12-21 12 25 51 34', '2027-01-04 23 34 42 15',
        '2027-01-11 14 45 51 23', '2027-01-25 12 23 31 45', '2027-02-15 24 45 52 13',
        '2027-02-22 13 34 41 25', '2027-03-08 23 35 52 14', '2027-03-15 12 24 41 35',
        '2027-03-29 13 35 51 24'
    ]
    assert p.locator('.tmCalTime strong').all_text_contents() == ['19:10','20:00','20:50']*10
    assert run('document.documentElement.scrollWidth<=innerWidth')
    for team in run('teams'):
        p.locator('#tmCalTeam').select_option(team)
        assert p.locator('.tmCalItem').count() == 12 and p.locator('.tmCalDay').count() == 6
    p.locator('#tmCalMonth').select_option('2026-12')
    assert p.locator('.tmCalItem').count() == 4
    p.locator('.tmCalItem.our button.tmCalMatch').first.click()
    p.get_by_text('返回賽程', exact=True).click()
    assert p.locator('#tmCalTeam').input_value() == '效果'
    assert p.locator('#tmCalMonth').input_value() == '2026-12'
    assert '聖晟、阿姆姆' in p.locator('.tmCalBar').first.inner_text()
    p.locator('#tmOurGames').click()
    assert p.url.endswith('?view=schedule') and p.locator('.tmCalItem').count() == 12
    run(ADMIN)
    p.locator('#tmAllGames').click()
    p.get_by_text('編輯比分', exact=True).click()
    assert run("tmLgDraft.original.id==='existing'&&tmLgDraft.values.x===2")
    p.get_by_text('返回賽程', exact=True).click()
    assert not p.get_by_text('登錄比分', exact=True).count()
    run("tmToday=()=> '2026-12-22';render()")
    p.get_by_text('登錄比分', exact=True).first.click()
    assert run("['a','b','date','time','slot'].map(k=>$('tmLeagueEntry').elements[k].value)") == [
        '聖晟','阿姆姆','2026-12-21','19:10','1']
    p.locator('#tmLeagueEntry [name=x]').fill('0')
    p.locator('#tmLeagueEntry [name=y]').fill('2')
    p.get_by_text('儲存賽果', exact=True).click()
    p.locator('#tmAllGames').wait_for()
    assert run("tmLgData().matches.length===4 && tmScheduleRows().length===30")
    assert '聖晟0:2阿姆姆' in ''.join(p.locator('.tmCalDuel').nth(3).inner_text().split())
    run("season='其他賽季';render()")
    assert not p.locator('.tmCalItem, .tmCalRules').count()


def exercise(p):
    run = p.evaluate
    run(FIXTURE)
    run("go('經費管理')")
    assert not p.locator('#tmFinanceEdit').count()
    assert p.locator('#tmRankRows tr').count() == 5
    p.locator('#tmRankToggle').click()
    assert p.locator('#tmRankRows tr').count() == 12
    p.locator('#tmPitchChoice').select_option('PSO')
    assert run("tmPitchRows()[0].a.PSO===4")
    p.locator('#tmPitchChoice').select_option('ERA')
    assert run("tmPitchRows()[0].a.ERA===0")
    run("go('球員點將錄')")
    p.locator('#tmPlayerQuery').fill('#17')
    assert p.locator('#tmRosterList .player:visible').count() == 1
    p.locator('#tmRosterList .player:visible').click()
    p.get_by_text('返回點將錄', exact=True).click()
    assert p.locator('#tmPlayerQuery').input_value() == '#17'
    p.locator('#tmClearRoster').click()
    assert p.locator('#tmRosterList .player:visible').count() == run('D.players.length')
    run(ADMIN)
    run("go('管理員');statForm('1',D.players[0].id)")
    ab = p.locator('.tmStatForm [name=AB]')
    ab.fill('8')
    run("cloudReceive(structuredClone(D));go('首頁')")
    assert ab.input_value() == '8'
    run("const change=structuredClone(D);change.stats[0].AB=6;cloudReceive(change)")
    assert ab.input_value() == '8'
    assert p.locator('#tmEditorChanged').is_visible()
    run("document.querySelector('.tmStatForm').requestSubmit()")
    assert run('D.stats[0].AB') == 6
    run("window.confirm=()=>true;go('管理員');editPlayer(D.players[0].id)")
    p.locator('.tmForm [name=name]').fill('測試中')
    run("cloudReceive(structuredClone(D))")
    assert p.locator('.tmForm [name=name]').input_value() == '測試中'
    run("go('出勤管理')")
    check = p.locator('#attendanceForm [name=present]').first
    check.check()
    run("cloudReceive(structuredClone(D));cloudAttendanceStatus('同步',0)")
    assert check.is_checked()
    run("go('管理員');batchEdit('1');window.confirm=()=>false")
    run("draftLines={firstBat:true,us:['5','0','0','0','0','0','0'],them:['4','0','0','0','1','5','0']};batchSave(true)")
    assert run("D.games.find(g=>g.id==='1').us===4")
    run("window.confirm=()=>true;batchSave(true)")
    p.wait_for_function("() => !liveBusy && D.games.find(g=>g.id==='1').us===5")
    run("editGame('1')")
    p.locator('.tmForm [name=us]').fill('8')
    run("document.querySelector('.tmForm').requestSubmit()")
    assert run("D.games.find(g=>g.id==='1').us===5 && messages.at(-1).includes('逐局')")
    run("go('即時賽事');liveId='3';const a=liveRequiredPositions.map((pos,i)=>({pid:D.players[i].id,pos}));D.games.find(g=>g.id===liveId).live={active:a,start:a,events:[],next:0,firstBat:false,step:0,inning:1,half:'field',outs:0,us:0,them:0,halfStart:0,defense:{},halfScores:{},bases:['','','']};render()")
    p.locator('.liveButtons').get_by_text('三振', exact=True).click()
    run("$('tmPitchForm').requestSubmit()")
    p.wait_for_function("() => !liveBusy && tmLive().outs===1")
    assert run("tmLive().defense[tmPitcher(tmLive())].PSO===1")
    run("go('球員繳費管理');tmFeeStart()")
    assert run("tmFeeDraft.expected==='1500' && tmFeeDraft.paid==='0'")
    run("go('經費管理');financePeriod='2026-11';render()")
    p.locator('#tmFinanceEdit [name=date]').fill('2026-12-18')
    p.locator('#tmFinanceEdit [name=amount]').fill('987')
    item = p.locator('#tmFinanceEdit [name=item]')
    item.fill('延遲同步測試')
    run("cloudAttachments([],'已同步附件')")
    assert item.input_value() == '延遲同步測試' and run("document.activeElement.name==='item'")
    p.locator('input[type=file][multiple]').set_input_files({
        'name':'receipt.pdf', 'mimeType':'application/pdf', 'buffer':b'%PDF-1.5'
    })
    run("const form=$('tmFinanceEdit');financeSave(form);financeSave(form)")
    p.wait_for_function("() => typeof financeWaiter==='function'")
    assert run('writes===1 && uploads===0')
    run('window.echo()')
    p.get_by_text('已連結附件（1）', exact=True).wait_for()
    p.wait_for_function("() => !receiptBusy && !financeBusy")
    assert run("uploads===1&&writes===1&&financePeriod==='2026-12'&&!receiptQueue.length")
    p.get_by_text('查看這筆明細', exact=True).click()
    assert '延遲同步測試' in p.locator('.tmLocated').inner_text()
    run("cloudFinance([],'等待雲端同步')")
    assert run("[...document.querySelectorAll('.metric b')].every(n=>n.textContent==='—')")
    run("go('年度經費報表')")
    assert not p.locator('.metric').count()
    run("go('經費管理');cloudAdmin(false)")
    assert not p.locator('#tmFinanceEdit, #attachmentCard').count()


if __name__ == '__main__':
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH'))
        for width in [390, 1280]:
            errors = []
            page = browser.new_page(viewport={'width':width, 'height':844}, is_mobile=width<640,
                                    has_touch=width<640, service_workers='block')
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_default_timeout(3800)
            page.route('**/*', lambda req: req.fulfill(body=HTML, content_type='text/html; charset=utf-8')
                       if req.request.url=='http://localhost:8844/' else req.abort())
            page.goto('http://localhost:8844/')
            exercise(page)
            check_schedule(page)
            assert not errors, errors
            print('PASS', width)
            page.close()
        browser.close()
