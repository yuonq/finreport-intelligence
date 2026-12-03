(function(){
  if (window.__frFx) return; window.__frFx = 1;
  var D = document, RM = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- nền 3D ---------- */
  var cv = D.createElement('canvas'); cv.id = 'fr-bg'; cv.setAttribute('aria-hidden', 'true');
  var cx = cv.getContext('2d'), W = 0, H = 0, DPR = 1, mx = 0, my = 0, tmx = 0, tmy = 0, last = 0;
  var COLS = 64, ROWS = 34;
  function mount(){ var app = D.querySelector('.stApp');
    if (app && cv.parentNode !== app) app.insertBefore(cv, app.firstChild); }
  function size(){ DPR = Math.min(window.devicePixelRatio || 1, 1.5); W = innerWidth; H = innerHeight;
    cv.width = Math.round(W * DPR); cv.height = Math.round(H * DPR); cx.setTransform(DPR, 0, 0, DPR, 0, 0); }
  function frame(ts){
    var t = ts / 1000;
    mx += (tmx - mx) * 0.04; my += (tmy - my) * 0.04;
    cx.clearRect(0, 0, W, H);
    var f = W * 0.62, hor = H * (0.2 + my * 0.03), pts = [];
    for (var r = 0; r < ROWS; r++) {
      var z = 1.1 + r * 0.17, row = [];
      for (var c = 0; c < COLS; c++) {
        var x = (c / (COLS - 1) - 0.5) * 7.2;
        var y = 0.34 * Math.sin(x * 0.9 + t * 0.55) * Math.cos(z * 0.8 - t * 0.35)
              + 0.16 * Math.sin((x + z) * 1.7 - t * 0.8);
        var sx = W / 2 + (x - mx * 0.6) * f / z, sy = hor + (1.05 - y) * f / z * 0.55;
        row.push([sx, sy, z, y, c / (COLS - 1)]);
      }
      pts.push(row);
    }
    for (var r2 = ROWS - 1; r2 >= 0; r2--) {
      var row2 = pts[r2], depth = 1 - r2 / ROWS, a = 0.06 + depth * 0.30;
      cx.beginPath();
      for (var c2 = 0; c2 < COLS; c2++) { var p = row2[c2]; if (c2) cx.lineTo(p[0], p[1]); else cx.moveTo(p[0], p[1]); }
      cx.strokeStyle = 'rgba(20,86,240,' + (a * 0.55).toFixed(3) + ')'; cx.lineWidth = 0.6 + depth * 0.7; cx.stroke();
      for (var c3 = 0; c3 < COLS; c3 += 1) {
        var q = row2[c3], k = q[4], hi = Math.max(0, q[3]) * 1.6;
        var R = Math.round(20 + (13 - 20) * k + 200 * hi * 0.25), G = Math.round(86 + (148 - 86) * k + 60 * hi), B = Math.round(240 + (136 - 240) * k);
        cx.fillStyle = 'rgba(' + R + ',' + G + ',' + B + ',' + Math.min(0.9, a + hi * 0.35).toFixed(3) + ')';
        var s = (0.7 + depth * 2.1) * (1 + hi * 0.8);
        cx.fillRect(q[0] - s / 2, q[1] - s / 2, s, s);
      }
    }
    for (var c4 = 0; c4 < COLS; c4 += 4) {   // vài đường dọc cho cảm giác lưới
      cx.beginPath();
      for (var r4 = 0; r4 < ROWS; r4++) { var u = pts[r4][c4]; if (r4) cx.lineTo(u[0], u[1]); else cx.moveTo(u[0], u[1]); }
      cx.strokeStyle = 'rgba(13,148,136,0.10)'; cx.lineWidth = 0.6; cx.stroke();
    }
  }
  function loop(ts){
    if (!D.hidden && ts - last > 33) { last = ts; mount(); frame(ts); }
    requestAnimationFrame(loop);
  }
  size(); mount();
  window.addEventListener('resize', function(){ size(); if (RM) frame(0); });
  window.addEventListener('pointermove', function(e){ tmx = e.clientX / W - 0.5; tmy = e.clientY / H - 0.5; }, {passive: true});
  if (RM) { frame(0); setInterval(function(){ mount(); }, 1500); } else requestAnimationFrame(loop);

  /* ---------- âm thanh ---------- */
  var AC = null;
  function on(){ return !D.querySelector('.fr-sfx-off'); }
  function ac(){ if (!AC) { try { AC = new (window.AudioContext || window.webkitAudioContext)(); } catch (e) { AC = null; } }
    if (AC && AC.state === 'suspended') AC.resume(); return AC; }
  function tone(f0, f1, dur, type, vol, delay){
    var a = ac(); if (!a) return; var t0 = a.currentTime + (delay || 0);
    var o = a.createOscillator(), g = a.createGain(), lp = a.createBiquadFilter();
    o.type = type; o.frequency.setValueAtTime(f0, t0); if (f1) o.frequency.exponentialRampToValueAtTime(f1, t0 + dur * 0.8);
    lp.type = 'lowpass'; lp.frequency.value = 3200;
    g.gain.setValueAtTime(0.0001, t0); g.gain.exponentialRampToValueAtTime(vol, t0 + 0.012);
    g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);
    o.connect(lp); lp.connect(g); g.connect(a.destination); o.start(t0); o.stop(t0 + dur + 0.02);
  }
  var SFX = {
    nav:   function(){ tone(420, 640, 0.16, 'sine', 0.06); tone(840, 1280, 0.12, 'sine', 0.02, 0.02); },
    tab:   function(){ tone(900, 1100, 0.07, 'triangle', 0.035); },
    tick:  function(){ tone(1500, 0, 0.04, 'square', 0.015); },
    open:  function(){ tone(330, 660, 0.22, 'sine', 0.05); },
    send:  function(){ tone(600, 980, 0.11, 'sine', 0.06); },
    reply: function(){ tone(880, 0, 0.28, 'triangle', 0.045); tone(1320, 0, 0.36, 'triangle', 0.035, 0.09); }
  };
  var lastK = '', lastT = 0;   // nhấp vào nhãn sinh 2 sự kiện click liền nhau: bỏ tiếng lặp trong 150 ms
  function play(k){ var now = Date.now(); if (k === lastK && now - lastT < 150) return; lastK = k; lastT = now;
    if (on() && SFX[k]) { try { SFX[k](); } catch (e) {} } }
  var waiting = 0;
  D.addEventListener('click', function(e){
    var t = e.target;
    var nav = t.closest('.st-key-nav label');
    if (nav) { if (!nav.querySelector('input:checked')) play('nav'); return; }
    var fab = t.closest('[class*="st-key-fab_"]');
    if (fab) { if (!fab.__moved) play('open'); return; }
    if (t.closest('[data-testid="stChatInputSubmitButton"]') || t.closest('[class*="st-key-sug_"] button')) { play('send'); waiting = Date.now(); return; }
    if (t.closest('[data-baseweb="tab"]')) { play('tab'); return; }
    if (t.closest('[data-testid="stSidebar"] label[data-baseweb="checkbox"]')) { play('tick'); return; }
    if (t.closest('.st-key-home_cta button')) { play('nav'); }
  }, true);
  D.addEventListener('keydown', function(e){
    var ta = e.target.closest && e.target.closest('[data-testid="stChatInput"] textarea');
    if (ta && e.key === 'Enter' && !e.shiftKey && ta.value.trim()) { play('send'); waiting = Date.now(); }
  }, true);
  var nMsg = 0;
  function msgs(){
    var all = D.querySelectorAll('.st-key-chatpanel [data-testid="stChatMessage"]'), n = all.length;
    if (n > nMsg && waiting && Date.now() - waiting < 90000 && !all[n - 1].querySelector('.umsg')) { play('reply'); waiting = 0; }
    nMsg = n;
  }

  /* ---------- số đếm lên (trang chủ) ---------- */
  /* data-lang="en": 12,345.6; mặc định kiểu Việt Nam 12.345,6 */
  function fmt(v, d, en){ var s = v.toFixed(d).split('.'); s[0] = s[0].replace(/\B(?=(\d{3})+(?!\d))/g, en ? ',' : '.'); return s.join(en ? '.' : ','); }
  function counters(){
    D.querySelectorAll('.fr-count:not([data-done])').forEach(function(el){
      el.setAttribute('data-done', '1'); if (RM) return;
      var to = parseFloat(el.dataset.to), d = parseInt(el.dataset.dec || '0', 10), suf = el.dataset.suf || '', t0 = performance.now(), dur = 1500;
      (function step(now){ var k = Math.min(1, (now - t0) / dur), ease = 1 - Math.pow(1 - k, 3);
        el.textContent = fmt(to * ease, d, el.dataset.lang === 'en') + suf; if (k < 1) requestAnimationFrame(step); })(t0);
    });
  }
  var pend = false;
  new MutationObserver(function(){ if (pend) return; pend = true;
    requestAnimationFrame(function(){ pend = false; mount(); msgs(); counters(); }); }).observe(D.body, {childList: true, subtree: true});
  counters();
})();
