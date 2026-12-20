globalThis.icBeforeCaptions=async()=>{
  if((await chrome.storage.local.get("studyConsent")).studyConsent===true)return true;
  await chrome.runtime.sendMessage({showSetup:true});
  return false;
};
chrome.storage.onChanged.addListener((changes,area)=>{
  if(area==="local" && changes.studyConsent?.newValue===false)disable();
});
