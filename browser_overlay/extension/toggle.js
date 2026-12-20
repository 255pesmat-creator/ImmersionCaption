const current=()=>location.pathname==='/watch'&&new URL(location.href).searchParams.get('v');
let enabled=false,session=null;
const control=document.createElement('button');
const bookmark=document.createElement('button');
bookmark.id='ic-saved';
bookmark.className='ytp-button';
bookmark.title='Saved & Anki (Alt+Shift+L)';
bookmark.setAttribute('aria-label',bookmark.title);
bookmark.style.cssText='min-width:36px;vertical-align:top;color:#ffdb80';
bookmark.innerHTML='<svg aria-hidden="true" width="21" height="25" style="display:block;margin:auto;width:21px;height:25px" viewBox="0 0 28 34" fill="none"><path d="M3 31V7Q3 3 7 3H21Q25 3 25 7V31L14 22Z" stroke="currentColor" stroke-width="2.6" stroke-linejoin="round"/></svg>';
bookmark.onmousedown=e=>e.stopPropagation();
bookmark.onclick=e=>{
  e.stopPropagation();
  if(e.isTrusted)chrome.runtime.sendMessage({openLibrary:true});
};
control.className='ytp-button';
control.id='ic-toggle';
control.style.cssText='font:bold 16px system-ui;vertical-align:top;min-width:38px';
function state(label,tip){
  control.textContent=label;
  control.title=tip;
  control.style.color=enabled?'#ffda77':'white';
  control.setAttribute('aria-pressed',String(enabled));
}
function mount(){
  const bar=document.querySelector('#movie_player .ytp-right-controls');
  if(current()&&bar&&!bar.contains(control))bar.prepend(control);
  if(current()&&bar&&control.previousElementSibling!==bookmark)control.before(bookmark);
  if(!current()){control.remove();bookmark.remove()}
}
function stop(){
  const old=session;
  session=null;
  old?.abort.abort();
  old?.dispose?.();
  old?.port?.disconnect();
  state('IC','Toggle ImmersionCaption (Alt+Shift+I)');
}
async function load(track,n,signal,id){
  if(!track)return [];
  const url=new URL(track[1],location.origin);
  if(url.origin!==location.origin||url.pathname!=='/api/timedtext'||url.searchParams.get('v')!==id)return [];
  url.searchParams.set('fmt','srv3');url.searchParams.set('c','WEB');
  const res=await fetch(url,{signal,redirect:'error'});
  if(!res.ok)return [];
  const doc=new DOMParser().parseFromString(await res.text(),'application/xml');
  return [...doc.querySelectorAll('p[t]')].map(p=>{
    const start=+p.getAttribute('t'),end=start+(+p.getAttribute('d'));
    const row={start,end,track:n,text:p.textContent.trim()};
    if(!n&&p.querySelector('s[t]')){
      row.segments=[...p.querySelectorAll('s')].map(s=>[+s.getAttribute('t'),s.textContent]);
    }
    return row;
  }).filter(e=>e.text&&e.end>e.start);
}
async function begin(){
  try{
    await activate();
  }catch(error){
    if(chrome.runtime?.id)throw error;
    disable();
    state('IC↻','Refresh this tab to use the updated extension');
  }
}
async function activate(){
  stop();
  const id=current();
  if(!id||!enabled)return;
  if(globalThis.icBeforeCaptions && !await globalThis.icBeforeCaptions()){
    disable();
    state('IC','Finish ImmersionCaption setup, then click IC');
    return;
  }
  if(!enabled||current()!==id)return;
  const s=session={abort:new AbortController(),id};
  state('…','Looking for Japanese captions');
  for(let attempt=0;attempt<12&&session===s;attempt++){
    const tracks=await chrome.runtime.sendMessage({tracks:id}).catch(()=>[]);
    if(session!==s||current()!==id)return;
    const pick=lang=>tracks.filter(t=>t[0]===lang).sort((a,b)=>a[2]-b[2])[0];
    if(pick('ja')){
      const ja=await load(pick('ja'),0,s.abort.signal,id).catch(()=>[]);
      if(ja.length){
        const en=await load(pick('en'),1,s.abort.signal,id).catch(()=>[]);
        const prefs=await chrome.storage.local.get(['flags','englishEnabled','density','style','keys','recapBox','sentenceAudio']);
        if(session!==s||current()!==id)return;
        const port=s.port=chrome.runtime.connect({name:'captions'});
        s.dispose=startOverlay(id,port,prefs,disable);
        port.onDisconnect.addListener(()=>{
          if(session===s){
            disable();
            if(!chrome.runtime?.id)state('IC↻','Refresh this tab to use the updated extension');
            else state('IC!','Local language helper unavailable. Click to retry.');
          }
        });
        port.onMessage.addListener(m=>{if(m.times&&session===s)state('IC','ImmersionCaption enabled · click to disable')});
        port.postMessage({rows:ja.concat(en)});
        return;
      }
      if(attempt>=3)break;
    }
    await new Promise(r=>setTimeout(r,1100));
  }
  if(session===s){disable();state('IC?','No Japanese captions loaded. Click to retry.')}
}
function disable(){enabled=false;stop()}
function toggle(){if(enabled)disable();else if(current()){enabled=true;begin()}}
control.onclick=e=>{if(e.isTrusted)toggle()};
chrome.runtime.onMessage.addListener(m=>{if(m.toggle)toggle()});
document.addEventListener('yt-navigate-start',stop);
document.addEventListener('yt-navigate-finish',()=>{
  mount();
  if(enabled&&current()!==session?.id)begin();
});
document.addEventListener('yt-player-updated',mount);
window.addEventListener('pagehide',disable);
stop();mount();

