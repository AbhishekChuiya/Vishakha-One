/* Vishakha One - browser notifications. Asks politely, only after sign-in, and asks again after a day if you choose Not now. */
(function () {
  "use strict";
  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
    document.documentElement.setAttribute("data-push", "unsupported");
    // Say WHY on the profile page: browsers only allow notifications on https:// pages or on localhost.
    var why = window.isSecureContext === false
      ? "Your browser only allows notifications on a secure address. Open this site as http://localhost:" + (location.port || "8000") + " on your own computer, or use the https:// address."
      : "This browser does not support notifications.";
    document.addEventListener("DOMContentLoaded", function () { document.querySelectorAll("[data-push-state]").forEach(function (el) { el.textContent = why; }); });
    return;
  }
  var DISMISS = "vone_push_dismissed", DAY = 86400000;
  // The security token comes from the page itself (or from /csrf/), never from reading cookies:
  // on a shared address like localhost another app can own a cookie with the same name.
  function pageToken() { var f = document.querySelector('input[name="csrfmiddlewaretoken"]'); return f ? f.value : ""; }
  function freshToken() { return fetch("/csrf/", { credentials: "same-origin", cache: "no-store" }).then(function (r) { return r.json(); }).then(function (j) { return j.token || ""; }).catch(function () { return ""; }); }
  function b64(s) { var p = "=".repeat((4 - s.length % 4) % 4), r = (s + p).replace(/-/g, "+").replace(/_/g, "/"), raw = atob(r), a = new Uint8Array(raw.length); for (var i = 0; i < raw.length; i++) a[i] = raw.charCodeAt(i); return a; }
  function rawPost(url, body, token) { return fetch(url, { method: "POST", credentials: "same-origin", keepalive: true, headers: { "Content-Type": "application/json", "X-CSRFToken": token }, body: JSON.stringify(body) }); }
  function post(url, body) {
    var t = pageToken();
    return (t ? Promise.resolve(t) : freshToken()).then(function (tok) {
      return rawPost(url, body, tok).then(function (r) {
        if (r.status !== 403) return r;
        return freshToken().then(function (t2) { return rawPost(url, body, t2); });      // one retry with a new token
      });
    });
  }
  function getRegistration() { return navigator.serviceWorker.register("/service-worker.js", { scope: "/" }).then(function () { return navigator.serviceWorker.ready; }); }
  var cfg = null;
  function config() { if (cfg) return cfg; cfg = fetch("/push/key/", { credentials: "same-origin" }).then(function (r) { return r.json(); }).catch(function () { return { enabled: false }; }); return cfg; }

  function sameKey(sub, want) {
    var k = sub.options && sub.options.applicationServerKey; if (!k) return true;       // browser does not tell us: keep it
    var a = new Uint8Array(k); if (a.length !== want.length) return false;
    for (var i = 0; i < a.length; i++) if (a[i] !== want[i]) return false;
    return true;
  }
  function subscribe() {
    return config().then(function (c) {
      if (!c.enabled) throw new Error("disabled");
      return getRegistration().then(function (reg) {
        return reg.pushManager.getSubscription().then(function (existing) {
          var want = b64(c.publicKey);
          if (existing && sameKey(existing, want)) return existing;
          // The server's push key changed (new keys, or another environment): the old registration can never receive anything, so replace it.
          var fresh = function () { return reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: want }); };
          return existing ? existing.unsubscribe().then(fresh, fresh) : fresh();
        });
      });
    }).then(function (sub) { return post("/push/subscribe/", { subscription: sub.toJSON() }).then(function (r) { if (!r.ok) throw new Error("save"); return sub; }); });
  }
  function unsubscribe() {
    return getRegistration().then(function (reg) { return reg.pushManager.getSubscription(); }).then(function (sub) {
      if (!sub) return; var ep = sub.endpoint; return post("/push/unsubscribe/", { endpoint: ep }).then(function () { return sub.unsubscribe(); });
    });
  }
  function enable() {
    return Notification.requestPermission().then(function (p) { if (p !== "granted") throw new Error(p); return subscribe(); });
  }
  window.VonePush = { enable: enable, disable: unsubscribe, subscribe: subscribe };

  function toast(msg) { var t = document.createElement("div"); t.className = "toast"; t.textContent = msg; document.body.appendChild(t); setTimeout(function () { t.remove(); }, 3200); }

  // ---- the polite prompt ----
  function showPrompt() {
    if (!document.getElementById("vone-cards-css")) { var l = document.createElement("link"); l.id = "vone-cards-css"; l.rel = "stylesheet"; l.href = "/static/pwa/cards.css"; document.head.appendChild(l); } var host = document.getElementById("vone-cards"); if (!host) { host = document.createElement("div"); host.id = "vone-cards"; host.setAttribute("aria-live", "polite"); document.body.appendChild(host); } if (document.querySelector(".push-prompt")) return;
    var box = document.createElement("div"); box.className = "push-prompt"; box.setAttribute("role", "region"); box.setAttribute("aria-label", "Notifications");
    box.innerHTML = '<span class="pp-ico" aria-hidden="true">&#128276;</span><div class="pp-text"><b>Get notified on this device</b><span>Allow notifications to hear about approvals, company notices and updates, even when this tab is closed.</span></div><div class="pp-acts"><button type="button" class="pp-yes">Turn on</button><button type="button" class="pp-no">Not now</button></div>';
    host.appendChild(box);
    box.querySelector(".pp-no").addEventListener("click", function () { try { localStorage.setItem(DISMISS, String(Date.now())); } catch (e) {} box.remove(); });
    box.querySelector(".pp-yes").addEventListener("click", function () {
      enable().then(function () { box.remove(); toast("Notifications are on."); refreshToggles(); })
        .catch(function (e) { box.remove(); if (String(e && e.message) === "denied") toast("Notifications are blocked in your browser settings."); refreshToggles(); });
    });
  }

  // ---- profile page toggle ----
  function refreshToggles() {
    document.querySelectorAll("[data-push-toggle]").forEach(function (btn) {
      var state = btn.parentNode.querySelector("[data-push-state]");
      config().then(function (c) {
        if (!c.enabled) { btn.hidden = true; if (state) state.textContent = "Notifications are not switched on for this site yet. Ask your administrator."; return; }
        if (Notification.permission === "denied") { btn.hidden = true; if (state) state.textContent = "Blocked in your browser settings. Allow notifications for this site in the address-bar lock menu, then reload."; return; }
        getRegistration().then(function (reg) { return reg.pushManager.getSubscription(); }).then(function (sub) {
          var on = !!sub && Notification.permission === "granted";
          btn.hidden = false; btn.textContent = on ? "Turn off notifications" : "Turn on notifications"; btn.setAttribute("data-on", on ? "1" : "0");
          if (state) state.textContent = on ? "Notifications are on for this device." : "Notifications are off for this device.";
          var t = btn.parentNode.querySelector("[data-push-test]"); if (t) t.hidden = !on;
        });
      });
    });
  }
  document.addEventListener("click", function (e) {
    var tb = e.target.closest("[data-push-test]");
    if (tb) {
      post("/push/test/", {}).then(function (r) { return r.json().catch(function () { return { ok: false, error: "http", status: r.status }; }).then(function (j) { j.status = j.status || r.status; return j; }); }).then(function (j) {
        var m = {
          no_device: "This device is not registered yet. Turn notifications off and on again.",
          disabled: "Push is not switched on for this site (no push keys). Restart the server and reload.",
          library: "The server is missing the push library. Run: pip install -r requirements.txt, then restart the server.",
          network: "The server could not reach Chrome's push service. Check the internet or proxy on the computer running the server.",
          expired: "This device's subscription expired. Turn notifications off and on again.",
          push_service: "Chrome's push service refused the message (" + (j.detail || "no details") + "). Turn notifications off and on again.",
          csrf: "Your page was open for a long time. Reload the page and try again.",
          server: "The server hit an error: " + (j.detail || "see the terminal window.")
        };
        toast(j.ok ? "Test sent. It should pop up in a few seconds." : (m[j.error] || ("Could not send a test (error " + j.status + "). See the terminal window running the server.")));
      }).catch(function () { toast("Could not reach the server."); });
      return;
    }
    var btn = e.target.closest("[data-push-toggle]"); if (!btn) return;
    var on = btn.getAttribute("data-on") === "1";
    (on ? unsubscribe() : enable()).then(function () { toast(on ? "Notifications turned off." : "Notifications are on."); refreshToggles(); })
      .catch(function () { toast("Could not change notifications. Check your browser settings."); refreshToggles(); });
  });

  // ---- sign-out: stop this browser receiving the previous person's notifications ----
  document.addEventListener("submit", function (e) {
    var f = e.target; if (!f || !f.action || f.action.indexOf("/logout/") < 0) return;
    try { navigator.serviceWorker.ready.then(function (reg) { return reg.pushManager.getSubscription(); }).then(function (sub) { if (sub) post("/push/unsubscribe/", { endpoint: sub.endpoint }); }); } catch (err) {}
  }, true);

  function start() {
    config().then(function (c) {
      refreshToggles();
      if (!c.enabled) return;
      if (Notification.permission === "granted") { subscribe().catch(function () {}); return; }          // keep the server copy fresh
      if (Notification.permission !== "default") return;
      var last = 0; try { last = parseInt(localStorage.getItem(DISMISS) || "0", 10); } catch (e) {}
      if (Date.now() - last > DAY) setTimeout(showPrompt, 3000);
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
