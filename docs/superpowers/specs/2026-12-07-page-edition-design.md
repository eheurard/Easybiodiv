# Page « Édition » : fiches commodité, secteur, entreprise, actif, pays

Date : 2026-12-07 · Statut : à valider

## 1. Intention

La page `/commodites/` permet déjà de consulter et d'éditer une commodité sur une fiche
en tableau de bord : colonne gauche (identité), colonne droite (données métier), cartes
qui basculent en édition avec ✎ / Annuler. Les autres données de référence (entreprises,
actifs, pays, secteurs) ne s'éditent aujourd'hui que par l'import Excel, la Carte des flux
(création seulement) ou la console `/admin` réservée aux superusers : un Créateur n'a
aucun écran pour corriger une valeur.

On généralise la page Commodités en une page **Édition** : un sélecteur à cinq boutons
(Commodités, Secteurs, Entreprises, Actifs, Pays) bascule entre cinq listes, chacune
ouvrant une fiche au même format que la fiche commodité, adaptée aux données de
l'entité.

## 2. Objectifs, non-objectifs, anti-objectifs

**Objectifs**
- Une fiche par entité, lecture pour tout utilisateur connecté, édition pour les
  Créateurs (`role == 'CREATOR'`), comme la fiche commodité.
- **Tout est éditable sauf les flux** : champs propres et relations (CA, détentions,
  politiques, sous-secteurs, régions…).
- Exception assumée : les **émissions de CO₂ déclarées** de l'entreprise (flux
  EMISSION entreprise → milieu, commodité `co2`, lus par la page ESG) s'éditent sur la
  fiche entreprise.
- Création d'une nouvelle entité depuis chaque liste (bouton « Nouveau… »).

