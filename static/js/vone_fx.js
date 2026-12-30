/* Vishakha One - festival effects. The Super Admin picks the festival, the effect and the dates in the Content Manager; this file only draws it.
   Quiet by design: one canvas that never blocks clicks, paused in hidden tabs, off for people who asked their device for reduced motion,
   and every person can switch it off on their own device (button, bottom-left). Add ?fx=snow (golden, holi, kites, tricolour,
   confetti, fireworks) to any address to preview. */
(function () {
  "use strict";
  var me = document.currentScript || document.querySelector("script[src*='vone_fx.js']");
  var qs = (location.search.match(/[?&]fx=([a-z]+)/) || [])[1];
  var effect = qs || (me && me.getAttribute("data-effect")) || "";
  if (effect === "diyas") effect = "diwali";
  var density = parseInt((me && me.getAttribute("data-density")) || "2", 10); if (isNaN(density)) density = 2;
  var CNT = parseInt((qs && (location.search.match(/[?&]n=(\d+)/) || [])[1]) || (me && me.getAttribute("data-count")) || "0", 10) || 0;
  var POS = (qs && (location.search.match(/[?&]pos=([a-z]+)/) || [])[1]) || (me && me.getAttribute("data-position")) || "auto";
  var NAMES = { snow: 1, golden: 1, diwali: 1, holi: 1, kites: 1, tricolour: 1, confetti: 1, fireworks: 1, marigold: 1, bokeh: 1, rakhi: 1, navratri: 1, crescent: 1 };
  if (!NAMES[effect]) return;
  if (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  var KEY = "vone_fx", off = false; try { off = localStorage.getItem(KEY) === "off" && !qs; } catch (e) {}
  var cv, cx, W, H, raf = 0, running = false, btn, T = 0, S = {};
  var LIGHT = true;
  function theme() { LIGHT = document.documentElement.getAttribute("data-theme") !== "dark"; }
  var mult = [0.3, 0.6, 1, 1.5, 2.4][Math.max(0, Math.min(4, density))], R = Math.random;
  function base() { return window.innerWidth <= 900 ? 88 : 0; }
  function rnd(a, b) { return a + R() * (b - a); }
  function nudge(o, r0, k) {                                   // move an object gently away from the cursor
    if (S.mx == null || T - S.mt > 70) return; var dx = o.x - S.mx, dy = o.y - S.my, d2 = dx * dx + dy * dy, r = r0 || 110;
    if (d2 < r * r && d2 > 1) { var d = Math.sqrt(d2), f = (1 - d / r) * (k || 3.4); o.x += dx / d * f; o.y += dy / d * f; }
  }
  function pick(a) { return a[Math.floor(R() * a.length)]; }

  /* ---------------- snow: settles on the floor and on top of cards; the cursor brushes it off and it falls again ---------------- */
  var SEL = ".hero,.stat,.tile,.card,.panel,.mcard,.cm-card,.rail-item,.person,.dish,.notice,.ticker";
  var snow = {
    COL: 4,
    init: function () {
      S.f = S.f || []; S.k = S.k || []; S.dirty = true;
      var nc = Math.max(2, Math.round((W < 700 ? 5 : 9) * mult)); S.cr = S.cr || [];
      while (S.cr.length < nc) S.cr.push(this.crystal(true)); S.cr.length = nc; this.giftPile();
      var n = CNT || Math.round(Math.max(36, Math.min(110, W / 13)) * mult * (play.on ? 1.6 : 1)); while (S.f.length < n) S.f.push(this.make(true)); S.f.length = n;
      var cols = Math.ceil(W / this.COL) + 2, old = S.floor || []; S.floor = new Float32Array(cols); S.bare = new Float64Array(cols); for (var i = 0; i < Math.min(cols, old.length); i++) S.floor[i] = old[i];
    },
    crystal: function (any) { return { x: R() * (W || 1200), y: any ? R() * (H || 800) : -14, r: rnd(5, 9), vy: rnd(.3, .65), s: R() * 6.28, a: R() * 6.28, va: rnd(-.012, .012), w: rnd(.3, .7) }; },
    giftPile: function () {                                      // a few wrapped gifts that sit still in one corner (set with "Where")
      var n = CNT || Math.max(2, Math.round(4 * mult)), pos = POS === "auto" || POS === "everywhere" || POS === "top" || POS === "low" ? "right" : POS, small = W < 700, r0 = small ? 9 : 12;
      var sd = document.querySelector(".vx-side"), sw = sd && W > 900 ? sd.getBoundingClientRect().right : 0;
      var anchors = pos === "both" ? [sw + 46, W - (small ? 64 : 290)] : pos === "left" ? [sw + 46] : pos === "centre" ? [(W + sw) / 2] : [W - (small ? 64 : 290)];
      var per = Math.ceil(n / anchors.length), ground = H - base() - 2, all = [], ai, k, row, cols, i, idx = 0, seed = 7;
      for (ai = 0; ai < anchors.length; ai++) {
        var left = Math.min(per, n - idx), rows = [], c = Math.min(3, Math.ceil(left / 2) + (left > 2 ? 1 : 0)); if (left <= 2) c = left;
        while (left > 0) { var take = Math.min(c, left); rows.push(take); left -= take; c = Math.max(1, c - 1); }
        for (row = 0; row < rows.length; row++) for (k = 0; k < rows[row]; k++) {
          seed = (seed * 9301 + 49297) % 233280; var rr = r0 * (.9 + seed / 233280 * .3), w = rr * 2.1;
          all.push({ x: anchors[ai] + (k - (rows[row] - 1) / 2) * w, y: ground - rr * .85 - row * rr * 1.7, r: rr, a: ((seed % 100) / 100 - .5) * .16, col: [["#d94452", "#f6d365"], ["#2f9e63", "#f4f1ea"], ["#3b7fc4", "#f6d365"], ["#8e5bd0", "#f4f1ea"], ["#f08a24", "#f4f1ea"]][idx % 5] }); idx++;
        }
      }
      S.gifts = all;
    },
    gift: function (any) { return { x: R() * (W || 1200), y: any ? R() * (H || 800) : -24, r: rnd(8, 12), vy: rnd(.3, .55), s: R() * 6.28, a: rnd(-.4, .4), va: rnd(-.006, .006), w: rnd(.3, .6), col: pick([["#d94452", "#f6d365"], ["#2f9e63", "#f4f1ea"], ["#3b7fc4", "#f6d365"], ["#8e5bd0", "#f4f1ea"], ["#f08a24", "#f4f1ea"]]) }; },
    drawCrystal: function (o) {
      cx.save(); cx.translate(o.x, o.y); cx.rotate(o.a); cx.strokeStyle = LIGHT ? "rgba(96,140,200,.95)" : "rgba(236,245,255,.95)"; cx.lineWidth = 1.1; cx.lineCap = "round"; cx.beginPath();
      for (var k = 0; k < 6; k++) { cx.save(); cx.rotate(k * Math.PI / 3); cx.moveTo(0, 0); cx.lineTo(0, -o.r); cx.moveTo(0, -o.r * .55); cx.lineTo(o.r * .28, -o.r * .8); cx.moveTo(0, -o.r * .55); cx.lineTo(-o.r * .28, -o.r * .8); cx.restore(); }
      cx.stroke(); cx.restore();
    },
    drawGift: function (o) {
      var r = o.r, w = r * 2, h = r * 1.7; cx.save(); cx.translate(o.x, o.y); cx.rotate(o.a);
      cx.shadowColor = "rgba(0,0,0,.25)"; cx.shadowBlur = 4; cx.fillStyle = o.col[0]; cx.beginPath(); cx.roundRect(-r, -h / 2, w, h, 2); cx.fill(); cx.shadowBlur = 0;
      cx.fillStyle = "rgba(255,255,255,.16)"; cx.fillRect(-r, -h / 2, w, h * .28);
      cx.fillStyle = o.col[1]; cx.fillRect(-r * .13, -h / 2, r * .26, h); cx.fillRect(-r, -r * .1, w, r * .26);
      cx.strokeStyle = o.col[1]; cx.lineWidth = 1.4; cx.beginPath(); cx.ellipse(-r * .32, -h / 2 - r * .18, r * .3, r * .2, -.5, 0, 6.28); cx.ellipse(r * .32, -h / 2 - r * .18, r * .3, r * .2, .5, 0, 6.28); cx.stroke();
      cx.restore();
    },
    make: function (any) { return { x: R() * (W || 1200), y: any ? R() * (H || 800) : -10, r: 1.1 + R() * 2.2, v: 0.5 + R() * 1.0, s: R() * 6.28, w: 0.3 + R() * 0.7 }; },
    scan: function () {
      var L = [{ l: 0, r: W, top: H - base(), p: S.floor, max: 34 + Math.min(34, T / 600), floor: true }], els = document.querySelectorAll(SEL), i;
      for (i = 0; i < els.length; i++) {
        var el = els[i], b = el.getBoundingClientRect();
        if (b.width < 90 || b.height < 30 || b.bottom < 0 || b.top > H || b.top < 60 || b.left < -2 || b.right > W + 2) continue;
        if (!el.offsetParent) continue;
        var hit = document.elementFromPoint(Math.min(W - 2, Math.max(2, b.left + b.width / 2)), Math.min(H - 2, b.top + 4)); if (!hit || !el.contains(hit)) continue;   // something (menu, dialog, drawer) covers it
        var n = Math.ceil(b.width / this.COL) + 1, p = el._fxp, pb = el._fxb; if (!p || p.length !== n) { p = el._fxp = new Float32Array(n); pb = el._fxb = new Float64Array(n); }
        var rad = Math.min(b.width / 2, 44, parseFloat(getComputedStyle(el).borderTopLeftRadius) || 0);
        L.push({ l: b.left, r: b.right, top: b.top, p: p, bare: pb, max: 9, el: el, rad: rad });
      }
      S.L = L;
    },
    edge: function (ld, x) {                                   // how far the card's rounded corner drops below its top edge at x
      var rad = ld.rad || 0; if (!rad) return 0; var dx = Math.min(x - ld.l, ld.r - x); if (dx >= rad) return 0; if (dx < 0) dx = 0;
      return rad - Math.sqrt(Math.max(0, rad * rad - (rad - dx) * (rad - dx)));
    },
    land: function (ld, x, r) {
      var p = ld.p, c = Math.floor((x - ld.l) / this.COL), sp = Math.max(1, Math.round(r)), add = r * (ld.floor ? .5 * (1 + Math.min(1.4, T / 14000)) : 1.4), i, k;
      var bz = ld.floor ? S.bare : ld.bare; if (bz && bz[c] > T) return;
      for (i = -sp; i <= sp; i++) { k = c + i; if (k < 0 || k >= p.length) continue; if (p[k] < ld.max) p[k] = Math.min(ld.max, p[k] + add * (1 - Math.abs(i) / (sp + 1))); }
      for (var j = Math.max(1, c - sp - 2); j < Math.min(p.length - 1, c + sp + 3); j++) {
        if (p[j] - p[j - 1] > 1.6) { p[j] -= .25; p[j - 1] += .25; } if (p[j] - p[j + 1] > 1.6) { p[j] -= .25; p[j + 1] += .25; }
      }
    },
    brush: function () {
      if (play.on || S.mx == null || T - S.mt > 3) return;
      for (var a = 0; a < S.L.length; a++) {
        var ld = S.L[a]; if (ld.floor) continue; if (S.my < ld.top - 40 || S.my > ld.top + 14 || S.mx < ld.l - 40 || S.mx > ld.r + 40) continue;
        var c0 = Math.floor((S.mx - 46 - ld.l) / this.COL), c1 = Math.ceil((S.mx + 46 - ld.l) / this.COL);
        for (var k = Math.max(0, c0); k <= Math.min(ld.p.length - 1, c1); k++) {
          if (ld.p[k] > .6 && S.k.length < 260) {
            S.k.push({ x: ld.l + k * this.COL, y: ld.top - ld.p[k], r: rnd(1, 2.2), vx: S.mvx * .25 + rnd(-1.6, 1.6), vy: -rnd(.6, 2.4), s: R() * 6.28, w: .4, v: rnd(.6, 1.2), kick: 1 });
            ld.p[k] *= .35; if (ld.bare) ld.bare[k] = T + 4200;
          }
        }
      }
    },
    step: function (o, falling) {
      if (o.kick) { o.x += o.vx; o.y += o.vy; o.vx *= .97; o.vy += .1; if (o.vy > o.v) { o.kick = 0; } } else { o.y += o.v * (.6 + o.r / 3); o.s += .02; o.x += Math.sin(o.s) * o.w; }
    },
    test: function (o, prevY) {
      for (var a = 0; a < S.L.length; a++) {
        var ld = S.L[a]; if (o.x < ld.l || o.x > ld.r) continue;
        var c = Math.floor((o.x - ld.l) / this.COL), surf = ld.top + this.edge(ld, o.x) - (ld.p[c] || 0);
        if (o.y + o.r >= surf && prevY + o.r <= surf + 2) { if (ld.p[c] < ld.max) this.land(ld, o.x, o.r); return true; }
        if (ld.floor && o.y + o.r >= surf) { this.land(ld, o.x, o.r); return true; }
      }
      return false;
    },
    draw: function () {
      if (S.dirty || T % 20 === 0) { this.scan(); S.dirty = false; }
      this.brush();
      var i, o, py;
      cx.fillStyle = "rgba(255,255,255,.95)"; cx.strokeStyle = "rgba(140,170,215,.75)"; cx.lineWidth = .7;
      for (i = 0; i < S.f.length; i++) {
        o = S.f[i]; py = o.y; this.step(o); nudge(o, 70, 2.4);
        if (this.test(o, py)) { S.f[i] = this.make(false); continue; }
        if (o.x < -5) o.x = W + 5; else if (o.x > W + 5) o.x = -5;
        cx.beginPath(); cx.arc(o.x, o.y, o.r, 0, 6.2832); cx.fill(); cx.stroke();
      }
      for (i = 0; i < S.cr.length; i++) { o = S.cr[i]; o.y += o.vy; o.s += .016; o.x += Math.sin(o.s) * o.w; o.a += o.va; nudge(o, 90, 2.6); if (o.y > H + 14) { S.cr[i] = this.crystal(false); continue; } this.drawCrystal(o); }
      var keep = [];
      for (i = 0; i < S.k.length; i++) {
        o = S.k[i]; py = o.y; this.step(o); if (o.y > H + 10) continue;
        if (!o.kick && this.test(o, py)) continue;
        cx.beginPath(); cx.arc(o.x, o.y, o.r, 0, 6.2832); cx.fill(); cx.stroke(); keep.push(o);
      }
      S.k = keep;
      for (var a = 0; a < S.L.length; a++) this.pile(S.L[a]);
      for (i = 0; i < (S.gifts || []).length; i++) this.drawGift(S.gifts[i]);
      play.draw();
    },
    pile: function (ld) {
      if (ld.floor && base()) return;                          // phones: no white snow line above the bottom menu
      var p = ld.p, any = false, k; for (k = 0; k < p.length; k++) if (p[k] > .35) { any = true; break; } if (!any) return;
      var xs = [], ys = [], bs = [], x, e, h;
      for (k = 0; k < p.length; k++) {
        x = Math.min(ld.l + k * this.COL, ld.r); e = ld.floor ? 0 : this.edge(ld, x);
        h = p[k] * (ld.floor ? 1 : Math.min(1, (Math.min(x - ld.l, ld.r - x) + 4) / 14));
        xs.push(x); ys.push(ld.top + e - h); bs.push(ld.floor ? (base() ? ld.top + 3 : H) : ld.top + e + .8);
      }
      cx.beginPath(); cx.moveTo(xs[0], bs[0]); for (k = 0; k < xs.length; k++) cx.lineTo(xs[k], ys[k]); cx.lineTo(xs[xs.length - 1], bs[bs.length - 1]);
      for (k = xs.length - 1; k >= 0; k--) cx.lineTo(xs[k], bs[k]); cx.closePath();
      var g = cx.createLinearGradient(0, ld.top - ld.max, 0, ld.top + 3); g.addColorStop(0, "#ffffff"); g.addColorStop(1, "#e3ebf7");
      cx.shadowColor = "rgba(60,90,140,.5)"; cx.shadowBlur = 4; cx.shadowOffsetY = 1; cx.fillStyle = g; cx.fill(); cx.shadowBlur = 0; cx.shadowOffsetY = 0;
      cx.strokeStyle = LIGHT ? "rgba(110,140,190,.9)" : "rgba(150,175,210,.65)"; cx.lineWidth = 1; cx.beginPath();
      for (k = 0; k < xs.length; k++) { var vis = (bs[k] - ys[k]) > 1.4; if (vis && k && (bs[k - 1] - ys[k - 1]) > 1.4) cx.lineTo(xs[k], ys[k]); else cx.moveTo(xs[k], ys[k]); }
      cx.stroke();
    }
  };


  /* ---------------- snow balls: move the cursor along the snow on the ground and a ball forms; click it to pick it up, let go to throw.
                        Stack two or three for a snowman; a fourth, or a hard throw, knocks it down. ---------------- */
  var play = { on: false, balls: [], held: null, forming: null, trail: [], px: 0, py: 0, acc: 0, swallow: 0 };
  function groundY() { return H - base(); }
  function maxBall() { return W < 700 ? 30 : 44; }
  play.eat = function (x, amount) {
    var p = S.floor; if (!p) return; var c = Math.floor(x / 4);
    for (var k = Math.max(0, c - 6); k <= Math.min(p.length - 1, c + 6); k++) { p[k] = Math.max(0, p[k] - amount); if (p[k] < 1.5 && S.bare) S.bare[k] = T + 4200; }
  };
  play.snowAt = function (x) { var p = S.floor; if (!p) return 0; var c = Math.floor(x / 4), m = 0; for (var k = Math.max(0, c - 5); k <= Math.min(p.length - 1, c + 5); k++) m = Math.max(m, p[k]); return m; };
  play.puff = function (b, n) {
    for (var i = 0; i < n && S.k.length < 300; i++) S.k.push({ x: b.x + rnd(-b.r, b.r), y: b.y + rnd(-b.r, b.r), r: rnd(1.1, 2.4), vx: rnd(-2.6, 2.6), vy: -rnd(.4, 3), s: R() * 6.28, w: .4, v: rnd(.6, 1.2), kick: 1 });
  };
  play.hit = function (x, y, pad) {
    for (var i = play.balls.length - 1; i >= 0; i--) { var b = play.balls[i]; if (!b.dying && (b.x - x) * (b.x - x) + (b.y - y) * (b.y - y) <= (b.r + pad) * (b.r + pad)) return b; }
    return null;
  };
  play.make = function (x) { var lump = [], q; for (q = 0; q < 9; q++) lump.push(.93 + R() * .12); var b = { x: x, y: groundY() - 8, r: 8, vx: 0, vy: 0, ang: 0, idle: 0, dying: 0, lump: lump, sq: 0 }; play.balls.push(b); if (play.balls.length > 7) play.balls.shift(); return b; };
  play.release = function (b, tr) {
    var now = performance.now(), lifted = b.y < groundY() - b.r - 6; tr = tr.filter(function (q) { return now - q.t < 120; });
    if (tr.length >= 2) { var a = tr[0], z = tr[tr.length - 1], dt = Math.max(16, z.t - a.t); b.vx = Math.max(-26, Math.min(26, (z.x - a.x) / dt * 16)); b.vy = Math.max(-26, Math.min(26, (z.y - a.y) / dt * 16)); if (!lifted) { b.vx *= .35; b.vy = 0; } }
    b.thrown = (Math.abs(b.vx) + Math.abs(b.vy)) > 9 ? 40 : 0;
  };
  play.onDown = function (e) {
    if (effect !== "snow" || !running) return; var x = e.clientX, y = e.clientY, hit = play.hit(x, y, 12);
    if (!hit && !base() && e.pointerType === "touch" && y >= groundY() - 46 && play.snowAt(x) > 2) hit = play.make(x);
    if (!hit) return;
    e.preventDefault(); e.stopImmediatePropagation(); play.swallow = performance.now() + 700;
    play.held = hit; play.forming = null; hit.vx = hit.vy = 0; hit.idle = 0; play.px = x; play.py = y; play.trail = [{ x: x, y: y, t: performance.now() }]; document.body.style.cursor = "grabbing";
  };
  play.onMove = function (e) {
    if (effect !== "snow" || !running) return; var x = e.clientX, y = e.clientY, t = performance.now();
    if (play.held) { play.px = x; play.py = y; play.trail.push({ x: x, y: y, t: t }); while (play.trail.length > 2 && t - play.trail[0].t > 110) play.trail.shift(); return; }
    document.body.style.cursor = play.hit(x, y, 6) ? "grab" : (document.body.style.cursor === "grab" ? "" : document.body.style.cursor);
    if (e.pointerType === "touch") return;
    var g = groundY(), inStrip = y >= g - 80 && y <= g + 6;
    if (!inStrip) { play.forming = null; play.acc = 0; return; }
    var fb = play.forming;
    if (!fb) { play.acc += Math.abs(e.movementX || 0); if (play.acc > 70 && play.snowAt(x) > 2 && !play.hit(x, g - 20, 30)) { play.forming = play.make(x); play.forming.lastMove = T; play.acc = 0; } }
    else { fb.target = x; fb.lastMove = T; }
  };
  play.onUp = function () {
    var b = play.held; if (!b) return; play.held = null; document.body.style.cursor = ""; play.release(b, play.trail);
  };
  play.collapse = function (list) { list.forEach(function (b) { if (b.dying) return; b.dying = 1; b.vx = rnd(-5, 5); b.vy = -rnd(3, 7); play.puff(b, 12); }); };
  play.step = function () {
    var i, j, b, gY = groundY(), B = play.balls, mr = maxBall();
    for (i = 0; i < B.length; i++) {
      b = B[i];
      if (b.dying) { b.vy += .34; b.x += b.vx; b.y += b.vy; b.vx *= .985; b.r *= .968; b.ang += b.vx * .05; b.dying++; if (b.dying % 3 === 0) play.puff(b, 1); if (b.y + b.r > gY) { b.y = gY - b.r; b.vy *= -.3; } if (b.r < 3) { B.splice(i, 1); i--; } continue; }
      if (b === play.held) {
        var rolling = play.py >= gY - b.r - 16, nx = Math.max(b.r, Math.min(W - b.r, play.px)), d = Math.abs(nx - b.x);
        if (rolling) { if (d > .4 && b.r < mr) { b.r = Math.min(mr, b.r + d * .05); play.eat(nx, d * .06); } b.ang += (nx - b.x) / b.r; b.x = nx; b.y = gY - b.r; }
        else { var ty = Math.min(play.py, gY - b.r); b.vx = (nx - b.x) * .32; b.vy = (ty - b.y) * .32; b.x += b.vx; b.y += b.vy; b.sq *= .8; continue; }
        b.vx = b.vy = 0; continue;
      }
      if (b === play.forming) {
        if (T - (b.lastMove || 0) > 40) { play.forming = null; }
        else { var tx = Math.max(b.r, Math.min(W - b.r, b.target == null ? b.x : b.target)), dd = tx - b.x; b.x += dd * .35; if (Math.abs(dd) > .3 && b.r < mr) { b.r = Math.min(mr, b.r + Math.abs(dd) * .06); play.eat(b.x, Math.abs(dd) * .05); } b.ang += dd / b.r; b.y = gY - b.r; b.vx = 0; b.vy = 0; continue; }
      }
      b.vy += .34; b.x += b.vx; b.y += b.vy; b.pv = b.spd || 0; b.spd = Math.sqrt(b.vx * b.vx + b.vy * b.vy); b.ang += b.vx / b.r; if (b.thrown) b.thrown--;
      b.vx *= .999; b.vy *= .999; b.sq *= .86;
      if (b.y + b.r > gY) { var hard = b.vy; b.y = gY - b.r; if (hard > 2) b.sq = Math.min(.22, hard * .016); if (hard > 15) { play.puff(b, 14); B.splice(i, 1); i--; continue; } b.vy = hard > 2.5 ? -hard * .22 : 0; b.vx *= .94; }
      if (b.x - b.r < 0) { b.x = b.r; if (Math.abs(b.vx) > 11) { play.puff(b, 16); B.splice(i, 1); i--; continue; } b.vx = -b.vx * .4; }
      if (b.x + b.r > W) { b.x = W - b.r; if (Math.abs(b.vx) > 11) { play.puff(b, 16); B.splice(i, 1); i--; continue; } b.vx = -b.vx * .4; }
      if (b.y - b.r < 0) { b.y = b.r; b.vy = Math.abs(b.vy) * .3; }
      b.idle = 0;
    }
    for (var pass = 0; pass < 3; pass++) for (i = 0; i < B.length; i++) for (j = i + 1; j < B.length; j++) {
      var a = B[i], c = B[j]; if (a === play.held || c === play.held || a.dying || c.dying) continue;
      var dx = c.x - a.x, dy = c.y - a.y, dist = Math.sqrt(dx * dx + dy * dy) || .01, min = a.r + c.r; if (dist >= min) continue;
      var nxn = dx / dist, nyn = dy / dist, ov = min - dist, ma = a.r * a.r, mc = c.r * c.r, tot = ma + mc;
      a.x -= nxn * ov * (mc / tot); a.y -= nyn * ov * (mc / tot); c.x += nxn * ov * (ma / tot); c.y += nyn * ov * (ma / tot);
      var rv = (c.vx - a.vx) * nxn + (c.vy - a.vy) * nyn;
      if (rv < 0) { var imp = -rv * 1.05; a.vx -= nxn * imp * (mc / tot); a.vy -= nyn * imp * (mc / tot); c.vx += nxn * imp * (ma / tot); c.vy += nyn * imp * (ma / tot); }
      var top = a.y < c.y ? a : c, bot = top === a ? c : a;
      if (Math.abs(top.x - bot.x) < bot.r * .75 && bot.y - top.y > bot.r * .5) { top.vx += (bot.x - top.x) * .05; top.vx *= .8; bot.vx *= .85; }
    }
  };
  play.chains = function () {
    var B = play.balls, below = new Map(), i, j;
    for (i = 0; i < B.length; i++) for (j = 0; j < B.length; j++) { if (i === j) continue; var t = B[i], u = B[j]; if (t.dying || u.dying) continue;
      if (u.y - t.y > u.r * .5 && Math.abs(u.x - t.x) < u.r * .7 && (u.x - t.x) * (u.x - t.x) + (u.y - t.y) * (u.y - t.y) <= (u.r + t.r + 4) * (u.r + t.r + 4) && t.r <= u.r * 1.05 && Math.abs(t.vx) < .6 && Math.abs(u.vx) < .6) below.set(t, u); }
    var hasAbove = new Set(); below.forEach(function (v) { hasAbove.add(v); });
    var out = []; B.forEach(function (b) { if (hasAbove.has(b) || b.dying) return; var ch = [b], c = b; while (below.has(c) && ch.length < 5) { c = below.get(c); ch.push(c); } out.push(ch); });
    return out;
  };
  play.check = function (ch) {                                        // a fourth ball on the head, or a hard hit, brings the snowman down
    var head = ch[0], B = play.balls, k;
    for (k = 0; k < B.length; k++) { var t = B[k]; if (ch.indexOf(t) >= 0 || t.dying || t === play.held) continue;
      var onTop = false && t.y < head.y && Math.abs(t.x - head.x) < (t.r + head.r) * .8 && (t.x - head.x) * (t.x - head.x) + (t.y - head.y) * (t.y - head.y) <= (t.r + head.r + 8) * (t.r + head.r + 8);
      var hitter = Math.max(t.spd || 0, t.pv || 0) > 6.5 && ch.some(function (m) { return (m.x - t.x) * (m.x - t.x) + (m.y - t.y) * (m.y - t.y) <= (m.r + t.r + 3) * (m.r + t.r + 3); });
      if (onTop || (ch.length >= 2 && hitter)) { play.collapse(ch.concat([t])); return true; } }
    return false;
  };
  play.ball = function (b) {
    var al = b.dying ? Math.max(0, 1 - b.dying / 70) : 1; if (al <= 0) return; var n = b.lump.length, i, pts = [];
    var sx = 1 + b.sq * .7, sy = 1 - b.sq;
    for (i = 0; i < n; i++) { var an = i / n * 6.2832 + b.ang * .35, rr = b.r * b.lump[i]; pts.push([Math.cos(an) * rr * sx, Math.sin(an) * rr * sy + b.r * b.sq]); }
    var g = cx.createRadialGradient(b.x - b.r * .35, b.y - b.r * .42, b.r * .08, b.x, b.y, b.r * 1.05); g.addColorStop(0, "#ffffff"); g.addColorStop(.7, LIGHT ? "#e7eef8" : "#e9f0fa"); g.addColorStop(1, LIGHT ? "#c3d2e8" : "#cddaec");
    cx.globalAlpha = .16 * al; cx.fillStyle = "#0b1a33"; cx.beginPath(); cx.ellipse(b.x, groundY() + 1, b.r * (.85 + b.sq), b.r * .15, 0, 0, 6.28); cx.fill();
    cx.globalAlpha = al; cx.fillStyle = g; cx.beginPath();
    var m0 = [(pts[n - 1][0] + pts[0][0]) / 2, (pts[n - 1][1] + pts[0][1]) / 2]; cx.moveTo(b.x + m0[0], b.y + m0[1]);
    for (i = 0; i < n; i++) { var c1 = pts[i], c2 = pts[(i + 1) % n]; cx.quadraticCurveTo(b.x + c1[0], b.y + c1[1], b.x + (c1[0] + c2[0]) / 2, b.y + (c1[1] + c2[1]) / 2); }
    cx.closePath(); cx.fill(); cx.strokeStyle = LIGHT ? "rgba(120,148,190,.35)" : "rgba(160,185,215,.3)"; cx.lineWidth = .7; cx.stroke();
    cx.fillStyle = "rgba(255,255,255,.9)"; for (i = 0; i < 4; i++) { var a2 = b.ang * .35 + i * 1.9; cx.beginPath(); cx.arc(b.x + Math.cos(a2) * b.r * .45, b.y + Math.sin(a2) * b.r * .45, Math.max(.8, b.r * .05), 0, 6.28); cx.fill(); }
    cx.globalAlpha = 1;
  };
  play.dress = function (ch) {
    if (ch.length < 2) return; var head = ch[0], mid = ch[1], r = head.r, hx = head.x, hy = head.y, k;
    cx.save(); cx.lineCap = "round";
    // scarf: a soft band with a tail
    cx.fillStyle = "#d9534f"; cx.beginPath(); cx.roundRect(hx - r * .8, hy + r * .72, r * 1.6, r * .26, r * .13); cx.fill();
    cx.fillStyle = "#f4f1ea"; for (k = -2; k <= 2; k++) cx.fillRect(hx + k * r * .3 - r * .05, hy + r * .74, r * .1, r * .22);
    cx.fillStyle = "#d9534f"; cx.beginPath(); cx.roundRect(hx + r * .34, hy + r * .88, r * .24, r * .5, r * .08); cx.fill();
    cx.fillStyle = "#f4f1ea"; cx.fillRect(hx + r * .34, hy + r * 1.1, r * .24, r * .07);
    // beanie with a pompom
    cx.fillStyle = "#3f7fbf"; cx.beginPath(); cx.arc(hx, hy - r * .12, r * 1.01, Math.PI * 1.1, Math.PI * 1.9); cx.closePath(); cx.fill();
    cx.fillStyle = "#f4f1ea"; cx.beginPath(); cx.roundRect(hx - r * .96, hy - r * .6, r * 1.92, r * .2, r * .1); cx.fill();
    cx.beginPath(); cx.arc(hx, hy - r * 1.1, r * .17, 0, 6.28); cx.fill();
    // face: turns towards the cursor
    var live = S.mx != null && T - S.mt < 400, tx = live ? S.mx : hx, ty = live ? S.my : hy;
    var lx = Math.max(-1, Math.min(1, (tx - hx) / (W * .35))), ly = Math.max(-1, Math.min(1, (ty - hy) / (H * .35)));
    var fx = hx + lx * r * .17, fy = hy + ly * r * .09, er = Math.max(2, r * .11), pr = er * .78;
    cx.fillStyle = "#fbfdff"; cx.beginPath(); cx.arc(fx - r * .3, fy - r * .06, er, 0, 6.28); cx.arc(fx + r * .3, fy - r * .06, er, 0, 6.28); cx.fill();
    
    cx.fillStyle = "#23283a"; var px = lx * er * .45, py = ly * er * .45;
    cx.beginPath(); cx.arc(fx - r * .3 + px, fy - r * .06 + py, pr, 0, 6.28); cx.arc(fx + r * .3 + px, fy - r * .06 + py, pr, 0, 6.28); cx.fill();
    cx.fillStyle = "#fff"; cx.beginPath(); cx.arc(fx - r * .3 + px - pr * .3, fy - r * .06 + py - pr * .35, pr * .3, 0, 6.28); cx.arc(fx + r * .3 + px - pr * .3, fy - r * .06 + py - pr * .35, pr * .3, 0, 6.28); cx.fill();
    cx.fillStyle = "rgba(244,114,128,.34)"; cx.beginPath(); cx.arc(fx - r * .52, fy + r * .2, r * .12, 0, 6.28); cx.arc(fx + r * .52, fy + r * .2, r * .12, 0, 6.28); cx.fill();
    var nx0 = fx, ny0 = fy + r * .14, side = (tx < hx) ? -1 : 1, na = Math.max(-.8, Math.min(.8, Math.atan2(ty - ny0, Math.max(40, Math.abs(tx - nx0))))), nl = r * (.2 + .32 * Math.min(1, Math.abs(tx - hx) / (r * 3.2)));
    cx.save(); cx.translate(nx0, ny0); cx.scale(side, 1); cx.rotate(na * .6); cx.fillStyle = "#e8873a"; cx.beginPath(); cx.moveTo(0, -r * .07); cx.quadraticCurveTo(nl * .6, -r * .05, nl, r * .02); cx.quadraticCurveTo(nl * .6, r * .08, 0, r * .08); cx.closePath(); cx.fill();
    cx.strokeStyle = "rgba(150,60,10,.35)"; cx.lineWidth = .8; cx.beginPath(); cx.moveTo(nl * .3, -r * .02); cx.lineTo(nl * .35, r * .05); cx.moveTo(nl * .6, 0); cx.lineTo(nl * .65, r * .04); cx.stroke(); cx.restore();
    cx.strokeStyle = "#2b2f3a"; cx.lineWidth = Math.max(1, r * .05); cx.beginPath(); cx.arc(fx, fy + r * .33, r * .2, .25, Math.PI - .25); cx.stroke();
    // arms and buttons
    cx.strokeStyle = "#6d5b4b"; cx.lineWidth = Math.max(1.3, mid.r * .05);
    for (k = -1; k <= 1; k += 2) { cx.beginPath(); cx.moveTo(mid.x + k * mid.r * .94, mid.y - mid.r * .05); cx.quadraticCurveTo(mid.x + k * mid.r * 1.3, mid.y - mid.r * .3, mid.x + k * mid.r * 1.5, mid.y - mid.r * .5); cx.moveTo(mid.x + k * mid.r * 1.3, mid.y - mid.r * .3); cx.lineTo(mid.x + k * mid.r * 1.46, mid.y - mid.r * .12); cx.stroke(); }
    cx.fillStyle = "#2b2f3a"; for (k = -1; k <= 1; k++) { cx.beginPath(); cx.arc(mid.x, mid.y + k * mid.r * .38, Math.max(1.2, mid.r * .055), 0, 6.28); cx.fill(); }
    cx.restore();
  };
  play.draw = function () {
    if (effect !== "snow") return;
    if (!play.balls.length) return; play.step(); var ch = play.chains(), i;
    play.balls.slice().sort(function (a, b) { return b.r - a.r; }).forEach(function (b) { play.ball(b); });
    for (i = 0; i < ch.length; i++) { if (ch[i].length >= 4) { if (ch[i].every(function (m) { return Math.abs(m.vy) < 1.5; })) play.collapse(ch[i]); } else if (!play.check(ch[i])) play.dress(ch[i]); }
  };

  /* ---------------- golden glow (Diwali): a warm light at the bottom edge and golden sparks rising high ---------------- */
  var golden = {
    init: function () { S.e = S.e || []; },
    draw: function () {
      var by = H - base(), pulse = (.09 + Math.sin(T * .02) * .02) * (LIGHT ? 2 : 1);
      var g = cx.createLinearGradient(0, by - 140, 0, by); g.addColorStop(0, "rgba(255,170,60,0)"); g.addColorStop(1, "rgba(255,170,60," + pulse + ")");
      cx.fillStyle = g; cx.fillRect(0, by - 140, W, 140);
      if (R() < .3 * mult) S.e.push({ x: rnd(0, W), y: by - rnd(0, 40), vy: -rnd(.5, 1.5), vx: rnd(-.2, .2), life: 1, r: rnd(.8, 2.2), ph: R() * 6.28 });
      var keep = []; cx.shadowColor = "#ffb84d"; cx.shadowBlur = 6;
      for (var i = 0; i < S.e.length; i++) { var e = S.e[i]; e.x += e.vx + Math.sin(T * .02 + e.ph) * .2; e.y += e.vy; e.life -= .0022;
        if (e.life > 0 && e.y > -8) { cx.globalAlpha = Math.min(1, e.life * 1.6) * (LIGHT ? .9 : .65); cx.fillStyle = LIGHT ? "#f0a014" : "#ffd27a"; cx.beginPath(); cx.arc(e.x, e.y, e.r, 0, 6.28); cx.fill(); keep.push(e); } }
      cx.shadowBlur = 0; cx.globalAlpha = 1; S.e = keep;
    }
  };

  /* ---------------- diyas: a row of small, quietly flickering lamps along the bottom ---------------- */
  var diyas = {
    init: function () {
      var wide = W > 900, n = CNT || (wide ? 4 : 2), lo = wide ? 300 : 28, hiR = wide ? W - 258 : W - 28, gap = wide ? 72 : 58, xs = [], i, pos = POS === "auto" ? "both" : POS;
      if (pos === "left") for (i = 0; i < n; i++) xs.push(lo + 30 + i * gap);
      else if (pos === "right") for (i = 0; i < n; i++) xs.push(hiR - i * gap);
      else if (pos === "centre") for (i = 0; i < n; i++) xs.push((lo + hiR) / 2 + (i - (n - 1) / 2) * gap);
      else if (pos === "everywhere") for (i = 0; i < n; i++) xs.push(lo + (hiR - lo) * (n === 1 ? .5 : i / (n - 1)));
      else { var nl = Math.ceil(n / 2); for (i = 0; i < nl; i++) xs.push(lo + 30 + i * gap); for (i = 0; i < n - nl; i++) xs.push(hiR - i * gap); }
      S.dy = xs.map(function (x) { return { x: x, ph: R() * 6.28 }; });
    },
    draw: function () {
      var by = H - base() - 3;
      for (var i = 0; i < S.dy.length; i++) {
        var d = S.dy[i], fl = 1 + Math.sin(T * .13 + d.ph) * .1 + Math.sin(T * .31 + d.ph * 2) * .05, gy = by - 12;
        var g = cx.createRadialGradient(d.x, gy, 0, d.x, gy, 52 * fl); g.addColorStop(0, "rgba(255,180,60," + (LIGHT ? .55 : .38) + ")"); g.addColorStop(1, "rgba(255,170,40,0)");
        cx.fillStyle = g; cx.beginPath(); cx.arc(d.x, gy, 52 * fl, 0, 6.28); cx.fill();
        cx.globalAlpha = .95; cx.fillStyle = "#a4521d"; cx.beginPath(); cx.moveTo(d.x - 15, by - 9); cx.quadraticCurveTo(d.x, by + 8, d.x + 15, by - 9); cx.quadraticCurveTo(d.x, by - 3, d.x - 15, by - 9); cx.fill();
        cx.fillStyle = "#d9772b"; cx.beginPath(); cx.ellipse(d.x, by - 9, 15, 2.6, 0, 0, 6.28); cx.fill();
        cx.save(); cx.translate(d.x, by - 10); cx.scale(1, fl); var fg = cx.createLinearGradient(0, -15, 0, 0); fg.addColorStop(0, "#fff3b0"); fg.addColorStop(.55, "#ffb300"); fg.addColorStop(1, "#ff7a00");
        cx.fillStyle = fg; cx.beginPath(); cx.moveTo(0, -16); cx.quadraticCurveTo(5.5, -6, 0, 0); cx.quadraticCurveTo(-5.5, -6, 0, -16); cx.fill(); cx.restore(); cx.globalAlpha = 1;
      }
    }
  };

  /* ---------------- fireworks: bursts of every size, colour and height ---------------- */
  var BRIGHT = ["#ff9f1c", "#e63946", "#1d8cf8", "#2ecc71", "#a259ff", "#ff4fa3", "#f5b700", "#00c2b8"];
  function fireworks(cfg) {
    return {
      init: function () { S.r = S.r || []; S.s = S.s || []; S.fl = S.fl || []; S.t = S.t || 30; },
      launch: function () {
        var big = R() < cfg.big, low = R() < cfg.low;
        S.r.push({ x: rnd(W * .06, W * .94), y: H - base(), ty: POS === "top" ? rnd(H * .08, H * .32) : POS === "low" ? rnd(H * .5, H * .8) : (low ? rnd(H * .5, H * .78) : rnd(H * .1, H * .5)), size: big ? 2 : (R() < .5 ? 1 : 0), col: pick(BRIGHT), col2: R() < .45 ? pick(BRIGHT) : null, rainbow: R() < .12, vy: rnd(5, 7.5) });
      },
      burst: function (r) {
        var n = [24, 44, 80][r.size], v0 = [1.8, 3, 4.6][r.size], v1 = [3.2, 4.8, 7][r.size], decay = [.014, .011, .008][r.size];
        S.fl.push({ x: r.x, y: r.y, r: [50, 80, 140][r.size], life: 1, col: r.col });
        for (var k = 0; k < n; k++) { var a = k / n * 6.28 + rnd(-.05, .05), v = rnd(v0, v1); S.s.push({ x: r.x, y: r.y, px: r.x, py: r.y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, life: 1, dec: decay, w: [1.1, 1.5, 1.9][r.size], col: r.rainbow ? pick(BRIGHT) : (r.col2 && k % 2 ? r.col2 : r.col) }); }
      },
      draw: function () {
        if (--S.t <= 0) { this.launch(); if (R() < cfg.twin) this.launch(); S.t = CNT ? Math.round(rnd(400, 800) / CNT) : Math.round(rnd(cfg.gap[0], cfg.gap[1]) / mult); }
        var i, keep = []; cx.lineCap = "round";
        for (i = 0; i < S.r.length; i++) { var r = S.r[i]; r.y -= r.vy;
          if (r.y <= r.ty) { this.burst(r); continue; }
          cx.strokeStyle = "rgba(255,170,60,.9)"; cx.lineWidth = 1.3; cx.beginPath(); cx.moveTo(r.x, r.y); cx.lineTo(r.x, r.y + 14); cx.stroke(); keep.push(r); }
        S.r = keep; keep = [];
        for (i = 0; i < S.fl.length; i++) { var f = S.fl[i]; f.life -= .06; if (f.life > 0) { var g = cx.createRadialGradient(f.x, f.y, 0, f.x, f.y, f.r); g.addColorStop(0, f.col); g.addColorStop(1, "rgba(255,255,255,0)"); cx.globalAlpha = f.life * .22; cx.fillStyle = g; cx.beginPath(); cx.arc(f.x, f.y, f.r, 0, 6.28); cx.fill(); keep.push(f); } }
        S.fl = keep; keep = [];
        for (i = 0; i < S.s.length; i++) { var s = S.s[i]; s.px = s.x; s.py = s.y; s.x += s.vx; s.y += s.vy; s.vx *= .972; s.vy = s.vy * .972 + .04; s.life -= s.dec;
          if (s.life > 0) { cx.globalAlpha = Math.min(1, s.life * 1.3) * .9; cx.strokeStyle = s.col; cx.lineWidth = s.w; cx.beginPath(); cx.moveTo(s.px, s.py); cx.lineTo(s.x, s.y); cx.stroke(); keep.push(s); } }
        cx.globalAlpha = 1; S.s = keep;
      }
    };
  }
  var fwNew = fireworks({ gap: [18, 45], big: .35, low: .3, twin: .35 }), fwDiwali = fireworks({ gap: [60, 130], big: .2, low: .25, twin: .15 });
  var diwali = { init: function () { golden.init(); diyas.init(); fwDiwali.init(); }, draw: function () { golden.draw(); fwDiwali.draw(); diyas.draw(); } };

  /* ---------------- holi: colour splashes where you click, soft random splashes, faint mist ---------------- */
  var HOLI = ["#e91e63", "#ff9800", "#fdd835", "#43a047", "#29b6f6", "#8e24aa", "#f44336"];
  var holi = {
    init: function () {
      if (!S.m) { S.m = []; for (var i = 0; i < 4; i++) S.m.push({ x: R() * W, y: R() * H, r: rnd(180, 300), vx: rnd(-.1, .1), vy: rnd(-.06, .06), col: HOLI[i % HOLI.length], a: rnd(.05, .08) }); }
      S.d = S.d || []; var n = Math.round(24 * mult); while (S.d.length < n) S.d.push(this.dust(true)); S.d.length = n; S.sp = S.sp || []; S.rt = S.rt || 120;
    },
    dust: function (any) { return { x: R() * (W || 1200), y: any ? R() * (H || 800) : -6, r: rnd(.8, 1.7), vy: rnd(.25, .55), s: R() * 6.28, col: pick(HOLI) }; },
    splash: function (x, y, strong) {
      var col = pick(HOLI), n = strong ? 38 : 16, i;
      S.sp.push({ blob: 1, x: x, y: y, r: strong ? rnd(70, 110) : rnd(45, 80), life: 1, col: col, a: strong ? .42 : .2, grow: 0 });
      for (i = 0; i < 4; i++) S.sp.push({ blob: 1, x: x + rnd(-35, 35), y: y + rnd(-35, 35), r: rnd(18, 45), life: 1, col: R() < .6 ? col : pick(HOLI), a: strong ? .34 : .16, grow: 0 });
      for (i = 0; i < n; i++) { var a = R() * 6.28, v = rnd(1.5, strong ? 7 : 4.5); S.sp.push({ x: x, y: y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - .6, r: rnd(1.2, strong ? 4.4 : 3), life: 1, col: R() < .65 ? col : pick(HOLI), a: strong ? .85 : .55 }); }
    },
    draw: function () {
      var i, m, g;
      if (--S.rt <= 0) { this.splash(rnd(W * .08, W * .92), rnd(H * .12, H * .85), false); S.rt = CNT ? Math.round(3600 / CNT * rnd(.7, 1.3)) : Math.round(rnd(200, 400) / mult); }
      for (i = 0; i < S.m.length; i++) { m = S.m[i]; m.x += m.vx; m.y += m.vy; if (m.x < -m.r) m.x = W + m.r; if (m.x > W + m.r) m.x = -m.r; if (m.y < -m.r) m.y = H + m.r; if (m.y > H + m.r) m.y = -m.r;
        g = cx.createRadialGradient(m.x, m.y, 0, m.x, m.y, m.r); g.addColorStop(0, m.col); g.addColorStop(1, "rgba(255,255,255,0)"); cx.globalAlpha = m.a * (LIGHT ? 3 : 1); cx.fillStyle = g; cx.beginPath(); cx.arc(m.x, m.y, m.r, 0, 6.28); cx.fill(); }
      var keep = [];
      for (i = 0; i < S.sp.length; i++) { var o = S.sp[i];
        if (o.blob) { o.life -= .007; o.grow = Math.min(1, o.grow + .12); if (o.life > 0) { var rr = o.r * (.55 + .45 * o.grow); g = cx.createRadialGradient(o.x, o.y, 0, o.x, o.y, rr); g.addColorStop(0, o.col); g.addColorStop(.6, o.col); g.addColorStop(1, "rgba(255,255,255,0)"); cx.globalAlpha = Math.min(1, o.life * 1.4) * o.a; cx.fillStyle = g; cx.beginPath(); cx.arc(o.x, o.y, rr, 0, 6.28); cx.fill(); keep.push(o); } continue; }
        o.x += o.vx; o.y += o.vy; o.vx *= .94; o.vy = o.vy * .94 + .07; o.life -= .013;
        if (o.life > 0) { cx.globalAlpha = Math.min(1, o.life * 1.5) * o.a; cx.fillStyle = o.col; cx.beginPath(); cx.arc(o.x, o.y, o.r, 0, 6.28); cx.fill(); keep.push(o); } }
      S.sp = keep; cx.globalAlpha = .55;
      for (i = 0; i < S.d.length; i++) { var d = S.d[i]; d.y += d.vy; d.s += .02; d.x += Math.sin(d.s) * .3; if (d.y > H + 6) { S.d[i] = this.dust(false); continue; } cx.fillStyle = d.col; cx.beginPath(); cx.arc(d.x, d.y, d.r, 0, 6.28); cx.fill(); }
      cx.globalAlpha = 1;
    }
  };

  /* ---------------- kites: patangs of different kinds, colours, sizes and heights across the whole screen ---------------- */
  var KC = ["#e53935", "#fdd835", "#1e88e5", "#43a047", "#fb8c00", "#8e24aa", "#ec407a", "#00acc1", "#ffffff", "#ff7043"];
  var kites = {
    init: function () { var n = CNT || (W < 700 ? 3 : Math.max(3, Math.round(4 * mult))); S.k = S.k || []; while (S.k.length < n) S.k.push(this.make(true)); S.k.length = n; },
    make: function (any) {
      var dir = R() < .7 ? 1 : -1, type = pick(["diamond", "diamond", "quad", "stripe", "fighter", "split"]), c1 = pick(KC), c2 = pick(KC), c3 = pick(KC), c4 = pick(KC);
      while (c2 === c1) c2 = pick(KC);
      var band = POS === "top" ? [.06, .34] : POS === "low" ? [.55, .9] : [.06, .88];
      var yy = rnd(H * band[0], H * band[1]);
      return { hy: yy, x: any ? R() * W : (dir > 0 ? -50 : W + 50), y: yy, sz: rnd(13, 32), vx: dir * rnd(.15, .55), ph: R() * 6.28, amp: rnd(8, 30), sp: rnd(.005, .014), type: type, c: [c1, c2, c3, c4], ax: rnd(-140, 140), dir: dir };
    },
    path: function (s, w) { cx.beginPath(); cx.moveTo(0, -s); cx.lineTo(s * w, -s * .1); cx.lineTo(0, s * .8); cx.lineTo(-s * w, -s * .1); cx.closePath(); },
    draw: function () {
      for (var i = 0; i < S.k.length; i++) {
        var o = S.k[i]; o.x += o.vx; o.ph += o.sp; nudge(o, 140, 3.6); o.y += (o.hy - o.y) * .012; var y = o.y + Math.sin(o.ph) * o.amp, rot = Math.sin(o.ph * 1.3) * .22 + .1 * o.dir, s = o.sz;
        if (o.x > W + 80 || o.x < -80) { S.k[i] = this.make(false); continue; }
        var ax = o.x + o.ax, ay = H + 12;                                      // the string runs down towards someone holding it
        cx.globalAlpha = .3; cx.strokeStyle = "#444"; cx.lineWidth = .9; cx.beginPath(); cx.moveTo(o.x, y + s * .8); cx.quadraticCurveTo((o.x + ax) / 2 + Math.sin(o.ph) * 14 - o.dir * 10, (y + ay) / 2 + 30, ax, ay); cx.stroke();
        cx.globalAlpha = .92; cx.save(); cx.translate(o.x, y); cx.rotate(rot);
        var w = o.type === "fighter" ? .4 : .62; this.path(s, w); cx.save(); cx.clip();
        if (o.type === "quad") { cx.fillStyle = o.c[0]; cx.fillRect(-s, -s, s, s * .9); cx.fillStyle = o.c[1]; cx.fillRect(0, -s, s, s * .9); cx.fillStyle = o.c[2]; cx.fillRect(-s, -s * .1, s, s); cx.fillStyle = o.c[3]; cx.fillRect(0, -s * .1, s, s); }
        else if (o.type === "stripe") { for (var b = 0; b < 5; b++) { cx.fillStyle = o.c[b % 2]; cx.fillRect(-s, -s + b * s * .36, 2 * s, s * .37); } }
        else if (o.type === "split") { cx.fillStyle = o.c[0]; cx.fillRect(-s, -s, s, 2 * s); cx.fillStyle = o.c[1]; cx.fillRect(0, -s, s, 2 * s); }
        else if (o.type === "fighter") { cx.fillStyle = o.c[0]; cx.fillRect(-s, -s, 2 * s, 2 * s); cx.fillStyle = o.c[1]; cx.fillRect(-s * .12, -s, s * .24, 2 * s); }
        else { cx.fillStyle = o.c[0]; cx.fillRect(-s, -s, 2 * s, 2 * s); cx.fillStyle = o.c[1]; cx.beginPath(); cx.moveTo(0, -s); cx.lineTo(s, -s * .1); cx.lineTo(0, s * .8); cx.fill(); }
        cx.restore();
        cx.strokeStyle = "rgba(0,0,0,.28)"; cx.lineWidth = .8; this.path(s, w); cx.stroke(); cx.beginPath(); cx.moveTo(0, -s); cx.lineTo(0, s * .8); cx.moveTo(-s * w, -s * .1); cx.lineTo(s * w, -s * .1); cx.stroke();
        cx.strokeStyle = o.c[0] === "#ffffff" ? o.c[1] : o.c[0]; cx.lineWidth = 1.4; cx.beginPath(); cx.moveTo(0, s * .8); for (var t = 1; t <= 6; t++) cx.lineTo(Math.sin(T * .05 + t + o.ph) * 5, s * .8 + t * s * .3); cx.stroke();
        cx.restore();
      }
      cx.globalAlpha = 1;
    }
  };

  /* ---------------- tricolour (Republic / Independence Day): bunting, flag-coloured glows, a faint Ashoka-style wheel and petals ---------------- */
  var SAF = "#ff9933", GRN = "#138808";
  var tri = {
    init: function () { var n = CNT || Math.round(34 * mult); S.c = S.c || []; while (S.c.length < n) S.c.push(this.make(true)); S.c.length = n; },
    make: function (any) { return { x: R() * (W || 1200), y: any ? R() * (H || 800) : -8, a: R() * 6.28, va: rnd(-.03, .03), vy: rnd(.35, .85), s: R() * 6.28, col: pick([SAF, "#ffffff", GRN, SAF, GRN]), z: rnd(.8, 1.4) }; },
    draw: function () {
      var g = cx.createRadialGradient(0, 0, 0, 0, 0, Math.max(420, W * .35)); g.addColorStop(0, "rgba(255,153,51," + (LIGHT ? .3 : .17) + ")"); g.addColorStop(1, "rgba(255,153,51,0)"); cx.fillStyle = g; cx.fillRect(0, 0, W, H);
      var x1 = W, y1 = H - base(); g = cx.createRadialGradient(x1, y1, 0, x1, y1, Math.max(420, W * .35)); g.addColorStop(0, "rgba(19,136,8," + (LIGHT ? .26 : .17) + ")"); g.addColorStop(1, "rgba(19,136,8,0)"); cx.fillStyle = g; cx.fillRect(0, 0, W, H);
      // faint spoked wheel
      cx.save(); cx.translate(W - 120, H - base() - 140); cx.rotate(T * .0015); cx.strokeStyle = "rgba(20,50,140,.10)"; cx.lineWidth = 2; cx.beginPath(); cx.arc(0, 0, 70, 0, 6.28); cx.stroke();
      for (var k = 0; k < 24; k++) { cx.rotate(6.2832 / 24); cx.beginPath(); cx.moveTo(0, 8); cx.lineTo(0, 68); cx.stroke(); } cx.restore();
      var i;
      var gl = cx.createLinearGradient(0, 0, W, 0); gl.addColorStop(0, SAF); gl.addColorStop(.33, SAF); gl.addColorStop(.34, "#ffffff"); gl.addColorStop(.66, "#ffffff"); gl.addColorStop(.67, GRN); gl.addColorStop(1, GRN);
      cx.fillStyle = gl; cx.fillRect(0, 0, W, 3);
      for (i = 0; i < S.c.length; i++) { var o = S.c[i]; o.y += o.vy; o.s += .02; o.x += Math.sin(o.s) * .5; o.a += o.va; nudge(o, 100, 3); if (o.y > H + 8) { S.c[i] = this.make(false); continue; }
        cx.save(); cx.translate(o.x, o.y); cx.rotate(o.a); cx.globalAlpha = .85; cx.fillStyle = o.col; cx.beginPath(); cx.ellipse(0, 0, 4.5 * o.z, 2.2 * o.z, 0, 0, 6.28); cx.fill();
        if (o.col === "#ffffff") { cx.strokeStyle = "rgba(0,0,0,.22)"; cx.lineWidth = .7; cx.stroke(); } cx.restore(); }
      cx.globalAlpha = 1;
    }
  };

  /* ---------------- confetti: a sparse fall of small gold and silver pieces ---------------- */
  var conf = {
    init: function () { var n = CNT || Math.round(30 * mult); S.c = S.c || []; while (S.c.length < n) S.c.push(this.make(true)); S.c.length = n; },
    make: function (any) { return { x: R() * (W || 1200), y: any ? R() * (H || 800) : -8, w: rnd(4, 7), h: rnd(2, 3.5), a: R() * 6.28, va: rnd(-.05, .05), vy: rnd(.5, 1.1), s: R() * 6.28, col: pick(["#d4af37", "#e6e6e6", "#c9a227", "#b8c4d6", "#b5382c"]) }; },
    draw: function () {
      for (var i = 0; i < S.c.length; i++) { var o = S.c[i]; o.y += o.vy; o.s += .03; o.x += Math.sin(o.s) * .5; o.a += o.va; nudge(o, 100, 3); if (o.y > H + 8) { S.c[i] = this.make(false); continue; }
        cx.save(); cx.translate(o.x, o.y); cx.rotate(o.a); cx.scale(1, Math.abs(Math.cos(o.s * 1.5)) * .85 + .15); cx.globalAlpha = .85; cx.fillStyle = o.col; cx.fillRect(-o.w / 2, -o.h / 2, o.w, o.h); cx.restore(); }
      cx.globalAlpha = 1;
    }
  };

  /* ---------------- marigold petals (Ganesh Chaturthi, Durga Puja, Onam, Baisakhi...) ---------------- */
  var marigold = {
    init: function () { var n = CNT || Math.round(38 * mult); S.c = S.c || []; while (S.c.length < n) S.c.push(this.make(true)); S.c.length = n; },
    make: function (any) { return { x: R() * (W || 1200), y: any ? R() * (H || 800) : -10, a: R() * 6.28, va: rnd(-.03, .03), vy: rnd(.4, .9), s: R() * 6.28, z: rnd(.8, 1.5), col: pick(["#f9a825", "#ff8f00", "#ffb300", "#ef6c00", "#ffc107"]) }; },
    draw: function () {
      var g = cx.createLinearGradient(0, 0, 0, 220); g.addColorStop(0, "rgba(255,160,40,.10)"); g.addColorStop(1, "rgba(255,160,40,0)"); cx.fillStyle = g; cx.fillRect(0, 0, W, 220);
      for (var i = 0; i < S.c.length; i++) { var o = S.c[i]; o.y += o.vy; o.s += .018; o.x += Math.sin(o.s) * .6; o.a += o.va; nudge(o, 100, 3); if (o.y > H + 10) { S.c[i] = this.make(false); continue; }
        cx.save(); cx.translate(o.x, o.y); cx.rotate(o.a); cx.scale(1, Math.abs(Math.cos(o.s * 1.2)) * .5 + .5); cx.globalAlpha = .85; cx.fillStyle = o.col; cx.beginPath(); cx.ellipse(0, 0, 6 * o.z, 3 * o.z, 0, 0, 6.28); cx.fill();
        cx.fillStyle = "rgba(255,255,255,.28)"; cx.beginPath(); cx.ellipse(-1, -.8, 3 * o.z, 1 * o.z, 0, 0, 6.28); cx.fill(); cx.restore(); }
      cx.globalAlpha = 1;
    }
  };

  /* ---------------- soft bokeh: slow translucent lights (Raksha Bandhan; Navratri uses nine colours) ---------------- */
  function bokeh(pal, count) {
    return {
      init: function () { var n = CNT || Math.round(count * mult); S.b = S.b || []; while (S.b.length < n) S.b.push(this.make(true)); S.b.length = n; },
      make: function (any) { return { x: R() * (W || 1200), y: any ? R() * (H || 800) : (H || 800) + 40, r: rnd(14, 46), vy: -rnd(.15, .45), s: R() * 6.28, col: pick(pal), a: rnd(.07, .16) }; },
      draw: function () {
        for (var i = 0; i < S.b.length; i++) { var o = S.b[i]; o.y += o.vy; o.s += .01; o.x += Math.sin(o.s) * .25; if (o.y < -60) { S.b[i] = this.make(false); continue; }
          var g = cx.createRadialGradient(o.x, o.y, 0, o.x, o.y, o.r); g.addColorStop(0, o.col); g.addColorStop(.75, o.col); g.addColorStop(1, "rgba(255,255,255,0)"); cx.globalAlpha = o.a * (LIGHT ? 2.4 : 1) * (.8 + Math.sin(o.s * 3) * .2); cx.fillStyle = g; cx.beginPath(); cx.arc(o.x, o.y, o.r, 0, 6.28); cx.fill(); }
        cx.globalAlpha = 1;
      }
    };
  }
  var rakhiLights = bokeh(["#ec407a", "#ffb300", "#f06292", "#ef5350", "#ffca28"], 16);
  var navLights = bokeh(["#e53935", "#fb8c00", "#fdd835", "#43a047", "#1e88e5", "#8e24aa", "#ec407a", "#00acc1", "#6d4c41"], 16);
  function stick(len, c1, c2, c3) {                       // a wooden dandiya wrapped in coloured thread, with gold caps
    var w = 6, g = cx.createLinearGradient(-w / 2, 0, w / 2, 0); g.addColorStop(0, "#9b6a2f"); g.addColorStop(.5, "#d9a85b"); g.addColorStop(1, "#8a5a24");
    cx.fillStyle = g; cx.beginPath(); cx.roundRect(-w / 2, -len / 2, w, len, 3); cx.fill();
    cx.save(); cx.beginPath(); cx.roundRect(-w / 2, -len * .3, w, len * .62, 1.5); cx.clip();
    var cols = [c1, c2, c3], y = -len * .3 - 6, i = 0;
    for (; y < len * .34; y += 5.5, i++) { cx.fillStyle = cols[i % 3]; cx.beginPath(); cx.moveTo(-w / 2, y + 5.5); cx.lineTo(w / 2, y); cx.lineTo(w / 2, y + 3.6); cx.lineTo(-w / 2, y + 9.1); cx.closePath(); cx.fill(); }
    cx.restore();
    cx.fillStyle = "#e5c25c"; cx.beginPath(); cx.roundRect(-w / 2 - .6, -len / 2, w + 1.2, 4, 1.5); cx.roundRect(-w / 2 - .6, len / 2 - 4, w + 1.2, 4, 1.5); cx.fill();
    cx.strokeStyle = c1; cx.lineWidth = 1.2; cx.beginPath(); for (var t = -1; t <= 1; t++) { cx.moveTo(t * 1.4, len / 2); cx.lineTo(t * 2.6, len / 2 + 9); } cx.stroke();   // tassel
    cx.fillStyle = c2; cx.beginPath(); cx.arc(0, len / 2 + 10, 2, 0, 6.28); cx.fill();
  }
  var dandiya = {
    init: function () {
      var n = CNT || 2, pos = POS === "auto" ? "both" : POS, arr = [], i, small = W < 700;
      for (i = 0; i < n; i++) { var left = pos === "left" || (pos !== "right" && i % 2 === 0), k = Math.floor(i / (pos === "both" ? 2 : 1));
        arr.push({ x: left ? (small ? 12 : (W > 900 ? 292 : 30)) + k * 40 : W - (small ? 12 : 30) - k * 40, y: H - (small ? 150 : 138) - k * 14, left: left, ph: R() * 6.28,
          col: [["#d32f2f", "#fbc02d", "#1976d2"], ["#388e3c", "#f57c00", "#c2185b"], ["#7b1fa2", "#fbc02d", "#00897b"], ["#f57c00", "#1976d2", "#d32f2f"]][i % 4] }); }
      S.dd = arr;
    },
    draw: function () {
      for (var i = 0; i < S.dd.length; i++) {
        var d = S.dd[i], t = Math.max(0, Math.sin(T * .045 + d.ph)), lean = d.left ? .2 : -.2;
        for (var k = -1; k <= 1; k += 2) { cx.save(); cx.translate(d.x + k * 4 * (1 - t), d.y); cx.rotate(lean + k * (.26 - t * .14)); cx.globalAlpha = .95; stick(70, d.col[0], d.col[1], d.col[2]); cx.restore(); }
        if (t > .92) { cx.globalAlpha = (t - .92) * 9; var g = cx.createRadialGradient(d.x, d.y - 8, 0, d.x, d.y - 8, 15); g.addColorStop(0, "#fff3b0"); g.addColorStop(1, "rgba(255,200,60,0)"); cx.fillStyle = g; cx.beginPath(); cx.arc(d.x, d.y - 8, 15, 0, 6.28); cx.fill(); }
      }
      cx.globalAlpha = 1;
    }
  };
  var navratri = { init: function () { navLights.init(); dandiya.init(); }, draw: function () { navLights.draw(); dandiya.draw(); } };

  var rakhiFx = {
    init: function () { rakhiLights.init(); var n = CNT || Math.round((W < 700 ? 4 : 6) * mult); S.rk = S.rk || []; while (S.rk.length < n) S.rk.push(this.make(true)); S.rk.length = n; },
    make: function (any) { return { x: rnd(W * .04, W * .96), y: any ? R() * H : -50, s: rnd(1.05, 1.5), a: rnd(-.5, .5), va: rnd(-.006, .006), vy: rnd(.22, .5), sw: R() * 6.28, ph: R() * 6.28, col: pick(["#c62828", "#ad1457", "#e65100", "#6a1b9a", "#00695c"]) }; },
    one: function (o) {
      cx.save(); cx.translate(o.x, o.y); cx.rotate(o.a); cx.scale(o.s, o.s); cx.lineCap = "round"; var k, i;
      for (k = -1; k <= 1; k += 2) {                                   // twisted red and gold thread with pearls and a tassel
        for (var st = 0; st < 2; st++) { cx.strokeStyle = st ? "#e0b43a" : o.col; cx.lineWidth = 2; cx.beginPath();
          for (i = 0; i <= 12; i++) { var u = i / 12, x = k * (12 + u * 40), y = Math.sin(u * 6.28 + st * 3.14 + o.ph) * 2.2 + u * u * 9; i ? cx.lineTo(x, y) : cx.moveTo(x, y); } cx.stroke(); }
        cx.fillStyle = "#fbf3dc"; [.3, .6].forEach(function (u) { cx.beginPath(); cx.arc(k * (12 + u * 40), u * u * 9, 2.2, 0, 6.28); cx.fill(); });
        var ex = k * 52, ey = 9; cx.strokeStyle = o.col; cx.lineWidth = 1.1; cx.beginPath(); for (i = -2; i <= 2; i++) { cx.moveTo(ex, ey); cx.lineTo(ex + i * 1.6 + k * 2, ey + 8); } cx.stroke();
        cx.fillStyle = "#e0b43a"; cx.beginPath(); cx.arc(ex, ey, 2.2, 0, 6.28); cx.fill();
      }
      var pet = 10; cx.fillStyle = "#e0b43a"; for (i = 0; i < pet; i++) { var an = i / pet * 6.2832; cx.beginPath(); cx.arc(Math.cos(an) * 11.5, Math.sin(an) * 11.5, 3.6, 0, 6.28); cx.fill(); }
      var g = cx.createRadialGradient(-3, -3, 1, 0, 0, 12); g.addColorStop(0, "#f7dd7a"); g.addColorStop(1, "#c8961c"); cx.fillStyle = g; cx.beginPath(); cx.arc(0, 0, 10.5, 0, 6.28); cx.fill();
      cx.fillStyle = o.col; cx.beginPath(); cx.arc(0, 0, 6.6, 0, 6.28); cx.fill();
      cx.fillStyle = "rgba(255,255,255,.85)"; for (i = 0; i < 6; i++) { var a2 = i / 6 * 6.2832; cx.beginPath(); cx.arc(Math.cos(a2) * 4, Math.sin(a2) * 4, .9, 0, 6.28); cx.fill(); }
      cx.fillStyle = "#fbf3dc"; cx.beginPath(); cx.arc(0, 0, 2.1, 0, 6.28); cx.fill();
      cx.fillStyle = "rgba(255,255,255,.5)"; cx.beginPath(); cx.arc(-4, -4.4, 2, 0, 6.28); cx.fill(); cx.restore();
    },
    draw: function () {
      rakhiLights.draw(); cx.globalAlpha = .92;
      for (var i = 0; i < S.rk.length; i++) { var o = S.rk[i]; o.y += o.vy; o.sw += .015; o.x += Math.sin(o.sw) * .4; o.a += o.va; nudge(o, 120, 3); if (o.y > H + 60) { S.rk[i] = this.make(false); continue; } this.one(o); }
      cx.globalAlpha = 1;
    }
  };

  /* ---------------- crescent and stars (Eid) ---------------- */
  function crescentAt(x, y, r, alpha) {
    cx.save(); cx.globalAlpha = alpha; cx.beginPath(); cx.rect(x - r * 2, y - r * 2, r * 4, r * 4); cx.arc(x + r * .42, y - r * .22, r * .86, 0, 6.2832, true); cx.clip("evenodd");
    cx.fillStyle = LIGHT ? "#d4a017" : "#f1c75b"; cx.beginPath(); cx.arc(x, y, r, 0, 6.2832); cx.fill(); cx.restore();
  }
  var crescent = {
    init: function () { var n = CNT || Math.round(30 * mult); S.st = []; for (var i = 0; i < n; i++) S.st.push({ x: R() * W, y: R() * H * .85, r: rnd(.6, 1.5), ph: R() * 6.28, sp: rnd(.01, .03) }); },
    draw: function () {
      cx.fillStyle = LIGHT ? "#c9961a" : "#f6d97c";
      for (var i = 0; i < S.st.length; i++) { var s2 = S.st[i]; cx.globalAlpha = (LIGHT ? .2 : .15) + .5 * Math.abs(Math.sin(T * s2.sp + s2.ph)); cx.beginPath(); cx.arc(s2.x, s2.y, s2.r, 0, 6.28); cx.fill(); }
      cx.globalAlpha = 1;
    }
  };

  /* ---------------- the main card on the home page gets a small, quiet touch of the festival ---------------- */
  function sparkle(x, y, r, a, col) { cx.globalAlpha = a; cx.fillStyle = col; cx.beginPath(); cx.moveTo(x, y - r); cx.quadraticCurveTo(x, y, x + r, y); cx.quadraticCurveTo(x, y, x, y + r); cx.quadraticCurveTo(x, y, x - r, y); cx.quadraticCurveTo(x, y, x, y - r); cx.fill(); }
  function heroDecor() {
    if (T % 20 === 1 || !S.hb) { var el = document.querySelector(".hero"), b = el && el.getBoundingClientRect(); S.hb = b && b.width > 200 && b.bottom > 0 && b.top < H ? { l: b.left, t: b.top, w: b.width, h: b.height, rad: Math.min(40, parseFloat(getComputedStyle(el).borderTopLeftRadius) || 24) } : null; }
    var h = S.hb; if (!h) return;
    cx.save(); cx.beginPath(); cx.roundRect(h.l, h.t, h.w, h.h, h.rad); cx.clip();
    var tw = function (i) { return .35 + .65 * Math.abs(Math.sin(T * .02 + i * 1.7)); }, i, g;
    function glow(x, y, r, col, a) { g = cx.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, col); g.addColorStop(1, "rgba(255,255,255,0)"); cx.globalAlpha = a; cx.fillStyle = g; cx.beginPath(); cx.arc(x, y, r, 0, 6.28); cx.fill(); }
    var R1 = h.l + h.w, B1 = h.t + h.h;
    if (effect === "snow") { glow(h.l, h.t, 220, "#ffffff", .14); }
    else if (effect === "diwali" || effect === "golden") { glow(R1 - 40, h.t + 30, 260, "#ffcf70", .3 + .05 * Math.sin(T * .03)); for (i = 0; i < 6; i++) sparkle(R1 - 60 - i * 46, h.t + 24 + (i * 37 % 60), 3 + (i % 3), .8 * tw(i), "#ffe9a8"); }
    else if (effect === "holi") { glow(h.l + 40, B1, 200, "#fdd835", .2); glow(R1 - 80, h.t, 220, "#29b6f6", .18); glow(h.l + h.w * .5, B1 + 20, 220, "#43a047", .14); }
    else if (effect === "kites") { cx.globalAlpha = .85; cx.save(); cx.translate(h.l + h.w * .62, h.t + 34 + Math.sin(T * .02) * 4); cx.rotate(.2 + Math.sin(T * .015) * .1); cx.fillStyle = "#fdd835"; cx.beginPath(); cx.moveTo(0, -13); cx.lineTo(8, -1); cx.lineTo(0, 11); cx.lineTo(-8, -1); cx.fill(); cx.fillStyle = "#ffffff"; cx.beginPath(); cx.moveTo(0, -13); cx.lineTo(8, -1); cx.lineTo(0, 11); cx.fill(); cx.restore();
      cx.globalAlpha = .45; cx.strokeStyle = "#ffffff"; cx.lineWidth = .8; cx.beginPath(); cx.moveTo(h.l + h.w * .62, h.t + 46); cx.quadraticCurveTo(h.l + h.w * .6, h.t + h.h * .6, h.l + h.w * .56, B1 + 4); cx.stroke(); }
    else if (effect === "tricolour") { var lw = h.w; cx.globalAlpha = .9; cx.fillStyle = SAF; cx.fillRect(h.l, B1 - 4, lw / 3, 4); cx.fillStyle = "#ffffff"; cx.fillRect(h.l + lw / 3, B1 - 4, lw / 3, 4); cx.fillStyle = GRN; cx.fillRect(h.l + 2 * lw / 3, B1 - 4, lw / 3, 4);
      cx.save(); cx.translate(R1 - 70, h.t + 66); cx.rotate(T * .002); cx.strokeStyle = "rgba(255,255,255,.2)"; cx.lineWidth = 1.4; cx.beginPath(); cx.arc(0, 0, 34, 0, 6.28); cx.stroke(); for (i = 0; i < 24; i++) { cx.rotate(6.2832 / 24); cx.beginPath(); cx.moveTo(0, 5); cx.lineTo(0, 33); cx.stroke(); } cx.restore(); }
    else if (effect === "fireworks" || effect === "confetti") { for (i = 0; i < 7; i++) sparkle(h.l + h.w * (.3 + i * .09), h.t + 20 + (i * 53 % 80), 3 + (i % 3), .75 * tw(i), i % 2 ? "#ffe7a3" : "#ffffff"); }
    else if (effect === "marigold") { cx.globalAlpha = .9; for (i = 0; i < Math.floor(h.w / 16); i++) { var gx = h.l + 8 + i * 16, gy = h.t + 5 + Math.sin(i / Math.floor(h.w / 16) * 3.14159 * 4) * 3 + 3; cx.fillStyle = i % 3 ? "#f9a825" : "#ef6c00"; cx.beginPath(); cx.arc(gx, gy, 4, 0, 6.28); cx.fill(); } }
    else if (effect === "bokeh") { glow(h.l + h.w * .75, h.t + 40, 120, "#ffd1e0", .22); glow(h.l + h.w * .9, B1 - 30, 90, "#ffe08a", .22); }
    else if (effect === "navratri") { var cols = ["#e53935", "#fb8c00", "#fdd835", "#43a047", "#1e88e5", "#8e24aa", "#ec407a", "#00acc1", "#6d4c41"]; cx.globalAlpha = .9; for (i = 0; i < 9; i++) { cx.fillStyle = cols[i]; cx.beginPath(); cx.arc(h.l + h.w * .5 - 90 + i * 22, B1 - 9, 5, 0, 6.28); cx.fill(); } }
    else if (effect === "crescent") { crescentAt(R1 - 70, h.t + 50, 15, .55); for (i = 0; i < 5; i++) sparkle(R1 - 150 - i * 40, h.t + 22 + (i * 41 % 70), 3, .7 * tw(i), "#fff2c2"); }
    cx.restore(); cx.globalAlpha = 1;
  }

  var E = { snow: snow, golden: golden, diwali: diwali, holi: holi, kites: kites, fireworks: fwNew, confetti: conf, tricolour: tri, marigold: marigold, bokeh: rakhiLights, rakhi: rakhiFx, navratri: navratri, crescent: crescent }[effect];

  function size() {
    var dpr = Math.min(window.devicePixelRatio || 1, window.innerWidth < 700 ? 1.5 : 2); W = window.innerWidth; H = window.innerHeight;
    cv.width = W * dpr; cv.height = H * dpr; cv.style.width = W + "px"; cv.style.height = H + "px"; cx.setTransform(dpr, 0, 0, dpr, 0, 0); E.init();
  }
  var lastTs = 0;
  function frame(ts) { raf = 0; if (!running) return; raf = requestAnimationFrame(frame); if (ts - lastTs < 15) return; lastTs = ts; T++; if (T % 30 === 1) theme(); cx.clearRect(0, 0, W, H); E.draw(); heroDecor(); }
  function start() { if (running) return; running = true; cv.hidden = false; if (!raf) raf = requestAnimationFrame(frame); }
  function stop() { running = false; if (raf) cancelAnimationFrame(raf); raf = 0; if (cv) cv.hidden = true; }
  function label(on) { var all = document.querySelectorAll("[data-fx-toggle]"); for (var i = 0; i < all.length; i++) all[i].setAttribute("aria-checked", on ? "true" : "false"); }
  function setOn(on) {
    try { if (!qs) localStorage.setItem(KEY, on ? "on" : "off"); } catch (e) {}
    if (on) { S = {}; size(); start(); } else { play.balls = []; stop(); }
    label(on);
  }
  function greet() {
    var name = me && me.getAttribute("data-name"); if (!name || off) return;
    var text = (me.getAttribute("data-greeting") || "").trim() || (/christmas|xmas/i.test(name) ? "Merry " + name + "!" : /^eid/i.test(name) ? name + " Mubarak!" : "Happy " + name + "!");
    var gk = "vone_fxg_" + name + "_" + new Date().getFullYear(); try { if (!qs && sessionStorage.getItem(gk)) return; sessionStorage.setItem(gk, "1"); } catch (e) {}
    var g = document.createElement("div"); g.id = "vone-greet"; g.setAttribute("role", "status"); g.innerHTML = '<span class="fx-g-t"></span><button type="button" aria-label="Close">&times;</button>';
    g.querySelector(".fx-g-t").textContent = text; document.body.appendChild(g);
    function close() { g.classList.add("out"); setTimeout(function () { g.remove(); }, 600); }
    g.querySelector("button").addEventListener("click", close); setTimeout(close, 8000);
  }
  function init() {
    cv = document.createElement("canvas"); cv.id = "vone-snow"; cv.setAttribute("aria-hidden", "true"); document.body.appendChild(cv);
    cx = cv.getContext("2d"); theme(); size();
    window.addEventListener("resize", function () { size(); });
    window.addEventListener("scroll", function () { S.dirty = true; }, true);
    if (effect === "holi") window.addEventListener("pointerdown", function (e) { if (running && E.splash) E.splash(e.clientX, e.clientY, true); }, { passive: true, capture: true });
    greet();
    window.addEventListener("pointerdown", play.onDown, true); window.addEventListener("pointermove", play.onMove, { passive: true }); window.addEventListener("pointerup", play.onUp, true); window.addEventListener("pointercancel", play.onUp, true);
    window.addEventListener("click", function (e) { if (performance.now() < play.swallow) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
    window.addEventListener("touchstart", function (e) { var t = e.touches[0]; if (effect === "snow" && running && t && (play.hit(t.clientX, t.clientY, 12) || (!base() && t.clientY >= groundY() - 46 && play.snowAt(t.clientX) > 2))) e.preventDefault(); }, { passive: false });
    window.addEventListener("pointermove", function (e) { S.mvx = S.mx == null ? 0 : e.clientX - S.mx; S.mx = e.clientX; S.my = e.clientY; S.mt = T; }, { passive: true });
    document.addEventListener("visibilitychange", function () { if (document.hidden) running = false; else if (!off) { running = false; start(); } });
    var tg = document.querySelectorAll("[data-fx-toggle]"); for (var ti = 0; ti < tg.length; ti++) tg[ti].addEventListener("click", function () { off = !off; setOn(!off); });
    setOn(!off);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
