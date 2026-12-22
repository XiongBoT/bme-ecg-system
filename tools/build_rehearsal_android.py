"""Build a separate loopback-only APK for a running rehearsal. Never use release keys."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def replace(path, old, new):
    text=path.read_text(encoding='utf8')
    if old not in text:
        raise ValueError(f'Unexpected rehearsal template in {path.name}')
    path.write_text(text.replace(old,new,1),encoding='utf8')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('session',type=Path)
    parser.add_argument('--build-root',type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    session=args.session.resolve()
    if session.parent!=root/'work' or not session.name.startswith('rehearsal-'):
        parser.error('Use the current temporary rehearsal directory')
    src=root/'心电云端平台/android'
    # The test certificate and test keystore only live for this rehearsal.
    with tempfile.TemporaryDirectory(dir=session) as tmp:
        dest=Path(tmp)/'android'
        for sub in ('src','res'):
            shutil.copytree(src/sub,dest/sub)
        shutil.copytree(session/'ecg-system/ecg-cloud/web',dest.parent/'web')
        for name in ('build.py','AndroidManifest.xml'):
            shutil.copyfile(src/name,dest/name)
        manifest=dest/'AndroidManifest.xml'
        replace(manifest,'package="com.xiongbot.ecgrecords"','package="com.xiongbot.ecgrecords.rehearsal"')
        replace(manifest,'android:name=".MainActivity"','android:name="com.xiongbot.ecgrecords.MainActivity"')
        replace(manifest,'心电健康助手','心电云端排练')
        policy=dest/'src/com/xiongbot/ecgrecords/WebPolicy.java'
        replace(policy,'https://62.234.150.104','https://127.0.0.1:18443')
        replace(policy,'"62.234.150.104".equals(uri.getHost())','"127.0.0.1".equals(uri.getHost())')
        replace(policy,'uri.getPort() == -1 || uri.getPort() == 443','uri.getPort() == 18443')
        (dest/'res/raw').mkdir(exist_ok=True)
        shutil.copyfile(session/'session.crt',dest/'res/raw/rehearsal.crt')
        replace(dest/'res/xml/network_security_config.xml','src="system"','src="@raw/rehearsal"')
        subprocess.run([sys.executable,str(dest/'build.py'),'--build-root',str(args.build_root.resolve())],check=True)
        apk,=(dest/'dist').glob('*.apk')
        shutil.copyfile(apk,session/'rehearsal.apk')
        print(session/'rehearsal.apk')


if __name__=='__main__':
    main()
