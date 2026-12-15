"use strict";
(()=>{
 const screen=document.body.dataset.profile==="chango-screen";
 const mouth=document.getElementById("mouth"),character=document.querySelector(".character"),mark=document.querySelector(".mark");
 const endpoint=screen?"../chango-stage":"chango-stage";
 let target=0,level=0,look=0,targetLook=0,mode="idle",pending=false;
 if(screen){
  function draw(now){
   level+=(target-level)*.45;look+=(targetLook-look)*.055;
   const pulse=mode==="speaking"?Math.sin(now/83)*level:0;
   const y=230+level*24+pulse*5,end=251-level*3;
   mouth.setAttribute("d","M99 "+end.toFixed(2)+" Q164 "+y.toFixed(2)+" 228 "+end.toFixed(2));
   mouth.setAttribute("stroke-width",(6.8+level*3).toFixed(2));
   character.style.transform="translateX("+(look*7).toFixed(2)+"vw) rotate("+(look*2.8).toFixed(2)+"deg)";
   mark.style.transform="scale("+(1+Math.sin(now/1500)*.008+level*.018).toFixed(4)+")";
   requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
 }
 async function tick(){
  if(pending)return;pending=true;
  try{
   if(screen){
    const r=await fetch(endpoint,{cache:"no-store",credentials:"omit"});
    if(!r.ok)throw Error();
    const d=await r.json();mode=d.mode;target=d.energy;targetLook=d.look||0;document.body.dataset.state=mode;
   }else{
    mode=document.body.dataset.state||"idle";
    if(!["idle","listening","speaking"].includes(mode))mode="idle";
    target=mode==="speaking"&&window.changoMeter?window.changoMeter():0;
    if(typeof paired!=="undefined"&&paired&&!document.hidden){
      await fetch(endpoint,{method:"POST",cache:"no-store",credentials:"same-origin",headers:{"Content-Type":"application/json"},body:JSON.stringify({mode,energy:target,look:window.changoLook||0})});
    }
   }
  }catch{if(screen){target=0;targetLook=0;mode="idle";document.body.dataset.state="idle";}}
  finally{pending=false;}
 }
 setInterval(tick,120);tick();
 if(screen)document.addEventListener("dblclick",()=>{if(!document.fullscreenElement)document.documentElement.requestFullscreen().catch(()=>{});});
})();
