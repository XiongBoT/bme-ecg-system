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
    shutil.copytree(base/'DLLs',runtime/'DLLs',ignore=ignore)
    packages = runtime/'Lib/site-packages'
    packages.mkdir()
    names = set('fastapi starlette pydantic pydantic_core typing_extensions typing_inspection '
                'annotated_types annotated_doc anyio idna uvicorn click h11 numpy scipy tzdata '
                'opentelemetry opentelemetry_api bcrypt colorama sniffio'.split())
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
            elif src.suffix == '.py':
                shutil.copy2(src,dst)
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
    for label,flag in [('启动心电健康助手',''),('离线备用','--offline')]:
        (out/(label+'.cmd')).write_text(
            '@echo off\ncd /d "%~dp0"\n"runtime\\python.exe" -B -X utf8 -m course '+flag+' %*\nif errorlevel 1 pause\n',
            encoding='ascii',newline='\r\n')
    (out/'使用说明.txt').write_text(
        '解压整个文件夹，再双击“启动心电健康助手.cmd”。请保留命令窗口，结束时按 Ctrl+C。\n'
        '首次填写用户名和密码注册。绑定模拟设备，认领 10 条合成示例。打开模拟测量，选择 1、3 或 5 分钟。\n'
        '回放结束后数据自动保存到本机账号。已保存的记录可在我的记录中查看和导出。\n'
        '本包仅含合成信号，不能用于诊断。真实案例、账号和设备密钥均未打包。离线备用不共享账号。\n'
        '本机数据库位于 %LOCALAPPDATA%\\ECG-Workbench-1226。请勿在共享电脑上保留私人记录。\n',
        encoding='utf-8-sig')
    subprocess.run([runtime/'python.exe','-B','-X','utf8','-m','course','--check'],cwd=out,check=True)
    restricted = {'.pem','.db','.sqlite','.sqlite3','.pfx','.jks','.key','.csv','.env'}
    if any(p.suffix.lower() in restricted for p in out.rglob('*') if p.is_file()):
        raise ValueError('发现不应分发的文件，请检查打包目录')
    if Path(str(out)+'.zip').exists(): raise FileExistsError(out)
    print(shutil.make_archive(str(out),'zip',root_dir=out))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('destination',type=Path)
    build(parser.parse_args().destination.resolve())
