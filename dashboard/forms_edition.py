"""Formulaires des fiches de la page Édition (pays, secteur, entreprise, actif).

Les `verbose_name` des modèles historiques sont du français brut non marqué : les
libellés passent ici par `gettext_lazy`.
"""
from django import forms
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db.models import Count
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils.translation import gettext_lazy as _l
from django.utils.translation import gettext, ngettext

from .forms_commodities import DEPENDENCY_LABELS, DEPENDENCY_ORDER, format_factor
from .models import (
    Asset, Company, Company_Policy, Company_Revenue, Company_Revenue_Sector, Country,
    Currency, ESG_data, FlowScope, Ownership, Policy_Level, Sector, SectorCreditProfile,
    SubnationalRegion, SubSector,
)
from .services.company_emissions import raw_emissions


class EditionFormMixin:
    """Classe CSS commune des champs ; zones de texte sur trois lignes ; nombres
    décimaux saisis au format local (virgule en français)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.style_fields()

    def style_fields(self):
        for field in self.fields.values():
            if isinstance(field, (forms.FloatField, forms.DecimalField)):
                field.localize = True
                field.widget = forms.TextInput(attrs={'inputmode': 'decimal'})
                field.widget.is_localized = True
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs.setdefault('rows', 3)
            if not isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs.setdefault('class', 'form-input')


class EditionModelForm(EditionFormMixin, forms.ModelForm):
    pass


# ── Pays ──────────────────────────────────────────────────────────────────────

WATER_OWNERSHIP_CHOICES = [
    ('Public', _l('Public')),
    ('Private', _l('Privé')),
    ('Public Private partnership', _l('Partenariat public-privé')),
]
RESTORATION_SOURCE_CHOICES = [
    ('', '—'),
    ('Country budget allocation', _l("Budget de l'État")),
    ('Scientific studies', _l('Études scientifiques')),
]
COUNTRY_LABELS = {
    'name': _l('Nom'),
    'water_ownership': _l("Régime de propriété de l'eau"),
    'land_ownership': _l('Régime de propriété foncière'),
    'water_Governance': _l("Gouvernance de l'eau"),
    'land_Governance': _l('Gouvernance foncière'),
    'restoration_cost_m2': _l('Coût de restauration (€/m²)'),
    'restoration_cost_source': _l('Origine du coût de restauration'),
    'biodiversity_loss_agriculture': _l('Agriculture (%)'),
    'biodiversity_loss_urbanization': _l('Urbanisation (%)'),
    'biodiversity_loss_mining': _l('Extraction minière (%)'),
}


class CountryFormBase(EditionModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if 'water_ownership' in self.fields:
            self.fields['water_ownership'].choices = WATER_OWNERSHIP_CHOICES
        if 'restoration_cost_source' in self.fields:
            self.fields['restoration_cost_source'].choices = RESTORATION_SOURCE_CHOICES


class CountryCreateForm(CountryFormBase):
    class Meta:
        model = Country
        fields = ('name', 'water_ownership', 'land_ownership')
        labels = COUNTRY_LABELS


class CountryIdentityForm(CountryFormBase):
    class Meta:
        model = Country
        fields = ('name',)
        labels = COUNTRY_LABELS


class CountryGovernanceForm(CountryFormBase):
    class Meta:
        model = Country
        fields = ('water_ownership', 'land_ownership', 'water_Governance', 'land_Governance')
        labels = COUNTRY_LABELS


class CountryRestorationForm(CountryFormBase):
    class Meta:
        model = Country
        fields = ('restoration_cost_m2', 'restoration_cost_source')
        labels = COUNTRY_LABELS
        help_texts = {'restoration_cost_m2': _l(
            'Issu des études locales ou des projets de développement du pays.')}


class CountryLossForm(CountryFormBase):
    class Meta:
        model = Country
        fields = ('biodiversity_loss_agriculture', 'biodiversity_loss_urbanization',
                  'biodiversity_loss_mining')
        labels = COUNTRY_LABELS
        help_texts = {'biodiversity_loss_agriculture': _l(
            "Pourcentage de perte par rapport à l'état de référence (ex. MSA).")}


class EditionInlineFormSet(BaseInlineFormSet):
    """Formset inline dont les lignes viennent de `rows_queryset()`, passé à la
    construction : Django le met en cache (une surcharge de `get_queryset` qui
    renverrait un nouveau queryset serait réévaluée à chaque ligne)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('queryset', self.rows_queryset())
        super().__init__(*args, **kwargs)

    def rows_queryset(self):
        return self.model._default_manager.all()


