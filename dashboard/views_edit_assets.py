"""Page Édition — actifs : liste paginée, création et fiche (spec 2026-12-07, §7.4)."""
from urllib.parse import urlencode

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _l
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .decorators import creator_required
from .edition_cards import EditCard, can_edit, card_contexts, card_post
from .forms_edition import (
    AssetCreateForm, AssetDependencyRiskForm, AssetHazardForm, AssetIdentityForm,
    AssetLocationForm, AssetOwnershipFormSet, AssetSensitiveZoneForm, company_choices,
)
from .models import Asset, Company, Country
from .services.ownerships import save_ownerships

PAGE_SIZE = 50
RISKS_TEMPLATE = 'dashboard/edition/_risks_card.html'

CARDS = {card.key: card for card in (
    EditCard('identite', _l('Identité'), 'fields',
             lambda asset, data: AssetIdentityForm(data, instance=asset)),
    EditCard('localisation', _l('Localisation'), 'fields',
             lambda asset, data: AssetLocationForm(data, instance=asset),
             template='dashboard/edition/_location_card.html'),
    EditCard('zone-sensible', _l('Zone sensible'), 'fields',
             lambda asset, data: AssetSensitiveZoneForm(data, instance=asset)),
    EditCard('dependances', _l('Risques de dépendance'), 'fields',
             lambda asset, data: AssetDependencyRiskForm(data, instance=asset),
             template=RISKS_TEMPLATE),
    EditCard('aleas', _l('Aléas physiques'), 'fields',
             lambda asset, data: AssetHazardForm(data, instance=asset),
             template=RISKS_TEMPLATE),
    EditCard('detenteurs', _l('Détenteurs'), 'table',
             lambda asset, data: AssetOwnershipFormSet(
                 data, instance=asset, prefix='holders',
                 form_kwargs={'party_choices': company_choices()}),
             save=lambda formset, asset, user: save_ownerships(formset, user),
             template='dashboard/edition/_ownerships_card.html'),
)}


def _render_detail(request, asset, failed=None):
    return render(request, 'dashboard/edition/asset_detail.html', {
        'asset': asset, 'object_name': asset.name, 'list_label': _l('Actifs'),
        'list_url': reverse('dashboard:asset_list'),
        'cards': card_contexts(request, asset, CARDS, 'dashboard:asset_card', failed),
    })


def _pk_filter(request, name):
    raw = request.GET.get(name, '')
    return int(raw) if raw.isdigit() else None


@login_required
@require_GET
def asset_list(request):
    query = request.GET.get('q', '').strip()
    country = _pk_filter(request, 'pays')
    company = _pk_filter(request, 'entreprise')
    assets = (Asset.objects.select_related('country', 'subnational_region').order_by('name')
              .annotate(holder_count=Count('ownerships', distinct=True,
                                           filter=Q(ownerships__end_year__isnull=True))))
    if query:
        assets = assets.filter(name__icontains=query)
    if country:
        assets = assets.filter(country_id=country)
    if company:
        # Détenteurs actuels (sans année de fin), comme le périmètre d'une entreprise.
        assets = assets.filter(pk__in=Asset.objects.owned_by(company).values('pk'))
    page = Paginator(assets, PAGE_SIZE).get_page(request.GET.get('page'))
    kept = urlencode([(key, value) for key, value in (
        ('q', query), ('pays', country or ''), ('entreprise', company or '')) if value])
    return render(request, 'dashboard/edition/asset_list.html', {
        'rows': page.object_list, 'page': page, 'q': query, 'country': country,
        'company': company, 'filtered': bool(country or company),
        'countries': Country.objects.order_by('name').values_list('pk', 'name'),
        'companies': Company.objects.order_by('name').values_list('pk', 'name'),
        'page_prefix': f'?{kept}&page=' if kept else '?page=',
        'can_edit': can_edit(request.user), 'active_tab': 'assets',
    })


@creator_required
@require_http_methods(['GET', 'POST'])
def asset_create(request):
    form = AssetCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        asset = form.save()
        return redirect('dashboard:asset_detail', pk=asset.pk)
    return render(request, 'dashboard/edition/create.html', {
        'form': form, 'active_tab': 'assets', 'title': _l('Nouvel actif'),
        'submit_label': _l("Créer l'actif"),
        'action': reverse('dashboard:asset_create'),
        'cancel_url': reverse('dashboard:asset_list'),
    })


@login_required
@require_GET
def asset_detail(request, pk):
    return _render_detail(request, get_object_or_404(
        Asset.objects.select_related('country', 'subnational_region'), pk=pk))


@creator_required
@require_POST
def asset_card(request, pk, card):
    asset = get_object_or_404(Asset, pk=pk)
    return card_post(request, asset, CARDS, card, _render_detail,
                     reverse('dashboard:asset_detail', args=[pk]))
