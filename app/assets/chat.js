(function(){
  if (window.__frChat) return; window.__frChat = 1;
  var D = document, R = D.documentElement, KEY = 'frChatLayout', S = {};
  try { S = JSON.parse(localStorage.getItem(KEY) || '{}') || {}; } catch (e) { S = {}; }
  function save(){ try { localStorage.setItem(KEY, JSON.stringify(S)); } catch (e) {} }
  function vw(){ return window.innerWidth; } function vh(){ return window.innerHeight; }
  function cl(v, lo, hi){ return Math.max(lo, Math.min(hi, v)); }
  function apply(){
    if (S.fr != null) { S.fr = cl(S.fr, 8, vw() - 74); S.fb = cl(S.fb, 8, vh() - 74);
      R.style.setProperty('--fab-r', S.fr + 'px'); R.style.setProperty('--fab-b', S.fb + 'px'); }
    if (S.w != null) { S.w = cl(S.w, 340, vw() - 16); S.h = cl(S.h, 360, vh() - 16);
      R.style.setProperty('--chat-w', S.w + 'px'); R.style.setProperty('--chat-h', S.h + 'px'); }
    if (S.cr != null) { var w = S.w || 540, h = S.h || 640;
      S.cr = cl(S.cr, 8, Math.max(8, vw() - w - 8)); S.cb = cl(S.cb, 8, Math.max(8, vh() - h - 8));
      R.style.setProperty('--chat-r', S.cr + 'px'); R.style.setProperty('--chat-b', S.cb + 'px'); }
    else if (S.fr != null) {   // khung chưa từng kéo: mở ngay phía trên nút tròn
      R.style.setProperty('--chat-r', cl(S.fr, 8, vw() - 348) + 'px');
      R.style.setProperty('--chat-b', cl(S.fb + 80, 8, vh() - 368) + 'px'); }
    R.classList.toggle('fr-chat-max', !!S.max);
  }
  function drag(el, onStart, onMove, onEnd){
    el.addEventListener('pointerdown', function(ev){
      if (ev.button !== 0) return;
      // chặn bôi đen chữ/kéo mặc định của trình duyệt (gây pointercancel giữa chừng). Chỉ giữ chuột (pointer capture)
      // khi đã thật sự kéo: giữ ngay từ lúc nhấn thì cú nhấp không tới được nút bên trong (nút tròn không mở trợ lý)
      ev.preventDefault();
      var x0 = ev.clientX, y0 = ev.clientY, moved = false, st = onStart();
      function mv(e){ var dx = e.clientX - x0, dy = e.clientY - y0;
        if (!moved && Math.abs(dx) + Math.abs(dy) < 6) return;
        if (!moved) { try { el.setPointerCapture(e.pointerId); } catch (er) {} }
        moved = true; el.classList.add('fr-dragging'); onMove(st, dx, dy); apply(); e.preventDefault(); }
      function up(){ D.removeEventListener('pointermove', mv); D.removeEventListener('pointerup', up);
        D.removeEventListener('pointercancel', up);
        el.classList.remove('fr-dragging'); if (moved) { save(); if (onEnd) onEnd(); } }
      D.addEventListener('pointermove', mv); D.addEventListener('pointerup', up); D.addEventListener('pointercancel', up);
    });
  }
  function rect(sel){ var el = D.querySelector(sel); return el ? el.getBoundingClientRect() : null; }
  function wire(){
    var fab = D.querySelector('[class*="st-key-fab_"]');
    if (fab && !fab.__fr) { fab.__fr = 1;
      drag(fab, function(){ var r = fab.getBoundingClientRect(); return {r: vw() - r.right, b: vh() - r.bottom}; },
        function(s, dx, dy){ S.fr = s.r - dx; S.fb = s.b - dy; },
        function(){ fab.__moved = true; });
      fab.addEventListener('click', function(e){ if (fab.__moved) { fab.__moved = false; e.stopPropagation(); e.preventDefault(); } }, true);
    }
    // Streamlit có thể vẽ lại đầu khung (đổi trạng thái Gemini) hoặc cả khung: gắn lại theo từng phần tử
    var p = D.querySelector('.st-key-chatpanel');
    if (p) {
      var head = p.querySelector('.chathead');
      if (head && !head.__fr) { head.__fr = 1;
        drag(head, function(){ var r = p.getBoundingClientRect(); return {r: vw() - r.right, b: vh() - r.bottom}; },
             function(s, dx, dy){ if (S.max) { S.max = false; } S.cr = s.r - dx; S.cb = s.b - dy; });
        head.addEventListener('dblclick', function(){ S.max = !S.max; apply(); save(); });
        var mx = D.createElement('button'); mx.type = 'button'; mx.className = 'fr-max'; mx.title = 'Phóng to / thu nhỏ khung';
        mx.textContent = '\u2922';
        mx.addEventListener('pointerdown', function(e){ e.stopPropagation(); });
        mx.addEventListener('click', function(e){ e.stopPropagation(); S.max = !S.max; apply(); save(); });
        head.appendChild(mx);
      }
      if (!p.querySelector(':scope > .fr-grip')) {
      var g = D.createElement('div'); g.className = 'fr-grip'; g.title = 'Kéo để đổi cỡ khung';
      p.appendChild(g);
      drag(g, function(){ var r = p.getBoundingClientRect();
                          return {w: r.width, h: r.height, r: vw() - r.right, b: vh() - r.bottom}; },
           function(s, dx, dy){ S.max = false; S.w = s.w - dx; S.h = s.h - dy; S.cr = s.r; S.cb = s.b; });
      }
    }
  }
  var pend = false;
  new MutationObserver(function(){ if (pend) return; pend = true;
    requestAnimationFrame(function(){ pend = false; wire(); }); }).observe(D.body, {childList: true, subtree: true});
  window.addEventListener('resize', apply);
  apply(); wire();
})();
