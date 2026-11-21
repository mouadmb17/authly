"""AUTHLY local full-stack server. Python 3.10+, no dependencies."""
import csv, hashlib, hmac, io, json, os, secrets, sqlite3, uuid
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
BASE=Path(__file__).resolve().parent
DB=os.getenv('AUTHLY_DB',str(BASE/'authly.db'))
DEMO=os.getenv('AUTHLY_DEMO','1')=='1'
TOKENS=json.loads(os.getenv('AUTHLY_TOKENS','{}'))
DEMO_TOKEN=secrets.token_urlsafe(32)
if DEMO: TOKENS[DEMO_TOKEN]={'tenant':'acme','name':'Alex Morgan','role':'admin'}
MISSING=object()
OPS=['eq','neq','in','not_in','contains','gt','gte','lt','lte','exists']
def js(x): return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)
def now(): return datetime.now(timezone.utc).isoformat()
def db():
 c=sqlite3.connect(DB,timeout=15); c.row_factory=sqlite3.Row; return c

def validate(p):
 if not isinstance(p,dict): raise ValueError('Policy must be an object')
 if not isinstance(p.get('name'),str) or not 1<=len(p['name'].strip())<=120: raise ValueError('Name requires 1-120 characters')
 if p.get('effect') not in ['allow','deny'] or p.get('status') not in ['active','draft','disabled'] or p.get('match') not in ['all','any']: raise ValueError('Invalid effect, status or match')
 cs=p.get('conditions')
 if not isinstance(cs,list) or not 1<=len(cs)<=40: raise ValueError('Provide 1-40 conditions')
 for c in cs:
  if not isinstance(c,dict): raise ValueError('Condition must be an object')
  path=c.get('path',''); op=c.get('op')
  if not isinstance(path,str) or path.split('.')[0] not in ['subject','resource','action','environment'] or any(not s.replace('_','').isalnum() for s in path.split('.')): raise ValueError('Invalid attribute path')
  if op not in OPS or 'value' not in c: raise ValueError('Invalid condition')
  v=c['value']
  if op in ['in','not_in'] and not isinstance(v,list): raise ValueError('Membership requires an array')
  if op=='exists' and type(v)!=bool: raise ValueError('exists requires boolean')
  if op in ['gt','gte','lt','lte'] and type(v) not in [int,float]: raise ValueError('Numeric operator requires number')

def check(a,op,b):
 if op=='exists': return (a is not MISSING)==b
 if a is MISSING: return False
 same=lambda x,y: type(x)==type(y) and x==y
 if op=='eq': return same(a,b)
 if op=='neq': return not same(a,b)
 if op in ['in','not_in']:
  match=any(same(a,v) for v in b); return match if op=='in' else not match
 if op=='contains': return any(same(v,b) for v in a) if isinstance(a,list) else isinstance(a,str) and isinstance(b,str) and b in a
 if type(a) not in [int,float]: return False
 return {'gt':lambda:a>b,'gte':lambda:a>=b,'lt':lambda:a<b,'lte':lambda:a<=b}[op]()

def evaluate(policies,ctx):
 import time
 start=time.perf_counter(); trace=[]
 for p in policies:
  if p['status']!='active': continue
  checks=[]
  for c in p['conditions']:
   a=ctx
   for key in c['path'].split('.'): a=a.get(key,MISSING) if isinstance(a,dict) else MISSING
   checks.append({**c,'actual':None if a is MISSING else a,'missing':a is MISSING,'passed':check(a,c['op'],c['value'])})
  matched=(all if p['match']=='all' else any)(v['passed'] for v in checks)
  trace.append({'id':p['id'],'name':p['name'],'version':p['version'],'effect':p['effect'],'matched':matched,'conditions':checks})
 deny=any(t['matched'] and t['effect']=='deny' for t in trace)
 allow=any(t['matched'] and t['effect']=='allow' for t in trace)
 return {'decision':'allow' if allow and not deny else 'deny','reason':'Explicit deny overrides allow' if deny else 'Allow policy matched' if allow else 'No matching allow; default deny','duration_ms':round((time.perf_counter()-start)*1000,3),'trace':trace}

def audit(c,u,kind,data):
 prev=c.execute('SELECT hash FROM audit WHERE tenant=? ORDER BY seq DESC LIMIT 1',(u['tenant'],)).fetchone()
 prev=prev[0] if prev else '0'*64
 event={'id':str(uuid.uuid4()),'tenant':u['tenant'],'actor':u['name'],'kind':kind,'timestamp':now(),'data':data}
 digest=hashlib.sha256((prev+js(event)).encode()).hexdigest()
 c.execute('INSERT INTO audit(tenant,event,prev,hash) VALUES(?,?,?,?)',(u['tenant'],js(event),prev,digest)); return event['id']

