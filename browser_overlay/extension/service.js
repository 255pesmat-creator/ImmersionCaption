chrome.action.onClicked.addListener(tab=>{
  if(tab.url?.startsWith('https://www.youtube.com/'))chrome.tabs.sendMessage(tab.id,{toggle:true}).catch(()=>{});
});
chrome.commands.onCommand.addListener(command=>{
  if(command==='saved-library')chrome.runtime.openOptionsPage();
});
chrome.runtime.onMessage.addListener((msg,sender,reply)=>{
  if(msg.openLibrary&&sender.tab&&sender.frameId===0){
    chrome.runtime.openOptionsPage();
    return;
  }
  if(!sender.tab||sender.frameId!==0||!msg.tracks)return;
  chrome.scripting.executeScript({
    target:{tabId:sender.tab.id},world:'MAIN',args:[msg.tracks],
    func:id=>{
      const p=document.getElementById('movie_player');
      if(p?.getVideoData?.()?.video_id!==id)return [];
      return (p.getAudioTrack?.()?.captionTracks||[]).filter(t=>['ja','en'].includes(t.languageCode))
        .map(t=>[t.languageCode,t.url||t.baseUrl,t.kind==='asr']);
    }
  }).then(r=>reply(r[0]?.result||[])).catch(()=>reply([]));
  return true;
});
// One generation at a time across all YouTube tabs. Never queue old video contexts.
let running=null;
function release(job){
  if(running!==job)return;
  running=null;
  clearTimeout(job.timer);
  job.worker.disconnect();
}
function summarize(port,msg,cache){
  if(cache.source===msg.recapJob){port.postMessage({recapId:msg.recapId,kind:"summary",text:cache.text});return}
  const fallback={recapId:msg.recapId,kind:'brief',text:msg.fallback};
  if(running){port.postMessage(fallback);return}
  const worker=chrome.runtime.connectNative('org.immersioncaption.overlay');
  const job=running={port,worker};
  function done(result){
    if(running!==job)return;
    release(job);
    if(result?.kind==="summary"){cache.source=msg.recapJob;cache.text=result.text}
    port.postMessage(result?.kind==='summary'?{...result,recapId:msg.recapId}:fallback);
  }
  job.timer=setTimeout(()=>done(null),65000);
  worker.onMessage.addListener(done);
  worker.onDisconnect.addListener(()=>{void chrome.runtime.lastError;done(null)});
  worker.postMessage({recapJob:msg.recapJob});
}
// One short-lived CPU worker at a time. Never block the active captions helper.
let savedQueue=Promise.resolve();
function translateSaved(job,port){
  savedQueue=savedQueue.then(async()=>{
    const result=await chrome.runtime.sendNativeMessage('org.immersioncaption.overlay',{translateSaved:job})
      .catch(()=>({notice:'Saved · English translation unavailable'}));
    if(result?.notice)port.postMessage(result);
  }).catch(()=>{}); // The video may have been closed since saving.
}
chrome.runtime.onConnect.addListener(port=>{
  if(port.name!=='captions'||port.sender.frameId!==0||!port.sender.tab)return;
  const child=chrome.runtime.connectNative('org.immersioncaption.overlay');
  let latest=null;
  const cache={};
  child.onMessage.addListener(value=>{
    if(value.translateSaved)translateSaved(value.translateSaved,port);
    if(value.recapId!=null&&value.recapId!==latest)return;
    if(value.recapJob)summarize(port,value,cache);
    else port.postMessage(value);
  });
  function cancel(){
    latest=null;
    if(running?.port===port)release(running);
  }
  port.onMessage.addListener(value=>{
    if(value.cancelRecap){cancel();return}
    if(value.recapId!=null){cancel();latest=value.recapId}
    if(value.rows)value.clientVersion=chrome.runtime.getManifest().version;
    child.postMessage(value);
  });
  port.onDisconnect.addListener(()=>{cancel();child.disconnect()});
  child.onDisconnect.addListener(()=>{void chrome.runtime.lastError;cancel();port.disconnect()});
});
