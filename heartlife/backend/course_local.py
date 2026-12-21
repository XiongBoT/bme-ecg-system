"""Child process for the optional Windows classroom launcher. No LAN listener."""
import json
import os
from pathlib import Path
import socket
import sys
import threading


def main():
    root = Path(__file__).resolve().parent
    sys.path[:0] = [str(root), str(root.parent/'lib')]
    config = json.loads(sys.stdin.readline())
    ecg_port = int(config['port'])
    if not 1024 <= ecg_port <= 65535:
        raise ValueError('Invalid loopback port')
    folder = Path(os.environ.get('LOCALAPPDATA') or Path.home())/'HeartLife-1226'
    folder.mkdir(parents=True, exist_ok=True)
    db_url = 'sqlite:///' + (folder/'heartlife.db').as_posix()
    os.environ['DATABASE_URL'] = db_url
    import uvicorn
    from starlette.middleware.trustedhost import TrustedHostMiddleware
    from app.core.config import Settings
    from app.main import create_app
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        sock.listen()
        port = sock.getsockname()[1]
        # The two browser hosts differ so the applications never receive
        # each other's login cookies. The internal HTTP client uses 127.0.0.1.
        cfg = Settings(_env_file=None, app_env='course', app_host='127.0.0.1', app_port=port,
            frontend_origin=f'http://localhost:{port}', database_url=db_url,
            ecg_api_base_url=f'http://127.0.0.1:{ecg_port}', ecg_client_secret=config['secret'],
            cookie_secure=False, cookie_path='/', demo_mode=False, assistant_enabled=False)
        # Only this launcher derives a browser target from the validated loopback
        # origin. Normal deployments continue to require an external HTTPS URL.
        app = create_app(cfg.model_copy(update={'ecg_external_url': cfg.ecg_api_base_url}))
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=['localhost'])

        class Server(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets=sockets)
                if self.started:
                    print(port, flush=True)

        server = Server(uvicorn.Config(app, proxy_headers=False, access_log=False, log_level='warning'))
        def watch_parent():
            sys.stdin.read()
            server.should_exit = True
        threading.Thread(target=watch_parent, daemon=True).start()
        server.run(sockets=[sock])


if __name__ == '__main__':
    main()
