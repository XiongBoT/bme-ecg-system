"""Exercise both replay paths without downloading patient data in CI."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from uuid import uuid4

import numpy as np
from fastapi.testclient import TestClient

from course import public_ecg as catalog
from course.__main__ import workbench
from course.app import create_app


class PublicReplayTests(TestCase):
    def test_expanded_catalog_provenance(self):
        self.assertGreaterEqual(len(catalog.PUBLIC), 24)
        self.assertEqual(len(set(c.record for c in catalog.PUBLIC.values())), len(catalog.PUBLIC))
        for key, clip in catalog.PUBLIC.items():
            source = catalog.provenance(key, 600)
            db = key.split('_')[0]
            self.assertIn(db, ('nsrdb', 'svdb', 'afdb', 'mitdb', 'edb', 'ltdb'))
            self.assertEqual(source['database'], db.upper())
            self.assertIn('/' + db + '/', source['source'])
            self.assertIn(clip.record, clip.label)
            self.assertEqual(bool(source['afib']), key == 'afdb')

    def test_decode_signed_channel_without_second_channel_leakage(self):
        raw = bytes([255, 255, 200, 0, 240, 251, 1, 240, 252, 255, 240, 253])
        np.testing.assert_array_equal(catalog.decode(raw, 128, 128), [2047, 2048, 2049, 2303])
        with self.assertRaises(ValueError):
            catalog.decode(bytes([0, 8, 0, 1, 0, 0]), 128, 128)
        for rate in (128, 250):
            self.assertEqual(len(catalog.decode(bytes(rate * 3 * 300), rate, 360)), 108000)

    def test_leads_and_mit_baseline(self):
        self.assertEqual(catalog.provenance('mitdb_100', 600)['channel'], 'MLII')
        self.assertEqual(catalog.provenance('edb_e0103', 600)['channel'], 'V4')
        self.assertEqual(catalog.provenance('edb_e0106', 600)['channel'], 'MLIII')
        values = catalog.decode(bytes([0, 4, 0, 1, 4, 0]), 360, 360, zero=1024)
        np.testing.assert_array_equal(values, [2048, 2049])

    def test_annotation_clipping(self):
        self.assertEqual(catalog.provenance('afdb', 200)['afib'], [])
        self.assertEqual(catalog.provenance('afdb', 600)['afib'], [[20.336, 60]])
        self.assertEqual(catalog.provenance('afdb', 3000)['afib'][-1], [143.392, 277.428])
        self.assertFalse(catalog.provenance('svdb', 600)['afib'])

    def test_missing_and_corrupt_data(self):
        with TemporaryDirectory() as folder, mock.patch.object(catalog, 'DIRECTORY', Path(folder)):
            base = {'sim': '合成心电'}
            self.assertEqual(catalog.replay_options(base, False)['cases'], base)
            (Path(folder) / '16265.dat').write_bytes(bytes(128 * 300 * 3))
            self.assertFalse(catalog.replay_options(base, False)['public_cases'])
            with self.assertRaises(ValueError):
                catalog.PUBLIC['nsrdb'].read()

    def test_optional_downloaded_excerpts(self):
        from course.analysis import inputs, process, report
        from course.insights import advice_prompt, coaching
        for key, clip in catalog.PUBLIC.items():
            with self.subTest(key=key):
                if not (catalog.DIRECTORY / (clip.record + '.dat')).exists():
                    self.skipTest('optional PhysioNet excerpt absent')
                data = process(key, *inputs(key))
                self.assertEqual(len(data['frames']), 3000)
                for ticks in (600, 1800, 3000):
                    summary = report(data, ticks)
                    self.assertGreater(len(summary['peaks']), 0)
                    self.assertEqual(summary['public_source']['record'], clip.record)
                    self.assertGreater(sum(summary['counts'].values()), 0)
                # All catalog shortcuts open a five-minute report. Check the
                # preview and prompt here without authorizing a provider call.
                with mock.patch('course.insights.configuration', return_value=(
                        'https://example.invalid/chat/completions', 'mock', 'fixture')), \
                        mock.patch('course.insights.HTTPSConnection') as provider:
                    preview = coaching(summary, 'public', record_id=key)
                    provider.assert_not_called()
                metrics = preview['metrics']
                self.assertEqual(metrics['source'], '公开回放')
                self.assertEqual(metrics['seconds'], 300)
                self.assertEqual(len(metrics), 10)
                self.assertTrue(preview['target'])
                marked = bool(summary['counts']['S'] or summary['counts']['V'])
                self.assertEqual('早搏' in advice_prompt(metrics), marked)

    def test_packager_script_can_load_public_catalog_without_shadowing_platform(self):
        # Mirror a direct "python course/package_windows.py" invocation in a clean interpreter.
        result = subprocess.run(
            [sys.executable, '-B', '-c',
             "from pathlib import Path; import runpy, sys; "
             "sys.path[0] = str(Path.cwd()); "
             "runpy.run_path('package_windows.py'); "
             "import platform; assert callable(platform.system); "
             "from course.public_ecg import PUBLIC; assert len(PUBLIC) >= 24"],
            cwd=Path(catalog.__file__).parent, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_release_only_permits_verified_excerpts(self):
        from course.package_windows import copy_public_ecg, check_distribution
        with TemporaryDirectory() as folder, mock.patch.object(catalog, 'DIRECTORY', Path(folder)):
            payload = bytes(128 * 300 * 3)
            clip = catalog.Excerpt('测试片段', 'fixture', 128, 0, sha256(payload).hexdigest())
            (Path(folder) / 'fixture.dat').write_bytes(payload)
            out = Path(folder) / 'bundle'
            with mock.patch.dict(catalog.PUBLIC, {'nsrdb': clip}, clear=True):
                files = copy_public_ecg(out)
                check_distribution(out, files)
                with self.assertRaises(ValueError):
                    check_distribution(out, {})
                next(iter(files)).write_bytes(b'corrupt')
                with self.assertRaises(ValueError):
                    check_distribution(out, files)
                next(iter(files)).write_bytes(payload)
                (out / 'extra.dat').write_bytes(payload)
                with self.assertRaises(ValueError):
                    check_distribution(out, files)

    def test_replay_is_read_only(self):
        with TemporaryDirectory() as folder, mock.patch.object(catalog, 'DIRECTORY', Path(folder)):
            payload = bytes(128 * 300 * 3)
            clip = catalog.Excerpt('测试片段', 'fixture', 128, 0, sha256(payload).hexdigest())
            (Path(folder) / 'fixture.dat').write_bytes(payload)
            with mock.patch.dict(catalog.PUBLIC, {'nsrdb': clip}):
                for app, prefix in [(create_app(folder), '/api'), (workbench(Path(folder)), '/api/studio')]:
                    with TestClient(app, base_url='http://127.0.0.1') as client:
                        if prefix == '/api/studio':
                            user = dict(username='study', password=uuid4().hex)
                            client.post('/api/auth/register', json=user, headers={'X-ECG-Register':'local'}).raise_for_status()
                            token = client.post('/api/auth/login', json=user).json()['csrf_token']
                            client.headers['X-CSRF-Token'] = token
                        else:
                            client.headers['X-ECG-Course'] = '1'
                        self.assertEqual(client.get(prefix+'/options').json()['public_cases'], ['nsrdb'])
                        response = client.get(prefix+'/case/nsrdb/10').raise_for_status().json()
                        self.assertEqual(len(response['raw']), 360)
                        self.assertEqual(response['public_source']['record'], 'fixture')
                        self.assertEqual(client.get(prefix+'/summary/nsrdb/3001').status_code, 422)
                        for kind in catalog.PUBLIC:
                            path = f'{prefix}/save/{uuid4()}/{kind}/10/600'
                            self.assertEqual(client.post(path).status_code, 403)
                        if prefix == '/api':
                            self.assertEqual(client.get('/api/history').json(), [])
                        else:
                            self.assertFalse(client.get('/api/sessions').json()['sessions'])
