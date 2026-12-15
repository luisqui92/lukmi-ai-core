"use strict";
(()=>{
 const screen=document.body.dataset.profile==="chango-screen";
 const mouth=document.getElementById("mouth"),character=document.querySelector(".character"),mark=document.querySelector(".mark");
 const endpoint=screen?"../chango-stage":"chango-stage";
 let target=0,level=0,look=0,targetLook=0,mode="idle",pending=false;
 if(screen){
  function draw(now){
   level+=(target-level)*(target>level?.42:.23);look+=(targetLook-look)*.055;
   // Fixed white muzzle and lip corners; a dark oral cavity opens below the original lip.
   const a=mode==="speaking"?Math.max(0,Math.min(1,level)):0;
   const left=99+a*5,right=228-a*5,top=228-a*2,bottom=228+a*62;
   mouth.setAttribute("d","M"+left.toFixed(2)+" 252 Q164 "+top.toFixed(2)+" "+right.toFixed(2)+" 252 Q164 "+bottom.toFixed(2)+" "+left.toFixed(2)+" 252 Z");
   mouth.setAttribute("stroke-width","6.5");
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
