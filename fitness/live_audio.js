"use strict";
const $=id=>document.getElementById(id);
const CHANGO=document.body.dataset.profile==="chango";
// Anonymous short-lived position tracks; no images, identities, descriptors or persistence.
class FitnessAudience {
  constructor(){this.reset();}
  reset(){this.tracks=[];this.nextId=1;this.count=0;this.candidate=0;this.since=0;}
  update(now,boxes,w,h){
    if(!(w>0&&h>0))return {count:this.count,near:false};
    const detections=boxes.filter(b=>b&&[b.originX,b.originY,b.width,b.height].every(Number.isFinite)&&b.width/w>=.045&&b.height/h>=.055).map(b=>({x:(b.originX+b.width/2)/w,y:(b.originY+b.height/2)/h,size:b.width/w})).filter(b=>b.x>=.02&&b.x<=.98&&b.y>=0&&b.y<=1).slice(0,12);
    this.tracks=this.tracks.filter(t=>now-t.last<=1250);
    const edges=[];
    for(const t of this.tracks)for(let i=0;i<detections.length;i++){
      const b=detections[i],d=Math.hypot(t.x-b.x,t.y-b.y);
      if(d<.14&&b.size/t.size>.45&&b.size/t.size<2.2)edges.push({t,i,d});
    }
    edges.sort((a,b)=>a.d-b.d);
    const used=new Set(),matched=new Set();
    for(const {t,i} of edges){
      if(used.has(i)||matched.has(t.id))continue;
      Object.assign(t,detections[i],{last:now,hits:t.hits+1});used.add(i);matched.add(t.id);
    }
    for(let i=0;i<detections.length;i++)if(!used.has(i))this.tracks.push({...detections[i],id:this.nextId++,last:now,first:now,hits:1});
    const stable=this.tracks.filter(t=>t.hits>=2&&now-t.first>=250);
    const observed=Math.min(12,stable.length);
    if(observed!==this.candidate){this.candidate=observed;this.since=now;}
    if(now-this.since>=(observed>this.count?500:1100))this.count=observed;
    const near=stable.some(t=>now-t.last<=500&&t.size>=.085);
    return {count:this.count,near};
  }
}
const fitnessAudience=new FitnessAudience();
let closingTurn=false,closedTurn=false,closeDrain=null,finalNotice=false;
let audienceGroup=false,audienceCandidate=false,audienceSince=0,audienceSent=false,audienceLastSent=0;
function syncAudience(now){if(inviteActive||!ready||!socket||socket.readyState!==1||closingTurn||playing.size||audienceSent===audienceGroup||now-audienceLastSent<4500)return;socket.send(JSON.stringify({type:"audience",group:audienceGroup}));audienceSent=audienceGroup;audienceLastSent=now;}
function endChangoIfReady(){if(CHANGO&&finalNotice&&!playing.size){clearTimeout(closeDrain);closeDrain=setTimeout(()=>finish("¡Gracias! Que pase la siguiente persona."),250);}}
let paired=false;
let inviteActive=false,inviteAt=0,showCompleted=0,showSince=0,showVolume=1,showGain=null;
let showGesture="none",showGestureUntil=0;
function scheduleInvite(){inviteAt=performance.now()+20000+Math.random()*15000;}
function showExpression(gesture){showGesture=gesture;showGestureUntil=performance.now()+1800;}
function refreshShow(){if(!CHANGO)return;const elapsed=showSince?Math.floor((performance.now()-showSince)/1000):0;$("showCount").textContent=String(showCompleted);$("showTime").textContent=String(Math.floor(elapsed/60)).padStart(2,"0")+":"+String(elapsed%60).padStart(2,"0");}
let standbyAudio=null, micInput=null, micMute=null;
const workletLoaded=new WeakSet();
let ctx=null, stream=null, socket=null, worklet=null, ready=false, generation=0, next=0, playing=new Set(), timer=null;
function state(text,mode="idle"){$("status").textContent=text;document.body.dataset.state=mode;}
let changoAnalyser=null;
let changoFrames=[];
const CHANGO_LEAD=.55;
let dropTurn=false;
const MAX_QUEUED_AUDIO=45;
function clearAudio(){for(const s of playing){s.onended=null;try{s.stop();}catch{}}playing.clear();changoFrames=[];next=ctx?ctx.currentTime:0;dropTurn=false;}
let enrollmentNonce=null,enrollmentTimer=null;
function hideEnrollment(){clearTimeout(enrollmentTimer);enrollmentNonce=null;$("enrollment").hidden=true;if($("bankQR")){$("bankQR").hidden=true;$("bankQRImage").removeAttribute("src");$("bankQRAmount").textContent="";$("bankQRBeneficiary").textContent="";}}
function finish(text="Atención finalizada"){
  if(CHANGO){if(!inviteActive&&finalNotice&&showSince)showCompleted++;inviteActive=false;showSince=0;showGesture="none";showGestureUntil=0;scheduleInvite();refreshShow();}
  closingTurn=false;closedTurn=false;finalNotice=false;clearTimeout(closeDrain);
  hideEnrollment();
  generation++;ready=false;clearTimeout(timer);clearAudio();
  const w=socket;socket=null;
  if(w){try{if(w.readyState===1)w.send("stop");w.close();}catch{}}
  if(worklet){worklet.port.onmessage=null;worklet.disconnect();worklet=null;}
  if(micInput){micInput.disconnect();micInput=null;}
  if(micMute){micMute.disconnect();micMute=null;}
  if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}
  if(changoAnalyser){try{changoAnalyser.disconnect();}catch{}changoAnalyser=null;}
  if(showGain){try{showGain.disconnect();}catch{}showGain=null;}
  if(ctx){if(ctx!==standbyAudio)ctx.close().catch(()=>{});ctx=null;}
  $("start").disabled=!paired;$("stop").disabled=true;state(text);
}
function play(bytes){
  if(!ctx||!bytes.byteLength||bytes.byteLength%2||dropTurn)return;
  // Gemini can produce several seconds of speech in a fraction of a second.
  // Queued playback duration is not network latency. Never close a live session for this.
  if(Math.max(0,next-ctx.currentTime)+bytes.byteLength/48000>MAX_QUEUED_AUDIO){dropTurn=true;return;}
  const dv=new DataView(bytes),b=ctx.createBuffer(1,bytes.byteLength/2,24000),ch=b.getChannelData(0);
  for(let i=0;i<ch.length;i++)ch[i]=dv.getInt16(i*2,true)/32768;
  const source=ctx.createBufferSource();source.buffer=b;
  if(CHANGO){if(!changoAnalyser){changoAnalyser=ctx.createAnalyser();changoAnalyser.fftSize=256;showGain=ctx.createGain();showGain.gain.value=showVolume;changoAnalyser.connect(showGain);showGain.connect(ctx.destination);}source.connect(changoAnalyser);}else source.connect(ctx.destination);
  playing.add(source);source.onended=()=>{if(!playing.delete(source))return;if(!playing.size&&ready&&!closingTurn)state("Escuchando","listening");endChangoIfReady();};
  if(CHANGO){
    // Buffer the first sound briefly so visual frames can travel to the LED before playback.
    if(next<ctx.currentTime+.025)next=ctx.currentTime+CHANGO_LEAD;
    changoFrames=changoFrames.filter(x=>x.at>=ctx.currentTime-.3);
    for(const shape of window.changoShapes(ch,24000)){
      changoFrames.push({at:next+shape.offset,a:shape.a,r:shape.r});
    }
  }else next=Math.max(next,ctx.currentTime+.035);
  source.start(next);next+=b.duration;state("Hablando","speaking");
}
async function start(invitation=false){
  if(ctx)return;
  if(!paired){state("Dispositivo pendiente de activación.");return;}
  if(CHANGO){inviteActive=invitation;showSince=invitation?0:performance.now();showGesture="none";refreshShow();}
  $("start").disabled=true;$("stop").disabled=false;
  const id=++generation;state("Conectando…");
  try{
    ctx=standbyAudio||new AudioContext();await ctx.resume();
    if(id!==generation)return;
    if(ctx.sampleRate<16000)throw Error("sample rate");
    if(!invitation){
    const media=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:true},video:false});
    if(id!==generation){media.getTracks().forEach(t=>t.stop());return;}
    stream=media;
    const audioContext=ctx;
    if(!workletLoaded.has(audioContext)){
      await audioContext.audioWorklet.addModule("worklet.js");
      workletLoaded.add(audioContext);
    }
    if(id!==generation)return;
    worklet=new AudioWorkletNode(ctx,"lukmi-capture");
    micInput=ctx.createMediaStreamSource(stream);micMute=ctx.createGain();
    micMute.gain.value=0;micInput.connect(worklet);worklet.connect(micMute);micMute.connect(ctx.destination);
    }
    const url=new URL("ws",location.href);url.protocol="wss:";if(CHANGO){url.searchParams.set("profile","chango");if(invitation)url.searchParams.set("mode","invite");}audienceSent=audienceGroup;audienceLastSent=performance.now();url.searchParams.set("group",audienceGroup?"1":"0");
    const w=new WebSocket(url);socket=w;w.binaryType="arraybuffer";

    w.onmessage=e=>{
      if(id!==generation)return;
      if(e.data instanceof ArrayBuffer){if(ready)play(e.data);return;}
      let d;try{d=JSON.parse(e.data);}catch{finish("Respuesta no válida");return;}
      if(d.type==="enrollment_proposal"){
        clearTimeout(enrollmentTimer);enrollmentNonce=d.nonce;
        $("enrollmentMessage").textContent=d.message;$("enrollment").hidden=false;
        $("enrollConfirm").hidden=false;$("enrollCancel").hidden=false;
        $("enrollConfirm").disabled=false;$("enrollCancel").disabled=false;
        enrollmentTimer=setTimeout(()=>hideEnrollment(),45000);
      }
      if(d.type==="enrollment_result"){
        hideEnrollment();$("enrollment").hidden=false;
        $("enrollmentMessage").textContent=d.message;
        $("enrollConfirm").hidden=true;$("enrollCancel").hidden=true;
        if(!CHANGO&&d.ok&&typeof d.qr==="string"&&d.qr.length<=350000&&Number.isInteger(d.amount_minor)&&d.amount_minor>0&&$("bankQR")){
          $("bankQRImage").src="data:image/png;base64,"+d.qr;
          $("bankQRAmount").textContent=(d.amount_minor/100).toFixed(2)+" Bs";
          $("bankQRBeneficiary").textContent=d.beneficiary||"";
          $("bankQR").hidden=false;
          enrollmentTimer=setTimeout(()=>hideEnrollment(),60000);
        }else enrollmentTimer=setTimeout(()=>hideEnrollment(),12000);
      }
      if(d.type==="ready"){ready=true;state(invitation?"Invitando al público":"Escuchando",invitation?"idle":"listening");}
      if(CHANGO&&d.type==="expression"&&["joy","surprise","think"].includes(d.gesture))showExpression(d.gesture);
      if(d.type==="interrupt"){clearAudio();state("Escuchando","listening");}
      if(d.type==="closing"&&CHANGO){closingTurn=true;closedTurn=false;state("Cerrando conversación…",playing.size?"speaking":"listening");}
      if(d.type==="turn"){dropTurn=false;if(CHANGO&&closingTurn)closedTurn=true;}
      if(d.type==="finish"){if(CHANGO){closingTurn=true;finalNotice=true;endChangoIfReady();}else finish("Tiempo de atención finalizado.");}
      if(d.type==="error")finish(d.message||"Error de conexión");
    };
    w.onerror=()=>{if(id===generation)finish("No se pudo conectar con la voz Live.");};
    w.onclose=()=>{if(id===generation){if(CHANGO&&finalNotice){endChangoIfReady();return;}finish(ready?"Atención finalizada":"Conexión rechazada o no disponible.");refresh(false);}};
    if(worklet)worklet.port.onmessage=e=>{
      if(id!==generation||!ready||w.readyState!==1||closingTurn)return;
      if(w.bufferedAmount>64000){finish("Conexión lenta. Vuelve a iniciar.");return;}
      w.send(e.data);
    };
    timer=setTimeout(()=>{if(id===generation)finish("Tiempo de atención finalizado.");},invitation?40000:CHANGO?175000:120000);
  }catch{if(id===generation)finish("No se pudo iniciar el micrófono o el audio.");}
}
async function refresh(show=true){
  try{
    const r=await fetch("status",{cache:"no-store",credentials:"same-origin"});
    if(!r.ok)throw Error();
    const data=await r.json();paired=data.paired===true;if(!CHANGO&&$("gymBrand"))$("gymBrand").textContent=data.gym_name||"LUKMI FITNESS";
    $("activation").hidden=paired;
    $("presence").disabled=!paired;
    $("start").disabled=!paired||!!ctx;
    if(show)state(paired?"Listo para iniciar":"Dispositivo pendiente de activación");
  }catch{paired=false;$("start").disabled=true;$("presence").disabled=true;if(show)state("No se pudo verificar el dispositivo.");}
}
async function boot(){
  const ticket=new URLSearchParams(location.hash.slice(1)).get("activate");
  if(ticket){
    history.replaceState(null,"",location.pathname+location.search);
    state("Activando dispositivo…");
    try{
      const r=await fetch("activate",{method:"POST",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({token:ticket})});
      if(!r.ok)throw Error();
      await refresh();
    }catch{await refresh(false);if(!paired)state("Enlace vencido o no disponible.");}
  }else await refresh();
}
boot();
$("start").onclick=()=>{if(CHANGO&&inviteActive){finish();latched=false;}if(presenceEnabled&&!detector)disablePresence();start();};$("stop").onclick=()=>finish();
window.addEventListener("pagehide",()=>{finish();disablePresence();});
document.addEventListener("visibilitychange",()=>{if(document.hidden){if(ctx)finish("Atención finalizada al ocultar la pantalla.");disablePresence();}});


