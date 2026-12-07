"""Page Édition : onglets, listes et fiches éditables (spec 2026-12-07)."""
from django import forms
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .edition_cards import display_value
from .models import (
    Asset, CharacterizationFactor, Commodity, Company, Company_Revenue_Sector, Country,
    ImpactCategory, ImpactMethod, Sector, SectorCreditProfile, SubnationalRegion, SubSector,
)
from .testing import formset_data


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
