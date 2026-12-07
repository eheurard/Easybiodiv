"""Formulaires des fiches de la page Édition (pays, secteur, entreprise, actif).

Les `verbose_name` des modèles historiques sont du français brut non marqué : les
libellés passent ici par `gettext_lazy`.
"""
from django import forms
from django.core.exceptions import ValidationError
from django.db.models import Count
from django.forms import BaseInlineFormSet, inlineformset_factory
from django.utils.translation import gettext_lazy as _l
from django.utils.translation import gettext, ngettext

from .forms_commodities import DEPENDENCY_LABELS, DEPENDENCY_ORDER
from .models import (
    Company, Company_Policy, Company_Revenue, Company_Revenue_Sector, Country, Currency,
    ESG_data, Policy_Level, Sector, SectorCreditProfile, SubnationalRegion, SubSector,
)


class EditionFormMixin:
    """Classe CSS commune des champs ; zones de texte sur trois lignes ; nombres
    décimaux saisis au format local (virgule en français)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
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


class BaseRegionFormSet(BaseInlineFormSet):
    """Régions d'un pays. Une région à laquelle un actif est rattaché ne se supprime
    pas : `Asset.subnational_region` est en cascade (spec §7.5)."""

    def get_queryset(self):
        return super().get_queryset().order_by('name').annotate(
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


class BaseSubSectorFormSet(BaseInlineFormSet):
    def get_queryset(self):
        return super().get_queryset().order_by('name').annotate(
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


class OrderedInlineFormSet(BaseInlineFormSet):
    """Lignes triées par `ordering` (classe), plus récentes d'abord pour les années."""

    ordering = ('-year',)

    def get_queryset(self):
        return super().get_queryset().order_by(*self.ordering)


class PolicyInlineFormSet(OrderedInlineFormSet):
    ordering = ('policy_date',)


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
    Company, Company_Revenue_Sector, form=SubsectorRevenueForm, formset=OrderedInlineFormSet,
    extra=1, can_delete=True)


def currency_codes():
    return list(Currency.objects.order_by('code').values_list('code', flat=True))
