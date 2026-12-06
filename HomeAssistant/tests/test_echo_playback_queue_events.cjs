const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let Card;const timers=new Map();let id=0;
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-jukebox-card.js','utf8'),{
 HTMLElement:class{},customElements:{get:()=>undefined,define:(_,c)=>Card=c},
 setTimeout:fn=>{timers.set(++id,fn);return id},clearTimeout:n=>timers.delete(n),
});
for(const mode of ['next','queue']){
 const c=Object.create(Card.prototype);c._config={mode,scope:'owner',player_entities:{Kitchen:'media_player.kitchen'}};
 c._selected='Kitchen';c._player='media_player.kitchen';c._revision=1;c.isConnected=true;
 c._nextTarget={id:'next-id'};let empty,message,reads=0,renders=0;
 c._empty=text=>{empty=text;c._nextTarget=null};c._message=text=>message=text;
 c._list={classList:{add:()=>{}},setAttribute:()=>{}};
 c._render=()=>renders++;c._queue=()=>reads++;
 c._onPlaybackChange({entity:'media_player.snug',service:'media_next_track',stage:'started'});
 assert.equal(c._revision,1);assert.equal(reads,0);
 c._onPlaybackChange({entity:'media_player.kitchen',service:'media_next_track',stage:'started'});
 assert.equal(c._controlPending,true);assert.equal(reads,0);
 if(mode==='next'){assert.equal(empty,'Updating next track…');assert.equal(c._nextSkippedId,'next-id')}
 else{assert.equal(message,'Updating queue…');assert.equal(c._queueRefreshPending,true);assert.equal(renders,1)}
 c._onPlaybackChange({entity:'media_player.kitchen',service:'media_next_track',stage:'completed'});
 assert.equal(c._controlPending,false);assert.equal(reads,1);
 c._onPlaybackChange({entity:'media_player.kitchen',service:'media_next_track',stage:'confirmed'});
 assert.equal(reads,2);assert.equal(timers.size,1);
 const retry=timers.values().next().value;timers.clear();retry();assert.equal(reads,3);
 c._onPlaybackChange({entity:'media_player.kitchen',service:'media_previous_track',stage:'started'});
 assert.equal(c._controlPending,true);
 c._onPlaybackChange({entity:'media_player.kitchen',service:'media_previous_track',stage:'failed'});
 assert.equal(c._controlPending,false);assert.equal(c._nextSkippedId,null);timers.clear();
}
console.log('Native next/previous events immediately refresh only the matching speaker queue, with bounded catch-up');
