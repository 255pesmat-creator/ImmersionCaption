(() => {
  const host=document.createElement('div');
  host.id='immersion-caption';
  const root=host.attachShadow({mode:'open'});
  root.innerHTML=`<style>
  :host{position:absolute;inset:0;z-index:58;pointer-events:none;display:block;color:white;font:14px system-ui;container-type:inline-size}
  #line{position:absolute;bottom:14%;left:5%;right:5%;text-align:center;line-height:1.85;font-size:clamp(17px,3.3cqw,46px);font-weight:550}
  #line span{background:#10151aeb;padding:.22em .12em;box-decoration-break:clone;white-space:pre-wrap;pointer-events:auto}
  #line span:first-child{border-radius:8px 0 0 8px;padding-left:.38em}
  #line span:last-child{border-radius:0 8px 8px 0;padding-right:.38em}
  #line .hint{color:#a5e8ec}#line .active{color:#ffda77}
  #line span:hover{font-weight:800;text-shadow:0 0 1px currentColor}
  rt{font-size:.48em;color:#fff}
  #tip{position:absolute;max-width:min(310px,80%);border:1px solid #ffffff38;border-radius:12px;padding:12px 16px;background:#12171efa;box-shadow:0 6px 24px #0005;white-space:pre-line;line-height:1.55}
  #tip strong{color:#ffda77;font-size:19px}
  nav{pointer-events:auto;position:absolute;left:2%;top:5%;background:#15191ef2;display:flex;align-items:center;gap:5px;padding:4px;border-radius:9px;opacity:.45}
  nav:hover,nav:focus-within{opacity:1}
  nav:not(:hover):not(:focus-within)>:not(:first-child){display:none}
  button{background:transparent;color:white;font:600 13px system-ui;cursor:pointer;padding:6px;border:0;border-radius:6px}
  button[aria-pressed=true]{background:#ffe3a01a;color:#ffda77}
  input{width:72px;accent-color:#efc360}
  </style><nav><button title="Show or hide ImmersionCaption">IC</button><button title="Switch between original and immersion text">Hints</button><input type="range" title="Translation density" value="55" step="5"><button title="Furigana">あ</button><button title="Dictionary">辞</button><button title="Estimated spoken word">◉</button><button title="English when available (T)">EN</button></nav><div id="line"></div><div id="tip" hidden></div>`;
  const line=root.querySelector('#line'),tip=root.querySelector('#tip'),slider=root.querySelector('input');
  const buttons=[...root.querySelectorAll('button')],on=[true,true,true,true,true,false];
  let video,version,times=[],index=-1,data=null,words=[],active=-1,popup,dead=false;
  const port=chrome.runtime.connect({name:'captions'});
  const hide=()=>{clearTimeout(popup);tip.hidden=true};
  function explain(el,t){
    hide();
    if(!on[3]||!t.meanings.length)return;
    popup=setTimeout(()=>{
      const title=document.createElement('strong');
      title.textContent=t.word;
      tip.replaceChildren(title,document.createTextNode('  '+t.readings.join(' · ')+'\n'+t.meanings.join(' · ')+'\nShift + click to save'));
      tip.hidden=false;
      const p=el.getBoundingClientRect(),box=host.getBoundingClientRect();
      tip.style.left=Math.max(4,Math.min(p.left-box.left+p.width/2-tip.offsetWidth/2,box.width-tip.offsetWidth-4))+'px';
      tip.style.top=Math.max(4,p.top-box.top-tip.offsetHeight-10)+'px';
    },240);
  }
  function draw(){
    hide(); line.replaceChildren(); words=[]; active=-1;
    buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(on[i])));
    if(!data||!on[0])return;
    if(on[5]&&data.english){
      const s=document.createElement('span');s.textContent=data.english;line.append(s);return;
    }
    let sum=0;
    for(const t of data.tokens){
      const el=document.createElement('span');
      if(on[1]&&t.hint){el.className='hint';el.textContent=t.hint}
      else for(const [text,reading] of t.parts){
        if(reading&&on[2]){
          const r=document.createElement('ruby'),rt=document.createElement('rt');
          rt.textContent=reading;r.append(text,rt);el.append(r);
        }else el.append(text);
      }
      if(t.word){
        el.onclick=e=>{
          if(e.isTrusted&&e.shiftKey&&data)
            port.postMessage({index,version,density:data.density,save:t.offset});
        };
      }
      el.onmouseenter=()=>explain(el,t);el.onmouseleave=hide;
      line.append(el);sum+=t.weight;words.push({el,end:sum});
    }
  }
  function tick(){
    if(dead)return;
    const player=document.querySelector('#movie_player');
    video=player?.querySelector('video.html5-main-video');
    if(new URL(location.href).searchParams.get('v')!==target){
      clearInterval(timer);hide();host.remove();window.removeEventListener('keydown',shortcut,true);
      port.disconnect();return;
    }
    if(!video){host.remove();return}
    if(host.parentNode!==player)player.append(host);
    const t=video.currentTime;
    let lo=0,hi=times.length;
    while(lo<hi){const mid=(lo+hi)>>1;if(times[mid][0]<=t)lo=mid+1;else hi=mid}
    const next=lo&&t<times[lo-1][1]&&!player.classList.contains('ad-showing')?lo-1:-1;
    if(index!==next){
      index=next;data=null;draw();
      if(index>=0)port.postMessage({index,version,density:+slider.value});
    }
    if(words.length&&on[4]&&index>=0){
      const [a,b]=times[index],progress=(t-a)/(b-a)*words.at(-1).end;
      const k=words.findIndex(w=>w.end>progress);
      if(active!==k){words[active]?.el.classList.remove('active');words[k]?.el.classList.add('active');active=k}
    }
  }
  port.onMessage.addListener(msg=>{
    if(msg.notice){
      hide();tip.textContent=msg.notice;tip.style.left='4%';tip.style.top='18%';tip.hidden=false;
      popup=setTimeout(hide,1400);return;
    }
    if(msg.times){times=msg.times;version=msg.version;index=-1;data=null;draw();tick()}
    else if(msg.version===version&&msg.index===index&&msg.density===+slider.value){data=msg;draw();tick()}
  });
  buttons.forEach((b,i)=>b.onclick=()=>{on[i]=!on[i];draw();tick()});
  slider.oninput=()=>{slider.title='Translation density '+slider.value+'%';index=-1;tick()};
  for(const event of ['click','dblclick','pointerdown','mousedown','keydown'])host.addEventListener(event,e=>e.stopPropagation());
  function shortcut(e){
    if(!host.isConnected||e.repeat||e.ctrlKey||e.altKey||e.metaKey||e.key.toLowerCase()!=='t'||e.target.closest('input,textarea,[contenteditable]'))return;
    if(!data?.english&&!on[5])return;
    e.preventDefault();e.stopImmediatePropagation();buttons[5].click();
  }
  window.addEventListener('keydown',shortcut,true);
  const timer=setInterval(tick,80);
  port.onDisconnect.addListener(()=>{dead=true;clearInterval(timer);hide();host.remove();window.removeEventListener('keydown',shortcut,true)});
  draw();tick();
})();
