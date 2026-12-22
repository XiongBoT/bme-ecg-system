"""Start a separate local HeartLife service using a private parent/child pipe."""
from contextlib import contextmanager
import http.client
import hashlib
import json
import re
from http.cookies import SimpleCookie
from fastapi import Request, Response, HTTPException
from fastapi.responses import FileResponse
import os
from pathlib import Path
import secrets
import subprocess
import sys


def install_phone_routes(app, port):
    """Separate the paired and local cookie jars. Never forward ECG credentials."""
    app.state.paired_life_port = port

    @app.api_route('/api/life-ui/{path:path}', methods=['GET','POST','PUT','PATCH','DELETE'], include_in_schema=False)
    @app.api_route('/api/v1/{path:path}', methods=['GET','POST','PUT','PATCH','DELETE'], include_in_schema=False)
    async def heartlife_phone(path: str, request: Request):
        from starlette.concurrency import run_in_threadpool
        pair = getattr(app.state, 'pair', None)
        desktop = request.url.path.startswith('/api/life-ui/')
        if desktop:
            # The ordinary ECG guard authenticates this request and checks CSRF.
            if request.url.scheme != 'http' or not getattr(request.state, 'life_session', None):
                raise HTTPException(403)
        elif not pair or not pair.allows(request):
            raise HTTPException(403, '请从配对手机打开心伴')
        if not re.fullmatch(r'[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*', path):
            raise HTTPException(404)
        target = '/api/v1/' + path
        if request.url.query:
            target += '?' + request.url.query
        headers = {'Host': 'localhost:'+str(port), 'Content-Type':'application/json',
                   'X-CSRF-Token':request.headers.get('x-life-csrf' if desktop else 'x-csrf-token','')}
        cookie = 'hl_session'
        prefix = '/api/v1/'
        if desktop:
            cookie = 'hl_local_' + hashlib.sha256(request.state.life_session.encode()).hexdigest()[:24]
            prefix = '/api/life-ui/'
            if path.startswith('auth/') and path not in ('auth/workbench', 'auth/logout'):
                raise HTTPException(403)
        session = request.cookies.get(cookie,'')
        if re.fullmatch('[A-Za-z0-9_-]{16,160}', session):
            headers['Cookie'] = 'hl_session='+session
        body = await request.body()
        def forward():
            conn = http.client.HTTPConnection('127.0.0.1', port, timeout=15)
            try:
                conn.request(request.method, target, body, headers)
                upstream = conn.getresponse()
                raw = upstream.read(4*1024*1024+1)
                if len(raw)>4*1024*1024 or (upstream.status!=204 and
                        not upstream.getheader('Content-Type','').startswith('application/json')):
                    raise HTTPException(502, '心伴响应无效')
                response = Response(content=raw, status_code=upstream.status, media_type='application/json')
                if path in ('auth/login','auth/workbench') and upstream.status==200:
                    for key,value in upstream.getheaders():
                        if key.lower()=='set-cookie':
                            token=SimpleCookie(value).get('hl_session')
                            if token:
                                response.set_cookie(cookie,token.value,httponly=True,secure=not desktop,
                                                    samesite='strict',path=prefix)
                if path=='auth/logout':
                    response.delete_cookie(cookie,path=prefix)
                return response
            except (OSError, http.client.HTTPException) as exc:
                raise HTTPException(503, '本机心伴暂时不可用') from exc
            finally:
                conn.close()
        return await run_in_threadpool(forward)


@contextmanager
def companion(app, port):
    root = Path(__file__).resolve().parents[2]/'heartlife'
    script = root/'backend'/'course_local.py'
    if not (root/'frontend'/'dist'/'index.html').is_file() or not script.is_file():
        raise RuntimeError('需要带心伴的联测包或已构建的心伴前端')
    python = sys.executable if (root/'lib').is_dir() else os.getenv('HEARTLIFE_PYTHON', sys.executable)
    secret = secrets.token_urlsafe(40)
    with subprocess.Popen([python, '-B', '-X', 'utf8', str(script)], cwd=script.parent,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf8') as child:
        try:
            child.stdin.write(json.dumps(dict(port=port, secret=secret))+'\n')
            child.stdin.flush()
            line = child.stdout.readline().strip()
            if not line.isdecimal() or not 1024 <= int(line) <= 65535:
                raise RuntimeError('心伴启动失败，请检查运行环境与本机数据目录')
            install_phone_routes(app, int(line))
            assets = root/'frontend'/'dist'/'assets'
            html = (assets.parent/'index.html').read_text(encoding='utf8')
            files = {Path(name).suffix: name for name in re.findall(
                r'(?:src|href)="/assets/(index-[A-Za-z0-9_-]+\.(?:css|js))"', html)}

            @app.get('/life-assets/{name}', include_in_schema=False)
            def lifestyle_asset(name: str):
                if name not in ('app.js', 'app.css') or Path(name).suffix not in files:
                    raise HTTPException(404)
                return FileResponse(assets/files[Path(name).suffix],
                                    media_type='text/css' if name.endswith('css') else 'application/javascript')

            bridge = app.state.heartlife
            bridge.url = 'http://localhost:'+line
            bridge.secret = secret
            bridge.enabled = True
            bridge.local_login = True
            print('心伴  ·  仅本机访问  '+bridge.url+'/ecg', flush=True)
            yield
        finally:
            child.stdin.close()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.terminate()
                child.wait()
