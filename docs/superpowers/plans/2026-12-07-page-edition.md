# Page « Édition » — plan d'implémentation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal :** transformer la page Commodités en page « Édition » à cinq onglets et ajouter les
fiches éditables Pays, Secteur, Entreprise et Actif au format de la fiche commodité.

**Architecture :** une vue et un gabarit par entité (option 1 de la spec), qui
s'appuient sur un petit module commun `dashboard/edition_cards.py` : une « carte »
= un formulaire ou un formset, une URL POST générique par entité
(`/edition/<entité>/<pk>/<carte>/`), un rendu lecture/édition commun. La fiche commodité
garde ses vues ; seuls ses chemins, son onglet et ses assets CSS/JS changent.

**Tech stack :** Django 6.0 (FBV, ModelForm, formsets), gabarits Django, CSS et JS
natifs, MapLibre GL 4 (CDN unpkg déjà utilisé), pytest-django.

**Spec :** `docs/superpowers/specs/2026-12-07-page-edition-design.md`

## Global Constraints

- Aucun changement de schéma, aucune migration.
- Lecture : `@login_required` + `@require_GET`. Écriture : `@creator_required` +
  `@require_POST` (`dashboard/decorators.py`). Édition visible si
  `user.is_authenticated and user.role == 'CREATOR'`.
- Tout texte visible marqué pour la traduction (msgid français) ; pas de f-string dans
  un message traduit, placeholders `%(nom)s`. Libellés de formulaire via `gettext_lazy`
  (les `verbose_name` des modèles historiques ne sont pas marqués).
- Pas de suppression d'entité principale (Commodity, Sector, Company, Asset, Country)
  depuis les fiches.
- Les flux ne s'éditent pas, **sauf** les émissions CO₂ déclarées de l'entreprise
  (`kind=EMISSION`, `from_company`, `to_environment=True`, `what=Commodity.objects.technical('co2')`).
- `created_by = request.user` sur tout `Ownership` et `Flow` créé.
- Une région infranationale à laquelle un actif est rattaché ne peut pas être supprimée.
- Lignes ≤ 100 caractères, PEP 8, nouveau code en `snake_case`.
- Pas de nouvelle palette ni police : réutiliser les variables de `style.css` et les
  classes `cdash-*`.
- Commande de test : `./venv/Scripts/python -m pytest <cible> -q` depuis la racine.

## Review Focus

1. **Suppression + recréation dans le même envoi** d'une détention (même actif, même
   période) : doit réussir, pas d'erreur de chevauchement fantôme → test en Task 7.
2. **Deux nouvelles lignes de détention qui se chevauchent** dans un même envoi :
   erreur sur la ligne, rien d'enregistré → test en Task 7.
3. **Utilisateur Abonné qui forge un POST** sur une carte : 403, rien de modifié ;
   **carte inconnue** dans l'URL : 404 → tests en Task 2.
4. **Région choisie d'un autre pays** que celui de l'actif : erreur de formulaire, actif
   inchangé → test en Task 8.
5. **Cellule CO₂ vidée** alors qu'il existait deux flux pour la même (année, scope) :
   les deux disparaissent ; valeur saisie : un seul flux reste → tests en Task 6.

---

## Fichiers

| Fichier | Rôle |
|---|---|
| `dashboard/edition_cards.py` (nouveau) | `EditCard`, `CardRejected`, `card_contexts`, `card_post`, `save_formset`, `display_value`, `display_rows`, `display_table`, `can_edit` |
| `dashboard/views_edition.py` (nouveau) | redirections `/edition/` et `/commodites/…`, `EDITION_TABS` |
| `dashboard/views_edit_countries.py`, `views_edit_sectors.py`, `views_edit_companies.py`, `views_edit_assets.py` (nouveaux) | liste, création, fiche, POST de carte par entité |
| `dashboard/forms_edition.py` (nouveau) | formulaires et formsets des quatre fiches |
| `dashboard/services/company_emissions.py` (nouveau) | lecture brute et écriture de la grille CO₂ |
| `dashboard/services/ownerships.py` (nouveau) | enregistrement validé des détentions |
| `dashboard/templates/dashboard/edition/` (nouveau) | `_tabs.html`, `_card.html`, `_fields_card.html`, `_table_card.html`, `create.html`, `<entité>_list.html`, `<entité>_detail.html` |
| `dashboard/static/dashboard/css/edition.css` | renommage de `commodities.css` + styles nouveaux |
| `dashboard/static/dashboard/js/edition.js` (nouveau) | édition en place, confirmations (extraits de `commodities.js`), filtre région, zone sensible, mini-carte |
| `dashboard/tests_edition.py` (nouveau) | tests de toutes les tâches |
| `dashboard/urls.py`, `templates/base.html`, gabarits `commodity_*.html`, `dashboard/views_commodities.py`, `dashboard/testing.py`, `CLAUDE.md`, `locale/en/…` | modifiés |

