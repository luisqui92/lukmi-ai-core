"use strict";
const $=id=>document.getElementById(id);
let paired=false;
let ctx=null, stream=null, socket=null, worklet=null, ready=false, generation=0, next=0, playing=new Set(), timer=null;
function state(text,mode="idle"){$("status").textContent=text;document.body.dataset.state=mode;}
let dropTurn=false;
const MAX_QUEUED_AUDIO=45;
function clearAudio(){for(const s of playing){s.onended=null;try{s.stop();}catch{}}playing.clear();next=ctx?ctx.currentTime:0;dropTurn=false;}
function finish(text="Atención finalizada"){
  generation++;ready=false;clearTimeout(timer);clearAudio();
  const w=socket;socket=null;
  if(w){try{if(w.readyState===1)w.send("stop");w.close();}catch{}}
  if(worklet){worklet.port.onmessage=null;worklet.disconnect();worklet=null;}
  if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}
  if(ctx){ctx.close().catch(()=>{});ctx=null;}
  $("start").disabled=!paired;$("stop").disabled=true;state(text);
}
function play(bytes){
  if(!ctx||!bytes.byteLength||bytes.byteLength%2||dropTurn)return;
  // Gemini can produce several seconds of speech in a fraction of a second.
  // Queued playback duration is not network latency. Never close a live session for this.
  if(Math.max(0,next-ctx.currentTime)+bytes.byteLength/48000>MAX_QUEUED_AUDIO){dropTurn=true;return;}
  const dv=new DataView(bytes),b=ctx.createBuffer(1,bytes.byteLength/2,24000),ch=b.getChannelData(0);
  for(let i=0;i<ch.length;i++)ch[i]=dv.getInt16(i*2,true)/32768;
  const source=ctx.createBufferSource();source.buffer=b;source.connect(ctx.destination);
  playing.add(source);source.onended=()=>{if(!playing.delete(source))return;if(!playing.size&&ready)state("Escuchando","listening");};
  next=Math.max(next,ctx.currentTime+.035);source.start(next);next+=b.duration;state("Hablando","speaking");
}
async function start(){
  if(ctx)return;
  if(!paired){state("Dispositivo pendiente de activación.");return;}
  $("start").disabled=true;$("stop").disabled=false;
  const id=++generation;state("Conectando…");
  try{
    ctx=new AudioContext();await ctx.resume();
    if(id!==generation)return;
    if(ctx.sampleRate<16000)throw Error("sample rate");
    const media=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
    if(id!==generation){media.getTracks().forEach(t=>t.stop());return;}
    stream=media;
    await ctx.audioWorklet.addModule("worklet.js");
    if(id!==generation)return;
    worklet=new AudioWorkletNode(ctx,"lukmi-capture");
    const input=ctx.createMediaStreamSource(stream), mute=ctx.createGain();
    mute.gain.value=0;input.connect(worklet);worklet.connect(mute);mute.connect(ctx.destination);
    const url=new URL("ws",location.href);url.protocol="wss:";
    const w=new WebSocket(url);socket=w;w.binaryType="arraybuffer";

    w.onmessage=e=>{
      if(id!==generation)return;
      if(e.data instanceof ArrayBuffer){if(ready)play(e.data);return;}
      let d;try{d=JSON.parse(e.data);}catch{finish("Respuesta no válida");return;}
      if(d.type==="ready"){ready=true;state("Escuchando","listening");}
      if(d.type==="interrupt"){clearAudio();state("Escuchando","listening");}
      if(d.type==="turn"){dropTurn=false;}
      if(d.type==="finish")finish("Tiempo de atención finalizado.");
      if(d.type==="error")finish(d.message||"Error de conexión");
    };
    w.onerror=()=>{if(id===generation)finish("No se pudo conectar con la voz Live.");};
    w.onclose=()=>{if(id===generation){finish(ready?"Atención finalizada":"Conexión rechazada o no disponible.");refresh(false);}};
    worklet.port.onmessage=e=>{
      if(id!==generation||!ready||w.readyState!==1)return;
      if(w.bufferedAmount>64000){finish("Conexión lenta. Vuelve a iniciar.");return;}
      w.send(e.data);
    };
    timer=setTimeout(()=>{if(id===generation)finish("Tiempo de atención finalizado.");},120000);
  }catch{if(id===generation)finish("No se pudo iniciar el micrófono o el audio.");}
}
async function refresh(show=true){
  try{
    const r=await fetch("status",{cache:"no-store",credentials:"same-origin"});
    if(!r.ok)throw Error();
    paired=(await r.json()).paired===true;
    $("activation").hidden=paired;
    $("start").disabled=!paired||!!ctx;
    if(show)state(paired?"Listo para iniciar":"Dispositivo pendiente de activación");
  }catch{paired=false;$("start").disabled=true;if(show)state("No se pudo verificar el dispositivo.");}
}
async function boot(){
  const ticket=new URLSearchParams(location.hash.slice(1)).get("activate");
  if(ticket){
    history.replaceState(null,"",location.pathname);
    state("Activando dispositivo…");
    try{
      const r=await fetch("activate",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({token:ticket})});
      if(!r.ok)throw Error();
      await refresh();
    }catch{await refresh(false);if(!paired)state("Enlace vencido o no disponible.");}
  }else await refresh();
}
boot();
$("start").onclick=start;$("stop").onclick=()=>finish();
window.addEventListener("pagehide",()=>{finish();});
document.addEventListener("visibilitychange",()=>{if(document.hidden&&ctx)finish("Atención finalizada al ocultar la pantalla.");});
