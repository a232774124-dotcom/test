const fs=require('node:fs')
const code=fs.readFileSync(__dirname+'/edge/panel.js','utf8')
const guard=code.slice(code.indexOf('function prepare('),code.indexOf('const live='))
const prepare=Function(guard+';return prepare')()
function run(prepare){
const h='a'.repeat(64),id='WP-20250101-001'
const a={id,cover:'ok',sha256:h,review:{decision:'approved',assetSha:h,checks:{rights:true,fit:true,quality:true,copy:true}},drafts:['抖音','小红书','快手','微信视频号'].map(platform=>({platform,title:platform,body:'测试',tags:'#标签'}))}
const b={date:'2025-01-01',brief:{date:'2025-01-01'},assets:[a],privateOnly:true,ready:true}
const changes=[x=>x.ready=false,x=>x.privateOnly=false,x=>x.brief.date='',x=>x.assets[0].review.decision='pending',x=>x.assets[0].review.decision='rejected',x=>x.assets[0].review.checks.copy=false,x=>x.assets[0].sha256='b'.repeat(64),x=>x.assets[0].review.assetSha='',x=>x.assets[0].drafts.pop(),x=>x.assets[0].cover=null,x=>x.assets.push(a),x=>x.assets[0].drafts[0].body=' ',x=>x.assets[0].drafts[3].platform='抖音']
for(let change of changes){
const x=JSON.parse(JSON.stringify(b));change(x)
let failed=false;try{prepare(x,id,'抖音',h)}catch{failed=true}if(!failed)throw Error(String(change))
}
for(let p of ['抖音','小红书'])if(prepare(b,id,p,h)!==p+'\n\n测试\n\n#标签\n\n#AI生成')throw Error(p)
return '13 blocks, 2 passes'
}
console.log(run(prepare))