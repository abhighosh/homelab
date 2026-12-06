const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
let Strategy;
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-owner-strategy.js','utf8'),{
  HTMLElement:class{},customElements:{define:(_,c)=>Strategy=c}
});
const sample={views:[{path:'home',cards:[
  {type:'tile',entity:'sensor.example',card_mod:{style:{'.':'ha-card{height:56px}', 'ha-tile-container$':'keep'}}},
  {type:'custom:echo-lighting-card'},
  {type:'custom:echo-jukebox-card',scope:'owner'},
  {type:'custom:echo-loading-card',card:{type:'custom:apexcharts-card',
    apex_config:{legend:{position:'bottom'},xaxis:{labels:{datetimeUTC:false}}},
    yaxis:[{id:'temperature',apex_config:{stepSize:2}}]}},
  {type:'media-control',entity:'media_player.kitchen'},
  {type:'entities',entities:[{type:'custom:echo-select-row',entity:'input_select.echo_media_player'}]},
  {type:'picture-elements',elements:[
    {type:'state-label',entity:'sensor.echo_recent_detections_heading',style:{top:'20%','font-size':'16px'}},
    {type:'state-label',entity:'sensor.echo_recent_detection_1',style:{top:'42%','font-size':'13px'}},
    {type:'state-label',entity:'sensor.time',style:{'font-size':'56px'}},
  ]},
]}]};
const original=JSON.stringify(sample);
const mediaLayout={views:[{path:'media',sections:[{type:'grid',cards:[
  {type:'grid',columns:1,grid_options:{columns:5},cards:[{type:'tile'},
    {type:'conditional',card:{type:'tile',name:'Browse music'}}]},
]}]}]};
const mediaSection=Strategy.scoped(mediaLayout,'echo_show_7').views[0].sections[0];
assert.match(mediaSection.card_mod.style,/176px 72px/);
assert.match(mediaSection.cards[0].cards[1].card.card_mod.style['.'],/height:84px !important/);
assert.equal(Strategy.scoped(mediaLayout,'echo_show_1').views[0].sections[0].card_mod,undefined);
const equipment={views:[{path:'overview',sections:[{type:'grid',cards:[
  {type:'heading',heading:'Vacuum',grid_options:{columns:24}},
]}]}]};
const equipmentHeading=Strategy.scoped(equipment,'echo_show_7').views[0].sections[0].cards[0];
assert.equal(equipmentHeading.grid_options.rows,0.75);
assert.equal(equipmentHeading.grid_options.columns,24);
assert.match(equipmentHeading.card_mod.style,/padding-top:16px/);
const titledSection={type:'grid',title:'Mower',cards:[{type:'tile'}]};
const explicitSection=Strategy.scoped(titledSection,'echo_show_7');
assert.equal(explicitSection.title,undefined);
assert.equal(explicitSection.cards[0].heading,'Mower');
assert.equal(explicitSection.cards[0].grid_options.rows,0.75);
assert.equal(Strategy.scoped(titledSection,'echo_show_1').title,'Mower');
assert.equal(Strategy.scoped(equipment,'echo_show_1').views[0].sections[0].cards[0].card_mod,undefined);
const presence={type:'markdown',content:"{% set cat = states('sensor.cat_collar_confirmed_room') %}"};
const largePresence=Strategy.scoped(presence,'echo_show_7');
assert.match(largePresence.card_mod.style['ha-markdown$'],/font-size:22px !important/);
assert.match(largePresence.card_mod.style['ha-markdown$'],/width:100% !important/);
assert.equal(Strategy.scoped(presence,'echo_show_1').card_mod,undefined);
const result=Strategy.scoped(sample,'echo_show_7').views[0].cards;
assert.match(result[0].card_mod.style['.'],/primary-font-size:18px/);
assert.match(result[0].card_mod.style['.'],/height:56px/);
assert.match(result[0].card_mod.style['.'],/min-height:72px/);
assert.match(result[0].card_mod.style['ha-tile-container$'],/padding:12px 16px/);
assert.match(result[0].card_mod.style['ha-tile-container$'],/^keep/);
assert.match(result[1].card_mod.style,/room-name.*font-size:18px/);
assert.match(result[1].card_mod.style,/\.scene\.scene\{height:80px;min-height:80px;padding:12px 16px;gap:6px\}/);
assert.match(result[2].card_mod.style,/font-size:18px/);
const chart=result[3].card;
assert.match(chart.card_mod.style,/box-sizing:border-box;padding:16px !important/);
assert.match(chart.card_mod.style,/point-annotation-label\{font-size:18px !important;font-weight:600 !important/);
assert.equal(chart.apex_config.legend.position,'bottom');
assert.equal(chart.apex_config.legend.fontSize,'18px');
assert.equal(chart.apex_config.xaxis.labels.datetimeUTC,false);
assert.equal(chart.yaxis[0].apex_config.stepSize,2);
assert.equal(chart.yaxis[0].apex_config.labels.style.fontSize,'18px');
assert.equal(chart.apex_config.xaxis.labels.style.fontSize,'18px');
assert.equal(chart.apex_config.xaxis.labels.datetimeFormatter.hour,'HH:mm');
assert.match(result[4].card_mod.style,/font-size:30px/);
assert.match(result[5].card_mod.style,/font-size-m:18px/);
assert.equal(result[6].elements[0].style['font-size'],'18px');
assert.equal(result[6].elements[1].style['font-size'],'16px');
assert.equal(result[6].elements[1].style.top,'42%');
assert.equal(result[6].elements[2].style['font-size'],'56px');
for(let n=1;n<=6;n++){
 const cards=Strategy.scoped(sample,'echo_show_'+n).views[0].cards;
 assert.equal(cards[1].card_mod,undefined);
 assert.equal(cards[3].card.apex_config.legend.fontSize,undefined);
}
assert.equal(JSON.stringify(sample),original);
const home={views:[{path:'home',sections:[{type:'grid',cards:[
  {type:'grid',cards:[{type:'custom:echo-navigation-card',compact_media:true,card:{type:'media-control'}},
    {type:'conditional',card:{type:'sensor'}}]},
  {type:'grid',columns:5,cards:[{type:'tile'}]},
  {type:'custom:echo-lighting-card',compact:true,layout:'horizontal'},
]}]}]};
const roomy=Strategy.scoped(home,'echo_show_7').views[0].sections[0];
assert.match(roomy.card_mod.style,/100dvh - 340px/);
assert.match(roomy.card_mod.style,/--ha-section-grid-row-gap:8px/);
assert.doesNotMatch(roomy.card_mod.style,/margin-top:4px/);
assert.match(roomy.card_mod.style,/min-height:clamp\(72px,calc\(100dvh - 700px\),104px\)/);
assert.match(roomy.cards[0].card_mod.style,/gap:8px !important/);
assert.match(roomy.cards[0].card_mod.style,/100% - 32px/);
assert.match(roomy.cards[0].card_mod.style,/grid-template-rows:156px 120px minmax\(0,1fr\)/);
assert.match(roomy.cards[1].card_mod.style,/gap:8px !important/);
assert.match(roomy.cards[0].cards[0].card.card_mod.style,/padding:24px/);
assert.match(roomy.cards[0].cards[0].card.card_mod.style,/--ha-icon-button-size:64px !important/);
assert.match(roomy.cards[0].cards[0].card.card_mod.style,/--mdc-icon-size:44px !important/);
assert.match(roomy.cards[0].cards[1].card.card_mod.style,/grid-template-rows:28px 32px minmax\(0,1fr\)/);
assert.match(roomy.cards[0].cards[1].card.card_mod.style,/padding:4px 0 0/);
assert.equal(Strategy.scoped(home,'echo_show_1').views[0].sections[0].card_mod,undefined);
assert.equal(fs.readFileSync(__dirname+'/../frontend/echo-owner-strategy.js','utf8'),
  fs.readFileSync(__dirname+'/../config/www/echo-owner-strategy.js','utf8'));
console.log('Show 8 typography: native/custom cards and chart labels scaled, media sizes retained, six Shows unchanged');
