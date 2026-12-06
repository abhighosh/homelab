// One dashboard design, device-local selection. HA's supported strategy API
// resolves the common YAML once at load; no ongoing polling or DOM rewriting.
class EchoOwnerStrategy extends HTMLElement {
  static withPlaybackFeedback(config){
    const result=JSON.parse(JSON.stringify(config));
    const wrap=value=>{
      if(Array.isArray(value))return value.map(wrap);
      if(!value || typeof value!=='object')return value;
      if(value.type==='custom:echo-navigation-card')return value;
      if(value.type==='media-control'){
        const {grid_options,...card}=value;
        return {type:'custom:echo-navigation-card',controls_only:true,playback_feedback:true,
          ...(grid_options?{grid_options}:{}),card};
      }
      return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,wrap(v)]));
    };
    result.views=(result.views||[]).map(view=>['media','music'].includes(view.path)?wrap(view):view);
    return result;
  }
  static homeExtras(media, device) {
    const native = Boolean(device);
    return {type:'grid',echo_home_extras:true,columns:1,square:false,cards:[
      {type:'custom:echo-jukebox-card',mode:'next',scope:'owner',
        ...(device ? {owner_device:device} : {}),player_entities:media.player_entities},
      {type:'tile',entity:'sensor.echo_music_progress',name:'Browse music',
        icon:'mdi:music-box-multiple-outline',hide_state:true,vertical:false,
        card_mod:{style:{
          '.':'ha-card{height:100%;box-sizing:border-box} ha-tile-info{flex:0 1 auto !important;width:auto !important;max-width:calc(100% - 60px)} .primary{font-size:22px !important;line-height:28px !important;font-weight:500} ha-tile-icon{--mdc-icon-size:36px;--ha-icon-size:36px}',
          'ha-tile-container$':'.container .row .content{justify-content:center;box-sizing:border-box;padding:12px 16px !important;gap:12px !important;min-height:0 !important}',
        }},
        tap_action:native ? {action:'url',url_path:'ks://music-library'}
          : {action:'navigate',navigation_path:'/echo-show/music-search'},
        icon_tap_action:native ? {action:'url',url_path:'ks://music-library'}
          : {action:'navigate',navigation_path:'/echo-show/music-search'},
        hold_action:{action:'navigate',navigation_path:'/echo-show/music-search'}},
      this.travelTile(1),this.travelTile(2),
    ]};
  }
  static responsiveHome(config, device) {
    const result = JSON.parse(JSON.stringify(config));
    // CSS and HA's screen condition both respond to resizing without reloading.
    // Require height too: wide, short windows should retain the compact layout.
    const query = '(min-width:1200px) and (min-height:780px)';
    for (const view of result.views || []) {
      if (view.path !== 'home') continue;
      for (const section of view.sections || []) {
        const top = section.cards?.[0];
        if (top?.type !== 'grid' || section.cards?.[1]?.columns !== 5) continue;
        const media = top.cards?.find(c=>c.compact_media);
        if (!media || top.cards.some(c=>c.echo_home_extras)) continue;
        const rail = this.homeExtras(media, device);
        this.appendStyle(rail, ':host{height:100%;min-height:0} #root{height:100%;grid-template-rows:repeat(4,minmax(0,1fr));gap:12px !important} #root>*{height:100%;min-height:0}');
        top.cards.push({type:'conditional',echo_home_extras:true,
          conditions:[{condition:'screen',media_query:query}],card:rail});
        this.appendStyle(section, `@media ${query}{
          .card:first-child{height:clamp(440px,calc(100dvh - 340px),460px) !important}
        }`);
        this.appendStyle(top, `
          #root>:last-child{display:none}
          @media ${query}{
            #root{--echo-home-original-artwork:clamp(440px,calc(100dvh - 340px),460px);
              --echo-home-left-width:calc((100% - 24px - var(--echo-home-original-artwork)) / 1.85);
              grid-template-columns:minmax(0,var(--echo-home-left-width)) minmax(0,1fr) minmax(0,calc((100% - 48px) / 5)) !important;
              grid-template-rows:156px 120px minmax(0,1fr) !important;gap:12px !important}
            #root>:nth-child(1){grid-area:1 / 1 / 2 / 2 !important}
            #root>:nth-child(2){grid-area:2 / 1 / 3 / 2 !important}
            #root>:nth-child(3){grid-area:1 / 2 / 4 / 3 !important}
            #root>:nth-child(4){display:block;grid-area:3 / 1 / 4 / 2 !important}
            #root>:last-child{display:block;grid-area:1 / 3 / 4 / 4 !important}
          }
        `);
        const graph = top.cards.find(c=>c.type==='conditional' && c.card?.type==='sensor');
        if (graph) {
          const original = graph.conditions?.find(c=>c.condition==='screen')?.media_query;
          graph.conditions = [{condition:'screen',media_query:original ? `${original}, ${query}` : query}];
          this.appendStyle(graph.card, `@media ${query}{
            ha-card{display:grid !important;grid-template-columns:minmax(0,1fr);grid-template-rows:28px 32px minmax(0,1fr);padding:12px 0 0;box-sizing:border-box}
            .header{padding:0 16px !important}.name,.icon{line-height:28px !important}
            .info{margin:0 !important;padding:0 16px !important;line-height:32px !important}
            .footer{min-height:0;padding:4px 0 0;box-sizing:border-box;position:relative}
            hui-graph-header-footer{display:block;height:100%;min-height:0}
          }`);
          // Native coordinates use width/5, even when a short grid row gives
          // the SVG less height. Retain that natural viewBox, then fit the SVG
          // to the footer instead of clipping a wide graph's higher points.
          const style = graph.card.card_mod.style;
          graph.card.card_mod.style = {
            ...(typeof style === 'object' ? style : {'.':style}),
            'hui-graph-header-footer$': {
              '.': `@media ${query}{hui-graph-base{height:auto !important;aspect-ratio:5 / 1}}`,
              'hui-graph-base$': `@media ${query}{svg{position:absolute;inset:0;width:100%;height:100%}}`,
            },
          };
        }
      }
    }
    return result;
  }
  static travelTile(slot) {
    const prefix = `input_text.echo_travel_${slot}_`;
    const sensor = `sensor.echo_travel_${slot}`;
    return {type:'custom:echo-navigation-card',navigation_path:'/echo-show/travel-settings',card:{
      type:'markdown',content:`
{% set label = states('${prefix}name') | trim %}
{% set address = states('${prefix}address') | trim %}
{% set minutes = state_attr('${sensor}', 'minutes') %}
{% set fetched = state_attr('${sensor}', 'fetched_at') | float(0) %}
{% set fresh = as_timestamp(now()) - fetched < 900 %}
{% set matching = state_attr('${sensor}', 'destination') == address %}
{% set error = state_attr('${sensor}', 'error') %}
<div><ha-icon icon="mdi:car-clock"></ha-icon></div>
<div class="travel-label">{{ (label if label not in ['', 'unknown', 'unavailable'] else 'Destination ${slot}') | e }}</div>
{% if address in ['', 'unknown', 'unavailable'] %}
<div class="travel-value">Set destination</div><div class="travel-caption">Tap to configure</div>
{% elif not is_state('input_boolean.echo_travel_enabled', 'on') %}
<div class="travel-value">Enable travel</div><div class="travel-caption">Review location sharing</div>
{% elif is_state('${sensor}', 'ok') and minutes is number and matching and fresh %}
<div class="travel-value">{{ minutes | round(0, 'ceil') | int }} min drive</div>
<div class="travel-caption">Arrive {{ (now() + timedelta(minutes=minutes)).strftime('%H:%M') }}</div>
{% else %}
<div class="travel-value">{{ 'Updating…' if not matching else 'Travel time unavailable' }}</div>
<div class="travel-caption">{{ 'Check starting point' if error == 'origin_unavailable' else 'Address not found' if error == 'destination_not_found' else 'Address lookup unavailable' if error == 'address_lookup_unavailable' else 'Traffic data unavailable' if not fetched else 'Traffic data is out of date' }}</div>
{% endif %}`,card_mod:{style:{
        '.':'ha-card{height:100%;box-sizing:border-box;padding:12px 16px;display:flex;align-items:center} ha-markdown{padding:0 !important;width:100%}',
        'ha-markdown$':`ha-markdown-element{display:grid;grid-template-columns:40px minmax(0,1fr);column-gap:12px;align-items:center} ha-markdown-element>div{grid-column:2;min-width:0} ha-markdown-element>div:first-of-type{grid-column:1;grid-row:1 / span 3;align-self:center} ha-markdown-element>div:nth-of-type(2){font-size:16px;line-height:24px;color:var(--secondary-text-color);white-space:nowrap;overflow:hidden;text-overflow:ellipsis} ha-icon{display:flex;align-items:center;justify-content:center;width:40px;height:40px;border-radius:50%;background:rgba(127,127,127,.16);--mdc-icon-size:28px;color:{{ {'clear':'var(--success-color, #43a047)','moderate':'var(--warning-color, #ffc107)','heavy':'var(--error-color, #db4437)'}.get(state_attr('${sensor}', 'traffic_level'), 'var(--secondary-text-color)') if is_state('${sensor}', 'ok') and as_timestamp(now()) - (state_attr('${sensor}', 'fetched_at') | float(0)) < 900 else 'var(--secondary-text-color)' }}} ha-markdown-element>div:nth-of-type(3){font-size:24px;line-height:30px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis} ha-markdown-element>div:nth-of-type(4){font-size:16px;line-height:22px;color:var(--secondary-text-color)}`,
      }},
    }};
  }
  static appendStyle(card, css) {
    const mod = card.card_mod || {};
    const previous = mod.style;
    card.card_mod = {...mod, style: typeof previous === 'object' && previous !== null
      ? {...previous, '.': (previous['.'] || '') + css}
      : (previous || '') + css};
  }
  static show8Typography(card) {
    const type = card.type || '';
    if (type === 'grid' && ['Vacuum','Mower','Ubuntu Desktop'].includes(card.title)) {
      const heading = {type:'heading',heading:card.title,tap_action:{action:'none'}};
      this.show8Typography(heading);
      card.cards = [heading,...(card.cards || [])];
      delete card.title;
    }
    if (type === 'heading' && ['Vacuum','Mower','Ubuntu Desktop'].includes(card.heading)) {
      card.grid_options = {...card.grid_options, rows:0.75};
      this.appendStyle(card, ':host{box-sizing:border-box;padding-top:16px}');
      return;
    }
    if (type === 'state-label' && /^sensor\.echo_recent_detection/.test(card.entity || '')) {
      card.style = {...card.style, 'font-size': card.entity.endsWith('_heading') ? '18px' : '16px'};
      return;
    }
    const stock = ['tile', 'button', 'entities', 'markdown', 'sensor', 'thermostat',
      'weather-forecast', 'picture-elements', 'grid', 'horizontal-stack', 'vertical-stack'];
    if (!stock.includes(type) && !type.startsWith('custom:')) return;
    this.appendStyle(card, `
      :host {
        --ha-font-size-xs:14px; --ha-font-size-s:16px; --ha-font-size-m:18px;
        --ha-font-size-l:20px; --ha-font-size-xl:24px; --ha-font-size-2xl:28px;
        --ha-tile-info-primary-font-size:18px; --ha-tile-info-secondary-font-size:16px;
        --ha-tile-info-primary-line-height:24px; --ha-tile-info-secondary-line-height:20px;
        --ha-card-header-font-size:22px; --mdc-typography-body1-font-size:18px;
        --mdc-typography-body2-font-size:16px; --mdc-typography-button-font-size:18px;
        --mdc-typography-subtitle1-font-size:18px; --mdc-typography-subtitle2-font-size:16px;
        --mdc-icon-size:28px; --echo-clock-date-size:18px;
        font-size:18px;
      }
    `);
    if (type === 'grid') this.appendStyle(card, ':host{--ha-section-grid-row-height:72px}');
    if (type === 'markdown' && card.content?.includes('sensor.cat_collar_confirmed_room')) {
      this.appendStyle(card, ':host{--ha-card-header-font-size:24px}');
      const style = card.card_mod.style;
      card.card_mod.style = typeof style === 'string' ? {'.':style} : {...style};
      const key = 'ha-markdown$';
      card.card_mod.style[key] = (card.card_mod.style[key] || '') + `
        table{width:100% !important;font-size:22px !important;line-height:28px !important}
        th,td{font-size:22px !important;line-height:28px !important;padding:12px !important}
      `;
    }
    if (type === 'tile') {
      this.appendStyle(card, ':host{--row-height:72px} ha-card{min-height:72px}');
      // The native content lives in its own shadow root; preserve any existing overrides.
      const style = card.card_mod.style;
      card.card_mod.style = typeof style === 'string' ? {'.':style} : {...style};
      const key = 'ha-tile-container$';
      const padding = '.content{padding:12px 16px !important;gap:12px !important;min-height:72px !important}';
      const existing = card.card_mod.style[key];
      card.card_mod.style[key] = typeof existing === 'object' && existing !== null
        ? {...existing, '.':(existing['.'] || '') + padding}
        : (existing || '') + padding;
    }
    if (type === 'custom:echo-jukebox-card') this.appendStyle(card, `
      h2{font-size:22px} .status{font-size:16px}
      .name,.library .name{font-size:18px;line-height:24px}
      .detail,.library .detail{font-size:15px;line-height:20px}
      .caption{font-size:14px;line-height:18px} .empty{font-size:18px}
    `);
    if (type === 'custom:echo-lighting-card') this.appendStyle(card, `
      :host{--row-height:72px}
      :host(.horizontal) .compact-shell{min-height:72px;padding:14px 16px}
      label,.caption,.error,.status{font-size:16px}
      .scene.scene{height:80px;min-height:80px;padding:12px 16px;gap:6px}
      .scene span{font-size:18px;line-height:22px}
      .compact-shell .room-name{font-size:18px;line-height:24px}
      .compact-shell .summary .status,.compact-shell .status{font-size:15px;line-height:20px}
      .compact-shell .body button,:host(.horizontal) .body button{font-size:16px}
      .dimmer output{font-size:16px;flex-basis:42px}
    `);
    if (type === 'custom:echo-loading-card') this.appendStyle(card, 'ha-card{font-size:18px}');
    if (type === 'custom:apexcharts-card') {
      this.appendStyle(card, `
        ha-card{box-sizing:border-box;padding:16px !important}
        #header{padding:0 0 4px !important}
        .apexcharts-point-annotation-label{font-size:18px !important;font-weight:600 !important}
      `);
      const apex = card.apex_config ||= {};
      apex.legend = {...apex.legend, fontSize:'18px'};
      apex.tooltip = {...apex.tooltip, style:{...apex.tooltip?.style, fontSize:'18px'}};
      apex.dataLabels = {...apex.dataLabels, style:{...apex.dataLabels?.style, fontSize:'16px'}};
      apex.noData = {...apex.noData, style:{...apex.noData?.style, fontSize:'18px'}};
      apex.xaxis = {...apex.xaxis, labels:{...apex.xaxis?.labels,
        hideOverlappingLabels:true,
        datetimeFormatter:{...apex.xaxis?.labels?.datetimeFormatter, hour:'HH:mm',minute:'HH:mm'},
        style:{...apex.xaxis?.labels?.style, fontSize:'18px'}}};
      this.appendStyle(card, '.apexcharts-tooltip,.apexcharts-tooltip *{font-size:18px !important}');
      const updated = apex.chart?.events?.updated;
      if (typeof updated === 'string') apex.chart.events.updated =
        updated.replace("fontSize: '11px'", "fontSize: '16px'");
      for (const axis of card.yaxis || []) {
        const axisConfig = axis.apex_config ||= {};
        axisConfig.labels = {...axisConfig.labels, style:{...axisConfig.labels?.style, fontSize:'18px'}};
        if (axisConfig.title) axisConfig.title = {...axisConfig.title,
          style:{...axisConfig.title.style,fontSize:'18px'}};
      }
    }
  }
  static scoped(config, device) {
    const names = new Set(['media_player', 'music_last_item', 'music_phase',
      'music_progress', 'recent_music', 'music_busy', 'mix_available',
      'endless_mix_active', 'shuffle_mode', 'media_shuffle',
      'start_queue_mix', 'set_shuffle', 'play_recent_music']);
    const rewrite = value => {
      if (typeof value === 'string') return value.replace(
        /\b(input_select|input_text|script|binary_sensor|sensor|switch|select)\.echo_(\w+)\b/g,
        (full, domain, name) => names.has(name) && full !== 'sensor.echo_recent_music'
          ? `${domain}.${device}_owner_${name}` : full);
      if (Array.isArray(value)) return value.map(rewrite);
      if (value && typeof value === 'object') {
        const output = Object.fromEntries(Object.entries(value).map(([k,v]) => [k,rewrite(v)]));
        if (output.type === 'custom:echo-jukebox-card' && output.scope === 'owner') output.owner_device = device;
        if (device === 'echo_show_7') this.show8Typography(output);
        // Enrolled Kitchen Show 8 only; retain Show 5 and desktop typography.
        // Apply inside the stock card so artwork and playback controls stay native.
        if (device === 'echo_show_7' && output.type === 'media-control') {
          const typography = `
            .media-info {font-size:22px !important;line-height:1.3 !important}
            .media-info hui-marquee {font-size:30px !important;font-weight:500;
              line-height:1.2 !important;margin:0 0 4px !important}
          `;
          const mod = output.card_mod || {};
          const previous = mod.style;
          output.card_mod = {...mod, style: typeof previous === 'object' && previous !== null
            ? {...previous, '.': (previous['.'] || '') + typography}
            : (previous || '') + typography};
        }
        return output;
      }
      return value;
    };
    const result = rewrite(config);
    if (device === 'echo_show_7') {
      for (const view of result.views || []) {
        if (view.path === 'media') {
          for (const section of view.sections || []) {
            this.appendStyle(section,
              '.container{grid-template-rows:minmax(0,1fr) 176px 72px !important}');
            const rail = section.cards?.find(c =>
              c.type === 'grid' && c.columns === 1 && c.grid_options?.columns === 5);
            if (rail) {
              this.appendStyle(rail, ':host{height:100%} #root{height:100%;grid-template-rows:repeat(2,minmax(0,1fr));gap:8px}');
              for (const entry of rail.cards || []) {
                const tile = entry.type === 'conditional' ? entry.card : entry;
                if (tile?.type === 'tile') this.appendStyle(tile,
                  'ha-card{height:84px !important;min-height:84px !important}');
              }
            }
          }
        }
        if (view.path === 'climate') {
          for (const section of view.sections || []) this.appendStyle(section,
            '.card:nth-child(-n+2){height:clamp(184px,calc(100dvh - 256px),608px) !important}');
        }
        if (view.path !== 'home') continue;
        for (const section of view.sections || []) {
          // Keep one gap size across both nested grids and their section.
          if (section.cards?.[0]?.type === 'grid' && section.cards?.[1]?.columns === 5) {
            this.appendStyle(section, `
              /* The Sections view already supplies 8px above this section. */
              :host{--ha-section-grid-row-gap:8px;--ha-section-grid-column-gap:8px;--grid-card-gap:8px}
              .card:first-child{height:clamp(120px,calc(100dvh - 340px),460px) !important}
              .card:nth-child(2){min-height:152px}
              .card:nth-child(3){min-height:clamp(72px,calc(100dvh - 700px),104px)}
            `);
            for (const grid of section.cards.filter(c => c.type === 'grid')) {
              this.appendStyle(grid, '#root{gap:8px !important}');
            }
            const top = section.cards[0];
            this.appendStyle(top, `
              #root{grid-template-rows:156px 120px minmax(0,1fr) !important}
            `);
            const clock = top.cards?.find(c => c.type === 'picture-elements');
            if (clock) this.appendStyle(clock, `
              :host{
                --echo-clock-font-size:92px;--echo-clock-date-size:20px;
                --echo-clock-date-top:calc(50% - 48px);
                --echo-clock-time-top:calc(50% + 16px);
              }
            `);
            const weather = top.cards?.find(c => c.type === 'weather-forecast');
            if (weather) this.appendStyle(weather,
              'ha-card{box-sizing:border-box;padding-top:12px !important;padding-bottom:12px !important}');
            const temperature = top.cards?.find(c => c.type === 'conditional' && c.card?.type === 'sensor')?.card;
            if (temperature) this.appendStyle(temperature, `
              ha-card{display:grid !important;grid-template-columns:minmax(0,1fr);
                grid-template-rows:28px 32px minmax(0,1fr);
                box-sizing:border-box;padding:12px 0 0}
              .header{padding:0 16px !important}
              .name,.icon{line-height:28px !important}
              .info{margin:0 !important;padding:0 16px !important;line-height:32px !important}
              .footer{min-height:0;padding:4px 0 0;box-sizing:border-box}
              hui-graph-header-footer{display:block;height:100%;min-height:0}
            `);
            const media = section.cards[0].cards?.find(c =>
              c.type === 'custom:echo-navigation-card' && c.compact_media);
            if (media?.card) this.appendStyle(media.card, `
              .player.player{padding:24px !important;box-sizing:border-box}
              .controls.controls ha-icon-button{
                --ha-icon-button-size:64px !important;--mdc-icon-size:44px !important;
              }
              .controls.controls .start,.controls.controls .end{gap:8px}
            `);
            if (media && !top.cards.some(c=>c.echo_home_extras)) {
              const rail = this.homeExtras(media, device);
              for (const card of rail.cards) this.show8Typography(card);
              this.appendStyle(rail, ':host{height:100%;min-height:0} #root{height:100%;grid-template-rows:repeat(4,minmax(0,1fr));gap:8px !important} #root>*{height:100%;min-height:0}');
              top.cards.push(rail);
              this.appendStyle(top, `
                #root{--echo-home-original-artwork:min(460px,calc(100dvh - 340px));
                  --echo-home-left-width:calc((100% - 16px - var(--echo-home-original-artwork)) / 1.85);
                  grid-template-columns:minmax(0,var(--echo-home-left-width)) minmax(0,1fr) minmax(0,calc((100% - 32px) / 5)) !important}
                #root>:nth-child(3){grid-area:1 / 2 / 4 / 3 !important}
                #root>:last-child{grid-area:1 / 3 / 4 / 4 !important}
              `);
            }
          }
        }
      }
    }
    return result;
  }
  static async generate(config, hass) {
    const dashboard = this.withPlaybackFeedback(await hass.callWS({type:'lovelace/config', url_path:'echo-owner-template'}));
    const bridge = window.kioskSatellite;
    if (!bridge?.getDeviceInfo) return this.responsiveHome(dashboard); // Keep desktop's shared selector.
    let info = await bridge.getDeviceInfo();
    if (typeof info === 'string') info = JSON.parse(info);
    // Match the native device name to the enrolled MA speaker, as with lighting.
    const matches = Object.values(hass.states).filter(s => /^media_player\.echo_show_[1-9]\d*$/.test(s.entity_id)
      && s.attributes.friendly_name === info.name);
    if (matches.length !== 1) throw new Error('This Echo needs its music identity enrolled; no shared speaker will be selected.');
    const device = matches[0].entity_id.split('.')[1];
    if (!hass.states[`input_select.${device}_owner_media_player`]) throw new Error('Per-device music helpers are not loaded yet.');
    const scoped = this.scoped(dashboard, device);
    return device === 'echo_show_7' ? scoped : this.responsiveHome(scoped, device);
  }
}
customElements.define('ll-strategy-dashboard-echo-owner', EchoOwnerStrategy);
