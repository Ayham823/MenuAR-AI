import concurrent.futures
import io
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image
from backend.app.auth import PREVIEW_COOKIE
from backend.app.main import create_app, MAX_UPLOAD_BYTES
from backend.app.store import Store
from backend.app.worker import process_one


class BrokenProvider:
    def generate(self, *args):
        raise RuntimeError('/private/internal/path')


class DemoTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.app=create_app(self.root)
        self.client=TestClient(self.app)
        self.addCleanup(self.client.close)
        self.owner=self.app.state.store.create_owner('Test owner')
        self.client.headers['Authorization']='Bearer '+self.owner['token']
        output=io.BytesIO()
        Image.new('RGB',(3,2),'red').save(output,format='PNG')
        self.png=output.getvalue()

    def upload(self, name='image.png'):
        return self.client.post('/jobs',files={'file':(name,self.png,'image/png')})

    def test_full_cycle_through_separate_worker_process(self):
        response=self.upload('../../outside.png')
        self.assertEqual(response.status_code,202)
        job=response.json();self.assertEqual(job['status'],'queued')
        self.assertIsNone(job['model_url'])
        self.assertEqual(self.client.get(f"/jobs/{job['id']}/model").status_code,409)
        result=subprocess.run([sys.executable,'-m','backend.app.worker','--data-dir',str(self.root),'--once'],check=True,capture_output=True,text=True)
        self.assertEqual(json.loads(result.stdout)['status'],'succeeded')
        state=self.client.get('/jobs/'+job['id']).json()
        self.assertEqual(state['attempts'],1)
        self.assertEqual(state['provider'],'mock')
        artifact=self.client.get(state['model_url'])
        self.assertEqual(artifact.status_code,200)
        self.assertEqual(artifact.headers['content-type'],'model/gltf-binary')
        magic,version,total=struct.unpack('<4sII',artifact.content[:12])
        self.assertEqual((magic,version,total),(b'glTF',2,len(artifact.content)))
        length,kind=struct.unpack('<I4s',artifact.content[12:20])
        self.assertEqual(kind,b'JSON')
        model=json.loads(artifact.content[20:20+length])
        self.assertEqual(model['asset']['version'],'2.0')
        self.assertEqual(model['accessors'][0]['count'],8)
        binary_length,binary_kind=struct.unpack('<I4s',artifact.content[20+length:28+length])
        self.assertEqual(binary_kind,b'BIN\0')
        self.assertEqual(binary_length,model['buffers'][0]['byteLength'])
        binary=artifact.content[28+length:]
        self.assertTrue(all(i<8 for i in struct.unpack('<36H',binary[96:168])))
        metadata=json.loads((self.root/job['id']/'result.json').read_text())
        self.assertEqual(metadata['model_path'],'model.glb')
        self.assertFalse((self.root.parent/'outside.png').exists())

    def test_reopen_store_preserves_queue(self):
        job=self.upload().json()
        reopened=TestClient(create_app(self.root))
        self.addCleanup(reopened.close)
        reopened.headers['Authorization']='Bearer '+self.owner['token']
        self.assertEqual(reopened.get('/jobs/'+job['id']).json()['status'],'queued')

    def test_private_history_keeps_every_upload_and_the_exact_source(self):
        first = self.upload().json()['id']
        second = self.upload().json()['id']
        rows = self.client.get('/jobs').json()
        self.assertEqual([row['id'] for row in rows], [second, first])
        self.assertTrue(rows[-1]['has_original'])
        self.assertEqual(self.client.get(f'/jobs/{first}/image').content, self.png)
        (self.root / first / 'original.png').unlink()
        rows = self.client.get('/jobs').json()
        self.assertFalse(rows[-1]['has_original'])
        self.assertTrue(rows[-1]['has_image'])
        stranger = self.app.state.store.create_owner('Another owner')
        headers = {'Authorization': 'Bearer ' + stranger['token']}
        self.assertEqual(self.client.get('/jobs', headers=headers).json(), [])
        self.assertEqual(self.client.get(f'/jobs/{first}/image', headers=headers).status_code, 404)
        self.assertEqual(self.client.get(f'/jobs/{first}/ar', headers=headers).status_code, 404)
        pilot = self.root / first / 'segmentation-pilot'
        pilot.mkdir()
        (pilot / 'comparison.json').write_text('{}')
        path = f'/jobs/{first}/segmentation-pilot/comparison.json'
        self.assertEqual(self.client.get(path).json(), {})
        self.assertEqual(self.client.get(path, headers=headers).status_code, 404)
        self.assertTrue(self.client.get('/jobs').json()[-1]['has_segmentation_pilot'])
        density = self.root / first / 'mesh-density'
        density.mkdir()
        (density / 'comparison.json').write_text('{}')
        path = f'/jobs/{first}/mesh-density/comparison.json'
        self.assertTrue(self.client.get('/jobs').json()[-1]['has_mesh_density'])
        self.assertEqual(self.client.get(path).json(), {})
        self.assertEqual(self.client.get(path, headers=headers).status_code, 404)

    def test_atomic_claim_and_no_duplicate_processing(self):
        job=self.upload().json()
        def claim(_): return Store(self.root).claim()
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(claim,range(2)))
        self.assertEqual(results.count(job['id']),1)
        self.assertEqual(results.count(None),1)

    def test_upload_respects_exif_rotation_and_keeps_original(self):
        photo = io.BytesIO()
        image = Image.new('RGB', (5, 3), 'blue')
        exif = image.getexif()
        exif[274] = 6
        image.save(photo, 'JPEG', exif=exif)
        payload = photo.getvalue()
        uploaded = self.client.post('/jobs', files={'file': ('rotate.jpg', payload, 'image/jpeg')})
        self.assertEqual(uploaded.status_code, 202)
        job = uploaded.json()['id']
        with Image.open(self.root / job / 'input.png') as normalized:
            self.assertEqual(normalized.size, (3, 5))
            self.assertIsNone(normalized.getexif().get(274))
        self.assertEqual((self.root / job / 'original.jpg').read_bytes(), payload)

    def test_failure_retry_cap_and_no_error_path_leak(self):
        job=self.upload().json();url='/jobs/'+job['id']
        for attempt in range(1,4):
            with self.assertLogs(level='ERROR'):
                process_one(self.app.state.store,BrokenProvider())
            state=self.client.get(url).json()
            self.assertEqual(state['status'],'failed')
            self.assertEqual(state['error'],'generation_failed')
            self.assertNotIn('/private',json.dumps(state))
            retry=self.client.post(url+'/retry')
            self.assertEqual(retry.status_code,202 if attempt<3 else 409)

    def test_success_and_queued_jobs_cannot_retry(self):
        job=self.upload().json();url='/jobs/'+job['id']+'/retry'
        self.assertEqual(self.client.post(url).status_code,409)
        process_one(self.app.state.store)
        self.assertEqual(self.client.post(url).status_code,409)
        self.assertIsNone(process_one(self.app.state.store))

    def test_corrupt_mime_empty_oversize_and_unsupported_images(self):
        cases=[(b'not an image','image/png',415),(self.png,'image/jpeg',415),
               (b'','image/png',413),(b'x'*(MAX_UPLOAD_BYTES+1),'image/png',413)]
        gif=io.BytesIO();Image.new('RGB',(2,2)).save(gif,format='GIF')
        cases.append((gif.getvalue(),'image/gif',415))
        for data,mime,expected in cases:
            with self.subTest(mime=mime,length=len(data)):
                response=self.client.post('/jobs',files={'file':('input',data,mime)})
                self.assertEqual(response.status_code,expected)
        self.assertEqual(list(self.root.glob('*/input.png')),[])

    def test_unknown_and_malformed_ids(self):
        for suffix in ('','/model','/retry'):
            response=(self.client.post if suffix=='/retry' else self.client.get)('/jobs/'+str(uuid4())+suffix)
            self.assertEqual(response.status_code,404)
        self.assertEqual(self.client.get('/jobs/not-a-uuid').status_code,422)

    def test_rejects_excessive_decoded_dimensions(self):
        from unittest.mock import patch
        with patch('backend.app.main.MAX_PIXELS',1):
            self.assertEqual(self.upload().status_code,415)

    def test_ui_and_health_make_mock_provenance_visible(self):
        self.assertEqual(self.client.get('/health').json()['mode'],'local')
        html=self.client.get('/').text
        self.assertIn('مكعب ثابت',html)
        self.assertIn('model-viewer',html)

    def test_showcase_and_authenticated_upload_share_one_origin(self):
        gallery = self.root / 'preview'
        gallery.mkdir()
        (gallery / 'index.html').write_text('<a href="/upload">Upload a dish photo</a>', encoding='utf-8')
        (gallery / 'results.html').write_text('Recorded results', encoding='utf-8')
        app = create_app(self.root / 'other-data', showcase_dir=gallery)
        owner = app.state.store.create_owner('Preview')
        with TestClient(app) as client:
            self.assertIn('href="/upload"', client.get('/').text)
            self.assertIn('Recorded results', client.get('/results.html').text)
            self.assertIn('id="dishform"', client.get('/upload').text)
            files = {'file': ('preview.png', self.png, 'image/png')}
            self.assertEqual(client.post('/jobs', files=files).status_code, 401)
            self.assertEqual(client.post('/auth/session', json={'token': owner['token']}).status_code, 200)
            headers = {'X-MenuAR-Action': '1'}
            dish = client.post('/dishes', json={'name': 'Preview dish'}, headers=headers).json()
            response = client.post(f"/dishes/{dish['id']}/image", files=files, headers=headers)
            self.assertEqual(response.status_code, 202)
            process_one(app.state.store)
            job = client.get('/jobs/' + response.json()['id']).json()
            self.assertEqual(client.get(job['model_url']).content[:4], b'glTF')
            self.assertEqual(client.get('/jobs.sqlite3').status_code, 404)
        with self.assertRaises(ValueError):
            create_app(gallery / 'private-data', showcase_dir=gallery)

    def test_local_preview_opens_upload_without_an_owner_key(self):
        gallery = self.root / 'local-gallery'
        gallery.mkdir()
        (gallery / 'index.html').write_text('Gallery', encoding='utf-8')
        data = self.root / 'local-data'
        previous = create_app(data).state.store.create_owner('Local preview owner')
        app = create_app(data, showcase_dir=gallery, local_preview=True)
        local_url = 'http://127.0.0.1:8010'
        with TestClient(app, base_url=local_url, client=('127.0.0.1', 50001)) as client:
            self.assertEqual(client.get('/auth/me').status_code, 401)
            cross_site = client.get('/upload', headers={'Sec-Fetch-Site': 'cross-site'})
            self.assertEqual(cross_site.status_code, 403)
            self.assertNotIn('set-cookie', cross_site.headers)
            upload = client.get('/upload', headers={'Sec-Fetch-Site': 'same-origin'})
            self.assertIn('data-local-preview', upload.text)
            self.assertIn(PREVIEW_COOKIE, client.cookies)
            self.assertIn('HttpOnly', upload.headers['set-cookie'])
            self.assertIn('SameSite=strict', upload.headers['set-cookie'])
            self.assertEqual(client.get('/auth/me').json()['id'], previous['id'])
            self.assertEqual(client.post('/dishes', json={'name': 'Test dish'}).status_code, 403)
            headers = {'X-MenuAR-Action': '1', 'Origin': local_url}
            self.assertEqual(client.post('/dishes', json={'name': 'Test dish'}, headers=headers).status_code, 201)
            self.assertEqual(client.get('/upload', headers={'Host': 'example.com'}).status_code, 403)
        with TestClient(app, base_url=local_url, client=('192.0.2.1', 50002)) as remote:
            response = remote.get('/upload', headers={'X-Forwarded-For': '127.0.0.1'})
            self.assertEqual(response.status_code, 403)
            self.assertNotIn('set-cookie', response.headers)


if __name__=='__main__': unittest.main()
