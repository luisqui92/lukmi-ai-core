// Convert native microphone rate to mono PCM16 at 16 kHz, 100 ms frames.
class LukmiCapture extends AudioWorkletProcessor {
  constructor(){super();this.phase=0;this.sum=0;this.count=0;this.frame=new Int16Array(1600);this.index=0;}
  process(inputs){
    const ch=inputs[0]&&inputs[0][0];
    if(!ch)return true;
    for(const v of ch){
      this.sum+=v;this.count++;this.phase+=16000;
      if(this.phase>=sampleRate){
        this.phase-=sampleRate;
        const x=Math.max(-1,Math.min(1,this.sum/this.count));
        this.frame[this.index++]=x<0?Math.round(x*32768):Math.round(x*32767);
        this.sum=0;this.count=0;
        if(this.index===1600){
          const buf=new ArrayBuffer(3200),dv=new DataView(buf);
          for(let i=0;i<1600;i++)dv.setInt16(i*2,this.frame[i],true);
          this.port.postMessage(buf,[buf]);this.index=0;
        }
      }
    }
    return true;
  }
}
registerProcessor("lukmi-capture",LukmiCapture);
