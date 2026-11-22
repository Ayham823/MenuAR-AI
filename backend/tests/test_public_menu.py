from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from backend.app.main import create_app
from backend.app.menus import parse_origin, qr_png
from backend.app.worker import process_one


class PublicMenuTests(unittest.TestCase):
    def setUp(self):
        self.folder = TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.app = create_app(Path(self.folder.name))
        self.store = self.app.state.store
        self.first = self.store.create_owner('Demo kitchen')
        self.second = self.store.create_owner('Other kitchen')
        self.client = TestClient(self.app, base_url='http://localhost:8010')
        self.addCleanup(self.client.close)
        image = BytesIO()
        Image.new('RGB', (2, 2), 'green').save(image, 'PNG')
        self.image = image.getvalue()

    def menu_data(self, owner):
        return self.client.get(f"/public/menus/{owner['id']}")

    def ready_dish(self, owner, name):
        headers = {'Authorization': f"Bearer {owner['token']}"}
        created = self.client.post('/dishes', json={'name': name, 'description': 'Sample'}, headers=headers)
        self.assertEqual(created.status_code, 201)
        dish_id = created.json()['id']
        uploaded = self.client.post(f'/dishes/{dish_id}/image', headers=headers,
                                    files={'file': ('image.png', self.image, 'image/png')})
        self.assertEqual(uploaded.status_code, 202)
        process_one(self.store)
        return dish_id, uploaded.json()['id']

    def action(self, owner, dish_id, action):
        response = self.client.post(f'/dishes/{dish_id}/{action}',
                                    headers={'Authorization': f"Bearer {owner['token']}"})
        self.assertEqual(response.status_code, 200)

    def publish(self, owner, dish_id):
        self.action(owner, dish_id, 'approve')
        self.action(owner, dish_id, 'publish')

    def test_menu_projects_only_public_dishes_from_the_requested_owner(self):
        first, _ = self.ready_dish(self.first, 'Published first')
        private, _ = self.ready_dish(self.first, 'Unlisted first')
        other, _ = self.ready_dish(self.second, 'Published elsewhere')
        self.publish(self.first, first)
        self.action(self.first, private, 'approve')
        self.publish(self.second, other)
        response = self.menu_data(self.first)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'name': 'Demo kitchen', 'dishes': [
            {'id': first, 'name': 'Published first', 'description': 'Sample'}]})
        self.assertEqual(response.headers['cache-control'], 'no-store')
        self.assertEqual(self.client.get(f'/view/dishes/{private}').status_code, 404)
        self.assertEqual(self.client.get(f'/view/dishes/{private}/qr.png').status_code, 404)
        page = self.client.get(f'/view/dishes/{first}')
        self.assertEqual(self.client.get(f'/view/dishes/{first}/qr.png').content,
                         qr_png(f'http://localhost:8010/view/dishes/{first}'))
        self.assertIn('ar-modes="webxr scene-viewer quick-look"', page.text)
        self.assertIn("viewer.setAttribute('orientation', '0deg -90deg 0deg')", page.text)
        self.assertIn('id="download"', page.text)
        detail = self.client.get(f'/public/dishes/{first}').json()
        self.assertEqual(detail['provider'], 'mock')
        self.assertNotIn('quick_look_url', detail)
        self.assertEqual(self.client.get(detail['model_url']).content[:4], b'glTF')

    def test_quick_look_uses_only_the_current_published_job(self):
        dish, job = self.ready_dish(self.first, 'Quick Look dish')
        package = self.store.root / job / 'model.usdz'
        package.write_bytes(b'fixture for HTTP delivery')
        detail_url = f'/public/dishes/{dish}'
        package_url = f'{detail_url}/ar/{job}/model.usdz'
        self.assertEqual(self.client.get(package_url).status_code, 404)
        self.publish(self.first, dish)
        self.assertEqual(self.client.get(detail_url).json()['quick_look_url'], package_url)
        self.assertIn("setAttribute('ios-src', dish.quick_look_url)",
                      self.client.get(f'/view/dishes/{dish}').text)
        headers = self.client.head(package_url)
        self.assertEqual(headers.status_code, 200)
        self.assertEqual(headers.headers['content-type'], 'model/vnd.usdz+zip')
        self.assertEqual(headers.headers['cache-control'], 'no-store')
        self.assertEqual(headers.content, b'')
        partial = self.client.get(package_url, headers={'Range': 'bytes=0-6'})
        self.assertEqual(partial.status_code, 206)
        self.assertEqual(partial.content, b'fixture')
        self.assertEqual(self.client.get(package_url.replace(job, str(uuid4()))).status_code, 404)

        self.action(self.first, dish, 'unpublish')
        self.assertEqual(self.client.head(package_url).status_code, 404)
        self.action(self.first, dish, 'publish')
        owner = {'Authorization': f"Bearer {self.first['token']}"}
        replaced = self.client.post(f'/dishes/{dish}/image', headers=owner,
                                    files={'file': ('new-image.png', self.image, 'image/png')})
        self.assertEqual(replaced.status_code, 202)
        process_one(self.store)
        self.publish(self.first, dish)
        self.assertNotIn('quick_look_url', self.client.get(detail_url).json())
        self.assertEqual(self.client.get(package_url).status_code, 404)

    def test_unpublish_or_missing_asset_removes_menu_entry_and_dish_page(self):
        dish, job = self.ready_dish(self.first, 'Changing visibility')
        self.publish(self.first, dish)
        self.action(self.first, dish, 'unpublish')
        self.assertEqual(self.menu_data(self.first).json()['dishes'], [])
        self.assertEqual(self.client.get(f'/view/dishes/{dish}').status_code, 404)
        self.action(self.first, dish, 'publish')
        (self.store.root / job / 'model.glb').unlink()
        self.assertEqual(self.menu_data(self.first).json()['dishes'], [])
        self.assertEqual(self.client.get(f'/view/dishes/{dish}').status_code, 404)

    def test_owner_menu_url_and_downloadable_qr(self):
        menu = f"/menu/{self.first['id']}"
        session = self.client.get('/auth/me', headers={'Authorization': f"Bearer {self.first['token']}"})
        self.assertEqual(session.json()['id'], self.first['id'])
        response = self.client.get(menu)
        self.assertEqual(response.status_code, 200)
        self.assertIn('id="share"', response.text)
        qr = self.client.get(menu + '/qr.png')
        self.assertEqual(qr.headers['content-type'], 'image/png')
        self.assertEqual(qr.content, qr_png('http://localhost:8010'+menu))
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertIn('id="public-menu-link"', self.client.get('/').text)

    def test_unrecognized_host_cannot_choose_the_qr_destination(self):
        menu = f"/menu/{self.first['id']}/qr.png"
        self.assertEqual(self.client.get(menu, headers={'Host': 'untrusted.example'}).status_code, 503)
        configured = create_app(Path(self.folder.name), public_origin='https://menu.example:8443/')
        with TestClient(configured) as forwarded:
            response = forwarded.get(menu, headers={'Host': 'different.example'})
        target = f"https://menu.example:8443/menu/{self.first['id']}"
        self.assertEqual(response.content, qr_png(target))

    def test_revoked_or_unknown_owner_menu_is_not_public(self):
        owner_id = self.first['id']
        self.store.revoke_owner(owner_id)
        for value in (owner_id, uuid4()):
            for route in (f'/menu/{value}', f'/menu/{value}/qr.png', f'/public/menus/{value}'):
                with self.subTest(route=route):
                    self.assertEqual(self.client.get(route).status_code, 404)

    def test_origin_rejects_urls_with_credentials_paths_or_other_schemes(self):
        for invalid in ('file:///tmp/x', 'https://u:p@test.example', 'https://test.example/subpath',
                        'https://test.example?next=1', 'https://test.example#section',
                        'https://test.example:99999', 'https://test.example:0', 'https://test.example\\@attacker.example'):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_origin(invalid)
