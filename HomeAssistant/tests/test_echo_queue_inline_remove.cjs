const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let Card;
function element(tag){return {tag,children:[],className:'',dataset:{},attributes:{},append(...items){this.children.push(...items);},
  setAttribute(name,value){this.attributes[name]=value;},replaceChildren(...items){this.children=items;}};}
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-jukebox-card.js','utf8'),{
  HTMLElement:class{},window:{},document:{createElement:element},
  customElements:{get:()=>undefined,define:(_name,c)=>Card=c}
});
const card=Object.create(Card.prototype);card._list=element('list');card._list.scrollTop=27;
card._items=[{id:'now',name:'Current',type:'track',current:true},{id:'next',name:'Next',type:'track'}];
card._config={mode:'queue',editable_on_tall:true};card._remove=item=>{card.removed=item.id;};
card._render();
const current=card._list.children[0],upcoming=card._list.children[1];
assert.equal(current.dataset.queueItem,'now');
assert.equal(current.children[0].className,'queue-track');
assert.equal(current.children[0].disabled,true);
assert.equal(current.children.some(e=>e.className==='queue-actions'),false);
const actions=upcoming.children.find(e=>e.className==='queue-actions');
assert.deepEqual(actions.children.map(e=>e.dataset.queueAction),['play_next','move-up','move-down','remove']);
const button=actions.children.find(e=>e.dataset.queueAction==='remove');
assert.equal(button.attributes['aria-label'],'Remove from queue — Next');
button.onclick({stopPropagation(){}});assert.equal(card.removed,'next');
assert.equal(card._list.scrollTop,27);
card._config={mode:'queue',editable:false};card._render();
assert.equal(card._list.children[1].children.some(e=>e.className==='queue-actions'),false);
card._config={mode:'queue',editable:true};card._render();
assert.equal(card._list.children[1].children.find(e=>e.className==='queue-actions').children.length,4);
console.log('Inline queue actions: future-item removal, current item protected, explicit read-only mode and scroll preserved');
