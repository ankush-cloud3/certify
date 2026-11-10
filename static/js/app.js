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
