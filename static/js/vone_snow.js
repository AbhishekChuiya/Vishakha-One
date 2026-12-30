/* Vishakha One - Christmas snow. Flakes fall from the top and settle into a soft pile along the bottom.
   Automatic from 15 Dec to 2 Jan. People can switch it off (remembered). Never blocks clicks, pauses in hidden tabs,
   and stays off for people who asked their device for reduced motion. Add ?snow=1 to the address to preview out of season. */
(function () {
  "use strict";
  var KEY = "vone_snow", d = new Date(), m = d.getMonth(), day = d.getDate();
  var season = (m === 11 && day >= 15) || (m === 0 && day <= 2);
  var qs = /[?&]snow=1\b/.test(location.search);
  var off = false; try { off = localStorage.getItem(KEY) === "off"; } catch (e) {}
  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if ((!season && !qs) || reduce) return;

  var cv, cx, W, H, DPR, flakes = [], pile = [], COL = 4, MAXH = 46, raf = 0, running = false, btn;

  function base() { return window.innerWidth <= 900 ? 88 : 0; }           // sit on top of the phone bottom bar
  function size() {
    DPR = Math.min(window.devicePixelRatio || 1, 2); W = window.innerWidth; H = window.innerHeight;
    cv.width = W * DPR; cv.height = H * DPR; cv.style.width = W + "px"; cv.style.height = H + "px"; cx.setTransform(DPR, 0, 0, DPR, 0, 0);
    var n = Math.ceil(W / COL) + 2, old = pile; pile = new Array(n).fill(0);
    for (var i = 0; i < Math.min(n, old.length); i++) pile[i] = old[i];
    var want = Math.max(40, Math.min(140, Math.round(W / 11)));
    while (flakes.length < want) flakes.push(make(true));
    flakes.length = want;
  }
  function make(anywhere) {
    return { x: Math.random() * (W || 1200), y: anywhere ? Math.random() * (H || 800) : -10, r: 1.2 + Math.random() * 2.6,
             v: 0.5 + Math.random() * 1.1, s: Math.random() * Math.PI * 2, w: 0.3 + Math.random() * 0.8 };
  }
  function land(x, r) {
    var c = Math.floor(x / COL), spread = Math.max(1, Math.round(r)), add = r * 0.34;
    for (var i = -spread; i <= spread; i++) { var k = c + i; if (k < 0 || k >= pile.length) continue; if (pile[k] < MAXH) pile[k] = Math.min(MAXH, pile[k] + add * (1 - Math.abs(i) / (spread + 1))); }
    // let a tall spot slump onto its neighbours so the pile stays soft and rounded
    for (var j = Math.max(1, c - spread - 2); j < Math.min(pile.length - 1, c + spread + 3); j++) {
      var a = pile[j - 1], b = pile[j], e = pile[j + 1];
      if (b - a > 2.2) { pile[j] -= 0.3; pile[j - 1] += 0.3; } if (b - e > 2.2) { pile[j] -= 0.3; pile[j + 1] += 0.3; }
    }
  }
  function frame() {
    raf = 0; if (!running) return;
    cx.clearRect(0, 0, W, H); var bt = H - base();
    cx.fillStyle = "rgba(255,255,255,.97)"; cx.strokeStyle = "rgba(140,170,215,.8)"; cx.lineWidth = .8; cx.shadowColor = "rgba(120,150,200,.55)"; cx.shadowBlur = 3;
    for (var i = 0; i < flakes.length; i++) {
      var f = flakes[i]; f.y += f.v * (0.6 + f.r / 3); f.s += 0.02; f.x += Math.sin(f.s) * f.w;
      var c = Math.floor(f.x / COL), top = bt - (pile[c] || 0);
      if (f.y + f.r >= top) { land(f.x, f.r); flakes[i] = make(false); continue; }
      if (f.x < -5) f.x = W + 5; else if (f.x > W + 5) f.x = -5;
      cx.beginPath(); cx.arc(f.x, f.y, f.r, 0, 6.2832); cx.fill(); cx.stroke();
    }
    cx.shadowBlur = 0;
    // the pile
    var fl = base() ? bt + 3 : H;
    cx.beginPath(); cx.moveTo(0, fl); cx.lineTo(0, bt - pile[0]);
    for (var k = 1; k < pile.length; k++) cx.lineTo(k * COL, bt - pile[k]);
    cx.lineTo(W + COL, fl); cx.closePath();
    var g = cx.createLinearGradient(0, bt - MAXH, 0, H); g.addColorStop(0, "#ffffff"); g.addColorStop(1, "#dbe6f5");
    cx.fillStyle = g; cx.fill(); cx.strokeStyle = "rgba(150,175,210,.7)"; cx.lineWidth = 1; cx.beginPath(); cx.moveTo(0, bt - pile[0]); for (var q = 1; q < pile.length; q++) cx.lineTo(q * COL, bt - pile[q]); cx.stroke();
    raf = requestAnimationFrame(frame);
  }
  function start() { if (running) return; running = true; cv.hidden = false; if (!raf) raf = requestAnimationFrame(frame); }
  function stop() { running = false; if (raf) cancelAnimationFrame(raf); raf = 0; if (cv) cv.hidden = true; }
  function setOn(on) {
    try { localStorage.setItem(KEY, on ? "on" : "off"); } catch (e) {}
    if (on) { pile = pile.map(function () { return 0; }); start(); } else stop();
    if (btn) { btn.setAttribute("aria-pressed", on ? "true" : "false"); btn.title = on ? "Turn snow off" : "Turn snow on"; }
  }
  function init() {
    cv = document.createElement("canvas"); cv.id = "vone-snow"; cv.setAttribute("aria-hidden", "true"); document.body.appendChild(cv);
    cx = cv.getContext("2d"); size();
    window.addEventListener("resize", size);
    document.addEventListener("visibilitychange", function () { if (document.hidden) { running = false; } else if (!off) { running = false; start(); } });
    btn = document.createElement("button"); btn.type = "button"; btn.id = "vone-snow-btn"; btn.innerHTML = "&#10052;";
    btn.setAttribute("aria-label", "Snow"); btn.addEventListener("click", function () { off = !off; setOn(!off); });
    document.body.appendChild(btn); setOn(!off);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init); else init();
})();
