// Bridge Kiosk Satellite's existing setting to HA's native toolbar flag.
// No CSS, DOM observers, polling, or HA state subscriptions.
(() => {
  const native = window.kioskSatellite;
  if (native?.platform !== 'kiosksatellite' || window.__echoNativeKiosk) return;
  const isEcho = () => /^\/(?:echo-show|echo-guest-show-[1-9]\d*)(?:\/|$)/.test(location.pathname);
  let state = null, owned = false, previous = false, frame = 0, stopped = false;
  let liveStateReceived = false;

  const setFlag = enable => window.dispatchEvent(new CustomEvent('hass-kiosk-mode', {detail: {enable}}));
  function apply() {
    frame = 0;
    if (stopped) return;
    const hass = document.querySelector('home-assistant')?.hass;
    if (!hass || typeof hass.kioskMode !== 'boolean') return;
    const enabled = isEcho() && state?.haKioskMode?.enabled === true && state.haKioskMode.hideSidebar === true;
    if (enabled) {
      if (!owned) { previous = hass.kioskMode; owned = true; }
      if (!hass.kioskMode) setFlag(true);
    } else if (owned) {
      owned = false;
      if (hass.kioskMode !== previous) setFlag(previous);
    }
  }
  function schedule() {
    if (!stopped && !frame) frame = requestAnimationFrame(apply);
  }
  function changed(event) {
    if (!event.detail?.haKioskMode) return;
    liveStateReceived = true; state = event.detail; schedule();
  }
  async function refresh() {
    try {
      const value = await native.getKioskState();
      if (!stopped && value?.haKioskMode) { state = value; schedule(); }
    } catch { /* Native bridge unavailable: leave the HA UI unchanged. */ }
  }
  function stop() {
    stopped = true; cancelAnimationFrame(frame);
    window.removeEventListener('location-changed', schedule);
    window.removeEventListener('popstate', schedule);
    window.removeEventListener('pageshow', refresh);
    window.removeEventListener('kiosksatellite:kiosk-state', changed);
    if (owned) { owned = false; setFlag(previous); }
    delete window.__echoNativeKiosk;
  }
  window.__echoNativeKiosk = {version: 1, refresh, stop, get active() { return owned; }};
  window.addEventListener('location-changed', schedule);
  window.addEventListener('popstate', schedule);
  window.addEventListener('pageshow', refresh);
  window.addEventListener('kiosksatellite:kiosk-state', changed);
  // Lovelace resources normally load after HA is ready. Also wait for the
  // element's first update so an early load cannot outrun its event listener.
  Promise.all([customElements.whenDefined('home-assistant'), native.getKioskState()])
    .then(async ([, value]) => {
      await document.querySelector('home-assistant')?.updateComplete;
      if (!liveStateReceived) state = value;
      schedule();
    }).catch(() => {});
})();
