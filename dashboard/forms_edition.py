"""Formulaires des fiches de la page Édition (pays, secteur, entreprise, actif).

Les `verbose_name` des modèles historiques sont du français brut non marqué : les
libellés passent ici par `gettext_lazy`.
"""
from django import forms
from django.utils.translation import gettext_lazy as _l

from .models import Country


class EditionFormMixin:
    """Classe CSS commune des champs ; zones de texte sur trois lignes."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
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
