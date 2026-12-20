const byId=id=>document.getElementById(id);
function display(on){
  byId("decision").textContent=on?"Enabled. Click IC on a Japanese video to begin.":"Off. Reload any active YouTube tabs to end existing sessions.";
  byId("off").textContent=on?"Turn off":"Keep off";
}
chrome.storage.local.get("studyConsent").then(p=>display(p.studyConsent===true));
byId("check").onclick=async()=>{
  byId("check").disabled=true;
  byId("allow").disabled=true;
  const status=byId("result");
  status.textContent="Checking local helper…";
  try{
    const r=await chrome.runtime.sendNativeMessage("org.immersioncaption.overlay",{checkSetup:true});
    if(!r.helperVersion)throw Error();
    status.textContent=r.japanese?"Connected · "+r.helperVersion+" · Japanese ready":"Connected. Install the Japanese pack and check again.";
    byId("allow").disabled=!r.japanese;
  }catch{
    status.textContent="Unable to connect. Check the companion version and repair registration.";
  }finally{byId("check").disabled=false}
};
byId("allow").onclick=async()=>{
  await chrome.storage.local.set({studyConsent:true});
  display(true);
};
byId("off").onclick=async()=>{
  await chrome.storage.local.set({studyConsent:false,sentenceAudio:false});
  display(false);
};
