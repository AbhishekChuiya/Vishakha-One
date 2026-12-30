"""Public PWA metadata. No user content is cached by the service worker."""
from django.http import HttpResponse, JsonResponse
from django.templatetags.static import static
from django.views.decorators.http import require_GET


@require_GET
def manifest(request):
    data = {
        "id": "/",
        "name": "Vishakha One",
        "short_name": "Vishakha One",
        "description": "Vishakha employee services and company information",
        "start_url": "/?source=pwa",
        "scope": "/",
        "display": "standalone",
        "background_color": "#ffffff",
        "theme_color": "#10263f",
        "shortcuts": [
            {"name": "My Apps", "url": "/apps/", "icons": [{"src": static("pwa/icon-192.png"), "sizes": "192x192"}]},
            {"name": "News", "url": "/news/", "icons": [{"src": static("pwa/icon-192.png"), "sizes": "192x192"}]},
            {"name": "Canteen Menu", "url": "/canteen-menu/", "icons": [{"src": static("pwa/icon-192.png"), "sizes": "192x192"}]},
            {"name": "Holiday Calendar", "url": "/holidays/", "icons": [{"src": static("pwa/icon-192.png"), "sizes": "192x192"}]},
        ],
        "icons": [
            {"src": static("pwa/icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": static("pwa/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": static("pwa/icon-maskable-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
            {"src": static("pwa/icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }
    response = JsonResponse(data, content_type="application/manifest+json")
    response["Cache-Control"] = "no-cache"
    return response


@require_GET
def service_worker(request):
    # Intentionally no CacheStorage: avoids offline copies of employee information.
    icon = static("pwa/icon-192.png")
    badge = static("pwa/badge-96.png")
    code = '''/* Vishakha One online-first service worker v18.0 (push enabled) */
const OFFLINE = '/offline/', CACHE = 'vone-offline-v1';
self.addEventListener('install', event => {
  // Only the public "you are offline" page is stored: no employee information.
  event.waitUntil(caches.open(CACHE).then(c => c.add(OFFLINE)).catch(() => {}).then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  // Everything goes to the network. Never cache authenticated HTML, APIs, media or documents.
  // Only when a page cannot be reached at all do we show the stored offline page.
  if (event.request.mode === 'navigate') {
    event.respondWith(fetch(event.request).catch(() => caches.match(OFFLINE).then(r => r || Response.error())));
  }
});
self.addEventListener('push', event => {
  let data = {};
  try { data = event.data ? event.data.json() : {}; } catch (e) { data = {body: event.data ? event.data.text() : ''}; }
  const title = data.title || 'Vishakha One';
  event.waitUntil(self.registration.showNotification(title, {
    body: data.body || '', icon: '__ICON__', badge: '__BADGE__', tag: data.tag || undefined, renotify: !!data.tag,
    vibrate: [200, 100, 200], silent: false, timestamp: Date.now(), requireInteraction: !!data.urgent,
    data: {url: data.url || '/'}
  }));
});
// The browser can replace a device's push registration by itself. Register the new one so notifications keep arriving.
self.addEventListener('pushsubscriptionchange', event => {
  event.waitUntil((async () => {
    try {
      const cfg = await (await fetch('/push/key/', {credentials: 'same-origin'})).json();
      if (!cfg.enabled) return;
      const pad = '='.repeat((4 - cfg.publicKey.length % 4) % 4);
      const raw = atob((cfg.publicKey + pad).replace(/-/g, '+').replace(/_/g, '/'));
      const key = Uint8Array.from(raw, c => c.charCodeAt(0));
      const sub = await self.registration.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: key});
      const tok = (await (await fetch('/csrf/', {credentials: 'same-origin'})).json()).token;
      await fetch('/push/subscribe/', {method: 'POST', credentials: 'same-origin', headers: {'Content-Type': 'application/json', 'X-CSRFToken': tok}, body: JSON.stringify({subscription: sub.toJSON()})});
    } catch (e) { /* the page registers again on the next visit */ }
  })());
});
self.addEventListener('notificationclick', event => {
  event.notification.close();
  const target = new URL((event.notification.data && event.notification.data.url) || '/', self.location.origin).href;
  event.waitUntil(self.clients.matchAll({type: 'window', includeUncontrolled: true}).then(list => {
    for (const client of list) {
      if (new URL(client.url).origin === self.location.origin && 'focus' in client) {
        return client.focus().then(c => (c && 'navigate' in c) ? c.navigate(target) : c);
      }
    }
    return self.clients.openWindow(target);
  }));
});
'''.replace('__ICON__', icon).replace('__BADGE__', badge)
    response = HttpResponse(code, content_type="text/javascript; charset=utf-8")
    response["Service-Worker-Allowed"] = "/"
    response["Cache-Control"] = "no-store"
    return response


@require_GET
def offline(request):
    """Public page shown by the app when the phone has no connection. Contains no employee information."""
    from django.shortcuts import render
    return render(request, "portal/offline.html")


@require_GET
def readiness(request):
    """Public diagnostics page. Does not reveal internal server configuration."""
    from django.shortcuts import render
    return render(request, "portal/pwa_readiness.html", {"heading": "Install Vishakha One"})
