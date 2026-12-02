const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let Card;
function element(tag){return {tag,children:[],className:'',append(...items){this.children.push(...items);},
  setAttribute(){},replaceChildren(){this.children=[];}};}
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-jukebox-card.js','utf8'),{
  HTMLElement:class{},window:{},document:{createElement:element},
  customElements:{get:()=>undefined,define:(_name,c)=>Card=c}
});
const card=Object.create(Card.prototype);card._list=element('list');card._list.scrollTop=27;
card._items=[{id:'now',name:'Current',type:'track',current:true},{id:'next',name:'Next',type:'track'}];
card._config={mode:'queue',editable_on_tall:true};card._remove=item=>{card.removed=item.id;};
card._render();
assert.equal(card._list.children[0].children.filter(e=>e.tag==='button').length,0);
const button=card._list.children[1].children.find(e=>e.tag==='button');
assert.equal(button.className,'tall-only-remove');button.onclick();assert.equal(card.removed,'next');
assert.equal(card._list.scrollTop,27);
card._config={mode:'queue'};card._render();
assert.equal(card._list.children[1].children.filter(e=>e.tag==='button').length,0);
card._config={mode:'queue',editable:true};card._render();
assert.equal(card._list.children[1].children.find(e=>e.tag==='button').className,'');
console.log('Inline queue removal: future items only, responsive buttons, current item protected, full queue unchanged');
