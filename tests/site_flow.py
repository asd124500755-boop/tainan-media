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
            assert not errors, errors
            print('PASS', width)
            page.close()
        browser.close()
