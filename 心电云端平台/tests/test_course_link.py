"""Exercise the optional LAN boundary only on loopback."""
import importlib.util
from pathlib import Path
import ssl
import tempfile
import unittest
import urllib.request
from urllib.error import HTTPError

from fastapi.testclient import TestClient
from course.link import choose_host, listener
from course.__main__ import workbench


class PairingTests(unittest.TestCase):
    def test_companion_bundle_only_copies_frontend_runtime_assets(self):
        from course.package_windows import copy_companion_ui
        with tempfile.TemporaryDirectory() as tmp:
            dist = Path(tmp)/'dist'
            out = Path(tmp)/'bundle'
            (dist/'assets').mkdir(parents=True)
            (dist/'index.html').write_text('<script src="/assets/index-demo.js"></script>')
            (dist/'assets/index-demo.js').write_text('test')
            for name in ('private.sqlite', '.env', 'assets/personal.csv', 'assets/extra.js.map'):
                (dist/name).write_text('excluded')
            copy_companion_ui(dist, out)
            self.assertEqual({p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file()},
                             {'index.html', 'assets/index-demo.js'})
            (dist/'index.html').write_text('<script src="/heartlife/assets/index-demo.js"></script>')
            with self.assertRaises(ValueError):
                copy_companion_ui(dist, Path(tmp)/'wrong-base')

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'optional pairing dependency')
    def test_pairing_page_matches_phone_actions_and_viewport(self):
        from course.link import Pair
        with tempfile.TemporaryDirectory() as folder:
            pair = Pair('127.0.0.1', 12345, folder)
            html = pair.page().body.decode()
            self.assertTrue('扫码连接电脑' in html)
            self.assertIn('/pair/status', html)
            self.assertIn('width=device-width', html)
            self.assertIn('从剪贴板粘贴并核对', html)
            self.assertIn('一致，连接', html)
            self.assertIn('aria-label="配对文本"', html)

    def test_host_boundary(self):
        self.assertEqual(choose_host('192.168.1.18'),'192.168.1.18')
        for address in ('0.0.0.0','127.0.0.1','172.32.2.2','8.8.8.8'):
            with self.assertRaises(ValueError):
                choose_host(address)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'optional pairing dependency')
    def test_tls_listener_has_no_pairing_page_or_anonymous_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=workbench(tmp,'127.0.0.1')
            from course.companion import install_phone_routes
            install_phone_routes(app, 1)
            with TestClient(app,base_url='http://127.0.0.1') as pc, listener(app,'127.0.0.1') as pair:
                self.assertIn(pair.code,pc.get('/pair').text)
                self.assertIn(pc.get('/api/v1/me').status_code, (401, 403))
                self.assertFalse(pair.keyfile.exists())
                ctx=ssl.create_default_context(cafile=str(pair.certfile))
                client=urllib.request.build_opener(urllib.request.ProxyHandler({}),
                        urllib.request.HTTPSHandler(context=ctx))
                def read(path, token=None):
                    headers={'X-ECG-Pair':token} if token else {}
                    req=urllib.request.Request('https://127.0.0.1:'+str(pair.port)+path,headers=headers)
                    with client.open(req,timeout=5) as resp:
                        return resp.read()
                for path,token in (('/pair',pair.token),('/api/auth/config',None),('/health','wrong'),('/api/v1/me',None),('/api/v1/public-config','wrong')):
                    with self.assertRaises(HTTPError) as caught:
                        read(path,token)
                    self.assertEqual(caught.exception.code,403)
                self.assertEqual(pc.get('/pair/status').json(), {'state': 'waiting'})
                with self.assertRaises(HTTPError):
                    read('/pair/status', pair.token)
                self.assertIn(b'"studio":true',read('/api/auth/config',pair.token))
                self.assertEqual(pc.get('/pair/status').json(), {'state': 'online'})
                pair.last_seen -= 31
                self.assertEqual(pc.get('/pair/status').json(), {'state': 'idle'})
                read('/health', pair.token)
                self.assertEqual(pc.get('/pair/status').json(), {'state': 'online'})
                with self.assertRaises(HTTPError) as err:
                    read('/api/sessions',pair.token)
                self.assertEqual(err.exception.code,401)
            self.assertIsNone(app.state.pair)
