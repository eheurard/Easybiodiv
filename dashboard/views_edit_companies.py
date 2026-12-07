"""Page Édition — entreprises : liste, création et fiche (spec 2026-12-07, §7.3)."""
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Max, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext_lazy as _l
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .decorators import creator_required
from .edition_cards import EditCard, can_edit, card_contexts, card_post
from .forms_edition import (
    CompanyForm, CompanyOwnershipFormSet, EmissionGridForm, EmployeeFormSet, PolicyFormSet,
    RevenueFormSet, SubsectorRevenueFormSet, asset_choices, currency_codes,
    policy_level_choices, subsector_choices,
)
from .models import Company
from .services.company_emissions import save_emissions
from .services.ownerships import save_ownerships


def _revenues(company, data):
    return RevenueFormSet(data, instance=company, prefix='revenues',
                          form_kwargs={'currency_codes': currency_codes()})


def _policies(company, data):
    return PolicyFormSet(data, instance=company, prefix='policies',
                         form_kwargs={'level_choices': policy_level_choices()})


def _ownerships(company, data):
    return CompanyOwnershipFormSet(data, instance=company, prefix='ownerships',
                                   form_kwargs={'party_choices': asset_choices()})


def _subsector_revenues(company, data):
    return SubsectorRevenueFormSet(data, instance=company, prefix='subsector_revenues',
                                   form_kwargs={'subsector_options': subsector_choices()})


CARDS = {card.key: card for card in (
    EditCard('identite', _l('Identité'), 'fields',
             lambda company, data: CompanyForm(data, instance=company)),
    EditCard('salaries', _l('Salariés'), 'table',
             lambda company, data: EmployeeFormSet(data, instance=company,
                                                   prefix='employees')),
    EditCard('politiques', _l('Politiques'), 'table', _policies),
    EditCard('chiffre-affaires', _l("Chiffre d'affaires"), 'table', _revenues),
    EditCard('ca-sous-secteurs', _l("Chiffre d'affaires par sous-secteur"), 'table',
             _subsector_revenues),
    EditCard('emissions', _l('Émissions de CO₂ déclarées'), 'grid',
             lambda company, data: EmissionGridForm(company, data),
             save=lambda form, company, user: save_emissions(
                 company, form.cleaned_data['values'], user),
             template='dashboard/edition/_emissions_card.html'),
    EditCard('actifs', _l('Actifs détenus'), 'table', _ownerships,
             save=lambda formset, company, user: save_ownerships(formset, user),
             template='dashboard/edition/_ownerships_card.html'),
)}


def _render_detail(request, company, failed=None):
    return render(request, 'dashboard/edition/company_detail.html', {
        'company': company, 'object_name': company.name, 'list_label': _l('Entreprises'),
        'list_url': reverse('dashboard:company_list'),
        'cards': card_contexts(request, company, CARDS, 'dashboard:company_card', failed),
    })


@login_required
@require_GET
def company_list(request):
    query = request.GET.get('q', '').strip()
    rows = Company.objects.order_by('name').annotate(
        # Détentions en cours (`Ownership.objects.valid_in(None)`) : sans année de fin.
        asset_count=Count('ownerships__asset', distinct=True,
                          filter=Q(ownerships__end_year__isnull=True)),
        last_revenue_year=Max('company_revenue__year'),
    )
    if query:
        rows = rows.filter(name__icontains=query)
    return render(request, 'dashboard/edition/company_list.html', {
        'rows': rows, 'q': query, 'can_edit': can_edit(request.user),
        'active_tab': 'companies',
    })


@creator_required
@require_http_methods(['GET', 'POST'])
def company_create(request):
    form = CompanyForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        company = form.save()
        return redirect('dashboard:company_detail', pk=company.pk)
    return render(request, 'dashboard/edition/create.html', {
        'form': form, 'active_tab': 'companies', 'title': _l('Nouvelle entreprise'),
        'submit_label': _l("Créer l'entreprise"),
        'action': reverse('dashboard:company_create'),
        'cancel_url': reverse('dashboard:company_list'),
    })


@login_required
@require_GET
def company_detail(request, pk):
    return _render_detail(request, get_object_or_404(Company, pk=pk))


@creator_required
@require_POST
def company_card(request, pk, card):
    company = get_object_or_404(Company, pk=pk)
    return card_post(request, company, CARDS, card, _render_detail,
                     reverse('dashboard:company_detail', args=[pk]))
