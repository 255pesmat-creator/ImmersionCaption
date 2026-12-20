chrome.runtime.onConnect.addListener(port=>{
  if(port.name!=='captions'||!port.sender.tab||new URL(port.sender.url).searchParams.get('v')!==target)return;
  const socket=new WebSocket(endpoint);
  const keep=setInterval(()=>{if(socket.readyState===1)socket.send('{}')},20000);
  socket.onmessage=e=>port.postMessage(JSON.parse(e.data));
  port.onMessage.addListener(msg=>{
    if(socket.readyState===1)socket.send(JSON.stringify(msg));
  });
  port.onDisconnect.addListener(()=>socket.close());
  socket.onclose=()=>{clearInterval(keep);port.disconnect()};
});
