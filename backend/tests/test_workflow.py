"""Run with: python -m unittest discover -s tests -v

Uses a disposable SQLite database for API logic, NOT as a claimed MySQL test.
The production schema is also compiled with the MySQL dialect.
"""
import copy
import hashlib
import json
import tempfile
import unittest
import os
import subprocess
import sys
from pathlib import Path
from datetime import timedelta
import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.schema import CreateTable
from sqlalchemy.dialects import mysql
from app.config import Settings
from app.db import Base, GenerationJob, now
from app.main import create_app
from app.generation import generate
from app.worker import process_once

ROOT = Path(__file__).resolve().parents[2]
SAMPLE = ROOT / 'frontend/public/sample'
REFERENCE = ROOT / 'backend/app/reference/measure_hole_wave.py'


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        folder = Path(self.temp.name)
        self.settings = Settings(database_url='sqlite:///' + (folder/'db.sqlite').as_posix(), storage_dir=folder/'data',
                                 frontend_dir=ROOT/'frontend/dist', provider='codex')
        self.app = create_app(self.settings)
        self.client = TestClient(self.app)
        self.client.__enter__()
        self.raw = (SAMPLE/'synthetic_tem.png').read_bytes()
        self.sample = json.loads((SAMPLE/'request.json').read_text('utf-8'))

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.temp.cleanup()

    def create(self):
        uploaded = self.client.post('/api/images', files={'file': ('synthetic.png', self.raw, 'image/png')})
        self.assertEqual(uploaded.status_code, 201, uploaded.text)
        image = uploaded.json()
        self.assertEqual(image['sha256'], hashlib.sha256(self.raw).hexdigest())
        payload = {'image_id': image['id'], 'title': '명암 기반 최단거리', 'description': self.sample['description'],
                   'annotations': self.sample['annotations'], 'source_id': 'H1', 'target_id': 'W1', 'nm_per_pixel': .08}
        response = self.client.post('/api/requests', json=payload)
        self.assertEqual(response.status_code, 201, response.text)
        return response.json(), payload

    def test_upload_save_submit_immutable_and_reference_measurement(self):
        row, payload = self.create()
        id = row['id']
        updated = self.client.patch('/api/requests/'+id, json={**payload, 'version': 1})
        self.assertEqual(updated.json()['version'], 2)
        self.assertEqual(self.client.patch('/api/requests/'+id, json={**payload, 'version': 1}).status_code, 409)
        self.assertEqual(self.client.post('/api/requests/'+id+'/submit', json={'version': 1}).status_code, 409)
        job = self.client.post('/api/requests/'+id+'/submit', json={'version': 2}).json()
        self.assertEqual(job['state'], 'awaiting_codex')
        self.assertEqual(job['id'], self.client.post('/api/requests/'+id+'/submit', json={'version': 2}).json()['id'])
        self.assertEqual(self.client.patch('/api/requests/'+id, json={**payload, 'version': 2}).status_code, 409)
        run = self.client.post('/api/requests/'+id+'/reference-test')
        self.assertEqual(run.status_code, 200, run.text)
        self.assertAlmostEqual(run.json()['result']['distance_nm'], 10.434132208620007, places=5)
        self.assertEqual(run.json()['result']['producer'], 'bundled_reference_code')
        self.assertEqual(self.client.get(run.json()['overlay_url']).content[:8], b'\x89PNG\r\n\x1a\n')
        cloned = self.client.post('/api/requests/'+id+'/clone').json()
        self.assertEqual(cloned['state'], 'draft')
        self.assertNotEqual(cloned['id'], id)
        self.assertIsNone(cloned['job'])
        self.assertEqual(self.client.get('/api/images/'+row['image_id']+'/content').content, self.raw)

    def test_invalid_inputs_and_missing_semantics(self):
        self.assertEqual(self.client.post('/api/images', files={'file': ('x.png', b'not an image', 'image/png')}).status_code, 415)
        row, payload = self.create()
        wrong = copy.deepcopy(payload)
        wrong['annotations'][1]['points'][0] = [-1, 10]
        self.assertEqual(self.client.post('/api/requests', json=wrong).status_code, 422)
        wrong = {**payload, 'description': '', 'annotations': [], 'source_id': None, 'target_id': None}
        draft = self.client.post('/api/requests', json=wrong).json()
        self.assertEqual(self.client.post('/api/requests/'+draft['id']+'/submit', json={'version': 1}).status_code, 422)
        self.assertEqual(self.client.post('/api/requests', json=payload, headers={'Origin': 'https://unrelated.example'}).status_code, 403)
        self.assertEqual(self.client.get('/api/not-a-route').status_code, 404)

    def test_automatic_generation_contract_and_durable_worker(self):
        row, _ = self.create()
        job = self.client.post('/api/requests/'+row['id']+'/submit', json={'version': 1}).json()
        with self.app.state.session() as db:
            j = db.get(GenerationJob, job['id'])
            j.provider = 'openai_compatible'
            j.state = 'generating'
            j.lease_until = now() - timedelta(seconds=1)
            j.lease_token = 'expired'
            db.commit()
        settings = Settings(database_url=self.settings.database_url, storage_dir=self.settings.storage_dir,
                            provider='openai_compatible', llm_base_url='https://approved-llm.example/v1', llm_model='test-model')
        seen = []
        def fake_endpoint(request):
            body = json.loads(request.content)
            seen.append(body)
            self.assertIn('Hole', body['messages'][1]['content'])
            self.assertIn('search_hint', body['messages'][1]['content'])
            return httpx.Response(200, json={'choices': [{'message': {'content': json.dumps({'code': REFERENCE.read_text('utf-8'), 'notes': 'Mock provider contract test'})}}]})
        with httpx.Client(transport=httpx.MockTransport(fake_endpoint)) as client:
            self.assertTrue(process_once(settings, self.app.state.session, lambda s, spec, p: generate(s, spec, p, client)))
        data = self.client.get('/api/jobs/'+job['id']).json()
        self.assertEqual(data['state'], 'code_ready')
        self.assertEqual(data['execution_status'], 'not_executed')
        self.assertIn('cv2.Sobel', self.client.get('/api/jobs/'+job['id']+'/code').text)
        self.assertEqual(len(seen), 1)
        self.assertFalse(process_once(settings, self.app.state.session))

    def test_failed_generator_does_not_fabricate_code(self):
        row, _ = self.create()
        job = self.client.post('/api/requests/'+row['id']+'/submit', json={'version': 1}).json()
        with self.app.state.session() as db:
            j = db.get(GenerationJob, job['id']);j.provider = 'openai_compatible';j.state = 'queued';db.commit()
        def fail(*args):
            raise RuntimeError('sensitive upstream details')
        process_once(self.settings, self.app.state.session, fail)
        data = self.client.get('/api/jobs/'+job['id']).json()
        self.assertEqual(data['state'], 'failed')
        self.assertIsNone(data['code'])
        self.assertNotIn('sensitive', data['error'])

    def test_mysql_schema_compiles(self):
        sql = '\n'.join(str(CreateTable(table).compile(dialect=mysql.dialect())) for table in Base.metadata.sorted_tables)
        self.assertIn('LONGTEXT', sql)
        self.assertIn('JSON', sql)
        self.assertIn('UNIQUE', sql)

    def test_current_codex_export_and_publish(self):
        row, _ = self.create()
        job = self.client.post('/api/requests/'+row['id']+'/submit', json={'version': 1}).json()
        env = {**os.environ, 'DATABASE_URL': self.settings.database_url, 'STORAGE_DIR': str(self.settings.storage_dir),
               'GENERATION_PROVIDER': 'codex', 'PYTHONIOENCODING': 'utf-8'}
        out = Path(self.temp.name)/'codex_job'
        exported = subprocess.run([sys.executable, '-m', 'app.codex_bridge', 'export', job['id'], '--out', str(out)],
                                  env=env, capture_output=True, text=True, encoding='utf-8', timeout=20)
        self.assertEqual(exported.returncode, 0, exported.stderr)
        self.assertEqual((out/'source.png').read_bytes(), self.raw)
        self.assertEqual(json.loads((out/'request.json').read_text('utf-8'))['description'], self.sample['description'])
        published = subprocess.run([sys.executable, '-m', 'app.codex_bridge', 'publish', job['id'], '--code', str(REFERENCE)],
                                   env=env, capture_output=True, text=True, encoding='utf-8', timeout=20)
        self.assertEqual(published.returncode, 0, published.stderr)
        returned = self.client.get('/api/jobs/'+job['id']).json()
        self.assertEqual(returned['provider'], 'current_codex_conversation')
        self.assertEqual(returned['state'], 'code_ready')
        self.assertEqual(returned['code'], REFERENCE.read_text('utf-8'))

    def test_built_frontend_is_served_by_fastapi(self):
        self.assertTrue((ROOT/'frontend/dist/index.html').exists(), 'Run npm run build first.')
        page = self.client.get('/')
        self.assertEqual(page.status_code, 200)
        self.assertIn('id="app"', page.text)
        self.assertEqual(self.client.get('/sample/synthetic_tem.png').content, self.raw)


if __name__ == '__main__':
    unittest.main()
