// Paint lightweight feedback before mounting the heavier forecast chart.
// No data requests, polling loop or changes to the wrapped card's behaviour.
class EchoLoadingCard extends HTMLElement {
  constructor() {
    super();this.attachShadow({mode:'open'});
    this.shadowRoot.innerHTML=`<style>
      :host{display:block;height:100%;min-width:0;position:relative}
      .content{height:100%;min-width:0}.content>*{display:block;height:100%;min-width:0}
      ha-card:not([hidden]) + .content{visibility:hidden}
      ha-card{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;gap:12px;box-sizing:border-box;z-index:1;font-size:14px;color:var(--secondary-text-color)}
      .spinner{width:24px;height:24px;border:3px solid var(--divider-color);border-top-color:var(--primary-color);border-radius:50%;animation:spin 1s linear infinite}
      .forecast-status{position:absolute;top:12px;right:14px;z-index:2;max-width:45%;box-sizing:border-box;padding:3px 7px;border-radius:8px;font-size:12px;line-height:18px;color:var(--secondary-text-color);background:var(--card-background-color,var(--ha-card-background));white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
      .forecast-status.unavailable{color:var(--error-color)}
      @keyframes spin{to{transform:rotate(360deg)}}
      @media(prefers-reduced-motion:reduce){.spinner{animation:none}}
      [hidden]{display:none!important}
    </style><ha-card role="status" aria-live="polite" aria-busy="true"><span class="spinner" aria-hidden="true"></span><span>Loading forecast…</span></ha-card><div class="content"></div><div class="forecast-status" role="status" aria-live="polite" hidden></div>`;
  }
  setConfig(config) {
    if(!config.card)throw new Error('A wrapped card is required');
    this._cancel();this._revision=(this._revision||0)+1;this._config=config;
    this._child=null;this.shadowRoot.querySelector('.content').replaceChildren();
    this.shadowRoot.querySelector('ha-card').hidden=false;
    this._forecastStatus();
    if(this.isConnected)this._schedule();
  }
  set hass(hass){this._hass=hass;if(this._child)this._child.hass=hass;this._forecastStatus();}
  _forecastStatus(){
    const badge=this.shadowRoot.querySelector('.forecast-status');
    const entity=this._config?.forecast_status_entity;
    const state=this._hass?.states[entity];
    const status=state?.state;
    badge.hidden=!entity || status==='ok';
    if(badge.hidden)return;
    const cached=status==='cached';
    badge.textContent=cached?'Cached forecast':'Forecast unavailable';
    badge.classList.toggle('unavailable',!cached);
    const fetched=Number(state?.attributes.fetched_at);
    const time=Number.isFinite(fetched)&&fetched>0?new Date(fetched*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):null;
    badge.title=cached?'Using the last successful forecast'+(time?' · updated '+time:''):
      'The weather service could not supply a recent forecast';
  }
  getCardSize(){return 3;}
  _chartConfig(){
    const config=structuredClone(this._config.card);
    if(this._config.responsive_chart && this._tallQuery?.matches){
      config.apex_config ??= {};config.apex_config.chart ??= {};
      config.apex_config.chart.height='100%';
      config.apex_config.chart.redrawOnParentResize=true;
    }
    return config;
  }
  connectedCallback(){
    if(this._config?.responsive_chart && !this._tallQuery && window.matchMedia){
      this._tallQuery=window.matchMedia('(min-width:850px) and (min-height:600px) and (max-aspect-ratio:19/10)');
      this._tallChanged=()=>{
        if(this._child?.setConfig)this._child.setConfig(this._chartConfig());
      };
      this._tallQuery.addEventListener('change',this._tallChanged);
    }
    if(!this._child && this._config){
      const placeholder=this.shadowRoot.querySelector('ha-card');
      placeholder.hidden=false;placeholder.setAttribute('aria-busy','true');
      placeholder.querySelector('.spinner').hidden=false;
      placeholder.querySelector('span:last-child').textContent=this._config.label||'Loading forecast…';
      this._schedule();
    }
  }
  disconnectedCallback(){
    this._tallQuery?.removeEventListener('change',this._tallChanged);this._tallQuery=null;
    this._cancel();this._revision=(this._revision||0)+1;this._child=null;
    this.shadowRoot.querySelector('.content').replaceChildren();
  }
  _cancel(){
    cancelAnimationFrame(this._frame);clearTimeout(this._timer);clearTimeout(this._timeout);
    this._observer?.disconnect();this._observer=null;
  }
  _schedule(){
    this._cancel();
    // The second frame + task boundary lets the browser actually paint the
    // pane/placeholder before ApexCharts performs synchronous SVG setup.
    this._frame=requestAnimationFrame(()=>{
      this._frame=requestAnimationFrame(()=>{
        this._timer=setTimeout(()=>this._mount(),0);
      });
    });
  }
  async _mount(){
    const revision=this._revision;
    try{
      const helpers=await window.loadCardHelpers();
      if(!this.isConnected || revision!==this._revision)return;
      const child=helpers.createCardElement(this._chartConfig());this._child=child;
      child.hass=this._hass;this.shadowRoot.querySelector('.content').append(child);
      // Bounded fallback also reveals native empty/error states, rather than
      // leaving a spinner indefinitely if the forecast is unavailable.
      this._timeout=setTimeout(()=>this._reveal(),12000);
      await customElements.whenDefined(child.localName);await child.updateComplete;
      if(!this.isConnected || revision!==this._revision)return;
      const root=child.shadowRoot;
      if(!root){this._reveal();return;}
      const check=()=>{
        const loading=root.querySelector('#spinner.lds-ring');
        const plotted=[...root.querySelectorAll('.apexcharts-series path[d]')].some(p=>(p.getAttribute('d')||'').length>4);
        if(!loading && (plotted || root.querySelector('hui-error-card')))this._reveal();
      };
      this._observer=new MutationObserver(check);
      this._observer.observe(root,{childList:true,subtree:true,attributes:true,attributeFilter:['class','d']});
      check();
    }catch(error){
      if(revision!==this._revision)return;
      this._cancel();const placeholder=this.shadowRoot.querySelector('ha-card');
      placeholder.querySelector('.spinner').hidden=true;
      placeholder.querySelector('span:last-child').textContent=this._config.error_message||'Forecast graph could not load. Reopen Weather to retry.';
      placeholder.setAttribute('aria-busy','false');
    }
  }
  _reveal(){
    this._cancel();const placeholder=this.shadowRoot.querySelector('ha-card');
    placeholder.hidden=true;placeholder.setAttribute('aria-busy','false');
  }
}
if(!customElements.get('echo-loading-card'))customElements.define('echo-loading-card',EchoLoadingCard);
