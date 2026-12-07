"""Page Édition : onglets, listes et fiches éditables (spec 2026-12-07)."""
from django import forms
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .edition_cards import display_value
from .models import (
    Asset, CharacterizationFactor, Commodity, Company, Company_Policy, Company_Revenue,
    Company_Revenue_Sector, Country, Currency, ESG_data, Flow, FlowKind, ImpactCategory,
    ImpactMethod, Ownership, Policy_Level, Policy_Subcategory, Policy_Type, Sector,
    SectorCreditProfile, SubnationalRegion, SubSector,
)
from .services.company_emissions import raw_emissions, save_emissions
from .services.flows import declared_emissions
from .testing import formset_data, make_declared_emission, make_production


def _users():
    user_model = get_user_model()
    creator = user_model.objects.create_user('createur', password='x', role='CREATOR')
    subscriber = user_model.objects.create_user('abonne', password='x')
    return creator, subscriber


class EditionShellTests(TestCase):
    def setUp(self):
        self.creator, self.subscriber = _users()
        self.soy = Commodity.objects.create(name='Soja')
        self.client.force_login(self.subscriber)

    def test_commodity_paths_moved(self):
        self.assertEqual(reverse('dashboard:commodity_list'), '/edition/commodites/')
        self.assertEqual(reverse('dashboard:commodity_detail', args=[7]),
                         '/edition/commodites/7/')

    def test_edition_root_redirects_to_commodities(self):
        self.assertRedirects(self.client.get('/edition/'), '/edition/commodites/')

    def test_old_commodity_urls_redirect_permanently(self):
        response = self.client.get(f'/commodites/{self.soy.pk}/?lieu=global')
        self.assertEqual(response.status_code, 301)
        self.assertEqual(response['Location'],
                         f'/edition/commodites/{self.soy.pk}/?lieu=global')
        self.assertEqual(self.client.get('/commodites/')['Location'], '/edition/commodites/')

    def test_tabs_on_commodity_list(self):
        html = self.client.get(reverse('dashboard:commodity_list')).content.decode()
        for name in ('commodity_list', 'sector_list', 'company_list', 'asset_list',
                     'country_list'):
            self.assertIn(f'href="{reverse("dashboard:" + name)}"', html)
        self.assertIn('aria-current="page"', html)

    def test_sidebar_link_is_edition(self):
        html = self.client.get(reverse('dashboard:index')).content.decode()
        self.assertIn(f'href="{reverse("dashboard:commodity_list")}"', html)
        self.assertIn('Édition', html)

    def test_detail_loads_edition_assets(self):
        html = self.client.get(
            reverse('dashboard:commodity_detail', args=[self.soy.pk])).content.decode()
        self.assertIn('dashboard/css/edition.css', html)
        self.assertIn('dashboard/js/edition.js', html)


def _country(name='France', **extra):
    return Country.objects.create(name=name, water_ownership='Public',
                                  land_ownership='Mixte', **extra)


