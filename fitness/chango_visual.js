"use strict";
// Lightweight acoustic mouth shapes, not a phoneme recognizer.
// 20 ms windows follow the actual playback PCM, including silence.
window.changoShapes=function(pcm,rate){
 const step=Math.max(1,Math.round(rate*.02)),out=[];
 for(let i=0;i<pcm.length;i+=step){
  let sum=0,low=0,lo=0,hi=0,prev=0,zc=0;
  const end=Math.min(i+step,pcm.length),n=end-i;
  for(let k=i;k<end;k++){
   const x=pcm[k];sum+=x*x;
   low+=.13*(x-low);lo+=low*low;hi+=(x-low)*(x-low);
   if(k>i&&((x>=0)!==(prev>=0)))zc++;prev=x;
  }
  const rms=Math.sqrt(sum/n), ratio=hi/(lo+hi+1e-9),cross=zc/n;
  // More closed on pauses and high-frequency consonants; rounder on low vowels.
  const loud=Math.max(0,Math.min(1,(rms-.012)/.14));
  const a=Math.pow(loud,.62)*(1-.62*Math.min(1,Math.max(0,(cross-.10)*4)));
  const r=Math.max(0,Math.min(1,(.52-ratio)*2))*a;
  out.push({offset:(i+n/2)/rate,a:+a.toFixed(3),r:+r.toFixed(3)});
 }
 return out;
};
(()=>{
 const screen=document.body.dataset.profile==="chango-screen";
 const mouth=document.getElementById("mouth"),character=document.querySelector(".character"),mark=document.querySelector(".mark");
 const endpoint=screen?"../chango-stage":"chango-stage";
 let level=0,round=0,look=0,targetLook=0,mode="idle",pending=false,frames=[],offset=null,best=Infinity,lastGood=0,gesture="none",gestureStart=0,idleAt=0,idleLean=0,idleUntil=0;
 function clock(data,t0,t1){
  if(!Number.isFinite(data.server_ms))return;
  const rtt=t1-t0,sample=data.server_ms-(t0+t1)/2;
  if(offset===null||rtt<best+15||t1-lastGood>10000){
   offset=offset===null?sample:offset*.7+sample*.3;
   best=Math.min(best,rtt);lastGood=t1;
  }
 }
 function shapeAt(t){
  if(!frames.length||t<frames[0].t-30||t>frames[frames.length-1].t+30)return [0,0];
  let i=0;while(i+1<frames.length&&frames[i+1].t<t)i++;
  const a=frames[i],b=frames[i+1]||a;
  const p=b.t===a.t?0:Math.max(0,Math.min(1,(t-a.t)/(b.t-a.t)));
  return [a.a+(b.a-a.a)*p,a.r+(b.r-a.r)*p];
 }
 if(screen){
  function draw(now){
   const [a,r]=mode==="speaking"&&offset!==null?shapeAt(now+offset):[0,0];
   level+=(a-level)*(a>level?.65:.58);round+=(r-round)*.5;look+=(targetLook-look)*.055;
   const width=64-level*3-round*22,left=164-width,right=164+width;
   const top=228-level*5,bottom=228+level*66;
   mouth.setAttribute("d","M"+left.toFixed(2)+" 252 Q164 "+top.toFixed(2)+" "+right.toFixed(2)+" 252 Q164 "+bottom.toFixed(2)+" "+left.toFixed(2)+" 252 Z");
   if(now>=idleAt){idleAt=now+4500+Math.random()*5500;idleUntil=now+1400;idleLean=(Math.random()-.5)*4;}
   const idle=mode==="idle"&&now<idleUntil?Math.sin((idleUntil-now)/1400*Math.PI)*idleLean:0;
   const age=now-gestureStart,beat=gesture!=="none"&&age<1800?Math.sin(age/1800*Math.PI):0;
   const tilt=gesture==="think"?-5*beat:gesture==="surprise"?3*beat:gesture==="joy"?Math.sin(age/125)*2.4*beat:0;
   const bump=gesture==="joy"?.045*beat:gesture==="surprise"?.065*beat:0;
   character.style.transform="translateX("+(look*7).toFixed(2)+"vw) rotate("+(look*2.8+idle+tilt).toFixed(2)+"deg)";
   mark.style.transform="scale("+(1+Math.sin(now/1500)*.008+level*.012+bump).toFixed(4)+")";
   requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
 }
 async function tick(){
  if(pending)return;pending=true;
  const t0=performance.now();
  try{
   if(screen){
    const r=await fetch(endpoint,{cache:"no-store",credentials:"omit"});
    if(!r.ok)throw Error();
    const d=await r.json();clock(d,t0,performance.now());mode=d.mode;const g=d.gesture||"none";if(g!==gesture){gesture=g;gestureStart=performance.now();}targetLook=d.look||0;frames=Array.isArray(d.frames)?d.frames:[];document.body.dataset.state=mode;
   }else{
    mode=document.body.dataset.state||"idle";
    if(!["idle","listening","speaking"].includes(mode))mode="idle";
    if(typeof paired!=="undefined"&&paired&&!document.hidden){
      const timeline=offset!==null&&mode==="speaking"&&window.changoTimeline?window.changoTimeline(offset):[];
      const r=await fetch(endpoint,{method:"POST",cache:"no-store",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({mode,energy:0,look:window.changoLook||0,gesture:typeof showGestureUntil!=="undefined"&&performance.now()<showGestureUntil?showGesture:"none",frames:timeline})});
      if(!r.ok)throw Error();
      clock(await r.json(),t0,performance.now());
    }
   }
  }catch{if(screen){frames=[];targetLook=0;mode="idle";document.body.dataset.state="idle";}}
  finally{pending=false;}
 }
 setInterval(tick,85);tick();
 if(screen)document.addEventListener("dblclick",()=>{if(!document.fullscreenElement)document.documentElement.requestFullscreen().catch(()=>{});});
})();
