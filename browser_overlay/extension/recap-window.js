/* Position is a fraction of available travel. Dimensions use player-relative limits. */
function recapWindow(panel,prefs,close){
  const host=panel.getRootNode().host,header=panel.querySelector('header');
  const handle=document.createElement('button');
  handle.className='resize';handle.title='Resize summary';handle.textContent='◢';
  panel.append(handle);
  let box=prefs.recapBox||{},drag=null,timer,seconds=10,ready=false;
  const clamp=(value,max)=>Math.min(max,Math.max(0,value));
  function fit(){
    if(panel.hidden)return;
    const w=host.clientWidth,h=host.clientHeight;
    if(!w||!h)return;
    panel.style.width=Math.min(w-12,Math.max(200,box.w?box.w*w:Math.min(w*.88,390)))+'px';
    panel.style.height=box.h?Math.min(h-12,Math.max(125,h*box.h))+'px':'auto';
    const dx=Math.max(0,w-panel.offsetWidth-12),dy=Math.max(0,h-panel.offsetHeight-12);
    panel.style.left=6+clamp(box.x==null?dx-w*.025:dx*box.x,dx)+'px';
    panel.style.top=6+clamp(box.y==null?h*.14:dy*box.y,dy)+'px';
  }
  function arm(){
    clearTimeout(timer);
    if(ready&&seconds&&!drag&&!panel.matches(':hover')&&!panel.hidden)
      timer=setTimeout(close,seconds*1000);
  }
  function move(e){
    if(!drag||drag.id!==e.pointerId)return;
    const w=host.clientWidth,h=host.clientHeight;
    if(!w||!h)return;
    const x=e.clientX-drag.x,y=e.clientY-drag.y;
    if(drag.resize){
      const width=Math.min(w-6-drag.l,Math.max(200,drag.w+x));
      const height=Math.min(h-6-drag.t,Math.max(125,drag.h+y));
      box.w=width/w;box.h=height/h;
    }
    const dx=Math.max(1,w-(drag.resize?box.w*w:drag.w)-12);
    const dy=Math.max(1,h-(drag.resize?box.h*h:drag.h)-12);
    box.x=clamp((drag.l-6+(drag.resize?0:x))/dx,1);
    box.y=clamp((drag.t-6+(drag.resize?0:y))/dy,1);
    fit();
  }
  function finish(){
    if(!drag)return;
    drag=null;chrome.storage.local.set({recapBox:box});arm();
  }
  for(const el of [handle,header]){
    el.onpointerdown=e=>{
      if(e.button!==0||drag||el===header&&e.target.closest('button'))return;
      e.preventDefault();e.stopPropagation();clearTimeout(timer);
      drag={x:e.clientX,y:e.clientY,l:panel.offsetLeft,t:panel.offsetTop,w:panel.offsetWidth,h:panel.offsetHeight,
            id:e.pointerId,resize:el===handle};
      if(e.isTrusted)el.setPointerCapture(e.pointerId);
    };
    el.onpointermove=move;el.onpointerup=el.onpointercancel=el.onlostpointercapture=finish;
  }
  const observer=new ResizeObserver(fit);
  observer.observe(host);
  panel.onmouseenter=()=>clearTimeout(timer);
  panel.onmouseleave=arm;
  return {
    display(done){ready=done;fit();arm()},
    timeout(value){if(value!==seconds){seconds=value;arm()}},
    reset(){box={};chrome.storage.local.remove('recapBox');fit()},
    hide(){ready=false;finish();clearTimeout(timer)},
    dispose(){observer.disconnect();clearTimeout(timer)}
  };
}