**Non-objectifs**
- Édition des autres flux (PRODUCTION, SUPPLY, CONSUMPTION, WASTE, émissions d'actif) :
  ils restent dans la Carte des flux. Les fiches peuvent y renvoyer par un lien.
- Suppression d'une entité principale (entreprise, actif, pays, secteur, commodité) :
  les cascades (`on_delete=CASCADE` sur flux, détentions, actifs d'un pays…) sont trop
  destructrices pour un bouton. Reste possible par `/admin`. *(choix du concepteur)*
- Nouveau modèle ou migration : aucun changement de schéma.

**Anti-objectifs**
- Un moteur générique de fiches piloté par configuration (option écartée, voir §4).
- Du JS applicatif (fetch / JSON) : les fiches restent des formulaires HTML postés,
  rechargement de page, comme la fiche commodité.
- Casser les liens existants vers `/commodites/…` ou les noms d'URL `commodity_*`.

## 3. Contraintes

- Django vues FBV + `forms.ModelForm` / formsets, gabarits, CSS et JS vanilla
  (CLAUDE.md §2, §5). La cartographie du projet est en **MapLibre GL** (CDN unpkg,
  `maplibre-gl@4`, voir `flow_map.html` et la mini-carte de `flow_map_blocks.js`) :
  la mini-carte de l'actif la réutilise, pas Leaflet.
- Compatibilité SQLite / PostgreSQL, aucun changement de schéma.
- i18n : tout texte visible marqué (msgid français), catalogues `django` et `djangojs`
  mis à jour et `.mo` recompilés.
- Contrôles d'accès : `@login_required` + `@require_GET` pour les lectures,
  `@creator_required` + `@require_POST` pour chaque écriture (décorateurs existants de
  `dashboard/decorators.py`).
- Toutes les relations vers l'entité sont en `on_delete=CASCADE` (actifs d'un pays ou
  d'une région, CA d'un sous-secteur, flux d'une extrémité…) : chaque case
  « Supprimer » d'un tableau dit ce qu'elle emporte, et §7.5 interdit le cas le plus
  destructeur.
- Validation métier existante réutilisée, jamais contournée : `Ownership.clean()`
  (chevauchement, somme des parts ≤ 1), contraintes de `Flow` (`full_clean()` avant
  `save()`), `unique_together` de `Company_Policy` et `ESG_data`.
- Traçabilité : `created_by` renseigné sur `Ownership` et `Flow` créés depuis les fiches.

## 4. Approches envisagées

1. **Une vue et un gabarit par entité, briques communes** — *retenue*. Chaque fiche a
   son module de vues et son gabarit ; elles partagent le CSS `cdash-*`, le JS d'édition
   en place et deux gabarits partiels (carte de champs, carte de tableau éditable).
   Répétitif mais lisible ; chaque fiche peut avoir ses particularités (carte Leaflet,
   grille CO₂, points de dépendance).
2. Moteur générique piloté par configuration : moins de code, mais les cas particuliers
   multiplient les exceptions et le moteur devient opaque.
3. Fiches en JS sur API JSON (style Carte des flux) : plus fluide, mais s'éloigne du
   format de la fiche commodité et ajoute beaucoup de JS à tester.

Choix de l'utilisateur : **option 1**.

## 5. Navigation et URL

Préfixe `/edition/`. Les noms d'URL commodité existants sont conservés, seuls les
chemins changent.

| Entité     | Liste                    | Création                          | Fiche                          |
|------------|--------------------------|-----------------------------------|--------------------------------|
| Commodités | `/edition/commodites/`   | `/edition/commodites/nouvelle/`   | `/edition/commodites/<pk>/`    |
| Secteurs   | `/edition/secteurs/`     | `/edition/secteurs/nouveau/`      | `/edition/secteurs/<pk>/`      |
| Entreprises| `/edition/entreprises/`  | `/edition/entreprises/nouvelle/`  | `/edition/entreprises/<pk>/`   |
| Actifs     | `/edition/actifs/`       | `/edition/actifs/nouveau/`        | `/edition/actifs/<pk>/`        |
| Pays       | `/edition/pays/`         | `/edition/pays/nouveau/`          | `/edition/pays/<pk>/`          |

- Chaque carte éditable poste vers `/edition/<entité>/<pk>/<carte>/` (ex.
  `/edition/entreprises/12/chiffre-affaires/`), sur le modèle de
  `commodity_identity`, `commodity_sources`. En cas de succès : redirection vers la
  fiche ; en erreur : rendu de la fiche avec la carte rouverte en édition.
- `/edition/` redirige vers `/edition/commodites/`.
- **Anciennes adresses** : `/commodites/` et `/commodites/<reste>` redirigent en
  permanent (301) vers `/edition/commodites/<reste>` pour les GET (favoris, liens).
- **Barre latérale** (`templates/base.html`) : le lien « Commodités » devient
  « Édition » (même condition `user.is_authenticated`), actif sur toutes les pages
  d'édition (bloc `nav_edition`, remplace `nav_commodities`).
- **Sélecteur** : barre de 5 boutons-liens en haut de chaque liste (`aria-current` sur
  l'entité courante), partiel `dashboard/_edition_tabs.html`. Sur une fiche, le fil
  d'Ariane commence par « Édition › <Entité> › <nom> ».

## 6. Listes

Même gabarit de tableau que la liste commodités actuelle (recherche `?q=` sur le nom,
tableau à défilement, bouton « Nouveau… » pour les Créateurs). Colonnes :

- **Commodités** : inchangé (nom, unité, facteurs, modificateurs).
- **Secteurs** : nom, code NACE, nombre de sous-secteurs, profil de crédit (oui/non).
- **Entreprises** : nom, ISIN, ticker, nombre d'actifs détenus (détentions en cours),
  dernier exercice de CA.
- **Actifs** : nom, type, pays, région, nombre de détenteurs en cours. Filtre
  supplémentaire par pays (`?pays=<pk>`). **Pagination** à 50 lignes (`Paginator`).
- **Pays** : nom, nombre de régions, nombre d'actifs.

Les compteurs passent par `annotate(Count(...))` pour éviter le N+1.

## 7. Fiches

Format commun : `cdash-crumbs`, grille `cdash-grid` (colonne `cdash-side` + colonne
`cdash-main`), cartes `cdash-card` avec bouton ✎ (Créateurs seulement), bloc lecture
`data-read-only` / bloc édition `data-edit-only`, barre Annuler / Enregistrer.

Deux sortes de cartes :
- **Carte de champs** : un `ModelForm` sur l'objet (ou l'objet lié 1-1). En lecture,
  une liste `dl` des valeurs affichées ; en édition, les champs.
- **Carte de tableau** : un formset (inline ou modèle) sur une relation 1-n. En lecture,
  un tableau ; en édition, une ligne par objet avec case « Supprimer », plus une ligne
  vide d'ajout (`extra=1`), comme la carte Sources de la commodité.

### 7.1 Commodité

Fiche actuelle inchangée (identité, dépendances, sources, facteurs par lieu,
modificateurs), seuls l'URL, l'onglet actif et le fil d'Ariane changent.

### 7.2 Secteur

| Colonne | Carte | Contenu | Type |
|---|---|---|---|
| gauche | Identité | `name`, `NACE_code` | champs |
| gauche | Profil de crédit | `SectorCreditProfile` : PD de référence, marge d'EBITDA, volatilité, répercussion carbone, source, référence. Créé à la première sauvegarde s'il n'existe pas (lecture : « Aucun profil ») | champs (1-1) |
| droite | Sous-secteurs | une ligne par `SubSector` : nom, NACE, 6 dépendances. Lecture : points 1–5 comme la carte Dépendances de la commodité ; édition : `select` par dépendance | tableau |
| droite | Entreprises rattachées | entreprises ayant un `Company_Revenue_Sector` sur un sous-secteur du secteur, avec lien vers leur fiche | lecture seule (s'édite sur la fiche entreprise) |

Supprimer un sous-secteur supprime en cascade ses `Company_Revenue_Sector` : la case
« Supprimer » porte une confirmation (`data-confirm`) indiquant le nombre de lignes de
CA concernées.

### 7.3 Entreprise

| Colonne | Carte | Contenu | Type |
|---|---|---|---|
| gauche | Identité | `name`, `description`, `isin`, `ticker` | champs |
| gauche | Salariés | `ESG_data` : année, nombre de salariés (une ligne par année, unique) | tableau |
| gauche | Politiques | `Company_Policy` : niveau de politique (select groupé par type › sous-catégorie), date d'adoption, commentaire | tableau |
| droite | Chiffre d'affaires | `Company_Revenue` : exercice, CA, EVIC, EBITDA, devise. `currency` est un `CharField` libre (l'import Excel y écrit un code `Currency`) : select des codes `Currency`, la valeur actuelle étant ajoutée aux choix si elle n'y figure pas | tableau |
| droite | CA par sous-secteur | `Company_Revenue_Sector` : exercice, sous-secteur (select groupé par secteur), CA | tableau |
| droite | Émissions de CO₂ déclarées | grille année × scope, voir §7.3.1 | grille |
| droite | Actifs détenus | `Ownership` : actif (select), part (0–1), année de début, année de fin, description. Lien vers la fiche actif et vers la Carte des flux de l'entreprise | tableau |

#### 7.3.1 Grille CO₂

- Lignes = années ; colonnes = les 6 valeurs de `FlowScope` (Scope 1, Scope 2,
  Scope 1+2, Scope 3, Scope 1+2+3, Non défini) ; cellules = tCO₂e. Une ligne vide en
  bas pour ajouter une année ; vider toutes les cellules d'une année la supprime.
- Données : `Flow(kind=EMISSION, from_company=company, to_environment=True,
  what=Commodity key 'co2')`, une ligne par (année, scope). Lecture par
  `services/flows.py` (nouvelle fonction qui renvoie les valeurs **brutes** par année et
  scope, sans `resolve_scopes`).
- Écriture dans un nouveau service (`services/company_emissions.py` ou fonction dans
  `services/flows.py`) : pour chaque (année, scope), cellule vide → suppression du ou
  des flux, valeur → mise à jour du flux existant ou création (`created_by`). Transaction
  atomique, `full_clean()` avant chaque `save()`.
- S'il existe plusieurs flux pour un même (année, scope), la cellule affiche leur somme ;
  à l'enregistrement d'une valeur, ils sont remplacés par un seul flux. Les champs
  `source` / `reference` du flux remplacé sont conservés sur le flux restant quand il
  n'y en avait qu'un.
- Aide sous la grille : rappel de la règle de résolution des scopes (détaillés 1 et 2
  prioritaires sur 1+2 ; total 1+2+3 ou non défini seulement si seul), pour que
  l'utilisateur comprenne ce que la page ESG retiendra.

#### 7.3.2 Détentions

Le formset appelle `Ownership.full_clean()` par ligne : les erreurs de chevauchement et
de somme des parts > 100 % s'affichent sur la ligne concernée. Comme la somme dépend des
autres détentions de l'actif (pas seulement de celles de l'entreprise), la validation
se fait ligne par ligne contre la base, dans une transaction : suppressions d'abord,
puis modifications, puis créations ; une `ValidationError` annule tout et réaffiche le
formset.

### 7.4 Actif

| Colonne | Carte | Contenu | Type |
|---|---|---|---|
| gauche | Identité | `name`, `description`, `type` | champs |
| gauche | Localisation | `latitude`, `longitude`, `country`, `subnational_region` (select filtré par le pays choisi, JS natif ; validation serveur : la région appartient au pays) + mini-carte MapLibre en lecture (marqueur), sur le modèle de la mini-carte de la Carte des flux | champs |
| gauche | Zone sensible | `near_sensitive_zone`, type, nom, surface (ha) ; champs dépendants masqués si la case n'est pas cochée | champs |
| droite | Risques de dépendance | 6 champs `risk_*` de dépendance (eau, pollinisation, sols, carbone, épuration, ravageurs), échelle 0–5, lecture en jauge | champs |
| droite | Aléas physiques | 9 champs `risk_*` d'aléa (stress hydrique, feu, cyclone, sécheresse, inondation, submersion, canicule, variation de température, variation de précipitations), échelle 0–5 | champs |
| droite | Détenteurs | `Ownership` vu depuis l'actif : entreprise (select), part, début, fin, description ; même validation que §7.3.2 | tableau |

La création d'actif exige nom, latitude, longitude, pays (champs obligatoires du modèle).

### 7.5 Pays

| Colonne | Carte | Contenu | Type |
|---|---|---|---|
| gauche | Identité | `name` | champs |
| gauche | Gouvernance | `water_ownership`, `land_ownership`, `water_Governance`, `land_Governance` | champs |
| gauche | Restauration | `restoration_cost_m2`, `restoration_cost_source` | champs |
| droite | Pertes de biodiversité | `biodiversity_loss_agriculture`, `_urbanization`, `_mining` (%) | champs |
| droite | Régions infranationales | `SubnationalRegion` : nom, coût de restauration (€/m²), X moyen, Y moyen | tableau |
| droite | Actifs du pays | liste des actifs (nom, type, région) avec lien vers leur fiche ; lien « voir tous » vers la liste filtrée `?pays=<pk>` | lecture seule |

`Asset.subnational_region` est en `on_delete=CASCADE` : supprimer une région
supprimerait ses **actifs** (et, par cascade, leurs flux et détentions). Règle :
**une région à laquelle un actif est rattaché ne peut pas être supprimée** — le formset
refuse la ligne avec un message (« N actifs sont rattachés à cette région ;
rattachez-les ailleurs d'abord »). Une région sans actif peut être supprimée, avec
confirmation : ses flux (`from_region` / `to_region`) et ses facteurs de caractérisation
régionaux partent avec elle, le message en donne le nombre. *(choix du concepteur)*

## 8. Organisation du code

- `dashboard/views_edition.py` : listes, redirections `/edition/` et `/commodites/…`,
  onglets. `views_commodities.py` reste en place (chemins seulement).
- Une vue de module par entité : `views_edit_sectors.py`, `views_edit_companies.py`,
  `views_edit_assets.py`, `views_edit_countries.py`. Même schéma que
  `views_commodities.py` : `_detail_context(request, obj, **forms_en_erreur)`,
  `_render_detail`, une vue POST par carte.
- Formulaires : `forms_edition.py` (ou un fichier par entité si > ~300 lignes).
  Libellés traduits via `gettext_lazy` (les `verbose_name` du modèle sont du français
  brut non marqué, comme pour la commodité).
- Gabarits : `dashboard/edition/<entite>_list.html`, `<entite>_detail.html`,
  `<entite>_form.html` ; partiels `_edition_tabs.html`, `_edition_fields_card.html`,
  `_edition_table_card.html`. Les gabarits commodité sont adaptés (onglet, fil d'Ariane)
  sans être déplacés.
- CSS : les classes `cdash-*` de `commodities.css` sont communes ; renommer le fichier
  en `edition.css` (ou l'importer tel quel) et y ajouter les styles propres (onglets,
  grille CO₂, mini-carte). Pas de nouvelle palette (`design.md`).
- JS : le bloc « édition en place » et « confirmation » de `commodities.js` est extrait
  dans `edition.js` (chargé par toutes les fiches) ; `commodities.js` garde les modales
  et l'aperçu. Petits ajouts : filtrage région par pays, masquage des champs de zone
  sensible, initialisation de la mini-carte.

## 9. Tests

Nouveau fichier `dashboard/tests_edition.py` (à ajouter à la liste de CLAUDE.md §6 ;
déjà couvert par `python_files = tests*.py`). Pour chaque entité au minimum :
- liste et fiche : 200 pour un utilisateur connecté, redirection login pour un anonyme ;
- chaque POST : 403 pour un Abonné, succès nominal pour un Créateur, un cas d'erreur
  qui réaffiche la carte en édition ;
- création d'entité nominale + erreur.

Cas ciblés : grille CO₂ (création, mise à jour, suppression par cellule vide, fusion de
doublons, résultat relu par `declared_emissions`) ; détentions (chevauchement, somme
> 100 %, suppression + recréation dans le même envoi) ; région hors du pays de l'actif ;
redirections `/commodites/…` → `/edition/commodites/…` ; tests commodité existants
toujours verts (noms d'URL inchangés).

## 10. Laissé au concepteur

- Découpage exact des fichiers de formulaires et des partiels.
- Libellés précis des boutons et des aides, sous réserve d'être traduits.
- Ordre des cartes dans chaque colonne si l'équilibre visuel le demande.
- Mise à jour de `CLAUDE.md` (page `/edition/`, nouveau fichier de tests).
