/* Page Édition : édition en place des cartes (✎ / Annuler) et confirmations avant
   suppression. Commun à toutes les fiches. JS natif, chargé en defer. */
(function () {
  'use strict';

  // ── Confirmation avant suppression ──────────────────────────────────────
  document.addEventListener('click', function (event) {
    var button = event.target.closest('button[data-confirm]');
    if (button && !window.confirm(button.getAttribute('data-confirm'))) {
      event.preventDefault();
    }
  });

  // Case « Supprimer » d'une ligne : confirmation au moment où on la coche.
  document.addEventListener('change', function (event) {
    var box = event.target;
    if (!box.matches('input[type="checkbox"][data-confirm]') || !box.checked) { return; }
    if (!window.confirm(box.getAttribute('data-confirm'))) { box.checked = false; }
  });

  // ── Édition en place ────────────────────────────────────────────────────
  function editScope(button) {
    var target = button.getAttribute('data-edit-target');
    return target ? document.getElementById(target) : button.closest('[data-edit-scope]');
  }

  function setEditing(scope, editing) {
    if (!scope) { return; }
    scope.setAttribute('data-editing', editing ? 'true' : 'false');
    if (editing) {
      var first = scope.querySelector('[data-edit-only] input, [data-edit-only] select, '
        + '[data-edit-only] textarea');
      if (first) { first.focus(); }
    }
  }

  document.addEventListener('click', function (event) {
    var toggle = event.target.closest('[data-edit-toggle]');
    if (toggle) {
      setEditing(editScope(toggle), true);
      return;
    }
    var cancel = event.target.closest('[data-edit-cancel]');
    if (cancel) {
      var scope = cancel.closest('[data-edit-scope]');
      if (scope && scope.tagName === 'FORM') { scope.reset(); }
      setEditing(scope, false);
    }
  });
})();