// Local face presence only: no identification, images or video uploads.
const VISION="/lukmi-ai/v1/client/vision-assets/";
let visionGeneration=0, camera=null, detector=null, visionTimer=null, presenceEnabled=false;
let seenSince=null, absentSince=null, latched=false;
function presenceStep(now,visible,busy){
  const absenceMs=CHANGO?(busy?7000:1500):4000;
  // Check the elapsed gap before clearing it on the first returning frame.
  if(visible){
    if(CHANGO&&!busy&&absentSince!==null&&now-absentSince>=absenceMs){
      latched=false;
      seenSince=null;
    }
    absentSince=null;
    if(seenSince===null)seenSince=now;
    if(busy)latched=true;
    if(!latched&&!busy&&now-seenSince>=1000){latched=true;return "start";}
  }else{
    seenSince=null;
    if(absentSince===null)absentSince=now;
    if(now-absentSince>=absenceMs){
      latched=false;
      if(busy)return "finish";
    }
  }
  return "";
}
function disablePresence(){
  visionGeneration++;presenceEnabled=false;
  clearInterval(visionTimer);visionTimer=null;
  if(camera){camera.getTracks().forEach(t=>t.stop());camera=null;}
  if(detector){detector.close();detector=null;}
  $("camera").srcObject=null;
  $("camera").hidden=true;
  if(standbyAudio){
    const a=standbyAudio;standbyAudio=null;
    if(a!==ctx)a.close().catch(()=>{});
  }
  seenSince=null;absentSince=null;latched=false;
  fitnessAudience.reset();audienceGroup=false;audienceCandidate=false;audienceSince=0;if($("audienceCount"))$("audienceCount").textContent="—";if(CHANGO){window.changoLook=0;scheduleInvite();}
  $("presence").textContent="Activar modo recepción";
  $("presenceInfo").textContent="Cámara desactivada";
}
function visionDeadline(promise,ms,label){
  let timer;
  return Promise.race([promise,new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(label)),ms);})]).finally(()=>clearTimeout(timer));
}
async function enablePresence(){
  if(!paired||ctx||presenceEnabled)return;
  const id=++visionGeneration;
  presenceEnabled=true;
  $("presence").textContent="Desactivar modo recepción";
  let stage="audio";
  const info=$("presenceInfo");
  info.textContent="Preparando audio…";
  try{
    standbyAudio=new AudioContext();
    await visionDeadline(standbyAudio.resume(),5000,"audio");
    if(id!==visionGeneration)return;
    stage="permiso de cámara";info.textContent="Esperando permiso de cámara…";
    const pending=navigator.mediaDevices.getUserMedia({video:{facingMode:CHANGO?"user":($("cameraFacing")?.value||"user"),width:{ideal:CHANGO?320:640},height:{ideal:CHANGO?240:480}},audio:false});
    pending.then(m=>{if(id!==visionGeneration)m.getTracks().forEach(t=>t.stop());},()=>{});
    const media=await visionDeadline(pending,15000,"permiso");
    if(id!==visionGeneration){media.getTracks().forEach(t=>t.stop());return;}
    camera=media;
    const video=$("camera");video.hidden=false;video.muted=true;video.srcObject=camera;
    stage="video";info.textContent="Abriendo imagen de cámara…";
    await visionDeadline(video.play(),8000,"video");
    if(id!==visionGeneration)return;
    stage="biblioteca";info.textContent="Cargando detector local…";
    const {FaceDetector,FilesetResolver}=await visionDeadline(import(VISION+"vision_bundle.mjs"),12000,"biblioteca");
    if(id!==visionGeneration)return;
    stage="WASM";info.textContent="Preparando motor de visión…";
    const files=await visionDeadline(FilesetResolver.forVisionTasks(VISION+"wasm"),12000,"wasm");
    if(id!==visionGeneration)return;
    stage="modelo facial";info.textContent="Cargando modelo facial…";
    const loading=FaceDetector.createFromOptions(files,{baseOptions:{modelAssetPath:VISION+"face.tflite",delegate:"CPU"},runningMode:"VIDEO",minDetectionConfidence:.65});
    loading.then(d=>{if(id!==visionGeneration)d.close();},()=>{});
    const local=await visionDeadline(loading,20000,"modelo");
    if(id!==visionGeneration){local.close();return;}
    detector=local;
    if(CHANGO)scheduleInvite();
    $("presenceInfo").textContent="Recepción automática activa · buscando visitante";
    camera.getVideoTracks().forEach(t=>t.addEventListener("ended",()=>{if(id===visionGeneration){disablePresence();info.textContent="Cámara desconectada. Inicio manual disponible.";}}));
    let previous=-1;
    visionTimer=setInterval(()=>{
      if(id!==visionGeneration||!detector||video.readyState<2||video.currentTime===previous)return;
      previous=video.currentTime;
      try{
        const now=performance.now();
        const faces=detector.detectForVideo(video,now).detections;
        let visible=faces.some(d=>{
          const b=d.boundingBox;
          return b&&b.width/video.videoWidth>=.15&&Math.abs((b.originX+b.width/2)/video.videoWidth-.5)<=.33;
        });
        info.textContent=visible?"Visitante detectado":"Recepción automática activa · buscando visitante";
        if(!CHANGO){
          const a=fitnessAudience.update(now,faces.map(d=>d.boundingBox),video.videoWidth,video.videoHeight);
          audienceGroup=a.count>=2;
          visible=a.near||!!ctx&&a.count>0;
          $("audienceCount").textContent=String(a.count);
          info.textContent=a.count?(a.near?"Visitantes en recepción":"Personas acercándose")+" · "+a.count:"Recepción automática activa · buscando visitantes";
          syncAudience(now);
        }
        if(CHANGO){
          const participants=faces.map(d=>d.boundingBox).filter(b=>b&&b.width/video.videoWidth>=.11&&Math.abs((b.originX+b.width/2)/video.videoWidth-.5)<=.46);
          const group=participants.length>=2;
          if(group!==audienceCandidate){audienceCandidate=group;audienceSince=now;}
          if(participants.length&&now-audienceSince>=(ctx?1800:750))audienceGroup=audienceCandidate;
          if(!participants.length&&!ctx){audienceGroup=false;audienceCandidate=false;audienceSince=now;}
          const center=participants.length?participants.reduce((sum,b)=>sum+(b.originX+b.width/2)/video.videoWidth,0)/participants.length:.5;
          window.changoLook=Math.max(-1,Math.min(1,1-2*center));
          if(visible)info.textContent=audienceGroup?"Grupo detectado":"Visitante detectado";
          syncAudience(now);
        }
        if(CHANGO&&inviteActive&&visible){finish("Visitante detectado");latched=false;seenSince=null;absentSince=null;}
        const action=presenceStep(now,visible,!!ctx&&!(CHANGO&&inviteActive));
        if(CHANGO&&!ctx&&latched){
          info.textContent=visible?"Turno terminado · deja libre la zona o pulsa Siguiente":"Preparando siguiente turno…";
        }else if(CHANGO&&!ctx&&!visible){
          info.textContent="Listo · buscando visitante";
        }
        if(action==="start"&&paired){if(CHANGO&&audienceCandidate&&now-audienceSince>=500)audienceGroup=true;start();}
        if(action==="finish"&&!(CHANGO&&closingTurn&&playing.size))finish("Atención finalizada. Gracias por tu visita.");
        if(CHANGO){
          refreshShow();
          if(visible||ctx&&!inviteActive)scheduleInvite();
          if(!visible&&!ctx&&!latched&&paired&&$("showAuto").checked&&now>=inviteAt){scheduleInvite();start(true);}
        }
      }catch{
        disablePresence();
        $("presenceInfo").textContent="Detector no disponible. Usa el inicio manual.";
      }
    },250);
  }catch{
    if(id!==visionGeneration)return;
    disablePresence();
    $("presenceInfo").textContent="No se pudo iniciar: "+stage+". Inicio manual disponible.";
  }
}
$("presence").onclick=()=>{
  if(presenceEnabled){if(ctx)finish();disablePresence();}
  else enablePresence();
};

