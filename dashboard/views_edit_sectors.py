"""Page Édition — secteurs : liste, création et fiche (spec 2026-12-07, §7.2)."""
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Exists, OuterRef
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _l
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .decorators import creator_required
from .edition_cards import EditCard, can_edit, card_contexts, card_post
from .forms_edition import SectorCreditForm, SectorForm, SubSectorFormSet
from .models import Company, Sector, SectorCreditProfile


def _credit_form(sector, data):
    profile = SectorCreditProfile.objects.filter(sector=sector).first()
    form = SectorCreditForm(data, instance=profile or SectorCreditProfile(sector=sector))
    form.empty_message = _l('Aucun profil de crédit.')
    return form


CARDS = {card.key: card for card in (
    EditCard('identite', _l('Identité'), 'fields',
             lambda sector, data: SectorForm(data, instance=sector)),
    EditCard('credit', _l('Profil de crédit'), 'fields', _credit_form),
    EditCard('sous-secteurs', _l('Sous-secteurs'), 'table',
             lambda sector, data: SubSectorFormSet(data, instance=sector, prefix='subsectors'),
             template='dashboard/edition/_subsectors_card.html'),
)}


def _render_detail(request, sector, failed=None):
    companies = (Company.objects.filter(company_revenue_sector__subsector__sector=sector)
                 .distinct().order_by('name'))
    return render(request, 'dashboard/edition/sector_detail.html', {
        'sector': sector, 'object_name': sector.name, 'list_label': _l('Secteurs'),
        'list_url': reverse('dashboard:sector_list'),
        'cards': card_contexts(request, sector, CARDS, 'dashboard:sector_card', failed),
        'companies': companies,
    })


@login_required
@require_GET
def sector_list(request):
    query = request.GET.get('q', '').strip()
    rows = Sector.objects.order_by('name').annotate(
        subsector_count=Count('subsector'),
        has_credit=Exists(SectorCreditProfile.objects.filter(sector=OuterRef('pk'))),
    )
    if query:
        rows = rows.filter(name__icontains=query)
    return render(request, 'dashboard/edition/sector_list.html', {
        'rows': rows, 'q': query, 'can_edit': can_edit(request.user),
        'active_tab': 'sectors',
    })


@creator_required
@require_http_methods(['GET', 'POST'])
def sector_create(request):
    form = SectorForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        sector = form.save()
        return redirect('dashboard:sector_detail', pk=sector.pk)
    return render(request, 'dashboard/edition/create.html', {
        'form': form, 'active_tab': 'sectors', 'title': _l('Nouveau secteur'),
        'submit_label': _l('Créer le secteur'),
        'action': reverse('dashboard:sector_create'),
        'cancel_url': reverse('dashboard:sector_list'),
    })


@login_required
@require_GET
def sector_detail(request, pk):
    return _render_detail(request, get_object_or_404(Sector, pk=pk))


@creator_required
@require_POST
def sector_card(request, pk, card):
    sector = get_object_or_404(Sector, pk=pk)
    return card_post(request, sector, CARDS, card, _render_detail,
                     reverse('dashboard:sector_detail', args=[pk]))
