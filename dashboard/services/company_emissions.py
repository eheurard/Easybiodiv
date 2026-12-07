"""Grille des émissions de CO₂ déclarées d'une entreprise (spec 2026-12-07, §7.3.1).

Seuls les flux EMISSION entreprise → milieu de la commodité `co2` sont touchés ; la page
ESG les relit via `flows.declared_emissions`.
"""
from collections import defaultdict

from django.db import transaction

from ..models import Commodity, Flow, FlowKind
from .flows import declared_emission_flows


def raw_emissions(company):
    """`{année: {scope: somme}}`, tous scopes, sans résolution, années croissantes."""
    raw = defaultdict(lambda: defaultdict(float))
    for flow in declared_emission_flows(company):
        raw[flow.year][str(flow.scope)] += flow.quantity
    return {year: dict(scopes) for year, scopes in sorted(raw.items())}


@transaction.atomic
def save_emissions(company, values, user):
    """`values` : `{année: {scope: tCO₂e | None}}`. `None` supprime les flux de la
    cellule ; une valeur met à jour le flux unique (source et référence gardées) ou
    remplace les doublons par un seul flux."""
    existing = defaultdict(list)
    for flow in declared_emission_flows(company):
        existing[(flow.year, str(flow.scope))].append(flow)
    co2 = None
    for year, scopes in values.items():
        for scope, quantity in scopes.items():
            flows = existing.get((year, scope), [])
            if quantity is None:
                for flow in flows:
                    flow.delete()
                continue
            if len(flows) == 1:
                flow = flows[0]
                if flow.quantity == quantity:
                    continue
                flow.quantity = quantity
            else:
                for flow in flows:
                    flow.delete()
                co2 = co2 or Commodity.objects.technical('co2')
                flow = Flow(kind=FlowKind.EMISSION, what=co2, from_company=company,
                            to_environment=True, scope=scope, year=year,
                            quantity=quantity, created_by=user)
            flow.full_clean()
            flow.save()
