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

const deskOrigin="https://song-ai-workbench.stellarchest64.chatgpt.site"
const centers={'抖音':'https://creator.douyin.com/','小红书':'https://creator.xiaohongshu.com/'}
function checkJob(j){
 if(j.visibility!=='self'||j.mode!=='simulation'||!Object.hasOwn(centers,j.platform))throw Error('只允许本人可见演练')
 if(!/^\d{4}-\d{2}-\d{2}$/.test(j.date)||!/^WP-\d{8}-00[123]$/.test(j.id)||!j.id.startsWith('WP-'+j.date.replaceAll('-','')+'-')||!/^([a-f0-9]{64})$/.test(j.hash)||!Number.isSafeInteger(j.due))throw Error('任务参数异常')
 return [j.id,j.platform,j.hash].join(':')
}
function phase(j,now){
 checkJob(j)
 if(j.status!=='waiting')return 'skip'
 if(now<j.due)return 'wait'
 return now-j.due>5400000?'expired':'run'
}
async function inspect(j,get,verify){
 checkJob(j)
 const path='/api/cloud/'+j.date
 const b=await (await get(path)).json()
 const copy=prepare(b,j.id,j.platform,j.hash)
 if(b.date!==j.date||copy!==j.copy)throw Error('审核文案已变化，请重新检查')
 const a=b.assets.find(x=>x.id===j.id)
 await verify(await (await get(path+'/'+j.id+'/image')).blob(),a,j.hash)
 const latest=await (await get(path)).json()
 if(prepare(latest,j.id,j.platform,j.hash)!==copy)throw Error('文案已变更')
 return 'simulated'
}
function receipt(j){
 checkJob(j)
 if(!['simulated','blocked','expired'].includes(j.status)||!Number.isSafeInteger(j.finished))throw Error('没有可回传的演练结果')
 return {runId:j.runId,id:j.id,date:j.date,platform:j.platform,hash:j.hash,visibility:'self',mode:'simulation',status:j.status,due:j.due,finished:j.finished}
}
