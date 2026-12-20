/* Local settings for an active player. No background polling or remote fonts. */
function playerSettings(root,prefs,buttons,slider,recap,reveal,buffer){
  const defaults={scale:100,opacity:92,bottom:14,font:'System',color:'#ffffff',accent:'#ffda77',seconds:10,hold:false};
  const fonts={System:'system-ui','Yu Gothic':'"Yu Gothic UI","Yu Gothic",sans-serif',Meiryo:'Meiryo,sans-serif',Mincho:'"Yu Mincho",serif',Arial:'Arial,sans-serif'};
  const labels={menu:'Settings',summary:'Discussion summary',english:'Full English',up:'Larger captions',down:'Smaller captions',captions:'Show / hide captions',hints:'Inline hints',ruby:'Furigana',romaji:'Rōmaji',dictionary:'Popup dictionary',highlight:'Spoken word',pause:'Pause on hover'};
  const initial={menu:'Shift+I',summary:'S',english:'T',up:'+',down:'-'};
  const options={...defaults,...prefs.style},keys={...initial,...prefs.keys};
  const line=root.querySelector('#line');
  const gear=document.createElement('button');
  gear.className='ytp-button';gear.id='ic-settings';gear.textContent='⚙';
  gear.style.cssText='color:#ffdb80;font:22px system-ui;min-width:36px;vertical-align:top';
  const style=document.createElement('style');
  style.textContent=`
    #settings{position:absolute;z-index:5;bottom:13%;right:2%;top:auto;left:auto;display:block;
      width:min(345px,94%);max-height:82%;overflow:auto;overscroll-behavior:contain;
      font:14px/1.3 system-ui;color:#f6f7fa;background:#161a20fa;padding:14px 16px;
      border:1px solid #ffffff30;border-radius:16px;box-sizing:border-box;box-shadow:0 8px 32px #0007;opacity:1}
    #settings[hidden],#settings [hidden]{display:none!important}
    #settings header,#settings label,#settings .row,#settings .tabs{display:flex;align-items:center;justify-content:space-between;gap:8px}
    #settings header{font-size:16px;font-weight:650;margin-bottom:8px}
    #settings .tabs{border-bottom:1px solid #ffffff29;margin-bottom:7px;gap:0}
    #settings .tabs button{flex:1;color:#c6cbd4;border-radius:0;padding:9px 0}
    #settings .tabs button[aria-selected=true]{border-bottom:2px solid #ffda77;color:#ffda77}
    #settings .row,#settings label{min-height:34px}
    #settings button:hover{background:#ffffff15}
    #settings button.switch{display:flex;align-items:center;justify-content:space-between;width:100%;font-weight:400;font-size:14px;padding:7px 0;color:white;background:none}
    #settings .switch:after{content:"";width:31px;height:18px;border-radius:12px;background:radial-gradient(circle at 9px 9px,#fff 6px,transparent 7px) #58606c}
    #settings .switch[aria-pressed=true]:after{background:radial-gradient(circle at 22px 9px,#171b22 6px,transparent 7px) #ffda77}
    #settings input[type=range]{width:42%;margin-left:auto}
    #settings output{min-width:43px;text-align:right;font:13px system-ui;color:#ffda77}
    #settings select,#settings .key{background:#292f39;border:1px solid #ffffff24;border-radius:7px;color:white;padding:4px 8px;min-width:72px}
    #settings .key:focus{outline:1px solid #ffda77}
    #settings small{display:block;color:#bcc6cf;line-height:1.5;margin:8px 0}
    #settings .primary{color:#ffda77;background:#ffda7714}
    #settings input[type=color]{width:37px;height:25px;padding:1px;background:none;border:0}
    #line span{background:rgb(16 21 26 / var(--ic-opacity));}
    #line .active{color:var(--ic-accent)}
  `;
  root.append(style);
  const menu=document.createElement('section');
  menu.id='settings';menu.hidden=true;menu.style.pointerEvents='auto';
  root.append(menu);
  function add(parent,tag,text='',cls=''){
    const el=document.createElement(tag);el.textContent=text;el.className=cls;parent.append(el);return el;
  }
  const header=add(menu,'header','ImmersionCaption');
  const close=add(header,'button','✕');close.title='Close settings';
  const tabs=add(menu,'div','','tabs'),pages=[];
  let binding=null,held=null;
  function cancel(){if(binding){binding.el.textContent=keys[binding.name]||'—';binding=null}}
  function show(i){
    cancel();
    pages.forEach((p,k)=>{p.hidden=i!==k;tabs.children[k].setAttribute('aria-selected',i===k)});
    menu.scrollTop=0;
  }
  for(const title of ['Learning','Captions','Shortcuts']){
    const i=pages.length;
    add(tabs,'button',title).onclick=()=>show(i);
    pages.push(add(menu,'div'));
  }
  const [learning,appearance,shortcuts]=pages;
  function toggle(){cancel();menu.hidden=!menu.hidden;gear.setAttribute('aria-expanded',!menu.hidden)}
  close.onclick=toggle;
  gear.onmousedown=e=>e.stopPropagation();
  gear.onclick=e=>{e.stopPropagation();toggle()};
  const summary=add(header,'button','Summary','primary');
  header.insertBefore(summary,close);
  summary.onclick=()=>{toggle();recap.ask()};
  const audio=add(learning,'button','Save sentence audio','switch');
  audio.setAttribute('aria-pressed',String(buffer.enabled));
  add(learning,'small','Keeps up to 20 seconds in memory at 1×. Only save audio you have permission to use. Resume playback to finish a paused sentence.');
  buffer.bind(add(learning,'small',''));
  // Switching off is global. Other open players never start capturing remotely.
  function audioChanged(changes,area){
    if(area==='local'&&changes.sentenceAudio&&!changes.sentenceAudio.newValue){
      buffer.set(false);
      audio.setAttribute('aria-pressed','false');
    }
  }
  chrome.storage.onChanged.addListener(audioChanged);
  audio.onclick=e=>{
    if(!e.isTrusted)return;
    buffer.set(!buffer.enabled);
    audio.setAttribute('aria-pressed',String(buffer.enabled));
    chrome.storage.local.set({sentenceAudio:buffer.enabled});
  };
  const controls={hints:1,ruby:2,romaji:7,dictionary:3,highlight:4,english:5,pause:6};
  const save=()=>chrome.storage.local.set({style:options,keys});
  const inputs={};
  function apply(){
    line.style.fontSize='clamp('+16*options.scale/100+'px,'+3.3*options.scale/100+'cqw,'+46*options.scale/100+'px)';
    line.style.fontFamily=fonts[options.font]||fonts.System;
    line.style.bottom=options.bottom+'%';line.style.color=options.color;
    line.style.setProperty('--ic-opacity',options.opacity/100);
    line.style.setProperty('--ic-accent',options.accent);
    recap.timeout(options.seconds);
    buttons[5].textContent=keys.english ? keys.english+' for English' : 'Full English';
    buttons[5].title=keys.english ? (options.hold?'Hold ':'Press ')+keys.english+' for English' : 'No English shortcut assigned';
    mode.value=options.hold?'hold':'toggle';
    mode.disabled=!keys.english;
    gear.title='ImmersionCaption settings'+(keys.menu?' ('+keys.menu+')':'');
    for(const [name,input] of Object.entries(inputs)){
      input.value=options[name];
      if(input.output)input.output.textContent=(name==='seconds'&&!options[name])?'Stay':options[name]+(name==='seconds'?' s':'%');
    }
  }
  function field(parent,title,name,min,max,step,existing){
    const label=add(parent,'label',title);
    const input=existing||document.createElement('input');label.append(input);
    input.type='range';input.min=min;input.max=max;input.step=step;
    input.output=add(label,'output');
    if(existing){
      const display=()=>input.output.textContent=input.value+'%';
      input.addEventListener('input',display);display();
    }else{
      inputs[name]=input;
      input.oninput=()=>{options[name]=+input.value;apply()};
      input.onchange=save;
    }
  }
  for(const [name,i] of Object.entries(controls)){
    const b=buttons[i];b.className='switch';b.textContent=labels[name];b.title=labels[name];
    if(name==='romaji')b.title='Show kana and furigana in Latin letters. Keep kanji visible.';
    learning.append(b);
    if(i===1)field(learning,'Density','density',0,100,5,slider);
  }
  field(learning,'Summary timeout','seconds',0,60,5);
  add(learning,'small','Choose Stay to keep summaries open. Drag the title to move a recap or its corner to resize.');
  add(learning,'button','Reset summary window').onclick=recap.reset;
  const font=inputs.font=add(add(appearance,'label','Font'),'select');
  Object.keys(fonts).forEach(f=>add(font,'option',f));
  font.onchange=()=>{options.font=font.value;apply();save()};
  field(appearance,'Size','scale',60,200,5);
  field(appearance,'Background','opacity',0,100,1);
  field(appearance,'From bottom','bottom',0,65,1);
  for(const [name,title] of [['color','Caption color'],['accent','Spoken word color']]){
    const el=inputs[name]=add(add(appearance,'label',title),'input');el.type='color';
    el.oninput=()=>{options[name]=el.value;apply()};el.onchange=save;
  }
  add(appearance,'button','Restore caption defaults','primary').onclick=()=>{
    for(const k of Object.keys(inputs))if(k!=='seconds')options[k]=defaults[k];
    apply();save();
  };
  const help=add(shortcuts,'small','Select a key, then press a new shortcut. Backspace clears it. Esc cancels.');
  const keyButtons={};
  let mode;
  for(const [name,label] of Object.entries(labels)){
    const row=add(shortcuts,'div',label,'row');
    if(name==='english'){
      mode=add(row,'select');
      mode.style.marginLeft='auto';
      mode.setAttribute('aria-label','English shortcut behavior');
      add(mode,'option','Toggle').value='toggle';
      add(mode,'option','Hold').value='hold';
      mode.onchange=()=>{cancel();release();reveal(false);options.hold=mode.value==='hold';apply();save()};
    }
    const el=keyButtons[name]=add(row,'button',keys[name]||'—','key');
    el.onclick=()=>{cancel();binding={name,el};el.textContent='Press key';help.textContent='Press a shortcut for '+label+'. Esc cancels.'};
  }
  add(shortcuts,'button','Restore shortcuts','primary').onclick=()=>{
    cancel();release();reveal(false);options.hold=defaults.hold;
    for(const name in labels){keys[name]=initial[name]||'';keyButtons[name].textContent=keys[name]||'—'}
    apply();save();
  };
  add(shortcuts,'small','Change the extension toggle (Alt + Shift + I) and Saved (Alt + Shift + L) in Brave → Extensions → Keyboard shortcuts. Assigned keys take priority over YouTube controls.');
  function chord(e){
    const key=e.key==='='||e.key==='+'?'+':e.key===' '?'Space':e.key.length===1?e.key.toUpperCase():e.key;
    return [e.ctrlKey&&'Ctrl',e.altKey&&'Alt',e.shiftKey&&key!=='+'&&'Shift',key].filter(Boolean).join('+');
  }
  function release(){
    if(held){held=null;reveal(false)}
  }
  function keydown(e){
    if(!root.host.isConnected||e.isComposing||e.metaKey)return;
    if(!menu.hidden&&binding&&e.target!==root.host&&e.target.closest('input,textarea,select,[contenteditable]')){cancel();return}
    const consume=()=>{e.stopImmediatePropagation();e.preventDefault()};
    if(binding){
      consume();
      if(e.key==='Escape'){cancel();return}
      if(e.repeat||['Control','Alt','Shift','Meta'].includes(e.key))return;
      const key=e.key==='Backspace'?'':chord(e);
      const duplicate=Object.keys(keys).find(n=>n!==binding.name&&key&&keys[n]===key);
      if(duplicate||key==='Alt+Shift+I'||key==='Alt+Shift+L'||key==='Tab'){
        help.textContent=duplicate?'Already assigned to '+labels[duplicate]+'. Choose another key.':'Reserved shortcut. Choose another key.';return;
      }
      if(binding.name==='english'){release();reveal(false)}
      keys[binding.name]=key;cancel();apply();save();help.textContent='Shortcut saved. Backspace clears an assignment.';return;
    }
    if(e.key==='Escape'&&!menu.hidden){consume();toggle();return}
    if(e.target.closest('input,textarea,select,[contenteditable]')||(!menu.hidden&&root.activeElement?.matches('input,select')))return;
    const name=Object.keys(keys).find(n=>keys[n]===chord(e));
    if(!name||name==='english'&&buttons[5].getAttribute('aria-pressed')!=='true')return;
    consume();if(e.repeat)return;
    if(name==='menu')toggle();
    else if(name==='summary'){if(!menu.hidden)toggle();recap.toggle()}
    else if(name==='up'||name==='down'){
      options.scale=Math.min(200,Math.max(60,options.scale+(name==='up'?5:-5)));apply();save();
    }else if(name==='captions')line.hidden=!line.hidden;
    else if(name==='english'){
      if(!options.hold)reveal(null);
      else if(!held){
        held=e.code||e.key;reveal(true);
      }
    }else if(controls[name])buttons[controls[name]].click();
  }
  function keyup(e){if(held===(e.code||e.key))release()}
  function away(e){if(!menu.hidden&&e.target!==gear&&!e.composedPath().includes(root.host))toggle()}
  window.addEventListener('keydown',keydown,true);window.addEventListener('keyup',keyup,true);
  window.addEventListener('blur',release);document.addEventListener('pointerdown',away,true);
  show(0);apply();
  return {
    mount(){
      const ic=document.getElementById('ic-toggle');
      if(ic&&gear.previousElementSibling!==ic)ic.after(gear);
    },
    dispose(){
      chrome.storage.onChanged.removeListener(audioChanged);
      gear.remove();window.removeEventListener('keydown',keydown,true);
      window.removeEventListener('keyup',keyup,true);window.removeEventListener('blur',release);
      document.removeEventListener('pointerdown',away,true);
    }
  };
}
