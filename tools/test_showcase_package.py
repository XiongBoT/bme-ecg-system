"""Offline contract for the optional Windows rehearsal archive."""
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from showcase.package_showcase import package


class ShowcasePackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / 'base.zip'
        self.out = self.root / 'presentation.zip'
        self.node = self.root / 'node.exe'
        self.license = self.root / 'LICENSE'
        self.node.write_bytes(b'node fixture')
        self.license.write_text('Node.js is licensed for use as follows:', encoding='utf8')
        self.core = self.root / 'playwright-core'
        self.core.mkdir()
        for name in ('LICENSE', 'NOTICE', 'ThirdPartyNotices.txt', 'index.js', 'browsers.json'):
            (self.core / name).write_text('fixture', encoding='utf8')
        (self.core / 'package.json').write_text('{"name":"playwright-core"}', encoding='utf8')
        (self.core / 'lib').mkdir()
        (self.core / 'lib/coreBundle.js').write_text('fixture', encoding='utf8')
        with ZipFile(self.base, 'w') as z:
            z.writestr('runtime/python.exe', b'python fixture')
            z.writestr('heartlife/backend/app/seed.py', b'def seed_demo_data(settings, *, classroom=False): pass')
            z.writestr('启动手机联测.cmd', b'original')

    def build(self):
        package(self.base, self.out, self.node, self.license, self.core)

    def test_only_runtime_files_are_added_and_base_is_unchanged(self):
        original = self.base.read_bytes()
        (self.core / 'lib/personal.sqlite').write_text('private', encoding='utf8')
        (self.core / 'lib/.env').write_text('private', encoding='utf8')
        self.build()
        self.assertEqual(self.base.read_bytes(), original)
        with ZipFile(self.out) as z:
            self.assertIn('一键展示.cmd', z.namelist())
            self.assertIn('showcase/node.exe', z.namelist())
            self.assertIn('showcase/node_modules/playwright-core/LICENSE', z.namelist())
            self.assertIn('showcase/node_modules/playwright-core/lib/coreBundle.js', z.namelist())
            self.assertFalse(any('personal.sqlite' in n or '.env' in n for n in z.namelist()))
        with self.assertRaises(FileExistsError):
            self.build()

    def test_rejects_old_bundle_before_writing(self):
        with ZipFile(self.base, 'w') as z:
            z.writestr('runtime/python.exe', b'fixture')
        with self.assertRaises(ValueError):
            self.build()
        self.assertFalse(self.out.exists())
