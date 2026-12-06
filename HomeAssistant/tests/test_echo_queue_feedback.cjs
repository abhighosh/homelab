const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let Card;const frames=[],timers=new Map();let timerId=0;
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-jukebox-card.js','utf8'),{
  HTMLElement:class{},window:{dispatchEvent:()=>{}},Event:class{},
  requestAnimationFrame:f=>frames.push(f),setTimeout:f=>{timers.set(++timerId,f);return timerId},clearTimeout:id=>timers.delete(id),
  customElements:{get:()=>undefined,define:(_,c)=>Card=c},
});
function classes(){const values=new Set();return {values,add:x=>values.add(x),toggle:(x,on)=>on?values.add(x):values.delete(x)}}
(async()=>{
 for(const [action,direction,key] of [['move',-1,'move-up'],['move',1,'move-down'],['play_next',undefined,'play_next'],['remove',undefined,'remove']]){
  const c=Object.create(Card.prototype);c._config={mode:'queue'};c._revision=1;
  c._items=[{id:'now',current:true},{id:'a'},{id:'b'},{id:'c'}];
  const icon={icon:'original'},detail={textContent:'Artist'};
  const button={dataset:{queueAction:key},classList:classes(),querySelector:()=>icon};
  const row={dataset:{queueItem:'b'},classList:classes(),querySelector:()=>detail,querySelectorAll:()=>[button]};
  c._list={classList:classes(),querySelectorAll:()=>[row]};
  c.shadowRoot={querySelectorAll:()=>[button]};
  c._render=()=>{throw new Error('Must not rebuild album artwork before feedback paints')};
  let message,requests=0,resolve;
  c._message=t=>message=t;
  c._request=()=>{requests++;return new Promise(r=>resolve=r)};
  c._applyQueueResult=()=>{};
  const pending=c._queueAction(c._items[2],action,direction);
  assert.equal(button.disabled,true);assert(c._list.classList.values.has('editing'));
  assert(button.classList.values.has('pending-action'));assert.equal(icon.icon,'mdi:loading');
  assert.match(detail.textContent,/…$/);assert.equal(message,detail.textContent);
  assert.equal(requests,0,'Feedback must paint before sending the request');
  frames.shift()();assert.equal(requests,0);frames.shift()();await new Promise(setImmediate);
  assert.equal(requests,1);assert.equal(timers.size,0);
  resolve({items:[],message:'Done'});await pending;
  assert.equal(button.disabled,false);assert(!c._list.classList.values.has('editing'));
 }
 console.log('All queue edits immediately disable controls, show a row spinner, paint before requests, and avoid rebuilding artwork');
})().catch(e=>{console.error(e);process.exitCode=1});
