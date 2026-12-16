"use strict";
const $=id=>document.getElementById(id);
let active=false,ctx=null,ws=null,stream=null,generation=0,ready=false,next=0,playing=new Set(),timer=null,analyser=null,raf=0;
const smile="M 5 20 Q 100 76 195 20 Q 100 114 5 20 Z";
function state(s,m="idle"){$("status").textContent=s;document.body.dataset.state=m;}
function animate(){if(!ctx||!analyser)return;const b=new Float32Array(analyser.fftSize);analyser.getFloatTimeDomainData(b);let sum=0;for(const x of b)sum+=x*x;const a=Math.min(1,Math.sqrt(sum/b.length)*5);
if(playing.size&&a>.025){const h=12+65*a,w=70-18*a;$("mouth").setAttribute("d",`M ${100-w} 40 Q 100 ${40-h/2} ${100+w} 40 Q 100 ${40+h} ${100-w} 40 Z`);}else $("mouth").setAttribute("d",smile);raf=requestAnimationFrame(animate);}
function clearAudio(){for(const p of playing){try{p.stop()}catch{}}playing.clear();next=ctx?ctx.currentTime:0;$("mouth").setAttribute("d",smile);}
function finish(msg="Toca la cara para conversar"){generation++;ready=false;clearTimeout(timer);cancelAnimationFrame(raf);clearAudio();if(ws){try{ws.close()}catch{}ws=null;}if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}if(ctx){ctx.close().catch(()=>{});ctx=null;}analyser=null;$("face").disabled=!active;state(msg);}
async function start(){if(!active||ctx)return;const id=++generation;state("Conectando…","connecting");try{
ctx=new AudioContext();await ctx.resume();if(id!==generation)return;const a=ctx;analyser=a.createAnalyser();analyser.fftSize=256;analyser.connect(a.destination);animate();
const media=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});if(id!==generation){media.getTracks().forEach(t=>t.stop());return;}stream=media;await a.audioWorklet.addModule("worklet.js");if(id!==generation)return;
const w=new AudioWorkletNode(a,"lukmi-capture"),src=a.createMediaStreamSource(media),mute=a.createGain();mute.gain.value=0;src.connect(w);w.connect(mute);mute.connect(a.destination);
const url=new URL("ws",location.href);url.protocol="wss:";const s=new WebSocket(url);ws=s;s.binaryType="arraybuffer";
w.port.onmessage=e=>{if(id===generation&&ready&&s.readyState===1){if(s.bufferedAmount>64000){finish("Conexión lenta. Toca para reintentar.");return;}s.send(e.data);}};
s.onmessage=e=>{if(id!==generation)return;if(e.data instanceof ArrayBuffer){const view=new DataView(e.data),b=a.createBuffer(1,view.byteLength/2,24000),out=b.getChannelData(0);for(let i=0;i<out.length;i++)out[i]=view.getInt16(i*2,true)/32768;const p=a.createBufferSource();p.buffer=b;p.connect(analyser);playing.add(p);p.onended=()=>{playing.delete(p);if(id===generation&&!playing.size)state("Escuchando","listening");};next=Math.max(next,a.currentTime+.04);p.start(next);next+=b.duration;state("Hablando","speaking");return;}
const d=JSON.parse(e.data);if(d.type==="ready"){ready=true;state("Escuchando","listening");}if(d.type==="interrupt"){clearAudio();state("Escuchando","listening");}if(d.type==="error")finish("Voz no disponible. Toca para reintentar.");};
s.onclose=()=>{if(id===generation)finish();};s.onerror=()=>{if(id===generation)finish("Voz no disponible. Toca para reintentar.");};timer=setTimeout(()=>{if(id===generation)finish();},180000);
}catch{if(id===generation)finish("Revisa el permiso del micrófono y vuelve a tocar.");}}
$("face").onclick=()=>ctx?finish():start();addEventListener("keydown",e=>{if(e.key==="Escape"&&ctx)finish();});addEventListener("pagehide",()=>finish());
(async()=>{try{const token=new URLSearchParams(location.hash.slice(1)).get("activate");if(token){history.replaceState(null,"",location.pathname);await fetch("activate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({token})});}const r=await fetch("status",{cache:"no-store"}),d=await r.json();active=d.active===true;$("face").disabled=!active;state(active?"Toca la cara para conversar · audio enviado al proveedor de voz":"Abre el enlace privado de activación.");}catch{state("No se pudo verificar la demo.");}})();
