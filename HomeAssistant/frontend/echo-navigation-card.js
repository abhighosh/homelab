// Preserve stock playback controls; navigate only from non-interactive areas.
class EchoNavigationCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: 'open' });
    this.shadowRoot.innerHTML = '<style>:host{display:block;height:100%;cursor:pointer;box-sizing:border-box} :host> :not(style){display:block;height:100%;min-width:0;box-sizing:border-box}</style>';
    this.addEventListener('click', event => {
      if(this._config?.controls_only)return;
      if (this._isControlEvent(event)) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      history.pushState(null, '', this._config.navigation_path);
      window.dispatchEvent(new Event('location-changed'));
    }, { capture: true });
    this.addEventListener('keydown', event => {
      if (!this._config?.controls_only && event.composedPath()[0] === this &&
          (event.key === 'Enter' || event.key === ' ')) {
        event.preventDefault();
        this.click();
      }
    });
  }
  _isControlEvent(event) {
    // composedPath sees the actual button/slider inside HA's shadow DOM.
    return event.composedPath().some(node => node !== this &&
      node instanceof Element && node.matches(
        'button, a, input, select, textarea, [role="button"], [role="slider"], ' +
        'ha-icon-button, ha-slider, ha-control-slider, mwc-icon-button'
      ));
  }
  async setConfig(config) {
    if (!config.card || (!config.controls_only && !config.navigation_path?.startsWith('/'))) {
      throw new Error('A card and local navigation_path are required');
    }
    this._config = config;
    this._clearFeedback();
    this.tabIndex = config.controls_only ? -1 : 0;
    this.setAttribute('role', config.controls_only ? 'group' : 'link');
    this.setAttribute('aria-label', config.controls_only ? 'Media controls' : 'Open Media');
    this.style.cursor=config.controls_only?'default':'';
    const helpers = await window.loadCardHelpers();
    this._card?.remove();
    this._activeCardConfig = this._selectedCardConfig();
    this._card = helpers.createCardElement(this._activeCardConfig);
    this._card.hass = this._playerHass();
    this.shadowRoot.append(this._card);
    // Scoped to this wrapper. Stock media-control removes bottom padding for
    // radio/no-progress playback, which makes the guest home tiles uneven.
    if (config.compact_media || (Number.isFinite(config.content_padding) && config.content_padding >= 0 && config.content_padding <= 24)) {
      const card=this._card;
      await customElements.whenDefined(card.localName);
      await card.updateComplete;
      if (card!==this._card) return;
      if (card.shadowRoot) {
        const style = document.createElement('style');
        style.id='echo-player-padding';
        style.textContent = config.compact_media ? `
          .player{padding:6px 12px !important}
          .title-controls{padding-top:0 !important}
          .media-info{font-size:12px;line-height:16px}
          .media-info hui-marquee{font-size:14px;margin:0}
          .controls{padding:0 !important}
          .controls ha-icon-button{--ha-icon-button-size:44px !important;--mdc-icon-size:28px !important}
          .player>ha-slider{display:none}
        ` : `.player {padding:${config.content_padding}px !important;}`;
        card.shadowRoot.append(style);
      }
    }
  }
  set hass(hass) {
    this._hass = hass;
    if(this._card && this._config?.player_entities){
      const selected=this._selectedCardConfig();
      if(selected.entity!==this._activeCardConfig?.entity){
        this._clearFeedback();this._activeCardConfig=selected;this._card.setConfig(selected);
      }
    }
    this._confirmFeedback();
    if (this._card) this._card.hass = this._playerHass();
  }
  _selectedCardConfig() {
    const selected=this._hass?.states[this._config.entity_selector]?.state;
    const entity=this._config.player_entities?.[selected];
    const name = entity === 'media_player.kitchen' ? 'Kitchen - Sonos' : selected;
    return entity ? {...this._config.card,entity,name} : this._config.card;
  }
  _playerHass() {
    const hass = this._hass;
    if (!hass || !this._config?.playback_feedback) return hass;
    // Observe actual native service calls rather than guessing which DOM icon
    // was tapped. Keep HA's native controls and service handling unchanged.
    return {...hass, callService: async (domain, service, ...args) => {
      const labels = {media_play: 'Starting playback…', media_pause: 'Pausing…',
        media_play_pause: 'Updating playback…', media_stop: 'Stopping…',
        media_next_track: 'Next track…', media_previous_track: 'Previous track…'};
      const observed = domain === 'media_player' && labels[service];
      const request = observed ? this._startFeedback(service, labels[service]) : null;
      this._notifyQueue(request,'started');
      try {
        const result=await hass.callService(domain, service, ...args);
        this._notifyQueue(request,'completed');
        return result;
      } catch (error) {
        this._notifyQueue(request,'failed');
        if (request && this._pending === request) this._finishFeedback('Playback request failed');
        throw error;
      }
    }};
  }
  _notifyQueue(request,stage){
    if(!request || !['media_next_track','media_previous_track'].includes(request.service))return;
    window.dispatchEvent(new CustomEvent('echo-playback-change',{
      detail:{entity:request.entity,service:request.service,stage},
    }));
  }
  _startFeedback(service, label) {
    this._clearFeedback();
    const entity=(this._activeCardConfig || this._config.card).entity;
    const before = this._hass.states[entity];
    const intent = service === 'media_play_pause'
      ? (['playing', 'buffering'].includes(before?.state) ? 'media_pause' : 'media_play')
      : service;
    if (service === 'media_play_pause') label = intent === 'media_pause' ? 'Pausing…' : 'Starting playback…';
    const request = this._pending = {service, intent, before, entity};
    this._setTitle(label);
    this._feedbackTimer = setTimeout(() => {
      if (this._pending === request) this._finishFeedback('Playback not confirmed');
    }, 10000);
    return request;
  }
  _confirmFeedback() {
    const pending = this._pending;
    const state = this._hass?.states[(this._activeCardConfig || this._config?.card)?.entity];
    if (!pending || !state) return;
    const before = pending.before;
    const intent = pending.intent || pending.service;
    const expected = {media_play: 'playing', media_pause: 'paused'}[intent];
    // Live radio/players without pause support stop instead. Idle/off confirms
    // that playback ended; do not falsely report a failed pause in that case.
    const pausedOrStopped = intent === 'media_pause' && ['paused', 'idle', 'off'].includes(state.state);
    const track = ['media_next_track', 'media_previous_track'].includes(pending.service);
    const changedTrack = track && before && (
      state.attributes.media_content_id !== before.attributes.media_content_id ||
      state.attributes.media_title !== before.attributes.media_title ||
      // A restart of the same track is also a valid previous-track response.
      (Number(before.attributes.media_position) > 3 && Number(state.attributes.media_position) < 2));
    if (pausedOrStopped || (expected && state.state === expected) || changedTrack ||
        (pending.service === 'media_stop' && ['idle', 'off'].includes(state.state))) {
      this._clearFeedback();
      this._setTitle();
      this._notifyQueue(pending,'confirmed');
    }
  }
  _setTitle(label) {
    this._card?.setConfig({... (this._activeCardConfig || this._config.card),
      ...(label ? {name: label} : {})});
  }
  _finishFeedback(label) {
    this._clearFeedback();
    this._setTitle(label);
    this._feedbackTimer = setTimeout(() => {
      this._feedbackTimer = null;
      this._setTitle();
    }, 4000);
  }
  _clearFeedback() {
    clearTimeout(this._feedbackTimer);
    this._feedbackTimer = null;
    this._pending = null;
  }
  disconnectedCallback() { this._clearFeedback(); }
  getCardSize() { return this._card?.getCardSize?.() ?? 3; }
}
if (!customElements.get('echo-navigation-card')) {
  customElements.define('echo-navigation-card', EchoNavigationCard);
}
