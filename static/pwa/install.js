/* Vishakha One PWA install flow: secure origins only; no auto prompts. */
(() => {
  'use strict';
  if (!('serviceWorker' in navigator) || !window.isSecureContext) return;
  navigator.serviceWorker.register('/service-worker.js', {scope: '/'})
    .catch(error => console.warn('Vishakha One PWA registration failed:', error));
  let deferredPrompt = null;
  const standalone = window.matchMedia('(display-mode: standalone)').matches || navigator.standalone === true;
  if (standalone) return;
  const DAY = 86400000, SNOOZE = 'vone_install_snooze';
  // a small stack of cards (install, notifications) shared with push.js
  function cardHost() {
    if (!document.getElementById('vone-cards-css')) { const l = document.createElement('link'); l.id = 'vone-cards-css'; l.rel = 'stylesheet'; l.href = '/static/pwa/cards.css'; document.head.appendChild(l); }
    let h = document.getElementById('vone-cards');
    if (!h) { h = document.createElement('div'); h.id = 'vone-cards'; h.setAttribute('aria-live', 'polite'); document.body.appendChild(h); }
    return h;
  }
  const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  function snoozed() { try { return Date.now() - parseInt(localStorage.getItem(SNOOZE) || '0', 10) < DAY; } catch (e) { return false; } }
  function showInstallCard() {
    if (document.getElementById('vone-install-card') || snoozed()) return;
    const c = document.createElement('div'); c.id = 'vone-install-card'; c.className = 'vcard'; c.setAttribute('role', 'region'); c.setAttribute('aria-label', 'Install app');
    c.innerHTML = '<img class="vc-ico" src="/static/pwa/icon-192.png" alt="" width="44" height="44"><div class="vc-text"><b>Install Vishakha One</b><span>' +
      (ios && !deferredPrompt ? 'Tap the Share button, then &ldquo;Add to Home Screen&rdquo;.' : 'Add it to this device for one-tap access, like an app.') + '</span></div>' +
      '<div class="vc-acts">' + (ios && !deferredPrompt ? '' : '<button type="button" class="vc-yes">Install</button>') + '<button type="button" class="vc-no">' + (ios && !deferredPrompt ? 'Got it' : 'Not now') + '</button></div>';
    cardHost().prepend(c);
    c.querySelector('.vc-no').addEventListener('click', () => { try { localStorage.setItem(SNOOZE, String(Date.now())); } catch (e) {} c.remove(); });
    const yes = c.querySelector('.vc-yes');
    if (yes) yes.addEventListener('click', async () => {
      if (!deferredPrompt) return;
      const p = deferredPrompt; deferredPrompt = null; c.remove();
      try { await p.prompt(); } catch (error) { console.warn('PWA prompt failed:', error); }
    });
  }
  window.addEventListener('beforeinstallprompt', event => { event.preventDefault(); deferredPrompt = event; setTimeout(showInstallCard, 1200); });
  if (ios) setTimeout(showInstallCard, 2500);
  window.addEventListener('appinstalled', () => { const c = document.getElementById('vone-install-card'); if (c) c.remove(); });
  const installButton = document.getElementById('vone-pwa-install');
  const instructions = document.getElementById('vone-pwa-ios-help');
  if (!installButton) return;
  const isiOS = /iPad|iPhone|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  if (isiOS) {
    installButton.hidden = false;
    installButton.textContent = 'Add to Home Screen';
    installButton.addEventListener('click', () => {
      if (instructions) instructions.hidden = !instructions.hidden;
    });
  }
  window.addEventListener('beforeinstallprompt', event => {
    event.preventDefault();
    deferredPrompt = event;
    installButton.hidden = false;
  });
  installButton.addEventListener('click', async () => {
    if (!deferredPrompt) return;
    const prompt = deferredPrompt;
    deferredPrompt = null;
    installButton.hidden = true;
    try { await prompt.prompt(); } catch (error) { console.warn('PWA prompt failed:', error); }
  });
  window.addEventListener('appinstalled', () => {
    installButton.hidden = true;
    if (instructions) instructions.hidden = true;
  });
})();
