"""Page Édition : onglets, listes et fiches éditables (spec 2026-12-07)."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Commodity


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
