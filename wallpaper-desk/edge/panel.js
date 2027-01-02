(()=>{
'use strict'
function prepare(batch,id,platform,hash){
if(!/^WP-\d{8}-00[123]$/.test(id)||batch.assets?.filter(x=>x.id===id).length!==1)throw Error('素材编号不匹配')
const a=batch.assets?.find(x=>x.id===id),r=a?.review
if(!/^\d{4}-\d{2}-\d{2}$/.test(batch.date)||batch.brief?.date!==batch.date||batch.privateOnly!==true||batch.ready!==true||!id.startsWith('WP-'+batch.date.replaceAll('-','')+'-')||!a?.cover)throw Error('批次尚未就绪或日期不符')
if(!['抖音','小红书'].includes(platform)||r?.decision!=='approved'||!['rights','quality','fit','copy'].every(k=>r.checks?.[k]===true))throw Error('请在云端完成四项检查并通过审核')
if(!/^[a-f0-9]{64}$/.test(hash)||r.assetSha!==hash||a.sha256!==hash)throw Error('审核版本或原图校验不一致')
if(!Array.isArray(a.drafts)||a.drafts.length!==4||!['抖音','快手','小红书','微信视频号'].every(p=>a.drafts.filter(x=>x.platform===p).length===1))throw Error('四平台文案不齐')
const drafts=a.drafts.filter(x=>x.platform===platform)
if(drafts.length!==1||!['title','body','tags'].every(k=>drafts[0][k]?.trim()))throw Error('平台文案缺失或重复')
const d=drafts[0]
return [d.title,d.body,d.tags, /AI生成|AI原创生成/.test(d.body+d.tags)?'':'#AI生成'].filter(Boolean).join('\n\n')
}
const live=location.protocol==='https:'
if(live&&(location.origin!=="https://song-ai-workbench.stellarchest64.chatgpt.site"||location.pathname!=='/cloud'))return
const host=document.createElement('div')
if(live){
 const old=document.getElementById('wp-local-panel-v01')
 if(old){old.remove();return}
 host.id='wp-local-panel-v01'
 host.style.cssText='position:fixed;right:8px;top:8px;width:min(460px,96vw);max-height:96vh;overflow:auto;z-index:2147483647;box-shadow:0 10px 60px #1235;border-radius:18px;background:white'
}
document.body.append(host)
const root=host.attachShadow({mode:'closed'})
root.innerHTML="<style>*{box-sizing:border-box} [hidden]{display:none!important}main{max-width:580px;margin:auto;padding:24px;background:#fff;border-radius:18px;color:#182f35;font:16px/1.55 system-ui,\"Microsoft YaHei\",sans-serif}header,.actions,.preview{display:flex;gap:12px;align-items:center;justify-content:space-between}header{color:#18655b;font-weight:650}h1{font-size:27px;margin:14px 0 6px}p{margin:6px 0 16px;color:#526368}button,input,textarea,select{font:inherit;color:inherit;border:1px solid #c8d6d4;border-radius:9px;padding:10px;background:white}textarea,input,select{width:100%;display:block;margin:6px 0 14px}textarea{height:96px;resize:vertical}button,a{cursor:pointer}button:hover{background:#e6f2ef}.primary{background:#126454;color:white;width:100%;border:none;padding:13px}.primary:hover{background:#084a40}#status{background:#edf4f2;padding:12px;border-radius:8px;margin:12px 0;overflow-wrap:anywhere}#reload{margin-bottom:12px}img{width:105px;border-radius:10px}#out{height:186px;margin:0;min-width:0}.actions{margin-top:12px}a{color:#116459;font-weight:600;text-decoration:underline}footer{border-top:1px solid #dae3e2;margin-top:20px;padding-top:16px;font-size:14px}</style><main><header><span>壁纸发布助手</span><button id=\"close\" hidden>关闭</button></header>\n<h1>准备私密图文</h1><p id=\"hint\">从工作台打开当天的批次数据，粘贴完整 JSON，再选择下载的原图。所有校验都在本机进行。</p>\n<section id=\"manual\"><label>批次 JSON<textarea id=\"batch\" spellcheck=\"false\" placeholder=\"粘贴完整批次数据\"></textarea></label><label>编号原图<input id=\"photo\" type=\"file\" accept=\"image/png\"></label></section>\n<section id=\"online\" hidden><label>云端作品<select id=\"asset\"></select></label><button id=\"reload\">刷新批次</button></section>\n<label>目标平台<select id=\"platform\"><option>抖音</option><option>小红书</option></select></label>\n<button id=\"check\" class=\"primary\">检查审核记录与原图</button>\n<p id=\"status\" role=\"status\">等待校验</p>\n<section id=\"result\" hidden><div class=\"preview\"><img id=\"preview\" alt=\"已校验原图预览\"><textarea readonly id=\"out\" aria-label=\"标题和正文\"></textarea></div>\n<div class=\"actions\"><button id=\"copy\">复制文案</button><a id=\"save\" download>保存原图</a></div></section>\n<footer><strong>最后一步由你确认</strong><p>在官方页面登录，检查账号、图文及 AI 标识，选择“仅自己可见”。找不到该选项请停止。助手不会自动上传或发布。</p>\n<a href=\"https://creator.douyin.com/\" target=\"_blank\" rel=\"noopener noreferrer\">抖音创作者中心 ↗</a>　<a href=\"https://creator.xiaohongshu.com/\" target=\"_blank\" rel=\"noopener noreferrer\">小红书创作服务平台 ↗</a></footer></main>"
const el=id=>root.getElementById(id)
let rev=0,url='',date='',snap=''
let verified=null
function reset(){
 verified=null
 if(el('now'))el('now').disabled=el('later').disabled=true
 rev++; el('result').hidden=true;el('out').value='';el('status').textContent='等待校验'
 if(url) URL.revokeObjectURL(url)
 url='';el('save').removeAttribute('href');el('preview').removeAttribute('src')
}
root.addEventListener('input',e=>{if(e.target.id!=='time')reset()})
function day(){
 const value=new URL(location.href).searchParams.get('date')||document.querySelector('input[type=date]')?.value
 if(!/^\d{4}-\d{2}-\d{2}$/.test(value))throw Error('请打开带有日期的审核链接，例如 /cloud?date=YYYY-MM-DD')
 return value
}
async function get(path){
 const res=await fetch(path,{method:'GET',credentials:'same-origin',redirect:'error',cache:'no-store'})
 if(!res.ok)throw Error('读取失败 '+res.status+'，请重新登录工作台')
 return res
}
async function batch(){
 const b=await (await get('/api/cloud/'+date)).json()
 if(b.date!==date||!Array.isArray(b.assets))throw Error('云端日期或数据格式不符')
 return b
}
function error(e){el('status').textContent=e instanceof SyntaxError?'请检查批次 JSON 或重新登录工作台':e.message}
async function reload(){
 reset();const n=rev
 el('asset').replaceChildren()
 try{
 date=day();const b=await batch();if(n!==rev)return
 for(const a of b.assets)el('asset').add(new Option(a.name+' · '+a.id.slice(-3)+' · '+({approved:'已通过',pending:'待审核',rejected:'已退回'}[a.review?.decision]||'未知'),a.id))
 el('status').textContent=date+' · '+b.assets.length+' 张原图，已通过 '+b.assets.filter(a=>a.review?.decision==='approved').length+' 张'
 }catch(e){if(n===rev)error(e)}
}
if(live){
 el('manual').hidden=true
 root.querySelector('footer').before(document.createElement('section'))
 root.querySelector('footer').previousElementSibling.innerHTML="<section id=\"desk\"><strong>账号与授权</strong><div class=\"actions\"><button id=\"dy\">登录抖音 ↗</button><button id=\"red\">登录小红书 ↗</button></div><p>请在官方页面扫码。助手不读取登录信息。抖音发布授权未核实，小红书需人工确认。</p><strong>仅自己可见 · 演练</strong><p>审核通过并校验原图后可用。不会上传或发布。</p><button id=\"now\" class=\"primary\" disabled>立即模拟发布</button><label>北京时间<input type=\"datetime-local\" id=\"time\"></label><button id=\"later\" disabled>定时模拟发布</button> <button id=\"refresh\">刷新记录</button><p id=\"message\" role=\"status\"></p><div id=\"jobs\"></div></section>"
 el('dy').onclick=()=>window.open('https://creator.douyin.com/','_blank','noopener,noreferrer')
 el('red').onclick=()=>window.open('https://creator.xiaohongshu.com/','_blank','noopener,noreferrer')
 const label={waiting:'等待演练',simulated:'演练通过，未发布',blocked:'已拦截',expired:'错过时间，已跳过'}
 async function request(action,params={}){
  const msg=el('message')
  try{
   msg.textContent='正在检查…'
   const r=await chrome.runtime.sendMessage({...params,action})
   if(!r||r.error)throw Error(r?.error||'请刷新工作台')
   msg.textContent='本机记录 '+r.jobs.length+' 条 · 未向平台发送作品'
   el('jobs').replaceChildren()
   for(const j of r.jobs){
    const row=document.createElement('article')
    const info=document.createElement('p')
    info.textContent=[j.id,j.platform,new Date(j.due).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai'}),label[j.status],j.reason,j.synced?'演练回执已同步':''].filter(Boolean).join(' · ')
    row.append(info)
    function button(title,act){
     const b=document.createElement('button')
     b.textContent=title
     b.onclick=()=>{if(confirm(title+'？仅处理本条演练记录。'))request(act,{runId:j.runId})}
     row.append(b)
    }
    if(j.status!=='waiting'&&!j.synced)button('同步演练回执到私人站点','sync')
    button(j.status==='waiting'?'取消演练':'移除本机记录','remove')
    el('jobs').append(row)
   }
  }catch(e){msg.textContent=e.message}
 }
 function enqueue(due){
  if(!verified||day()!==verified.date||verified.id!==el('asset').value||verified.platform!==el('platform').value){
   el('message').textContent='请重新校验';return
  }
  request('add',{...verified,due})
 }
 el('now').onclick=()=>enqueue(null)
 el('later').onclick=()=>{
  const due=Date.parse(el('time').value+'+08:00')
  if(!Number.isFinite(due)||due<=Date.now()){el('message').textContent='请选择未来的北京时间';return}
  enqueue(due)
 }
 el('refresh').onclick=()=>request('list')
 request('list');el('online').hidden=false;el('close').hidden=false
 el('hint').textContent='演练模式。选择已通过的作品，检查后可保存原图、复制平台文案。'
 el('close').onclick=()=>{reset();host.remove()}
 el('reload').onclick=reload;reload()
}
el('check').onclick=async()=>{
 reset();const n=rev
 try{
 const p=el('platform').value,f=el('photo').files[0]
 if(live&&day()!==date)throw Error('日期已切换，请刷新批次')
 if(!live&&(!f||!/^WP-\d{8}-00[123]\.png$/.test(f.name)))throw Error('请选择正式编号 PNG 原图')
 const b=live?await batch():JSON.parse(el('batch').value)
 const id=live?el('asset').value:f.name.slice(0,-4)
 const a=b.assets?.find(x=>x.id===id)
 prepare(b,id,p,a?.sha256)
 const blob=live?await (await get('/api/cloud/'+date+'/'+id+'/image')).blob():f
 if(blob.size>20*1024*1024||blob.size!==a.bytes)throw Error('原图字节数不符')
 const bytes=await blob.arrayBuffer()
 if(new Uint8Array(bytes,0,8).join()!=='137,80,78,71,13,10,26,10')throw Error('不是 PNG 原图')
 const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('')
 const img=await createImageBitmap(blob)
 const valid=img.width===a.width&&img.height===a.height&&img.height>=1080&&Math.abs(img.width/img.height-9/16)<.015
 img.close();if(!valid)throw Error('图片尺寸不符')
 const now=live?await batch():b
 const copy=prepare(now,id,p,hash)
 if(n!==rev||!host.isConnected)return
 verified={hash,copy,platform:p,date,id,visibility:'self',mode:'simulation'}
 if(live)el('now').disabled=el('later').disabled=false
 snap=copy;url=URL.createObjectURL(blob)
 el('save').href=url;el('save').download=id+'.png';el('preview').src=url
 el('out').value=copy;el('result').hidden=false
 el('status').textContent=id+' · '+p+' · '+a.width+'×'+a.height+' · '+(live?'云端审核通过':'离线快照通过，请再核对最新审核状态')
 }catch(e){if(n===rev)error(e)}
}
el('copy').onclick=async()=>{
 if(!url||el('result').hidden)return
 try{await navigator.clipboard.writeText(snap);el('status').textContent='已复制文案，未上传或发布'}
 catch{el('out').select();el('status').textContent='请按 Ctrl+C 复制'}
}
})()