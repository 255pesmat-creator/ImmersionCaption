/* Only the active video element. No microphone, tab mix or playback routing. */
function sentenceBuffer(initial){
  const hz=16000, capacity=20*hz;
  let enabled=initial===true, video, stream, reader, ring, end=0, count=0, cursor=0;
  let retry=0, scratch, pending=[], status;
  function report(text){
    if(status&&status.textContent!==text)status.textContent=text;
  }
  function clear(){
    count=cursor=end=0;
    ring?.fill(0);
    for(const item of pending.splice(0))item.finish(null);
  }
  function close(){
    const old=reader;
    reader=null;
    old?.cancel().catch(()=>{});
    stream?.getTracks().forEach(t=>t.stop());
    stream=ring=scratch=null;
    if(video)for(const event of events)video.removeEventListener(event,reset);
    video=null;
    clear();
  }
  const events=['seeking','ratechange','emptied','loadstart'];
  function reset(){close();retry=0}
  function valid(v){
    return v.isConnected&&!v.seeking&&v.playbackRate===1&&!v.mediaKeys&&
      !v.closest('.ad-showing,.ad-interrupting');
  }
  function extract(a,b){
    const length=Math.round((b-a)*hz);
    const start=Math.round((end-a)*hz);
    if(length<=0||start<length||start>count)return null;
    const clip=new Int16Array(length);
    let peak=0;
    for(let j=0;j<length;j++){
      const sample=ring[(cursor-start+j+capacity)%capacity];
      clip[j]=sample;
      peak=Math.max(peak,Math.abs(sample));
    }
    if(peak<4)return null;
    const bytes=new Uint8Array(clip.buffer);
    let raw='';
    for(let j=0;j<bytes.length;j+=8192)raw+=String.fromCharCode(...bytes.subarray(j,j+8192));
    return btoa(raw);
  }
  function append(frame,now){
    const n=frame.numberOfFrames, rate=frame.sampleRate;
    const size=Math.round(n*hz/rate);
    const predicted=end+size/hz;
    if(count&&Math.abs(predicted-now)>.18)clear();
    // Anchor once per continuous run so a later Save yields the same samples.
    end=count?predicted:now;
    if(!scratch||scratch.length!==n)scratch=new Float32Array(n);
    frame.copyTo(scratch,{planeIndex:0,format:'f32-planar'});
    // Average source samples into mono 16 kHz bins without allocating per frame.
    for(let i=0,j=0;i<size;i++){
      const stop=Math.round((i+1)*n/size),start=j;
      let sum=0;
      while(j<stop)sum+=scratch[j++];
      ring[cursor]=Math.max(-32768,Math.min(32767,Math.round(sum*32767/(stop-start))));
      cursor=(cursor+1)%capacity;
    }
    count=Math.min(capacity,count+size);
    for(let i=pending.length-1;i>=0;i--){
      const item=pending[i];
      if(end>=item.b){
        pending.splice(i,1);
        item.finish(extract(item.a,item.b));
      }
    }
  }
  async function pump(v,source){
    try{
      while(reader===source){
        const {value,done}=await source.read();
        if(done)break;
        try{
          if(reader!==source||!valid(v))break;
          if(!v.paused&&v.readyState>=3)append(value,v.currentTime);
        }finally{value.close()}
      }
    }catch{/* Unavailable player or track. Text saving remains available. */}
    finally{if(reader===source){close();retry=performance.now()+3000}}
  }
  function tick(v){
    if(!enabled)return;
    if(video&&video!==v)reset();
    if(!v||!valid(v)){
      if(video)reset();
      report(v?.playbackRate!==1?'Audio needs normal speed (1×).':'Waiting for available video audio.');
      return;
    }
    if(reader){
      report(count?'Buffering locally · '+Math.floor(count/hz)+' of 20 s':'Waiting for audio…');
      return;
    }
    if(v.paused||v.readyState<3){report('Play to start buffering.');return}
    if(performance.now()<retry){report('Audio unavailable · saving text only.');return}
    try{
      video=v;
      for(const event of events)v.addEventListener(event,reset);
      stream=v.captureStream();
      stream.getVideoTracks().forEach(t=>t.stop());
      stream.onaddtrack=e=>{if(e.track.kind==='video')e.track.stop()};
      const track=stream.getAudioTracks()[0];
      reader=new MediaStreamTrackProcessor({track,maxBufferSize:3}).readable.getReader();
      ring=new Int16Array(capacity);
      pump(v,reader);
    }catch{close();retry=performance.now()+5000}
  }
  function problem([a,b]){
    if(!enabled)return 'Audio off · enable Save sentence audio in Learning';
    if(b-a>20)return 'Caption exceeds the 20-second audio buffer';
    if(!video||!valid(video)||!count)return 'No audio buffered · play at 1× before saving';
    if(a<end-count/hz)return 'Missed the start · replay from before this caption and save again';
    if(pending.length>=16)return 'Too many pending saves · let playback continue';
    return '';
  }
  function request([a,b],finish){
    if(problem([a,b]))return false;
    if(end>=b)finish(extract(a,b));
    else pending.push({a,b,finish});
    return true;
  }
  function set(value){
    enabled=value===true;
    if(!enabled)reset();
    report(enabled?'Waiting for audio…':'Off · text only');
  }
  return {tick,request,problem,close,set,get enabled(){return enabled},bind(el){status=el;set(enabled)}};
}
