const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const timers=new Map();let timerId=0,Card;
const node=()=>({children:[],append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items},remove(){}});
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-jukebox-card.js','utf8'),{
  HTMLElement:class{},document:{hidden:false,createElement:node},
  window:{dispatchEvent:()=>{}},Event:class{},
  setTimeout:fn=>{timers.set(++timerId,fn);return timerId},clearTimeout:id=>timers.delete(id),
  customElements:{get:()=>undefined,define:(_,c)=>Card=c},
});
(async()=>{
  const c=Object.create(Card.prototype);c._list=node();c._revision=1;c.isConnected=true;
  c.setAttribute=()=>{};c.removeAttribute=()=>{};
  c._selected='Kitchen';c._config={mode:'next',player_entities:{Kitchen:'media_player.kitchen'}};
  let upcoming='b',skips=0;
  c._hass={
    callWS:async()=>({response:{'media_player.kitchen':{
      current_item:{queue_item_id:'a',media_item:{media_type:'track'}},
      next_item:{queue_item_id:upcoming,media_item:{name:'Track '+upcoming}},
    }}}),
    callService:async()=>skips++,
  };
  await c._next();assert.equal(c._nextTarget.id,'b');
  await c._playNext();
  // The finally refresh is asynchronous. Wait for its mocked service result.
  await Promise.resolve();await Promise.resolve();
  assert.equal(skips,1);assert.equal(c._nextTarget,null);
  assert.equal(c._list.children[0].textContent,'Updating next track…');
  assert.equal(timers.size,1);
  await c._playNext();assert.equal(skips,1,'Cannot skip twice while stale');
  upcoming='c';
  const retry=timers.values().next().value;timers.clear();await retry();
  // Timer callback starts an asynchronous read without returning it.
  await Promise.resolve();await Promise.resolve();
  assert.equal(c._nextTarget.id,'c');assert.equal(c._nextSkippedId,null);
  assert.equal(timers.size,0);
  // A stalled upstream response must not create unbounded rapid retries.
  c._nextSkippedId='c';c._nextSkippedEntity='media_player.kitchen';c._nextRefreshAttempts=8;
  await c._next();assert.equal(timers.size,0);assert.equal(c._nextTarget,null);
  console.log('Next-up skips once, hides stale item, refreshes promptly and bounds catch-up requests');
})().catch(e=>{console.error(e);process.exitCode=1});
