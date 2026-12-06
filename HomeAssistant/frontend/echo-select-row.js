// Native HA dropdown, with a bounded trigger and ellipsis for long selections.
// Scoped to this row: no global frontend patch and no third-party card library.
// Explicitly load HA's stock select components, even when both rows use us.
const nativeSelectReady = window.loadCardHelpers().then((helpers) => {
  helpers.createRowElement({ entity: "input_select.echo_media_player" });
  return Promise.all([
    customElements.whenDefined("ha-select"),
    customElements.whenDefined("hui-generic-entity-row"),
  ]);
});

class EchoSelectRow extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `
      <style>
        :host { display: block; min-width: 0; }
        hui-generic-entity-row { display: flex; align-items: center; min-width: 0; }
        ha-select { width: 100%; min-width: 0; max-width: 100%; }
        ha-icon.busy { animation: echo-status-spin 1.2s linear infinite; }
        @keyframes echo-status-spin { to { transform: rotate(360deg); } }
        @media (prefers-reduced-motion: reduce) { ha-icon.busy { animation: none; } }
      </style>
      <hui-generic-entity-row hide-name><ha-select></ha-select></hui-generic-entity-row>`;
    this._select = this.shadowRoot.querySelector("ha-select");
    this._row = this.shadowRoot.querySelector("hui-generic-entity-row");
    this._select.addEventListener("selected", (event) => {
      const option = event.detail.value;
      const state = this._hass.states[this._config.entity];
      if (option !== state.state && state.attributes.options.includes(option)) {
        this._hass.callService(this._config.entity.split(".")[0], "select_option", {
          entity_id: this._config.entity, option,
        }).catch(() => {}); // HA displays service failures through its native UI.
      }
    });
  }

  setConfig(config) {
    if (!config.entity) throw new Error("Entity must be specified");
    this._config = config;
    // Narrow media rails need the full width for the native selector. Keep
    // icons/status rows unchanged everywhere else.
    this._row.style.display = config.compact ? 'none' : '';
    if (config.compact) this.shadowRoot.append(this._select);
    else this._row.append(this._select);
  }

  set hass(hass) {
    this._hass = hass;
    const state = hass.states[this._config.entity];
    if (!state) return;
    Object.assign(this._row, { hass, config: this._config });
    const busy = this._config.busy_entity && hass.states[this._config.busy_entity]?.state === 'on';
    if (this._config.status_entity) {
      if (!this._statusIcon) {
        this._statusIcon = document.createElement('ha-icon');
        this._statusIcon.slot = 'icon';
        this._row.append(this._statusIcon);
      }
      const status = hass.states[this._config.status_entity]?.state || '';
      const icon = busy ? 'mdi:loading' : state.attributes.icon;
      const error = icon === 'mdi:alert-circle';
      this._statusIcon.icon = icon;
      this._statusIcon.classList.toggle('busy', Boolean(busy));
      this._statusIcon.style.color = error ? 'var(--error-color, #db4437)' :
        busy ? 'var(--warning-color, #ffa600)' : 'var(--state-icon-color, #44739e)';
      this._statusIcon.title = busy && !/^(Stopping|Switching)/.test(status) ? 'Switching mode…' : status;
      this._statusIcon.setAttribute('aria-label', this._statusIcon.title);
    }
    Object.assign(this._select, {
      label: this._config.name || state.attributes.friendly_name,
      value: state.state,
      options: (state.attributes.options || []).map(value => ({ value, label: this._optionLabel(value) })),
      disabled: Boolean(busy) || ["unavailable", "unknown"].includes(state.state),
    });
    // HA's trigger has an intrinsic content width. Constrain only this instance.
    this._boundTrigger();
  }

  _optionLabel(value) {
    // Keep stable helper values so saved per-Show selections and scripts do
    // not need a disruptive migration merely to clarify a speaker's label.
    const speakerSelector = /^input_select\.(?:echo_media_player|echo_show_\d+_owner_media_player)$/;
    const labels = this._config.option_labels ||
      (speakerSelector.test(this._config.entity) ? {Kitchen: 'Kitchen - Sonos'} : {});
    return labels[value] || value;
  }

  async _boundTrigger() {
    await nativeSelectReady;
    await this._select.updateComplete;
    const root = this._select.shadowRoot;
    if (!root || root.querySelector("#echo-width")) return;
    const style = document.createElement("style");
    style.id = "echo-width";
    style.textContent = `
      ha-dropdown, ha-picker-field { display: block; width: 100%; min-width: 0; }
    `;
    root.append(style);
    const picker = root.querySelector("ha-picker-field");
    if (!picker) return;
    await picker.updateComplete;
    const pickerStyle = document.createElement("style");
    pickerStyle.textContent = `
      ha-combo-box-item { width: 100%; min-width: 0; }
      [slot="headline"] { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
    `;
    picker.shadowRoot?.append(pickerStyle);
  }
}
if (!customElements.get("echo-select-row")) {
  customElements.define("echo-select-row", EchoSelectRow);
}
