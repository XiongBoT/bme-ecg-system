"""Run with python -m course from the cloud project."""
import os
os.environ['OPENBLAS_NUM_THREADS'] = '1'
os.environ['OMP_NUM_THREADS'] = '1'
import argparse
import sys
from contextlib import nullcontext
import socket
import threading
import webbrowser

import uvicorn
from pathlib import Path


def workbench(folder, host=None):
    from server import create_app
    from .platform import add_studio
    app = create_app(data_dir=folder, auth_enabled=True, cookie_secure=False, studio=add_studio, link_host=host)
    app.state.drafts_dir = Path(folder) / 'private-drafts'
    return app


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--managed', action='store_true', help=argparse.SUPPRESS)
    p.add_argument('--no-browser', action='store_true')
    p.add_argument('--port', type=int, default=0)
    p.add_argument('--check', action='store_true')
    p.add_argument('--offline', action='store_true',help='独立备用回放，不访问平台账号')
    p.add_argument('--heartlife', action='store_true', help='同时启动本机心伴与工作台')
    p.add_argument('--share', action='store_true',help='在选定的局域网接口上临时启用手机联测')
    p.add_argument('--address',help='联测使用的电脑局域网 IPv4 地址')
    args = p.parse_args()
    if args.heartlife and (args.check or args.offline):
        p.error('心伴需要正常工作台模式')
    from .companion import companion
    host = None
    if args.share:
        if args.offline or args.check:
            p.error('请在正常工作台模式下联测')
        from .link import choose_host, listener
        host = choose_host(args.address)
    if args.check:
        from .analysis import inputs, process, report, source_path, benchmarks
        kind = 'real' if source_path() else 'sim'
        info = report(process(kind,*inputs(kind)), 1800)
        if not args.offline:
            from tempfile import TemporaryDirectory
            with TemporaryDirectory() as folder:
                app = workbench(folder)
                for url in ('/api/auth/register', '/api/studio/options', '/api/sessions'):
                    if url not in app.openapi()['paths']:
                        raise RuntimeError(f'工作台路由缺失 {url}')
                print('原平台账号、记录与回放路由已加载')
        print('自检完成',kind,'· R 峰',len(info['peaks']),'· 已分类',info['matched'],
              '· QRS 评测记录',benchmarks()['qrsN'])
        return
    if args.offline:
        from .app import create_app
        app = create_app()
    else:
        from . import insights
        insights.local_settings = os.name == "nt"
        # Separate the local presentation database from any live deployment.
        data = Path(os.environ.get('LOCALAPPDATA') or Path.home()) / 'ECG-Workbench-1226'
        app = workbench(data,host)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', args.port))
        sock.listen()
        with (companion(app, sock.getsockname()[1]) if args.heartlife else nullcontext()), \
             (listener(app,host) if host else nullcontext()):
            serve(app, sock, args, host)


def serve(app, sock, args, host):
    url = f'http://127.0.0.1:{sock.getsockname()[1]}/'
    if host:
        url += 'pair'
    print(f'心电健康助手  ·  本机服务  {url}\n请保留此窗口，按 Ctrl+C 结束服务。', flush=True)
    if not args.no_browser and not args.managed:
        threading.Timer(0.8, webbrowser.open, (url,)).start()
    server = uvicorn.Server(uvicorn.Config(app, access_log=False, log_level='warning', proxy_headers=False))
    if args.managed:
        def supervise():
            # Only the process that launched this instance owns this pipe.
            while not server.started and not server.should_exit:
                threading.Event().wait(0.1)
            print('READY '+url,flush=True)
            try:
                sys.stdin.readline()
            finally:
                server.should_exit = True
        threading.Thread(target=supervise, daemon=True).start()
    server.run(sockets=[sock])


if __name__ == '__main__':
    main()
