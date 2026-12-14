"use strict";
const $=id=>document.getElementById(id);
const status=t=>$("status").textContent=t;
let scope="",stream=null,models=null,busy=false,generation=0;
const ttl=24*3600*1000, prefix="atletika-face-pilot-v1:";
function stop(){if(stream){stream.getTracks().forEach(t=>t.stop());stream=null;}$("video").srcObject=null;$("video").hidden=true;}
function ref(){const r=$("ref").value.trim();if(!/^[A-Za-z0-9_-]{1,64}$/.test(r))throw Error("Introduce tu código de socio.");return r;}
function storeKey(r){if(!scope)throw Error("Tablet no activada.");return prefix+scope+":"+r;}
function purge(){for(let i=localStorage.length-1;i>=0;i--){const k=localStorage.key(i);if(k&&k.startsWith(prefix)){try{const x=JSON.parse(localStorage.getItem(k));if(!x||x.expires<=Date.now())localStorage.removeItem(k);}catch{localStorage.removeItem(k);}}}}
async function api(path,body){const res=await fetch(path,{method:body?"POST":"GET",credentials:"same-origin",cache:"no-store",headers:{"Content-Type":"application/json"},body:body?JSON.stringify(body):undefined});const data=await res.json();if(!res.ok)throw Error(typeof data.detail==="string"?data.detail:"Operación no disponible.");return data;}
async function load(){if(!window.faceapi)throw Error("Motor facial no instalado. Usa ingreso sin cámara.");if(!models)models=Promise.all([faceapi.nets.tinyFaceDetector.loadFromUri("assets"),faceapi.nets.faceLandmark68TinyNet.loadFromUri("assets"),faceapi.nets.faceRecognitionNet.loadFromUri("assets")]).catch(e=>{models=null;throw e;});await models;}
async function capture(id){status("Preparando cámara y motor local…");await load();if(id!==generation)throw Error("Operación cancelada");const media=await navigator.mediaDevices.getUserMedia({video:{facingMode:"user",width:{ideal:640},height:{ideal:480}},audio:false});if(id!==generation){media.getTracks().forEach(t=>t.stop());throw Error("Operación cancelada");}stream=media;const v=$("video");v.hidden=false;v.srcObject=stream;await v.play();await new Promise(r=>setTimeout(r,700));status("Mira de frente. Solo una persona en la cámara.");let samples=[];for(let i=0;i<3;i++){if(id!==generation)throw Error("Operación cancelada");const faces=await faceapi.detectAllFaces(v,new faceapi.TinyFaceDetectorOptions({inputSize:224,scoreThreshold:.65})).withFaceLandmarks(true).withFaceDescriptors();if(faces.length!==1)throw Error("Debe haber exactamente un rostro visible. Intenta con buena luz.");const b=faces[0].detection.box;if(b.width/v.videoWidth<.23)throw Error("Acércate un poco a la cámara.");samples.push(Array.from(faces[0].descriptor));await new Promise(r=>setTimeout(r,350));}return samples;}
function dist(a,b){return Math.sqrt(a.reduce((s,x,i)=>s+(x-b[i])**2,0));}
function valid(v){return Array.isArray(v)&&v.length===128&&v.every(Number.isFinite);}
async function operation(fn){if(busy||autoRunning)return;busy=true;const id=++generation;for(const b of document.querySelectorAll("button"))b.disabled=true;try{await fn(id);}catch(e){if(id===generation)status(e.message||"No se completó la operación. Usa recepción.");}finally{stop();busy=false;for(const b of document.querySelectorAll("button"))b.disabled=false;}}
$("enroll").onclick=()=>operation(async id=>{const r=ref(),key=storeKey(r),code=$("ticket").value.trim();$("ticket").value="";if(!$("consent").checked||!code)throw Error("Se requiere consentimiento y código de recepción.");const samples=await capture(id);if(samples.some(x=>!valid(x))||samples.some(x=>dist(x,samples[0])>.42))throw Error("Capturas inconsistentes. Repite el registro.");if(id!==generation)return;const enrolled=await api("enroll",{reference:r,code,consent:true,automatic:true});if(id!==generation)return;localStorage.setItem(key,JSON.stringify({vectors:samples,grant:enrolled.grant,expires:Math.min(Date.now()+ttl,enrolled.expires*1000)}));$("consent").checked=false;status("Registro local creado. Activa ingreso rápido para probarlo.");});
$("verify").onclick=()=>operation(async id=>{const r=ref();purge();const saved=JSON.parse(localStorage.getItem(storeKey(r))||"null");if(!saved||saved.expires<=Date.now()||!Array.isArray(saved.vectors)||!saved.vectors.length||!saved.vectors.every(valid))throw Error("No hay registro facial local vigente. Solicita ayuda en recepción.");const current=await capture(id);if(!current.every(x=>valid(x)&&Math.min(...saved.vectors.map(y=>dist(x,y)))<=.45)){status("No se pudo confirmar coincidencia. Usa recepción.");return;}if(id!==generation)return;await api("checkin",{reference:r,source:"face_local_unverified"});status("Coincidencia local. Solicitud enviada para verificación en recepción.");});
$("manual").onclick=()=>operation(async()=>{await api("checkin",{reference:ref(),source:"manual"});status("Solicitud enviada. Recepción confirmará tu identidad y asistencia.");});
$("remove").onclick=()=>operation(async()=>{localStorage.removeItem(storeKey(ref()));status("Registro facial local eliminado.");});
window.addEventListener("pagehide",()=>{generation++;stop();});
document.addEventListener("visibilitychange",()=>{if(document.hidden){generation++;stop();}});
(async()=>{try{purge();scope=(await api("status")).scope;}catch(e){status(e.message);}})();

