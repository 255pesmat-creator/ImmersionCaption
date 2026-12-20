/* Session-local audio and playback ownership. No audio context until Listen. */
function wordPlayback(target,port,status){
  let context,clip,owned=null,serial=0,closing=false;
  function cancelPause(){
    if(!owned)return;
    owned.removeEventListener('play',cancelPause);
    owned.removeEventListener('seeking',cancelPause);
    owned=null;
  }
  function pause(video){
    if(!video||video.paused||video.ended||video.seeking||video.closest('.ad-showing'))return;
    cancelPause();
    owned=video;
    video.addEventListener('play',cancelPause);
    video.addEventListener('seeking',cancelPause);
    video.pause();
  }
  function release(){
    const v=owned;
    cancelPause();
    if(v?.paused&&v.isConnected&&!v.ended&&!v.seeking&&!v.closest('.ad-showing')&&
       new URL(location.href).searchParams.get('v')===target)
      v.play().catch(()=>{});
  }
  function listen(at){
    try{
      context??=new AudioContext();
      context.resume().catch(()=>status('Playback blocked'));
      clip?.stop();clip=null;
      status('Loading…');
      port.postMessage({...at,listen:at.offset,request:++serial});
    }catch{status('Playback unavailable')}
  }
  function receive(msg){
    if(closing||msg.request!==serial)return;
    if(msg.error){status(msg.error);context.suspend().catch(()=>{});return}
    try{
      const raw=Uint8Array.from(atob(msg.pcm),c=>c.charCodeAt(0));
      const pcm=new Int16Array(raw.buffer);
      const buffer=context.createBuffer(1,pcm.length,msg.rate);
      const channel=buffer.getChannelData(0);
      for(let i=0;i<pcm.length;i++)channel[i]=pcm[i]/32768;
      const node=context.createBufferSource();
      node.buffer=buffer;
      node.connect(context.destination);
      clip=node;
      node.onended=()=>{
        node.disconnect();
        if(clip===node){clip=null;status(msg.source);if(!closing)context.suspend().catch(()=>{})}
      };
      node.start();
      status('Playing · '+msg.source);
    }catch{status('Playback unavailable')}
  }
  function close(){
    closing=true;release();clip?.stop();context?.close().catch(()=>{});
  }
  return {pause,release,listen,receive,close,cancelPause};
}
