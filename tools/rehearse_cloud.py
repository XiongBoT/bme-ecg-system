"""Loopback HTTPS rehearsal of a locally built personal bundle. No deployed data."""
from contextlib import contextmanager
import asyncio
from pathlib import Path
import hashlib
import json
import os
import runpy
import secrets
import socket
import sys
import tempfile
import threading
import time
import zipfile

import uvicorn

ROOT = Path(__file__).resolve().parents[1]
HOST = '127.0.0.1'


def unpack(bundle, folder):
    digest = hashlib.sha256(bundle.read_bytes()).hexdigest()
    if bundle.with_name(bundle.name+'.sha256').read_text().split()[0] != digest:
        raise ValueError('Release checksum mismatch')
    with zipfile.ZipFile(bundle) as z:
        prefix = 'ecg-system/'
        manifest = z.read(prefix+'MANIFEST.sha256').decode().splitlines()
        if set(z.namelist()) != {prefix+line[66:] for line in manifest} | {prefix+'MANIFEST.sha256'}:
            raise ValueError('Unexpected archive contents')
        for line in manifest:
            path = line[66:]
            if not (folder/path).resolve().is_relative_to(folder) or hashlib.sha256(z.read(prefix+path)).hexdigest()!=line[:64]:
                raise ValueError('Invalid manifest entry')
        release = json.loads(z.read(prefix+'RELEASE.json'))
        if not release.get('personal_workspace') or release.get('public_excerpts') != 24:
            raise ValueError('Build the personal workspace with the complete catalog')
        z.extractall(folder.parent)
        print('Source', release['source_sha'], 'manifest verified', len(manifest), flush=True)


@contextmanager
def serve(app, sock, **config):
    server = uvicorn.Server(uvicorn.Config(app, proxy_headers=False, access_log=False,
                                          log_level='warning', **config))
    def run():
        # ADB can reset a forwarded connection abruptly during disconnect tests.
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as loop:
            loop.run(server.serve(sockets=[sock]))
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    try:
        for _ in range(300):
            if server.started:
                break
            if not thread.is_alive():
                raise RuntimeError('Listener failed')
            time.sleep(.1)
        else:
            raise TimeoutError('Listener timeout')
        yield
    finally:
        server.should_exit = True
        thread.join(15)


def main():
    bundle = ROOT/'dist/cloud/ecg-system-personal-linux.zip'
    work = ROOT/'work'
    work.mkdir(exist_ok=True)
    for key in list(os.environ):
        if key.startswith('ECG_') or key in ('DATABASE_URL','APP_ENV','DEMO_MODE'):
            del os.environ[key]
    with tempfile.TemporaryDirectory(dir=work, prefix='rehearsal-') as tmp, socket.socket() as internal, socket.socket() as web:
        folder = Path(tmp)
        tree = folder/'ecg-system'
        unpack(bundle, tree)
        web.bind((HOST,18443))
        internal.bind((HOST,0))
        for sock in (web,internal):
            sock.listen()
        tls = runpy.run_path(str(ROOT/'心电云端平台/course/link.py'))['Pair'](HOST,18443,folder)
        sys.path.insert(0,str(tree/'ecg-cloud'))
        os.environ.update(LOCALAPPDATA=tmp, ECG_DEPLOYMENT='cloud',ECG_AUTH_REQUIRED='1',
                          ECG_COOKIE_SECURE='1',ECG_SELF_REGISTER='0', ECG_PERSONAL_WORKSPACE='1',
                          ECG_DATA_DIR=str(folder/'ecg'), ECG_MODEL='cardioedge')
        from server import create_app
        from course.companion import companion
        from heartlife_bridge import MACHINE_ROUTES
        from starlette.responses import Response
        from starlette.staticfiles import StaticFiles
        accounts = {'trialone':secrets.token_hex(10), 'trialtwo':secrets.token_hex(10)}
        initial = create_app()
        initial.state.auth.create_user('operator',secrets.token_hex(24),True)
        for user, password in accounts.items():
            initial.state.auth.create_user(user,password,False)
        os.environ['ECG_PUBLIC_ACCESS']='1'
        app = create_app()
        app.mount('/heartlife/assets',StaticFiles(directory=tree/'heartlife/frontend/dist/assets'))
        async def callbacks(scope, receive, send):
            if (scope['method'],scope['path']) not in MACHINE_ROUTES:
                return await Response(status_code=404)(scope,receive,send)
            return await app(scope,receive,send)
        with companion(app, internal.getsockname()[1],cloud=True), serve(callbacks, internal, lifespan='off'), serve(
                app,web,ssl_certfile=str(tls.certfile),ssl_keyfile=str(tls.keyfile)):
            tls.keyfile.unlink()
            with (folder/'trial.json').open('x',encoding='ascii') as f:
                os.chmod(f.name,0o600)
                json.dump(accounts,f)
            print('https://127.0.0.1:18443', folder.name, flush=True)
            for _ in range(3600):
                if (folder/'stop').exists():
                    break
                time.sleep(.5)


if __name__=='__main__':
    main()
