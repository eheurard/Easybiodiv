"""Balises de la page Édition."""
from django import template
from django.urls import reverse

from ..views_edition import EDITION_TABS

register = template.Library()


@register.inclusion_tag('dashboard/edition/_tabs.html')
def edition_tabs(active_tab):
    """Barre des cinq onglets ; `active_tab` est une clé de `EDITION_TABS`."""
    return {'tabs': [{'key': key, 'label': label, 'url': reverse(url_name),
                      'active': key == active_tab}
                     for key, label, url_name in EDITION_TABS]}
