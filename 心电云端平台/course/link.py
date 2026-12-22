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
        self.last_seen = None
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

    def touch(self):
        self.last_seen = time.monotonic()

    def status(self):
        seen = self.last_seen
        if seen is None:
            return 'waiting'
        return 'online' if time.monotonic()-seen < 30 else 'idle'

    def page(self):
        nonce = secrets.token_urlsafe(18)
        try:
            svg = qr_svg(self.code)
        except (ImportError, OSError):
            svg = '当前环境缺少二维码组件，请使用下方配对文本。'
        return HTMLResponse(f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>连接手机 · 心电健康助手</title><style>
*{{box-sizing:border-box}}body{{font:16px/1.65 system-ui,"Microsoft YaHei",sans-serif;background:#edf5f5;
color:#17354b;margin:0 auto;max-width:1000px;padding:clamp(12px,4vw,40px)}}
main{{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr);align-items:center;gap:24px;
background:white;padding:clamp(18px,3vw,36px);border-radius:20px;border:1px solid #d4e5e2}}
h1{{font-size:clamp(24px,3vw,32px);margin:6px 0}}b,summary{{color:#006c64}}
ol{{padding-left:1.5em}}li+li{{margin-top:8px}}
.address{{background:#eef8f6;padding:12px 16px;border-radius:12px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}}
textarea{{width:100%;resize:vertical}}summary{{padding:10px 0;cursor:pointer}}svg{{display:block;width:100%;max-width:420px;margin:auto}}
a{{display:inline-block;padding:10px 18px;color:white;background:#006c64;border-radius:10px;text-decoration:none}}
.note{{font-size:14px;color:#405958}}@media(max-width:700px){{main{{grid-template-columns:minmax(0,1fr);gap:14px}}}}
button{{font:inherit;color:#006c64;background:#eef8f6;padding:8px 14px;border:1px solid #c2dcd6;border-radius:10px;cursor:pointer}}
#light{{display:inline-block;background:#fff4d7;color:#765000;border-radius:12px;padding:4px 12px;font-size:14px}}
#light[data-state=online]{{background:#def7ec;color:#056545}}
#controls{{text-align:center}}#mask{{padding:60px 12px;background:#f3f9f7;border-radius:14px}}
</style><main><section><b>心电健康助手 · 手机联测</b><h1>连接这台电脑</h1>
<span id="light" role="status">等待手机连接</span>
<ol><li>手机与电脑连接同一可信 Wi-Fi 或热点。</li>
<li>打开「心电助手联测」，点「扫码连接电脑」，对准右侧二维码。</li>
<li>核对地址和指纹，点「一致，连接」。两端用相同的工作台账号登录。</li></ol>
<p class="address">电脑地址　<b>{self.host}:{self.port}</b><br>证书指纹　<b>{self.fingerprint}</b></p>
<a href="/" rel="noreferrer">进入电脑工作台</a>
<p class="note">连接后自动隐藏二维码。请勿投屏配对码，保持命令窗口开启。重启服务后需重新扫码。</p>
<details><summary>手机连接不上？</summary>检查电脑是否选择了正确的网络地址。访客 Wi-Fi 可能隔离设备，可换用同一可信热点并重启联测。检查手机系统时间与本地网络权限。</details>
</section><section aria-label="扫码配对"><div id="secret">{svg}
<details id="manual"><summary>无法扫码时使用配对文本</summary>用手机本地扫码工具复制完整内容，选择「手动配对 → 从剪贴板粘贴并核对」。<textarea readonly rows="4" aria-label="配对文本">{self.code}</textarea></details></div>
<p id="mask" hidden>配对码已隐藏。需要再次连接时，可重新显示。</p>
<p id="controls"><button id="toggle" type="button">隐藏配对码</button></p></section></main>
<script nonce="{nonce}">
const by=id=>document.getElementById(id);
let previous='';
function hide(hidden){{
  by('secret').hidden=hidden;
  by('mask').hidden=!hidden;
  by('manual').open=false;
  by('toggle').textContent=hidden?'显示配对码':'隐藏配对码';
}}
by('toggle').onclick=()=>hide(!by('secret').hidden);
async function update(){{
  try{{
    const resp=await fetch('/pair/status',{{cache:'no-store',signal:AbortSignal.timeout(4000)}});
    if(!resp.ok)throw Error();
    const {{state}}=await resp.json();
    by('light').textContent=state==='online'?'手机已连接 · 近 30 秒有通信':state==='idle'?'暂未收到手机信号，请打开联测应用':'等待手机连接';
    by('light').dataset.state=state;
    if(state==='online'&&previous!=='online')hide(true);
    previous=state;
  }}catch{{
    by('light').textContent='无法访问本机服务，请检查命令窗口';
    by('light').dataset.state='error';
  }}finally{{setTimeout(update,2500)}}
}}
update();
</script></html>""",headers={'Content-Security-Policy':f"default-src 'none'; connect-src 'self'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; frame-ancestors 'none'",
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
