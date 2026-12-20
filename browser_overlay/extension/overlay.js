function startOverlay(target,port,prefs,stop){
  const host=document.createElement('div');
  host.id='immersion-caption';
  const root=host.attachShadow({mode:'closed'});
  root.innerHTML=`<style>
  :host{position:absolute;inset:0;z-index:58;pointer-events:none;display:block;color:white;font:14px system-ui;container-type:inline-size}
  #line{position:absolute;bottom:14%;left:5%;right:5%;text-align:center;line-height:1.85;font-size:clamp(17px,3.3cqw,46px);font-weight:550}
  #line span{background:#10151aeb;padding:.22em .12em;box-decoration-break:clone;white-space:pre-wrap;pointer-events:auto}
  #line span:first-child{border-radius:8px 0 0 8px;padding-left:.38em}
  #line span:last-child{border-radius:0 8px 8px 0;padding-right:.38em}
  #line .hint{color:#a5e8ec}#line .active{color:#ffda77}
  #line span.word{display:inline-block;max-width:100%;overflow-wrap:anywhere}
  #line span.word:hover{transform:scale(1.06);position:relative;z-index:1;-webkit-text-stroke:.035em currentColor}
  rt{font-size:.48em;color:#fff}
  #tip{position:absolute;pointer-events:auto;max-height:74%;overflow:auto;box-sizing:border-box;box-shadow:0 5px 24px #0009;max-width:min(310px,80%);border:1px solid #ffffff38;border-radius:12px;padding:12px 16px;background:#12171efa;box-shadow:0 6px 24px #0005;white-space:pre-line;line-height:1.55}
  #tip strong{color:#ffda77;font-size:19px}
  #tip .readings{color:#b9cedd;font-size:13px}
  #tip .sense{margin:6px 0 10px;white-space:normal;overflow-wrap:anywhere}
  #tip .actions{border-top:1px solid #ffffff24;padding-top:6px;display:grid;gap:3px}
  #tip button{display:block;text-align:left;padding:6px 9px}
  #tip button:hover{background:#ffffff1c}
  #tip button.save{float:right;color:#ffda77;border:1px solid #ffda7759;margin-left:12px}
  #tip button[aria-pressed]::before{content:'○';display:inline-block;width:20px}
  #tip button[aria-pressed=true]::before{content:'✓'}
  #tip .status{color:#ffda77;font-size:12px}
  button{background:transparent;color:white;font:600 13px system-ui;cursor:pointer;padding:6px;border:0;border-radius:6px}
  button[aria-pressed=true]{background:#ffe3a01a;color:#ffda77}
  input{width:72px;accent-color:#efc360}
  </style><div id="line"></div><div id="tip" hidden></div>`;
  const line=root.querySelector('#line'),tip=root.querySelector('#tip'),slider=document.createElement('input');
  slider.type='range';slider.title='Translation density';
  const on=[true,true,true,true,true,false,false,false];
  const buttons=on.map(()=>document.createElement('button'));
  let video,version,times=[],index=-1,data=null,words=[],active=-1,popup,dead=false;
  if(prefs.flags)for(let i=1;i<on.length;i++)if(i!==5)on[i]=prefs.flags[i]??on[i];
  on[5]=prefs.englishEnabled??true;
  slider.value=prefs.density??55;
  let revealEnglish=false;
  function persist(){chrome.storage.local.set({englishEnabled:on[5],flags:on.map((v,i)=>i===5?false:v),density:+slider.value})}
  let release,selected=null,inside=false;
  const recap=discussion(root,port,()=>video,()=>version,prefs);
  const buffer=sentenceBuffer(prefs.sentenceAudio);
  let captureSerial=0;
  function saveWord(at){
    const request={index:at.index,version:at.version,density:at.density,save:at.offset,captureId:++captureSerial};
    const reason=buffer.problem(times[at.index]);
    if(reason){port.postMessage({...request,textOnly:reason});return}
    let immediate=true,clip;
    const accepted=buffer.request(times[at.index],pcm=>{
      if(immediate)clip=pcm;
      else if(!dead)port.postMessage({...request,attach:true,pcm});
    });
    immediate=false;
    port.postMessage({...request,pcm:accepted?clip:null,waiting:accepted&&clip===undefined});
  }
  const playback=wordPlayback(target,port,text=>{
    const label=tip.querySelector('.voice-status');
    if(label)label.textContent=text;
  });
  const hide=(resume=true)=>{
    if(resume)playback.release();
    clearTimeout(popup);clearTimeout(release);
    selected=null;inside=false;tip.hidden=true;
  };
  const leave=()=>{
    clearTimeout(popup);clearTimeout(release);
    release=setTimeout(hide,330);
  };
  tip.onmouseenter=()=>{inside=true;clearTimeout(release)};
  tip.onmouseleave=()=>{inside=false;leave()};
  function checks(mask){
    for(const b of tip.querySelectorAll('[data-flag]'))
      b.setAttribute('aria-pressed',String(!!(mask&Number(b.dataset.flag))));
  }
  function explain(el,t){
    hide(false);
    if(!on[3]||!t.meanings.length){playback.release();return}
    const at={index,version,density:data.density,offset:t.offset};
    popup=setTimeout(()=>{
      if(!el.isConnected)return;
      selected=at;
      if(on[6])playback.pause(video);
      tip.replaceChildren();
      function add(tag,cls,text,parent=tip){
        const node=document.createElement(tag);
        node.className=cls;node.textContent=text;parent.append(node);
        return node;
      }
      const save=add('button','save','＋ Save');
      save.onclick=e=>{
        if(e.isTrusted)saveWord(at);
      };
      add('strong','',t.word);
      add('div','readings',t.readings.join(' · '));
      const listen=add('button','listen','▶ Listen');
      listen.style.color='#a5e8ec';
      listen.onclick=e=>{if(e.isTrusted)playback.listen(at)};
      const library=add('button','library','Saved & Anki ↗');
      library.onclick=e=>{if(e.isTrusted)chrome.runtime.sendMessage({openLibrary:true})};
      add('small','voice-status','');
      add('div','sense',t.meanings.join(' · '));
      if(t.key){
        const area=add('div','actions','');
        for(const [flag,label] of [[4,'Translate more often'],[1,'Hide inline translation'],[2,'Hide furigana']]){
          const b=add('button','',label,area);
          b.dataset.flag=flag;
          b.title='Applies to '+t.key;
          b.onclick=e=>{
            if(e.isTrusted)port.postMessage({...at,action:flag,checked:b.getAttribute('aria-pressed')!=='true'});
          };
        }
        checks(t.mask);
      }
      add('div','status',buffer.problem(times[at.index])||
        (video.paused?'Resume after saving to finish the audio':'Sentence audio on')).setAttribute('role','status');
      tip.hidden=false;
      const p=el.getBoundingClientRect(),box=host.getBoundingClientRect();
      tip.style.left=Math.max(4,Math.min(p.left-box.left+p.width/2-tip.offsetWidth/2,box.width-tip.offsetWidth-4))+'px';
      tip.style.top=Math.max(4,p.top-box.top-tip.offsetHeight-4)+'px';
    },240);
  }
  function draw(){
    if(!selected)hide();
    else if(!inside)leave();
    line.replaceChildren(); words=[]; active=-1;
    buttons.forEach((b,i)=>b.setAttribute('aria-pressed',String(on[i])));
    if(!data||!on[0])return;
    if(on[5]&&revealEnglish&&data.english){
      const s=document.createElement('span');s.textContent=data.english;line.append(s);return;
    }
    let sum=0;
    for(const t of data.tokens){
      const el=document.createElement('span');
      if(on[1]&&t.hint){el.className='hint';el.textContent=t.hint}
      else for(const [text,reading] of (on[7] && t.alternate || t.parts)){
        if(reading&&on[2]){
          const r=document.createElement('ruby'),rt=document.createElement('rt');
          rt.textContent=reading;r.append(text,rt);el.append(r);
        }else el.append(text);
      }
      if(t.word){
        el.classList.add('word');
        el.onclick=e=>{
          if(e.isTrusted&&e.shiftKey&&data)
            saveWord({index,version,density:data.density,offset:t.offset});
        };
      }
      el.onmouseenter=()=>explain(el,t);el.onmouseleave=leave;
      line.append(el);sum+=t.weight;words.push({el,end:sum});
    }
  }
  function tick(){
    if(dead)return;
    const player=document.querySelector('#movie_player');
    video=player?.querySelector('video.html5-main-video');
    if(new URL(location.href).searchParams.get('v')!==target){
      clearInterval(timer);hide();host.remove();settings.dispose();
      stop();return;
    }
    settings.mount();recap.check();buffer.tick(video);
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
    if('recapId' in msg){recap.receive(msg);return}
    if('audio' in msg){playback.receive(msg);return}
    if('changed' in msg||msg.edited){
      if(msg.edited&&selected?.index===msg.index&&selected.offset===msg.offset){
        checks(msg.mask);
        tip.querySelector('.status').textContent='Preference saved';
      }
      if((msg.changed||msg.edited)&&index>=0)
        port.postMessage({index,version,density:+slider.value});
      return;
    }
    if(msg.notice){
      if(selected){
        tip.querySelector('.status').textContent=msg.notice;
        return;
      }
      hide();tip.textContent=msg.notice;tip.style.left='4%';tip.style.top='18%';tip.hidden=false;
      popup=setTimeout(hide,1400);return;
    }
    if(msg.times){times=msg.times;version=msg.version;index=-1;data=null;draw();tick()}
    else if(msg.version===version&&msg.index===index&&msg.density===+slider.value){data=msg;draw();tick()}
  });
  buttons.forEach((b,i)=>b.onclick=()=>{if(i===0)return stop();hide();if(i===5)revealEnglish=false;on[i]=!on[i];persist();draw();tick()});
    let adjustment;
  slider.oninput=()=>{
    slider.title='Translation density '+slider.value+'%';
    clearTimeout(adjustment);
    adjustment=setTimeout(()=>{persist();index=-1;tick()},90);
  };
  for(const event of ['click','dblclick','pointerdown','mousedown','keydown'])host.addEventListener(event,e=>e.stopPropagation());
  const settings=playerSettings(root,prefs,buttons,slider,recap,value=>{revealEnglish=value??!revealEnglish;draw();tick()},buffer);
  const timer=setInterval(tick,80);

  const poll=setInterval(()=>{if(!dead&&!document.hidden&&version)port.postMessage({version,poll:true})},1800);
  draw();tick();
  return ()=>{dead=true;buffer.close();clearTimeout(adjustment);recap.dispose();playback.close();clearInterval(poll);clearInterval(timer);hide();host.remove();settings.dispose()};
}
