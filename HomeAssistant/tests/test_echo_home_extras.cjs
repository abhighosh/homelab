const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const node=()=>({children:[],append(...x){this.children.push(...x)},replaceChildren(...x){this.children=x},remove(){}});
let Card;
const document={hidden:false,createElement:node};
vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-jukebox-card.js','utf8'),{
 HTMLElement:class{},document,window:{dispatchEvent:()=>{}},Event:class{},setTimeout,clearTimeout,customElements:{get:()=>undefined,define:(_,c)=>Card=c},
});
(async()=>{
 const card=Object.create(Card.prototype);
 card._config={mode:'next',player_entities:{Kitchen:'media_player.kitchen',Snug:'media_player.snug'}};
 card._selected='Kitchen';card.isConnected=true;card._revision=1;card._list=node();
 const calls=[];
 card._hass={callWS:async args=>{calls.push(args);return {response:{'media_player.kitchen':{
  current_item:{media_item:{media_type:'track'}},next_item:{queue_item_id:'shuffled-next',
   name:'Fallback',media_item:{name:'Actual next song',artists:[{name:'Artist'}]}},
 }}}}};
 await card._next();
 assert.equal(calls[0].service,'get_queue');
 assert.equal(calls[0].target.entity_id,'media_player.kitchen');
 assert.equal(card._list.children[0].children[0].children[0].textContent,'Actual next song');
 card.setAttribute=()=>{};card.removeAttribute=()=>{};
 const refresh=card._next;card._next=async()=>{};
 const skips=[];card._hass.callService=async(...args)=>skips.push(args);
 await card._playNext();
 assert.equal(skips[0][0],'media_player');assert.equal(skips[0][1],'media_next_track');
 assert.equal(skips[0][2].entity_id,'media_player.kitchen');
 card._hass.callWS=async()=>({response:{'media_player.kitchen':{next_item:{queue_item_id:'changed'}}}});
 await card._playNext();assert.equal(skips.length,1,'Never skip a different track after the queue changes');
 card._next=refresh;
 card._hass.callWS=async()=>({response:{'media_player.kitchen':{
   current_item:{media_item:{media_type:'radio'}},next_item:{name:'Must not show'},
 }}});
 await card._next();assert.equal(card._list.children[0].textContent,'Live radio');
 assert.equal(card._nextSignature,null);
 card._selected='Spotify';await card._next();
 assert.equal(card._list.children[0].textContent,'Next track unavailable');
 let Strategy;
 vm.runInNewContext(fs.readFileSync(__dirname+'/../frontend/echo-owner-strategy.js','utf8'),{
  HTMLElement:class{},structuredClone,customElements:{define:(_,c)=>Strategy=c},
 });
 const base={views:[{path:'home',sections:[{type:'grid',cards:[
  {type:'grid',cards:[{type:'picture-elements'}, {type:'weather-forecast'},
   {type:'custom:echo-navigation-card',compact_media:true,player_entities:{Kitchen:'media_player.kitchen'},card:{type:'media-control'}},
   {type:'conditional',card:{type:'sensor'}}]}, {type:'grid',columns:5,cards:[]},
 ]}]}]};
 const home=Strategy.scoped(base,'echo_show_7').views[0].sections[0];
 const rail=home.cards[0].cards.at(-1);
 assert.equal(rail.cards.length,4);assert.equal(rail.cards[0].mode,'next');
 assert.equal(rail.cards[0].owner_device,'echo_show_7');
 assert.match(home.cards[0].card_mod.style,/calc\(\(100% - 32px\) \/ 5\)/);
 assert.match(rail.card_mod.style,/gap:8px !important/);
 assert.match(home.cards[0].card_mod.style,/minmax\(0,var\(--echo-home-left-width\)\) minmax\(0,1fr\)/);
 assert.equal(rail.cards[1].tap_action.url_path,'ks://music-library');
 assert.equal(rail.cards[1].vertical,false);
 assert.match(rail.cards[1].card_mod.style['ha-tile-container$'],/justify-content:center/);
 assert.match(rail.cards[1].card_mod.style['.'],/flex:0 1 auto !important/);
 assert.match(rail.cards[1].card_mod.style['.'],/font-size:22px !important/);
 assert.match(rail.cards[2].card.content,/input_text.echo_travel_1_address/);
 assert.match(rail.cards[3].card.content,/input_text.echo_travel_2_address/);
 assert.match(rail.cards[2].card.content,/fresh/);
 assert.match(rail.cards[2].card.content,/mdi:car-clock/);
 assert.match(rail.cards[2].card.card_mod.style['ha-markdown$'],/traffic_level/);
 assert.match(rail.cards[2].card.card_mod.style['ha-markdown$'],/grid-template-columns:40px minmax\(0,1fr\)/);
 assert.match(rail.cards[2].card.card_mod.style['ha-markdown$'],/grid-row:1 \/ span 3/);
 assert.match(rail.cards[2].card.content,/<div><ha-icon icon="mdi:car-clock"><\/ha-icon><\/div>\s*<div class="travel-label">/);
 assert.equal(Strategy.scoped(base,'echo_show_1').views[0].sections[0].cards[0].cards.length,4);
 assert.equal(base.views[0].sections[0].cards[0].cards.length,4);
 const desktop=Strategy.responsiveHome(base).views[0].sections[0];
 const responsiveRail=desktop.cards[0].cards.at(-1);
 assert.equal(responsiveRail.type,'conditional');
 assert.equal(responsiveRail.conditions[0].media_query,'(min-width:1200px) and (min-height:780px)');
 assert.equal(responsiveRail.card.cards[0].owner_device,undefined);
 assert.equal(responsiveRail.card.cards[1].tap_action.navigation_path,'/echo-show/music-search');
 assert.match(desktop.cards[0].card_mod.style,/display:none/);
 assert.match(desktop.cards[0].card_mod.style,/calc\(\(100% - 48px\) \/ 5\)/);
 const desktopGraph=desktop.cards[0].cards.find(c=>c.type==='conditional' && c.card?.type==='sensor').card;
 assert.match(desktopGraph.card_mod.style['.'],/grid-template-columns:minmax\(0,1fr\)/);
 assert.match(desktopGraph.card_mod.style['hui-graph-header-footer$']['.'],/aspect-ratio:5 \/ 1/);
 assert.match(desktopGraph.card_mod.style['hui-graph-header-footer$']['hui-graph-base$'],/position:absolute/);
 assert.equal(Strategy.responsiveHome(Strategy.responsiveHome(base)).views[0].sections[0].cards[0].cards.length,5);
 const nativeRail=Strategy.responsiveHome(Strategy.scoped(base,'echo_show_1'),'echo_show_1')
   .views[0].sections[0].cards[0].cards.at(-1).card;
 assert.equal(nativeRail.cards[0].owner_device,'echo_show_1');
 assert.equal(nativeRail.cards[1].tap_action.url_path,'ks://music-library');
 assert.equal(base.views[0].sections[0].cards[0].cards.length,4);
 console.log('Home extras: native next-item response, live radio fallback, Show 8-only rail, editable travel destinations');
})().catch(e=>{console.error(e);process.exitCode=1});
