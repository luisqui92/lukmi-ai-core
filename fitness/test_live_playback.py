"""Exercise the actual browser playback code in Node with a simulated audio clock."""
import shutil
import subprocess
import unittest
from pathlib import Path

class LivePlaybackTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node not installed")
    def test_audio_burst_and_interrupt(self):
        js = r"""
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const nodes = new Map();
const document = {
  body:{dataset:{}}, addEventListener(){},
  getElementById(id){if(!nodes.has(id))nodes.set(id,{});return nodes.get(id);}
};
const sandbox = {document,window:{addEventListener(){}},
  location:{hash:""},URLSearchParams,
  fetch:async()=>({ok:true,json:async()=>({paired:true})}),
  clearTimeout, setTimeout};
vm.createContext(sandbox);
vm.runInContext(fs.readFileSync(process.argv[1],"utf8"),sandbox);
vm.runInContext(`
  ctx={currentTime:0,destination:{},
    createBuffer(c,n,rate){return {duration:n/rate,getChannelData(){return new Float32Array(n)}}},
    createBufferSource(){return {connect(){},start(){},stop(){this.stopped=true}}}
  };
  ready=true;
  // Eight seconds generated almost instantly must not terminate attention.
  for(let i=0;i<32;i++)play(new ArrayBuffer(12000));
`,sandbox);
assert.equal(vm.runInContext("playing.size",sandbox),32);
assert.equal(vm.runInContext("ready",sandbox),true);
assert.ok(vm.runInContext("next",sandbox)>8);
vm.runInContext("clearAudio()",sandbox);
assert.equal(vm.runInContext("playing.size",sandbox),0);
assert.equal(vm.runInContext("next",sandbox),0);
vm.runInContext("for(let i=0;i<240;i++)play(new ArrayBuffer(12000))",sandbox);
assert.ok(vm.runInContext("next",sandbox)<=45.1);
assert.equal(vm.runInContext("ready",sandbox),true);
assert.equal(vm.runInContext("dropTurn",sandbox),true);
vm.runInContext("clearAudio();play(new ArrayBuffer(12000))",sandbox);
assert.equal(vm.runInContext("playing.size",sandbox),1);
assert.equal(vm.runInContext("presenceStep(0,true,false)",sandbox),"");
assert.equal(vm.runInContext("presenceStep(999,true,false)",sandbox),"");
assert.equal(vm.runInContext("presenceStep(1000,true,false)",sandbox),"start");
assert.equal(vm.runInContext("presenceStep(1500,true,false)",sandbox),"");
assert.equal(vm.runInContext("presenceStep(2000,false,true)",sandbox),"");
assert.equal(vm.runInContext("presenceStep(5999,false,true)",sandbox),"");
assert.equal(vm.runInContext("presenceStep(6000,false,true)",sandbox),"finish");
assert.equal(vm.runInContext("presenceStep(6100,true,false)",sandbox),"");
assert.equal(vm.runInContext("presenceStep(7100,true,false)",sandbox),"start");
"""
        subprocess.run(["node","-e",js,str(Path(__file__).with_name("live_audio.js"))],check=True,timeout=15)
