import unittest
from tempfile import TemporaryDirectory
from uuid import uuid4
import numpy as np
from fastapi.testclient import TestClient
from course.analysis import inputs, source_path, process, report, align, BLOCK
from course.app import create_app


class CourseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.client = TestClient(create_app(cls.temp.name),base_url='http://127.0.0.1',
                                headers={'X-ECG-Course':'1'})

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.temp.cleanup()

    def test_assets(self):
        for url in ['/', '/assets/studio.css','/assets/studio.js','/assets/plots.js']:
            response=self.client.get(url)
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.headers['cache-control'],'no-store')
        self.assertEqual(self.client.get('/assets/analysis.py').status_code,404)
        self.assertEqual(self.client.get('/',headers={'host':'other.test'}).status_code,400)
        self.assertEqual(self.client.delete('/api/history/'+str(uuid4()),headers={'X-ECG-Course':'0'}).status_code,403)

    def test_limits(self):
        for path in ['case/real/3000','case/sim/3001','case/flat/0','case/unknown/5']:
            self.assertIn(self.client.get('/api/'+path).status_code,(404,422))

    def test_early_save_idempotency_and_removal(self):
        uid=str(uuid4())
        path='/api/save/'+uid+'/flat/5/600'
        for _ in range(2):
            r=self.client.post(path)
            self.assertEqual(r.status_code,200)
            self.assertIsNone(r.json()['stats']['mean_rate_bpm'])
        rows=self.client.get('/api/history').json()
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]['ticks'],5)
        self.assertEqual(self.client.get('/api/case/flat/5?fingerprint=changed').status_code,409)
        self.assertEqual(self.client.delete('/api/history/'+uid).status_code,200)
        self.assertFalse(self.client.get('/api/history').json())

    def test_flat_and_recovery(self):
        item=self.client.get('/api/case/flat/600').json()
        self.assertEqual(len(item['raw']),21600)
        self.assertEqual(item['frames'][229][0],'flat')
        self.assertIsNone(item['frames'][229][1])
        self.assertIsNotNone(item['frames'][319][1])
        self.assertEqual(item['counts'],dict(N=0,S=0,V=0))
        self.assertLess(item['quality'],.9)
        first=next(p for p in item['peaks'] if p['r']>=25*360)
        self.assertNotIn('rr',first)

    def test_benchmarks(self):
        b=self.client.get('/api/benchmark').json()
        self.assertEqual(b['qrsN'],44)
        self.assertEqual(b['clsN'],21)
        self.assertLess(b['scores']['end_to_end']['f1'][1],.3)

    def test_prefix(self):
        x,v=inputs('sim')
        full=process('sim',x[:BLOCK*240],v)
        short=process('sim',x[:BLOCK*119],v)
        self.assertEqual(report(full,119),report(short,119))
        self.assertIsNone(report(full,1)['spectrum'])
        self.assertEqual(len(x),360*300)

    def test_join(self):
        peaks=[{'r':4},{'r':102},{'r':207}]
        align(peaks,[{'r':5},{'r':170},{'r':210}])
        self.assertEqual([p.get('model',{}).get('r') for p in peaks],[5,None,210])

    @unittest.skipUnless(source_path(),'local historical case unavailable')
    def test_reference_case_and_no_future_output(self):
        item=self.client.get('/api/case/real/1800').json()
        self.assertEqual(len(item['peaks']),233)
        self.assertEqual(item['matched'],223)
        reasons=[p.get('reason') for p in item['peaks']]
        self.assertEqual(reasons.count('起始上下文不足'),9)
        self.assertEqual(reasons.count('末尾上下文不足'),1)
        p=item['peaks'][9]
        self.assertEqual(self.client.get('/api/window/real/50/'+str(p['r'])).status_code,404)
        window=self.client.get('/api/window/real/1800/'+str(p['r'])).json()
        self.assertEqual(len(window['energy']),1440)
        self.assertLess(window['threshold'],max(window['energy']))
        self.assertLessEqual(window['start']+len(window['energy']),p['seen'])
        self.assertAlmostEqual(item['quality'],178/180)
        self.assertAlmostEqual(item['stats']['mean_rate_bpm'],78.80484,places=4)
        self.assertAlmostEqual(item['spectrum']['change'],-36.8344,places=3)
        self.assertTrue(np.isfinite(item['filtered']).all())
        first=self.client.get('/api/summary/real/105').json()
        self.assertEqual(first['matched'],0)
        self.assertTrue(all(p['seen']<=105*BLOCK for p in first['peaks']))
        one=self.client.get('/api/summary/real/600').json()
        self.assertEqual((len(one['peaks']),one['matched']),(72,62))
        self.assertEqual(one['counts']['N'],62)
