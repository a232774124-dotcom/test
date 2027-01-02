// Mount only behind the existing Site owner authentication on
// POST /api/cloud/:date/:id/desk-receipts. Never call dispatch from this route.
// putOnce must atomically insert or return the original record by owner + runId.
export async function saveDeskReceipt({owner,day,id,body,mode,putOnce}){
 if(!owner||mode!=='simulation')throw Error('owner and simulation header required')
 const r=body
 if(!r||r.mode!=='simulation'||r.visibility!=='self'||r.date!==day||r.id!==id||
  !/^\d{4}-\d\d-\d\d$/.test(day)||!/^WP-\d{8}-00[123]$/.test(id)||
  !id.startsWith('WP-'+day.replaceAll('-','')+'-')||
  !['抖音','小红书'].includes(r.platform)||!['simulated','blocked','expired'].includes(r.status)||
  typeof r.hash!=='string'||!/^[a-f0-9]{64}$/.test(r.hash)||
  typeof r.runId!=='string'||!/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/.test(r.runId)||
  !Number.isSafeInteger(r.due)||!Number.isSafeInteger(r.finished)||r.finished<r.due||
  (r.status==='simulated'&&r.finished-r.due>5400000))throw Error('invalid simulation receipt')
 const record={runId:r.runId,date:day,id,platform:r.platform,hash:r.hash,mode:'simulation',
  visibility:'self',status:r.status,due:r.due,finished:r.finished}
 const saved=await putOnce(owner,record)
 if(!saved||Object.keys(record).some(k=>saved[k]!==record[k]))throw Error('receipt conflict')
 return {stored:true,runId:r.runId,mode:'simulation',status:r.status}
}
