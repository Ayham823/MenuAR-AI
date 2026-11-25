import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from backend.app.auth import COOKIE
from backend.app.main import create_app
from backend.app.store import Store
from backend.app.worker import process_one


class DishTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.app=create_app(self.root);self.store=self.app.state.store
        self.first=self.store.create_owner('First');self.second=self.store.create_owner('Second')
        self.a=TestClient(self.app);self.b=TestClient(self.app);self.anon=TestClient(self.app)
        for client in (self.a,self.b,self.anon):self.addCleanup(client.close)
        self.a.headers['Authorization']='Bearer '+self.first['token']
        self.b.headers['Authorization']='Bearer '+self.second['token']
        buffer=io.BytesIO();Image.new('RGB',(2,2),'blue').save(buffer,format='PNG');self.image=buffer.getvalue()

    def dish(self):
        response=self.a.post('/dishes',json={'name':'طبق','description':'وصف'})
        self.assertEqual(response.status_code,201);return response.json()

    def upload(self,dish_id,client=None):
        return (client or self.a).post(f'/dishes/{dish_id}/image',files={'file':('input.png',self.image,'image/png')})

    def ready(self):
        dish=self.dish();response=self.upload(dish['id']);self.assertEqual(response.status_code,202)
        process_one(self.store)
        return dish,response.json()

    def action(self,dish,action,expected=200,client=None):
        response=(client or self.a).post(f"/dishes/{dish['id']}/{action}")
        self.assertEqual(response.status_code,expected);return response

    def test_no_anonymous_private_access(self):
        self.assertEqual(self.anon.get('/dishes').status_code,401)
        self.assertEqual(self.anon.post('/jobs',files={'file':('x',self.image,'image/png')}).status_code,401)
        self.assertEqual(self.anon.post('/dishes',json={'name':'x'}).status_code,401)

    def test_segmentation_availability_and_private_evidence(self):
        path = f"/dishes/{self.dish()['id']}/image"
        form = {'generation_level': 'segmentation'}
        files = {'file': ('input.png', self.image, 'image/png')}
        with patch.dict('os.environ', MENUAR_U2NETP_WEIGHTS=''):
            self.assertEqual(self.a.post(path, data=form, files=files).status_code, 503)
        with patch.dict('os.environ', MENUAR_U2NETP_WEIGHTS='/configured/weights'):
            response = self.a.post(path, data=form, files=files)
        self.assertEqual(response.status_code, 202)
        job = response.json()
        self.assertEqual(job['generation_level'], 'segmentation')
        variants = ['segmentation-pilot', 'segmentation-u2netp', 'segmentation-reviewed-plate']
        for variant in variants:
            folder = self.root / job['id'] / variant
            folder.mkdir()
            (folder / 'comparison.json').write_text('{}')
            report = f"/jobs/{job['id']}/{variant}/comparison.json"
            self.assertEqual(self.a.get(report).status_code, 200)
            self.assertEqual(self.b.get(report).status_code, 404)
        self.assertEqual(self.a.get('/jobs').json()[0]['segmentation_pilots'], variants)

    @patch.dict('os.environ', MENUAR_U2NETP_WEIGHTS='/configured/weights')
    def test_plate_outline_is_validated_and_bound_to_its_job(self):
        dish = self.dish()
        path = f"/dishes/{dish['id']}/image"
        files = {'file': ('plate.png', self.image, 'image/png')}
        polygon = [[0, 0], [1, 0], [1, 1]]
        for level, value in [('preprocessing', polygon), ('segmentation', [[0, 0]] * 3),
                             ('segmentation', [[2, 0], [1, 0], [1, 1]])]:
            bad = self.a.post(path, data={'generation_level': level, 'plate_outline': json.dumps(value)}, files=files)
            self.assertEqual(bad.status_code, 422)
        self.assertEqual(self.a.get('/jobs').json(), [])
        result = self.a.post(path, data={'generation_level': 'segmentation', 'plate_outline': json.dumps(polygon)}, files=files)
        self.assertEqual(result.status_code, 202)
        saved = self.root / result.json()['id'] / 'plate-outline.json'
        self.assertEqual(json.loads(saved.read_text()), polygon)
        self.assertTrue(self.a.get('/jobs').json()[0]['reviewed_plate'])

    def test_owner_isolation_for_dish_job_image_and_model(self):
        dish,job=self.ready()
        self.assertEqual(self.b.get('/dishes').json(),[])
        for path in (f"/dishes/{dish['id']}",f"/dishes/{dish['id']}/image",f"/jobs/{job['id']}",f"/jobs/{job['id']}/model"):
            self.assertEqual(self.b.get(path).status_code,404)
        for action in ('approve','reject','publish','unpublish','reopen'):
            self.action(dish,action,404,self.b)
        self.assertEqual(self.upload(dish['id'],self.b).status_code,404)
        self.assertEqual(self.b.post(f"/jobs/{job['id']}/retry").status_code,404)

    def test_review_approve_publish_and_private_provenance(self):
        dish,job=self.ready();url='/public/dishes/'+dish['id']
        self.assertEqual(self.a.get('/dishes/'+dish['id']).json()['asset_status'],'review')
        self.assertEqual(self.anon.get(url).status_code,404)
        self.action(dish,'publish',409)
        self.assertEqual(self.action(dish,'approve').json()['asset_status'],'approved')
        self.assertEqual(self.anon.get(url+'/model').status_code,404)
        self.action(dish,'publish')
        public=self.anon.get(url).json()
        self.assertEqual(set(public),{'id','name','description','provider','model_url'})
        self.assertEqual(public['provider'],'mock')
        self.assertEqual(self.anon.get(public['model_url']).content[:4],b'glTF')
        self.assertEqual(self.anon.get(f"/jobs/{job['id']}/model").status_code,401)

    def test_unpublish_and_reject_immediately_revoke_public_access(self):
        dish,_=self.ready();self.action(dish,'approve');self.action(dish,'publish')
        url='/public/dishes/'+dish['id']
        self.action(dish,'unpublish')
        self.assertEqual(self.anon.get(url+'/model').status_code,404)
        self.action(dish,'publish');self.action(dish,'reject')
        self.assertEqual(self.anon.get(url).status_code,404)
        self.assertEqual(self.anon.get(url+'/model').status_code,404)
        self.action(dish,'publish',409);self.action(dish,'reopen');self.action(dish,'approve')

    def test_new_image_invalidates_published_model_and_requires_new_approval(self):
        dish,old=self.ready();self.action(dish,'approve');self.action(dish,'publish')
        new=self.upload(dish['id']).json();self.assertNotEqual(new['id'],old['id'])
        self.assertEqual(self.anon.get('/public/dishes/'+dish['id']+'/model').status_code,404)
        self.action(dish,'approve',409)
        process_one(self.store)
        self.assertEqual(self.a.get('/dishes/'+dish['id']).json()['asset_status'],'review')
        self.action(dish,'publish',409)

    def test_cannot_replace_active_job_or_skip_review(self):
        dish=self.dish();self.action(dish,'approve',409)
        self.upload(dish['id']);self.assertEqual(self.upload(dish['id']).status_code,409)
        self.action(dish,'publish',409)
        self.assertEqual(len(list(self.root.glob('*/input.png'))),1)

    def test_invalid_image_does_not_revoke_published_model(self):
        dish,_=self.ready();self.action(dish,'approve');self.action(dish,'publish')
        response=self.a.post(f"/dishes/{dish['id']}/image",files={'file':('x',b'invalid','image/png')})
        self.assertEqual(response.status_code,415)
        self.assertEqual(self.anon.get('/public/dishes/'+dish['id']).status_code,200)

    def test_plate_diameter_belongs_to_one_upload(self):
        dish_id = self.dish()['id']
        url = f'/dishes/{dish_id}'
        image = {'file': ('input.png', self.image, 'image/png')}
        uploaded = self.a.post(url + '/image', files=image, data={'plate_diameter_cm': '27.5'})
        self.assertEqual(uploaded.status_code, 202)
        self.assertEqual(uploaded.json()['plate_diameter_cm'], 27.5)
        self.assertEqual(self.a.get(url).json()['plate_diameter_cm'], 27.5)
        process_one(self.store)
        self.action({'id': dish_id}, 'approve')
        self.action({'id': dish_id}, 'publish')
        for value in ('0', '-1', 'NaN', 'Infinity', 'larger'):
            with self.subTest(value=value):
                rejected = self.a.post(url + '/image', files=image, data={'plate_diameter_cm': value})
                self.assertEqual(rejected.status_code, 422)
                self.assertEqual(self.anon.get('/public' + url).status_code, 200)
        replacement = self.a.post(url + '/image', files=image)
        self.assertEqual(replacement.status_code, 202)
        self.assertIsNone(replacement.json()['plate_diameter_cm'])
        self.assertEqual(self.store.get(uploaded.json()['id'])['plate_diameter_cm'], 27.5)

    def test_missing_artifact_prevents_approval_and_public_download(self):
        dish,job=self.ready();(self.root/job['id']/'model.glb').unlink()
        self.action(dish,'approve',409)

    def test_dish_failure_and_retry_state(self):
        from test_demo import BrokenProvider
        dish=self.dish();job=self.upload(dish['id']).json()
        with self.assertLogs(level='ERROR'):process_one(self.store,BrokenProvider())
        self.assertEqual(self.a.get('/dishes/'+dish['id']).json()['asset_status'],'failed')
        self.assertEqual(self.a.post('/jobs/'+job['id']+'/retry').status_code,202)
        self.assertEqual(self.a.get('/dishes/'+dish['id']).json()['asset_status'],'processing')
        process_one(self.store)
        self.assertEqual(self.a.get('/dishes/'+dish['id']).json()['asset_status'],'review')

    def test_session_cookie_csrf_logout_and_expiry(self):
        response=self.anon.post('/auth/session',json={'token':self.first['token']})
        self.assertEqual(response.status_code,200)
        cookie=response.headers['set-cookie'].lower()
        self.assertIn('httponly',cookie);self.assertIn('samesite=strict',cookie)
        session=self.anon.cookies.get(COOKIE);self.assertNotEqual(session,self.first['token'])
        self.assertEqual(self.anon.get('/auth/me').status_code,200)
        self.assertEqual(self.anon.post('/dishes',json={'name':'x'}).status_code,403)
        headers={'X-MenuAR-Action':'1'}
        self.assertEqual(self.anon.post('/dishes',json={'name':'x'},headers=headers).status_code,201)
        self.assertEqual(self.anon.post('/dishes',json={'name':'x'},headers=headers|{'Origin':'https://elsewhere.invalid'}).status_code,403)
        self.assertEqual(self.anon.post('/auth/logout',headers=headers).status_code,204)
        self.assertIsNone(self.store.owner_for_session(session))
        self.assertEqual(self.anon.get('/auth/me').status_code,401)
        self.anon.post('/auth/session',json={'token':self.first['token']})
        with self.store.connect() as db:db.execute('UPDATE sessions SET expires_at=0')
        self.assertEqual(self.anon.get('/auth/me').status_code,401)

    def test_revocation_hides_publication_and_blocks_existing_sessions(self):
        dish,_=self.ready();self.action(dish,'approve');self.action(dish,'publish')
        self.anon.post('/auth/session',json={'token':self.first['token']})
        self.store.revoke_owner(self.first['id'])
        self.assertEqual(self.a.get('/dishes').status_code,401)
        self.assertEqual(self.anon.get('/auth/me').status_code,401)
        self.assertEqual(self.b.get('/public/dishes/'+dish['id']).status_code,404)

    def test_credentials_are_hashed_and_bad_keys_fail(self):
        raw=self.store.database.read_bytes()
        self.assertNotIn(self.first['token'].encode(),raw)
        self.assertEqual(self.anon.post('/auth/session',json={'token':'incorrect'}).status_code,401)
        self.anon.headers['Authorization']='Bearer incorrect'
        self.assertEqual(self.anon.get('/dishes').status_code,401)

    def test_migration_preserves_legacy_jobs_without_assigning_them(self):
        with tempfile.TemporaryDirectory() as directory:
            old=Store(Path(directory));job_id=str(uuid4());old.create(job_id)
            app=create_app(Path(directory));owner=app.state.store.create_owner('new')
            with TestClient(app) as client:
                self.assertEqual(client.get('/jobs/'+job_id,headers={'Authorization':'Bearer '+owner['token']}).status_code,404)
            self.assertEqual(app.state.store.get(job_id)['status'],'queued')
            self.assertIsNone(app.state.store.get(job_id)['plate_diameter_cm'])

    def test_metadata_validation_and_text_is_not_html(self):
        self.assertEqual(self.a.post('/dishes',json={'name':'  '}).status_code,422)
        self.assertEqual(self.a.post('/dishes',json={'name':'x'*121}).status_code,422)
        response=self.a.post('/dishes',json={'name':'<script>alert(1)</script>','description':' hello '})
        self.assertEqual(response.status_code,201);self.assertEqual(response.json()['description'],'hello')
        html=self.anon.get('/').text;self.assertIn('textContent',html);self.assertNotIn('innerHTML',html)

    def test_account_cli_provision_and_revoke(self):
        created=subprocess.run([sys.executable,'-m','backend.app.accounts','--data-dir',str(self.root),'create','--name','CLI'],check=True,capture_output=True,text=True)
        owner=json.loads(created.stdout);self.assertTrue(self.store.owner_for_token(owner['token']))
        subprocess.run([sys.executable,'-m','backend.app.accounts','--data-dir',str(self.root),'revoke','--owner-id',owner['id']],check=True,capture_output=True)
        self.assertIsNone(self.store.owner_for_token(owner['token']))


if __name__=='__main__':unittest.main()
