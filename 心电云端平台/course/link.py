"""Opt-in private IPv4 listener. Pairing material lives only for this run."""
import asyncio
import base64
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hmac
import importlib.util
from ipaddress import IPv4Address, ip_network
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import threading
import time

import uvicorn
from fastapi.responses import HTMLResponse

NETWORKS = tuple(map(ip_network, ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')))


def choose_host(explicit=None):
    addresses = [explicit] if explicit else sorted(set(socket.gethostbyname_ex(socket.gethostname())[2]))
    choices = [ip for ip in addresses if any(IPv4Address(ip) in n for n in NETWORKS)]
    if not choices:
        raise ValueError('没有找到局域网地址，请先连接同一个家庭网络或手机热点。')
    if len(choices) == 1:
        return choices[0]
    for i, ip in enumerate(choices, 1):
        print(i, ip)
    index = input('请选择与手机同网段的电脑地址编号，回车取消：').strip()
    if not index.isdigit() or not 1 <= int(index) <= len(choices):
        raise ValueError('已取消联测。')
    return choices[int(index)-1]


def qr_svg(text):
    try:
        import qrencoder
    except ImportError:
        path = Path(sys.base_prefix)/'Lib/site-packages/reportlab/graphics/barcode/qrencoder.py'
        spec = importlib.util.spec_from_file_location('qrencoder', path)
        qrencoder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(qrencoder)
    qr = qrencoder.QRCode(None, qrencoder.QRErrorCorrectLevel.M)
    qr.addData(text)
    qr.make()
    n = len(qr.modules)+8
    dots = ''.join(f'M{x+4} {y+4}h1v1h-1z' for y,row in enumerate(qr.modules)
                   for x,black in enumerate(row) if black)
    return f'<svg viewBox="0 0 {n} {n}" shape-rendering="crispEdges"><path d="{dots}"/></svg>'


class Pair:
    def __init__(self, host, port, folder):
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization as ser
        from cryptography.hazmat.primitives.asymmetric import ec
        self.host, self.port = host, port
        self.token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        key = ec.generate_private_key(ec.SECP256R1())
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,host)])
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now-timedelta(minutes=10)).not_valid_after(now+timedelta(hours=24))
                .add_extension(x509.SubjectAlternativeName([x509.IPAddress(IPv4Address(host))]),False)
                .add_extension(x509.BasicConstraints(ca=False,path_length=None),True)
                .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),False)
                .sign(key, hashes.SHA256()))
        self.certfile = Path(folder)/'session.crt'
        self.keyfile = Path(folder)/'session.key'
        self.certfile.write_bytes(cert.public_bytes(ser.Encoding.PEM))
        self.keyfile.write_bytes(key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.NoEncryption()))
        self.fingerprint = cert.fingerprint(hashes.SHA256()).hex()[:12].upper()
        encoded = base64.urlsafe_b64encode(cert.public_bytes(ser.Encoding.DER)).decode()
        self.code = f'ECG1|{host}:{port}|{self.token}|{encoded}'

    def allows(self, request):
        return (request.scope['scheme']=='https'
                and request.headers.get('host')==f'{self.host}:{self.port}'
                and (request.url.path.startswith('/api/') or request.url.path=='/health')
                and hmac.compare_digest(request.headers.get('x-ecg-pair','').encode(),self.token.encode()))

    def page(self):
        try:
            svg = qr_svg(self.code)
        except (ImportError, OSError):
            svg = '当前环境缺少二维码组件，请使用下方配对文本。'
        return HTMLResponse(f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>连接手机 · 心电健康助手</title><style>
body{{font:16px/1.65 system-ui;background:#edf5f5;color:#17354b;margin:5vh auto;max-width:920px}}
main{{display:grid;grid-template-columns:1.2fr 1fr;align-items:center;gap:24px;background:white;
padding:36px;border-radius:20px}}h1{{margin:8px 0}}b,a{{color:#006c64}}textarea{{width:100%}}
svg{{width:100%}}a{{display:inline-block;padding:10px 18px;color:white;background:#006c64;
border-radius:10px;text-decoration:none}}@media(max-width:700px){{main{{display:block}}}}
</style><main><section><b>心电健康助手　/　同网联测</b><h1>连接这台电脑</h1>
<p>手机和电脑连接同一可信网络。用手机本地扫码工具扫描右侧二维码，复制全部文字。在配套安卓应用点「连电脑」，粘贴后核对地址和指纹。</p>
<p>电脑地址　<b>{self.host}:{self.port}</b><br>证书指纹　<b>{self.fingerprint}</b></p>
<p>两端登录同一个工作台账号。联测数据保留在这台电脑。请勿分享配对码或投屏此页，结束后在命令窗口按 Ctrl+C。</p>
<a href="/" rel="noreferrer">进入电脑工作台</a></section><section>{svg}
<details><summary>无法扫码时复制配对文本</summary><textarea readonly rows="5">{self.code}</textarea></details>
</section></main></html>""",headers={'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
                                    'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY'})


@contextmanager
def listener(app, host):
    with socket.socket() as sock, tempfile.TemporaryDirectory(prefix='ecg-pair-') as folder:
        sock.bind((host,0))
        pair = Pair(host,sock.getsockname()[1],folder)
        app.state.pair = pair
        server = uvicorn.Server(uvicorn.Config(app,access_log=False,log_level='warning',proxy_headers=False,
                    lifespan='off',ssl_certfile=str(pair.certfile),ssl_keyfile=str(pair.keyfile)))
        def serve():
            # Use a selector for the short-lived TLS connections on Windows.
            with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
                runner.run(server.serve(sockets=[sock]))
        thread = threading.Thread(target=serve,daemon=True)
        try:
            thread.start()
            while not server.started:
                if not thread.is_alive():
                    raise RuntimeError('无法启动手机联测')
                time.sleep(.05)
            pair.keyfile.unlink()
            yield pair
        finally:
            app.state.pair = None
            server.should_exit = True
            thread.join()