---

### Task 1 : Coquille « Édition » (URL, redirections, onglets, barre latérale, assets)

**Files :**
- Create : `dashboard/views_edition.py`, `dashboard/templates/dashboard/edition/_tabs.html`,
  `dashboard/static/dashboard/js/edition.js`, `dashboard/tests_edition.py`
- Modify : `dashboard/urls.py`, `templates/base.html:234-241`,
  `dashboard/templates/dashboard/commodity_{list,detail,form}.html`,
  `dashboard/static/dashboard/js/commodities.js` (retrait des blocs extraits)
- Rename : `dashboard/static/dashboard/css/commodities.css` → `edition.css` (`git mv`)

**Interfaces :**
- Produces : `EDITION_TABS = [(key, label_lazy, url_name)]` avec les clés
  `'commodities', 'sectors', 'companies', 'assets', 'countries'` et les noms d'URL
  `dashboard:commodity_list`, `dashboard:sector_list`, `dashboard:company_list`,
  `dashboard:asset_list`, `dashboard:country_list` ; partiel `edition/_tabs.html` qui
  attend `active_tab` (une clé) ; bloc de gabarit `nav_edition` dans `base.html` ;
  `edition.js` qui gère `[data-edit-toggle]`, `[data-edit-cancel]`, `[data-edit-scope]`,
  `button[data-confirm]` et `input[type=checkbox][data-confirm]` (confirmation au
  moment où l'on coche ; décocher si refus).

Tant que les autres listes n'existent pas, les onglets correspondants pointent vers des
vues provisoires : déclarer dès maintenant dans `urls.py` les cinq routes de liste, les
quatre nouvelles renvoyant `views_edition.placeholder` (page « À venir », 200). Les
tâches suivantes les remplacent.

- [ ] **Step 1 : tests qui échouent** (`dashboard/tests_edition.py`, classe
  `EditionShellTests`, un Abonné connecté)

```python
def test_commodity_paths_moved(self):
    self.assertEqual(reverse('dashboard:commodity_list'), '/edition/commodites/')
    self.assertEqual(reverse('dashboard:commodity_detail', args=[7]), '/edition/commodites/7/')

def test_edition_root_redirects_to_commodities(self):
    self.assertRedirects(self.client.get('/edition/'), '/edition/commodites/')

def test_old_commodity_urls_redirect_permanently(self):
    response = self.client.get(f'/commodites/{self.soy.pk}/?lieu=global')
    self.assertEqual(response.status_code, 301)
    self.assertEqual(response['Location'], f'/edition/commodites/{self.soy.pk}/?lieu=global')
    self.assertEqual(self.client.get('/commodites/')['Location'], '/edition/commodites/')

def test_tabs_on_commodity_list(self):
    html = self.client.get(reverse('dashboard:commodity_list')).content.decode()
    for name in ('commodity_list', 'sector_list', 'company_list', 'asset_list', 'country_list'):
        self.assertIn(f'href="{reverse("dashboard:" + name)}"', html)
    self.assertIn('aria-current="page"', html)

def test_sidebar_link_is_edition(self):
    html = self.client.get(reverse('dashboard:index')).content.decode()
    self.assertIn(reverse('dashboard:commodity_list'), html)
    self.assertIn('Édition', html)

def test_detail_loads_edition_assets(self):
    html = self.client.get(reverse('dashboard:commodity_detail', args=[self.soy.pk])).content.decode()
    self.assertIn('dashboard/css/edition.css', html)
    self.assertIn('dashboard/js/edition.js', html)
```

- [ ] **Step 2 : lancer** `./venv/Scripts/python -m pytest dashboard/tests_edition.py -q` →
  échecs (`NoReverseMatch`, 404).
- [ ] **Step 3 : implémenter.** Chemins commodité préfixés `edition/` (noms inchangés) ;
  `path('edition/', RedirectView(pattern_name='dashboard:commodity_list'))` ;
  `re_path(r'^commodites/(?P<rest>.*)$', views_edition.legacy_commodities)` qui renvoie
  `HttpResponsePermanentRedirect('/edition/commodites/' + rest + '?' + query si présente)`
  (GET uniquement). Barre latérale : libellé « Édition », bloc `nav_edition`. Gabarits
  commodité : `nav_edition`, `edition.css`, inclusion de `_tabs.html` en haut de la liste
  avec `active_tab='commodities'`, fil d'Ariane « Édition › Commodités › nom » sur la
  fiche, `edition.js` chargé avant `commodities.js` sur la fiche.
- [ ] **Step 4 : lancer** `pytest dashboard/tests_edition.py dashboard/tests_commodities.py -q`
  → tout passe.
- [ ] **Step 5 : commit** `feat(edition): page Édition à onglets, commodités sous /edition/`

---

### Task 2 : Cartes éditables communes + fiche Pays (champs)

**Files :**
- Create : `dashboard/edition_cards.py`, `dashboard/forms_edition.py`,
  `dashboard/views_edit_countries.py`, gabarits `edition/_card.html`,
  `edition/_fields_card.html`, `edition/_table_card.html`, `edition/create.html`,
  `edition/country_list.html`, `edition/country_detail.html`
- Modify : `dashboard/urls.py`, `dashboard/testing.py`, `dashboard/views_commodities.py`
  (`_can_edit` → `edition_cards.can_edit`), `dashboard/tests_edition.py`

**Interfaces :**
- Produces (`dashboard/edition_cards.py`) :
  - `can_edit(user) -> bool`
  - `EditCard(key: str, title: str, kind: 'fields' | 'table', build: Callable[[obj, data | None], Form | BaseFormSet], save: Callable[[bound, obj, user], None] | None = None)` — namedtuple ; `save=None` → `save_bound`.
  - `class CardRejected(Exception)` : levée par un `save` après avoir attaché ses erreurs
    au formulaire ; annule la transaction.
  - `save_bound(bound, obj, user) -> None` : `form.save()` ou `save_formset(...)`.
  - `save_formset(formset, user) -> None` : suppressions d'abord, puis
    `save(commit=False)` ; `created_by = user` si le modèle a ce champ et que `pk` est vide.
  - `card_post(request, obj, cards: dict[str, EditCard], key: str, render, detail_url: str) -> HttpResponse` :
    404 si `key` inconnue ; `build(obj, request.POST)` ; valide → `save` dans
    `transaction.atomic()` → redirection vers `detail_url + '#card-' + key` ;
    invalide ou `CardRejected` → `render(request, obj_relu_en_base, failed={key: bound})`.
    `render` est la fonction `_render_detail` de l'entité.
  - `card_contexts(request, obj, cards, url_name: str, failed: dict | None = None) -> dict[str, dict]` :
    par clé `{'key', 'title', 'kind', 'form', 'editing', 'action', 'read', 'can_edit'}` ;
    `form` est le formulaire/formset lié en erreur s'il est dans `failed`, sinon
    `build(obj, None)` ; `editing = key in failed` ; `action = reverse(url_name, args=[obj.pk, key])` ;
    `read = display_rows(form)` (fields) ou `display_table(form)` (table).
  - `display_value(form, name) -> str` : valeur **de l'instance** formatée : vide/None →
    `'—'` ; bool → « Oui »/« Non » ; champ à choix → libellé du choix du formulaire ;
    objet → `str()` ; float → `format_factor` (de `forms_commodities`) ; date → `date_format`.
  - `display_rows(form) -> list[dict(label, value)]` (champs visibles) ;
    `display_table(formset) -> dict(headers: list[str], rows: list[list[str]])`
    (formulaires initiaux, sans `id`/`DELETE`).
- Produces (`dashboard/testing.py`) : `formset_data(prefix, rows, initial=0) -> dict`
  (formulaire de gestion + `prefix-i-champ`).
- Produces (gabarits) : `edition/_card.html` attend `card` (un élément de
  `card_contexts`) et rend une `section.cdash-card#card-<key>` avec ✎ si `can_edit`,
  lecture `data-read-only`, édition `data-edit-only`, barre Annuler / Enregistrer ;
  `table` : ligne vide finale d'ajout, case Supprimer portant `data-confirm` si le
  formulaire a un attribut `delete_confirm`. `edition/create.html` attend `form`,
  `title`, `action`, `cancel_url`, `active_tab`.
- Produces (URL) : `country_list` `/edition/pays/`, `country_create`
  `/edition/pays/nouveau/`, `country_detail` `/edition/pays/<pk>/`, `country_card`
  `/edition/pays/<pk>/<slug:card>/`.

Cartes Pays de cette tâche (clés d'URL) : `identite` (`name`), `gouvernance`
(`water_ownership`, `land_ownership`, `water_Governance`, `land_Governance`),
`restauration` (`restoration_cost_m2`, `restoration_cost_source`), `pertes`
(les trois `biodiversity_loss_*`). Liste : nom, nb de régions, nb d'actifs (annotate),
recherche `?q=`. Création : `name` + `water_ownership` + `land_ownership` (champs requis).

- [ ] **Step 1 : tests qui échouent** (`CountrySheetTests`)

```python
def test_list_shows_counts_and_filters(self):  # Abonné ; ?q=fra → France seule, compteurs 1 région / 1 actif
def test_detail_read_only_for_subscriber(self):
    # 200, 'card-gouvernance' présent, pas de bouton data-edit-toggle
def test_card_post_forbidden_for_subscriber(self):
    response = self.client.post(reverse('dashboard:country_card', args=[self.fr.pk, 'pertes']), {...})
    self.assertEqual(response.status_code, 403)
def test_unknown_card_404(self):  # Créateur, carte 'nimporte' → 404
def test_creator_updates_losses(self):
    response = self.client.post(url('pertes'), {'biodiversity_loss_agriculture': '12.5',
        'biodiversity_loss_urbanization': '0', 'biodiversity_loss_mining': '3'})
    self.assertRedirects(response, detail + '#card-pertes', fetch_redirect_response=False)
    self.fr.refresh_from_db(); self.assertEqual(self.fr.biodiversity_loss_agriculture, 12.5)
def test_invalid_post_reopens_card(self):
    response = self.client.post(url('pertes'), {'biodiversity_loss_agriculture': 'abc', ...})
    self.assertEqual(response.status_code, 200)
    self.assertContains(response, 'id="card-pertes"')
    self.assertContains(response, 'data-editing="true"')
    self.fr.refresh_from_db(); self.assertEqual(self.fr.biodiversity_loss_agriculture, 0)
def test_create_country(self):  # POST valide → redirection fiche ; nom vide → 200 + erreur
def test_display_value_formats(self):  # unitaire : bool, choix, None → '—'
```

- [ ] **Step 2 : lancer** → échecs.
- [ ] **Step 3 : implémenter** `edition_cards.py`, `CountryIdentityForm`,
  `CountryGovernanceForm`, `CountryRestorationForm`, `CountryLossForm` (ModelForms,
  libellés `gettext_lazy`), les vues Pays (`country_list`, `country_create`,
  `country_detail`, `country_card`, `_render_detail(request, country, failed=None)`), les
  gabarits. Fiche : grille `cdash-grid`, colonne gauche identite/gouvernance/restauration,
  droite pertes ; chaque carte dans son propre `<form>` (`data-edit-scope`).
- [ ] **Step 4 : lancer** `pytest dashboard/tests_edition.py -q` → passe.
- [ ] **Step 5 : commit** `feat(edition): cartes éditables communes et fiche pays`

---

### Task 3 : Pays — régions infranationales et actifs du pays

**Files :** Modify `dashboard/forms_edition.py`, `dashboard/views_edit_countries.py`,
`edition/country_detail.html`, `dashboard/tests_edition.py`

**Interfaces :**
- Consumes : Task 2 (`EditCard`, `_card.html`, `formset_data`).
- Produces : `RegionFormSet` (inline Country → SubnationalRegion, champs `name`,
  `restoration_cost_m2`, `Mean_X`, `Mean_Y`, `extra=1`, `can_delete=True`), carte
  `regions`. Chaque formulaire initial reçoit `delete_confirm` (traduit, avec le nombre
  de flux `from_region`/`to_region` et de facteurs régionaux qui partiront).

`RegionFormSet.clean()` : pour chaque formulaire coché « Supprimer » dont la région a
≥ 1 actif rattaché, `ValidationError` (non-form) :
« %(n)s actif(s) sont rattachés à la région « %(name)s » ; rattachez-les ailleurs
d'abord. » (`ngettext`). Carte lecture seule « Actifs du pays » : 20 premiers actifs
(nom → fiche actif, type, région), lien « Voir tous » vers `asset_list?pays=<pk>`
(URL écrite en dur via `{% url 'dashboard:asset_list' %}?pays=` ; la vue arrive en Task 8).

- [ ] **Step 1 : tests qui échouent** (`CountryRegionTests`)

```python
def test_add_and_rename_regions(self):  # formset_data('regions', …) → 2 régions, renommage persisté
def test_delete_region_without_assets(self):  # supprimée ; ses CharacterizationFactor régionaux aussi
def test_delete_region_with_asset_refused(self):
    response = self.client.post(url('regions'), formset_data('regions', [
        {'id': self.idf.pk, 'name': 'IDF', 'restoration_cost_m2': '0', 'Mean_X': '0',
         'Mean_Y': '0', 'DELETE': 'on'}], initial=1))
    self.assertEqual(response.status_code, 200)
    self.assertTrue(SubnationalRegion.objects.filter(pk=self.idf.pk).exists())
    self.assertTrue(Asset.objects.filter(pk=self.usine.pk).exists())
    self.assertContains(response, 'rattachez-les ailleurs')
def test_country_assets_listed(self):  # nom de l'actif et lien vers sa fiche (après Task 8 : reverse asset_detail)
```

- [ ] **Step 2 : lancer** → échecs.
- [ ] **Step 3 : implémenter.**
- [ ] **Step 4 : lancer** `pytest dashboard/tests_edition.py -q` → passe.
- [ ] **Step 5 : commit** `feat(edition): régions et actifs sur la fiche pays`

---

### Task 4 : Fiche Secteur

**Files :** Create `dashboard/views_edit_sectors.py`, `edition/sector_list.html`,
`edition/sector_detail.html` ; Modify `forms_edition.py`, `urls.py`, `tests_edition.py`,
`edition.css`

**Interfaces :**
- Consumes : Task 2.
- Produces : URL `sector_list` `/edition/secteurs/`, `sector_create`
  `/edition/secteurs/nouveau/`, `sector_detail` `/edition/secteurs/<pk>/`, `sector_card`
  `/edition/secteurs/<pk>/<slug:card>/`. Cartes : `identite` (`name`, `NACE_code`),
  `credit` (`SectorCreditProfile` : `pd_baseline`, `ebitda_margin`,
  `ebitda_volatility`, `carbon_pass_through`, `source`, `reference`),
  `sous-secteurs` (inline Sector → SubSector : `name`, `NACE_code`, les 6 champs de
  dépendance). Réutiliser `DEPENDENCY_LABELS` / `DEPENDENCY_ORDER` de
  `forms_commodities` pour les choix traduits et les points 1–5.

Carte `credit` : `build` lie le formulaire à `sector.credit_profile` s'il existe, sinon
à `SectorCreditProfile(sector=sector)` ; lecture « Aucun profil de crédit. » quand
absent. Carte `sous-secteurs` : gabarit propre (pas `_table_card`) pour afficher les
dépendances en points en lecture ; en édition, un `select` par dépendance.
`delete_confirm` d'un sous-secteur : nombre de lignes `Company_Revenue_Sector`
supprimées. Carte lecture seule « Entreprises rattachées » : entreprises distinctes
ayant un `Company_Revenue_Sector` sur un sous-secteur du secteur, liens vers
`company_detail` (Task 5 ; écrire le lien avec `{% url %}` une fois la route déclarée —
déclarer les routes Entreprise vers `views_edition.placeholder` si Task 5 n'est pas faite).
Liste : nom, NACE, nb de sous-secteurs, profil de crédit Oui/Non.

- [ ] **Step 1 : tests qui échouent** (`SectorSheetTests`)

```python
def test_list_columns(self):  # 'Agriculture', '2 ' sous-secteurs, 'Non'
def test_credit_profile_created_on_first_save(self):
    self.client.post(url('credit'), {'pd_baseline': '0.02', 'ebitda_margin': '0.1',
        'ebitda_volatility': '0.2', 'carbon_pass_through': '0.3', 'source': 'NGFS', 'reference': ''})
    self.assertEqual(SectorCreditProfile.objects.get(sector=self.sector).pd_baseline, 0.02)
def test_credit_profile_updated_not_duplicated(self):  # 2ᵉ POST → toujours 1 profil
def test_subsector_dependencies_saved(self):  # Water_dependency 'H' persisté
def test_subsector_invalid_choice_reopens(self):  # 'XX' → 200, data-editing="true"
def test_linked_companies_listed(self):  # nom de l'entreprise ayant un CA sur un sous-secteur
def test_create_sector(self):  # nominal + nom vide
```

- [ ] **Step 2 : lancer** → échecs.
- [ ] **Step 3 : implémenter.**
- [ ] **Step 4 : lancer** `pytest dashboard/tests_edition.py -q` → passe.
- [ ] **Step 5 : commit** `feat(edition): fiche secteur`

---

### Task 5 : Fiche Entreprise — identité, salariés, politiques, CA

**Files :** Create `dashboard/views_edit_companies.py`, `edition/company_list.html`,
`edition/company_detail.html` ; Modify `forms_edition.py`, `urls.py`, `tests_edition.py`

**Interfaces :**
- Consumes : Task 2.
- Produces : URL `company_list` `/edition/entreprises/`, `company_create`
  `/edition/entreprises/nouvelle/`, `company_detail` `/edition/entreprises/<pk>/`,
  `company_card` `/edition/entreprises/<pk>/<slug:card>/`. `CARDS` du module (Tasks 6 et
  7 y ajoutent `emissions` et `actifs`). Cartes :
  - `identite` : `name`, `description`, `isin`, `ticker` ;
  - `salaries` : inline `ESG_data` (`year`, `employees_number`) ;
  - `politiques` : inline `Company_Policy` (`policy_level`, `policy_date`, `comment`),
    `policy_level` en `ModelChoiceField` groupé par « type › sous-catégorie »
    (`optgroup`) ;
  - `chiffre-affaires` : inline `Company_Revenue` (`year`, `revenue`, `evic`, `ebitda`,
    `currency`) ; `currency` en `ChoiceField` des `Currency.code` triés, la valeur
    courante de l'instance ajoutée aux choix si absente ;
  - `ca-sous-secteurs` : inline `Company_Revenue_Sector` (`year`, `subsector`, `revenue`),
    `subsector` groupé par secteur.

Les doublons `(company, year)` d'`ESG_data` et `(company, policy_level)` de
`Company_Policy` doivent produire une erreur de formset (`validate_unique` des formsets
inline Django le fait si `company` est l'objet parent : vérifier par le test).
Liste : nom, ISIN, ticker, nb d'actifs détenus en cours
(`Ownership.objects.valid_in(None)`), dernier exercice de CA (`Max('company_revenue__year')`).

- [ ] **Step 1 : tests qui échouent** (`CompanySheetTests`)

```python
def test_list_columns(self):  # ISIN, '1' actif en cours, '2024'
def test_identity_saved(self):
def test_revenue_row_added_with_currency(self):  # currency 'EUR' (Currency créée en setUp)
def test_revenue_keeps_unknown_currency(self):  # instance currency 'XYZ' → option 'XYZ' présente dans la page
def test_employees_duplicate_year_rejected(self):  # deux lignes 2024 → 200, rien enregistré
def test_policy_duplicate_level_rejected(self):
def test_revenue_by_subsector_saved(self):
def test_create_company(self):  # nominal + nom vide
```

- [ ] **Step 2 : lancer** → échecs.
- [ ] **Step 3 : implémenter.** Colonne gauche : identite, salaries, politiques ;
  droite : chiffre-affaires, ca-sous-secteurs (+ emplacements des cartes des Tasks 6–7).
  Lien simple « Carte des flux » vers `{% url 'dashboard:flow_map' %}` (la page ne
  prend pas d'entreprise en paramètre).
- [ ] **Step 4 : lancer** `pytest dashboard/tests_edition.py -q` → passe.
- [ ] **Step 5 : commit** `feat(edition): fiche entreprise (identité, salariés, politiques, CA)`

---

### Task 6 : Grille des émissions CO₂ déclarées

**Files :** Create `dashboard/services/company_emissions.py` ; Modify
`dashboard/forms_edition.py`, `dashboard/views_edit_companies.py`,
`edition/company_detail.html`, `edition.css`, `dashboard/tests_edition.py`

**Interfaces :**
- Consumes : Task 5 (`CARDS`, `_render_detail`), `make_declared_emission`
  (`dashboard/testing.py`), `declared_emissions` (`services/flows.py`).
- Produces :
  - `raw_emissions(company) -> dict[int, dict[str, float]]` : `{année: {scope: somme}}`,
    tous scopes (`FlowScope` values), sans `resolve_scopes`, années croissantes.
  - `save_emissions(company, values: dict[int, dict[str, float | None]], user) -> None` :
    atomique ; par (année, scope) : `None` → supprime tous les flux concernés ; valeur →
    s'il y a exactement un flux, mise à jour de `quantity` (source/référence gardées) ;
    s'il y en a plusieurs, suppression puis création d'un seul ; sinon création
    (`created_by=user`). `full_clean()` avant chaque `save()`.
  - `EmissionGridForm(company, data=None)` : un champ décimal facultatif par cellule,
    nommés `y<rang>-year` et `y<rang>-<scope_index>` (rang = ligne, dont une ligne vide
    d'ajout) ; `cleaned_data['values']` au format de `save_emissions` ; année requise
    dès qu'une cellule de la ligne est remplie ; deux lignes de même année → erreur ;
    valeur négative → erreur.
  - Carte `emissions` (`kind='fields'` mais gabarit propre dans `company_detail.html`) ;
    `save = lambda form, company, user: save_emissions(company, form.cleaned_data['values'], user)`.

Colonnes, dans cet ordre : Scope 1, Scope 2, Scope 1+2, Scope 3, Scope 1+2+3, Non défini
(`FlowScope.choices`), unité tCO₂e. Aide sous la grille (traduite) : « La page ESG
retient les scopes 1 et 2 détaillés s'ils existent, sinon le Scope 1+2, plus le Scope 3 ;
un total 1+2+3 ou non défini ne compte que s'il est seul. »

- [ ] **Step 1 : tests qui échouent** (`CompanyEmissionTests`)

```python
def test_raw_emissions_keep_all_scopes(self):
    make_declared_emission(company=c, year=2023, scope='Scope 1', value=10)
    make_declared_emission(company=c, year=2023, scope='Scope 1+2', value=30)
    self.assertEqual(raw_emissions(c), {2023: {'Scope 1': 10.0, 'Scope 1+2': 30.0}})
def test_save_creates_and_is_read_by_esg(self):
    save_emissions(c, {2024: {'Scope 1': 5.0, 'Scope 3': 7.0}}, user)
    self.assertEqual(declared_emissions(c), {2024: {'Scope 1': 5.0, 'Scope 3': 7.0}})
    self.assertEqual(Flow.objects.get(scope='Scope 1').created_by, user)
def test_empty_cell_deletes_duplicates(self):  # 2 flux (2023, Scope 1) + None → 0 flux
def test_value_merges_duplicates(self):  # 2 flux + 12.0 → 1 flux, quantity 12.0
def test_single_flow_updated_keeps_source(self):  # source 'CDP' conservée
def test_other_flows_untouched(self):  # make_production / flux EMISSION d'un actif inchangés
def test_grid_post_via_card(self):  # POST company_card 'emissions' → redirection, flux créés
def test_grid_rejects_duplicate_year_and_negative(self):  # 200, data-editing="true", rien créé
```

- [ ] **Step 2 : lancer** → échecs.
- [ ] **Step 3 : implémenter.**
- [ ] **Step 4 : lancer** `pytest dashboard/tests_edition.py dashboard/tests.py -q -k "esg or emission or Edition or Sheet"` → passe.
- [ ] **Step 5 : commit** `feat(edition): grille des émissions CO₂ déclarées`

---

### Task 7 : Détentions (service + carte « Actifs détenus »)

**Files :** Create `dashboard/services/ownerships.py` ; Modify `forms_edition.py`,
`views_edit_companies.py`, `edition/company_detail.html`, `tests_edition.py`

**Interfaces :**
- Consumes : Task 2 (`CardRejected`), Task 5.
- Produces :
  - `OwnershipFormSet` : inline Company → Ownership (`asset`, `share`, `start_year`,
    `end_year`, `description`) **et** `AssetOwnershipFormSet` : inline Asset → Ownership
    (`company`, mêmes autres champs). Leurs formulaires **ne lancent pas**
    `Ownership.clean()` pendant `is_valid()` (sinon une suppression + recréation dans le
    même envoi échoue contre l'état de la base) : seules les validations de champ et les
    contraintes `CheckConstraint` s'appliquent à ce stade.
  - `save_ownerships(formset, user) -> None` : à appeler dans une transaction ;
    supprime les lignes cochées, puis pour chaque ligne modifiée puis chaque ligne
    nouvelle : `created_by=user` si nouvelle, `instance.full_clean()`, `save()`. Sur
    `ValidationError` : `form.add_error(None, e)` sur la ligne fautive puis
    `raise CardRejected`.
  - Carte `actifs` de l'entreprise (`save = lambda fs, obj, user: save_ownerships(fs, user)`),
    colonne « Actif » avec lien vers `asset_detail` en lecture (route déclarée en Task 8 ;
    `views_edition.placeholder` en attendant), part affichée via `share_label`.

- [ ] **Step 1 : tests qui échouent** (`OwnershipCardTests`)

```python
def test_add_ownership(self):  # share '0.5', start 2020 → créée, created_by = créateur
def test_delete_and_recreate_same_period_in_one_post(self):
    # existant (asset, 2020–None, 1.0) coché DELETE + nouvelle ligne (asset, 2020–None, 1.0)
    # → 302, une seule détention, nouvelle pk
def test_two_new_overlapping_rows_rejected(self):
    # deux lignes nouvelles même actif 2020–None → 200, message de chevauchement, 0 détention
def test_share_overflow_with_other_company_rejected(self):
    # autre entreprise détient 0.7 → ligne 0.5 refusée, message 'dépasse 100'
def test_years_order_rejected(self):  # start 2025, end 2020 → 200, rien enregistré
```

- [ ] **Step 2 : lancer** → échecs.
- [ ] **Step 3 : implémenter.**
- [ ] **Step 4 : lancer** `pytest dashboard/tests_edition.py dashboard/tests_ownership.py -q` → passe.
- [ ] **Step 5 : commit** `feat(edition): détentions éditables sur la fiche entreprise`

---

### Task 8 : Fiche Actif

**Files :** Create `dashboard/views_edit_assets.py`, `edition/asset_list.html`,
`edition/asset_detail.html` ; Modify `forms_edition.py`, `urls.py`, `edition.js`,
`edition.css`, `tests_edition.py`

**Interfaces :**
- Consumes : Task 2, Task 7 (`AssetOwnershipFormSet`, `save_ownerships`).
- Produces : URL `asset_list` `/edition/actifs/` (`?q=`, `?pays=<pk>`, `?page=`),
  `asset_create` `/edition/actifs/nouveau/`, `asset_detail` `/edition/actifs/<pk>/`,
  `asset_card` `/edition/actifs/<pk>/<slug:card>/`. Cartes :
  - `identite` : `name`, `description`, `type` ;
  - `localisation` : `latitude`, `longitude`, `country`, `subnational_region` ;
    `AssetLocationForm.clean()` : région d'un autre pays → erreur sur
    `subnational_region` (« Cette région n'appartient pas au pays choisi. ») ;
    les `<option>` de région portent `data-country="<pk>"` ;
  - `zone-sensible` : `near_sensitive_zone`, `sensitive_zone_type`,
    `sensitive_zone_name`, `sensitive_zone_area_ha` ;
  - `dependances` : `risk_water`, `risk_pollination`, `risk_soil_quality`,
    `risk_carbon_sequestration`, `risk_water_purification`, `risk_pest_control` ;
  - `aleas` : `risk_water_stress`, `risk_wildfire`, `risk_cyclone`, `risk_drought`,
    `risk_flood`, `risk_coastal_inundation`, `risk_heatwave`,
    `risk_temperature_variation`, `risk_precipitation_variation` ;
    pour ces deux cartes : `min_value=0`, `max_value=5`, lecture en jauge 0–5 ;
  - `detenteurs` : `AssetOwnershipFormSet`, `save_ownerships`.
  - Création : `AssetCreateForm` = `name`, `type`, `description`, `latitude`,
    `longitude`, `country`, `subnational_region` (même validation de région).
- `edition.js` ajoute : filtrage des options de région selon le pays
  (`select[data-region-for]`), masquage des champs de zone sensible quand la case est
  décochée, mini-carte MapLibre en lecture dans `#asset-minimap[data-lat][data-lng]`
  (style `mapStyleFor(activeMapStyleName())` de `main.js`, marqueur, zoom 6, repli
  textuel si `maplibregl` absent, comme `flow_map_blocks.js:449-470`). La fiche charge
  `maplibre-gl@4` (CSS + JS, mêmes URL que `flow_map.html`).

Liste : nom, type, pays, région, nb de détenteurs en cours ; filtre pays en `select`
auto-soumis ; `Paginator` à 50 ; les paramètres `q`/`pays` sont conservés dans les
liens de pagination. Remplacer les `placeholder` de Task 3/7 par les vrais liens.

- [ ] **Step 1 : tests qui échouent** (`AssetSheetTests`)

```python
def test_list_paginated_by_50(self):  # 51 actifs → page 1 : 50 lignes, lien '?page=2'
def test_list_filtered_by_country_keeps_filter_in_pagination(self):
def test_location_saved(self):
def test_region_of_other_country_rejected(self):
    # pays FR, région d'Espagne → 200, message, actif inchangé
def test_risk_out_of_range_rejected(self):  # risk_flood '6' → 200
def test_holders_card_reuses_ownership_rules(self):  # chevauchement refusé depuis la fiche actif
def test_create_asset_requires_coordinates(self):  # sans latitude → 200 ; complet → 302
def test_minimap_container_present(self):  # 'id="asset-minimap"' avec data-lat
```

- [ ] **Step 2 : lancer** → échecs.
- [ ] **Step 3 : implémenter.**
- [ ] **Step 4 : lancer** `pytest dashboard/tests_edition.py -q` → passe.
- [ ] **Step 5 : commit** `feat(edition): fiche actif`

---

### Task 9 : Traductions, documentation, vérification complète

**Files :** Modify `locale/en/LC_MESSAGES/django.po|.mo`, `djangojs.po|.mo`, `CLAUDE.md`

- [ ] **Step 1 :** retirer `views_edition.placeholder` et sa route s'il ne sert plus ;
  `grep -rn placeholder dashboard/urls.py` → rien.
- [ ] **Step 2 :** `makemessages` (django puis djangojs) avec les options de CLAUDE.md
  §5, traduire en anglais chaque nouvelle entrée vide ou `fuzzy`, `compilemessages`.
  Vérifier : `grep -c '^msgstr ""$' locale/en/LC_MESSAGES/django.po` ne dépasse pas sa
  valeur avant la tâche (seul l'en-tête vide est attendu).
- [ ] **Step 3 :** `CLAUDE.md` : page `/edition/` (onglets, fiches) à la place de
  `/commodites/` dans §4, `tests_edition.py` dans §3 et §6.
- [ ] **Step 4 :** suite complète `./venv/Scripts/python -m pytest -q` → 0 échec.
- [ ] **Step 5 :** lancer `runserver`, ouvrir `/edition/` avec un Créateur, passer par les
  cinq onglets, éditer une carte par fiche, vérifier en anglais (drapeau) ; noter tout
  défaut visuel et le corriger.
- [ ] **Step 6 : commit** `chore(edition): traductions et documentation`
