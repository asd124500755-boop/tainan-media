// Offline test: node --test tests/finance-drive-upload.test.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const load=file=>fs.readFileSync(path.join(__dirname,'..',file),'utf8');
const code=load('finance-drive-upload.gs'), site=load('index.html');
const entry={date:'2026-12-19',type:'expense',item:'測試/收據',amount:900};
function fixture(){
 const files=[],links=new Map(),posts=[];
 const state={fail:false,locked:false,files,links,posts};
 const folder=names=>({
  getName:()=>names.join('/'),isTrashed:()=>false,
  getFoldersByName:()=>({hasNext:()=>false}),
  createFolder:name=>folder([...names,name]),
  createFile:blob=>{
   const id=String(files.length+1),f={id,blob,names,trashed:false};files.push(f);
   return {getId:()=>id,setTrashed:v=>f.trashed=v};
  }
 });
 const ctx=vm.createContext({
  ContentService:{MimeType:{JSON:'json'},createTextOutput:s=>({setMimeType:()=>JSON.parse(s)})},
  DriveApp:{getFolderById:()=>folder(['root'])},
  LockService:{getScriptLock:()=>({waitLock:()=>state.locked=true,hasLock:()=>state.locked,releaseLock:()=>state.locked=false})},
  Utilities:{getUuid:()=>'audit',base64Decode:s=>Array.from(Buffer.from(s,'base64')),newBlob:(bytes,type,name)=>({bytes,type,name})}
 });
 vm.runInContext(code,ctx);
 const ids=vm.runInContext('Object.keys(ADMINS)',ctx);
 state.uid=ids[0];state.ids=ids;
 ctx.request_=(url,method,body)=>{
  if(url.includes('accounts:lookup'))return {status:200,data:{users:[{localId:state.uid}]}};
  if(url.endsWith(':commit')){
   posts.push(body.writes);
   if(state.fail)return {status:403};
   const doc=body.writes[0].update;
   links.set(doc.name.split('/').pop(),doc.fields);
   return {status:200};
  }
  if(url.includes('/teamFinanceAttachments/')){
   const fields=links.get(url.split('/').pop());
   return fields?{status:200,data:{fields}}:{status:404};
  }
  if(url.endsWith('/teamFinance/row'))return {status:200,data:{fields:{
   date:ctx.s_(entry.date),type:ctx.s_(entry.type),item:ctx.s_(entry.item),amount:{integerValue:String(entry.amount)}
  }}};
  return {status:404};
 };
 state.send=(args={})=>{
  const contents=JSON.stringify({mode:'upload',authToken:'x'.repeat(64),financeId:'row',attachmentId:'test_1',fileData:Buffer.from('%PDF-1.5').toString('base64'),entry,...args});
  const r=ctx.doPost({postData:{contents},contentLength:contents.length});
  assert.equal(state.locked,false);
  return r;
 };
 return state;
}
test('auth, check without a file, read-only user and invalid targets',()=>{
 const s=fixture();
 assert.equal(s.send({mode:'check'}).ok,true);
 s.uid=s.ids[1];assert.equal(s.send({mode:'check'}).ok,false);
 assert.equal(s.send({financeId:'missing'}).ok,false);
 assert.equal(s.send({entry:{...entry,amount:2}}).ok,false);
 assert.equal(s.send({fileData:'YWJj'}).ok,false);
 assert.equal(s.send({fileData:'A'.repeat(7000000)}).ok,false);
 s.uid='not-an-admin';assert.equal(s.send().ok,false);
 assert.equal(s.files.length,0);
});
test('one Drive file per retry ID, receipt and audit committed together, no ledger writes',()=>{
 const s=fixture();s.uid=s.ids[1];
 assert.ok(s.send().ok);assert.ok(s.send().ok);
 assert.equal(s.files.length,1);assert.equal(s.posts.length,1);
 assert.deepEqual(s.files[0].names,['root','2026 年度','支出憑證','12 月']);
 assert.match(s.files[0].blob.name,/^20261219_測試_收據_900_test_1.pdf$/);
 const [metadata,audit]=s.posts[0];
 assert.equal(s.posts[0].length,2);
 assert.match(metadata.update.name,/\/teamFinanceAttachments\/test_1$/);
 assert.match(audit.update.name,/\/adminAudit\//);
 assert.equal(metadata.currentDocument.exists,false);
 assert.equal(metadata.update.fields.financeId.stringValue,'row');
 assert.equal(audit.update.fields.uid.stringValue,s.uid);
 assert.equal(JSON.stringify(s.posts).includes('fileData'),false);
 s.uid=s.ids[2];assert.equal(s.send().ok,false);
});
test('failed commit does not leave an indexed attachment, retry succeeds',()=>{
 const s=fixture();s.fail=true;
 assert.equal(s.send().ok,false);
 assert.ok(s.files[0].trashed);assert.equal(s.links.size,0);
 s.fail=false;assert.ok(s.send().ok);assert.equal(s.files[1].trashed,false);
});
test('image formats and income folder',()=>{
 const s=fixture();
 entry.type='income';
 for(const [mime,bytes] of [['image/jpeg',[255,216,255]],['image/png',[137,80,78,71,13,10,26,10]]]){
  assert.ok(s.send({fileData:Buffer.from(bytes).toString('base64'),attachmentId:'img'+s.files.length}).ok);
  const file=s.files.at(-1);
  assert.equal(file.blob.type,mime);assert.equal(file.names[2],'收入憑證');
 }
 entry.type='expense';
});
test('embedded rules and server reference the same admins and the team folder',()=>{
 const s=fixture(),rules=JSON.parse(site.match(/^const fullRules413=(.*);$/m)[1]);
 for(const uid of s.ids)assert.ok(rules.includes(uid));
 assert.ok(site.includes('drive/folders/'+code.match(/const ROOT_ID = '([^']+)'/)[1]));
 const segment=rules.slice(rules.indexOf('    // V6.5.0 憑證管理設定'),rules.lastIndexOf('\n  }'));
 assert.equal((segment.match(/\.matches\('\^[^']+\$'\)/g)||[]).length,3);
 assert.equal((segment.match(/allow read: if isAdmin\(\);/g)||[]).length,2);
 assert.ok(!segment.includes('allow read: if true'));
});