class RegionForm(EditionModelForm):
    class Meta:
        model = SubnationalRegion
        fields = ('name', 'restoration_cost_m2', 'Mean_X', 'Mean_Y')
        labels = {
            'name': _l('Nom'),
            'restoration_cost_m2': _l('Coût de restauration (€/m²)'),
            'Mean_X': _l('X moyen'),
            'Mean_Y': _l('Y moyen'),
        }


class BaseRegionFormSet(EditionInlineFormSet):
    """Régions d'un pays. Une région à laquelle un actif est rattaché ne se supprime
    pas : `Asset.subnational_region` est en cascade (spec §7.5)."""

    def rows_queryset(self):
        return SubnationalRegion.objects.order_by('name').annotate(
            asset_count=Count('asset', distinct=True),
            flow_count=Count('flows_out', distinct=True) + Count('flows_in', distinct=True),
            factor_count=Count('characterizationfactor', distinct=True),
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for form in self.initial_forms:
            region = form.instance
            form.delete_confirm = gettext(
                'Supprimer « %(name)s » ? Ses %(flows)s flux et %(factors)s facteurs '
                "d'impact régionaux seront supprimés aussi.") % {
                'name': region.name, 'flows': region.flow_count,
                'factors': region.factor_count}

    def clean(self):
        super().clean()
        for form in self.deleted_forms:
            region = form.instance
            if region.pk and region.asset_count:
                raise ValidationError(ngettext(
                    '%(n)s actif est rattaché à la région « %(name)s » ; '
                    "rattachez-les ailleurs d'abord.",
                    '%(n)s actifs sont rattachés à la région « %(name)s » ; '
                    "rattachez-les ailleurs d'abord.",
                    region.asset_count) % {'n': region.asset_count, 'name': region.name})


RegionFormSet = inlineformset_factory(
    Country, SubnationalRegion, form=RegionForm, formset=BaseRegionFormSet,
    extra=1, can_delete=True)


# ── Secteur ───────────────────────────────────────────────────────────────────

class SectorForm(EditionModelForm):
    class Meta:
        model = Sector
        fields = ('name', 'NACE_code')
        labels = {'name': _l('Nom'), 'NACE_code': _l('Code NACE')}


SCALE_HELP = _l(
    "Échelle et unité non documentées à ce jour : vérifier le glossaire métier avant de "
    "saisir une valeur.")


class SectorCreditForm(EditionModelForm):
    class Meta:
        model = SectorCreditProfile
        fields = ('pd_baseline', 'ebitda_margin', 'ebitda_volatility', 'carbon_pass_through',
                  'source', 'reference')
        labels = {
            'pd_baseline': _l('Probabilité de défaut de référence'),
            'ebitda_margin': _l("Marge d'EBITDA"),
            'ebitda_volatility': _l("Volatilité de l'EBITDA"),
            'carbon_pass_through': _l('Répercussion du coût carbone'),
            'source': _l('Source'),
            'reference': _l('Référence'),
        }
        help_texts = {
            'pd_baseline': _l('Valeur par défaut du secteur, surchargeable dans le stress test.'),
            'ebitda_margin': _l('Valeur par défaut du secteur, surchargeable dans le stress test.'),
            'ebitda_volatility': SCALE_HELP,
            'carbon_pass_through': SCALE_HELP,
        }


# Champs de dépendance d'un sous-secteur → libellé court de colonne.
SUBSECTOR_DEPENDENCIES = {
    'Water_dependency': _l('Eau'),
    'Pollination_dependency': _l('Pollinisation'),
    'Soil_quality_dependency': _l('Qualité des sols'),
    'Carbon_Sequestration': _l('Séquestration carbone'),
    'Water_purification_dependency': _l("Épuration de l'eau"),
    'Pest_control_dependency': _l('Contrôle des ravageurs'),
}
DEPENDENCY_CHOICES = [(code, DEPENDENCY_LABELS[code]) for code in DEPENDENCY_ORDER]


class SubSectorForm(EditionModelForm):
    class Meta:
        model = SubSector
        fields = ('name', 'NACE_code') + tuple(SUBSECTOR_DEPENDENCIES)
        labels = {'name': _l('Nom'), 'NACE_code': _l('Code NACE'), **SUBSECTOR_DEPENDENCIES}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in SUBSECTOR_DEPENDENCIES:
            self.fields[name].choices = DEPENDENCY_CHOICES

    def dependency_levels(self):
        """Dépendances de l'instance pour la lecture : `[(libellé, valeur, cran 1–5)]`."""
        levels = []
        for name, label in SUBSECTOR_DEPENDENCIES.items():
            code = getattr(self.instance, name)
            rank = DEPENDENCY_ORDER.index(code) + 1 if code in DEPENDENCY_ORDER else 0
            levels.append((label, DEPENDENCY_LABELS.get(code, code), rank))
        return levels


class BaseSubSectorFormSet(EditionInlineFormSet):
    def rows_queryset(self):
        return SubSector.objects.order_by('name').annotate(
            revenue_count=Count('company_revenue_sector'))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for form in self.initial_forms:
            subsector = form.instance
            form.delete_confirm = ngettext(
                "Supprimer « %(name)s » ? %(n)s ligne de chiffre d'affaires par "
                'sous-secteur sera supprimée aussi.',
                "Supprimer « %(name)s » ? %(n)s lignes de chiffre d'affaires par "
                'sous-secteur seront supprimées aussi.',
                subsector.revenue_count) % {'name': subsector.name,
                                            'n': subsector.revenue_count}


SubSectorFormSet = inlineformset_factory(
    Sector, SubSector, form=SubSectorForm, formset=BaseSubSectorFormSet,
    extra=1, can_delete=True)


# ── Entreprise ────────────────────────────────────────────────────────────────

NO_IDENTIFIER = '0'  # valeur par défaut du modèle pour un ISIN ou un ticker absent


class CompanyForm(EditionModelForm):
    """Identité d'une entreprise ; ISIN et ticker facultatifs (« 0 » en base si vides)."""

    isin = forms.CharField(required=False, max_length=255, label=_l('Code ISIN'))
    ticker = forms.CharField(required=False, max_length=255, label=_l('Ticker boursier'))

    class Meta:
        model = Company
        fields = ('name', 'description', 'isin', 'ticker')
        widgets = {'description': forms.Textarea}
        labels = {'name': _l('Nom'), 'description': _l('Description')}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('isin', 'ticker'):
            if self.initial.get(name) == NO_IDENTIFIER:
                self.initial[name] = ''

    def clean_isin(self):
        return self.cleaned_data['isin'].strip() or NO_IDENTIFIER

    def clean_ticker(self):
        return self.cleaned_data['ticker'].strip() or NO_IDENTIFIER

    def display_isin(self):
        return '' if self.instance.isin == NO_IDENTIFIER else self.instance.isin

    def display_ticker(self):
        return '' if self.instance.ticker == NO_IDENTIFIER else self.instance.ticker


class EmployeeForm(EditionModelForm):
    class Meta:
        model = ESG_data
        fields = ('year', 'employees_number')
        labels = {'year': _l('Exercice'), 'employees_number': _l('Nombre de salariés')}


def policy_level_choices():
    """Niveaux de politique groupés par « type › sous-catégorie »."""
    groups = {}
    levels = Policy_Level.objects.select_related('subcategory__policy_type').order_by(
        'subcategory__policy_type__name', 'subcategory__name', 'name')
    for level in levels:
        subcategory = level.subcategory
        group = f'{subcategory.policy_type.name} › {subcategory.name}'
        groups.setdefault(group, []).append((level.pk, level.name))
    return [('', '—')] + list(groups.items())


def subsector_choices():
    """Sous-secteurs groupés par secteur."""
    groups = {}
    for subsector in SubSector.objects.select_related('sector').order_by('sector__name', 'name'):
        groups.setdefault(subsector.sector.name, []).append((subsector.pk, subsector.name))
    return [('', '—')] + list(groups.items())


class PolicyForm(EditionModelForm):
    class Meta:
        model = Company_Policy
        fields = ('policy_level', 'policy_date', 'comment')
        labels = {'policy_level': _l('Niveau de politique'),
                  'policy_date': _l("Date d'adoption"), 'comment': _l('Commentaire')}
        widgets = {'policy_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
                   'comment': forms.Textarea(attrs={'rows': 1})}

    def __init__(self, *args, level_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['policy_level'].required = True
        if level_choices is not None:
            self.fields['policy_level'].choices = level_choices


class RevenueForm(EditionModelForm):
    """Chiffre d'affaires annuel ; la devise se choisit parmi les codes `Currency`, la
    valeur courante restant proposée si elle n'y figure pas."""

    currency = forms.ChoiceField(label=_l('Devise'))

    class Meta:
        model = Company_Revenue
        fields = ('year', 'revenue', 'evic', 'ebitda', 'currency')
        labels = {'year': _l('Exercice'), 'revenue': _l("Chiffre d'affaires"),
                  'evic': _l('EVIC'), 'ebitda': _l('EBITDA')}

    def __init__(self, *args, currency_codes=(), **kwargs):
        super().__init__(*args, **kwargs)
        codes = list(currency_codes)
        current = self.instance.currency
        if current and current not in codes:
            codes.append(current)
        self.fields['currency'].choices = [('', '—')] + [(code, code) for code in codes]


class SubsectorRevenueForm(EditionModelForm):
    class Meta:
        model = Company_Revenue_Sector
        fields = ('year', 'subsector', 'revenue')
        labels = {'year': _l('Exercice'), 'subsector': _l('Sous-secteur'),
                  'revenue': _l("Chiffre d'affaires")}

    def __init__(self, *args, subsector_options=None, **kwargs):
        super().__init__(*args, **kwargs)
        if subsector_options is not None:
            self.fields['subsector'].choices = subsector_options


class OrderedInlineFormSet(EditionInlineFormSet):
    """Lignes triées par `ordering` (plus récentes d'abord pour les années), clés
    étrangères affichées préchargées par `related`."""

    ordering = ('-year',)
    related = ()

    def rows_queryset(self):
        return self.model._default_manager.select_related(*self.related).order_by(
            *self.ordering)


class PolicyInlineFormSet(OrderedInlineFormSet):
    ordering = ('policy_date',)
    related = ('policy_level__subcategory__policy_type',)


class SubsectorRevenueInlineFormSet(OrderedInlineFormSet):
    related = ('subsector',)


EmployeeFormSet = inlineformset_factory(
    Company, ESG_data, form=EmployeeForm, formset=OrderedInlineFormSet,
    extra=1, can_delete=True)
PolicyFormSet = inlineformset_factory(
    Company, Company_Policy, form=PolicyForm, formset=PolicyInlineFormSet,
    extra=1, can_delete=True)
RevenueFormSet = inlineformset_factory(
    Company, Company_Revenue, form=RevenueForm, formset=OrderedInlineFormSet,
    extra=1, can_delete=True)
SubsectorRevenueFormSet = inlineformset_factory(
    Company, Company_Revenue_Sector, form=SubsectorRevenueForm,
    formset=SubsectorRevenueInlineFormSet,
    extra=1, can_delete=True)


def currency_codes():
    return list(Currency.objects.order_by('code').values_list('code', flat=True))


# Colonnes de la grille CO₂, dans l'ordre de lecture de la spec (§7.3.1).
EMISSION_SCOPES = (
    FlowScope.SCOPE_1, FlowScope.SCOPE_2, FlowScope.SCOPE_1_2, FlowScope.SCOPE_3,
    FlowScope.SCOPE_1_2_3, FlowScope.UNDEFINED,
)


class EmissionGridForm(EditionFormMixin, forms.Form):
    """Grille année × scope des émissions déclarées (tCO₂e). Champs `y<i>-year` et
    `y<i>-<j>` (j = rang du scope dans EMISSION_SCOPES) ; `rows` donne le nombre de
    lignes envoyées. `y<i>-orig` (caché) porte l'année affichée à l'origine : une année
    affichée puis vidée ou renommée voit ses flux supprimés ; une année absente du
    formulaire (ajoutée depuis l'affichage, ailleurs) n'est jamais touchée."""

    MAX_ROWS = 200

    def __init__(self, company, data=None):
        self.company = company
        self.existing = raw_emissions(company)
        rows = len(self.existing) + 1  # une ligne vide d'ajout
        if data is not None:
            try:
                rows = max(0, min(int(data.get('rows', 0)), self.MAX_ROWS))
            except (TypeError, ValueError):
                rows = 0
        initial = {}
        for index, (year, scopes) in enumerate(self.existing.items()):
            initial[f'y{index}-year'] = initial[f'y{index}-orig'] = year
            for rank, scope in enumerate(EMISSION_SCOPES):
                if scope.value in scopes:
                    initial[f'y{index}-{rank}'] = scopes[scope.value]
        super().__init__(data, initial=initial)
        self.row_count = rows
        for index in range(rows):
            self.fields[f'y{index}-year'] = forms.IntegerField(
                required=False, min_value=1900, max_value=2100, label=_l('Année'))
            self.fields[f'y{index}-orig'] = forms.IntegerField(
                required=False, widget=forms.HiddenInput)
            for rank, scope in enumerate(EMISSION_SCOPES):
                self.fields[f'y{index}-{rank}'] = forms.FloatField(
                    required=False, min_value=0, label=scope.label)
        self.style_fields()

    def grid_rows(self):
        """Lignes d'édition : `[{'year': champ, 'cells': [champs]}]`."""
        return [{'year': self[f'y{index}-year'], 'orig': self[f'y{index}-orig'],
                 'cells': [self[f'y{index}-{rank}'] for rank in range(len(EMISSION_SCOPES))]}
                for index in range(self.row_count)]

    def read_rows(self):
        """Lecture : `[(année, [valeur affichée | '—'])]`."""
        return [(year, [format_factor(scopes[scope.value]) if scope.value in scopes else '—'
                        for scope in EMISSION_SCOPES])
                for year, scopes in self.existing.items()]

    @staticmethod
    def scope_labels():
        return [scope.label for scope in EMISSION_SCOPES]

    def clean(self):
        cleaned = super().clean()
        values, shown = {}, set()
        for index in range(self.row_count):
            if cleaned.get(f'y{index}-orig') in self.existing:
                shown.add(cleaned[f'y{index}-orig'])
            year_name = f'y{index}-year'
            year = cleaned.get(year_name)
            cells = [cleaned.get(f'y{index}-{rank}') for rank in range(len(EMISSION_SCOPES))]
            if year is None:
                if any(cell is not None for cell in cells) and year_name not in self.errors:
                    self.add_error(year_name, _l('Indiquez l’année de cette ligne.'))
                continue
            if year in values:
                self.add_error(year_name, _l('Cette année figure déjà dans la grille.'))
                continue
            values[year] = {scope.value: cell for scope, cell in zip(EMISSION_SCOPES, cells)}
        for year in shown:
            values.setdefault(year, {scope.value: None for scope in EMISSION_SCOPES})
        cleaned['values'] = values
        return cleaned


# ── Détentions (fiches entreprise et actif) ───────────────────────────────────

OWNERSHIP_LABELS = {
    'asset': _l('Actif'), 'company': _l('Entreprise'), 'share': _l('Part (0–1)'),
    'start_year': _l('Année de début'), 'end_year': _l('Année de fin'),
    'description': _l('Description'),
}


class OwnershipRowForm(EditionModelForm):
    """Ligne de détention. `Ownership.clean()` est reporté à `save_ownerships` : la
    valider ici comparerait la ligne à une base où les suppressions du même envoi
    n'ont pas encore eu lieu."""

    def __init__(self, *args, party_choices=None, **kwargs):
        super().__init__(*args, **kwargs)
        party = 'asset' if 'asset' in self.fields else 'company'
        if party_choices is not None:
            self.fields[party].choices = party_choices

    def _post_clean(self):
        self.instance.clean = lambda: None
        try:
            super()._post_clean()
        finally:
            del self.instance.clean

    def display_share(self):
        return self.instance.share_label if self.instance.share is not None else ''


class CompanyOwnershipForm(OwnershipRowForm):
    class Meta:
        model = Ownership
        fields = ('asset', 'share', 'start_year', 'end_year', 'description')
        labels = OWNERSHIP_LABELS
        widgets = {'description': forms.Textarea(attrs={'rows': 1})}


class AssetOwnershipForm(OwnershipRowForm):
    class Meta:
        model = Ownership
        fields = ('company', 'share', 'start_year', 'end_year', 'description')
        labels = OWNERSHIP_LABELS
        widgets = {'description': forms.Textarea(attrs={'rows': 1})}


class OwnershipInlineFormSet(EditionInlineFormSet):
    def rows_queryset(self):
        return Ownership.objects.select_related('asset', 'company').order_by(
            'start_year', 'pk')


CompanyOwnershipFormSet = inlineformset_factory(
    Company, Ownership, form=CompanyOwnershipForm, formset=OwnershipInlineFormSet,
    extra=1, can_delete=True)
AssetOwnershipFormSet = inlineformset_factory(
    Asset, Ownership, form=AssetOwnershipForm, formset=OwnershipInlineFormSet,
    extra=1, can_delete=True)


def asset_choices():
    assets = Asset.objects.select_related('country').order_by('name')
    return [('', '—')] + [(a.pk, f'{a.name} ({a.country.name})') for a in assets]


def company_choices():
    return [('', '—')] + list(Company.objects.order_by('name').values_list('pk', 'name'))


# ── Actif ─────────────────────────────────────────────────────────────────────

ASSET_TYPE_LABELS = {
    'Airport': _l('Aéroport'), 'Mine': _l('Mine'), 'Aluminium': _l('Aluminium'),
    'Factory': _l('Usine'), 'Forest': _l('Forêt'), 'Office': _l('Bureau'),
    'Paper': _l('Papeterie'), 'Refinery': _l('Raffinerie'),
    'Renewable': _l('Énergie renouvelable'), 'Smelter': _l('Fonderie'),
}
ASSET_LABELS = {
    'name': _l('Nom'), 'description': _l('Description'), 'type': _l('Type de site'),
    'latitude': _l('Latitude'), 'longitude': _l('Longitude'), 'country': _l('Pays'),
    'subnational_region': _l('Région infranationale'),
    'near_sensitive_zone': _l("Proche d'une zone sensible"),
    'sensitive_zone_type': _l('Type de zone sensible'),
    'sensitive_zone_name': _l('Nom de la zone sensible'),
    'sensitive_zone_area_ha': _l('Surface de la zone sensible (ha)'),
}
DEPENDENCY_RISKS = {
    'risk_water': _l('Approvisionnement en eau'),
    'risk_pollination': _l('Pollinisation'),
    'risk_soil_quality': _l('Qualité des sols'),
    'risk_carbon_sequestration': _l('Séquestration carbone'),
    'risk_water_purification': _l("Épuration de l'eau"),
    'risk_pest_control': _l('Contrôle des ravageurs'),
}
PHYSICAL_HAZARDS = {
    'risk_water_stress': _l('Stress hydrique'),
    'risk_wildfire': _l('Feu de forêt'),
    'risk_cyclone': _l('Cyclone'),
    'risk_drought': _l('Sécheresse'),
    'risk_flood': _l('Inondation'),
    'risk_coastal_inundation': _l('Submersion côtière'),
    'risk_heatwave': _l('Canicule'),
    'risk_temperature_variation': _l('Variation de température'),
    'risk_precipitation_variation': _l('Variation des précipitations'),
}
RISK_MAX = 5


class RegionSelect(forms.Select):
    """Options de région marquées data-country : le JS les filtre selon le pays."""

    def __init__(self, *args, country_of=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.country_of = country_of or {}

    def create_option(self, name, value, *args, **kwargs):
        option = super().create_option(name, value, *args, **kwargs)
        country = self.country_of.get(str(value))
        if country is not None:
            option['attrs']['data-country'] = country
        return option


class AssetIdentityForm(EditionModelForm):
    class Meta:
        model = Asset
        fields = ('name', 'description', 'type')
        labels = ASSET_LABELS
        widgets = {'description': forms.Textarea}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['type'].choices = list(ASSET_TYPE_LABELS.items())


class AssetLocationForm(EditionModelForm):
    """Coordonnées, pays et région ; la région doit appartenir au pays."""

    class Meta:
        model = Asset
        fields = ('latitude', 'longitude', 'country', 'subnational_region')
        labels = ASSET_LABELS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        regions = SubnationalRegion.objects.select_related('country').order_by(
            'country__name', 'name')
        country_of, groups = {}, {}
        for region in regions:
            country_of[str(region.pk)] = region.country_id
            groups.setdefault(region.country.name, []).append((region.pk, region.name))
        field = self.fields['subnational_region']
        field.widget = RegionSelect(attrs={'class': 'form-input', 'data-region-for': 'country'},
                                    country_of=country_of)
        field.choices = [('', '—')] + list(groups.items())
        self.fields['country'].queryset = Country.objects.order_by('name')

    def clean_latitude(self):
        value = self.cleaned_data['latitude']
        if not -90 <= value <= 90:
            raise ValidationError(_l('La latitude doit être comprise entre -90 et 90.'))
        return value

    def clean_longitude(self):
        value = self.cleaned_data['longitude']
        if not -180 <= value <= 180:
            raise ValidationError(_l('La longitude doit être comprise entre -180 et 180.'))
        return value

    def clean(self):
        cleaned = super().clean()
        country, region = cleaned.get('country'), cleaned.get('subnational_region')
        if country and region and region.country_id != country.pk:
            self.add_error('subnational_region',
                           _l("Cette région n'appartient pas au pays choisi."))
        return cleaned


class AssetCreateForm(AssetLocationForm):
    class Meta:
        model = Asset
        fields = ('name', 'type', 'description', 'latitude', 'longitude', 'country',
                  'subnational_region')
        labels = ASSET_LABELS
        widgets = {'description': forms.Textarea}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['type'].choices = list(ASSET_TYPE_LABELS.items())


SENSITIVE_ZONE_DEPENDENT = ('sensitive_zone_type', 'sensitive_zone_name',
                            'sensitive_zone_area_ha')


class AssetSensitiveZoneForm(EditionModelForm):
    """Zone sensible ; les champs dépendants sont vidés quand la case est décochée."""

    class Meta:
        model = Asset
        fields = ('near_sensitive_zone',) + SENSITIVE_ZONE_DEPENDENT
        labels = ASSET_LABELS

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in SENSITIVE_ZONE_DEPENDENT:
            self.fields[name].widget.attrs['data-depends-on'] = 'near_sensitive_zone'

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get('near_sensitive_zone'):
            cleaned.update(sensitive_zone_type='', sensitive_zone_name='',
                           sensitive_zone_area_ha=0)
        return cleaned


class AssetRiskForm(EditionModelForm):
    """Scores de risque sur une échelle de 0 à 5, affichés en jauge."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.validators += [MinValueValidator(0), MaxValueValidator(RISK_MAX)]
            field.help_text = _l('De 0 à 5.')

    def gauges(self):
        """Lecture : [(libellé, valeur affichée, pourcentage de la jauge)]."""
        rows = []
        for name, field in self.fields.items():
            value = getattr(self.instance, name) or 0
            percent = max(0, min(100, value / RISK_MAX * 100))
            rows.append((field.label, format_factor(value), round(percent)))
        return rows


class AssetDependencyRiskForm(AssetRiskForm):
    class Meta:
        model = Asset
        fields = tuple(DEPENDENCY_RISKS)
        labels = DEPENDENCY_RISKS


class AssetHazardForm(AssetRiskForm):
    class Meta:
        model = Asset
        fields = tuple(PHYSICAL_HAZARDS)
        labels = PHYSICAL_HAZARDS
