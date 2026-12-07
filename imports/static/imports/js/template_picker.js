/* Modale de choix des feuilles du template (imports/index.html).
 * Le lien « Télécharger le template » ouvre la modale ; les cases sont
 * regroupées par catégorie, avec une case de groupe à trois états. */
(function () {
  'use strict';

  var opener = document.getElementById('template-open');
  var dialog = document.getElementById('template-dialog');
  if (!opener || !dialog || typeof dialog.showModal !== 'function') return;

  var form = document.getElementById('template-form');
  var submit = document.getElementById('template-submit');
  var groups = dialog.querySelectorAll('[data-sheet-group]');

  function sheetBoxes(scope) {
    return scope.querySelectorAll('input[name="sheets"]');
  }

  function refresh() {
    groups.forEach(function (group) {
      var boxes = sheetBoxes(group);
      var checked = 0;
      boxes.forEach(function (box) { if (box.checked) checked += 1; });
      var toggle = group.querySelector('[data-group-toggle]');
      toggle.checked = checked === boxes.length;
      toggle.indeterminate = checked > 0 && checked < boxes.length;
    });
    submit.disabled = !form.querySelector('input[name="sheets"]:checked');
  }

  function setAll(scope, value) {
    sheetBoxes(scope).forEach(function (box) { box.checked = value; });
    refresh();
  }

  opener.addEventListener('click', function (event) {
    event.preventDefault();
    dialog.showModal();
  });

  dialog.addEventListener('change', function (event) {
    var toggle = event.target.closest('[data-group-toggle]');
    if (toggle) {
      setAll(toggle.closest('[data-sheet-group]'), toggle.checked);
    } else {
      refresh();
    }
  });

  dialog.querySelectorAll('[data-check-all]').forEach(function (button) {
    button.addEventListener('click', function () {
      setAll(form, button.dataset.checkAll === 'true');
    });
  });

  dialog.querySelectorAll('[data-dialog-close]').forEach(function (button) {
    button.addEventListener('click', function () { dialog.close(); });
  });

  // Clic sur le fond de la modale : fermeture.
  dialog.addEventListener('click', function (event) {
    if (event.target === dialog) dialog.close();
  });

  // Le téléchargement part avec la soumission ; la page reste en place.
  form.addEventListener('submit', function () {
    setTimeout(function () { dialog.close(); }, 0);
  });

  refresh();
})();
