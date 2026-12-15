/* Vishakha One employee portal: theme, sidebar, menus, live search, notifications, favourites, tabs. */
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };
  var root = document.documentElement;
  function csrf() {
    var f = document.querySelector('input[name="csrfmiddlewaretoken"]');   // the token printed in the page always matches what the server expects
    if (f && f.value) return f.value;
    var m = document.cookie.match(/(?:^|; )(?:[a-z_]*csrftoken)=([^;]+)/i);
    return m ? decodeURIComponent(m[1]) : "";
  }
  function toast(text, ms) {
    var t = document.createElement("div"); t.className = "toast"; t.setAttribute("role", "status"); t.textContent = text;
    document.body.appendChild(t); setTimeout(function () { t.remove(); }, ms || 2600);
  }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) { return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]; }); }

  // ---- theme (same storage key the portal always used) ----
  function syncTheme() {
    var dark = root.getAttribute("data-theme") === "dark";
    $$("[data-theme-toggle][role=switch]").forEach(function (b) { b.setAttribute("aria-checked", dark ? "true" : "false"); });
  }
  $$("[data-theme-toggle]").forEach(function (b) {
    b.addEventListener("click", function () {
      var dark = root.getAttribute("data-theme") !== "dark";
      root.classList.add("theme-anim"); setTimeout(function () { root.classList.remove("theme-anim"); }, 450);
      root.setAttribute("data-theme", dark ? "dark" : "light"); store.set("vishakha_one_theme", dark ? "dark" : "light");
      syncTheme();
    });
  });
  syncTheme();

  // ---- sidebar: mobile drawer + desktop collapse ----
  $$("[data-nav-toggle]").forEach(function (b) { b.addEventListener("click", function () { root.classList.toggle("nav-open"); }); });
  var scrim = $(".vx-scrim"); if (scrim) scrim.addEventListener("click", function () { root.classList.remove("nav-open"); });
  var collapse = $("[data-side-collapse]");
  if (collapse) collapse.addEventListener("click", function () {
    var mini = root.getAttribute("data-side") === "mini"; if (mini) root.removeAttribute("data-side"); else root.setAttribute("data-side", "mini");
    store.set("vone_side", mini ? "full" : "mini");
  });

  // ---- keep the menu where it was: remember its scroll position across page loads, and show the current page ----
  (function () {
    var nav = $(".vx-nav"); if (!nav) return;
    var logo = document.querySelector(".vx-logo");
    var KEY = "vone_nav_scroll_" + (logo && /content/i.test(logo.getAttribute("aria-label") || "") ? "cm" : "emp");
    var saved = null; try { saved = sessionStorage.getItem(KEY); } catch (e) {}
    function centreActive(onlyIfHidden) {
      var on = nav.querySelector(".vx-link.on"); if (!on) return;
      var hidden = on.offsetTop < nav.scrollTop || on.offsetTop + on.offsetHeight > nav.scrollTop + nav.clientHeight;
      if (hidden || !onlyIfHidden) nav.scrollTop = Math.max(0, on.offsetTop - nav.clientHeight / 2 + on.offsetHeight / 2);
    }
    if (saved !== null && saved !== "") nav.scrollTop = parseInt(saved, 10) || 0; else centreActive(false);
    function remember() { try { sessionStorage.setItem(KEY, String(nav.scrollTop)); } catch (e) {} }
    nav.addEventListener("click", function (e) { if (e.target.closest("a")) remember(); });
    window.addEventListener("pagehide", remember);
    $$("[data-nav-toggle]").forEach(function (b) { b.addEventListener("click", function () { setTimeout(function () { if (root.classList.contains("nav-open")) centreActive(true); }, 30); }); });
  })();

  // ---- pop-up menus (profile, notifications) ----
  function closePops(except) { $$("[data-pop]").forEach(function (p) { if (p !== except) p.hidden = true; }); $$("[data-pop-toggle]").forEach(function (b) { b.setAttribute("aria-expanded", "false"); }); }
  $$("[data-pop-toggle]").forEach(function (btn) {
    btn.addEventListener("click", function (e) {
      e.stopPropagation(); var pop = document.getElementById(btn.getAttribute("data-pop-toggle")); if (!pop) return;
      var open = pop.hidden; closePops(pop); pop.hidden = !open; btn.setAttribute("aria-expanded", open ? "true" : "false");
      if (open && pop.id === "vx-bell") loadBell();
    });
  });
  document.addEventListener("click", function (e) { if (!e.target.closest("[data-pop]") ) closePops(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { closePops(); hideSuggest(); var ai = $("#vx-ai"); if (ai) ai.hidden = true; root.classList.remove("nav-open"); } });

  // ---- notifications bell ----
  var X_ICON = '<svg class="vi" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  function setBellCount(n) {                                                      // the number on the bell and the "N new" pill
    $$('[data-pop-toggle$="bell"]').forEach(function (btn) {
      btn.classList.toggle("has-new", n > 0);                                      // the bell swings while something is waiting
      var dot = btn.querySelector(".vx-dot");
      if (n > 0) { if (!dot) { dot = document.createElement("span"); dot.className = "vx-dot"; btn.appendChild(dot); } dot.textContent = n; }
      else if (dot) dot.remove();
    });
    $$(".vx-bellpop .bh").forEach(function (h) {
      var pill = h.querySelector(".pill");
      if (n > 0) { if (!pill) { pill = document.createElement("span"); pill.className = "pill"; h.appendChild(pill); } pill.textContent = n + " new"; }
      else if (pill) pill.remove();
    });
  }
  var BELL_ICON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7.5 2.5 7.5h-17S6 15 6 9z"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>';
  function loadBell() {
    var list = $("#vx-bell-list"); if (!list) return;
    fetch("/notifications/feed/", {credentials: "same-origin", headers: {"X-Requested-With": "XMLHttpRequest"}})
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (typeof d.unread_count === "number") setBellCount(d.unread_count);
        if (!d.items || !d.items.length) { list.innerHTML = '<div class="empty">You are all caught up. No unread notices.</div>'; return; }
        list.innerHTML = d.items.map(function (n) {
          return '<div class="bi-row"><a class="bi" href="' + esc(n.url || "/notifications/") + '"><b>' + esc(n.title) + '</b><small>' + esc(n.kind || "") + " &middot; " + esc(n.event_at || n.published_at) + (n.location ? ' &middot; ' + esc(n.location) : '') + '</small></a>' +
            '<button type="button" class="bi-x" data-dismiss-url="' + esc(n.dismiss_url || ("/notifications/" + encodeURIComponent(n.id) + "/read/")) + '" aria-label="Dismiss this notification" title="Dismiss">' + X_ICON + '</button></div>';
        }).join("");
      }).catch(function () { list.innerHTML = '<div class="empty">Could not load notifications.</div>'; });
  }

  // ---- the X on a bell notification: mark it read and take it out of the list ----
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-dismiss-url]"); if (!b) return;
    e.preventDefault(); e.stopPropagation();
    var row = b.closest(".bi-row, .cm-n-row"), pop = b.closest(".vx-bellpop"); b.disabled = true;
    function send(tok) { return fetch(b.getAttribute("data-dismiss-url"), {method: "POST", credentials: "same-origin", headers: {"X-Requested-With": "XMLHttpRequest", "X-CSRFToken": tok}}); }
    var tok = csrf();
    (tok ? Promise.resolve(tok) : fetch("/csrf/", {credentials: "same-origin"}).then(function (r) { return r.json(); }).then(function (d) { return d.token || ""; }))
      .then(send)
      .then(function (r) { if (!r.ok) throw new Error("http " + r.status); return r.json().catch(function () { return {}; }); })
      .then(function (j) {
        if (row) row.remove();
        if (typeof j.unread === "number") setBellCount(j.unread);
        if ($("#vx-bell-list")) { loadBell(); return; }                              // employee side: refill from the feed
        var bl = pop && pop.querySelector(".bl");
        if (bl && !bl.querySelector(".cm-n-row")) bl.innerHTML = '<div class="empty">You are all caught up. No unread notifications.</div>';
      })
      .catch(function () { b.disabled = false; toast("Could not dismiss that notification. Please try again."); });
  }, true);

  // ---- keep the bell fresh: new items ring the bell, slide in a card and play a soft chime (no reload needed) ----
  var chime = (function () {
    var ctx = null, locked = true;
    function enabled() { try { return localStorage.getItem("vx-sound") !== "off"; } catch (e) { return true; } }
    function make() { try { var AC = window.AudioContext || window.webkitAudioContext; if (AC && !ctx) ctx = new AC(); } catch (e) {} return ctx; }
    function wake() {
      if (!make()) return;
      var done = function () { locked = !(ctx && ctx.state === "running"); };
      if (ctx.state === "suspended") { ctx.resume().then(done, done); } else done();
    }
    ["pointerdown", "mousedown", "click", "keydown", "touchstart", "touchend"].forEach(function (ev) { document.addEventListener(ev, wake, { passive: true, capture: true }); });
    make();
    function tone(freq, start, dur, vol, type) {
      var o = ctx.createOscillator(), g = ctx.createGain(); o.type = type || "sine"; o.frequency.value = freq;
      var t0 = ctx.currentTime + start;
      g.gain.setValueAtTime(0.0001, t0);
      g.gain.exponentialRampToValueAtTime(vol, t0 + 0.015);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
      o.connect(g); g.connect(ctx.destination); o.start(t0); o.stop(t0 + dur + 0.05);
    }
    function ding() {                                                              // a clear, pleasant three-note chime
      tone(784, 0, 0.5, 0.5); tone(988, 0.16, 0.5, 0.45); tone(1319, 0.32, 0.9, 0.45);
      tone(1568, 0.32, 0.6, 0.12, "triangle");
    }
    return {
      enabled: enabled,
      locked: function () { return !ctx || ctx.state !== "running"; },
      toggle: function () { try { localStorage.setItem("vx-sound", enabled() ? "off" : "on"); } catch (e) {} if (enabled()) { wake(); this.play(true); } return enabled(); },
      play: function (force) {
        if (!force && !enabled()) return false;
        if (!make()) return false;
        if (ctx.state === "suspended") { try { ctx.resume(); } catch (e) {} }
        if (ctx.state !== "running") return false;
        try { ding(); return true; } catch (e) { return false; }
      }
    };
  })();
  (function () {
    var isCm = !!$("#cm-bell") && !$("#vx-bell");
    if (!$("#vx-bell") && !$("#cm-bell")) return;
    var last = null, seen = null;
    var SOUND_ON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12"/></svg>';
    var SOUND_OFF = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9v6h4l5 4V5L8 9z"/><path d="M17 9l5 6M22 9l-5 6"/></svg>';
    function showNewCards(items) {
      items = items.filter(function (n) { return !isCm || n.work; });
      var keys = items.map(function (n) { return (n.work ? "w" : "a") + n.id; });
      if (seen === null) { seen = {}; keys.forEach(function (k) { seen[k] = 1; }); return; }   // first look: remember what was already waiting
      var fresh = 0;
      items.forEach(function (n, i) { var k = keys[i]; if (seen[k]) return; seen[k] = 1; fresh++; popCard(n); });
      if (fresh) { var played = chime.play(); if (!played && chime.enabled()) { var st = $("#vx-cards"); if (st && !st.querySelector(".vc-hint")) { var h = document.createElement("button"); h.type = "button"; h.className = "vc-hint"; h.textContent = "Click here once to turn on the notification sound"; h.addEventListener("click", function () { chime.play(true); if (h.parentNode) h.parentNode.removeChild(h); }); st.appendChild(h); setTimeout(function () { if (h.parentNode) h.parentNode.removeChild(h); }, 15000); } } }
    }
    function popCard(n) {
      var stack = $("#vx-cards");
      if (!stack) { stack = document.createElement("div"); stack.id = "vx-cards"; stack.setAttribute("role", "region"); stack.setAttribute("aria-label", "New notifications"); document.body.appendChild(stack); }
      while (stack.children.length >= 3) stack.removeChild(stack.firstChild);
      var c = document.createElement("div"); c.className = "vx-card"; c.setAttribute("role", "status");
      c.innerHTML = '<a class="vc-body" href="' + esc(n.url || "/notifications/") + '"><span class="vc-ico">' + BELL_ICON + '</span><span class="vc-txt"><small>' + esc(n.kind || "New notification") + (n.location ? " &middot; " + esc(n.location) : "") + '</small><b>' + esc(n.title) + '</b>' + (n.summary ? '<em>' + esc(n.summary) + '</em>' : '') + '<span class="vc-go">View now &rarr;</span></span></a>' +
        '<span class="vc-tools"><button type="button" class="vc-snd" aria-label="Turn the notification sound on or off" title="Sound">' + (chime.enabled() ? SOUND_ON : SOUND_OFF) + '</button><button type="button" class="vc-x" aria-label="Close">' + X_ICON + '</button></span><i class="vc-bar"></i>';
      stack.appendChild(c);
      var t = setTimeout(close, 12000);
      function close() { clearTimeout(t); c.classList.add("out"); setTimeout(function () { if (c.parentNode) c.parentNode.removeChild(c); }, 320); }
      c.querySelector(".vc-x").addEventListener("click", close);
      c.querySelector(".vc-snd").addEventListener("click", function () { this.innerHTML = chime.toggle() ? SOUND_ON : SOUND_OFF; });
      c.addEventListener("mouseenter", function () { clearTimeout(t); c.classList.add("hold"); });
    }
    function poll() {
      if (document.hidden) return;
      fetch("/notifications/feed/", {credentials: "same-origin", headers: {"X-Requested-With": "XMLHttpRequest"}})
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d || typeof d.unread_count !== "number") return;
          var n = isCm ? (d.work_count || 0) : d.unread_count;
          setBellCount(n);
          if (last !== null && n > last) { $$('[data-pop-toggle$="bell"]').forEach(function (b) { b.classList.remove("ring"); void b.offsetWidth; b.classList.add("ring"); }); }
          last = n;
          showNewCards(d.items || []);
        }).catch(function () {});
    }
    setTimeout(poll, 1500); setInterval(poll, 30000);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) poll(); });
  })();

  // ---- presence: tell the server this tab is open (powers "Who is online" for the Super Admin) ----
  (function () {
    if (!$("#vx-bell") && !$("#cm-bell")) return;                                   // only for signed-in pages
    var dead = false;
    function ping() {
      if (dead || document.hidden) return;
      var body = new URLSearchParams(); body.set("p", location.pathname);
      fetch("/presence/ping/", {method: "POST", credentials: "same-origin", body: body, headers: {"X-Requested-With": "XMLHttpRequest", "X-CSRFToken": csrf()}})
        .then(function (r) { if (r.status === 401) dead = true; }).catch(function () {});
    }
    setInterval(ping, 60000);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) ping(); });
  })();

  // ---- search with live suggestions ----
  var q = $("#vx-q"), box = $("#vx-suggest"), timer = null, items = [], cursor = -1;
  function hideSuggest() { if (box) { box.hidden = true; items = []; cursor = -1; } }
  function render(data, term) {
    var html = "";
    (data.groups || []).forEach(function (g) {
      html += "<h6>" + esc(g.title) + "</h6>";
      g.items.forEach(function (it) {
        html += '<a href="' + esc(it.url) + '"><span class="ico"><svg class="vi sm" viewBox="0 0 24 24" aria-hidden="true">' + (it.icon || "") + '</svg></span><span><b>' + esc(it.title) + '</b><small>' + esc(it.sub || "") + "</small></span></a>";
      });
    });
    if (!html) html = '<div class="none">No quick matches for &ldquo;' + esc(term) + "&rdquo;. Press Enter to search everything.</div>";
    else html += '<a class="all" href="/search/?q=' + encodeURIComponent(term) + '">See all results for &ldquo;' + esc(term) + "&rdquo;</a>";
    box.innerHTML = html; box.hidden = false; items = $$("a", box); cursor = -1;
  }
  if (q && box) {
    q.addEventListener("input", function () {
      clearTimeout(timer); var term = q.value.trim(); if (term.length < 2) { hideSuggest(); return; }
      timer = setTimeout(function () {
        fetch("/search/suggest/?q=" + encodeURIComponent(term), {credentials: "same-origin"}).then(function (r) { return r.json(); })
          .then(function (d) { if (q.value.trim() === term) render(d, term); }).catch(hideSuggest);
      }, 140);
    });
    q.addEventListener("keydown", function (e) {
      if (!items.length) return;
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        e.preventDefault(); cursor = (cursor + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length;
        items.forEach(function (a, i) { a.classList.toggle("on", i === cursor); });
      } else if (e.key === "Enter" && cursor >= 0) { e.preventDefault(); window.location = items[cursor].href; }
    });
    document.addEventListener("click", function (e) { if (!e.target.closest(".vx-search")) hideSuggest(); });
    document.addEventListener("keydown", function (e) {
      var typing = /^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement || {}).tagName) || (document.activeElement || {}).isContentEditable;
      if (((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") || (e.key === "/" && !typing)) { e.preventDefault(); q.focus(); q.select(); }
    });
  }

  // ---- favourite applications + filter ----
  var FAV = "vone_fav_apps", favs = [];
  try { favs = JSON.parse(store.get(FAV) || "[]"); } catch (e) { favs = []; }
  function paintFavs() { $$("[data-fav]").forEach(function (b) { b.setAttribute("aria-pressed", favs.indexOf(b.getAttribute("data-fav")) > -1 ? "true" : "false"); }); }
  paintFavs();
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-fav]"); if (!b) return;
    e.preventDefault(); e.stopPropagation();
    var name = b.getAttribute("data-fav"), i = favs.indexOf(name);
    if (i > -1) favs.splice(i, 1); else favs.push(name);
    store.set(FAV, JSON.stringify(favs)); paintFavs(); applyAppFilter();
    toast(i > -1 ? "Removed from favourites" : "Added to favourites");
  });
  function applyAppFilter() {
    var grid = $("#app-grid"); if (!grid) return;
    var term = (($("[data-app-filter]") || {}).value || "").trim().toLowerCase();
    var onlyFav = ($("[data-fav-filter]") || {}).getAttribute && $("[data-fav-filter]").getAttribute("aria-pressed") === "true";
    var shown = 0;
    $$(".tile", grid).forEach(function (t) {
      var hay = (t.getAttribute("data-name") || "") + " " + (t.getAttribute("data-category") || "");
      var ok = (!term || hay.indexOf(term) > -1) && (!onlyFav || favs.indexOf(t.querySelector("[data-fav]").getAttribute("data-fav")) > -1);
      t.hidden = !ok; if (ok) shown++;
    });
    var empty = $("#apps-empty"); if (empty) empty.hidden = shown > 0;
    var count = $("[data-app-count]"); if (count) count.textContent = shown + (shown === 1 ? " application" : " applications");
  }
  var af = $("[data-app-filter]"); if (af) af.addEventListener("input", applyAppFilter);
  var ff = $("[data-fav-filter]"); if (ff) ff.addEventListener("click", function () { ff.setAttribute("aria-pressed", ff.getAttribute("aria-pressed") === "true" ? "false" : "true"); applyAppFilter(); });
  // ---- phones: first 4 apps, "More apps" reveals the rest ----
  var moreBtn = $("[data-apps-more]");
  function setApps(open) {
    var g = $("#app-grid"); if (!g) return; g.classList.toggle("expanded", open);
    if (moreBtn) { moreBtn.setAttribute("aria-expanded", open ? "true" : "false"); moreBtn.textContent = open ? "Fewer apps" : "More apps (" + Math.max($$(".tile", g).length - 4, 0) + ")"; }
  }
  if (moreBtn) moreBtn.addEventListener("click", function () { var g = $("#app-grid"); setApps(!g.classList.contains("expanded")); });
  if (af) af.addEventListener("input", function () { if ((af.value || "").trim()) setApps(true); });
  // ---- carousels (Insider, Bank benefits, Videos) ----
  $$("[data-rail-prev],[data-rail-next]").forEach(function (b) {
    b.addEventListener("click", function () {
      var id = b.getAttribute("data-rail-prev") || b.getAttribute("data-rail-next"), r = document.getElementById(id); if (!r) return;
      r.scrollBy({ left: (b.hasAttribute("data-rail-prev") ? -1 : 1) * Math.max(r.clientWidth * 0.85, 240), behavior: "smooth" });
    });
  });
  applyAppFilter();

  // ---- tabs (resources on home, canteen days) ----
  $$("[data-tabs]").forEach(function (wrap) {
    var tabs = $$("[data-tab]", wrap), panels = $$("[data-panel]", wrap);
    function show(name) {
      tabs.forEach(function (t) { var on = t.getAttribute("data-tab") === name; t.classList.toggle("on", on); t.setAttribute("aria-selected", on ? "true" : "false"); t.setAttribute("aria-pressed", on ? "true" : "false"); });
      panels.forEach(function (p) { p.hidden = p.getAttribute("data-panel") !== name; });
    }
    tabs.forEach(function (t) { t.addEventListener("click", function () { show(t.getAttribute("data-tab")); }); });
    var today = wrap.querySelector("[data-tab][data-today]");
    var start = (today && today.getAttribute("data-tab")) || wrap.getAttribute("data-start") || (tabs[0] && tabs[0].getAttribute("data-tab")); if (start) show(start);
  });

  // ---- dismiss a company notice without leaving the page ----
  $$("form[data-dismiss]").forEach(function (form) {
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      fetch(form.action, {method: "POST", credentials: "same-origin", headers: {"X-Requested-With": "XMLHttpRequest", "X-CSRFToken": csrf()}, body: new FormData(form)})
        .then(function (r) { if (!r.ok) throw 0; var n = form.closest(".nrow,.notice"); var card = form.closest(".notice-card"); if (n) n.remove(); if (card && !card.querySelector(".nrow")) card.remove(); })
        .catch(function () { form.submit(); });
    });
  });

  // ---- photo lightbox ----
  $$("[data-full]").forEach(function (g) {
    g.addEventListener("click", function () {
      var box = document.createElement("div"); box.className = "lightbox"; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Photo");
      box.innerHTML = '<button type="button" aria-label="Close">&times;</button><img alt="" src="' + esc(g.getAttribute("data-full")) + '">';
      box.addEventListener("click", function () { box.remove(); }); document.body.appendChild(box);
    });
  });

  // ---- assistant preview panel ----
  var fab = $("#vx-fab"), ai = $("#vx-ai");
  if (fab && ai) fab.addEventListener("click", function () { ai.hidden = !ai.hidden; });
  $$("[data-open-ai]").forEach(function (b) { b.addEventListener("click", function (e) { e.preventDefault(); if (ai) ai.hidden = false; }); });
  document.addEventListener("click", function (e) {      // clicking anywhere else closes the assistant pop-up
    if (!ai || ai.hidden) return;
    if (e.target.closest("#vx-ai") || e.target.closest("[data-open-ai]") || e.target.closest("#vx-fab")) return;
    ai.hidden = true;
  });
  $$("[data-ai-close]").forEach(function (b) { b.addEventListener("click", function () { if (ai) ai.hidden = true; }); });
  // ---- profile photo: choose a file and it uploads straight away ----
  // Check the photo right here: wrong type or over 3 MB is explained straight away and nothing is uploaded.
  function photoProblem(file) {
    if (!file) return "";
    if (!/^image\/(png|jpe?g|webp)$/i.test(file.type || "")) return "Please choose a JPG, PNG or WebP photo.";
    if (file.size > 3 * 1024 * 1024) return "That photo is " + (file.size / 1048576).toFixed(1) + " MB. Please choose one smaller than 3 MB.";
    return "";
  }
  $$('input[type="file"][name="photo"]').forEach(function (f) {
    f.addEventListener("change", function () {
      var msg = photoProblem(f.files && f.files[0]);
      if (msg) { f.value = ""; toast(msg, 5200); return; }
      if (f.hasAttribute("data-autosubmit") && f.files && f.files.length && f.form) f.form.submit();
    });
    if (f.form) f.form.addEventListener("submit", function (e) { var msg = photoProblem(f.files && f.files[0]); if (msg) { e.preventDefault(); toast(msg, 5200); } });
  });
  // ---- grid / list layout toggle (remembered per page type) ----
  $$(".viewtoggle").forEach(function (group) {
    var btns = $$("button[data-view]", group); if (!btns.length) return;
    var target = $(btns[0].getAttribute("data-view-target")), key = "vone_view_" + (btns[0].getAttribute("data-view-key") || "x");
    function apply(mode) {
      if (target) target.classList.toggle("list", mode === "list");
      group.setAttribute("data-mode", mode);
      btns.forEach(function (b) { b.setAttribute("aria-pressed", b.getAttribute("data-view") === mode ? "true" : "false"); });
    }
    apply(store.get(key) === "list" ? "list" : "grid");
    btns.forEach(function (b) { b.addEventListener("click", function () { var m = b.getAttribute("data-view"); apply(m); store.set(key, m); }); });
  });
  // ---- shorter search hints on phones so they never get cut off ----
  if (window.matchMedia && window.matchMedia("(max-width:600px)").matches) {
    $$('input[type="search"]').forEach(function (i) { if (i.id === "vx-q" || i.closest(".banner-form")) i.placeholder = "Search…"; });
  }
  // ---- safe POST helper: if the security token was rejected, fetch a fresh one and try once more ----
  var freshToken = "";
  function post(url) {
    function send(token) {
      return fetch(url, { method: "POST", credentials: "same-origin", headers: { "X-CSRFToken": token, "X-Requested-With": "XMLHttpRequest", "Accept": "application/json" } });
    }
    return send(freshToken || csrf()).then(function (r) {
      if (r.status !== 403) return r;
      return r.clone().json().catch(function () { return {}; }).then(function (j) {
        if (j.error !== "csrf" || j.why === "origin") return r;                       // not a token problem: do not loop
        return fetch("/csrf/", { credentials: "same-origin", headers: { "Accept": "application/json" } })
          .then(function (t) { return t.ok ? t.json() : {}; })
          .then(function (t) { if (!t.token) return r; freshToken = t.token; return send(t.token); });
      });
    });
  }
  function failText(e) {
    var s = e && e.status, why = e && e.why;
    if (s === 403 && why === "origin") return "This web address is not approved for saving changes. Open the portal from your usual company link and try again.";
    if (s === 403 && why === "token") return "Your page was open for a long time. Reload the page and try again.";
    if (s === 401 || (e && e.redirected)) return "Your session expired. Reload the page and sign in again.";
    if (s === 403) return "You do not have permission to do that.";
    if (s === 404) return "This item is no longer available.";
    if (s >= 500) return "Server error. Ask IT to run the latest database update (migrate).";
    return "Could not save. Check your connection and try again.";
  }
  function httpError(r) {
    return r.clone().json().catch(function () { return {}; }).then(function (j) { var e = new Error("http"); e.status = r.status; e.why = j.why; e.redirected = r.redirected; throw e; });
  }
  // ---- bookmarks ----
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("button[data-bookmark]"); if (!btn) return; e.preventDefault();
    post("/bookmarks/toggle/" + btn.getAttribute("data-bookmark") + "/")
      .then(function (r) { if (!r.ok || r.redirected) return httpError(r); return r.json(); })
      .then(function (d) {
        btn.setAttribute("aria-pressed", d.bookmarked ? "true" : "false"); toast(d.bookmarked ? "Bookmarked" : "Bookmark removed");
        var grid = document.getElementById("bm-grid");
        if (grid && !d.bookmarked) { var card = btn.closest(".mcard"); if (card) card.remove(); }
      }).catch(function (err) { toast(failText(err)); });
  });
  // ---- like / unlike animation (birthdays and Rewards & Recognition) ----
  function likeFx(btn, liked) {
    if (liked) {
      btn.classList.remove("unpop"); btn.classList.remove("pop"); void btn.offsetWidth; btn.classList.add("pop");
      var cols = ["#e0262f", "#f2a33a", "#ff6b81", "#ffd166", "#ff8fa3", "#c8202c"];
      for (var i = 0; i < 8; i++) {
        var sp = document.createElement("i"); sp.className = "spark";
        var ang = (Math.PI * 2 * i) / 8, dist = 22 + (i % 2) * 8;
        sp.style.setProperty("--dx", Math.round(Math.cos(ang) * dist) + "px");
        sp.style.setProperty("--dy", Math.round(Math.sin(ang) * dist) + "px");
        sp.style.setProperty("--sc", cols[i % cols.length]);
        btn.appendChild(sp);
        (function (x) { setTimeout(function () { if (x.parentNode) x.parentNode.removeChild(x); }, 700); })(sp);
      }
    } else {
      btn.classList.remove("pop"); btn.classList.remove("unpop"); void btn.offsetWidth; btn.classList.add("unpop");
      setTimeout(function () { btn.classList.remove("unpop"); }, 800);
      for (var j = 0; j < 5; j++) {
        var dp = document.createElement("i"); dp.className = "drop";
        dp.style.setProperty("--dx", (j - 2) * 9 + "px"); dp.style.animationDelay = (j * 40) + "ms";
        btn.appendChild(dp);
        (function (x) { setTimeout(function () { if (x.parentNode) x.parentNode.removeChild(x); }, 900); })(dp);
      }
    }
  }
  // ---- birthday likes ----
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("button[data-like]"); if (!btn) return; e.preventDefault();
    post("/birthdays/" + btn.getAttribute("data-like") + "/like/")
      .then(function (r) { if (!r.ok) return httpError(r); return r.json(); })
      .then(function (d) {
        if (!d.ok) { toast(d.error || "Could not update the like. Please try again."); return; }
        btn.setAttribute("aria-pressed", d.liked ? "true" : "false");
        var n = btn.querySelector(".n"); if (n) n.textContent = d.count;
        likeFx(btn, d.liked);
      }).catch(function (err) { toast(failText(err)); });
  });
  // ---- recognition likes ----
  document.addEventListener("click", function (e) {
    var btn = e.target.closest("button[data-award-like]"); if (!btn) return; e.preventDefault();
    post("/recognition/" + btn.getAttribute("data-award-like") + "/like/")
      .then(function (r) { if (!r.ok) return httpError(r); return r.json(); })
      .then(function (d) {
        if (!d.ok) { toast(d.error || "Could not update the like. Please try again."); return; }
        btn.setAttribute("aria-pressed", d.liked ? "true" : "false");
        var n = btn.querySelector(".n"); if (n) n.textContent = d.count;
        likeFx(btn, d.liked);
      }).catch(function (err) { toast(failText(err)); });
  });
  // ---- back to top ----
  var top = $("#vx-totop");
  if (top) {
    var onScroll = function () { top.hidden = (window.pageYOffset || document.documentElement.scrollTop) < 400; };
    window.addEventListener("scroll", onScroll, { passive: true }); onScroll();
    top.addEventListener("click", function () { window.scrollTo({ top: 0, behavior: "smooth" }); });
  }
  $$("[data-prompt]").forEach(function (b) { b.addEventListener("click", function () { toast("Vishakha AI is not connected yet. It is coming soon."); }); });
})();

