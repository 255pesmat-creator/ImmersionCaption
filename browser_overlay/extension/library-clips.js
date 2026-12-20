/* Mutations apply to one reviewed example, never the rest of a multi-selection. */
$('removeEntry').onclick=async()=>{
  const item=active;
  if(!item||busy)return;
  if(!confirm('Delete this example and its saved audio from the shared library?\n\n'+
    (item.word?item.word+' · ':'')+item.sentence+'\n\nCards already in Anki and word preferences will stay unchanged.'))return;
  busy=true;sync();player.stop();
  try{
    const result=await call('delete',{refs:[[item.id,item.ref]]});
    selected.delete(item.id);
    await load(page.page,null,false);
    message(result.message);
  }catch(e){message(e.message)}
  finally{busy=false;sync()}
};

(()=>{
  const dialog=$('clipEditor'),canvas=$('wave'),ctx=canvas.getContext('2d');
  const left=$('clipStart'),right=$('clipEnd'),preview=$('listenRange'),save=$('saveClip');
  let item,buf,peaks,anchor,playing=false,saving=false,session=0;
  const sample=input=>Math.round(input.valueAsNumber*16000);
  function stop(){
    playing=false;preview.textContent='▶ Preview';player.stop();
  }
  function paint(){
    stop();
    const a=sample(left),b=sample(right),length=b-a;
    const valid=buf&&a>=0&&b<=buf.length&&length>=800&&length<=160000;
    preview.disabled=save.disabled=!valid||saving;
    left.disabled=right.disabled=!buf||saving;
    if(!buf)return;
    $('clipInfo').textContent=valid?((b-a)/16000).toFixed(3)+' s selected'+
        (item.word_size?' · Replaces the current word clip':''):'Select 0.05 to 10 seconds within the recording.';
    const w=canvas.width,h=canvas.height;
    ctx.clearRect(0,0,w,h);
    for(let x=0;x<w;x++){
      const within=x>=a*w/buf.length&&x<b*w/buf.length;
      if(within){ctx.fillStyle='#403823';ctx.fillRect(x,0,1,h)}
      const height=Math.max(2,peaks[x]*h*.94);
      ctx.fillStyle=within?'#ffdb84':'#7fb7c2';
      ctx.fillRect(x,(h-height)/2,1,height);
    }
  }
  function inputValue(n){return (n/16000).toFixed(3)}
  function range(a,b){
    left.value=inputValue(a);right.value=inputValue(b);
    if(buf&&sample(right)>buf.length)right.value=String(buf.duration);
    paint();
  }
  function pos(e){
    const r=canvas.getBoundingClientRect();
    return Math.round(Math.min(1,Math.max(0,(e.clientX-r.left)/r.width))*buf.length);
  }
  canvas.onpointerdown=e=>{
    if(!buf||saving||e.button!==0)return;
    canvas.setPointerCapture(e.pointerId);anchor=pos(e);
  };
  canvas.onpointermove=e=>{
    if(anchor==null||!buf||saving)return;
    const now=pos(e);
    range(Math.min(anchor,now),Math.max(anchor,now));
  };
  canvas.onlostpointercapture=()=>{anchor=null};
  left.oninput=right.oninput=paint;
  preview.onclick=async()=>{
    if(playing)return stop();
    playing=true;preview.textContent='■ Stop';
    try{await player.preview(buf,sample(left),sample(right),stop)}
    catch(e){stop();$('clipError').textContent=e.message}
  };
  dialog.oncancel=e=>{if(saving)e.preventDefault()};
  $('cancelClip').onclick=()=>dialog.close();
  dialog.onclose=()=>{session++;stop();buf=peaks=item=anchor=null};
  $('trimWord').onclick=async()=>{
    if(!active?.word||!active.size||busy)return;
    const id=++session;
    item=active;buf=null;paint();
    $('clipSentence').textContent=item.word+' · '+item.sentence;
    $('clipInfo').textContent='Loading sentence…';$('clipError').textContent=$('duration').textContent='';
    left.value=right.value='';ctx.clearRect(0,0,canvas.width,canvas.height);
    dialog.showModal();
    try{
      const [audio,bounds]=await Promise.all([
        player.decode(item,'sentence',()=>session!==id),
        call('bounds',{refs:[[item.id,item.ref]]})
      ]);
      if(id!==session||!dialog.open)return;
      buf=audio;
      const data=buf.getChannelData(0);
      peaks=new Float32Array(canvas.width);
      for(let i=0;i<data.length;i++){
        const x=Math.floor(i*canvas.width/data.length);
        peaks[x]=Math.max(peaks[x],Math.abs(data[i]));
      }
      $('duration').textContent=buf.duration.toFixed(3)+' s';
      range(bounds.start,bounds.end);
    }catch(e){if(session===id){$('clipInfo').textContent='';$('clipError').textContent=e.message}}
  };
  save.onclick=async()=>{
    if(saving||save.disabled)return;
    saving=true;$('cancelClip').disabled=true;paint();
    const id=item.id;
    try{
      const result=await call('trim',{refs:[[id,item.ref]],start:sample(left),end:sample(right)});
      selected.delete(id);dialog.close();
      await load(page.page,id);message(result.message);
    }catch(e){$('clipError').textContent=e.message}
    finally{saving=false;$('cancelClip').disabled=false;if(dialog.open)paint()}
  };
})();
