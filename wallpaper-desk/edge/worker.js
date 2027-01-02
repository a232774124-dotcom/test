importScripts('core.js')
chrome.action.onClicked.addListener(async tab=>{
 try{
 const u=new URL(tab.url)
 if(u.protocol!=='https:'||u.origin!==deskOrigin||u.pathname!=='/cloud')throw Error()
 await chrome.action.setBadgeText({tabId:tab.id,text:''})
 await chrome.scripting.executeScript({target:{tabId:tab.id},files:['panel.js']})
 }catch{await chrome.action.setBadgeText({tabId:tab.id,text:'?'})
 await chrome.action.setTitle({tabId:tab.id,title:'请先打开私人工作台 /cloud 审核页并刷新'})}
})
async function read(path){
 const r=await fetch(deskOrigin+path,{credentials:'include',cache:'no-store',redirect:'error'})
 if(!r.ok)throw Error('无法读取批次，请登录工作台 '+r.status)
 return r
}
async function verify(blob,a,expected){
 if(blob.size>20*1024*1024||blob.size!==a.bytes)throw Error('原图字节数不符')
 const bytes=await blob.arrayBuffer()
 if(new Uint8Array(bytes,0,8).join()!=='137,80,78,71,13,10,26,10')throw Error('不是 PNG 原图')
 const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('')
 const img=await createImageBitmap(blob)
 const valid=img.width===a.width&&img.height===a.height&&img.height>=1080&&Math.abs(img.width/img.height-9/16)<.015
 img.close();if(!valid)throw Error('图片尺寸不符')

 if(hash!==expected)throw Error('图片哈希变化')
}
const key='deskQueue'
async function loadQueue(){return (await chrome.storage.local.get(key))[key]||[]}
async function save(q){await chrome.storage.local.set({[key]:q})}
async function tick(){
 const q=await loadQueue()
 for(const j of q){
  const p=phase(j,Date.now())
  if(p==='skip'||p==='wait')continue
  if(p==='expired')j.status=p
  else try{
   j.status=await inspect(j,read,verify)
   if(Date.now()-j.due>5400000)j.status='expired'
  }catch(e){j.status='blocked';j.reason=e.message}
  j.finished=Date.now()
  delete j.copy
  await save(q)
 }
}
async function sync(j){
 const body=receipt(j)
 const res=await fetch(deskOrigin+'/api/cloud/'+j.date+'/'+j.id+'/desk-receipts',{
  method:'POST',credentials:'include',redirect:'error',headers:{'Content-Type':'application/json','X-Desk-Mode':'simulation'},body:JSON.stringify(body)
 })
 if(!res.ok)throw Error('回执未确认，服务返回 '+res.status)
 const ack=await res.json()
 if(ack.stored!==true||ack.runId!==j.runId||ack.mode!=='simulation'||ack.status!==j.status)throw Error('回执未确认')
 j.synced=true
}
async function handle(m){
 const q=await loadQueue()
 if(m.action==='add'){
  const j={id:m.id,date:m.date,platform:m.platform,hash:m.hash,copy:m.copy,due:m.due??Date.now(),
   mode:m.mode,visibility:m.visibility,status:'waiting',runId:crypto.randomUUID()}
  const k=checkJob(j)
  if(m.due!=null&&j.due<=Date.now())throw Error('请选择未来的北京时间')
  if(q.some(x=>checkJob(x)===k&&x.status==='waiting'))throw Error('已有待执行演练')
  if(q.length>=200)throw Error('请先清理历史演练')
  await inspect(j,read,verify)
  q.unshift(j)
  await save(q)
 }else if(m.action==='remove'){
  await save(q.filter(x=>x.runId!==m.runId))
 }else if(m.action==='sync'){
  const j=q.find(x=>x.runId===m.runId)
  if(!j||j.synced)throw Error('请刷新列表')
  await sync(j)
  await save(q)
 }else if(m.action!=='list')throw Error('未知操作')
 await tick()
 return (await loadQueue()).map(({copy,...rest})=>rest)
}
let tail=Promise.resolve()
function serial(fn){
 const next=tail.then(fn)
 tail=next.catch(()=>{})
 return next
}
chrome.runtime.onMessage.addListener((m,s,reply)=>{
 if(s.id!==chrome.runtime.id||!s.tab||s.frameId!==0||new URL(s.url).origin!==deskOrigin||new URL(s.url).pathname!=='/cloud')return
 serial(()=>handle(m)).then(jobs=>reply({jobs}),e=>reply({error:e.message}))
 return true
})
async function wake(){
 if(!await chrome.alarms.get(key))await chrome.alarms.create(key,{periodInMinutes:1})
 await serial(tick)
}
chrome.runtime.onInstalled.addListener(wake)
chrome.runtime.onStartup.addListener(wake)
chrome.alarms.onAlarm.addListener(a=>{if(a.name===key)serial(tick)})
