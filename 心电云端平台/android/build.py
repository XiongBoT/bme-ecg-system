"""Build an installable, signed APK using the official SDK, without Gradle downloads."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parent
PROJECT=ROOT.parent
WEB=PROJECT/'web'
ASSETS=('applications.js','health.js','health_core.js','health.css','navigation.css','index.html','app.js','workspace.js','devices.js','measurement.js','mobile.js',
        'heartlife_core.js','replica.js','unified.js','unified.css',
        'workflow_core.js','review.js','tasks.html','operations.html','workflow-page.js','workflow.css',
        'annotations.js','annotations.css','backup-schedule.js',
        'physiology.js','physiology.css','experience_core.js','experience.js','experience.css',
        'connection.js','desktop_core.js','desktop.js','desktop.css',
        'style.css','workspace.css','measurement.css','mobile.css','pwa.css',
        'device-manager.html','device-manager.js','device-manager.css',
        'database-manager.html','database-manager.js','database-manager.css',
        'admin-common.js','admin.css',
        'icons/icon-192.png','icons/icon-512.png','icons/icon-maskable.png','icons/apple-touch-icon.png')
STUDIO_ASSETS=('studio.js','studio.css','personal.js','plots.js','screening.js')

def verify_workbench_assets(archive: zipfile.ZipFile, *, linked: bool):
    """The cloud WebView also serves scripts and styles from the installed APK."""
    sources={f'web/{name}':WEB/name for name in ASSETS if name.endswith(('.js','.css'))}
    if linked:
        sources.update({f'studio-assets/{name}':PROJECT/'course/web'/name for name in STUDIO_ASSETS})
    names=set(archive.namelist())
    stale=[path for path,source in sources.items()
           if 'assets/'+path not in names or archive.read('assets/'+path)!=source.read_bytes()]
    if stale:
        raise ValueError('Missing or outdated workbench assets in APK: '+', '.join(stale))

def prepare_assets(destination: Path):
    for name in ASSETS:
        source=WEB/name
        target=destination/'web'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        if name.endswith('.html'):
            html=source.read_text(encoding='utf-8')
            html=html.replace('<html lang="zh-CN">','<html lang="zh-CN" data-native-app="android">')
            if name=='index.html':
                html=html.replace('<html ', '<html data-life-export="android" ',1)
            html=re.sub(r'<script src="/assets/pwa.js" defer></script>','',html)
            html=re.sub(r'<link rel="manifest"[^>]*>','',html)
            html=html.replace('</head>','<style>.app-access,#account-install,#login-download,#nav-download{display:none!important}</style></head>')
            target.write_text(html,encoding='utf-8',newline='\n')
        else: shutil.copyfile(source,target)
    # Ensure no linked asset is missing. Do not package data, credentials or fixtures.
    for name in ('index.html','device-manager.html'):
        for linked in re.findall(r'(?:src|href)="/assets/([^"?#]+)"',(destination/'web'/name).read_text(encoding='utf-8')):
            if not (destination/'web'/linked).is_file(): raise ValueError('Unpackaged asset: '+linked)

def prepare_link(destination: Path, companion=False, phone=False):
    web=destination/'web'
    html=(web/'index.html').read_text(encoding='utf-8').replace(' data-native-app="android"','')
    html=html.replace('</head>', '<style>#service,#back-records,#health-subback,.remember-options,#remember-feedback,#download,#account-work-group,#task-center,#report-dialog .report-actions:last-child'
                      '{display:none!important}</style><script src="/assets/link.js"></script></head>')
    # A paired computer may still serve an older studio. Match the APK's own JS.
    studio=(PROJECT/'course/web/index.html').read_text(encoding='utf8')
    body=studio.split('<body>',1)[1].split('</body>',1)[0]
    if '</template>' in body or '</body>' not in html:
        raise ValueError('Invalid studio template')
    html=html.replace('</body>','<template id="bundled-studio">'+body+'</template></body>')
    (web/'linked.html').write_text(html,encoding='utf-8',newline='\n')
    shutil.copyfile(ROOT/'link.js',web/'link.js')
    if companion:
        dist=PROJECT.parent/'heartlife'/'frontend'/'dist'
        index=(dist/'index.html').read_text(encoding='utf8')
        if '/assets/index-' not in index or '/heartlife/assets/' in index:
            raise ValueError('Build HeartLife at the root URL first')
        life=destination/'life'
        life.mkdir()
        for ext in ('js','css'):
            name, = re.findall(r'/assets/(index-[A-Za-z0-9_-]+[.]'+ext+r')"', index)
            shutil.copyfile(dist/'assets'/name, life/('app.'+ext))
        for file in (dist/'assets').iterdir():
            if re.fullmatch(r'[A-Za-z0-9_-]+[.](js|css|svg|png|woff2)',file.name):
                shutil.copyfile(file,life/file.name)
        loader='<script src="/assets/link.js"></script>'
        (life/'index.html').write_text(index.replace('<head>','<head>'+loader),encoding='utf8')
        linked=web/'linked.html'
        linked.write_text(linked.read_text(encoding='utf8').replace('<head>','<head><meta name="paired-life" content="1">'),encoding='utf8')
    if phone:
        from phone_data import prepare
        offline = destination/'phone'
        prepare(offline)
        for file in ('phone.html','phone.css','phone.js','phone-store.mjs'):
            shutil.copyfile(ROOT/file,offline/file)
    studio=destination/'studio-assets'
    studio.mkdir()
    for name in STUDIO_ASSETS:
        shutil.copyfile(PROJECT/'course'/'web'/name,studio/name)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--phone',action='store_true',help='Use the course Python environment to add standalone Android profiles and verified PhysioNet replays')
    parser.add_argument('--companion',action='store_true',help='Include local HeartLife in the paired build')
    parser.add_argument('--linked',action='store_true',help='Build independent classroom pairing APK')
    parser.add_argument('--sdk',type=Path,default=os.getenv('ANDROID_HOME'))
    parser.add_argument('--jdk',type=Path,default=os.getenv('JAVA_HOME'))
    parser.add_argument('--build-tools',default='35.0.0')
    parser.add_argument('--api',default='35')
    parser.add_argument('--build-root',type=Path,help='ASCII temporary path for Windows Android tools')
    parser.add_argument('--signing-dir',type=Path,help='Reuse the existing private signing pair without copying it into a worktree')
    parser.add_argument('--prepare-only',action='store_true')
    args=parser.parse_args()
    work=args.build_root or (args.sdk.resolve()/'app-build' if os.name=='nt' and args.sdk else ROOT/'work')
    if os.name=='nt' and not args.prepare_only and not str(work).isascii():
        parser.error('Windows Android tools need an ASCII --build-root, for example D:/workspace/bme-android-build')
    work.mkdir(parents=True,exist_ok=True)
    build=Path(tempfile.mkdtemp(prefix='build-',dir=work))
    assets=build/'assets';prepare_assets(assets)
    if args.companion and not args.linked: parser.error('--companion requires --linked')
    if args.phone and not args.companion: parser.error('--phone requires --companion and --linked')
    zxing = PROJECT.parent/'work/core-3.5.3.jar'
    if args.linked:
        if not zxing.is_file() or hashlib.sha256(zxing.read_bytes()).hexdigest() != (
                '8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82'):
            parser.error('Prepare the pinned ZXing core 3.5.3 JAR as described in android/README.md')
        shutil.copyfile(ROOT/'ZXING-LICENSE.txt',assets/'ZXING-LICENSE.txt')
    if args.linked: prepare_link(assets,args.companion,args.phone)
    if args.prepare_only:
        print('Prepared exact app assets:',assets)
        return
    if not args.sdk or not args.jdk: parser.error('Provide --sdk and --jdk (or ANDROID_HOME/JAVA_HOME)')
    tools=args.sdk/'build-tools'/args.build_tools
    android=args.sdk/'platforms'/('android-'+args.api)/'android.jar'
    suffix='.exe' if os.name=='nt' else ''
    aapt=tools/('aapt2'+suffix);align=tools/('zipalign'+suffix)
    java=args.jdk/'bin'/('java'+suffix); javac=args.jdk/'bin'/('javac'+suffix)
    keytool=args.jdk/'bin'/('keytool'+suffix)
    for path in (aapt,align,android,java,javac,keytool,tools/'lib/d8.jar',tools/'lib/apksigner.jar'):
        if not path.is_file(): parser.error('Missing build tool: '+str(path))
    def run(*command,env=None):
        result=subprocess.run([str(s) for s in command],cwd=build,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
        if result.returncode: raise RuntimeError(result.stdout+'\n'+result.stderr)
        return result.stdout+result.stderr
    res=build/'res';shutil.copytree(ROOT/'res',res)
    manifest=build/'AndroidManifest.xml';shutil.copyfile(ROOT/'AndroidManifest.xml',manifest)
    sources=build/'src';shutil.copytree(ROOT/'src',sources)
    if args.linked:
        package='com.xiongbot.ecgrecords'
        text=manifest.read_text(encoding='utf-8').replace('package="'+package+'"','package="'+package+'.linked"')
        text=text.replace('android:versionCode="5"', 'android:versionCode="25"').replace('android:versionName="1.1.1"', 'android:versionName="1.1.22"')
        text=text.replace('android:label="心电健康助手"','android:label="心电助手联测"')
        text=text.replace('android:name=".MainActivity"', 'android:name="'+package+'.MainActivity" android:exported="false" />\n'
                          '        <activity android:name="'+package+'.LinkActivity"')
        text=text.replace('<application ', '<uses-permission android:name="android.permission.CAMERA" />\n'
                          '    <uses-feature android:name="android.hardware.camera" android:required="false" />\n'
                          '    <uses-feature android:name="android.hardware.camera.autofocus" android:required="false" />\n'
                          '    <application ')
        if args.phone:
            text=text.replace('<application ', '<uses-permission android:name="android.permission.ACCESS_NETWORK_STATE" />\n'
                              '    <uses-permission android:name="android.permission.RECEIVE_BOOT_COMPLETED" />\n'
                              '    <application ')
            text=text.replace('</application>', '    <service android:name="'+package+'.SyncJob" '
                              'android:exported="true" android:permission="android.permission.BIND_JOB_SERVICE" />\n'
                              '    </application>')
        manifest.write_text(text,encoding='utf-8')
        for name in ('PairCamera.java','PairQr.java','PhoneCloud.java','SyncJob.java'):
            shutil.copyfile(ROOT/name,sources/name)
        shutil.copyfile(ROOT/'LinkActivity.java',sources/'LinkActivity.java')
    (res/'drawable').mkdir(exist_ok=True)
    shutil.copyfile(WEB/'icons/icon-192.png',res/'drawable/app_icon.png')
    run(aapt,'compile','--dir',res,'-o',build/'resources.zip')
    apk=build/'unsigned.apk'
    run(aapt,'link','-o',apk,'-I',android,'--manifest',manifest,
        '-A',assets,'--min-sdk-version','26','--target-sdk-version','35',build/'resources.zip')
    classes=build/'classes';classes.mkdir()
    # javac needs the JDK's LambdaMetafactory while compiling Java 8 lambdas;
    # Android's platform stubs alone do not contain that compiler entry point.
    run(javac,'-J-Duser.language=en','-J-Duser.country=US','-encoding','UTF-8','--release','8','-classpath',os.pathsep.join(map(str,[android,zxing] if args.linked else [android])),
        '-d',classes,*sorted(sources.rglob('*.java')))
    dex=build/'dex';dex.mkdir()
    run(java,'-cp',tools/'lib/d8.jar','com.android.tools.r8.D8','--release','--min-api','26',
        '--lib',android,'--output',dex,*sorted(classes.rglob('*.class')),*([zxing] if args.linked else []))
    with zipfile.ZipFile(apk,'a',compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(dex.glob('*.dex')): archive.write(path,path.name)
    aligned=build/'aligned.apk';run(align,'-f','-p','4',apk,aligned)
    signing=args.signing_dir or ROOT/'work'/'signing'
    if args.signing_dir and not all((signing/name).is_file() for name in ('ecg-release.jks','store-password.txt')):
        raise ValueError('Explicit signing directory must contain the existing key/password pair.')
    signing.mkdir(parents=True,exist_ok=True)
    key=signing/'ecg-release.jks';password=signing/'store-password.txt'
    if key.exists() != password.exists(): raise ValueError('Incomplete signing pair; restore original key/password. Never replace an existing release key.')
    if not key.exists():
        password.write_text(secrets.token_urlsafe(48),encoding='ascii')
        try:
            run(keytool,'-genkeypair','-keystore',key,'-storetype','JKS','-alias','ecg-release',
                '-keyalg','RSA','-keysize','3072','-validity','10000',
                '-dname','CN=ECG Records, OU=Biomedical Engineering Project',
                '-storepass:file',password,'-keypass:file',password,'-noprompt')
        except Exception:
            if not key.exists(): password.unlink()
            raise
    output=ROOT/'dist'
    if args.linked: output=output/'linked'
    output.mkdir(exist_ok=True,parents=True)
    signed=build/('ecg-linked.apk' if args.linked else 'ecg-records-1.1.1.apk')
    signing_env=os.environ.copy()
    signing_env['ECG_APK_SIGNING_PASSWORD']=password.read_text(encoding='ascii').strip()
    run(java,'-jar',tools/'lib/apksigner.jar','sign','--ks',key,'--ks-key-alias','ecg-release',
        '--ks-pass','env:ECG_APK_SIGNING_PASSWORD','--key-pass','env:ECG_APK_SIGNING_PASSWORD',
        '--v1-signing-enabled','true','--v2-signing-enabled','true','--out',signed,aligned,env=signing_env)
    verification=run(java,'-jar',tools/'lib/apksigner.jar','verify','--verbose','--print-certs',signed)
    metadata=run(aapt,'dump','badging',signed)
    run(align,'-c','-p','4',signed)
    with zipfile.ZipFile(signed) as archive:
        verify_workbench_assets(archive,linked=args.linked)
        names=archive.namelist()
        assert 'classes.dex' in names and 'AndroidManifest.xml' in names
        assert not any('fixture' in n or 'preview' in n or 'credentials' in n for n in names)
        assert ('assets/phone/index.json' in names)==args.phone
        assert ('android.permission.RECEIVE_BOOT_COMPLETED' in metadata)==args.phone
        assert 'assets/web/replica.js' in names
        assert 'assets/web/mobile.js' in names
        assert 'assets/web/pwa.js' not in names
        assert ('assets/web/linked.html' in names)==args.linked
        assert ('android.permission.CAMERA' in metadata)==args.linked
        assert ('assets/ZXING-LICENSE.txt' in names)==args.linked
        if args.linked:
            assert 'assets/studio-assets/studio.js' in names and 'assets/web/link.js' in names
            assert 'com.xiongbot.ecgrecords.linked' in metadata
    final=output/signed.name
    shutil.copyfile(signed,final)
    digest=hashlib.sha256(final.read_bytes()).hexdigest()
    (output/(final.name+'.sha256')).write_text(digest+'  '+final.name+'\n',encoding='ascii')
    (output/'verification.txt').write_text(verification+'\n'+metadata,encoding='utf-8')
    (output/'build-info.json').write_text(json.dumps({'apk':final.name,'sha256':digest,'bytes':final.stat().st_size,'api':args.api,'build_tools':args.build_tools,'origin':'https://62.234.150.104','assets':list(ASSETS)},ensure_ascii=False,indent=2),encoding='utf-8')
    print('APK:',final)
    print('SHA256:',digest)
    print('Signature, alignment, manifest and asset checks passed. Device installation still requires testing.')

if __name__=='__main__':main()
