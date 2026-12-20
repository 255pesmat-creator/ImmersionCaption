/* One in-player recap at a time. This module never changes the playback clock. */
function discussion(root,port,getVideo,getVersion,prefs){
  const panel=document.createElement('section');
  panel.id='recap';
  panel.hidden=true;
  panel.innerHTML=`<style>
  #recap{position:absolute;max-height:calc(100% - 12px);max-width:calc(100% - 12px);overflow:hidden;z-index:3;
    border:1px solid #ffffff30;border-radius:14px;background:#12171af5;box-shadow:0 8px 30px #0005;
    color:#fff;pointer-events:auto;padding:14px 17px;box-sizing:border-box;line-height:1.48}
  #recap:not([hidden]){display:flex;flex-direction:column}
  #recap .resize{position:absolute;bottom:0;right:0;color:#bcc6cf;cursor:nwse-resize;touch-action:none;padding:6px}
  #recap header{cursor:move;touch-action:none;user-select:none;display:flex;align-items:center;gap:10px;color:#ffda77;font-weight:650}
  #recap time{font-size:12px;color:#bcc6cf;margin-right:auto}
  #recap p{overflow:auto;overscroll-behavior:contain;overflow-wrap:anywhere;font-size:clamp(14px,1.7cqw,19px);margin:8px 0;white-space:pre-line}
  #recap button:hover{background:#ffffff18}
  #recap .again{align-self:flex-start;color:#a5e8ec;padding-left:0}
  </style><header><strong>Discussion summary</strong><time></time><button aria-label="Close summary">✕</button></header>
  <p role="status" aria-live="polite"></p><button class="again">Summarize here</button>`;
  root.append(panel);
  const text=panel.querySelector('p'),again=panel.querySelector('.again');
  const title=panel.querySelector('strong');
  const layout=recapWindow(panel,prefs,close);
  let id=0,watch=null,pending=false,lastTime=0,lastCheck=0;
  function check(){
    if(!watch)return;
    const now=performance.now(),delta=watch.currentTime-lastTime;
    const elapsed=(now-lastCheck)/1000;
    if(watch!==getVideo()||watch.seeking||watch.closest('.ad-showing')||
       delta<-.15||delta>elapsed*Math.max(2,watch.playbackRate)+.8){
      close();return;
    }
    lastTime=watch.currentTime;lastCheck=now;
  }
  function close(){
    if(pending){try{port.postMessage({cancelRecap:true})}catch{}}
    pending=false;id++;
    watch?.removeEventListener('seeking',close);watch=null;
    panel.hidden=true;text.textContent='';layout.hide();
  }
  function ask(){
    close();
    const video=getVideo();
    if(!video)return;
    watch=video;
    watch.addEventListener('seeking',close);
    const t=video.currentTime;lastTime=t;lastCheck=performance.now();
    panel.hidden=false;
    title.textContent='Discussion summary';
    panel.querySelector('time').textContent=Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');
    again.hidden=true;
    if(!getVersion()||video.closest('.ad-showing')||video.seeking){
      text.textContent='Wait for captions and try again.';again.hidden=false;layout.display(true);return;
    }
    pending=true;
    text.textContent='Summarizing locally…';layout.display(false);
    port.postMessage({version:getVersion(),recapAt:t,recapId:id});
  }
  function receive(msg){
    check();
    if(!pending||msg.recapId!==id)return;
    pending=false;
    title.textContent=msg.kind==='brief'?'Topic hints':'Discussion summary';
    text.textContent=msg.text;
    again.hidden=false;layout.display(true);
  }
  function shortcut(e){
    if(e.repeat||e.ctrlKey||e.metaKey||e.altKey||e.shiftKey||
       e.target.closest('input,textarea,select,[contenteditable]')||!panel.isConnected)return;
    if(e.key==='Escape'&&!panel.hidden){e.preventDefault();e.stopImmediatePropagation();close()}
  }
  panel.querySelector('header button').onclick=close;
  again.onclick=ask;
  window.addEventListener('keydown',shortcut,true);
  return {receive,check,ask,toggle(){if(pending)close();else ask()},reset:layout.reset,timeout:layout.timeout,dispose(){close();layout.dispose();window.removeEventListener('keydown',shortcut,true)}};
}
