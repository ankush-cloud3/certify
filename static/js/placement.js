// Draw / move / resize the text box on the certificate design. Values are fractions (0-1) of the image.
(function () {
  var stage = document.getElementById('stage'), box = document.getElementById('box');
  if (!stage || !box) return;
  var inputs = { x: document.getElementById('ax'), y: document.getElementById('ay'), w: document.getElementById('aw'), h: document.getElementById('ah') };
  var MIN_W = 0.1, MIN_H = 0.04;
  var r = null; // {x,y,w,h}
  var d = stage.dataset;
  if (d.x !== '' && d.w !== '') r = { x: +d.x, y: +d.y, w: +d.w, h: +d.h };

  function clamp(v, a, b) { return Math.max(a, Math.min(b, v)); }
  function paint() {
    if (!r) { box.classList.remove('on'); return; }
    box.classList.add('on');
    box.style.left = r.x * 100 + '%'; box.style.top = r.y * 100 + '%';
    box.style.width = r.w * 100 + '%'; box.style.height = r.h * 100 + '%';
    inputs.x.value = r.x.toFixed(5); inputs.y.value = r.y.toFixed(5); inputs.w.value = r.w.toFixed(5); inputs.h.value = r.h.toFixed(5);
  }
  function pt(e) {
    var b = stage.getBoundingClientRect();
    return { x: clamp((e.clientX - b.left) / b.width, 0, 1), y: clamp((e.clientY - b.top) / b.height, 0, 1) };
  }
  stage.addEventListener('selectstart', function (e) { e.preventDefault(); });
  stage.addEventListener('mousedown', function (e) { e.preventDefault(); });
  var mode = null, start = null, orig = null, corner = null;
  stage.addEventListener('pointerdown', function (e) {
    var p = pt(e);
    stage.setPointerCapture(e.pointerId);
    if (e.target.tagName === 'I') { mode = 'resize'; corner = e.target.className; orig = Object.assign({}, r); }
    else if (e.target === box || box.contains(e.target)) { mode = 'move'; orig = Object.assign({}, r); }
    else { mode = 'draw'; r = { x: p.x, y: p.y, w: 0, h: 0 }; }
    start = p; e.preventDefault();
  });
  stage.addEventListener('pointermove', function (e) {
    if (!mode) return;
    var p = pt(e), dx = p.x - start.x, dy = p.y - start.y;
    if (mode === 'draw') {
      r = { x: Math.min(start.x, p.x), y: Math.min(start.y, p.y), w: Math.abs(dx), h: Math.abs(dy) };
    } else if (mode === 'move') {
      r.x = clamp(orig.x + dx, 0, 1 - orig.w); r.y = clamp(orig.y + dy, 0, 1 - orig.h);
    } else {
      var x0 = orig.x, y0 = orig.y, x1 = orig.x + orig.w, y1 = orig.y + orig.h;
      if (corner.indexOf('w') > -1) x0 = clamp(orig.x + dx, 0, x1 - MIN_W); else x1 = clamp(x1 + dx, x0 + MIN_W, 1);
      if (corner.indexOf('n') > -1) y0 = clamp(orig.y + dy, 0, y1 - MIN_H); else y1 = clamp(y1 + dy, y0 + MIN_H, 1);
      r = { x: x0, y: y0, w: x1 - x0, h: y1 - y0 };
    }
    paint();
  });
  function end() { mode = null; }
  stage.addEventListener('pointerup', end); stage.addEventListener('pointercancel', end);
  paint();

  // placeholder chips insert into whichever text box was used last
  var last = document.getElementById('tp');
  ['tp', 'tw'].forEach(function (id) { document.getElementById(id).addEventListener('focus', function () { last = this; }); });
  document.querySelectorAll('[data-ph]').forEach(function (c) {
    c.addEventListener('click', function () {
      var t = last, s = t.selectionStart || 0, e = t.selectionEnd || 0, v = c.getAttribute('data-ph');
      t.value = t.value.slice(0, s) + v + t.value.slice(e);
      t.focus(); t.selectionStart = t.selectionEnd = s + v.length;
    });
  });
  document.getElementById('layoutform').addEventListener('submit', function (e) {
    if (!r || r.w < MIN_W || r.h < MIN_H) { e.preventDefault(); alert('Draw the box on the design where the text should go.'); }
  });
})();
