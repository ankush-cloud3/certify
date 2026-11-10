(function () {
  var root = document.getElementById('prog');
  if (!root) return;
  var bar = document.getElementById('bar'), done = document.getElementById('done'), total = document.getElementById('total');
  var fail = document.getElementById('fail'), reset = document.getElementById('reset');
  var head = document.getElementById('ph'), msg = document.getElementById('pm');
  var meter = root.querySelector('.meter');
  var misses = 0;
  function show(text) { fail.textContent = text; fail.style.display = 'block'; }
  function tick() {
    fetch(root.dataset.json, { credentials: 'same-origin', cache: 'no-store' })
      .then(function (r) { return r.json(); })
      .then(function (j) {
        misses = 0;
        if (j.total) {
          var pct = Math.round((j.done / j.total) * 100);
          bar.style.width = pct + '%'; meter.setAttribute('aria-valuenow', pct);
          done.textContent = j.done; total.textContent = j.total;
        }
        if (j.status === 'done') {
          head.textContent = 'Certificates made'; bar.style.width = '100%';
          if (j.drive_error || j.failed) {
            msg.textContent = '';
            show((j.drive_error || 'Some files had a problem.') + ' Open the event to download everything.');
            var a = document.createElement('a'); a.className = 'btn'; a.href = root.dataset.next; a.textContent = 'Open the event'; a.style.marginTop = '18px';
            root.appendChild(a);
          } else { location.href = root.dataset.next; }
          return;
        }
        if (j.status === 'error') { head.textContent = 'Something went wrong'; show(j.error || 'The certificates could not be made. Nothing was kept, so you can try again.'); msg.textContent = ''; reset.style.display = 'block'; return; }
        if (j.status === 'lost') { head.textContent = 'This job was interrupted'; msg.textContent = ''; show('The site was restarted while the certificates were being made. Reset to start again. Nothing half-finished is kept.'); reset.style.display = 'block'; return; }
        if (j.failed) show(j.failed + ' file(s) had a problem so far. The rest are continuing.');
        setTimeout(tick, 1000);
      })
      .catch(function () { if (++misses > 5) { show('Lost contact with the site. Refresh this page in a moment.'); return; } setTimeout(tick, 2000); });
  }
  tick();
})();
