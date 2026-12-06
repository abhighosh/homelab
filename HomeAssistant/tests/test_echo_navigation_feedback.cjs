const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
let Card;
const timers = new Map(); let next = 0;
const events=[];
vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname, '../frontend/echo-navigation-card.js'), 'utf8'), {
  HTMLElement: class {}, customElements: {get:()=>undefined, define:(_n,c)=>{Card=c;}},
  window:{dispatchEvent:e=>events.push(e)},CustomEvent:class{constructor(type,options){this.type=type;this.detail=options.detail}},
  setTimeout: fn=>{const id=++next;timers.set(id,()=>{timers.delete(id);fn();});return id;}, clearTimeout: id=>timers.delete(id)
});
const card = Object.create(Card.prototype);
card._config = {playback_feedback:true, card:{entity:'media_player.test',name:'This Echo'}};
let title; const calls=[];
card._card = {setConfig:c=>{title=c.name;}};
const state = (s,title='Song',pos=30)=>({state:s,attributes:{media_title:title,media_content_id:title,media_position:pos}});
card._hass = {states:{'media_player.test':state('playing')},callService:async(...args)=>calls.push(args)};
(async()=>{
  await card._playerHass().callService('media_player','media_pause',{entity_id:'media_player.test'});
  assert.equal(title,'Pausing…'); assert.equal(calls.length,1);
  card._confirmFeedback(); assert.equal(title,'Pausing…');
  card._hass.states['media_player.test']=state('paused');card._confirmFeedback();
  assert.equal(title,'This Echo');assert.equal(timers.size,0);
  await card._playerHass().callService('media_player','media_next_track',{});
  card._hass.states['media_player.test']=state('playing','Other');card._confirmFeedback();
  assert.equal(title,'This Echo');
  assert.deepEqual(events.slice(-3).map(e=>e.detail.stage),['started','completed','confirmed']);
  assert.equal(events.at(-1).detail.entity,'media_player.test');
  await card._playerHass().callService('media_player','media_play',{});
  timers.get(card._feedbackTimer)();assert.equal(title,'Playback not confirmed');
  timers.get(card._feedbackTimer)();assert.equal(title,'This Echo');
  // MA/live streams can acknowledge pause by becoming idle/off, not paused.
  for (const stopped of ['idle','off']) {
    card._hass.states['media_player.test']=state('playing');
    await card._playerHass().callService('media_player','media_play_pause',{});
    assert.equal(title,'Pausing…');
    card._hass.states['media_player.test']=state(stopped);card._confirmFeedback();
    assert.equal(title,'This Echo');assert.equal(timers.size,0);
  }
  card._hass.states['media_player.test']=state('playing');
  await card._playerHass().callService('media_player','media_pause',{});
  card._hass.states['media_player.test']=state('idle');card._confirmFeedback();
  assert.equal(title,'This Echo');assert.equal(timers.size,0);
  await card._playerHass().callService('media_player','media_play_pause',{});
  assert.equal(title,'Starting playback…');
  card._confirmFeedback();assert.equal(title,'Starting playback…');
  card._hass.states['media_player.test']=state('playing');card._confirmFeedback();
  assert.equal(title,'This Echo');
  card._hass.callService=async()=>{throw new Error('Service failed');};
  await assert.rejects(card._playerHass().callService('media_player','media_pause',{}));
  assert.equal(title,'Playback request failed');card.disconnectedCallback();
  card._config.entity_selector='input_select.speaker';
  card._config.player_entities={Study:'media_player.study'};
  card._hass.states['input_select.speaker']={state:'Study'};
  assert.equal(card._selectedCardConfig().entity,'media_player.study');
  assert.equal(card._selectedCardConfig().name,'Study');
  card.hass={...card._hass};
  assert.equal(card._activeCardConfig.entity,'media_player.study');
  assert.equal(title,'Study');
  card._config.player_entities.Kitchen='media_player.kitchen';
  card._hass.states['input_select.speaker']={state:'Kitchen'};
  assert.equal(card._selectedCardConfig().name,'Kitchen - Sonos');
  assert.equal(card._selectedCardConfig().entity,'media_player.kitchen');
  console.log('Native playback feedback and speaker selection tests passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