function decideEnrollment(confirm){
  if(!enrollmentNonce||!socket||socket.readyState!==1)return;
  $("enrollConfirm").disabled=true;$("enrollCancel").disabled=true;
  socket.send(JSON.stringify({type:confirm?"enroll_confirm":"enroll_cancel",nonce:enrollmentNonce}));
}
$("enrollConfirm").onclick=()=>decideEnrollment(true);
$("enrollCancel").onclick=()=>decideEnrollment(false);

if(CHANGO){
  $("showAuto").onchange=()=>{if(!$("showAuto").checked&&inviteActive)finish();scheduleInvite();};
  $("showVolume").oninput=e=>{showVolume=Number(e.target.value)/100;if(showGain)showGain.gain.value=showVolume;};
  const fs=$("fullscreen");
  fs.onclick=async()=>{try{if(!document.fullscreenElement){await document.documentElement.requestFullscreen();}else await document.exitFullscreen();}catch{state("Usa pantalla completa del navegador.");}};
  $("nextVisitor").onclick=()=>{if(ctx)finish("¡Gracias! Siguiente persona.");latched=false;seenSince=null;absentSince=null;};
  document.addEventListener("keydown",e=>{if(e.key==="Escape"&&ctx)finish();if(e.key==="n"||e.key==="N")$("nextVisitor").click();});
}

