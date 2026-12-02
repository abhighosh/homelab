const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let Card;
vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../frontend/echo-lighting-card.js'),'utf8'), {
  HTMLElement: class {}, setTimeout, clearTimeout,
  customElements: {get:()=>undefined, define:(_name, type)=>{Card=type;}}
});
const card = Object.create(Card.prototype);
const calls=[];
card._roomLights=()=>['light.study_group','light.study_bulb','light.study_switch','light.offline'].map(entity_id=>({entity_id}));
card._hass={states:{
  'light.study_group':{state:'on',attributes:{entity_id:['light.study_bulb'],supported_color_modes:['color_temp']}},
  'light.study_bulb':{state:'on',attributes:{brightness:128,supported_color_modes:['rgb']}},
  'light.study_switch':{state:'off',attributes:{supported_color_modes:['onoff']}},
  'light.offline':{state:'unavailable',attributes:{supported_color_modes:['brightness']}},
  'light.kitchen':{state:'on',attributes:{supported_color_modes:['rgb']}}
},callService:async(...args)=>{calls.push(JSON.parse(JSON.stringify(args)));}};
card._updateStatus=()=>{};card._error=()=>{};
(async()=>{
  assert.deepEqual(Array.from(card._lightTargets()),['light.study_bulb','light.study_switch']);
  assert.deepEqual(Array.from(card._lightTargets(true)),['light.study_bulb']);
  await card._dimRoom(70);
  assert.deepEqual(calls.pop(),['light','turn_on',{entity_id:['light.study_bulb'],brightness_pct:70}]);
  await card._dimRoom(0);
  assert.deepEqual(calls.pop(),['light','turn_off',{entity_id:['light.study_bulb']}]);
  for(const value of [-1,101,NaN,Infinity])await card._dimRoom(value);
  assert.equal(calls.length,0);
  card._clearDimPending();
  card._selected='study';card._dimmer={value:'70'};card._brightnessLabel={textContent:'70%'};
  // The command has returned, but the physical light still reports its old level.
  await card._dimRoom(70);calls.pop();card._syncDimmer();
  assert.equal(card._dimmer.value,'70');
  assert.equal(card._pendingDim.value,70);
  card._hass.states['light.study_bulb'].attributes.brightness=178;
  card._syncDimmer();assert.equal(card._pendingDim,null);assert.equal(card._dimmer.value,'70');
  // Do not hide a missing acknowledgement forever.
  await card._dimRoom(20);calls.pop();card._syncDimmer();assert.equal(card._dimmer.value,'20');
  card._pendingDim.expires=0;card._syncDimmer();assert.equal(card._dimmer.value,'70');
  const service=card._hass.callService;
  card._hass.callService=async()=>{throw new Error('Rejected');};
  await card._dimRoom(40);card._syncDimmer();assert.equal(card._pendingDim,null);assert.equal(card._dimmer.value,'70');
  card._hass.callService=service;
  await card._dimRoom(0);calls.pop();card._hass.states['light.study_bulb'].state='off';
  card._syncDimmer();assert.equal(card._pendingDim,null);assert.equal(card._dimmer.value,'0');
  card._clearDimPending();
  console.log('Room dimmer tests passed: room lock, group deduplication, on/off-only exclusion, preserved colour and zero/off behaviour.');
  console.log('Acknowledgement tests passed: no stale-value flash, confirmation, bounded timeout and service rejection rollback.');
})().catch(error=>{console.error(error);process.exitCode=1;});