def library(c,t): return [json.loads(r[0]) for r in c.execute('SELECT document FROM policies WHERE tenant=? ORDER BY id',(t,))]
def init():
 with db() as c:
  c.executescript("""PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS policies(id TEXT PRIMARY KEY,tenant TEXT NOT NULL,document TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY,tenant TEXT NOT NULL,event TEXT NOT NULL,prev TEXT NOT NULL,hash TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS audit_tenant ON audit(tenant,seq);
CREATE TRIGGER IF NOT EXISTS audit_no_update BEFORE UPDATE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS audit_no_delete BEFORE DELETE ON audit BEGIN SELECT RAISE(ABORT,'append only'); END;""")
  if DEMO and not c.execute("SELECT 1 FROM audit WHERE tenant='acme'").fetchone():
   for name,effect,conditions in [('Engineering read access','allow',[{'path':'subject.department','op':'eq','value':'engineering'},{'path':'action','op':'in','value':['read','list']},{'path':'environment.device_trusted','op':'eq','value':True}]),('Protect restricted data','deny',[{'path':'resource.classification','op':'eq','value':'restricted'}])]:
    p={'id':str(uuid.uuid4()),'name':name,'effect':effect,'status':'active','match':'all','conditions':conditions,'version':1}
    c.execute('INSERT INTO policies VALUES(?,?,?)',(p['id'],'acme',js(p)))
    audit(c,{'tenant':'acme','name':'Demo seed'},'policy.created',{'policy':p,'seed':True})

