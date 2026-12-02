// Room-aware shell around Home Assistant's stock lighting cards.
// Guest locking is a trusted-guest UI policy, not an HA authorization boundary.
class EchoLightingCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: 'open'});
    this.shadowRoot.innerHTML = `
      <style>
        :host {display:block;min-width:0}
        header {display:flex;align-items:center;gap:12px;margin:0 0 12px}
        .room {flex:1;min-width:0} label {display:block;font-size:12px;color:var(--secondary-text-color);margin-bottom:4px}
        select {box-sizing:border-box;width:100%;max-width:340px;font:inherit;color:var(--primary-text-color);background:var(--ha-card-background,var(--card-background-color));border:1px solid var(--divider-color);border-radius:12px;padding:10px 14px;min-height:44px}
        h2 {font-size:24px;margin:0;font-weight:500} .status {font-size:13px;color:var(--secondary-text-color);margin-top:4px}
        .actions {display:flex;gap:8px} button {min-height:44px;padding:0 16px;border:1px solid var(--divider-color);border-radius:12px;background:var(--ha-card-background,var(--card-background-color));color:var(--primary-text-color);font:inherit;cursor:pointer}
        button:disabled {opacity:.45;cursor:default} button:focus-visible,select:focus-visible {outline:2px solid var(--primary-color);outline-offset:2px}
        .body {display:grid;grid-template-columns:minmax(0,2fr) minmax(0,1fr);gap:12px;align-items:start}
        .main,.details {display:grid;gap:12px;min-width:0} .lights {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
        .details {position:sticky;top:12px;gap:6px} .scenes {display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
        .scene {box-sizing:border-box;display:flex;flex-direction:column;justify-content:center;align-items:center;gap:4px;text-align:center;width:100%;padding:4px 8px;height:54px;min-height:54px}
        .scene ha-icon {--mdc-icon-size:22px;display:block;width:22px;height:22px;color:var(--primary-color);flex-shrink:0}
        .scene span {max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:14px;line-height:16px}
        .caption {margin:0;color:var(--secondary-text-color);font-size:13px} .empty {grid-column:1/-1}
        .error {color:var(--error-color);font-size:13px;margin-top:8px}
        :host(.compact){height:100%}.compact-shell{height:100%;box-sizing:border-box;padding:12px;display:flex;flex-direction:column;overflow:hidden}
        .compact-shell header{flex-direction:column;align-items:stretch;gap:6px;margin:0}.compact-shell h2{font-size:20px}
        .summary{display:flex;align-items:center;gap:10px}.summary ha-icon{--mdc-icon-size:28px;flex:none}.summary-text{flex:1;min-width:0}
        .compact-shell .room-name{font-size:15px;line-height:18px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .compact-shell .summary .status{font-size:11px;line-height:14px;margin:0}
        .compact-shell .actions{display:grid;grid-template-columns:1fr 1fr;gap:8px;width:100%;margin-left:0}.compact-shell .actions button{padding:0 8px}
        .compact-shell .body{display:flex;flex-direction:column;align-items:stretch;gap:6px;margin-top:auto;padding-top:4px}.compact-shell .body button{width:100%;font-size:14px;min-height:40px}
        .dimmer{display:flex;align-items:center;gap:8px;height:36px;width:100%;box-sizing:border-box}.dimmer input{flex:1;min-width:0;margin:0;height:36px;accent-color:var(--primary-color)}.dimmer output{flex:0 0 34px;font-size:12px;text-align:right;color:var(--secondary-text-color)}
        .compact-shell .caption,.compact-shell .status{margin-top:2px;font-size:12px}.compact-shell .error:empty{display:none}
        :host(.horizontal) .compact-shell{flex-direction:row;align-items:center;gap:16px;padding:6px 12px}
        :host(.horizontal) header{flex:1;min-width:0;flex-direction:row;align-items:center;gap:12px}
        :host(.horizontal) .room{min-width:110px}
        :host(.horizontal) .actions{width:150px;flex:none}
        :host(.horizontal) .body{flex:1;min-width:0;flex-direction:row;align-items:center;margin:0;padding:0;gap:12px}
        :host(.horizontal) .dimmer{flex:1;min-width:0}
        :host(.horizontal) .body button{width:auto;flex:none;font-size:12px;padding:0 10px}
        @media(max-width:550px){:host(.horizontal) .compact-shell{flex-direction:column;align-items:stretch;height:auto}:host(.horizontal) .body{flex:none}:host(.horizontal){height:auto}}
        @media(max-width:600px) {.body{grid-template-columns:1fr}header{flex-wrap:wrap}.actions{margin-left:auto}.details{order:-1;position:static}.lights{grid-template-columns:1fr}}
      </style>
      <header><div class="room"></div><div class="actions"><button data-action="turn_on">All on</button><button data-action="turn_off">All off</button></div></header>
      <div class="body"></div><div class="error" role="status"></div>`;
    this.shadowRoot.querySelectorAll('[data-action]').forEach(button => button.addEventListener('click', async () => {
      const ids = this._lightTargets();
      if (!ids.length || this._busy) return;
      this._clearDimPending();
      this._busy = true; this._updateStatus();
      try {await this._hass.callService('light',button.dataset.action,{entity_id:ids});}
      catch(error) {this._error(error.message || 'The lights could not be changed.');}
      finally {this._busy = false;this._updateStatus();}
    }));
  }
  setConfig(config) {
    this._clearDimPending();
    this._config = config;
    this._device = config.device;
    this._cards = [];
    this.classList.toggle('compact', Boolean(config.compact));
    this.classList.toggle('horizontal', config.layout === 'horizontal');
    if(config.compact&&!this._compactShell){
      this._compactShell=document.createElement('ha-card');this._compactShell.className='compact-shell';
      for(const selector of ['header','.body','.error'])this._compactShell.append(this.shadowRoot.querySelector(selector));
      this.shadowRoot.append(this._compactShell);
    }else if(!config.compact&&this._compactShell){
      for(const selector of ['header','.body','.error'])this.shadowRoot.append(this._compactShell.querySelector(selector));
      this._compactShell.remove();this._compactShell=null;
    }
  }
  set hass(hass) {
    this._hass = hass;
    if (!this._loaded && !this._loading) this._load();
    for (const card of this._cards || []) card.hass = hass;
    if (this._loaded) {this._syncLightModes();this._updateStatus();}
  }
  async _load() {
    this._loading = true;
    try {
      [this._areas,this._devices,this._entities,this._helpers] = await Promise.all([
        this._hass.callWS({type:'config/area_registry/list'}),
        this._hass.callWS({type:'config/device_registry/list'}),
        this._hass.callWS({type:'config/entity_registry/list'}), window.loadCardHelpers(),
      ]);
      this._device = this._config.device;
      if (!this._device && !this._config.guest) {
        // The native bridge resolves this tablet locally; nothing is fleet-shared.
        const bridge = window.kioskSatellite || window.parent?.kioskSatellite;
        if (bridge?.getDeviceInfo) {
          let info = await bridge.getDeviceInfo();
          if(typeof info==='string')info=JSON.parse(info);
          const named=this._devices.filter(d => (d.name_by_user || d.name) === info.name);
          // MA also creates a speaker device with the same friendly name.
          // Prefer the native tablet registration, not its audio player.
          const native=named.filter(d=>this._entities.some(e=>e.device_id===d.id && e.platform==='esphome'));
          const matches=native.length ? native : named;
          // Do not guess a room if the device name is ambiguous.
          this._device = matches.length===1 ? matches[0].id : undefined;
        }
      }
      const assigned = this._devices.find(d => d.id === this._device)?.area_id;
      // Never fall back to another room in guest mode.
      if (!this._selected || !this._areas.some(a => a.area_id === this._selected)) {
        this._selected = assigned || (this._config.guest || this._config.room_only ? null : this._availableAreas()[0]?.area_id);
      }
      if (this._config.guest || this._config.room_only) this._selected = assigned;
      this._loaded = true;
      this._render();
    } catch(error) {this._error('Room information could not be loaded. Reload this page to retry.');}
    finally {this._loading = false;}
  }
  _areaFor(entity) {
    return entity.area_id || this._devices.find(d => d.id === entity.device_id)?.area_id;
  }
  _isLight(entity) {
    return entity.entity_id.startsWith('light.') && !entity.disabled_by && !entity.hidden_by &&
      !/^light\..*echo_show(?:_[1-9][0-9]*)?_screen$/.test(entity.entity_id) && entity.entity_category !== 'config';
  }
  _availableAreas() {
    const ids = new Set(this._entities.filter(e => this._isLight(e)).map(e => this._areaFor(e)));
    const assigned = this._devices.find(d => d.id === this._device)?.area_id;
    if (assigned) ids.add(assigned);
    return this._areas.filter(a => ids.has(a.area_id)).sort((a,b) => a.name.localeCompare(b.name));
  }
  _roomLights() {
    return (this._entities || []).filter(e => this._isLight(e) && this._areaFor(e) === this._selected);
  }
  _lightTargets(dimmable=false) {
    const roomLights=this._roomLights();const members=new Set(roomLights.map(e=>e.entity_id));
    return roomLights.map(e=>e.entity_id).filter(id=>{
      const state=this._hass.states[id];const attrs=state?.attributes||{};
      return state&&!['unavailable','unknown'].includes(state.state)&&
        !(attrs.entity_id||[]).some(member=>members.has(member))&&
        (!dimmable||(attrs.supported_color_modes||[]).some(m=>!['onoff','unknown'].includes(m)));
    });
  }
  _clearDimPending() {
    clearTimeout(this._dimTimer);this._dimTimer=null;this._pendingDim=null;
  }
  disconnectedCallback() {this._clearDimPending();}
  async _dimRoom(value) {
    if(!Number.isFinite(value)||value<0||value>100)return;
    const ids=this._lightTargets(true);if(!ids.length||this._busy)return;
    this._clearDimPending();
    this._pendingDim={value,ids,area:this._selected,expires:Date.now()+8000};
    this._dimTimer=setTimeout(()=>{this._clearDimPending();this._updateStatus();},8000);
    this._busy=true;this._updateStatus();this._error('');
    try{
      await this._hass.callService('light',value===0?'turn_off':'turn_on',
        {entity_id:ids,...(value===0?{}:{brightness_pct:value})});
    }catch(error){this._clearDimPending();this._error(error.message||'Room brightness could not be changed.');}
    finally{this._busy=false;this._updateStatus();}
  }
  _error(message) {this.shadowRoot.querySelector('.error').textContent = message;}
  _card(config,container) {
    const card = this._helpers.createCardElement(config);
    card.hass = this._hass; container.append(card); this._cards.push(card);
  }
  _tile(entity,name) {
    const modes = this._hass.states[entity]?.attributes.supported_color_modes || [];
    const features = [];
    if (modes.some(m => !['onoff','unknown'].includes(m))) features.push({type:'light-brightness'});
    if (modes.includes('color_temp') && !this._colourMode(entity)) features.push({type:'light-color-temp'});
    return {type:'tile',entity,name,icon:'mdi:lightbulb-outline',color:'amber',features,
      tap_action:{action:'more-info'},icon_tap_action:{action:'toggle'}};
  }
  _colourMode(entity) {
    return ['hs','xy','rgb','rgbw','rgbww'].includes(this._hass.states[entity]?.attributes.color_mode);
  }
  _lightCard(entity,name,container) {
    const wrapper = document.createElement('div');wrapper.className = 'main';container.append(wrapper);
    const card = this._helpers.createCardElement(this._tile(entity,name));
    card.hass = this._hass;wrapper.append(card);this._cards.push(card);
    const white = document.createElement('button');white.textContent = 'Switch to white light';
    white.title = 'Switch to warm white without changing brightness';wrapper.append(white);
    const binding = {entity,name,card,white,colour:null};this._lightTiles.push(binding);
    white.addEventListener('click',async () => {
      if (white.disabled) return;
      const attributes = this._hass.states[entity]?.attributes || {};
      const kelvin = Math.max(attributes.min_color_temp_kelvin || 2000,
        Math.min(attributes.max_color_temp_kelvin || 6500,3000));
      white.disabled = true;white.textContent = 'Switching to white…';
      try {await this._hass.callService('light','turn_on',{entity_id:entity,color_temp_kelvin:kelvin});}
      catch(error) {this._error(error.message || 'The light could not be changed.');}
      finally {white.textContent = 'Switch to white light';white.disabled = false;}
    });
  }
  _syncLightModes() {
    for (const binding of this._lightTiles || []) {
      const attributes = this._hass.states[binding.entity]?.attributes || {};
      const colour = this._colourMode(binding.entity);
      if (binding.colour !== colour) {
        binding.card.setConfig(this._tile(binding.entity,binding.name));
        binding.card.hass = this._hass;binding.colour = colour;
      }
      binding.white.hidden = !colour || !(attributes.supported_color_modes || []).includes('color_temp');
    }
  }
  _render() {
    const room = this.shadowRoot.querySelector('.room'); room.replaceChildren();
    const area = this._areas.find(a => a.area_id === this._selected);
    if (this._config.guest || this._config.room_only) {
      if(this._config.compact){
        const summary=document.createElement('div');summary.className='summary';
        const icon=document.createElement('ha-icon');icon.icon='mdi:lightbulb-group-outline';summary.append(icon);
        const text=document.createElement('div');text.className='summary-text';
        const name=document.createElement('div');name.className='room-name';name.textContent=area?.name||'Room not assigned';text.append(name);
        summary.append(text);room.append(summary);
      }else{const title=document.createElement('h2');title.textContent=area?.name||'Room not assigned';room.append(title);}
    } else {
      const label = document.createElement('label');label.textContent = 'Room';label.htmlFor = 'lighting-room';
      const select = document.createElement('select');select.id = 'lighting-room';
      for (const a of this._availableAreas()) {
        const option = document.createElement('option');option.value = a.area_id;option.textContent = a.name;select.append(option);
      }
      select.value = this._selected || '';
      select.addEventListener('change',() => {this._selected = select.value;this._error('');this._render();});room.append(label,select);
    }
    const status = document.createElement('div');status.className = 'status';(room.querySelector('.summary-text')||room).append(status);
    const body = this.shadowRoot.querySelector('.body');body.replaceChildren();this._cards = [];this._lightTiles = [];
    const lights = this._roomLights();
    if(this._config.compact){
      const dimmer=document.createElement('div');dimmer.className='dimmer';
      this._dimmer=document.createElement('input');this._dimmer.type='range';this._dimmer.min='0';this._dimmer.max='100';this._dimmer.step='1';
      this._dimmer.setAttribute('aria-label','Room brightness');
      this._brightnessLabel=document.createElement('output');
      this._dimmer.oninput=()=>{this._sliderDragging=true;this._brightnessLabel.textContent=this._dimmer.value+'%';};
      this._dimmer.onchange=()=>{this._sliderDragging=false;this._dimRoom(Number(this._dimmer.value));};
      this._dimmer.onblur=()=>{this._sliderDragging=false;this._updateStatus();};
      // Keep the off-position thumb away from the kiosk's left-edge swipe zone.
      dimmer.append(this._brightnessLabel,this._dimmer);body.append(dimmer);
      const more=document.createElement('button');more.textContent='Lighting controls';
      more.onclick=()=>{const path=this._config.navigation_path;if(!path?.startsWith('/'))return;history.pushState(null,'',path);window.dispatchEvent(new Event('location-changed'));};
      body.append(more);this._updateStatus();return;
    }
    if (!lights.length) {
      const empty = document.createElement('div');empty.className = 'empty';body.append(empty);
      this._card({type:'markdown',content:area ? `## No connected lights\nThere are no controllable lights assigned to **${area.name}** yet.` : '## Room not assigned\nAssign this Echo to a room in Home Assistant to enable lighting controls.'},empty);
      this._updateStatus();return;
    }
    const groups = lights.filter(e => this._hass.states[e.entity_id]?.attributes.is_hue_group);
    const individuals = lights.filter(e => !groups.includes(e));
    const main = document.createElement('div');main.className = 'main';body.append(main);
    const tiles = document.createElement('div');tiles.className = 'lights';main.append(tiles);
    // Room-wide on/off is already in the header; avoid a duplicate group tile.
    for (const entity of individuals.length ? individuals : lights) this._lightCard(entity.entity_id,undefined,tiles);
    const hint = document.createElement('p');hint.className = 'caption';hint.textContent = 'Tap the bulb to switch. Tap the card for colour and effects.';main.append(hint);
    const details = document.createElement('div');details.className = 'details';body.append(details);
    const ids = new Set(lights.map(e => e.entity_id));
    const scenes = this._entities.filter(e => e.entity_id.startsWith('scene.') && !e.disabled_by && !e.hidden_by &&
      (this._areaFor(e) === this._selected || (this._hass.states[e.entity_id]?.attributes.entity_id || []).some(id => ids.has(id))));
    if (scenes.length) {
      const label = document.createElement('p');label.className = 'caption';label.textContent = 'Scenes';details.append(label);
      const buttons = document.createElement('div');buttons.className = 'scenes';details.append(buttons);
      for (const scene of scenes) {
        let name = this._hass.states[scene.entity_id]?.attributes.friendly_name || scene.entity_id;
        for (const group of groups) {
          const prefix = this._hass.states[group.entity_id]?.attributes.friendly_name + ' ';
          if (name.toLowerCase().startsWith(prefix.toLowerCase())) name = name.slice(prefix.length);
        }
        const icons = {nightlight:'mdi:weather-night',relax:'mdi:sofa-outline',read:'mdi:book-open-page-variant-outline',
          concentrate:'mdi:brain',energise:'mdi:white-balance-sunny',bright:'mdi:brightness-7',dimmed:'mdi:brightness-4'};
        const button = document.createElement('button');button.className = 'scene';button.title = name;
        const icon = document.createElement('ha-icon');icon.icon = icons[name.toLowerCase()] || 'mdi:palette-outline';
        const text = document.createElement('span');text.textContent = name;button.append(icon,text);buttons.append(button);
        // An unused scene's state is 'unknown' (no last-activated time), not offline.
        button.disabled = this._hass.states[scene.entity_id]?.state === 'unavailable';
        button.addEventListener('click',async () => {
          if (button.disabled) return;
          button.disabled = true;text.textContent = 'Applying…';
          try {await this._hass.callService('scene','turn_on',{entity_id:scene.entity_id});}
          catch(error) {this._error(error.message || 'The scene could not be applied.');}
          finally {button.disabled = false;text.textContent = name;}
        });
      }
    } else {
      const empty = document.createElement('p');empty.className = 'caption';empty.textContent = 'No scenes saved for this room.';details.append(empty);
    }
    this._syncLightModes();this._updateStatus();
  }
  _updateStatus() {
    const lights = this._roomLights();
    const individuals = lights.filter(e => !this._hass.states[e.entity_id]?.attributes.is_hue_group);
    const counted = individuals.length ? individuals : lights;
    const on = counted.filter(e => this._hass.states[e.entity_id]?.state === 'on').length;
    const unavailable = counted.filter(e => ['unavailable','unknown'].includes(this._hass.states[e.entity_id]?.state)).length;
    const status = this.shadowRoot.querySelector('.status');
    if (status) status.textContent = this._busy ? 'Updating lights…' : counted.length ? `${on} of ${counted.length} on${unavailable ? ` · ${unavailable} unavailable` : ''}` : this._config.compact ? 'No lights assigned' : 'Lighting';
    const icon=this.shadowRoot.querySelector('.summary ha-icon');
    if(icon)icon.style.color=on?'var(--state-light-on-color, #ffc107)':'var(--state-icon-color)';
    if(this._config.compact&&this._dimmer)this._syncDimmer();
    this.shadowRoot.querySelectorAll('[data-action]').forEach(b => {b.disabled = this._busy || !counted.length || unavailable === counted.length;});
  }
  _syncDimmer() {
    const ids=this._lightTargets(true);this._dimmer.disabled=this._busy||!ids.length;
    if(this._sliderDragging||this._busy)return;
    const pending=this._pendingDim;
    if(pending){
      const confirmed=pending.ids.every(id=>{
        const s=this._hass.states[id];
        return pending.value===0?s?.state==='off':s?.state==='on'&&
          Math.abs((s.attributes.brightness||0)/255*100-pending.value)<=1;
      });
      if(confirmed||!ids.length||pending.area!==this._selected||Date.now()>=pending.expires)this._clearDimPending();
    }
    const active=ids.map(id=>this._hass.states[id]).filter(s=>s.state==='on');
    const reported=active.length?Math.round(active.reduce((sum,s)=>sum+(s.attributes.brightness||0),0)/active.length/255*100):0;
    const value=this._pendingDim?.value??reported;
    this._dimmer.value=String(value);this._brightnessLabel.textContent=ids.length?value+'%':'—';
  }
  getCardSize() {return 5;}
}
if (!customElements.get('echo-lighting-card')) customElements.define('echo-lighting-card',EchoLightingCard);