class CountrySheetTests(TestCase):
    def setUp(self):
        self.creator, self.subscriber = _users()
        self.fr = _country()
        _country('Espagne')
        self.idf = SubnationalRegion.objects.create(name='IDF', country=self.fr)
        self.usine = Asset.objects.create(name='Usine', latitude=48.8, longitude=2.3,
                                          country=self.fr, subnational_region=self.idf)
        self.detail = reverse('dashboard:country_detail', args=[self.fr.pk])

    def _card(self, key):
        return reverse('dashboard:country_card', args=[self.fr.pk, key])

    def _losses(self, agriculture):
        return {'biodiversity_loss_agriculture': agriculture,
                'biodiversity_loss_urbanization': '0', 'biodiversity_loss_mining': '3'}

    def test_list_requires_login(self):
        response = self.client.get(reverse('dashboard:country_list'))
        self.assertEqual(response.status_code, 302)

    def test_list_shows_counts_and_filters(self):
        self.client.force_login(self.subscriber)
        response = self.client.get(reverse('dashboard:country_list'), {'q': 'fra'})
        self.assertContains(response, 'France')
        self.assertNotContains(response, 'Espagne')
        rows = response.context['rows']
        self.assertEqual((rows[0].region_count, rows[0].asset_count), (1, 1))

    def test_detail_read_only_for_subscriber(self):
        self.client.force_login(self.subscriber)
        response = self.client.get(self.detail)
        self.assertContains(response, 'id="card-gouvernance"')
        self.assertNotContains(response, 'data-edit-toggle')

    def test_detail_editable_for_creator(self):
        self.client.force_login(self.creator)
        self.assertContains(self.client.get(self.detail), 'data-edit-toggle')

    def test_card_post_forbidden_for_subscriber(self):
        self.client.force_login(self.subscriber)
        response = self.client.post(self._card('pertes'), self._losses('12'))
        self.assertEqual(response.status_code, 403)
        self.fr.refresh_from_db()
        self.assertEqual(self.fr.biodiversity_loss_agriculture, 0)

    def test_unknown_card_404(self):
        self.client.force_login(self.creator)
        self.assertEqual(self.client.post(self._card('nimporte'), {}).status_code, 404)

    def test_creator_updates_losses(self):
        self.client.force_login(self.creator)
        response = self.client.post(self._card('pertes'), self._losses('12.5'))
        self.assertRedirects(response, self.detail + '#card-pertes',
                             fetch_redirect_response=False)
        self.fr.refresh_from_db()
        self.assertEqual(self.fr.biodiversity_loss_agriculture, 12.5)

    def test_invalid_post_reopens_card(self):
        self.client.force_login(self.creator)
        response = self.client.post(self._card('pertes'), self._losses('abc'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="card-pertes"')
        self.assertContains(response, 'data-editing="true"')
        self.fr.refresh_from_db()
        self.assertEqual(self.fr.biodiversity_loss_agriculture, 0)

    def test_create_country(self):
        self.client.force_login(self.creator)
        url = reverse('dashboard:country_create')
        data = {'name': 'Italie', 'water_ownership': 'Public', 'land_ownership': 'Mixte'}
        response = self.client.post(url, data)
        italy = Country.objects.get(name='Italie')
        self.assertRedirects(response, reverse('dashboard:country_detail', args=[italy.pk]),
                             fetch_redirect_response=False)
        response = self.client.post(url, {**data, 'name': ''})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Country.objects.filter(name='').count(), 0)

    def test_create_forbidden_for_subscriber(self):
        self.client.force_login(self.subscriber)
        self.assertEqual(self.client.get(reverse('dashboard:country_create')).status_code, 403)


class DisplayValueTests(TestCase):
    def test_formats(self):
        class AssetForm(forms.ModelForm):
            class Meta:
                model = Asset
                fields = ('near_sensitive_zone', 'type', 'description', 'risk_flood')

        form = AssetForm(instance=Asset(type='Mine', near_sensitive_zone=True,
                                        risk_flood=1234.5))
        self.assertEqual(display_value(form, 'near_sensitive_zone'), 'Oui')
        self.assertEqual(display_value(form, 'type'), 'Mine')
        self.assertEqual(display_value(form, 'description'), '—')
        self.assertIn('1', display_value(form, 'risk_flood'))


class CountryRegionTests(TestCase):
    def setUp(self):
        self.creator, _subscriber = _users()
        self.fr = _country()
        self.idf = SubnationalRegion.objects.create(name='IDF', country=self.fr)
        self.bzh = SubnationalRegion.objects.create(name='Bretagne', country=self.fr)
        self.usine = Asset.objects.create(name='Usine', latitude=48.8, longitude=2.3,
                                          country=self.fr, subnational_region=self.idf)
        self.url = reverse('dashboard:country_card', args=[self.fr.pk, 'regions'])
        self.client.force_login(self.creator)

    def _row(self, region, **extra):
        row = {'id': region.pk, 'name': region.name, 'restoration_cost_m2': '0',
               'Mean_X': '0', 'Mean_Y': '0'}
        row.update(extra)
        return row

    def test_add_and_rename_regions(self):
        response = self.client.post(self.url, formset_data('regions', [
            self._row(self.idf, name='Île-de-France'), self._row(self.bzh),
            {'name': 'Corse', 'restoration_cost_m2': '2,5', 'Mean_X': '9', 'Mean_Y': '42'},
        ], initial=2))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(sorted(self.fr.subnationalregion_set.values_list('name', flat=True)),
                         ['Bretagne', 'Corse', 'Île-de-France'])

    def test_delete_region_without_assets(self):
        method = ImpactMethod.objects.create(name='M')
        category = ImpactCategory.objects.create(method=method, key='k', name='k')
        CharacterizationFactor.objects.create(category=category, value=1, region=self.bzh,
                                              commodity=Commodity.objects.create(name='Blé'))
        response = self.client.post(self.url, formset_data('regions', [
            self._row(self.idf), self._row(self.bzh, DELETE='on')], initial=2))
        self.assertEqual(response.status_code, 302)
        self.assertFalse(SubnationalRegion.objects.filter(pk=self.bzh.pk).exists())
        self.assertFalse(CharacterizationFactor.objects.exists())

    def test_delete_region_with_asset_refused(self):
        response = self.client.post(self.url, formset_data('regions', [
            self._row(self.idf, DELETE='on'), self._row(self.bzh)], initial=2))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(SubnationalRegion.objects.filter(pk=self.idf.pk).exists())
        self.assertTrue(Asset.objects.filter(pk=self.usine.pk).exists())
        self.assertContains(response, 'rattachez-les ailleurs')

    def test_delete_checkbox_carries_confirmation(self):
        response = self.client.get(reverse('dashboard:country_detail', args=[self.fr.pk]))
        self.assertContains(response, 'data-confirm=')

    def test_country_assets_listed(self):
        response = self.client.get(reverse('dashboard:country_detail', args=[self.fr.pk]))
        self.assertContains(response, 'Usine')
        self.assertContains(response, reverse('dashboard:asset_detail', args=[self.usine.pk]))
        self.assertContains(response, reverse('dashboard:asset_list') + f'?pays={self.fr.pk}')


DEPENDENCIES = ('Water_dependency', 'Pollination_dependency', 'Soil_quality_dependency',
                'Carbon_Sequestration', 'Water_purification_dependency',
                'Pest_control_dependency')


class SectorSheetTests(TestCase):
    def setUp(self):
        self.creator, self.subscriber = _users()
        self.sector = Sector.objects.create(name='Agriculture', NACE_code='A')
        self.cereals = SubSector.objects.create(name='Céréales', sector=self.sector)
        SubSector.objects.create(name='Élevage', sector=self.sector)
        self.acme = Company.objects.create(name='Acme')
        Company_Revenue_Sector.objects.create(company=self.acme, subsector=self.cereals,
                                              year=2024, revenue=10)
        self.detail = reverse('dashboard:sector_detail', args=[self.sector.pk])
        self.client.force_login(self.creator)

    def _card(self, key):
        return reverse('dashboard:sector_card', args=[self.sector.pk, key])

    def _credit(self, pd='0,02'):
        return {'pd_baseline': pd, 'ebitda_margin': '0.1', 'ebitda_volatility': '0.2',
                'carbon_pass_through': '0.3', 'source': 'NGFS', 'reference': ''}

    def _subsector_row(self, subsector, **extra):
        row = {'id': subsector.pk, 'name': subsector.name, 'NACE_code': ''}
        row.update({name: 'VL' for name in DEPENDENCIES})
        row.update(extra)
        return row

    def test_list_columns(self):
        response = self.client.get(reverse('dashboard:sector_list'))
        self.assertContains(response, 'Agriculture')
        row = response.context['rows'][0]
        self.assertEqual((row.subsector_count, row.has_credit), (2, False))

    def test_credit_profile_created_on_first_save(self):
        self.assertContains(self.client.get(self.detail), 'Aucun profil de crédit')
        response = self.client.post(self._card('credit'), self._credit())
        self.assertEqual(response.status_code, 302)
        self.assertEqual(SectorCreditProfile.objects.get(sector=self.sector).pd_baseline, 0.02)

    def test_credit_profile_updated_not_duplicated(self):
        self.client.post(self._card('credit'), self._credit())
        self.client.post(self._card('credit'), self._credit('0,05'))
        self.assertEqual(SectorCreditProfile.objects.count(), 1)
        self.assertEqual(SectorCreditProfile.objects.get().pd_baseline, 0.05)

    def test_subsector_dependencies_saved(self):
        other = self.sector.subsector_set.exclude(pk=self.cereals.pk).get()
        response = self.client.post(self._card('sous-secteurs'), formset_data('subsectors', [
            self._subsector_row(self.cereals, Water_dependency='H'),
            self._subsector_row(other)], initial=2))
        self.assertEqual(response.status_code, 302)
        self.cereals.refresh_from_db()
        self.assertEqual(self.cereals.Water_dependency, 'H')

    def test_subsector_invalid_choice_reopens(self):
        response = self.client.post(self._card('sous-secteurs'), formset_data('subsectors', [
            self._subsector_row(self.cereals, Water_dependency='XX')], initial=1))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-editing="true"')

    def test_subsector_delete_confirmation_counts_revenues(self):
        self.assertContains(self.client.get(self.detail), '1 ligne de chiffre')

    def test_linked_companies_listed(self):
        response = self.client.get(self.detail)
        self.assertContains(response, reverse('dashboard:company_detail', args=[self.acme.pk]))

    def test_create_sector(self):
        url = reverse('dashboard:sector_create')
        response = self.client.post(url, {'name': 'Mines', 'NACE_code': 'B'})
        mines = Sector.objects.get(name='Mines')
        self.assertRedirects(response, reverse('dashboard:sector_detail', args=[mines.pk]),
                             fetch_redirect_response=False)
        self.assertEqual(self.client.post(url, {'name': ''}).status_code, 200)


class CompanySheetTests(TestCase):
    def setUp(self):
        self.creator, self.subscriber = _users()
        self.acme = Company.objects.create(name='Acme', isin='FR0000000001', ticker='ACM')
        Currency.objects.create(code='EUR', name='Euro', symbol='€')
        Company_Revenue.objects.create(company=self.acme, year=2024, revenue=100,
                                       currency='XYZ')
        usine = Asset.objects.create(name='Usine', latitude=1, longitude=1,
                                     country=_country())
        Ownership.objects.create(asset=usine, company=self.acme, share='1')
        self.subsector = SubSector.objects.create(
            name='Céréales', sector=Sector.objects.create(name='Agriculture'))
        subcategory = Policy_Subcategory.objects.create(
            name='Eau', policy_type=Policy_Type.objects.create(name='Environnement'))
        self.level = Policy_Level.objects.create(subcategory=subcategory, name='Engagé',
                                                 score=1)
        self.detail = reverse('dashboard:company_detail', args=[self.acme.pk])
        self.client.force_login(self.creator)

    def _card(self, key):
        return reverse('dashboard:company_card', args=[self.acme.pk, key])

    def test_list_columns(self):
        response = self.client.get(reverse('dashboard:company_list'))
        self.assertContains(response, 'FR0000000001')
        row = response.context['rows'][0]
        self.assertEqual((row.asset_count, row.last_revenue_year), (1, 2024))

    def test_identity_saved(self):
        response = self.client.post(self._card('identite'), {
            'name': 'Acme SA', 'description': '', 'isin': 'FR1', 'ticker': 'ACM'})
        self.assertEqual(response.status_code, 302)
        self.acme.refresh_from_db()
        self.assertEqual(self.acme.name, 'Acme SA')

    def test_revenue_row_added_with_currency(self):
        existing = Company_Revenue.objects.get()
        response = self.client.post(self._card('chiffre-affaires'), formset_data('revenues', [
            {'id': existing.pk, 'year': '2024', 'revenue': '100', 'evic': '0', 'ebitda': '0',
             'currency': 'XYZ'},
            {'year': '2025', 'revenue': '1234,5', 'evic': '0', 'ebitda': '0',
             'currency': 'EUR'}], initial=1))
        self.assertEqual(response.status_code, 302)
        added = Company_Revenue.objects.get(year=2025)
        self.assertEqual((added.revenue, added.currency), (1234.5, 'EUR'))

    def test_revenue_keeps_unknown_currency(self):
        self.assertContains(self.client.get(self.detail), '<option value="XYZ" selected>')

    def test_employees_duplicate_year_rejected(self):
        response = self.client.post(self._card('salaries'), formset_data('employees', [
            {'year': '2024', 'employees_number': '10'},
            {'year': '2024', 'employees_number': '12'}]))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(ESG_data.objects.exists())

    def test_employees_saved(self):
        self.client.post(self._card('salaries'), formset_data('employees', [
            {'year': '2024', 'employees_number': '10'}]))
        self.assertEqual(ESG_data.objects.get().employees_number, 10)

    def test_policy_duplicate_level_rejected(self):
        row = {'policy_level': self.level.pk, 'policy_date': '2026-01-01', 'comment': ''}
        response = self.client.post(self._card('politiques'),
                                    formset_data('policies', [row, row]))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Company_Policy.objects.exists())

    def test_policy_saved(self):
        self.client.post(self._card('politiques'), formset_data('policies', [
            {'policy_level': self.level.pk, 'policy_date': '2026-01-01', 'comment': 'ok'}]))
        self.assertEqual(Company_Policy.objects.get().policy_level, self.level)

    def test_revenue_by_subsector_saved(self):
        response = self.client.post(self._card('ca-sous-secteurs'), formset_data(
            'subsector_revenues', [{'year': '2024', 'subsector': self.subsector.pk,
                                    'revenue': '40'}]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Company_Revenue_Sector.objects.get().revenue, 40)

    def test_create_company(self):
        url = reverse('dashboard:company_create')
        response = self.client.post(url, {'name': 'Beta', 'description': '', 'isin': '',
                                          'ticker': ''})
        beta = Company.objects.get(name='Beta')
        self.assertRedirects(response, reverse('dashboard:company_detail', args=[beta.pk]),
                             fetch_redirect_response=False)
        self.assertEqual(self.client.post(url, {'name': ''}).status_code, 200)


class CompanyEmissionTests(TestCase):
    def setUp(self):
        self.creator, _subscriber = _users()
        self.acme = Company.objects.create(name='Acme')
        self.url = reverse('dashboard:company_card', args=[self.acme.pk, 'emissions'])

    def _emit(self, year, scope, value, **extra):
        flow = make_declared_emission(company=self.acme, year=year, scope=scope, value=value)
        if extra:
            Flow.objects.filter(pk=flow.pk).update(**extra)
        return flow

    def test_raw_emissions_keep_all_scopes(self):
        self._emit(2023, 'Scope 1', 10)
        self._emit(2023, 'Scope 1+2', 30)
        self.assertEqual(raw_emissions(self.acme),
                         {2023: {'Scope 1': 10.0, 'Scope 1+2': 30.0}})

    def test_save_creates_and_is_read_by_esg(self):
        save_emissions(self.acme, {2024: {'Scope 1': 5.0, 'Scope 3': 7.0}}, self.creator)
        self.assertEqual(declared_emissions(self.acme), {2024: {'Scope 1': 5.0, 'Scope 3': 7.0}})
        self.assertEqual(Flow.objects.get(scope='Scope 1').created_by, self.creator)

    def test_empty_cell_deletes_duplicates(self):
        self._emit(2023, 'Scope 1', 4)
        self._emit(2023, 'Scope 1', 6)
        save_emissions(self.acme, {2023: {'Scope 1': None}}, self.creator)
        self.assertFalse(Flow.objects.exists())

    def test_value_merges_duplicates(self):
        self._emit(2023, 'Scope 1', 4)
        self._emit(2023, 'Scope 1', 6)
        save_emissions(self.acme, {2023: {'Scope 1': 12.0}}, self.creator)
        self.assertEqual(list(Flow.objects.values_list('quantity', flat=True)), [12.0])

    def test_single_flow_updated_keeps_source(self):
        flow = self._emit(2023, 'Scope 2', 4, source='CDP')
        save_emissions(self.acme, {2023: {'Scope 2': 9.0}}, self.creator)
        flow.refresh_from_db()
        self.assertEqual((flow.quantity, flow.source), (9.0, 'CDP'))

    def test_other_flows_untouched(self):
        usine = Asset.objects.create(name='Usine', latitude=1, longitude=1, country=_country())
        make_production(commodity=Commodity.objects.create(name='Blé'), year=2023,
                        production=5, asset=usine)
        Flow.objects.create(kind=FlowKind.EMISSION, what=Commodity.objects.technical('co2'),
                            from_asset=usine, to_environment=True, scope='Scope 1',
                            year=2023, quantity=3)
        save_emissions(self.acme, {2023: {'Scope 1': None}}, self.creator)
        self.assertEqual(Flow.objects.count(), 2)

    def _grid(self, rows):
        data = {'rows': str(len(rows))}
        for index, (year, cells) in enumerate(rows):
            data[f'y{index}-year'] = year
            for scope_index, value in cells.items():
                data[f'y{index}-{scope_index}'] = value
        return data

    def test_grid_post_via_card(self):
        self.client.force_login(self.creator)
        response = self.client.post(self.url, self._grid([('2024', {0: '12,5', 3: '40'})]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(raw_emissions(self.acme), {2024: {'Scope 1': 12.5, 'Scope 3': 40.0}})

    def test_grid_removed_year_deletes_its_flows(self):
        self._emit(2022, 'Scope 1', 4)
        self.client.force_login(self.creator)
        data = {**self._grid([('', {})]), 'y0-orig': '2022'}
        response = self.client.post(self.url, data)
        self.assertEqual(response.status_code, 302)
        self.assertFalse(Flow.objects.exists())

    def test_grid_rejects_duplicate_year_and_negative(self):
        self.client.force_login(self.creator)
        for rows in ([('2024', {0: '1'}), ('2024', {1: '2'})], [('2024', {0: '-1'})],
                     [('', {0: '5'})]):
            response = self.client.post(self.url, self._grid(rows))
            self.assertEqual(response.status_code, 200)
            self.assertContains(response, 'data-editing="true"')
        self.assertFalse(Flow.objects.exists())

    def test_grid_shown_on_detail(self):
        self._emit(2023, 'Scope 1', 10)
        self.client.force_login(self.creator)
        response = self.client.get(reverse('dashboard:company_detail', args=[self.acme.pk]))
        self.assertContains(response, 'id="card-emissions"')
        self.assertContains(response, 'Scope 1+2+3')


class OwnershipCardTests(TestCase):
    def setUp(self):
        self.creator, _subscriber = _users()
        self.acme = Company.objects.create(name='Acme')
        self.other = Company.objects.create(name='Beta')
        self.usine = Asset.objects.create(name='Usine', latitude=1, longitude=1,
                                          country=_country())
        self.url = reverse('dashboard:company_card', args=[self.acme.pk, 'actifs'])
        self.client.force_login(self.creator)

    def _row(self, share='1', start='2020', end='', **extra):
        row = {'asset': self.usine.pk, 'share': share, 'start_year': start, 'end_year': end,
               'description': ''}
        row.update(extra)
        return row

    def test_add_ownership(self):
        response = self.client.post(self.url, formset_data('ownerships', [self._row('0,5')]))
        self.assertEqual(response.status_code, 302)
        ownership = Ownership.objects.get()
        self.assertEqual((str(ownership.share), ownership.created_by), ('0.5000', self.creator))

    def test_delete_and_recreate_same_period_in_one_post(self):
        old = Ownership.objects.create(asset=self.usine, company=self.acme, share='1',
                                       start_year=2020)
        response = self.client.post(self.url, formset_data('ownerships', [
            self._row(id=old.pk, DELETE='on'), self._row()], initial=1))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Ownership.objects.count(), 1)
        self.assertNotEqual(Ownership.objects.get().pk, old.pk)

    def test_two_new_overlapping_rows_rejected(self):
        response = self.client.post(self.url, formset_data('ownerships', [
            self._row('0,5'), self._row('0,5')]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'chevauche')
        self.assertFalse(Ownership.objects.exists())

    def test_share_overflow_with_other_company_rejected(self):
        Ownership.objects.create(asset=self.usine, company=self.other, share='0.7')
        response = self.client.post(self.url, formset_data('ownerships', [self._row('0,5')]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'dépasse 100')
        self.assertEqual(Ownership.objects.count(), 1)

    def test_rejected_delete_is_rolled_back(self):
        old = Ownership.objects.create(asset=self.usine, company=self.acme, share='1',
                                       start_year=2010, end_year=2015)
        Ownership.objects.create(asset=self.usine, company=self.other, share='0.7')
        response = self.client.post(self.url, formset_data('ownerships', [
            self._row(id=old.pk, start='2010', end='2015', DELETE='on'), self._row('0,5')],
            initial=1))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(Ownership.objects.filter(pk=old.pk).exists())
        self.assertContains(response, f'value="{old.pk}"')

    def test_years_order_rejected(self):
        response = self.client.post(self.url, formset_data('ownerships', [
            self._row(start='2025', end='2020')]))
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Ownership.objects.exists())

    def test_read_shows_share_label_and_asset_link(self):
        Ownership.objects.create(asset=self.usine, company=self.acme, share='0.75')
        response = self.client.get(reverse('dashboard:company_detail', args=[self.acme.pk]))
        self.assertContains(response, '75%')
        self.assertContains(response, reverse('dashboard:asset_detail', args=[self.usine.pk]))


class AssetSheetTests(TestCase):
    def setUp(self):
        self.creator, self.subscriber = _users()
        self.fr = _country()
        self.es = _country('Espagne')
        self.idf = SubnationalRegion.objects.create(name='IDF', country=self.fr)
        self.madrid = SubnationalRegion.objects.create(name='Madrid', country=self.es)
        self.usine = Asset.objects.create(name='Usine', latitude=48.8, longitude=2.3,
                                          country=self.fr, subnational_region=self.idf)
        self.detail = reverse('dashboard:asset_detail', args=[self.usine.pk])
        self.client.force_login(self.creator)

    def _card(self, key):
        return reverse('dashboard:asset_card', args=[self.usine.pk, key])

    def _location(self, **extra):
        data = {'latitude': '45,5', 'longitude': '4,8', 'country': self.fr.pk,
                'subnational_region': self.idf.pk}
        data.update(extra)
        return data

    def test_list_paginated_by_50(self):
        Asset.objects.bulk_create(
            Asset(name=f'Site {i:02}', latitude=0, longitude=0, country=self.es)
            for i in range(50))
        response = self.client.get(reverse('dashboard:asset_list'))
        self.assertEqual(len(response.context['rows']), 50)
        self.assertContains(response, '?page=2')

    def test_list_filtered_by_country_keeps_filter_in_pagination(self):
        Asset.objects.bulk_create(
            Asset(name=f'Site {i:02}', latitude=0, longitude=0, country=self.es)
            for i in range(51))
        response = self.client.get(reverse('dashboard:asset_list'), {'pays': self.es.pk})
        self.assertNotContains(response, reverse('dashboard:asset_detail', args=[self.usine.pk]))
        self.assertContains(response, f'pays={self.es.pk}&amp;page=2')

    def test_list_filtered_by_owning_company(self):
        acme = Company.objects.create(name='Acme')
        mine = Asset.objects.create(name='Mine', latitude=0, longitude=0, country=self.es)
        sold = Asset.objects.create(name='Vendu', latitude=0, longitude=0, country=self.es)
        Ownership.objects.create(asset=mine, company=acme, share='0.5')
        Ownership.objects.create(asset=sold, company=acme, share='1', end_year=2020)
        response = self.client.get(reverse('dashboard:asset_list'), {'entreprise': acme.pk})
        self.assertEqual([a.pk for a in response.context['rows']], [mine.pk])
        self.assertContains(response, f'<option value="{acme.pk}" selected>')

    def test_list_company_filter_kept_in_pagination(self):
        acme = Company.objects.create(name='Acme')
        for index in range(51):
            asset = Asset.objects.create(name=f'Site {index:02}', latitude=0, longitude=0,
                                         country=self.es)
            Ownership.objects.create(asset=asset, company=acme, share='1')
        response = self.client.get(reverse('dashboard:asset_list'),
                                   {'pays': self.es.pk, 'entreprise': acme.pk})
        self.assertContains(response, f'pays={self.es.pk}&amp;entreprise={acme.pk}&amp;page=2')

    def test_reset_link_only_when_filtered(self):
        url = reverse('dashboard:asset_list')
        self.assertNotContains(self.client.get(url), 'Effacer les filtres')
        response = self.client.get(url, {'pays': self.fr.pk})
        self.assertContains(response, f'href="{url}">Effacer les filtres<')

    def test_empty_result_keeps_filter_bar(self):
        response = self.client.get(reverse('dashboard:asset_list'), {'q': 'zzz'})
        self.assertContains(response, 'class="edition-filters"')
        self.assertContains(response, 'Aucun résultat pour ces filtres.')

    def test_pagination_shows_range_and_total(self):
        Asset.objects.bulk_create(
            Asset(name=f'Site {i:02}', latitude=0, longitude=0, country=self.es)
            for i in range(51))
        response = self.client.get(reverse('dashboard:asset_list'))
        self.assertContains(response, '<span class="edition-list__count">52</span>')
        self.assertContains(response, '1–50 sur 52')

    def test_all_edition_lists_share_the_filter_bar(self):
        for name in ('commodity_list', 'sector_list', 'company_list', 'asset_list',
                     'country_list'):
            self.assertContains(self.client.get(reverse(f'dashboard:{name}')),
                                'class="edition-filters"')

    def test_list_invalid_company_filter_ignored(self):
        response = self.client.get(reverse('dashboard:asset_list'), {'entreprise': 'abc'})
        self.assertEqual(len(response.context['rows']), 1)

    def test_list_holder_count(self):
        Ownership.objects.create(asset=self.usine, company=Company.objects.create(name='A'),
                                 share='1')
        response = self.client.get(reverse('dashboard:asset_list'))
        self.assertEqual(response.context['rows'][0].holder_count, 1)

    def test_location_saved(self):
        response = self.client.post(self._card('localisation'), self._location())
        self.assertEqual(response.status_code, 302)
        self.usine.refresh_from_db()
        self.assertEqual((self.usine.latitude, self.usine.longitude), (45.5, 4.8))

    def test_region_of_other_country_rejected(self):
        response = self.client.post(self._card('localisation'),
                                    self._location(subnational_region=self.madrid.pk))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "appartient pas au pays")
        self.usine.refresh_from_db()
        self.assertEqual(self.usine.subnational_region, self.idf)

    def test_latitude_out_of_range_rejected(self):
        response = self.client.post(self._card('localisation'), self._location(latitude='95'))
        self.assertEqual(response.status_code, 200)

    def test_risk_out_of_range_rejected(self):
        data = {name: '0' for name in (
            'risk_water_stress', 'risk_wildfire', 'risk_cyclone', 'risk_drought',
            'risk_flood', 'risk_coastal_inundation', 'risk_heatwave',
            'risk_temperature_variation', 'risk_precipitation_variation')}
        response = self.client.post(self._card('aleas'), {**data, 'risk_flood': '6'})
        self.assertEqual(response.status_code, 200)
        response = self.client.post(self._card('aleas'), {**data, 'risk_flood': '3,5'})
        self.assertEqual(response.status_code, 302)
        self.usine.refresh_from_db()
        self.assertEqual(self.usine.risk_flood, 3.5)

    def test_sensitive_zone_saved(self):
        response = self.client.post(self._card('zone-sensible'), {
            'near_sensitive_zone': 'on', 'sensitive_zone_type': 'NATURA_2000',
            'sensitive_zone_name': 'Marais', 'sensitive_zone_area_ha': '12'})
        self.assertEqual(response.status_code, 302)
        self.usine.refresh_from_db()
        self.assertTrue(self.usine.near_sensitive_zone)

    def test_holders_card_reuses_ownership_rules(self):
        acme = Company.objects.create(name='Acme')
        Ownership.objects.create(asset=self.usine, company=acme, share='1', start_year=2020)
        response = self.client.post(self._card('detenteurs'), formset_data('holders', [
            {'company': acme.pk, 'share': '0,5', 'start_year': '2021', 'end_year': '',
             'description': ''}]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Ownership.objects.count(), 1)

    def test_create_asset_requires_coordinates(self):
        url = reverse('dashboard:asset_create')
        data = {'name': 'Mine', 'type': 'Mine', 'description': '', 'latitude': '',
                'longitude': '1', 'country': self.es.pk, 'subnational_region': ''}
        self.assertEqual(self.client.post(url, data).status_code, 200)
        response = self.client.post(url, {**data, 'latitude': '40,4'})
        mine = Asset.objects.get(name='Mine')
        self.assertRedirects(response, reverse('dashboard:asset_detail', args=[mine.pk]),
                             fetch_redirect_response=False)

    def test_minimap_container_present(self):
        response = self.client.get(self.detail)
        self.assertContains(response, 'id="asset-minimap"')
        self.assertContains(response, 'data-lat="48.8"')
        self.assertContains(response, 'maplibre-gl')

    def test_region_options_tagged_with_country(self):
        response = self.client.get(self.detail)
        self.assertContains(response, f'data-country="{self.es.pk}"')


class DetailQueryCountTests(TestCase):
    """Le nombre de requêtes d'une fiche ne croît pas avec le nombre de lignes."""

    def setUp(self):
        self.creator, _subscriber = _users()
        self.client.force_login(self.creator)

    def _queries(self, url):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as queries:
            self.assertEqual(self.client.get(url).status_code, 200)
        return len(queries)

    def _company_rows(self, company, year):
        subcategory = Policy_Subcategory.objects.create(
            name=f'S{year}', policy_type=Policy_Type.objects.create(name=f'T{year}'))
        level = Policy_Level.objects.create(subcategory=subcategory, name='N', score=1)
        Company_Policy.objects.create(company=company, policy_level=level)
        Company_Revenue.objects.create(company=company, year=year, revenue=1, currency='EUR')
        ESG_data.objects.create(company=company, year=year, employees_number=1)
        subsector = SubSector.objects.create(
            name=f'SS{year}', sector=Sector.objects.create(name=f'Sec{year}'))
        Company_Revenue_Sector.objects.create(company=company, subsector=subsector,
                                              year=year, revenue=1)
        asset = Asset.objects.create(name=f'A{year}', latitude=0, longitude=0,
                                     country=self.country)
        Ownership.objects.create(asset=asset, company=company, share='1')

    def test_company_detail(self):
        self.country = _country()
        company = Company.objects.create(name='Acme')
        url = reverse('dashboard:company_detail', args=[company.pk])
        self._company_rows(company, 2020)
        one = self._queries(url)
        for year in range(2021, 2026):
            self._company_rows(company, year)
        self.assertEqual(self._queries(url), one)

    def test_country_detail(self):
        country = _country()
        url = reverse('dashboard:country_detail', args=[country.pk])
        SubnationalRegion.objects.create(name='R0', country=country)
        one = self._queries(url)
        for index in range(1, 6):
            SubnationalRegion.objects.create(name=f'R{index}', country=country)
        self.assertEqual(self._queries(url), one)

    def test_sector_detail(self):
        sector = Sector.objects.create(name='Agri')
        url = reverse('dashboard:sector_detail', args=[sector.pk])
        SubSector.objects.create(name='S0', sector=sector)
        one = self._queries(url)
        for index in range(1, 6):
            SubSector.objects.create(name=f'S{index}', sector=sector)
        self.assertEqual(self._queries(url), one)


class ReviewFixTests(TestCase):
    """Corrections issues de la revue finale de la branche."""

    def setUp(self):
        self.creator, _subscriber = _users()
        self.client.force_login(self.creator)
        self.fr = _country()

    def _holders(self, shares):
        asset = Asset.objects.create(name='Usine', latitude=1, longitude=2, country=self.fr)
        ownerships = [
            Ownership.objects.create(asset=asset, company=Company.objects.create(name=name),
                                     share=share)
            for name, share in shares]
        return asset, ownerships

    def _post_holders(self, asset, rows):
        url = reverse('dashboard:asset_card', args=[asset.pk, 'detenteurs'])
        data = [{'id': o.pk, 'company': o.company_id, 'share': share, 'start_year': '',
                 'end_year': '', 'description': ''} for o, share in rows]
        return self.client.post(url, formset_data('holders', data, initial=len(data)))

    def test_maplibre_loads_before_edition_js_on_asset_sheet(self):
        asset = Asset.objects.create(name='Usine', latitude=1, longitude=2, country=self.fr)
        html = self.client.get(
            reverse('dashboard:asset_detail', args=[asset.pk])).content.decode()
        self.assertLess(html.index('maplibre-gl.js'), html.index('dashboard/js/edition.js'))

    def test_hidden_card_fields_are_not_displayed(self):
        from django.contrib.staticfiles import finders
        with open(finders.find('dashboard/css/edition.css'), encoding='utf-8') as css:
            self.assertIn('.cdash-field[hidden]', css.read())

    def test_rebalancing_shares_in_one_post(self):
        asset, (first, second) = self._holders([('Acme', '0.4'), ('Beta', '0.6')])
        response = self._post_holders(asset, [(first, '0,6'), (second, '0,4')])
        self.assertEqual(response.status_code, 302)
        first.refresh_from_db()
        self.assertEqual(str(first.share), '0.6000')

    def test_rebalancing_still_refuses_a_real_overflow(self):
        asset, (first, second) = self._holders([('Acme', '0.4'), ('Beta', '0.6')])
        response = self._post_holders(asset, [(first, '0,6'), (second, '0,6')])
        self.assertEqual(response.status_code, 200)
        first.refresh_from_db()
        self.assertEqual(str(first.share), '0.4000')

    def test_emission_grid_keeps_years_absent_from_the_form(self):
        acme = Company.objects.create(name='Acme')
        make_declared_emission(company=acme, year=2022, scope='Scope 1', value=4)
        url = reverse('dashboard:company_card', args=[acme.pk, 'emissions'])
        # Formulaire chargé avant l'ajout de 2022 : une seule ligne, vide.
        response = self.client.post(url, {'rows': '1', 'y0-year': '2024', 'y0-0': '1'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(raw_emissions(acme),
                         {2022: {'Scope 1': 4.0}, 2024: {'Scope 1': 1.0}})

    def test_emission_grid_renaming_a_year_moves_it(self):
        acme = Company.objects.create(name='Acme')
        make_declared_emission(company=acme, year=2022, scope='Scope 1', value=4)
        url = reverse('dashboard:company_card', args=[acme.pk, 'emissions'])
        response = self.client.post(url, {'rows': '1', 'y0-orig': '2022', 'y0-year': '2023',
                                          'y0-0': '4'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(raw_emissions(acme), {2023: {'Scope 1': 4.0}})

    def test_failed_card_read_view_shows_database_values(self):
        url = reverse('dashboard:country_card', args=[self.fr.pk, 'pertes'])
        response = self.client.post(url, {'biodiversity_loss_agriculture': '77,7',
                                          'biodiversity_loss_urbanization': 'abc',
                                          'biodiversity_loss_mining': '0'})
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, '<dd>77,7</dd>')

    def test_failed_ownership_read_view_shows_database_values(self):
        asset, (beta, acme) = self._holders([('Beta', '0.7'), ('Acme', '0.3')])
        response = self._post_holders(asset, [(beta, '0,7'), (acme, '0,9')])
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, '90%')
        self.assertContains(response, '30%')
