"""Assemble an isolated, course demo with optional verified PhysioNet excerpts from the active Windows environment."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
WEB = '心电云端平台'
PI = '树莓派心电终端'

# Direct script execution puts course/ ahead of the standard library. NumPy
# needs the stdlib platform module, while this project also has course/platform.py.
if not __package__ and sys.path and Path(sys.path[0]).resolve() == Path(__file__).resolve().parent:
    sys.path[0] = str(ROOT / WEB)


def copy_companion_ui(dist, target):
    # Use the same root-based Vite bundle as the Android pairing build.
    index = dist/'index.html'
    if not index.is_file() or index.is_symlink() or (dist/'assets').is_symlink():
        raise ValueError('缺少心伴前端或构建路径无效')
    html = index.read_text(encoding='utf8')
    if '/assets/index-' not in html or '/heartlife/assets/' in html:
        raise ValueError('请按根路径构建心伴前端')
    assets = target/'assets'
    assets.mkdir(parents=True)
    for src in (dist/'assets').iterdir():
        if (src.is_file() and not src.is_symlink()
                and re.fullmatch(r'[A-Za-z0-9_-]+[.](js|css|svg|png|woff2)', src.name)):
            shutil.copy2(src, assets/src.name)
    for name in re.findall(r'(?:src|href)="/assets/([^"]+)"', html):
        if name != Path(name).name or not (assets/name).is_file():
            raise ValueError('心伴前端引用了缺失的资源')
    shutil.copy2(index, target/'index.html')


def include_companion(out, env, tracked):
    dest = out/'heartlife'
    packages = dest/'lib'
    packages.mkdir(parents=True)
    # Only runtime dependencies from the isolated HeartLife environment.
    names = set(('_argon2_cffi_bindings _yaml _cffi_backend alembic annotated_types anyio argon2 '
                 'certifi cffi click colorama dotenv fastapi greenlet h11 httpcore httptools httpx idna '
                 'mako markupsafe packaging pycparser pydantic pydantic_core pydantic_settings '
                 'sqlalchemy starlette tzdata typing_extensions uvicorn websockets yaml').split())
    for src in (env/'Lib/site-packages').iterdir():
        name = src.name.split('-')[0].split('.')[0].lower()
        if name not in names or src.is_symlink():
            continue
        if src.is_dir():
            shutil.copytree(src, packages/src.name, ignore=shutil.ignore_patterns(
                '__pycache__', '*.pyc', 'tests', 'testing', '*.key', '*.pem', '*.pfx', '*.csv', '*.db'))
        elif src.suffix in ('.py', '.pyd'):
            shutil.copy2(src, packages/src.name)
    import ssl
    bundle = env/'Lib/site-packages/certifi/cacert.pem'
    if b'PRIVATE KEY' in bundle.read_bytes() or not ssl.create_default_context(cafile=str(bundle)).get_ca_certs():
        raise ValueError('Unexpected CA bundle')
    shutil.copy2(bundle, packages/'certifi/cacert.pem')
    for rel in tracked:
        if rel.startswith(('heartlife/backend/app/', 'heartlife/backend/migrations/')) or rel in (
                'heartlife/backend/course_local.py', 'heartlife/backend/alembic.ini'):
            target = out/rel
            target.parent.mkdir(exist_ok=True, parents=True)
            shutil.copy2(ROOT/rel, target)
    dist = ROOT/'heartlife'/'frontend'/'dist'
    copy_companion_ui(dist, dest/'frontend'/'dist')
    subprocess.run([out/'runtime/python.exe','-B','-X','utf8','-c',
                    "import sys; from zoneinfo import ZoneInfo; ZoneInfo('Asia/Shanghai'); "
                    "sys.path[:0]=['heartlife/lib','heartlife/backend']; "
                    "from app.main import create_app; from argon2 import PasswordHasher; "
                    "assert PasswordHasher().hash('test'); import httpx"],cwd=out,check=True)


def copy_public_ecg(out):
    from course.public_ecg import PUBLIC
    data = out / 'work' / 'physionet_sources'
    data.mkdir(parents=True, exist_ok=False)
    files = {}
    for clip in PUBLIC.values():
        path = data / (clip.record + '.dat')
        path.write_bytes(clip.read())
        files[path] = clip
    shutil.copyfile(ROOT/'docs/公开心电来源.md', out/'公开心电来源.md')
    return files


def check_distribution(out, public_files):
    runtime = out / 'runtime'
    for path, clip in public_files.items():
        if path.is_symlink():
            raise ValueError('公开片段不能为链接')
        clip.check(path.read_bytes())
    restricted = {'.draft','.pem','.db','.sqlite','.sqlite3','.pfx','.p12','.jks','.keystore','.key','.csv','.env','.dat','.hea','.atr','.log'}
    permitted = {runtime/'Lib/codex-rejected-cas.pem', out/'heartlife/lib/certifi/cacert.pem', *public_files}
    for path in out.rglob('*'):
        if path.is_file() and path not in permitted and (
                path.suffix.lower() in restricted or path.name.lower() == 'config.bin' or path.name.lower().startswith('.env')
                or path.name.lower().endswith(('-wal','-shm','-journal'))):
            raise ValueError('发现不应分发的文件，请检查打包目录')


def build_launcher(destination):
    compiler = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    if destination.exists():
        raise FileExistsError(destination)
    subprocess.run([compiler, '/nologo', '/target:winexe', '/optimize+', '/codepage:65001',
                    '/utf8output', '/r:System.Windows.Forms.dll', '/r:System.Drawing.dll',
                    '/out:' + str(destination), Path(__file__).with_name('DesktopLauncher.cs')], check=True)


def build(out, heartlife_env=None, public_ecg=False):
    if sys.platform != 'win32' or sys.prefix == sys.base_prefix:
        raise RuntimeError('使用已安装课程依赖的 Windows 虚拟环境运行')
    out.mkdir(parents=True, exist_ok=False)
    root = out
    if heartlife_env:
        build_launcher(root/'心电健康助手.exe')
        out = root/'应用文件'
        out.mkdir()
    runtime = out / 'runtime'
    runtime.mkdir()
    base = Path(sys.base_prefix)
    ignore = shutil.ignore_patterns('__pycache__', '*.pyc', '.git', 'site-packages', 'tests', 'test')
    for name in ('python.exe','python3.dll',f'python3{sys.version_info.minor}.dll',
                 'vcruntime140.dll','vcruntime140_1.dll','LICENSE.txt'):
        shutil.copy2(base/name, runtime/name)
    # Only ship modules from Python's standard library, never host-specific files.
    for src in (base/'Lib').iterdir():
        if src.stem not in sys.stdlib_module_names or src.is_symlink():
            continue
        dst = runtime/'Lib'/src.name
        dst.parent.mkdir(exist_ok=True)
        if src.is_dir():
            shutil.copytree(src,dst,ignore=ignore)
        elif src.suffix=='.py':
            shutil.copy2(src,dst)
    # Some distributions require a public CA distrust list in SSLContext.__new__.
    # Keep the runtime policy intact, never copy an arbitrary PEM or key.
    distrust = base/'Lib/codex-rejected-cas.pem'
    if distrust.is_file() and distrust.name in (base/'Lib/ssl.py').read_text(encoding='utf-8'):
        content = distrust.read_bytes()
        if not re.fullmatch(rb'-----BEGIN TRUSTED CERTIFICATE-----[A-Za-z0-9+/=\s]+-----END TRUSTED CERTIFICATE-----\s*', content):
            raise ValueError('Unexpected content in the runtime CA distrust list')
        shutil.copy2(distrust,runtime/'Lib'/distrust.name)
    shutil.copytree(base/'DLLs',runtime/'DLLs',ignore=ignore)
    packages = runtime/'Lib/site-packages'
    packages.mkdir()
    names = set('fastapi starlette pydantic pydantic_core typing_extensions typing_inspection '
                'annotated_types annotated_doc anyio idna uvicorn click h11 numpy scipy tzdata '
                'opentelemetry opentelemetry_api bcrypt colorama sniffio '
                'cryptography cffi pycparser _cffi_backend'.split())
    for location in (Path(sys.prefix),base):
        for src in (location/'Lib/site-packages').iterdir():
            name = src.name.split('-')[0].split('.')[0].lower()
            if location == base and name not in ('tzdata','colorama','sniffio'):
                continue
            dst = packages/src.name
            if name not in names or dst.exists() or src.suffix in ('.whl','.pth'):
                continue
            if src.is_dir():
                shutil.copytree(src,dst,ignore=ignore)
                if src.name=='numpy':
                    # numpy.testing imports this helper at runtime through scipy.
                    helper = Path('_core/tests/_natype.py')
                    (dst/helper.parent).mkdir(parents=True,exist_ok=True)
                    shutil.copy2(src/helper,dst/helper)
            elif src.suffix in ('.py','.pyd'):
                shutil.copy2(src,dst)
    # The MIT-licensed, standalone encoder retains its copyright notice.
    qr = Path('Lib/site-packages/reportlab/graphics/barcode/qrencoder.py')
    shutil.copy2(next(p/qr for p in (Path(sys.prefix),base) if (p/qr).is_file()),packages/'qrencoder.py')
    # Explicit imports isolate the portable build from host Python and the user site.
    (runtime/f'python3{sys.version_info.minor}._pth').write_text(
        'Lib\nDLLs\nLib/site-packages\n../'+WEB+'\n',encoding='utf-8')
    tracked = subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\x00')
    required = WEB + '/course/drafts.py'
    if required not in tracked:
        tracked.append(required)
    for rel in filter(None,tracked):
        path = Path(rel)
        folder = str(path.parent).replace('\\','/')
        include = (rel.startswith((WEB+'/web/', WEB+'/course/', WEB+'/cloud_model/',WEB+'/research/'))
                   or folder == WEB and path.suffix=='.py'
                   or rel in (WEB+'/client-releases.json',WEB+'/启动课程汇报.cmd',WEB+'/离线备用.cmd')
                   or folder==PI and path.stem in ('contracts','signal_analysis','rpeak_detector',
                                                    'preprocessing','signal_quality','notch_filter')
                   or folder==PI+'/cardioedge' and (path.suffix in ('.py','.txt') or path.name=='portable_weights.npz')
                   or folder=='docs/algorithm-validation' and path.name in (
                       'classification-benchmark.json','qrs-comparison.json','report.json')
                   or rel=='docs/12月26日软件汇报.md')
        if not include or path.suffix.lower() in ('.csv','.sqlite','.pem','.key','.db'):
            continue
        dest = out/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/path,dest)
    launchers = [('启动心电健康助手',''),('启动手机联测','--share'),('离线备用','--offline')]
    intro = ''
    if heartlife_env:
        include_companion(out, heartlife_env, tracked)
        launchers = [('启动心电健康助手','--heartlife'),('启动手机联测','--share --heartlife'),
                     ('仅心电工作台',''),('离线备用','--offline')]
        intro = ('一体版 · 心电、日记、计划、发现、我的共用一次登录。\n'
                 '心电页直接查看模拟记录。点“更多”可管理设备、打开回收站或回放公开数据。\n'
                 '点头像或从左侧向右滑打开个人菜单。私人周报只统计本人的实采心电。\n'
                 '从测量报告点“当天日记”记录生活，点“当天心电记录”查看对应日期的记录。\n\n')
    (out/'配置AI解读.cmd').write_text(
        '@echo off\ncd /d "%~dp0"\n"runtime\\python.exe" -B -X utf8 -m course.ai_setup\npause\n',
        encoding='ascii',newline='\r\n')
    intro += '可选在线解读请双击“配置AI解读.cmd”。仅在本机输入 DeepSeek 密钥。使用本工作台的账号共用额度，实采和公开回放逐次确认后仅发送 10 项汇总。模拟和干扰记录仅本地展示。\n\n'
    for label,flag in launchers:
        (out/(label+'.cmd')).write_text(
            '@echo off\ncd /d "%~dp0"\n"runtime\\python.exe" -B -X utf8 -m course '+flag+' %*\nif errorlevel 1 pause\n',
            encoding='ascii',newline='\r\n')
    public_files = copy_public_ecg(out) if public_ecg else {}
    if public_files:
        intro = ('公开回放请双击“离线备用.cmd”，或登录后点“更多 → 波形回放”。在数据来源中切换数据库。'
                 '本包包含二十四段公开心电，来源与许可见“公开心电来源.md”。不写入个人记录。\n\n' + intro)
    (out/'使用说明.txt').write_text(intro +
        '心电健康助手　|　电脑与手机共用一个工作台\n\n'
        '完整解压 Windows 压缩包。以下启动方式选一种即可。运行期间请保留命令窗口，退出时按 Ctrl+C。\n'
        '仅在电脑使用时，双击“启动心电健康助手.cmd”。\n'
        '手机和电脑联测时，只运行“启动手机联测.cmd”。手机和电脑连接同一可信网络。若有多个地址，选择手机所在网段。\n'
        '手机安装配套 ecg-linked.apk，点“扫码连接电脑”，核对地址和指纹再确认。无相机权限时可用“手动配对”。\n'
        '切回电脑工作台，先在一端用用户名和密码注册，另一端登录同一账号。联测账号与公网账号分开。二维码仅本次启动有效，请勿分享或投屏。\n'
        '短时断网恢复后自动检查连接，也可在“连接管理”中重连，保留当前页面。若无法连接，请检查同网段、网络隔离和 Windows 专用网络的应用访问权限。也可在电脑普通与隐私窗口分别登录演示。\n'
        '绑定模拟设备，可选择认领 10 条模拟记录。点“发起测量”，选中模拟终端，选择 1、3 或 5 分钟，确认并开始。另一端点“查看同步波形”。\n'
        '任一端可提前结束。请等待记录保存后再关闭服务。联测依赖电脑服务运行，重启后需重新配对。\n'
        '先看个人摘要中的可用时长和信号状态。在心搏片段对照中点波形，或点解读中的“回看”，可定位到原波形。点“返回片段对照”继续比较。我的记录支持复看和导出。\n'
        '课堂建议用平直干扰实验，选择 1 分钟，在约 30 秒时提前结束，核对两端报告时长、质量和记录编号。\n'
        '需要原线上记录时，手机和电脑都选择云端工作台。云端扩展需另行部署，课堂使用电脑工作台即可。同名账号不会跨服务自动合并。\n'
        '云端启用后，可在云端工作台的“云端归档”中生成一次性连接码，5 分钟内粘贴到电脑工作台的“云端归档”，核对接收账号并确认。请勿投屏连接码。\n'
        '默认仅归档新模拟测量，历史测量需主动勾选。断网会自动重试，服务重启或登录过期后需重新授权。同一接收账号重连后会继续待传记录。两端的删除互不影响。\n'
        '若服务意外退出，重新启动后只保留上次确认的片段。手机暂时断网时电脑继续计时，可重新进入测量查看。\n'
        '模拟记录不进入个人实采趋势或心电周报。合成信号不做心搏分类，本包不能用于诊断。私人记录、账号和设备密钥均未打包。离线备用不共享账号。\n'
        '本机数据库位于 %LOCALAPPDATA%\\ECG-Workbench-1226。请勿在共享电脑上保留私人记录。\n',
        encoding='utf-8-sig')
    subprocess.run([runtime/'python.exe','-B','-X','utf8','-m','course','--check'],cwd=out,check=True)
    subprocess.run([runtime/'python.exe','-B','-X','utf8','-c',
                    "from course.link import Pair, qr_svg; import tempfile,ssl; "
                    "ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); "
                    "d=tempfile.TemporaryDirectory(); p=Pair('127.0.0.1',12345,d.name); "
                    "assert '<svg' in qr_svg(p.code); d.cleanup()"],cwd=out,check=True)
    check_distribution(out, public_files)
    if heartlife_env:
        (root/'使用说明.txt').write_text(
            '双击心电健康助手.exe，选择电脑使用或手机联测。联测时请选择与手机同网的地址。\n'
            '保持启动窗口打开，结束测量后点停止服务。AI 解读可在窗口下方设置。\n'
            '应用文件中的命令行入口仅供备用。', encoding='utf-8-sig')
    if Path(str(root)+'.zip').exists(): raise FileExistsError(root)
    print(shutil.make_archive(str(root),'zip',root_dir=root))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('destination',type=Path)
    parser.add_argument('--heartlife-env',type=Path,help='心伴专用 Python 3.12 虚拟环境')
    parser.add_argument('--public-ecg', action='store_true', help='仅附带 SHA-256 固定的二十四段 PhysioNet 公开心电')
    args=parser.parse_args()
    build(args.destination.resolve(),args.heartlife_env,args.public_ecg)
