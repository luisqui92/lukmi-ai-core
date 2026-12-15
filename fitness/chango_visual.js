"use strict";
(()=>{
 const screen=document.body.dataset.profile==="chango-screen";
 const mouth=document.getElementById("mouth");
 const endpoint=screen?"../chango-stage":"chango-stage";
 let target=0,level=0,mode="idle",pending=false;
 function draw(){
  level+=(target-level)*.28;
  const y=228+level*31;
  mouth.setAttribute("d","M99 252 Q164 "+y.toFixed(2)+" 228 252");
  mouth.setAttribute("stroke-width",(7+level*2).toFixed(2));
  requestAnimationFrame(draw);
 }
 draw();
 async function tick(){
  if(pending)return;pending=true;
  try{
   if(screen){
    const r=await fetch(endpoint,{cache:"no-store",credentials:"omit"});
    if(!r.ok)throw Error();
    const d=await r.json();mode=d.mode;target=d.energy;document.body.dataset.state=mode;
   }else{
    mode=document.body.dataset.state||"idle";
    if(!["idle","listening","speaking"].includes(mode))mode="idle";
    target=mode==="speaking"&&window.changoMeter?window.changoMeter():0;
    if(typeof paired!=="undefined"&&paired&&!document.hidden){
      await fetch(endpoint,{method:"POST",cache:"no-store",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({mode,energy:target})});
    }
   }
  }catch{if(screen){target=0;document.body.dataset.state="idle";}}
  finally{pending=false;}
 }
 setInterval(tick,180);tick();
 if(screen)document.addEventListener("dblclick",()=>{if(!document.fullscreenElement)document.documentElement.requestFullscreen().catch(()=>{});});
})();
