const assert=require('node:assert/strict');const fs=require('node:fs');const vm=require('node:vm');let Card;
vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../frontend/echo-jukebox-card.js'),'utf8'),{
  HTMLElement:class {},window:{},customElements:{get:()=>undefined,define:(_n,c)=>{Card=c;}}
});
const card=Object.create(Card.prototype);card._hass={};card.isConnected=true;card._revision=1;
let renders=0,calls=0,messages=[];const buttons=[{disabled:false}];
card.shadowRoot={querySelectorAll:()=>buttons};card._render=()=>renders++;
card._message=(...args)=>messages.push(args);
const result={player:'Kitchen',queue:'kitchen',items:[{id:'1',name:'Song'}],total:1};
card._request=async()=>{calls++;return result;};
(async()=>{
  await card._queue(true);
  assert.equal(buttons[0].disabled,false);assert.equal(card._loading,undefined);assert.equal(renders,1);
  await card._queue(true);assert.equal(renders,1); // no unchanged list repaint
  let resolve;card._request=()=>{calls++;return new Promise(r=>resolve=r);};
  const pending=card._queue(true);const count=calls;
  await card._queue(true);assert.equal(calls,count); // no overlapping reads
  card._busy(true);assert.equal(buttons[0].disabled,true);
  resolve({...result,items:[{id:'old',name:'Old snapshot'}]});await pending;
  assert.equal(card._items[0].id,'1');assert.equal(buttons[0].disabled,true);
  card._busy(false);
  const manual=card._queue();assert.equal(buttons[0].disabled,true);
  resolve(result);await manual;assert.equal(buttons[0].disabled,false);
  card._request=async()=>{throw new Error('Unavailable');};await card._queue(true);
  assert.equal(card._refreshing,false);assert.equal(buttons[0].disabled,false);
  assert.equal(messages.at(-1)[0],'Unavailable');
  console.log('Queue refresh tests passed: silent reads, no overlap/repaint, stale-read protection, manual feedback and failure cleanup');
})().catch(e=>{console.error(e);process.exitCode=1;});
