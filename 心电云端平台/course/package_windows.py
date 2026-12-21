"""Assemble an isolated, synthetic-only course demo from the active Windows environment."""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
WEB = '心电云端平台'
PI = '树莓派心电终端'


def build(out):
    if sys.platform != 'win32' or sys.prefix == sys.base_prefix:
        raise RuntimeError('使用已安装课程依赖的 Windows 虚拟环境运行')
    out.mkdir(parents=True, exist_ok=False)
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
        import re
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
    for rel in filter(None,tracked):
        path = Path(rel)
        folder = str(path.parent).replace('\\','/')
        include = (rel.startswith((WEB+'/web/', WEB+'/course/', WEB+'/cloud_model/',WEB+'/research/'))
                   or folder == WEB and path.suffix=='.py'
                   or rel in (WEB+'/client-releases.json',WEB+'/启动课程汇报.cmd',WEB+'/离线备用.cmd')
                   or folder==PI and path.stem in ('contracts','signal_analysis','rpeak_detector',
                                                    'preprocessing','signal_quality','notch_filter')
                   or folder==PI+'/cardioedge' and path.suffix in ('.py','.txt','.npz')
                   or folder=='docs/algorithm-validation' and path.name in (
                       'classification-benchmark.json','qrs-comparison.json','report.json')
                   or rel=='docs/12月26日软件汇报.md')
        if not include or path.suffix.lower() in ('.csv','.sqlite','.pem','.key','.db'):
            continue
        dest = out/path
        dest.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(ROOT/path,dest)
    for label,flag in [('启动心电健康助手',''),('启动手机联测','--share'),('离线备用','--offline')]:
        (out/(label+'.cmd')).write_text(
            '@echo off\ncd /d "%~dp0"\n"runtime\\python.exe" -B -X utf8 -m course '+flag+' %*\nif errorlevel 1 pause\n',
            encoding='ascii',newline='\r\n')
    (out/'使用说明.txt').write_text(
        '心电健康助手　|　电脑与手机共用一个工作台\n\n'
        '完整解压 Windows 压缩包。以下启动方式选一种即可。运行期间请保留命令窗口，退出时按 Ctrl+C。\n'
        '仅在电脑使用时，双击“启动心电健康助手.cmd”。\n'
        '手机和电脑联测时，只运行“启动手机联测.cmd”。手机和电脑连接同一可信网络。若有多个地址，选择手机所在网段。\n'
        '手机安装配套 ecg-linked.apk，用本地扫码工具复制电脑二维码的全部文字，在心电助手联测中粘贴，点“连电脑”，核对地址和指纹。\n'
        '切回电脑工作台，先在一端用用户名和密码注册，另一端登录同一账号。联测账号与公网账号分开。二维码仅本次启动有效，请勿分享或投屏。\n'
        '若无法连接，请检查同网段、网络隔离和 Windows 专用网络的应用访问权限。也可在电脑普通与隐私窗口分别登录演示。\n'
        '绑定模拟设备，可选择认领 10 条合成示例。点“发起测量”，选中模拟终端，选择 1、3 或 5 分钟，确认并开始。另一端点“查看同步波形”。\n'
        '任一端可提前结束。请等待记录保存后再关闭服务。联测依赖电脑服务运行，重启后需重新配对。\n'
        '先看个人摘要中的可用时长、信号状态和波形片段。切到专业分析，可定位心搏、查看滤波各阶段。我的记录支持复看和导出。\n'
        '课堂建议用平直干扰实验，选择 1 分钟，在约 30 秒时提前结束，核对两端报告时长、质量和记录编号。\n'
        '需要原线上记录时，手机和电脑都选择云端工作台。云端扩展需另行部署，课堂使用电脑工作台即可。同名账号不会跨服务自动合并。\n'
        '云端启用后，可在云端工作台的“云端归档”中生成一次性连接码，5 分钟内粘贴到电脑工作台的“云端归档”，核对接收账号并确认。请勿投屏连接码。\n'
        '默认仅归档新模拟测量，历史测量需主动勾选。断网会自动重试，服务重启或登录过期后需重新授权。同一接收账号重连后会继续待传记录。两端的删除互不影响。\n'
        '若服务意外退出，重新启动后只保留上次确认的片段。手机暂时断网时电脑继续计时，可重新进入测量查看。\n'
        '本包仅含合成信号，不能用于诊断。真实案例、账号和设备密钥均未打包。离线备用不共享账号。\n'
        '本机数据库位于 %LOCALAPPDATA%\\ECG-Workbench-1226。请勿在共享电脑上保留私人记录。\n',
        encoding='utf-8-sig')
    subprocess.run([runtime/'python.exe','-B','-X','utf8','-m','course','--check'],cwd=out,check=True)
    subprocess.run([runtime/'python.exe','-B','-X','utf8','-c',
                    "from course.link import Pair, qr_svg; import tempfile,ssl; "
                    "ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); "
                    "d=tempfile.TemporaryDirectory(); p=Pair('127.0.0.1',12345,d.name); "
                    "assert '<svg' in qr_svg(p.code); d.cleanup()"],cwd=out,check=True)
    restricted = {'.pem','.db','.sqlite','.sqlite3','.pfx','.jks','.key','.csv','.env'}
    if any(p.suffix.lower() in restricted and p!=runtime/'Lib'/distrust.name
           for p in out.rglob('*') if p.is_file()):
        raise ValueError('发现不应分发的文件，请检查打包目录')
    if Path(str(out)+'.zip').exists(): raise FileExistsError(out)
    print(shutil.make_archive(str(out),'zip',root_dir=out))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('destination',type=Path)
    build(parser.parse_args().destination.resolve())
