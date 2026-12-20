/* PCM is pulled for one entry only. Discard late chunks after a stop or selection change. */
const player=(()=>{
  const buttons={word:$('playWord'),sentence:$('playSentence')};
  let audio,source,current,serial=0,row;
  function paint(){
    for(const [kind,b] of Object.entries(buttons)){
      const available=!!row?.[kind==='word'?'word_size':'size'];
      b.disabled=!available;
      b.title=available?'Play or stop the saved recording':'No '+kind+' audio saved';
      b.textContent=(current===kind?'■ Stop ':'▶ Play ')+kind;
      b.setAttribute('aria-pressed',String(current===kind));
    }
  }
  function stop(){
    serial++;
    if(source){source.onended=null;source.stop();source.disconnect();source=null}
    current=null;paint();
    if(audio?.state==='running')audio.suspend().catch(()=>{});
  }
  async function decode(entry,kind,cancelled){
      audio??=new AudioContext();
      const size=entry[kind==='word'?'word_size':'size'];
      const buf=audio.createBuffer(1,size/2,16000),channel=buf.getChannelData(0);
      let offset=0;
      while(offset<size){
        const part=await call('audio',{kind,offset,id:entry.id,uid:entry.entry_uid,revision:entry.revision});
        if(cancelled())return;
        const raw=atob(part.pcm);
        if(!raw.length||raw.length%2||part.size!==size)throw Error('Recording changed. Refresh Saved.');
        for(let j=0;j<raw.length;j+=2){
          const n=raw.charCodeAt(j)|(raw.charCodeAt(j+1)<<8);
          channel[(offset+j)/2]=(n>=32768?n-65536:n)/32768;
        }
        offset+=raw.length;
      }
      return buf;
  }
  function start(buf,offset,duration,seq,done){
    source=audio.createBufferSource();source.buffer=buf;source.connect(audio.destination);
    source.onended=()=>{if(seq===serial){stop();done?.()}};
    source.start(0,offset,duration);
  }
  async function preview(buf,startSample,endSample,done){
    stop();
    const seq=serial;
    await audio.resume();
    if(seq===serial)start(buf,startSample/16000,(endSample-startSample)/16000,seq,done);
  }
  async function play(kind){
    const cancel=current===kind;
    stop();
    if(cancel||!row)return;
    const seq=serial,entry=row;
    current=kind;paint();message('');
    try{
      audio??=new AudioContext();
      await audio.resume();
      if(seq!==serial)return;
      const buf=await decode(entry,kind,()=>seq!==serial);
      if(seq!==serial)return;
      start(buf,0,buf.duration,seq);
    }catch(e){if(seq===serial){stop();message(e.message)}}
  }
  for(const [kind,b] of Object.entries(buttons))b.onclick=()=>play(kind);
  window.addEventListener('pagehide',()=>{stop();audio?.close();audio=null});
  return {stop,play,decode,preview,bind(next){
    if(row?.ref!==next?.ref)stop();
    row=next;paint();
  }};
})();
