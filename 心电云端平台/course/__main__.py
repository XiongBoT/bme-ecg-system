"""Run with python -m course from the cloud project."""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['OMP_NUM_THREADS'] = '1'
import argparse
import socket
import threading
import webbrowser

import uvicorn
from .app import create_app


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--no-browser', action='store_true')
    p.add_argument('--port', type=int, default=0)
    p.add_argument('--check', action='store_true')
    args = p.parse_args()
    if args.check:
        from .analysis import inputs, process, report, source_path, benchmarks
        kind = 'real' if source_path() else 'sim'
        info = report(process(kind,*inputs(kind)), 1800)
        print('自检完成',kind,'· R 峰',len(info['peaks']),'· 已分类',info['matched'],
              '· QRS 评测记录',benchmarks()['qrsN'])
        return
    app = create_app()
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', args.port))
        sock.listen()
        url = f'http://127.0.0.1:{sock.getsockname()[1]}/'
        print(f'心电健康助手  ·  课程演示  {url}\n请保留此窗口，按 Ctrl+C 结束服务。', flush=True)
        if not args.no_browser:
            threading.Timer(0.8, webbrowser.open, (url,)).start()
        uvicorn.Server(uvicorn.Config(app, access_log=False, log_level='warning')).run(sockets=[sock])


if __name__ == '__main__':
    main()
