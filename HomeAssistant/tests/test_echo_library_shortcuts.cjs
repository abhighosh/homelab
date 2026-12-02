const assert=require('node:assert/strict');
const fs=require('node:fs');const vm=require('node:vm');let Card;
vm.runInNewContext(fs.readFileSync(require('node:path').join(__dirname,'../frontend/echo-jukebox-card.js'),'utf8'),{
  HTMLElement:class {},customElements:{get:()=>undefined,define:(_n,c)=>{Card=c;}}
});
(async()=>{
  for(const scope of ['echo_show_1','echo_show_2']){
    const c=Object.create(Card.prototype);c._config={scope,mode:'library'};
    const calls=[];c._hass={callService:async(...args)=>calls.push(args)};
    c._renderLibrary=()=>{};c._message=()=>{};
    const catalog={attributes:{library:[{type:'radio',name:'BBC Radio 4',uri:'radio://4'}]}};
    assert.equal(c._libraryCurrentLabel({attributes:{media_title:'Programme',media_album_name:'BBC Radio 4'}},catalog),'BBC Radio 4');
    assert.equal(c._libraryCurrentLabel({attributes:{media_title:'Song',media_album_name:'Album'}},catalog),'Song');
    assert.equal(c._libraryCurrentLabel({attributes:{media_title:'Programme',media_content_id:'radio://4'}},catalog),'BBC Radio 4');
    await c._playLibrary({label:'BBC Radio 4',uri:'not-used'});
    assert.equal(calls.length,1);
    assert.equal(calls[0][0],'select');assert.equal(calls[0][1],'select_option');
    assert.equal(calls[0][2].entity_id,`select.${scope}_guest_library`);
    assert.equal(calls[0][2].option,'BBC Radio 4');assert.equal(c._loading,false);
    c._loading=true;await c._playLibrary({label:'Other'});assert.equal(calls.length,1);
    // The home shortcut does not start the queue polling timer/listeners.
    c.connectedCallback();
  }
  console.log('Guest library shortcuts use the existing room-restricted selectors, without queue polling');
})().catch(e=>{console.error(e);process.exitCode=1;});
