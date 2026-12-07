/* Page Édition : édition en place des cartes (✎ / Annuler), confirmations avant
   suppression, régions filtrées par pays, champs de zone sensible et mini-carte de
   l'actif. Commun à toutes les fiches. JS natif, chargé en defer. */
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
    // Une carte (mini-carte) rendue dans un bloc masqué se redimensionne au retour.
    if (!editing) { window.dispatchEvent(new Event('resize')); }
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
  // ── Filtres des listes : envoi au choix d'une liste déroulante ──────────
  // Le bouton reste dans la page (masqué) : la touche Entrée de la recherche en dépend.
  document.querySelectorAll('form[data-autosubmit]').forEach(function (form) {
    var button = form.querySelector('[data-autosubmit-button]');
    if (button) { button.classList.add('visually-hidden'); }
    form.addEventListener('change', function (event) {
      if (event.target.tagName === 'SELECT') { form.submit(); }
    });
  });

  // ── Région filtrée par pays (fiche et création d'actif) ─────────────────
  function filterRegions(regionSelect) {
    var form = regionSelect.form;
    var country = form && form.querySelector(
      'select[name="' + regionSelect.getAttribute('data-region-for') + '"]');
    if (!country) { return; }
    Array.prototype.forEach.call(regionSelect.options, function (option) {
      var owner = option.getAttribute('data-country');
      option.hidden = owner !== null && owner !== country.value;
    });
    var groups = regionSelect.querySelectorAll('optgroup');
    Array.prototype.forEach.call(groups, function (group) {
      group.hidden = !group.querySelector('option:not([hidden])');
    });
    var selected = regionSelect.options[regionSelect.selectedIndex];
    if (selected && selected.hidden) { regionSelect.value = ''; }
  }

  document.querySelectorAll('select[data-region-for]').forEach(function (regionSelect) {
    filterRegions(regionSelect);
    var form = regionSelect.form;
    if (!form) { return; }
    form.addEventListener('change', function (event) {
      if (event.target.name === regionSelect.getAttribute('data-region-for')) {
        filterRegions(regionSelect);
      }
    });
    form.addEventListener('reset', function () {
      setTimeout(function () { filterRegions(regionSelect); }, 0);
    });
  });

  // ── Champs dépendants d'une case (zone sensible) ────────────────────────
  function syncDependents(form, name) {
    var box = form.querySelector('input[type="checkbox"][name="' + name + '"]');
    if (!box) { return; }
    form.querySelectorAll('[data-depends-on="' + name + '"]').forEach(function (field) {
      var wrapper = field.closest('.cdash-field') || field;
      wrapper.hidden = !box.checked;
    });
  }

  document.querySelectorAll('[data-depends-on]').forEach(function (field) {
    var form = field.form;
    var name = field.getAttribute('data-depends-on');
    if (!form || form.hasAttribute('data-depends-bound')) { return; }
    form.setAttribute('data-depends-bound', '');
    syncDependents(form, name);
    form.addEventListener('change', function (event) {
      if (event.target.name === name) { syncDependents(form, name); }
    });
    form.addEventListener('reset', function () {
      setTimeout(function () { syncDependents(form, name); }, 0);
    });
  });

  // ── Mini-carte de l'actif (lecture) ─────────────────────────────────────
  var MINIMAP_ZOOM = 6;

  function initMinimap() {
    var node = document.getElementById('asset-minimap');
    if (!node) { return; }
    var lat = parseFloat(node.getAttribute('data-lat'));
    var lng = parseFloat(node.getAttribute('data-lng'));
    var ready = typeof maplibregl !== 'undefined' && typeof mapStyleFor === 'function';
    if (!ready || isNaN(lat) || isNaN(lng)) {
      node.hidden = true;
      var fallback = document.getElementById('asset-minimap-fallback');
      if (fallback) { fallback.hidden = false; }
      return;
    }
    var map = new maplibregl.Map({
      container: node,
      style: mapStyleFor(activeMapStyleName()),
      center: [lng, lat],
      zoom: MINIMAP_ZOOM,
      interactive: false,
      attributionControl: { compact: true },
    });
    new maplibregl.Marker({ color: getComputedStyle(document.documentElement)
      .getPropertyValue('--color-primary').trim() || undefined })
      .setLngLat([lng, lat]).addTo(map);
    // Attribution repliée : sinon elle couvre une bonne part de la mini-carte.
    map.on('load', function () {
      var attrib = node.querySelector('.maplibregl-ctrl-attrib');
      if (attrib) { attrib.classList.remove('maplibregl-compact-show'); }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initMinimap);
  } else {
    initMinimap();
  }
})();
