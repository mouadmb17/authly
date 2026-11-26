"""AUTHLY HTTP server (Python standard library only)."""
import csv
import io
import json
import os
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .store import Store, Problem, EDITABLE

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / 'web'
STATIC = {'/': ('index.html', 'text/html'), '/app.js': ('app.js', 'text/javascript'), '/app.css': ('app.css', 'text/css')}
OPERATORS = [
    {'id': 'lucia', 'name': 'Lucía Vega', 'role': 'admin', 'title': 'Administradora de accesos'},
    {'id': 'diego', 'name': 'Diego Torres', 'role': 'analyst', 'title': 'Analista de seguridad'},
    {'id': 'nora', 'name': 'Nora Campos', 'role': 'viewer', 'title': 'Auditora interna'},
]
LOCAL_LOGIN = os.getenv('AUTHLY_LOCAL_LOGIN', '1') == '1'
MAX_BODY = 512 * 1024


def load_tokens():
    if LOCAL_LOGIN:
        return {secrets.token_urlsafe(24): op for op in OPERATORS}
    raw = json.loads(os.getenv('AUTHLY_TOKENS', '{}'))
    for user in raw.values():
        if user.get('role') not in ('admin', 'analyst', 'viewer') or not user.get('name'):
            raise RuntimeError('AUTHLY_TOKENS: cada token necesita name y role (admin, analyst o viewer)')
    return raw


TOKENS = load_tokens()
store = Store(os.getenv('AUTHLY_DB', str(ROOT / 'authly.db')))


