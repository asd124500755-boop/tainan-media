// TAINAN MEDIA V6.5.0 — Google Drive 憑證代理
// 請以資料夾擁有者 Google 帳號部署此 Web App。不可將 Google 憑證寫入網站。
const PROJECT = 'tainan-media';
const FIREBASE_KEY = 'AIzaSyA1Mf8eScxfapYR_jAkNiY2H5HIMd2SaCs';
const ROOT_ID = '1DU44pFtPyyzk34T6Vaa0glkvhAC8wWfB';
const ADMINS = {
  'o8YPI4OPXnYeGJTOy8Hb5WS0UAf2': '楊昆翰',
  'J3I1L6KUnAhBp32Q6BwgcVr8TWE2': '黃俊瑋',
  'pXmc7YwSJcPNLctxISl2VeCbb8f2': '黃翊軒',
  'B9IsQpfuNvWmWoFLgHMYkQkaMzE2': '崇光'
};
const MAX_BYTES = 5 * 1024 * 1024;
const DOCS = 'projects/' + PROJECT + '/databases/(default)/documents';
const REST = 'https://firestore.googleapis.com/v1/' + DOCS;
function response_(ok,message) {
  return ContentService.createTextOutput(JSON.stringify({
    service:'tm-receipt-650',project:PROJECT,ok:ok,message:message
  })).setMimeType(ContentService.MimeType.JSON);
}
function doGet() { return response_(true,'請在球隊經費管理上傳憑證'); }
function request_(url, method, body, token) {
  const options = {method:method, muteHttpExceptions:true, followRedirects:false};
  if (body !== null) { options.contentType = 'application/json'; options.payload = JSON.stringify(body); }
  if (token) options.headers = {Authorization:'Bearer '+token};
  const res=UrlFetchApp.fetch(url, options);
  let data={};try {data=JSON.parse(res.getContentText());}catch (_) {}
  return {status:res.getResponseCode(),data:data};
}
function signIn_(token) {
  if(typeof token!=='string'||token.length>10000||token.length<50)throw new Error('請重新登入球隊管理員');
  const res=request_('https://identitytoolkit.googleapis.com/v1/accounts:lookup?key='+encodeURIComponent(FIREBASE_KEY),'post',{idToken:token},null);
  const u=res.data.users && res.data.users[0];
  if(res.status!==200||!u||u.disabled||!Object.prototype.hasOwnProperty.call(ADMINS,u.localId))throw new Error('未授權或登入已過期，請重新登入');
  return u.localId;
}
function folder_(parent,name) {
  const it=parent.getFoldersByName(name);
  return it.hasNext()?it.next():parent.createFolder(name);
}
function s_(v){return {stringValue:String(v)}}
function validId_(v){return /^[A-Za-z0-9_-]{1,100}$/.test(v||'')}
function type_(bytes) {
  const b=bytes.slice(0,8).map(x=>x&255);
  if(b[0]===37&&b[1]===80&&b[2]===68&&b[3]===70&&b[4]===45)return ['application/pdf','pdf'];
  if(b[0]===255&&b[1]===216&&b[2]===255)return ['image/jpeg','jpg'];
  if(b[0]===137&&b[1]===80&&b[2]===78&&b[3]===71&&b[4]===13&&b[5]===10&&b[6]===26&&b[7]===10)return ['image/png','png'];
  throw new Error('僅接受真正的 PDF、JPG 或 PNG 檔案');
}
function doPost(e) {
  let lock=null, file=null, token='', attachmentId='', committed=false, attempted=false;
  try {
    if(!e||!e.postData||e.contentLength>8000000||e.postData.contents.length>8000000)throw new Error('檔案過大，單檔上限 5 MB');
    const p=JSON.parse(e.postData.contents);
    if(!p||!['check','upload'].includes(p.mode))throw new Error('請從官網操作');
    token=p.authToken||'';
    const uid=signIn_(token);
    if(p.mode==='check'){
      if(uid!=='o8YPI4OPXnYeGJTOy8Hb5WS0UAf2')throw new Error('僅限最高管理員測試設定');
      const root=DriveApp.getFolderById(ROOT_ID);
      if(!root.getName()||root.isTrashed())throw new Error('無法讀取憑證資料夾');
      return response_(true,'已讀取憑證資料夾');
    }
    const financeId=p.financeId||'';
    attachmentId=p.attachmentId||'';
    if(!validId_(financeId)||!validId_(attachmentId))throw new Error('憑證或經費編號不正確');
    // Retry checks and Drive creation share a lock. A repeated request reuses its ID.
    lock=LockService.getScriptLock();
    lock.waitLock(25000);
    const existing=request_(REST+'/teamFinanceAttachments/'+attachmentId,'get',null,token);
    if(existing.status===200) {
      const f=existing.data.fields||{};
      if(f.financeId?.stringValue!==financeId||f.createdBy?.stringValue!==uid)throw new Error('憑證編號衝突，請重新操作');
      return response_(true,'這筆附件已登錄，請回網站確認');
    }
    if(existing.status!==404)throw new Error('附件權限尚未開通，請確認 Firebase Rules');
    const fin=request_(REST+'/teamFinance/'+financeId,'get',null,token);
    if(fin.status!==200)throw new Error('找不到經費紀錄或沒有權限');
    const fields=fin.data.fields||{},date=fields.date?.stringValue||'',kind=fields.type?.stringValue||'',item=fields.item?.stringValue||'',amount=fields.amount?.integerValue||'';
    if(!/^\d{4}-\d{2}-\d{2}$/.test(date)||!['income','expense'].includes(kind)||!item)throw new Error('經費格式不正確');
    if(!p.entry||p.entry.date!==date||p.entry.type!==kind||p.entry.item!==item||String(p.entry.amount)!==amount)throw new Error('收支已更新，請重新核對');
    if(typeof p.fileData!=='string'||p.fileData.length>Math.ceil(MAX_BYTES/3)*4||!/^[A-Za-z0-9+/]+={0,2}$/.test(p.fileData))throw new Error('檔案內容不合法或超過 5 MB');
    const bytes=Utilities.base64Decode(p.fileData);
    if(!bytes.length||bytes.length>MAX_BYTES)throw new Error('單檔上限 5 MB');
    const [mime,ext]=type_(bytes);
    const clean=String(item).replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').slice(0,70);
    const name=date.replace(/-/g,'')+'_'+clean+'_'+amount+'_'+attachmentId.slice(0,8)+'.'+ext;
    const root=DriveApp.getFolderById(ROOT_ID);
    if(root.isTrashed())throw new Error('無法讀取憑證資料夾');
    const target=folder_(folder_(folder_(root,date.slice(0,4)+' 年度'),kind==='income'?'收入憑證':'支出憑證'),date.slice(5,7)+' 月');
    file=target.createFile(Utilities.newBlob(bytes,mime,name));
    const metadata={financeId:s_(financeId),fileId:s_(file.getId()),name:s_(name),mime:s_(mime),size:{integerValue:String(bytes.length)},createdBy:s_(uid)};
    attempted=true;
    const writes=[
      {update:{name:DOCS+'/teamFinanceAttachments/'+attachmentId,fields:metadata},updateTransforms:[{fieldPath:'createdAt',setToServerValue:'REQUEST_TIME'}],currentDocument:{exists:false}},
      {update:{name:DOCS+'/adminAudit/'+Utilities.getUuid(),fields:{uid:s_(uid),name:s_(ADMINS[uid]),action:s_('新增'),target:s_('經費憑證 / '+financeId+' / '+name)}},updateTransforms:[{fieldPath:'at',setToServerValue:'REQUEST_TIME'}],currentDocument:{exists:false}}
    ];
    const result=request_(REST+':commit','post',{writes:writes},token);
    if(result.status!==200)throw new Error('附件資料未確認儲存，請核對雲端後再試');
    committed=true;
    return response_(true,'上傳及附件登錄完成');
  } catch(err) {
    if(file&&!committed){
      // 已送出寫入時，只有確認文件不存在才移入垃圾桶；避免刪除可能已登錄的附件。
      try {
        const check=attempted?request_(REST+'/teamFinanceAttachments/'+attachmentId,'get',null,token):{status:404};
        if(check.status===404 || (check.status===200&&check.data.fields?.fileId?.stringValue!==file.getId()))file.setTrashed(true);
      } catch(_) {}
    }
    // 不在頁面、日誌或網址回傳 Firebase 憑證、原始檔案或外部錯誤內容。
    const allowed=['請從官網操作','僅限最高管理員測試設定','收支已更新，請重新核對','無法讀取憑證資料夾','請重新登入球隊管理員','未授權或登入已過期，請重新登入','檔案過大，單檔上限 5 MB','憑證或經費編號不正確','憑證編號衝突，請重新操作','附件權限尚未開通，請確認 Firebase Rules','找不到經費紀錄或沒有權限','經費格式不正確','檔案內容不合法或超過 5 MB','單檔上限 5 MB','僅接受真正的 PDF、JPG 或 PNG 檔案','附件資料未確認儲存，請核對雲端後再試'];
    return response_(false,allowed.includes(err.message)?err.message:'上傳未確認完成，請確認 Apps Script 授權、資料夾及 Firebase 狀態後再試');
   } finally {
    if(lock&&lock.hasLock())lock.releaseLock();
  }
}
