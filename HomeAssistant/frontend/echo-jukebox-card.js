// Small on-demand UI over supported MA search/queue APIs. Results stay per browser.
class EchoJukeboxCard extends HTMLElement {
  constructor() {
    super(); this.attachShadow({mode: 'open'});
    this.shadowRoot.innerHTML = `
      <style>
        :host{display:block;min-width:0;min-height:0;height:100%;box-sizing:border-box}ha-card{height:100%;min-height:100%;box-sizing:border-box;display:flex;flex-direction:column;padding:12px;overflow:hidden;container-type:inline-size}
        [hidden]{display:none!important}
        header{display:flex;align-items:center;gap:8px;flex:none;margin-bottom:8px}h2{font-size:18px;font-weight:500;margin:0;flex:1;min-width:0}ha-icon{--mdc-icon-size:22px;flex:none}
        button,input,select{font:inherit;color:var(--primary-text-color);border:1px solid var(--divider-color);background:var(--card-background-color,var(--ha-card-background));border-radius:10px;box-sizing:border-box}
        button{min-width:44px;min-height:44px;cursor:pointer;padding:6px 10px;display:inline-flex;align-items:center;justify-content:center;gap:6px}button:disabled{opacity:.45;cursor:default}
        button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--primary-color);outline-offset:2px}
        form{display:flex;gap:8px;margin-bottom:8px;flex:none}input{min-width:0;flex:1;padding:10px 12px;min-height:44px}select{max-width:140px;padding:8px;min-height:44px}
        .status{font-size:13px;color:var(--secondary-text-color);min-height:18px;margin-bottom:6px;flex:none}.status.error{color:var(--error-color)}
        .list{flex:1;min-height:0;overflow:auto;overscroll-behavior:contain}.row{display:flex;gap:8px;align-items:center;padding:7px 0;border-bottom:1px solid var(--divider-color)}
        .text{min-width:0;flex:1}.name{font-size:15px;line-height:20px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.detail{font-size:12px;color:var(--secondary-text-color);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
        .actions{display:flex;gap:4px;flex:none}.actions button{padding:4px;min-width:44px;min-height:44px;flex-direction:column;gap:0}.caption{font-size:11px;line-height:14px}.current{color:var(--success-color,#43a047)}
        .queue-track{min-width:0;flex:1;border:0;border-radius:6px;background:transparent;padding:4px 0;gap:8px;justify-content:flex-start;text-align:left}
        .queue-track .text{flex:1}.queue-track:disabled{opacity:1;cursor:default}
        .queue-actions{display:flex;gap:4px;flex:none}.queue-actions button{padding:4px;min-width:40px;min-height:44px}.queue-actions ha-icon{--mdc-icon-size:20px}
        .queue-art{position:relative;display:flex;align-items:center;justify-content:center;width:44px;height:44px;flex:none;border-radius:8px;background:rgba(127,127,127,.12)}
        .queue-art img{width:100%;height:100%;object-fit:cover;border-radius:8px}.queue-art .current-marker{position:absolute;right:-3px;bottom:-3px;display:flex;align-items:center;justify-content:center;width:20px;height:20px;border-radius:50%;background:var(--success-color,#43a047);color:white;--mdc-icon-size:14px}
        .row.pending{background:rgba(127,127,127,.12);border-radius:8px}.row.pending .detail{color:var(--primary-color)}
        .list.editing .queue-actions button{opacity:.3!important;filter:grayscale(1);pointer-events:none}
        .list.editing .queue-actions button.pending-action{opacity:1!important;filter:none;color:var(--primary-color);border-color:var(--primary-color)}
        .pending-action ha-icon{animation:queue-spin 1s linear infinite}
        @keyframes queue-spin{to{transform:rotate(360deg)}}
        @media(prefers-reduced-motion:reduce){.pending-action ha-icon{animation:none}}
        .list.updating{opacity:.5;pointer-events:none}
        .queue-actions .play-next{color:var(--primary-color)}
        @container(max-width:420px){.queue-actions{display:grid;grid-template-columns:repeat(2,36px);gap:2px}.queue-actions button{min-width:36px;min-height:36px}}
        .search .row{padding:9px 0}.empty{color:var(--secondary-text-color);padding:18px 2px;font-size:14px}
        button.tall-only-remove{display:none}
        @media(min-width:850px) and (min-height:600px) and (max-aspect-ratio:19/10){button.tall-only-remove{display:inline-flex}}
        .library header,.library .status{display:none}
        ha-card.library{padding-top:4px}
        ha-card.next{padding:12px 16px;justify-content:center;cursor:pointer}
        .next header{margin:0 0 5px}.next h2{font-size:16px;color:var(--secondary-text-color)}
        .next .status{display:none}.next .list{flex:none;overflow:hidden}
        .next .row{padding:0;border:0;gap:12px}.next .name{font-size:18px;line-height:24px}
        .next .detail{font-size:16px;line-height:22px}.next .empty{padding:0;font-size:18px}
        .next img{width:48px;height:48px;object-fit:cover;border-radius:8px;flex:none}
        .library .detail.error{color:var(--error-color)}
        .library .current-item{flex:none;border-bottom:1px solid var(--divider-color);padding-bottom:6px;margin-bottom:2px}
        .library .row{padding:6px 0}.library .name{font-size:13px;line-height:18px}.library .detail{font-size:11px}
        .library .choice{width:100%;border:0;border-bottom:1px solid var(--divider-color);border-radius:0;background:transparent;justify-content:flex-start;text-align:left;padding:7px 0;gap:6px}
        @media(max-width:500px){form{flex-wrap:wrap}form input{flex-basis:100%}.actions button{min-width:36px}ha-card{padding:10px}}
      </style>
      <ha-card><header><h2></h2><button class="refresh" title="Refresh queue" aria-label="Refresh queue"><ha-icon icon="mdi:refresh"></ha-icon></button></header>
      <form><input type="search" maxlength="150" placeholder="Search music or radio…" aria-label="Search music or radio"><select aria-label="Music type"><option value="all">All types</option><option value="track">Tracks</option><option value="album">Albums</option><option value="playlist">Playlists</option><option value="radio">Radio</option></select><button type="submit"><ha-icon icon="mdi:magnify"></ha-icon>Search</button></form>
      <div class="status" role="status" aria-live="polite"></div><div class="current-item" hidden></div><div class="list"></div></ha-card>`;
    this._list = this.shadowRoot.querySelector('.list'); this._status = this.shadowRoot.querySelector('.status');
    this.shadowRoot.querySelector('form').onsubmit = e => {e.preventDefault(); this._search();};
    this.shadowRoot.querySelector('.refresh').onclick = () => this._queue();
    this._visible = () => { if (!document.hidden && this._config?.mode !== 'search') this._queue(true); };
    this._updated = () => {if(this._config?.mode !== 'search')this._queue(true);};
    this._playbackChanged = event => this._onPlaybackChange(event.detail);
  }
  setConfig(config) {
    this._config = {scope: 'owner', mode: 'queue', ...config};
    const search = this._config.mode === 'search';
    const library = this._config.mode === 'library';
    const next = this._config.mode === 'next';
    if (library && !/^echo_show_[1-9][0-9]*$/.test(this._config.scope)) throw new Error('Library shortcuts require a guest Echo scope');
    this.shadowRoot.querySelector('ha-card').classList.toggle('search', search);
    this.shadowRoot.querySelector('ha-card').classList.toggle('library', library);
    this.shadowRoot.querySelector('ha-card').classList.toggle('next', next);
    this.shadowRoot.querySelector('h2').textContent = next ? 'Next up' : library ? 'Music & radio' : search ? 'Search music' : 'Queue';
    this.shadowRoot.querySelector('form').style.display = search ? 'flex' : 'none';
    this.shadowRoot.querySelector('.refresh').style.display = search || library || next ? 'none' : 'inline-flex';
    if (next) {
      this.tabIndex=0;this.setAttribute('role','button');this.setAttribute('aria-label','Play next track');
      this.onclick=()=>this._playNext();
      this.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();this._playNext();}};
    }
    this._empty(search ? 'Search for a track, album, playlist or radio station.' : 'Loading queue…');
  }
  set hass(hass) {
    this._hass = hass;
    if(this._config.mode==='library'){this._renderLibrary();return;}
    const scope = this._config.scope;
    const selector = this._config.owner_device ? 'input_select.'+this._config.owner_device+'_owner_media_player' : 'input_select.echo_media_player';
    const player = scope === 'owner' ? hass.states[selector]?.state :
      hass.states['media_player.'+scope]?.attributes.friendly_name || 'This Echo';
    if (player !== this._selected) {
      this._selected = player; this._revision = (this._revision || 0) + 1;
      this._player = null; this._items = [];
      if (this._config.mode !== 'search') {
        this._empty('Loading queue…');
        if(this.isConnected)this._queue(true);
      }
      else if (this._config.mode === 'search') this._empty('Search plays on ' + player + '.');
    }
    if(this._config.mode==='next'){
      const entity=this._config.player_entities?.[player];
      const state=hass.states[entity];
      const signature=JSON.stringify([entity,state?.state,state?.attributes.media_content_id,
        state?.attributes.media_title,state?.attributes.shuffle]);
      if(signature!==this._nextPlaybackSignature){
        this._nextPlaybackSignature=signature;this._revision=(this._revision||0)+1;
        if(this.isConnected)this._queue(true);
      }
    }
    if(this._config.mode==='queue')this._observeQueuePlayback();
  }
  _queuePlaybackKey(){
    const state=this._hass?.states?.[this._player];
    if(!state)return null;
    const a=state.attributes||{};
    // Position ticks must not trigger MA reads. Track, transport and shuffle
    // changes do, using the actual player returned by the queue bridge.
    return JSON.stringify([this._player,state.state,a.media_content_id,a.media_title,a.active_queue,a.shuffle]);
  }
  _onPlaybackChange(detail){
    if(!detail || !['queue','next'].includes(this._config.mode))return;
    const entity=this._config.mode==='next'?this._config.player_entities?.[this._selected]:this._player;
    const guestAlias=this._config.scope!=='owner'?'media_player.'+this._config.scope+'_guest_player':null;
    if(detail.entity!==entity && detail.entity!==guestAlias)return;
    this._revision=(this._revision||0)+1;
    clearTimeout(this._controlRefreshTimer);
    if(detail.stage==='started'){
      this._controlPending=true;
      if(this._config.mode==='next'){
        if(detail.service==='media_next_track' && this._nextTarget){
          this._nextSkippedId=this._nextTarget.id;this._nextSkippedEntity=entity;this._nextRefreshAttempts=0;
        }
        this._empty('Updating next track…');
      }else{
        this._queueRefreshPending=true;this._list.classList.add('updating');
        this._list.setAttribute('aria-busy','true');this._render();this._message('Updating queue…');
      }
      return;
    }
    this._controlPending=false;
    if(detail.stage==='failed')this._nextSkippedId=null;
    this._queue(true);
    // A native service can return before its queue event reaches HA. One
    // short catch-up read complements the actual player-state confirmation.
    this._controlRefreshTimer=setTimeout(()=>{if(this.isConnected)this._queue(true);},750);
  }
  _observeQueuePlayback(){
    const key=this._queuePlaybackKey();
    const prefix=this._config.owner_device?this._config.owner_device+'_owner':'echo';
    const busy=this._config.scope==='owner' && this._hass.states['binary_sensor.'+prefix+'_music_busy']?.state==='on';
    const completed=this._queuePlaybackBusy===true && !busy;
    this._queuePlaybackBusy=busy;
    if(!key)return;
    const changed=this._queuePlaybackSignature!=null && key!==this._queuePlaybackSignature;
    this._queuePlaybackSignature=key;
    if(!(changed||completed)||!this.isConnected)return;
    // Invalidate a silent read already in flight; its finally block rereads.
    this._revision=(this._revision||0)+1;
    this._queueRefreshPending=true;
    this._list.classList.add('updating');this._list.setAttribute('aria-busy','true');
    this._render();this._message('Updating queue…');
    this._queue(true);
  }
  connectedCallback() {
    if(this._config?.mode==='library'){if(this._hass)this._renderLibrary();return;}
    document.addEventListener('visibilitychange', this._visible);
    window.addEventListener('echo-jukebox-updated', this._updated);
    window.addEventListener('echo-playback-change', this._playbackChanged);
    this._timer = setInterval(() => {
      if (!document.hidden && this._config?.mode !== 'search') this._queue(true);
    }, 15000);
    if (this._hass && this._config?.mode !== 'search') this._queue(true);
  }
  disconnectedCallback() { clearInterval(this._timer);clearTimeout(this._nextRefreshTimer);clearTimeout(this._controlRefreshTimer); document.removeEventListener('visibilitychange', this._visible); window.removeEventListener('echo-jukebox-updated', this._updated);window.removeEventListener('echo-playback-change',this._playbackChanged); }
  getCardSize() {return 5;}
  _empty(text) {this._nextTarget=null;this._nextSignature=null;this._list.replaceChildren(); const e = document.createElement('div'); e.className='empty'; e.textContent=text; this._list.append(e);}
  _message(text, error=false) {
    if(this._config.mode==='library'){
      // Reuse the current item's small caption instead of consuming another
      // row above the library with a separate progress/status header.
      const caption=this.shadowRoot.querySelector('.current-item .detail');
      if(caption && text){caption.textContent=text;caption.classList.toggle('error',error);}
      return;
    }
    this._status.textContent=text; this._status.classList.toggle('error',error);
  }
  _libraryCurrentLabel(player, catalog) {
    const attributes=player?.attributes || {};
    // MA puts the station name in album metadata while title/artist change
    // with the broadcast. Only use it when it matches a known radio item,
    // so ordinary music albums still display their current track.
    const items=[...(catalog?.attributes.library || []),...(catalog?.attributes.recent || [])];
    const station=items.find(item=>item.type==='radio' &&
      (item.name===attributes.media_album_name || item.uri===attributes.media_content_id));
    return station?.name || attributes.media_title || 'Playing audio';
  }
  _renderLibrary() {
    const scope=this._config.scope;
    const catalog=this._hass.states['sensor.'+scope+'_guest_music'];
    const player=this._hass.states['media_player.'+scope+'_guest_player'];
    const progress=this._hass.states['sensor.'+scope+'_guest_music_progress']?.state;
    const choices=catalog?.attributes.library || [];
    const currentLabel=this._libraryCurrentLabel(player,catalog);
    const signature=JSON.stringify([choices,player?.state,currentLabel,progress,this._loading]);
    if(signature===this._librarySignature)return;this._librarySignature=signature;
    const current=this.shadowRoot.querySelector('.current-item');current.replaceChildren();
    current.hidden=false;
    const row=document.createElement('div');row.className='row';
    const active=['playing','paused','buffering'].includes(player?.state);
    const icon=document.createElement('ha-icon');icon.icon=player?.state==='paused'?'mdi:pause':active?'mdi:play':'mdi:music-note';
    if(player?.state==='playing')icon.className='current';row.append(icon);
    const text=document.createElement('div');text.className='text';
    const detail=document.createElement('div');detail.className='detail';detail.textContent=active?(player.state==='paused'?'Paused':'Now playing'):'This Echo';
    const title=document.createElement('div');title.className='name';title.textContent=active?currentLabel:'Nothing playing';title.title=title.textContent;
    text.append(detail,title);row.append(text);current.append(row);
    const scroll=this._list.scrollTop;this._list.replaceChildren();
    for(const item of choices){
      const button=document.createElement('button');button.className='choice';button.disabled=!!this._loading;
      button.title=item.label || item.name;button.setAttribute('aria-label','Play '+button.title);
      const i=document.createElement('ha-icon');i.icon=item.type==='radio'?'mdi:radio':item.type==='album'?'mdi:album':'mdi:playlist-music';
      const name=document.createElement('span');name.className='text name';name.textContent=item.name || item.label;
      button.append(i,name);button.onclick=()=>this._playLibrary(item);this._list.append(button);
    }
    if(!choices.length)this._empty(catalog?.state==='ok'?'No guest music available.':'Loading library…');
    this._list.scrollTop=scroll;
    if(!this._loading)this._message(progress && !['Ready','unknown','unavailable'].includes(progress)?progress:'');
  }
  async _playLibrary(item) {
    if(this._loading)return;
    this._loading=true;this._renderLibrary();this._message('Starting…');
    let failed=false;
    try {
      // Use the same restricted selector as the Media pane. The backend
      // revalidates the library URI and pins playback to this Echo.
      await this._hass.callService('select','select_option',{
        entity_id:'select.'+this._config.scope+'_guest_library',option:item.label});
    }catch(e){failed=true;}
    finally{this._loading=false;this._librarySignature=null;this._renderLibrary();
      if(failed)this._message('Playback request failed',true);}
  }
  _busy(value) {
    this._loading=value;
    if(value)this._mutationRevision=(this._mutationRevision||0)+1;
    if(this._config?.mode==='queue')this._list?.classList?.toggle('editing',value);
    this.shadowRoot.querySelectorAll('button').forEach(b=>b.disabled=value || b.dataset?.queueBoundary==='true');
  }
  _showQueuePending(item,label,action,direction){
    // Update only the existing row. Rebuilding a long queue (and its album
    // images) before the first paint can delay feedback on slower tablets.
    const row=[...this._list.querySelectorAll('.row')].find(r=>r.dataset.queueItem===item.id);
    if(!row)return;
    row.classList.add('pending');
    const detail=row.querySelector('.detail');if(detail)detail.textContent=label;
    const key=action==='move'?(direction<0?'move-up':'move-down'):action;
    const button=[...row.querySelectorAll('.queue-actions button')].find(b=>b.dataset.queueAction===key);
    if(button){button.classList.add('pending-action');const icon=button.querySelector('ha-icon');if(icon)icon.icon='mdi:loading';}
  }
  _paintQueueFeedback(){
    return new Promise(resolve=>{
      // Let disabled controls and the spinner reach the screen before the
      // request; bounded fallback also works if the page becomes hidden.
      const fallback=setTimeout(resolve,100);
      requestAnimationFrame(()=>requestAnimationFrame(()=>{clearTimeout(fallback);resolve();}));
    });
  }
  async _request(payload) {
    const response = await this._hass.callWS({type:'call_service',domain:'script',service:'echo_jukebox',
      service_data:{payload:{scope:this._config.scope,owner_device:this._config.owner_device,...payload}},return_response:true});
    const result = response.response;
    if (!result?.ok) throw new Error(result?.error || 'Music request failed');
    return result;
  }
  async _search() {
    if(this._loading)return; this._busy(true); this._message('Searching…');
    this.shadowRoot.querySelector('input').blur();
    const revision=this._revision;
    try {
      const result=await this._request({action:'search', query:this.shadowRoot.querySelector('input').value,
        kind:this.shadowRoot.querySelector('select').value});
      if(revision!==this._revision)return;
      this._player=result.player; this._items=result.items; this._list.scrollTop=0; this._render();
      this._message(result.items.length + ' results · Play now replaces the current queue');
    }catch(e){this._message(e.message,true);}finally{this._busy(false);}
  }
  async _queue(background=false) {
    if(this._config?.mode==='next')return this._next();
    if(!this._hass||this._loading||this._refreshing||this._controlPending||!this.isConnected)return;
    this._refreshing=true;
    let revision=this._revision,mutation=this._mutationRevision||0,visibleBusy=false;
    try {
    // The native screensaver covers the dashboard without hiding the WebView.
    // Don't keep querying MA underneath it.
      if(typeof window.kioskSatellite?.isScreensaverActive==='function') {
        try{if(await window.kioskSatellite.isScreensaverActive())return;}catch{}
      }
      if(this._loading || !this.isConnected)return;
      if(!background){this._busy(true);visibleBusy=true;}
      revision=this._revision;mutation=this._mutationRevision||0;
      const result=await this._request({action:'queue'});
      // A user may remove/play an item while a silent read is in flight.
      // Never paint its older snapshot over the newer action/status.
      if(revision!==this._revision || mutation!==(this._mutationRevision||0))return;
      this._applyQueueResult(result);
    }catch(e){
      if(revision===this._revision && mutation===(this._mutationRevision||0))this._message(e.message,true);
    }finally{
      this._refreshing=false;if(visibleBusy)this._busy(false);
      if((revision!==this._revision || mutation!==(this._mutationRevision||0)) && !this._loading && this.isConnected)this._queue(true);
    }
  }
  _applyQueueResult(result) {
    const pending=this._queueRefreshPending;
    this._queueRefreshPending=false;
    this._list?.classList?.remove('updating');this._list?.setAttribute?.('aria-busy','false');
    const signature=JSON.stringify([result.queue,result.items]);
    const changed=pending || signature!==this._queueSignature || this._player!==result.player;
    this._player=result.player;this._queueId=result.queue;this._items=result.items;
    this._queuePlaybackSignature=this._queuePlaybackKey();
    if(changed){this._render();this._queueSignature=signature;}
    this._message(result.items.length ? `${result.total} queued · ${this._selected}` : this._selected);
  }
  async _next() {
    if(!this._hass||this._refreshing||this._nextActionBusy||this._controlPending||!this.isConnected||document.hidden)return;
    this._refreshing=true;
    const revision=this._revision;
    try {
      if(typeof window.kioskSatellite?.isScreensaverActive==='function' &&
          await window.kioskSatellite.isScreensaverActive())return;
      const entity=this._config.player_entities?.[this._selected];
      if(!entity || entity==='media_player.spotify_agonline'){
        this._empty('Next track unavailable');return;
      }
      const response=await this._hass.callWS({type:'call_service',domain:'music_assistant',service:'get_queue',
        target:{entity_id:entity},return_response:true});
      if(revision!==this._revision||!this.isConnected)return;
      const queue=response.response?.[entity];
      const radio=queue?.current_item?.media_item?.media_type==='radio';
      const item=radio?null:queue?.next_item;
      if(this._nextSkippedId && entity!==this._nextSkippedEntity)this._nextSkippedId=null;
      if(this._nextSkippedId && item?.queue_item_id===this._nextSkippedId){
        // The skip command can finish before HA's cached queue catches up.
        // Never re-advertise the track just skipped to as the next target.
        this._empty('Updating next track…');
        clearTimeout(this._nextRefreshTimer);
        if((this._nextRefreshAttempts||0)<8){
          this._nextRefreshAttempts=(this._nextRefreshAttempts||0)+1;
          this._nextRefreshTimer=setTimeout(()=>{if(this.isConnected)this._next();},500);
        }
        return;
      }
      this._nextSkippedId=null;clearTimeout(this._nextRefreshTimer);
      this.removeAttribute?.('aria-busy');
      if(!item){this._empty(radio?'Live radio':'Nothing queued');return;}
      this._nextTarget={entity,id:item.queue_item_id,revision};
      const media=item.media_item||{};
      const signature=JSON.stringify([item.queue_item_id,media.name,media.artists,media.image]);
      if(signature===this._nextSignature)return;
      this._nextSignature=signature;
      this._list.replaceChildren();
      const row=document.createElement('div');row.className='row';
      if(media.image && /^https?:\/\//.test(media.image)){
        const image=document.createElement('img');image.src=media.image;image.alt='';image.onerror=()=>image.remove();row.append(image);
      }
      const text=document.createElement('div');text.className='text';
      const title=document.createElement('div');title.className='name';title.textContent=media.name||item.name;title.title=title.textContent;
      const artist=document.createElement('div');artist.className='detail';artist.textContent=(media.artists||[]).map(a=>a.name).join(', ');
      text.append(title,artist);row.append(text);this._list.append(row);
    }catch{
      if(revision===this._revision){this._nextSignature=null;this._empty('Next track unavailable');}
    }finally{
      this._refreshing=false;
      if(revision!==this._revision&&this.isConnected)this._queue(true);
    }
  }
  async _playNext() {
    const target=this._nextTarget;
    if(!target || this._nextActionBusy || target.revision!==this._revision)return;
    this._nextActionBusy=true;
    this.setAttribute('aria-busy','true');
    const caption=this._list.querySelector?.('.detail');
    if(caption)caption.textContent='Starting next track…';
    try{
      const response=await this._hass.callWS({type:'call_service',domain:'music_assistant',service:'get_queue',
        target:{entity_id:target.entity},return_response:true});
      const queue=response.response?.[target.entity];
      if(target.revision!==this._revision || queue?.next_item?.queue_item_id!==target.id ||
          queue?.current_item?.media_item?.media_type==='radio')return;
      this._nextSkippedId=target.id;this._nextSkippedEntity=target.entity;
      this._nextRefreshAttempts=0;
      this._empty('Starting next track…');
      await this._hass.callService('media_player','media_next_track',{entity_id:target.entity});
      this._empty('Updating next track…');
      window.dispatchEvent(new Event('echo-jukebox-updated'));
    }catch{
      this._nextSkippedId=null;
      if(caption)caption.textContent='Unable to skip · tap to retry';
      return;
    }finally{
      this._nextActionBusy=false;
      if(!this._nextSkippedId)this.removeAttribute('aria-busy');
      this._nextSignature=null;
      // Always reread the queue, including when the displayed item was stale.
      this._next();
    }
  }
  async _enqueue(item, option) {
    if(this._loading)return; this._busy(true);
    this._message(option==='replace'?'Preparing playback…':'Updating queue…');
    try {
      const result=await this._request({action:'enqueue',uri:item.uri,option,player:this._player});
      this._message(result.message);
      if(option==='replace'&&this._config.scope==='owner'){
        this._hass.callService('homeassistant','update_entity',{entity_id:'sensor.echo_recent_music'}).catch(()=>{});
      }
      window.dispatchEvent(new Event('echo-jukebox-updated'));
    }catch(e){this._message(e.message,true);}finally{this._busy(false);}
  }
  async _remove(item) {
    return this._queueAction(item,'remove');
  }
  async _queueAction(item, action, direction) {
    if(this._loading || this._queueRefreshPending || item.current)return;
    const position=this._items.findIndex(i=>i.id===item.id);
    const neighbour=this._items[position+direction];
    if(action==='move' && (!neighbour || neighbour.current))return;
    this._busy(true);
    const label={move:'Moving track…',play_item:'Starting track…',play_next:'Moving to play next…',remove:'Removing track…'}[action];
    this._pendingItemId=item.id;this._pendingLabel=label;
    this._showQueuePending(item,label,action,direction);this._message(label);
    const revision=this._revision;
    try{
      await this._paintQueueFeedback();
      if(revision!==this._revision)return;
      const result=await this._request({action,item_id:item.id,direction,
        neighbour_id:neighbour?.id,player:this._player,queue:this._queueId,selection:this._selected});
      if(revision!==this._revision)return;
      // Backends return the post-action queue on the same MA connection. Keep
      // busy until it is painted, not merely until the move command was sent.
      const snapshot=Array.isArray(result.items)?result:await this._request({action:'queue',
        player:this._player,queue:this._queueId,selection:this._selected});
      if(revision!==this._revision)return;
      this._pendingItemId=null;
      this._queueSignature=null;
      if(action==='play_item')this._list.scrollTop=0;
      this._applyQueueResult(snapshot);
      this._message(result.message);
      // Notify other mounted cards while this one is still busy, so it does
      // not make a redundant refresh of its just-confirmed snapshot.
      window.dispatchEvent(new Event('echo-jukebox-updated'));
    }catch(e){if(revision===this._revision)this._message(e.message,true);}
    finally{
      if(this._pendingItemId){this._pendingItemId=null;if(revision===this._revision)this._render();}
      this._busy(false);
    }
  }
  _render() {
    const scroll=this._list.scrollTop;
    this._list.replaceChildren();
    if(!this._items.length){this._empty(this._config.mode==='search'?'No results found.':'Queue is empty.');return;}
    for(const item of this._items){
      const row=document.createElement('div');row.className='row'+(item.id===this._pendingItemId?' pending':'');
      row.dataset.queueItem=item.id;
      const icon=document.createElement('ha-icon');icon.icon=item.current?'mdi:play':
        ({track:'mdi:music-note',album:'mdi:album',playlist:'mdi:playlist-music',radio:'mdi:radio'}[item.type]||'mdi:music-note');
      if(item.current)icon.className='current'; row.append(icon);
      const text=document.createElement('div');text.className='text';
      const title=document.createElement('div');title.className='name';title.textContent=item.name;title.title=item.name;text.append(title);
      const detail=document.createElement('div');detail.className='detail';detail.textContent=item.id===this._pendingItemId?this._pendingLabel:[item.artist,item.type].filter(Boolean).join(' · ');text.append(detail);row.append(text);
      if(this._config.mode==='search'){
        const actions=document.createElement('div');actions.className='actions';
        for(const [option,label,mdi] of [['replace','Play now','mdi:play'],['next','Play next','mdi:playlist-play'],['add','Add to end of queue','mdi:playlist-plus']]){
          const button=document.createElement('button');button.title=label;button.setAttribute('aria-label',label+' — '+item.name);
          const i=document.createElement('ha-icon');i.icon=mdi;button.append(i);
          const caption=document.createElement('span');caption.className='caption';caption.textContent={replace:'Play',next:'Next',add:'Add'}[option];button.append(caption);
          button.onclick=()=>this._enqueue(item,option);actions.append(button);
        }row.append(actions);
      }else{
        const jump=document.createElement('button');jump.className='queue-track';
        jump.setAttribute('aria-label',(item.current?'Current track: ':'Play ')+item.name);
        jump.dataset.queueBoundary=String(Boolean(item.current));jump.disabled=Boolean(item.current)||this._loading||this._queueRefreshPending;
        const art=document.createElement('span');art.className='queue-art';
        if(item.image && /^https?:\/\//.test(item.image)){
          const image=document.createElement('img');image.src=item.image;image.alt='';image.loading='lazy';image.decoding='async';
          image.onerror=()=>{image.remove();art.append(icon);};art.append(image);
          if(item.current){const marker=document.createElement('ha-icon');marker.icon='mdi:play';marker.className='current-marker';art.append(marker);}
        }else art.append(icon);
        jump.append(art,text);jump.onclick=()=>this._queueAction(item,'play_item');row.replaceChildren(jump);
        if(this._config.editable!==false && !item.current){
          const actions=document.createElement('div');actions.className='queue-actions';
          const position=this._items.indexOf(item);
          for(const [label,mdi,direction] of [['Play next','mdi:arrow-collapse-up',2],['Move up','mdi:chevron-up',-1],['Move down','mdi:chevron-down',1],['Remove from queue','mdi:trash-can-outline',0]]){
            const button=document.createElement('button');button.title=label;button.setAttribute('aria-label',label+' — '+item.name);
            button.dataset.queueAction=direction===2?'play_next':direction===-1?'move-up':direction===1?'move-down':'remove';
            if(direction===2)button.className='play-next';
            const boundary=direction===2 ? item.can_play_next===false || position===(this._items[0]?.current?1:0)
              : direction===-1 ? item.can_move_up===false || position===0 || this._items[position-1]?.current
              : direction===1 ? item.can_move_down===false || position===this._items.length-1 : false;
            button.dataset.queueBoundary=String(Boolean(boundary));button.disabled=Boolean(boundary)||this._loading||this._queueRefreshPending;
            const i=document.createElement('ha-icon');i.icon=mdi;button.append(i);
            button.onclick=e=>{e.stopPropagation();direction===2?this._queueAction(item,'play_next'):direction?this._queueAction(item,'move',direction):this._remove(item);};actions.append(button);
          }row.append(actions);
        }
      }this._list.append(row);
    }
    this._list.scrollTop=scroll;
  }
}
if(!customElements.get('echo-jukebox-card'))customElements.define('echo-jukebox-card',EchoJukeboxCard);
