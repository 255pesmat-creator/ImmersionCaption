importScripts("service.js");
function setup(){
  return chrome.tabs.create({url:chrome.runtime.getURL("setup.html")});
}
chrome.action.onClicked.addListener(tab=>{
  if(!tab.url?.startsWith("https://www.youtube.com/"))setup();
});
chrome.runtime.onInstalled.addListener(info=>{
  if(info.reason==="install")setup();
});
chrome.runtime.onMessage.addListener((msg,sender)=>{
  if(msg.showSetup===true && sender.tab && sender.frameId===0 &&
     sender.url?.startsWith("https://www.youtube.com/"))setup();
});
