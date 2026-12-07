from django import forms

from .services.constants import SHEET_COLUMNS


class TemplateSheetsForm(forms.Form):
    """Feuilles à inclure dans le template téléchargé (vide = toutes)."""

    sheets = forms.MultipleChoiceField(
        choices=[(name, name) for name in SHEET_COLUMNS], required=False)
