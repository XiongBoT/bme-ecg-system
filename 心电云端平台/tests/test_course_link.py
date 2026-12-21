"""Exercise the optional LAN boundary only on loopback."""
import importlib.util
import ssl
import tempfile
import unittest
import urllib.request
from urllib.error import HTTPError

from fastapi.testclient import TestClient
from course.link import choose_host, listener
from course.__main__ import workbench


class PairingTests(unittest.TestCase):
    def test_host_boundary(self):
        self.assertEqual(choose_host('192.168.1.18'),'192.168.1.18')
        for address in ('0.0.0.0','127.0.0.1','172.32.2.2','8.8.8.8'):
            with self.assertRaises(ValueError):
                choose_host(address)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'optional pairing dependency')
    def test_tls_listener_has_no_pairing_page_or_anonymous_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            app=workbench(tmp,'127.0.0.1')
            with TestClient(app,base_url='http://127.0.0.1') as pc, listener(app,'127.0.0.1') as pair:
                self.assertIn(pair.code,pc.get('/pair').text)
                self.assertFalse(pair.keyfile.exists())
                ctx=ssl.create_default_context(cafile=str(pair.certfile))
                client=urllib.request.build_opener(urllib.request.ProxyHandler({}),
                        urllib.request.HTTPSHandler(context=ctx))
                def read(path, token=None):
                    headers={'X-ECG-Pair':token} if token else {}
                    req=urllib.request.Request('https://127.0.0.1:'+str(pair.port)+path,headers=headers)
                    with client.open(req,timeout=5) as resp:
                        return resp.read()
                for path,token in (('/pair',pair.token),('/api/auth/config',None),('/health','wrong')):
                    with self.assertRaises(HTTPError) as caught:
                        read(path,token)
                    self.assertEqual(caught.exception.code,403)
                self.assertIn(b'"studio":true',read('/api/auth/config',pair.token))
                with self.assertRaises(HTTPError) as err:
                    read('/api/sessions',pair.token)
                self.assertEqual(err.exception.code,401)
            self.assertIsNone(app.state.pair)
