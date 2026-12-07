"""Page Édition : onglets communs et redirections des anciennes adresses."""
from django.http import HttpResponsePermanentRedirect
from django.utils.translation import gettext_lazy as _l
from django.views.decorators.http import require_GET

# (clé, libellé, nom d'URL de la liste) — ordre des onglets de la page Édition.
EDITION_TABS = [
    ('commodities', _l('Commodités'), 'dashboard:commodity_list'),
    ('sectors', _l('Secteurs'), 'dashboard:sector_list'),
    ('companies', _l('Entreprises'), 'dashboard:company_list'),
    ('assets', _l('Actifs'), 'dashboard:asset_list'),
    ('countries', _l('Pays'), 'dashboard:country_list'),
]


@require_GET
def legacy_commodities(request, rest=''):
    """`/commodites/<reste>` → `/edition/commodites/<reste>` (301), requête conservée."""
    url = '/edition/commodites/' + rest
    query = request.META.get('QUERY_STRING', '')
    return HttpResponsePermanentRedirect(f'{url}?{query}' if query else url)