class Handler(BaseHTTPRequestHandler):
    server_version = 'AUTHLY'

    def log_message(self, fmt, *args):
        if os.getenv('AUTHLY_ACCESS_LOG') == '1':
            super().log_message(fmt, *args)

    def reply(self, status, body, ctype='application/json; charset=utf-8', extra=None):
        data = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if 'json' in ctype else body).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Cache-Control', 'no-store')
        if ctype.startswith('text/html'):
            self.send_header('Content-Security-Policy', "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def body(self):
        if 'application/json' not in self.headers.get('Content-Type', ''):
            raise Problem(415, 'Se esperaba JSON')
        length = int(self.headers.get('Content-Length') or 0)
        if length > MAX_BODY:
            raise Problem(413, 'Petición demasiado grande')
        try:
            data = json.loads(self.rfile.read(length) or b'{}')
        except json.JSONDecodeError:
            raise Problem(400, 'JSON no válido')
        if not isinstance(data, dict):
            raise Problem(400, 'Se esperaba un objeto JSON')
        return data

    def user(self):
        auth = self.headers.get('Authorization', '')
        return TOKENS.get(auth[7:]) if auth.startswith('Bearer ') else None

    def loopback(self):
        return self.client_address[0] in ('127.0.0.1', '::1')

    def do_GET(self): self.route('GET')
    def do_POST(self): self.route('POST')
    def do_PUT(self): self.route('PUT')
    def do_DELETE(self): self.route('DELETE')

    def route(self, method):
        url = urlparse(self.path)
        try:
            if method == 'GET' and url.path in STATIC:
                name, ctype = STATIC[url.path]
                return self.reply(200, (WEB / name).read_text(encoding='utf-8'), ctype + '; charset=utf-8')
            if not url.path.startswith('/api/'):
                return self.reply(404, {'error': 'No encontrado'})
            parts = url.path[5:].strip('/').split('/')
            if parts == ['health']:
                try:
                    engine = {'status': 'ok', **store.engine.health()}
                except Exception as error:
                    engine = {'status': 'unavailable', 'error': str(error)}
                return self.reply(200, {'status': 'ok', 'engine': engine, 'engine_url': store.engine.url})
            if parts == ['session', 'accounts'] and method == 'GET':
                return self.reply(200, {'local_login': LOCAL_LOGIN and self.loopback(), 'accounts': OPERATORS if LOCAL_LOGIN and self.loopback() else []})
            if parts == ['session', 'switch'] and method == 'POST':
                if not (LOCAL_LOGIN and self.loopback()):
                    raise Problem(403, 'Cambio de cuenta no disponible')
                wanted = self.body().get('id')
                token = next((t for t, u in TOKENS.items() if u.get('id') == wanted), None)
                if not token:
                    raise Problem(404, 'Cuenta desconocida')
                return self.reply(200, {'token': token, 'user': TOKENS[token]})
            user = self.user()
            if not user:
                return self.reply(401, {'error': 'Sesión no válida'})
            origin = self.headers.get('Origin')
            if method != 'GET' and origin and origin not in ('http://' + self.headers.get('Host', ''), 'https://' + self.headers.get('Host', '')):
                raise Problem(403, 'Escritura desde otro origen bloqueada')
            env = parse_qs(url.query).get('env', ['production'])[0]
            if parts == ['me']:
                return self.reply(200, user)
            if parts == ['snapshot'] and method == 'GET':
                return self.reply(200, store.snapshot(user, env))
            if parts == ['evaluate'] and method == 'POST':
                return self.reply(200, store.evaluate(user, env, self.body()))
            if parts == ['tests', 'run'] and method == 'POST':
                ids = self.body().get('ids')
                return self.reply(200, store.run_tests(user, env, ids if isinstance(ids, list) else None))
            if parts == ['odrl', 'policy'] and method == 'GET':
                return self.reply(200, store.export(user, env))
            if parts == ['odrl', 'policy.ttl'] and method == 'GET':
                return self.reply(200, store.export(user, env)['policy_turtle'], 'text/turtle; charset=utf-8',
                                  {'Content-Disposition': f'attachment; filename="authly-{env}.ttl"'})
            if parts == ['odrl', 'lab'] and method == 'POST':
                return self.reply(200, store.lab(user, self.body()))
            if parts == ['activity.csv'] and method == 'GET':
                if user['role'] not in ('admin', 'analyst'):
                    raise Problem(403, 'Tu rol no permite exportar')
                rows = store.snapshot(user, env)['activity']
                out = io.StringIO()
                w = csv.writer(out)
                w.writerow(['fecha', 'actor', 'rol', 'evento', 'resultado', 'detalle'])
                for e in rows:
                    w.writerow([e['at'], e['actor'], e['actor_role'], e['kind'], e['outcome'], json.dumps(e['data'], ensure_ascii=False)[:2000]])
                return self.reply(200, '\ufeff' + out.getvalue(), 'text/csv; charset=utf-8',
                                  {'Content-Disposition': f'attachment; filename="authly-actividad-{env}.csv"'})
            if parts[0] == 'requests' and len(parts) == 1 and method == 'POST':
                return self.reply(200, store.request(user, env, self.body()))
            if parts[0] == 'requests' and len(parts) == 3 and parts[2] == 'review' and method == 'POST':
                return self.reply(200, store.review(user, env, parts[1], self.body()))
            if parts[0] in EDITABLE:
                if len(parts) == 1 and method == 'POST':
                    return self.reply(200, store.save(user, env, parts[0], self.body()))
                if len(parts) == 2 and method == 'PUT':
                    return self.reply(200, store.save(user, env, parts[0], self.body(), parts[1]))
                if len(parts) == 2 and method == 'DELETE':
                    return self.reply(200, store.remove(user, env, parts[0], parts[1]))
            return self.reply(404, {'error': 'Ruta desconocida'})
        except Problem as error:
            return self.reply(error.status, {'error': error.message})
        except Exception as error:  # pragma: no cover
            self.log_error('Unhandled error: %r', error)
            return self.reply(500, {'error': 'Error interno'})


def run():
    host, port = os.getenv('HOST', '127.0.0.1'), int(os.getenv('PORT', '8000'))
    if LOCAL_LOGIN and host not in ('127.0.0.1', 'localhost'):
        raise SystemExit('El cambio de cuenta local solo funciona en 127.0.0.1. Usa AUTHLY_LOCAL_LOGIN=0 y AUTHLY_TOKENS.')
    if not TOKENS:
        raise SystemExit('Configura AUTHLY_TOKENS o activa AUTHLY_LOCAL_LOGIN=1')
    store.init()
    try:
        info = store.engine.health()
        print(f"Motor ODRL conectado: {info.get('engine')} {info.get('version')} en {store.engine.url}")
    except Exception:
        print(f'AVISO: el motor ODRL no responde en {store.engine.url}. Arráncalo con: cd odrl-engine && npm start')
    print(f'AUTHLY: http://{host}:{port}', flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
