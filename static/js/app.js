// Small shared behaviours: dialogs, confirm prompts, ID box tidy-up.
(function () {
  document.querySelectorAll('[data-open]').forEach(function (b) {
    b.addEventListener('click', function () {
      var d = document.getElementById(b.getAttribute('data-open'));
      if (d && d.showModal) { d.showModal(); var f = d.querySelector('input'); if (f) f.focus(); }
    });
  });
  document.querySelectorAll('[data-close]').forEach(function (b) {
    b.addEventListener('click', function () { b.closest('dialog').close(); });
  });
  document.querySelectorAll('dialog').forEach(function (d) {
    d.addEventListener('click', function (e) { if (e.target === d) d.close(); });
  });
  document.querySelectorAll('form[data-confirm]').forEach(function (f) {
    f.addEventListener('submit', function (e) { if (!window.confirm(f.getAttribute('data-confirm'))) e.preventDefault(); });
  });
  document.querySelectorAll('.idinput').forEach(function (i) {
    i.addEventListener('input', function () { i.value = i.value.replace(/[\s-]+/g, ''); });
    i.addEventListener('paste', function () { setTimeout(function () { i.value = i.value.replace(/[\s-]+/g, ''); }, 0); });
  });
  // never let a double click submit a form twice
  document.querySelectorAll('form').forEach(function (f) {
    f.addEventListener('submit', function () {
      if (f.dataset.sent) return;
      f.dataset.sent = '1';
      setTimeout(function () { delete f.dataset.sent; }, 4000);
    });
  });
})();

// Hold navigation just long enough for the verification handoff to paint.
document.querySelectorAll('form[data-verify]').forEach(form => {
  const button = form.querySelector('button');
  const original = button.textContent;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
  let curtain;
  let pending;

  form.addEventListener('submit', event => {
    if (event.defaultPrevented || !form.querySelector('.idinput').value.trim()) return;
    if (form.hasAttribute('aria-busy')) {
      event.preventDefault();
      return;
    }

    try { sessionStorage.setItem('certify.lookup', String(Date.now())); } catch {}
    form.setAttribute('aria-busy', 'true');
    button.textContent = 'Checking…';
    if (reducedMotion.matches) return;

    event.preventDefault();
    curtain = document.createElement('div');
    curtain.className = 'lookup-curtain';
    curtain.setAttribute('role', 'status');
    const label = document.createElement('span');
    label.textContent = 'Checking certificate';
    curtain.append(label);
    document.body.append(curtain);
    pending = window.setTimeout(() => HTMLFormElement.prototype.submit.call(form), 300);
  });

  window.addEventListener('pageshow', () => {
    window.clearTimeout(pending);
    curtain?.remove();
    form.removeAttribute('aria-busy');
    button.textContent = original;
  });
});
