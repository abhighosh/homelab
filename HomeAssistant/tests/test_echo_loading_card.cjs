const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');
let Card,id=0;const frames=new Map(),tasks=new Map();
vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../frontend/echo-loading-card.js'),'utf8'),{
  HTMLElement:class {},structuredClone,customElements:{get:()=>undefined,define:(_n,c)=>{Card=c;}},
  requestAnimationFrame:fn=>{frames.set(++id,fn);return id;},cancelAnimationFrame:n=>frames.delete(n),
  setTimeout:fn=>{tasks.set(++id,fn);return id;},clearTimeout:n=>tasks.delete(n)
});
function run(map){const [key,fn]=map.entries().next().value;map.delete(key);fn();}
const c=Object.create(Card.prototype);let mounts=0,disconnected=0;
c._mount=()=>mounts++;c._schedule();assert.equal(mounts,0);
run(frames);assert.equal(mounts,0);run(frames);assert.equal(mounts,0);
run(tasks);assert.equal(mounts,1);
c._schedule();c._observer={disconnect:()=>disconnected++};c._cancel();
assert.equal(frames.size,0);assert.equal(tasks.size,0);assert.equal(disconnected,1);
const placeholder={hidden:false,setAttribute:()=>{}};c.shadowRoot={querySelector:()=>placeholder};
c._reveal();assert.equal(placeholder.hidden,true);
placeholder.querySelector=()=>({hidden:false,textContent:''});
c._config={};c._child=null;c.connectedCallback();assert.equal(placeholder.hidden,false);
c._cancel();
const label={hidden:false,textContent:''};placeholder.querySelector=()=>label;
c._config={label:'Loading temperature…'};c.connectedCallback();
assert.equal(label.textContent,'Loading temperature…');c._cancel();
const source={type:'custom:apexcharts-card',apex_config:{chart:{height:140,redrawOnParentResize:false}}};
c._config={card:source,responsive_chart:true};c._tallQuery={matches:false};
assert.equal(c._chartConfig().apex_config.chart.height,140);
c._tallQuery.matches=true;
assert.equal(c._chartConfig().apex_config.chart.height,'100%');
assert.equal(c._chartConfig().apex_config.chart.redrawOnParentResize,true);
assert.equal(source.apex_config.chart.height,140);
c._config.responsive_chart=false;
assert.equal(c._chartConfig().apex_config.chart.height,140);
const badge={hidden:false,classList:{toggle:()=>{}},textContent:'',title:''};
c.shadowRoot={querySelector:()=>badge};
c._config={forecast_status_entity:'sensor.forecast'};
c._hass={states:{'sensor.forecast':{state:'cached',attributes:{fetched_at:1700000000}}}};
c._forecastStatus();assert.equal(badge.hidden,false);assert.equal(badge.textContent,'Cached forecast');
assert.match(badge.title,/updated/);
c._hass.states['sensor.forecast'].state='ok';c._forecastStatus();assert.equal(badge.hidden,true);
c._hass.states['sensor.forecast'].state='unavailable';c._forecastStatus();
assert.equal(badge.textContent,'Forecast unavailable');
c._config={};c._forecastStatus();assert.equal(badge.hidden,true);
console.log('Weather loader paints before mounting, cancels scheduled work and reveals the native card');
