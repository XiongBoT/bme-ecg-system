"""Exercise APK asset preparation without Android SDK, network or real records."""
import importlib.util
import re
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch
from types import SimpleNamespace
import io
from contextlib import redirect_stdout
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('ecg_android_build',ROOT/'android/build.py')
builder=importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
sdk_spec=importlib.util.spec_from_file_location('ecg_android_sdk',ROOT/'android/install_sdk.py')
installer=importlib.util.module_from_spec(sdk_spec)
sdk_spec.loader.exec_module(installer)

class AndroidPackageTests(unittest.TestCase):
    def test_linked_apk_rejects_an_old_bundled_cloud_page(self):
        with tempfile.TemporaryDirectory() as folder:
            dest=Path(folder)
            builder.prepare_assets(dest)
            builder.prepare_link(dest)
            def verify():
                apk=io.BytesIO()
                with zipfile.ZipFile(apk,'w') as archive:
                    for path in dest.rglob('*'):
                        if path.is_file():
                            archive.write(path,'assets/'+path.relative_to(dest).as_posix())
                with zipfile.ZipFile(apk) as archive:
                    builder.verify_workbench_assets(archive,linked=True)
            verify()
            for asset in ('web/unified.js','web/unified.css','web/workspace.js',
                          'studio-assets/studio.js','studio-assets/studio.css'):
                with self.subTest(asset=asset):
                    path=dest/asset
                    original=path.read_bytes()
                    path.write_bytes(b'old workbench')
                    with self.assertRaisesRegex(ValueError,asset):
                        verify()
                    path.write_bytes(original)

    def test_switching_modes_never_suspends_other_webviews(self):
        android=ROOT/'android'
        cloud=(android/'src/com/xiongbot/ecgrecords/MainActivity.java').read_text(encoding='utf8')
        link=(android/'LinkActivity.java').read_text(encoding='utf8')
        for activity in (cloud,link):
            self.assertIsNone(re.search(r'\.(?:pause|resume)Timers\s*\(',activity))
            self.assertIn('web.onPause()',activity)
            self.assertIn('web.onResume()',activity)

    def test_offline_unlock_waits_for_its_handler_and_offers_local_retry(self):
        android=ROOT/'android'
        html=(android/'phone.html').read_text(encoding='utf8')
        script=(android/'phone.js').read_text(encoding='utf8')
        for name in ('login','create'):
            self.assertRegex(html,rf'<button[^>]*id="{name}"[^>]* disabled')
        self.assertIn('id="boot"',html)
        self.assertIn('href="/"',html)
        self.assertIn("form-action 'none'",html)
        self.assertLess(script.index("$('unlock').onsubmit"),script.index("$('boot').hidden=true"))
        self.assertIn("$('login').disabled=$('create').disabled=false",script.split("$('boot').hidden=true")[1])

    def test_phone_background_is_opt_in_and_jobs_use_only_sealed_replica_data(self):
        android=ROOT/'android'
        job=(android/'SyncJob.java').read_text(encoding='utf8')
        for marker in ('JobService','NETWORK_TYPE_ANY','setPeriodic(','setPersisted(true)',
                       'AndroidKeyStore','AES/GCM/NoPadding','getNoBackupFilesDir','deleteEntry(',
                       'new PhoneCloud()', 'jobFinished('):
            self.assertIn(marker,job)
        for forbidden in ('getCookie(', 'password', 'http://', 'https://', 'journalDraft'):
            self.assertNotIn(forbidden,job)
        build=(android/'build.py').read_text(encoding='utf8')
        self.assertIn('android.permission.BIND_JOB_SERVICE',build)
        self.assertIn('android.permission.RECEIVE_BOOT_COMPLETED',build)
        bridge=(android/'PhoneCloud.java').read_text(encoding='utf8')
        for route in ('/api/studio/replica','/api/life-ui/me/replica'):
            self.assertIn(route,bridge)
        html=(android/'phone.html').read_text(encoding='utf8')
        self.assertRegex(html,r'id="background"[^>]*hidden')
        self.assertIn('默认关闭',html)

    def test_login_can_return_to_phone_and_sync_is_restricted(self):
        android=ROOT/'android'
        activity=(android/'src/com/xiongbot/ecgrecords/MainActivity.java').read_text(encoding='utf8')
        self.assertTrue('!isTaskRoot()' in activity and 'finish()' in activity)
        bridge=(android/'PhoneCloud.java').read_text(encoding='utf8')
        self.assertIn('setInstanceFollowRedirects(false)',bridge)
        self.assertNotIn('getString("path")',bridge)
        self.assertIn('login.equals(cookie())',bridge)
        self.assertIn('CookieManager.getInstance().flush()',bridge)

    def test_json_saver_is_enabled_only_on_bundled_workbenches(self):
        marker='data-life-export="android"'
        self.assertNotIn(marker,(ROOT/'web/index.html').read_text(encoding='utf8'))
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)
            builder.prepare_assets(dest)
            builder.prepare_link(dest)
            for page in ['index.html','linked.html']:
                self.assertIn(marker,(dest/'web'/page).read_text(encoding='utf8'))
            self.assertNotIn(marker,(dest/'web/device-manager.html').read_text(encoding='utf8'))

    def test_linked_assets_are_opt_in_and_do_not_replace_the_cloud_page(self):
        with tempfile.TemporaryDirectory() as temp:
            dest=Path(temp)
            builder.prepare_assets(dest)
            original=(dest/'web/index.html').read_bytes()
            self.assertNotIn(b'/assets/link.js',original)
            self.assertFalse((dest/'web/linked.html').exists())
            builder.prepare_link(dest)
            self.assertEqual(original,(dest/'web/index.html').read_bytes())
            page=(dest/'web/linked.html').read_text(encoding='utf8')
            self.assertIn('/assets/link.js',page)
            body=(ROOT/'course/web/index.html').read_text(encoding='utf8').split('<body>')[1].split('</body>')[0]
            self.assertIn('<template id="bundled-studio">'+body+'</template>',page)
            self.assertNotIn('data-native-app="android"',page)
            self.assertEqual((dest/'web/link.js').read_bytes(),(ROOT/'android/link.js').read_bytes())
            for name in ('studio.js','studio.css','plots.js','personal.js','screening.js'):
                self.assertEqual((dest/'studio-assets'/name).read_bytes(),(ROOT/'course/web'/name).read_bytes())

    def test_combined_mobile_and_desktop_navigation_has_unique_targets(self):
        class Elements(HTMLParser):
            def __init__(self):super().__init__();self.ids=[]
            def handle_starttag(self,tag,attrs):
                value=dict(attrs).get('id')
                if value:self.ids.append(value)
        page=Elements();page.feed((ROOT/'web/index.html').read_text(encoding='utf-8'))
        self.assertEqual(len(page.ids),len(set(page.ids)))
        for target in ('nav-records','nav-devices','nav-account','devices-heading','desktop-nav-records','desktop-nav-account','nav-device','nav-tasks','account-admin-group','account-security-group','filter-panel','filters-toggle','account-heading','results-heading','preview-report','report-dialog','report-print'):
            self.assertIn(target,page.ids)
        self.assertNotIn('nav-results',page.ids)

    def test_sdk_zero_exit_with_skipped_packages_is_a_failure_and_confirmation_has_no_bom(self):
        scratch=ROOT/'android/work';scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            with patch.object(installer.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout=b'Skipping packages: license not accepted')) as run:
                with redirect_stdout(io.StringIO()), self.assertRaisesRegex(RuntimeError,'did not install'):
                    installer.install(Path(folder),Path(folder)/'install.log')
                sent=run.call_args.kwargs['input']
                self.assertTrue(sent.startswith(b'y\n'))
                self.assertNotIn(b'\xef\xbb\xbf',sent)

    def test_existing_complete_sdk_does_not_download_or_prompt_again(self):
        scratch=ROOT/'android/work';scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            sdk=Path(folder)
            for name in installer.REQUIRED:
                target=sdk/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(b'fixture')
            with patch.object(installer.subprocess,'run') as run, redirect_stdout(io.StringIO()):
                installer.install(sdk,sdk/'install.log')
                run.assert_not_called()

    def test_prepared_assets_use_native_save_and_do_not_register_a_worker(self):
        scratch=ROOT/'android/work';scratch.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as folder:
            destination=Path(folder);builder.prepare_assets(destination)
            index=(destination/'web/index.html').read_text(encoding='utf-8')
            self.assertIn('data-native-app="android"',index)
            self.assertNotIn('src="/assets/pwa.js"',index)
            self.assertNotIn('rel="manifest"',index)
            self.assertEqual((destination/'web/app.js').read_bytes(),(ROOT/'web/app.js').read_bytes())
            self.assertEqual({p.relative_to(destination/'web').as_posix() for p in destination.rglob('*') if p.is_file()},set(builder.ASSETS))
            self.assertFalse(any(p.suffix in ('.sqlite','.jks','.json','.bin','.npz') for p in destination.rglob('*') if p.is_file()))

    def test_android_manifest_has_only_network_permission_and_no_backups(self):
        manifest=ET.parse(ROOT/'android/AndroidManifest.xml').getroot()
        ns='{http://schemas.android.com/apk/res/android}'
        self.assertEqual([p.get(ns+'name') for p in manifest.findall('uses-permission')],['android.permission.INTERNET'])
        app=manifest.find('application')
        self.assertEqual(app.get(ns+'usesCleartextTraffic'),'false')
        self.assertEqual(app.get(ns+'allowBackup'),'false')
        self.assertEqual(app.get(ns+'debuggable'),'false')
        self.assertEqual(manifest.find('uses-sdk').get(ns+'minSdkVersion'),'26')

if __name__=='__main__':unittest.main()
