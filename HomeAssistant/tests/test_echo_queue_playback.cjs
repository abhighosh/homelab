const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let Card;
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-jukebox-card.js','utf8'),{
  HTMLElement:class{},window:{},customElements:{get:()=>undefined,define:(_,c)=>Card=c},
});
const card=Object.create(Card.prototype);
card._config={mode:'queue',scope:'owner',owner_device:'echo_show_7'};
card._player='media_player.kitchen';card.isConnected=true;card._revision=1;
card._hass={states:{
  'media_player.kitchen':{state:'playing',attributes:{media_content_id:'track-a',media_title:'A',media_position:1}},
  'binary_sensor.echo_show_7_owner_music_busy':{state:'off'},
}};
const classes=new Set();const attributes={};let reads=0,renders=0,message;
card._list={classList:{add:c=>classes.add(c),remove:c=>classes.delete(c)},setAttribute:(k,v)=>attributes[k]=v};
card._queue=()=>reads++;card._render=()=>renders++;card._message=s=>message=s;
card._observeQueuePlayback();assert.equal(reads,0);
card._hass.states['media_player.kitchen'].attributes.media_position=30;
card._observeQueuePlayback();assert.equal(reads,0);
card._hass.states['media_player.kitchen'].attributes.media_content_id='track-b';
card._observeQueuePlayback();assert.equal(reads,1);assert.equal(card._revision,2);
assert.equal(message,'Updating queue…');assert(classes.has('updating'));
assert.equal(card._queueRefreshPending,true);assert.equal(attributes['aria-busy'],'true');
card._applyQueueResult({player:'media_player.kitchen',queue:'q',items:[{id:'b'}],total:1});
assert.equal(card._queueRefreshPending,false);assert(!classes.has('updating'));
assert.equal(attributes['aria-busy'],'false');
card._observeQueuePlayback();assert.equal(reads,1);
// Finishing an external playlist-start operation refreshes even if the first
// track did not change. Starting that operation does not fetch the old queue.
card._hass.states['binary_sensor.echo_show_7_owner_music_busy'].state='on';
card._observeQueuePlayback();assert.equal(reads,1);
card._hass.states['binary_sensor.echo_show_7_owner_music_busy'].state='off';
card._observeQueuePlayback();assert.equal(reads,2);
card.isConnected=false;
card._hass.states['media_player.kitchen'].state='paused';
card._observeQueuePlayback();assert.equal(reads,2);
console.log('Queue follows playback immediately, ignores position ticks, marks stale rows and refreshes on start completion');