;(function(){try{var on=document.querySelector('.vx-nav .vx-link.on'),nav=document.querySelector('.vx-nav');if(on&&nav){var b=on.offsetTop+on.offsetHeight-nav.clientHeight+12;if(b>nav.scrollTop)nav.scrollTop=b;}}catch(e){}})();

// ---- voice search (P1-38): speak, the words go into the search box and the search runs ----
;(function () {
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  var hi = (document.documentElement.lang || "").slice(0, 2) === "hi";
  var T = hi ? {label: "आवाज़ से खोजें", stop: "सुनना बंद करें", listen: "सुन रहे हैं… बोलिए", none: "कुछ सुनाई नहीं दिया। फिर कोशिश करें।",
                denied: "माइक्रोफ़ोन की अनुमति दें (ब्राउज़र के एड्रेस बार में ताले का चिह्न)।", net: "आवाज़ खोज के लिए इंटरनेट चाहिए।", fail: "आवाज़ खोज अभी नहीं चल सकी।", insecure: "आवाज़ खोज केवल सुरक्षित (https) पेज पर चलती है।"}
         : {label: "Search by voice", stop: "Stop listening", listen: "Listening… speak now", none: "I did not hear anything. Please try again.",
            denied: "Please allow the microphone (the lock icon in the address bar).", net: "Voice search needs an internet connection.", fail: "Voice search could not start.", insecure: "Voice search only works on a secure (https) page."};
  function say(text, ms) {
    var t = document.createElement("div"); t.className = "toast"; t.setAttribute("role", "status"); t.textContent = text;
    document.body.appendChild(t); setTimeout(function () { t.remove(); }, ms || 2600);
  }
  if (!SR) return;                                        // Browsers without it (Firefox) simply do not show the button
  var ICON = '<svg class="vi" viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/></svg>';
  var active = null;
  function attach(form) {
    var input = form.querySelector('input[type="search"], input[name="q"]');
    if (!input || form.querySelector(".vx-mic")) return;
    var btn = document.createElement("button"); btn.type = "button"; btn.className = "vx-mic"; btn.innerHTML = ICON;
    btn.setAttribute("aria-label", T.label); btn.title = T.label; btn.setAttribute("aria-pressed", "false");
    var kbd = form.querySelector(".vx-kbd"); if (kbd) form.insertBefore(btn, kbd); else input.insertAdjacentElement("afterend", btn);
    btn.addEventListener("click", function () {
      if (active) { active.stop(); return; }
      if (!window.isSecureContext) { say(T.insecure, 4000); return; }
      var rec = new SR(), got = "", quiet = null, cap = null, failed = false;
      rec.lang = hi ? "hi-IN" : "en-IN"; rec.interimResults = true; rec.maxAlternatives = 1; rec.continuous = false;
      rec.onstart = function () { active = rec; cap = setTimeout(function () { rec.stop(); }, 15000); btn.classList.add("on"); btn.setAttribute("aria-pressed", "true"); btn.setAttribute("aria-label", T.stop); say(T.listen, 3000); };
      function heard(e) {
        // Phones (Android Chrome) repeat the whole sentence in every result; computers send one new piece each. Handle both.
        var parts = [], i;
        for (i = 0; i < e.results.length; i++) parts.push((e.results[i][0].transcript || "").trim());
        var last = parts[parts.length - 1] || "", first = parts[0] || "";
        if (parts.length > 1 && last.toLowerCase().indexOf(first.toLowerCase()) === 0) return last;
        return parts.join(" ").replace(/\s+/g, " ").trim();
      }
      rec.onresult = function (e) {
        got = heard(e); input.value = got.slice(0, 120);
        clearTimeout(quiet);
        var last = e.results[e.results.length - 1];
        if (last && last.isFinal) { try { rec.stop(); } catch (x) {} return; }   // the browser decided they finished
        quiet = setTimeout(function () { try { rec.stop(); } catch (x) {} }, 1300); // otherwise stop after a short silence
      };
      rec.onspeechend = function () { try { rec.stop(); } catch (x) {} };
      rec.onerror = function (e) {
        clearTimeout(quiet); failed = true;
        var m = e.error === "not-allowed" || e.error === "service-not-allowed" ? T.denied : e.error === "no-speech" || e.error === "aborted" ? (e.error === "aborted" ? "" : T.none) : e.error === "network" ? T.net : T.fail;
        if (m) say(m, 4000);
      };
      rec.onend = function () {
        clearTimeout(quiet); clearTimeout(cap); active = null; btn.classList.remove("on"); btn.setAttribute("aria-pressed", "false"); btn.setAttribute("aria-label", T.label);
        var text = (got || "").trim();
        if (!text) { if (!failed) say(T.none, 3500); return; }
        // Go straight to the results page: more reliable on phones than submitting the form.
        input.value = text.slice(0, 120);
        var params = new URLSearchParams(new FormData(form)), act = form.getAttribute("action") || "/search/";
        var url = act.split("?")[0] + "?" + params.toString();
        window.location.assign(url);
      };
      try { rec.start(); } catch (err) { say(T.fail, 3000); }
    });
  }
  document.querySelectorAll("#vx-q, .banner-form input[name=q]").forEach(function (i) { var f = i.closest("form"); if (f) attach(f); });
})();

// ---- count the first play of an uploaded video (P1-45) ----
;(function () {
  document.addEventListener("play", function (e) {
    var v = e.target; if (!v || v.tagName !== "VIDEO" || !v.hasAttribute("data-track") || v.__counted) return;
    v.__counted = true;
    fetch("/csrf/", {credentials: "same-origin"}).then(function (r) { return r.json(); }).then(function (d) {
      return fetch("/open/" + v.getAttribute("data-track") + "/", {method: "POST", credentials: "same-origin", headers: {"X-CSRFToken": d.token || d.csrfToken || ""}});
    }).catch(function () {});
  }, true);
})();
