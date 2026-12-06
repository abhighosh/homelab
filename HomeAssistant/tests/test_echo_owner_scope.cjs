const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');let Strategy;
const window={};
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-owner-strategy.js','utf8'),{
 HTMLElement:class{},window,customElements:{define:(_,c)=>Strategy=c}
});
const base={views:[{cards:[{entity:'input_select.echo_media_player'},
 {type:'custom:echo-jukebox-card',scope:'owner'},
 {entity:'sensor.echo_recent_music'}, {entity:'select.echo_recent_music'},
 {entity:'binary_sensor.echo_mix_available'}, {action:'script.echo_start_queue_mix'},
 {entity:'media_player.kitchen'}, {navigation_path:'/echo-show/media'}]}]};
(async()=>{
 const hass={callWS:async()=>base,states:{}};
 assert.deepEqual(JSON.parse(JSON.stringify(await Strategy.generate({},hass))),base);
 for(let n=1;n<=7;n++){
  const device='echo_show_'+n,name='Show '+n;
  hass.states['media_player.'+device]={entity_id:'media_player.'+device,attributes:{friendly_name:name}};
  hass.states['input_select.'+device+'_owner_media_player']={state:'Kitchen'};
  window.kioskSatellite={getDeviceInfo:async()=>JSON.stringify({name})};
  const result=await Strategy.generate({},hass),cards=result.views[0].cards;
  assert.equal(cards[0].entity,`input_select.${device}_owner_media_player`);
  assert.equal(cards[1].owner_device,device);
  assert.equal(cards[2].entity,'sensor.echo_recent_music');
  assert.equal(cards[3].entity,`select.${device}_owner_recent_music`);
  assert.equal(cards[4].entity,`binary_sensor.${device}_owner_mix_available`);
  assert.equal(cards[5].action,`script.${device}_owner_start_queue_mix`);
  assert.equal(cards[6].entity,'media_player.kitchen');
  assert.equal(cards[7].navigation_path,'/echo-show/media');
 }
 assert.equal(base.views[0].cards[0].entity,'input_select.echo_media_player');
 const artwork={type:'custom:echo-navigation-card',card:{type:'media-control',entity:'media_player.kitchen'}};
 for(let n=1;n<=7;n++){
   const card=Strategy.scoped(artwork,'echo_show_'+n).card;
   if(n===7) assert.match(card.card_mod.style,/font-size:30px/);
   else assert.equal(card.card_mod,undefined);
 }
 assert.equal(artwork.card.card_mod,undefined);
 const existing={type:'media-control',card_mod:{style:{'.':'ha-card{height:100%}',other:'kept'}}};
 const enlarged=Strategy.scoped(existing,'echo_show_7');
 assert.match(enlarged.card_mod.style['.'],/height:100%/);
 assert.match(enlarged.card_mod.style['.'],/font-size:22px/);
 assert.equal(enlarged.card_mod.style.other,'kept');
 const native={views:[{path:'media',cards:[{type:'conditional',card:{type:'media-control',entity:'media_player.kitchen',grid_options:{columns:12}}}]}]};
 const observed=Strategy.withPlaybackFeedback(native).views[0].cards[0].card;
 assert.equal(observed.type,'custom:echo-navigation-card');assert.equal(observed.controls_only,true);
 assert.equal(observed.playback_feedback,true);assert.equal(observed.card.type,'media-control');
 assert.equal(observed.grid_options.columns,12);assert.equal(observed.card.grid_options,undefined);
 assert.equal(native.views[0].cards[0].card.type,'media-control');
 window.kioskSatellite={getDeviceInfo:async()=>({name:'Not enrolled'})};
 await assert.rejects(()=>Strategy.generate({},hass),/identity enrolled/);
 console.log('Owner scoping: all seven independent, common library and routes retained, unknown device fails closed');
})().catch(e=>{console.error(e);process.exitCode=1});
