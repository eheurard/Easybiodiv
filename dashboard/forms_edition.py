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

from .models import Country, SubnationalRegion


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