let autoRunning=false,autoGeneration=0,autoTimer=null,autoGallery=[];
const info=t=>$("autoInfo").textContent=t;
function gallery(){
  purge();const keyPrefix=prefix+scope+":",out=[];
  for(let i=0;i<localStorage.length;i++){
    const key=localStorage.key(i);if(!key||!key.startsWith(keyPrefix))continue;
    try{const x=JSON.parse(localStorage.getItem(key));if(x&&x.expires>Date.now()&&/^[A-Za-z0-9_-]{43}$/.test(x.grant)&&Array.isArray(x.vectors)&&x.vectors.length===3&&x.vectors.every(valid))out.push(x);}catch{}
  }return out.slice(0,5);
}
function rank(vec,items){
  if(!valid(vec))return null;
  const scores=items.filter(x=>x.expires>Date.now()).map(x=>({item:x,score:x.vectors.map(v=>dist(v,vec)).sort((a,b)=>a-b)[1]})).sort((a,b)=>a.score-b.score);
  if(!scores.length||scores[0].score>.40||(scores[1]&&scores[1].score-scores[0].score<.10))return null;
  return scores[0].item;
}
function autoStop(message="Cámara desactivada"){
  autoGeneration++;autoRunning=false;clearTimeout(autoTimer);autoGallery=[];stop();
  if(window.speechSynthesis)speechSynthesis.cancel();
  for(const b of document.querySelectorAll("button"))b.disabled=false;
  $("autoStop").disabled=true;info(message);
}
function say(name){
  if(!window.speechSynthesis)return;
  const u=new SpeechSynthesisUtterance("Hola "+name+", gracias por venir a ATLETIKA. Registramos tu entrada.");
  u.lang="es-BO";u.rate=1.05;speechSynthesis.speak(u);
}
$("autoStart").onclick=async()=>{
  if(autoRunning||busy)return;
  autoGallery=gallery();if(!autoGallery.length){info("Registra primero a un socio voluntario.");return;}
  autoRunning=true;const id=++autoGeneration;
  for(const b of document.querySelectorAll("button"))b.disabled=true;
  $("autoStop").disabled=false;info("Preparando reconocimiento local…");
  try{
    await load();if(id!==autoGeneration)return;
    const media=await navigator.mediaDevices.getUserMedia({video:{facingMode:"user",width:{ideal:640},height:{ideal:480}},audio:false});
    if(id!==autoGeneration){media.getTracks().forEach(t=>t.stop());return;}
    stream=media;const v=$("video");v.hidden=false;v.srcObject=media;await v.play();
    if(id!==autoGeneration)return;
    let candidate=null,streak=0,lastFrame=-1,latched=false,absent=0,started=0;
    let recent=new Map();
    const loop=async()=>{
      if(id!==autoGeneration)return;
      try{
        if(v.readyState<2||v.currentTime===lastFrame)return;
        lastFrame=v.currentTime;
        // Fast detector on approach; descriptor only when a single face has adequate size.
        const faces=await faceapi.detectAllFaces(v,new faceapi.TinyFaceDetectorOptions({inputSize:224,scoreThreshold:.7}));
        if(id!==autoGeneration)return;
        if(faces.length===0){
          candidate=null;streak=0;started=0;absent++;
          if(absent>=3){latched=false;info("Listo para el siguiente socio.");}return;
        }
        absent=0;
        if(latched)return;
        if(faces.length!==1){candidate=null;streak=0;started=0;info("Ingreso individual por favor.");return;}
        const b=faces[0].box;
        if(b.width<80||b.height<80||Math.abs((b.x+b.width/2)/v.videoWidth-.5)>.30){candidate=null;streak=0;return;}
        if(!started)started=performance.now();
        if(performance.now()-started>3000){latched=true;info("Si necesitas ayuda, recepción está disponible.");return;}
        const result=await faceapi.detectAllFaces(v,new faceapi.TinyFaceDetectorOptions({inputSize:224,scoreThreshold:.7})).withFaceLandmarks(true).withFaceDescriptors();
        if(id!==autoGeneration)return;
        if(result.length!==1){candidate=null;streak=0;return;}
        if(performance.now()-started>3000){latched=true;info("Si necesitas ayuda, recepción está disponible.");return;}
        const match=rank(Array.from(result[0].descriptor),autoGallery);
        if(!match){candidate=null;streak=0;return;}
        if(candidate===match.grant)streak++;else{candidate=match.grant;streak=1;}
        if(streak<2)return;
        latched=true;candidate=null;streak=0;
        if((recent.get(match.grant)||0)>Date.now()-600000){info("Listo.");return;}
        const receipt=await api("auto-entry",{grant:match.grant});
        if(id!==autoGeneration)return;
        recent.set(match.grant,Date.now());
        if(receipt.status==="pilot_auto"){info("¡Bienvenido! Entrada piloto registrada.");say(receipt.first_name);}
        else info("Entrada ya registrada.");
      }catch(e){if(id===autoGeneration){candidate=null;streak=0;latched=true;info("Consulta en recepción.");}}
      finally{if(id===autoGeneration)autoTimer=setTimeout(loop,180);}
    };
    info("Ingreso rápido activo.");loop();
    media.getVideoTracks().forEach(t=>t.addEventListener("ended",()=>{if(id===autoGeneration)autoStop("Cámara desconectada.");}));
  }catch(e){if(id===autoGeneration)autoStop("No se pudo iniciar la cámara o el motor facial.");}
};
$("autoStop").onclick=()=>autoStop();
window.addEventListener("pagehide",()=>autoStop());
document.addEventListener("visibilitychange",()=>{if(document.hidden&&autoRunning)autoStop();});
