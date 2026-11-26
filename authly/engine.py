"""HTTP client for the ODRL engine service (odrl-engine/server.js).

There is no fallback: if the engine cannot be reached, EngineUnavailable is raised
and no decision is produced.
"""
import json
import os
import urllib.error
import urllib.request


class EngineUnavailable(Exception):
    pass


class EngineError(Exception):
    pass


class EngineClient:
    def __init__(self, url=None, timeout=None):
        self.url = (url or os.getenv('ODRL_ENGINE_URL', 'http://127.0.0.1:8181')).rstrip('/')
        self.timeout = float(timeout or os.getenv('ODRL_ENGINE_TIMEOUT', '30'))

    def _call(self, method, path, body=None):
        data = None if body is None else json.dumps(body).encode('utf-8')
        req = urllib.request.Request(self.url + path, data=data, method=method, headers={'Content-Type': 'application/json'})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as res:
                return json.loads(res.read().decode('utf-8'))
        except urllib.error.HTTPError as error:
            try:
                message = json.loads(error.read().decode('utf-8')).get('error')
            except Exception:
                message = str(error)
            raise EngineError(message or 'ODRL engine error')
        except (urllib.error.URLError, OSError, TimeoutError) as error:
            raise EngineUnavailable(f'ODRL engine not reachable at {self.url}: {error}')

    def health(self):
        return self._call('GET', '/health')

    def evaluate(self, policy, request, state):
        return self._call('POST', '/evaluate', {'policy': policy, 'request': request, 'state_of_the_world': state})
