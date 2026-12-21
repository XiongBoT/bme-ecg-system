"""Add the isolated two-window rehearsal to a checked Windows HeartLife ZIP."""
import argparse
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).resolve().parent
CORE_FILES = ('package.json', 'LICENSE', 'NOTICE', 'ThirdPartyNotices.txt', 'index.js', 'browsers.json')
LIB_TYPES = {'.js', '.json', '.LICENSE', '.wasm', '.html', '.css', '.svg', '.ttf', '.png', '.webmanifest'}

LAUNCHER = r"""@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if errorlevel 1 exit /b 1
set "NODE_PATH="
set "NODE_OPTIONS="
"runtime\python.exe" -B -X utf8 "showcase\showcase.py" %*
if errorlevel 1 (
  if /i not "%~1"=="--verify" pause
  exit /b 1
)
"""

GUIDE = """心电健康助手 · 双窗口使用说明

在 Windows 64 位电脑上完整解压到短路径，双击“一键展示.cmd”。
需要本机已安装 Microsoft Edge，无需另装 Python、Node.js 或 Playwright。
请保留命令窗口。两个窗口都关闭后，服务退出。每次启动使用独立数据目录。
如果 Windows 提示找不到文件，请确认已经完整解压，且没有单独移动启动文件。

左窗打开“我的记录”，可以复看波形和报告。右窗是心伴，已打开三个标签页。
第一屏可查看今日习惯。切到周报标签页看上周活动、睡眠和打卡情况。
需要开始新测量时，切到“我的心电记录”，选择 1 分钟平直干扰实验。
分屏时在左窗点“查看同步波形”。观察第 20 至 25 秒的干扰，恢复后点“提前结束”。
预置内容均为合成数据，模拟记录不计入实采统计。请勿输入真实个人资料。
本机独立数据存放在 %LOCALAPPDATA%\\ECG-Showcase\\runs。

手机联测请先退出双窗口模式，再运行“启动手机联测.cmd”，详见“使用说明.txt”。
联测与双窗口各自保存账号和数据。没有手机时可以使用双窗口流程。
如果自动化窗口无法启动，请运行“启动心电健康助手.cmd”，手动注册并绑定模拟设备。
"""


def package(base, out, node, license_file, core):
    if out.exists():
        raise FileExistsError(out)
    if json.loads((core / 'package.json').read_text(encoding='utf8'))['name'] != 'playwright-core':
        raise ValueError('需要 playwright-core 目录')
    if not license_file.read_text(encoding='utf8').startswith('Node.js is licensed'):
        raise ValueError('需要与 node.exe 同版本的许可证')
    with ZipFile(base) as z:
        required = {'runtime/python.exe', 'heartlife/backend/app/seed.py', '启动手机联测.cmd'}
        if not required.issubset(z.namelist()) or b'classroom' not in z.read('heartlife/backend/app/seed.py'):
            raise ValueError('请先构建支持课堂模式的心伴版 ZIP')
        if any(n.casefold().startswith(('showcase/', '一键展示.cmd', '双窗口使用说明.txt')) for n in z.namelist()):
            raise ValueError('该压缩包已包含展示入口')
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        archive = Path(tmp) / 'rehearsal.zip'
        shutil.copyfile(base, archive)
        with ZipFile(archive, 'a', compression=ZIP_DEFLATED) as z:
            z.writestr('一键展示.cmd', LAUNCHER.replace('\n', '\r\n').encode('utf8'))
            z.writestr('双窗口使用说明.txt', GUIDE.replace('\n', '\r\n').encode('utf-8-sig'))
            z.write(node, 'showcase/node.exe')
            z.write(license_file, 'showcase/NODE-LICENSE.txt')
            for name in ('showcase.py', 'showcase.cjs'):
                z.write(HERE / name, 'showcase/' + name)
            prefix = 'showcase/node_modules/playwright-core/'
            for name in CORE_FILES:
                z.write(core / name, prefix + name)
            for src in sorted((core / 'lib').rglob('*')):
                rel = src.relative_to(core)
                if not src.is_file() or src.suffix not in LIB_TYPES:
                    continue
                if any(p.startswith('.') for p in rel.parts) or not src.resolve().is_relative_to(core.resolve()):
                    continue
                z.write(src, prefix + rel.as_posix())
        with ZipFile(archive) as z:
            if z.testzip() is not None:
                raise ValueError('压缩包完整性检查失败')
        with archive.open('rb') as source, out.open('xb') as dest:
            shutil.copyfileobj(source, dest)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('base', 'out', 'node', 'license_file', 'core'):
        parser.add_argument(arg, type=Path)
    package(**vars(parser.parse_args()))
