"""Workspace entrypoint; legacy main.py and its API stay unchanged."""
import os
from urllib.parse import urlparse, parse_qs
import main as legacy
from controlplane import Store, Problem
core = legacy.core
store = Store(core.DB)
class Application(legacy.Application):
    def route(self, method):
        url = urlparse(self.path)
        if method == 'GET' and url.path == '/':
            return self.reply(200, (core.BASE/'workspace.html').read_text(encoding='utf-8'), 'text/html; charset=utf-8')
        if method == 'GET' and url.path == '/workspace.css':
            css = (core.BASE/'app.html').read_text(encoding='utf-8').split('<style>',1)[1].split('</style>',1)[0]
            return self.reply(200, css, 'text/css; charset=utf-8')
        if not url.path.startswith('/api/cp/'):
            return super().route(method)
        user = self.principal()
        if not user:
            return self.reply(401, {'error':'Valid token required'})
        origin, host = self.headers.get('Origin'), self.headers.get('Host','')
        if method != 'GET' and origin and origin not in ('http://'+host,'https://'+host):
            return self.reply(403, {'error':'Cross-origin write forbidden'})
        q = parse_qs(url.query)
        app, env = q.get('app',['workspace'])[0], q.get('env',['production'])[0]
        parts = url.path[len('/api/cp/'):].strip('/').split('/')
        try:
            if parts == ['snapshot'] and method == 'GET':
                result = store.snapshot(user, app, env)
                result['accounts'] = legacy.OPERATORS if user['tenant']=='acme' and self.local_demo() else []
            elif len(parts)==1 and method=='POST':
                data = self.body()
                if parts[0] in ('authorize','simulate'):
                    result = store.evaluate(user,app,env,data,simulate=parts[0]=='simulate')
                elif parts[0]=='requests':
                    result = store.request(user,app,env,data)
                else:
                    result = store.save(user,app,env,parts[0],data)
            elif len(parts)==2 and method=='PUT':
                result = store.save(user,app,env,parts[0],self.body(),parts[1])
            elif len(parts)==3 and parts[0]=='requests' and parts[2]=='review' and method=='POST':
                result = store.review(user,app,env,parts[1],self.body())
            else:
                return self.reply(404, {'error':'Unknown endpoint'})
            return self.reply(200,result)
        except Problem as error:
            return self.reply(error.status,{'error':error.message})
def run():
    host, port = os.getenv('HOST','127.0.0.1'), int(os.getenv('PORT','8000'))
    if core.DEMO and host not in ('127.0.0.1','localhost'):
        raise RuntimeError('Local identity mode must bind to loopback')
    if not core.TOKENS:
        raise RuntimeError('Configure AUTHLY_TOKENS')
    for user in core.TOKENS.values():
        if not all(isinstance(user.get(k),str) and user[k] for k in ('tenant','name','role')) or user['role'] not in ('admin','analyst','viewer'):
            raise RuntimeError('Invalid token principal')
    core.init()
    legacy.seed_demo()
    store.init()
    print(f'AUTHLY workspace: http://{host}:{port}',flush=True)
    core.ThreadingHTTPServer((host,port),Application).serve_forever()
if __name__=='__main__':
    run()
