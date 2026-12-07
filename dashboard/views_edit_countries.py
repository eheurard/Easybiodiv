"""Page Édition — pays : liste, création et fiche (spec 2026-12-07, §7.5)."""
from django.contrib.auth.decorators import login_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _l
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .decorators import creator_required
from .edition_cards import EditCard, can_edit, card_contexts, card_post
from .forms_edition import (
    CountryCreateForm, CountryGovernanceForm, CountryIdentityForm, CountryLossForm,
    CountryRestorationForm, RegionFormSet,
)
from .models import Asset, Country

ASSET_PREVIEW = 20

CARDS = {card.key: card for card in (
    EditCard('identite', _l('Identité'), 'fields',
             lambda country, data: CountryIdentityForm(data, instance=country)),
    EditCard('gouvernance', _l('Gouvernance'), 'fields',
             lambda country, data: CountryGovernanceForm(data, instance=country)),
    EditCard('restauration', _l('Restauration'), 'fields',
             lambda country, data: CountryRestorationForm(data, instance=country)),
    EditCard('pertes', _l('Pertes de biodiversité'), 'fields',
             lambda country, data: CountryLossForm(data, instance=country)),
    EditCard('regions', _l('Régions infranationales'), 'table',
             lambda country, data: RegionFormSet(data, instance=country, prefix='regions')),
)}


def _render_detail(request, country, failed=None):
    assets = (Asset.objects.filter(country=country).select_related('subnational_region')
              .order_by('name'))
    return render(request, 'dashboard/edition/country_detail.html', {
        'country': country, 'object_name': country.name, 'list_label': _l('Pays'),
        'list_url': reverse('dashboard:country_list'),
        'cards': card_contexts(request, country, CARDS, 'dashboard:country_card', failed),
        'can_edit': can_edit(request.user),
        'assets': assets[:ASSET_PREVIEW],
        'asset_count': assets.count(),
    })


@login_required
@require_GET
def country_list(request):
    query = request.GET.get('q', '').strip()
    rows = Country.objects.order_by('name').annotate(
        region_count=Count('subnationalregion', distinct=True),
        asset_count=Count('asset', distinct=True),
    )
    if query:
        rows = rows.filter(name__icontains=query)
    return render(request, 'dashboard/edition/country_list.html', {
        'rows': rows, 'q': query, 'can_edit': can_edit(request.user),
        'active_tab': 'countries',
    })


@creator_required
@require_http_methods(['GET', 'POST'])
def country_create(request):
    form = CountryCreateForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        country = form.save()
        return redirect('dashboard:country_detail', pk=country.pk)
    return render(request, 'dashboard/edition/create.html', {
        'form': form, 'active_tab': 'countries', 'title': _l('Nouveau pays'),
        'submit_label': _l('Créer le pays'),
        'action': reverse('dashboard:country_create'),
        'cancel_url': reverse('dashboard:country_list'),
    })


@login_required
@require_GET
def country_detail(request, pk):
    return _render_detail(request, get_object_or_404(Country, pk=pk))


@creator_required
@require_POST
def country_card(request, pk, card):
    country = get_object_or_404(Country, pk=pk)
    return card_post(request, country, CARDS, card, _render_detail,
                     reverse('dashboard:country_detail', args=[pk]))