class API(BaseHTTPRequestHandler):
 def reply(self,status,data,mime='application/json'):
  b=(js(data) if mime=='application/json' else data).encode()
  self.send_response(status)
  for k,v in {'Content-Type':mime,'Content-Length':str(len(b)),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','X-Frame-Options':'DENY','Referrer-Policy':'no-referrer'}.items(): self.send_header(k,v)
  self.end_headers();self.wfile.write(b)
 def body(self):
  n=int(self.headers.get('Content-Length','0'))
  if not 0<n<=131072 or self.headers.get('Content-Type','').split(';')[0]!='application/json': raise ValueError('Expected JSON, maximum 128 KiB')
  x=json.loads(self.rfile.read(n),parse_constant=lambda _:(_ for _ in ()).throw(ValueError('Nonfinite numbers rejected')))
  if not isinstance(x,dict): raise ValueError('Expected JSON object')
  return x
 def do_GET(self): self.handle_api('GET')
 def do_POST(self): self.handle_api('POST')
 def do_PUT(self): self.handle_api('PUT')
 def do_DELETE(self): self.handle_api('DELETE')
 def handle_api(self,method):
  try: self.route(method)
  except (ValueError,TypeError,KeyError) as e: self.reply(400,{'error':str(e)})
  except Exception:
   import traceback;traceback.print_exc();self.reply(500,{'error':'Internal server error'})
 def route(self,m):
  url=urlparse(self.path);path=url.path;q=parse_qs(url.query)
  if m == 'GET' and path == '/':
   html = (BASE / 'app.html').read_text(encoding='utf-8')     
   return self.reply(200, html, 'text/html; charset=utf-8')
  if m=='GET' and path=='/api/health': return self.reply(200,{'status':'ok'})
  if m=='GET' and path=='/api/demo':
   if DEMO and self.headers.get('Host','').split(':')[0] in ['localhost','127.0.0.1'] and self.client_address[0]=='127.0.0.1': return self.reply(200,{'token':DEMO_TOKEN})
   return self.reply(404,{'error':'Unavailable'})
  auth=self.headers.get('Authorization','');token=auth[7:] if auth.startswith('Bearer ') else ''
  u=next((v for k,v in TOKENS.items() if hmac.compare_digest(k.encode(),token.encode())),None)
  if not u: return self.reply(401,{'error':'Valid token required'})
  if m!='GET':
   origin=self.headers.get('Origin');host=self.headers.get('Host','')
   if origin and origin not in ['http://'+host,'https://'+host]: return self.reply(403,{'error':'Cross-origin writes forbidden'})
  t=u['tenant'];role=u['role']
  with db() as c:
   if m!='GET': c.execute('BEGIN IMMEDIATE')
   if path=='/api/me' and m=='GET': return self.reply(200,{**u,'demo':DEMO})
   if path=='/api/policies' and m=='GET': return self.reply(200,library(c,t))
   if path.startswith('/api/policies') and m in ['POST','PUT','DELETE']:
    if role!='admin': return self.reply(403,{'error':'Admin required'})
    data=self.body();pid=path.rsplit('/',1)[-1];old=None
    if m!='POST':
     row=c.execute('SELECT document FROM policies WHERE tenant=? AND id=?',(t,pid)).fetchone()
     if not row:return self.reply(404,{'error':'Not found'})
     old=json.loads(row[0])
     if data.get('version')!=old['version']:return self.reply(409,{'error':'Version conflict; refresh policy'})
    if m=='DELETE':
     c.execute('DELETE FROM policies WHERE tenant=? AND id=?',(t,pid));audit(c,u,'policy.deleted',{'before':old});c.commit();return self.reply(200,{'deleted':pid})
    validate(data)
    p={k:data[k] for k in ['name','effect','status','match','conditions']};p.update(id=pid if old else str(uuid.uuid4()),version=old['version']+1 if old else 1)
    c.execute('INSERT OR REPLACE INTO policies VALUES(?,?,?)',(p['id'],t,js(p)))
    audit(c,u,'policy.updated' if old else 'policy.created',{'before':old,'policy':p});c.commit();return self.reply(200,p)
   if path=='/api/decide' and m=='POST':
    if role not in ['admin','analyst']:return self.reply(403,{'error':'Analyst or admin required'})
    ctx=self.body().get('context')
    if not isinstance(ctx,dict) or not all(isinstance(ctx.get(k),dict) for k in ['subject','resource','environment']) or not isinstance(ctx.get('action'),str) or not ctx['action']:raise ValueError('Context needs subject, resource, environment objects and action string')
    result=evaluate(library(c,t),ctx);eid=audit(c,u,'decision.evaluated',{'context':ctx,'result':result});c.commit();return self.reply(200,{**result,'event_id':eid})
   if path=='/api/audit/verify' and m=='GET':
    prev='0'*64;count=0
    for r in c.execute('SELECT * FROM audit WHERE tenant=? ORDER BY seq',(t,)):
     digest=hashlib.sha256((prev+r['event']).encode()).hexdigest()
     if r['prev']!=prev or digest!=r['hash']:return self.reply(200,{'valid':False,'checked':count})
     prev=digest;count+=1
    return self.reply(200,{'valid':True,'checked':count,'head':prev})
   if path in ['/api/audit','/api/stats','/api/audit/export']:
    if (path=='/api/audit/export' and m!='POST') or (path!='/api/audit/export' and m!='GET'):return self.reply(405,{'error':'Method not allowed'})
    events=[{**json.loads(r['event']),'hash':r['hash'],'prev_hash':r['prev']} for r in c.execute('SELECT * FROM audit WHERE tenant=? ORDER BY seq DESC',(t,))]
    if path=='/api/stats':
     ds=[e['data']['result'] for e in events if e['kind']=='decision.evaluated'];ps=library(c,t)
     return self.reply(200,{'active':sum(p['status']=='active' for p in ps),'policies':len(ps),'decisions':len(ds),'allowed':sum(d['decision']=='allow' for d in ds),'denied':sum(d['decision']=='deny' for d in ds),'events':len(events)})
    search=q.get('q',[''])[0].lower();kind=q.get('kind',[''])[0];decision=q.get('decision',[''])[0]
    events=[e for e in events if search in js(e).lower() and (not kind or e['kind']==kind) and (not decision or e['data'].get('result',{}).get('decision')==decision)]
    if path.endswith('export'):
     if role not in ['admin','analyst']:return self.reply(403,{'error':'Analyst or admin required'})
     self.body();out=io.StringIO();w=csv.writer(out);w.writerow(['id','timestamp','actor','event','data','hash'])
     for e in events:
      cells=[e['id'],e['timestamp'],e['actor'],e['kind'],js(e['data']),e['hash']]
      w.writerow(["'"+str(v) if str(v).startswith(('=','+','-','@','\t','\r','\n')) else v for v in cells])
     audit(c,u,'audit.exported',{'rows':len(events),'filters':{'q':search,'kind':kind,'decision':decision}});c.commit();return self.reply(200,out.getvalue(),'text/csv; charset=utf-8')
    offset=max(0,int(q.get('offset',['0'])[0]));limit=min(100,max(1,int(q.get('limit',['20'])[0])))
    return self.reply(200,{'items':events[offset:offset+limit],'total':len(events)})
  self.reply(404,{'error':'Not found'})

if __name__=='__main__':
 host=os.getenv('HOST','127.0.0.1');port=int(os.getenv('PORT','8000'))
 if DEMO and host not in ['127.0.0.1','localhost']:raise RuntimeError('Demo must bind to loopback')
 if not TOKENS:raise RuntimeError('Configure AUTHLY_TOKENS')
 for principal in TOKENS.values():
  if not all(isinstance(principal.get(k),str) and principal[k] for k in ['tenant','name','role']) or principal['role'] not in ['admin','analyst','viewer']:raise RuntimeError('Invalid token principal')
 init();print(f'AUTHLY: http://{host}:{port}',flush=True);ThreadingHTTPServer((host,port),API).serve_forever()
