"""Run the classroom demo with a fresh local profile and the packaged interpreter."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent


def prepare(profile, root):
    # Use the existing HeartLife fixtures only in the new local demo directory.
    life = profile / 'HeartLife-1226'
    life.mkdir()
    sys.path[:0] = [str(root / 'heartlife' / part) for part in ('backend', 'lib')]
    from app.core.config import Settings
    from app.db.migrations_runner import run_migrations
    from app.seed import seed_demo_data

    uri = 'sqlite:///' + (life / 'heartlife.db').as_posix()
    run_migrations(uri)
    return seed_demo_data(Settings(_env_file=None, app_env='local', demo_mode=True, database_url=uri), classroom=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true', help='无界面验证，完成后自动退出')
    args = parser.parse_args()
    root = Path(sys.executable).resolve().parents[1]
    if not (root / 'heartlife' / 'backend' / 'course_local.py').is_file():
        raise SystemExit('请使用已解压的 Windows 心伴版 runtime/python.exe 启动。')
    portable = HERE == root / 'showcase'
    node = HERE / 'node.exe' if portable else shutil.which('node')
    if not node:
        raise SystemExit('请先安装 Node.js 和 Playwright。')
    if portable:
        output = Path(os.environ['LOCALAPPDATA']) / 'ECG-Showcase' / 'runs'
    else:
        output = HERE.parents[1] / 'work' / 'showcases'
    subprocess.run([node, '-e', "require('playwright-core')"], cwd=HERE, check=True)
    output.mkdir(parents=True, exist_ok=True)
    profile = Path(tempfile.mkdtemp(dir=output, prefix=time.strftime('%Y%m%d-%H%M%S-')))
    print('心电健康助手 · 本机工作台', flush=True)
    print('本次数据独立保存，关闭两个窗口后退出。', flush=True)
    stats = prepare(profile, root)
    print('心伴 · 百科 {articles} 篇 · 社区 {posts} 帖 · 挑战 {challenges} 项'.format(**stats), flush=True)
    env = {**os.environ, 'LOCALAPPDATA': str(profile), 'PYTHONUTF8': '1'}
    command = [sys.executable, '-B', '-X', 'utf8', '-m', 'course', '--heartlife', '--no-browser']
    with subprocess.Popen(command, cwd=root, env=env, stdout=subprocess.PIPE, encoding='utf8') as server:
        try:
            for line in server.stdout:
                url = re.search(r'http://127\.0\.0\.1:[0-9]+', line)
                if url:
                    break
            else:
                raise RuntimeError('工作台启动失败')
            print('正在生成模拟波形、生活日记和习惯打卡，请等待约一分钟。', flush=True)
            browser = [node, str(HERE / 'showcase.cjs'), url[0]]
            if args.verify:
                browser.append('--verify')
            subprocess.run(browser, cwd=HERE, check=True)
        finally:
            if server.poll() is None:
                server.terminate()


if __name__ == '__main__':
    main()
