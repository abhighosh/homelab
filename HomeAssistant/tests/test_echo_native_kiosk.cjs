const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../frontend/echo-native-kiosk.js'),'utf8');
async function setup({path='/echo-show/home',platform='kiosksatellite',enabled=true,sidebar=true,previous=false}={}) {
  const listeners=new Map(),frames=new Map(),events=[];let id=0,calls=0;
  const app={hass:{kioskMode:previous},updateComplete:Promise.resolve()};
  const state={haKioskMode:{enabled,hideSidebar:sidebar,hideHeader:false}};
  const window={kioskSatellite:{platform,getKioskState:async()=>{calls++;return state;}},
    addEventListener:(t,f)=>{if(!listeners.has(t))listeners.set(t,new Set());listeners.get(t).add(f);},
    removeEventListener:(t,f)=>listeners.get(t)?.delete(f),
    dispatchEvent:e=>{events.push(e);if(e.type==='hass-kiosk-mode')app.hass.kioskMode=e.detail.enable;
      for(const f of listeners.get(e.type)||[])f(e);}};
  const context={window,location:{pathname:path},document:{querySelector:()=>app},customElements:{whenDefined:()=>Promise.resolve()},
    CustomEvent:class{constructor(type,init){this.type=type;this.detail=init?.detail;}},
    requestAnimationFrame:fn=>{frames.set(++id,fn);return id;},cancelAnimationFrame:i=>frames.delete(i)};
  vm.runInNewContext(source,context);for(let i=0;i<8;i++)await Promise.resolve();
  const flush=()=>{for(const [id,fn] of frames){frames.delete(id);fn();}};flush();
  const emit=(type,detail)=>{window.dispatchEvent({type,detail});flush();};
  return {window,app,context,events,frames,listeners,flush,emit,get calls(){return calls;}};
}
(async()=>{
  let t=await setup();assert.equal(t.app.hass.kioskMode,true);assert.equal(t.calls,1);
  t.emit('location-changed');assert.equal(t.calls,1); // no extra native/HA polling
  assert.equal(t.events.filter(e=>e.type==='hass-kiosk-mode').length,1);
  vm.runInNewContext(source,t.context);assert.equal(t.calls,1); // singleton
  t.context.location.pathname='/config/dashboard';t.emit('location-changed');assert.equal(t.app.hass.kioskMode,false);
  t.context.location.pathname='/echo-guest-show-12/home';t.emit('popstate');assert.equal(t.app.hass.kioskMode,true);
  t.emit('kiosksatellite:kiosk-state',{haKioskMode:{enabled:false,hideSidebar:true}});assert.equal(t.app.hass.kioskMode,false);
  t.emit('kiosksatellite:kiosk-state',{haKioskMode:{enabled:true,hideSidebar:true}});assert.equal(t.app.hass.kioskMode,true);
  t.window.__echoNativeKiosk.stop();assert.equal(t.app.hass.kioskMode,false);assert.equal(t.frames.size,0);
  for(const x of t.listeners.values())assert.equal(x.size,0);
  for(const opts of [{platform:'browser'},{path:'/lovelace/home'},{path:'/echo-show-extra/home'},{enabled:false},{sidebar:false}]){
    t=await setup(opts);assert.equal(t.app.hass.kioskMode,false,JSON.stringify(opts));
    assert.equal(t.events.filter(e=>e.type==='hass-kiosk-mode').length,0);
  }
  t=await setup({previous:true});t.context.location.pathname='/other';t.emit('location-changed');assert.equal(t.app.hass.kioskMode,true);
  t=await setup();assert.equal(t.app.hass.kioskMode,true); // fresh page re-applies
  console.log('Native kiosk scope, reload, navigation, settings changes, singleton and rollback checks passed');
})().catch(e=>{console.error(e);process.exitCode=1;});
