const fs=require('node:fs')
const read=path=>fs.readFileSync(__dirname+'/'+path,'utf8')
async function runDesk(core,worker,server){
 const assert=(v,msg)=>{if(!v)throw Error(msg)}
 const reject=async(fn)=>{try{await fn()}catch{return}throw Error('expected block')}
 const h='a'.repeat(64),id='WP-20250101-001',date='2025-01-01'
 const a={id,cover:'ok',sha256:h,review:{decision:'approved',assetSha:h,checks:{rights:true,quality:true,fit:true,copy:true}},drafts:['抖音','小红书','快手','微信视频号'].map(platform=>({platform,title:platform,body:'测试',tags:'#标签'}))}
 const b={date,brief:{date},assets:[a],privateOnly:true,ready:true}
 const runId='01234567-1234-4123-8123-123456789abc'
 const clone=x=>JSON.parse(JSON.stringify(x))
 let storage={},now=1000,wrong=false,saved,seen=[]
 const chrome={action:{onClicked:{}},storage:{local:{get:()=>clone(storage),set:v=>storage=clone(v)}},runtime:{},alarms:{}}
 const save=Function(server.replace('export async','async')+';return saveDeskReceipt')()
 const putOnce=async(owner,r)=>saved??=r
 const mockFetch=async(url,opts)=>{
  seen.push(url)
  if(opts.method==='POST'){
   assert(url.endsWith('/desk-receipts'),'unsafe POST')
   const ack=await save({owner:'test',day:date,id,body:JSON.parse(opts.body),mode:opts.headers['X-Desk-Mode'],putOnce})
   return {ok:true,json:()=>wrong?{...ack,runId:'wrong'}:ack}
  }
  return {ok:true,json:()=>clone(b),blob:()=>({})}
 }
 const js=core+worker.slice(worker.indexOf('async function read'),worker.indexOf('let tail='))
 const {handle,prepare,phase,inspect}=Function('chrome','crypto','Date','fetch',js+';verify=async()=>{};return {handle,prepare,phase,inspect}')(chrome,{randomUUID:()=>runId},{now:()=>now},mockFetch)
 const j={action:'add',date,id,hash:h,platform:'抖音',mode:'simulation',visibility:'self',copy:prepare(b,id,'抖音',h),due:2000}
 for(const delta of [{visibility:'public'},{mode:'live'},{platform:'其他'},{due:1},{copy:'changed'}])await reject(()=>handle({...j,...delta}))
 assert((await handle(j))[0].status==='waiting','queue')
 await reject(()=>handle(j))
 const list=()=>handle({action:'list'})
 now=1999
 assert((await list())[0].status==='waiting','early')
 now=2000
 a.review.decision='rejected'
 assert((await list())[0].status==='blocked','revoked')
 a.review.decision='approved'
 await handle({action:'remove',runId})
 const [done]=await handle({...j,due:null})
 assert(done.status==='simulated'&&!done.synced,'immediate')
 const sync=()=>handle({action:'sync',runId})
 wrong=true
 await reject(sync)
 assert(!(await list())[0].synced,'wrong ACK')
 wrong=false
 assert((await sync())[0].synced,'idempotent retry')
 await reject(sync)
 for(const delta of [{status:'confirmed'},{visibility:'public'},{hash:'b'.repeat(64)}])
  await reject(()=>save({owner:'test',day:date,id,body:{...saved,...delta},mode:'simulation',putOnce}))
 await handle({action:'remove',runId})
 await handle({...j,due:3000})
 now=5403001
 assert((await list())[0].status==='expired','late')
 await handle({action:'remove',runId})
 await handle({...j,due:5404000,platform:'小红书',copy:prepare(b,id,'小红书',h)})
 now=5404000
 assert((await list())[0].status==='simulated','red')
 assert(seen.every(url=>url.startsWith('https://song-ai-workbench.stellarchest64.chatgpt.site/api/cloud/')&&!url.includes('dispatch')),'unexpected destination')
 return 'queue and receipt checks passed'
}
runDesk(read('edge/core.js'),read('edge/worker.js'),read('site/receipt.mjs')).then(console.log).catch(e=>{console.error(e);process.exitCode=1})
