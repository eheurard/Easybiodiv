"""Fabriques de données de test pour la table Flow (spec 2026-09-18).

Hors motif de collecte pytest (`tests.py`, `test_*.py`, `tests_*.py`) : ce module
n'est pas un fichier de tests, il est importé par eux.
"""
from .models import Asset, Commodity, Company, Country, Flow, FlowKind, SubnationalRegion

# Nature du flux d'une mesure d'inventaire, selon la commodité technique.
_INVENTORY_KIND = {
    'water': FlowKind.CONSUMPTION,
    'energy': FlowKind.CONSUMPTION,
    'surface_area': FlowKind.CONSUMPTION,
    'co2': FlowKind.EMISSION,
    'waste': FlowKind.WASTE,
}


def make_inventory(*, asset, key, year, value):
    """Mesure d'inventaire : consommation prélevée dans le milieu, ou émission /
    déchet rejetés dans le milieu."""
    kind = _INVENTORY_KIND[key]
    if kind == FlowKind.CONSUMPTION:
        ends = {'from_environment': True, 'to_asset': asset}
    else:
        ends = {'from_asset': asset, 'to_environment': True}
    return Flow.objects.create(
        kind=kind, what=Commodity.objects.technical(key), year=year, quantity=value,
        **ends,
    )


def make_production(*, commodity, year, production, asset=None, company=None,
                    estimated_revenue=0.0, tier=0):
    """Flux PRODUCTION, avec la signature de l'ancien Production.objects.create
    pour limiter la réécriture des tests. Un actif l'emporte sur l'entreprise :
    une production n'a qu'une origine."""
    return Flow.objects.create(
        kind=FlowKind.PRODUCTION, what=commodity,
        from_asset=asset, from_company=None if asset is not None else company,
        year=year, quantity=production, estimated_revenue=estimated_revenue, tier=tier,
    )


# Suffixe du champ d'extrémité selon le type de l'objet : from_<suffixe>.
_END_FIELD = {Asset: 'asset', SubnationalRegion: 'region', Country: 'country', Company: 'company'}


def make_supply(*, what, year, quantity, origin, destination, tier=0):
    """Flux SUPPLY entre deux lieux ou entreprises (Asset, SubnationalRegion,
    Country ou Company)."""
    return Flow.objects.create(
        kind=FlowKind.SUPPLY, what=what, year=year, quantity=quantity, tier=tier,
        **{f'from_{_END_FIELD[type(origin)]}': origin},
        **{f'to_{_END_FIELD[type(destination)]}': destination},
    )


def make_declared_emission(*, company, year, scope, value):
    """Émission déclarée par l'entreprise (ancien Carbon_emission)."""
    return Flow.objects.create(
        kind=FlowKind.EMISSION, what=Commodity.objects.technical('co2'),
        from_company=company, to_environment=True, scope=scope, year=year, quantity=value,
    )


def make_declared_consumption(*, company, key, year, value):
    """Consommation déclarée au niveau de l'entreprise (groupe), sans ventilation
    par actif : prélevée dans le milieu, vers l'entreprise."""
    return Flow.objects.create(
        kind=FlowKind.CONSUMPTION, what=Commodity.objects.technical(key),
        from_environment=True, to_company=company, year=year, quantity=value,
    )


def formset_data(prefix, rows, initial=0):
    """Données POST d'un formset : formulaire de gestion + `prefix-i-champ`."""
    data = {f'{prefix}-TOTAL_FORMS': str(len(rows)), f'{prefix}-INITIAL_FORMS': str(initial),
            f'{prefix}-MIN_NUM_FORMS': '0', f'{prefix}-MAX_NUM_FORMS': '1000'}
    for index, row in enumerate(rows):
        for key, value in row.items():
            data[f'{prefix}-{index}-{key}'] = value
    return data
