const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');let Card;
function node(tag){return {tag,children:[],dataset:{},attrs:{},append(...x){this.children.push(...x)},replaceChildren(...x){this.children=x},setAttribute(k,v){this.attrs[k]=v},scrollTop:0};}
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-jukebox-card.js','utf8'),{
 HTMLElement:class{},document:{createElement:node},window:{dispatchEvent:()=>{}},Event:class{},
 customElements:{get:()=>undefined,define:(_,c)=>Card=c},
});
(async()=>{
 const card=Object.create(Card.prototype);card._config={mode:'queue',editable_on_tall:true};
 card._items=[{id:'now',name:'Current',current:true},
  {id:'a',name:'First',can_move_up:false,can_move_down:true},
  {id:'b',name:'Second',can_move_up:true,can_move_down:false}];
 card._list=node('list');card._render();
 assert.equal(card._list.children[0].children[0].disabled,true);
 const first=card._list.children[1],last=card._list.children[2];
 assert.equal(first.children[1].children.length,4);
 assert.equal(first.children[1].children[0].children[0].icon,'mdi:arrow-collapse-up');
 assert.equal(first.children[1].children[0].disabled,true);
 assert.equal(first.children[1].children[1].disabled,true);
 assert.equal(last.children[1].children[2].disabled,true);
 let action;card._queueAction=(...args)=>action=args;
 first.children[0].onclick();assert.equal(action[1],'play_item');assert.equal(action[0].id,'a');
 let stopped=false;last.children[1].children[0].onclick({stopPropagation(){stopped=true}});
 assert.equal(stopped,true);assert.equal(action[1],'play_next');
 last.children[1].children[1].onclick({stopPropagation(){}});
 assert.equal(action[1],'move');assert.equal(action[2],-1);
 card._queueAction=Card.prototype._queueAction;
 card._player='media_player.kitchen';card._queueId='kitchen';card._selected='Kitchen';card._revision=1;
 let busy=false,refreshes=0,payload;
 card._busy=v=>{busy=v;card._loading=v};card._message=()=>{};
 card._showQueuePending=()=>{};
 let paint;card._paintQueueFeedback=()=>new Promise(r=>paint=r);
 card._queue=async()=>refreshes++;
 let resolve;card._request=p=>{payload=p;return new Promise(r=>resolve=r)};
 const pending=card._queueAction(card._items[2],'move',-1);
 assert.equal(busy,true);assert.equal(payload,undefined);
 paint();await new Promise(setImmediate);
 assert.equal(payload.neighbour_id,'a');assert.equal(payload.selection,'Kitchen');
 const originalPayload=payload;await card._queueAction(card._items[1],'play_item');assert.equal(payload,originalPayload);
 let paintedBusy=false;
 card._applyQueueResult=result=>{paintedBusy=busy;assert.equal(result.items[1].id,'b')};
 resolve({message:'Moved up',items:[card._items[0],card._items[2],card._items[1]]});
 await pending;assert.equal(paintedBusy,true);assert.equal(busy,false);assert.equal(refreshes,0);
 const buttons=[{dataset:{queueBoundary:'true'}},{dataset:{queueBoundary:'false'}}];
 card.shadowRoot={querySelectorAll:()=>buttons};Card.prototype._busy.call(card,false);
 assert.equal(buttons[0].disabled,true);assert.equal(buttons[1].disabled,false);
 console.log('Queue editing: separate jump/move/remove targets, boundary states, busy guard, speaker/queue IDs, fresh read');
})().catch(e=>{console.error(e);process.exitCode=1});
