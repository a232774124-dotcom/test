chrome.action.onClicked.addListener(async tab=>{
 try{
 const u=new URL(tab.url)
 if(u.protocol!=='https:'||!u.hostname.endsWith('.chatgpt.site')||u.pathname!=='/cloud')throw Error()
 await chrome.action.setBadgeText({tabId:tab.id,text:''})
 await chrome.scripting.executeScript({target:{tabId:tab.id},files:['panel.js']})
 }catch{await chrome.action.setBadgeText({tabId:tab.id,text:'?'})
 await chrome.action.setTitle({tabId:tab.id,title:'请先打开私人工作台 /cloud 审核页并刷新'})}
})