if(CHANGO){window.changoMeter=()=>{if(!changoAnalyser||!playing.size)return 0;const data=new Float32Array(changoAnalyser.fftSize);changoAnalyser.getFloatTimeDomainData(data);return Math.min(1,Math.sqrt(data.reduce((sum,x)=>sum+x*x,0)/data.length)*5);};}

if(CHANGO){
  // Only geometry and scheduling metadata leave the tablet; never PCM.
  window.changoTimeline=(clockOffset)=>{
    if(!ctx||!playing.size)return [];
    const now=performance.now(), current=ctx.currentTime;
    let mapAt=t=>now+(t-current+Math.min(.25,ctx.outputLatency||ctx.baseLatency||0))*1000;
    if(ctx.getOutputTimestamp){
      const stamp=ctx.getOutputTimestamp();
      if(stamp&&stamp.performanceTime>0&&Number.isFinite(stamp.contextTime)&&Math.abs(now-stamp.performanceTime)<1500)
        mapAt=t=>stamp.performanceTime+(t-stamp.contextTime)*1000;
    }
    changoFrames=changoFrames.filter(x=>x.at>=current-.35);
    return changoFrames.map(x=>({t:Math.round(mapAt(x.at)+clockOffset),a:x.a,r:x.r}))
      .filter(x=>x.t>=now+clockOffset-100&&x.t<=now+clockOffset+950).slice(0,60);
  };
}
