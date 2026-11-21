"""Extended AUTHLY entrypoint: existing API plus isolated local demo features."""
import hmac
import json
import os
import secrets
import uuid
from urllib.parse import urlparse
import server as core
from demo_data import OPERATORS, SUBJECTS, SCENARIOS, EXTRA_POLICIES

SESSIONS = {}
if core.DEMO:
    core.TOKENS[core.DEMO_TOKEN] = {"tenant": "acme", **{k: OPERATORS[0][k] for k in ("name", "role")}}
    for operator in OPERATORS:
        token = core.DEMO_TOKEN if operator["role"] == "admin" else secrets.token_urlsafe(32)
        principal = {"tenant": "acme", "name": operator["name"], "role": operator["role"]}
        core.TOKENS[token] = principal
        SESSIONS[operator["id"]] = {"token": token, "principal": principal}

def seed_demo():
    if not core.DEMO:
        return
    user = {"tenant": "acme", "name": "Demo seed", "role": "admin"}
    with core.db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS demo_subjects (tenant TEXT NOT NULL,id TEXT NOT NULL,document TEXT NOT NULL,PRIMARY KEY(tenant,id))")
        for subject in SUBJECTS:
            conn.execute("INSERT OR IGNORE INTO demo_subjects VALUES(?,?,?)", ("acme", subject["id"], core.js(subject)))
        seeded = any(json.loads(row[0])["kind"] == "demo.seeded" for row in conn.execute("SELECT event FROM audit WHERE tenant=?", ("acme",)))
        if seeded:
            return
        for template in EXTRA_POLICIES:
            policy = {**template, "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "authly-demo:" + template["name"])), "version": 1}
            core.validate(policy)
            conn.execute("INSERT OR IGNORE INTO policies VALUES(?,?,?)", (policy["id"], "acme", core.js(policy)))
            core.audit(conn, user, "policy.created", {"policy": policy, "seed": True})
        for scenario in SCENARIOS:
            result = core.evaluate(core.library(conn, "acme"), scenario["context"])
            core.audit(conn, user, "decision.evaluated", {"context": scenario["context"], "result": result, "seed": True, "scenario": scenario["name"]})
        core.audit(conn, user, "demo.seeded", {"seed": True, "subjects": len(SUBJECTS), "scenarios": len(SCENARIOS)})

class Application(core.API):
    def local_demo(self):
        host = self.headers.get("Host", "").split(":")[0]
        origin = self.headers.get("Origin")
        return (core.DEMO and self.client_address[0] in ("127.0.0.1", "::1")
                and host in ("127.0.0.1", "localhost")
                and (not origin or origin in ("http://" + self.headers.get("Host", ""), "https://" + self.headers.get("Host", ""))))

    def principal(self):
        header = self.headers.get("Authorization", "")
        token = header[7:] if header.startswith("Bearer ") else ""
        return next((u for t, u in core.TOKENS.items() if hmac.compare_digest(t.encode(), token.encode())), None)

    def route(self, method):
        path = urlparse(self.path).path
        if path == "/" and method == "GET":
            html = (core.BASE / "app.html").read_text(encoding="utf-8")
            html = html.replace("</body>", '<script src="/demo.js"></script></body>')
            return self.reply(200, html, "text/html; charset=utf-8")
        if path == "/demo.js" and method == "GET":
            return self.reply(200, (core.BASE / "demo.js").read_text(encoding="utf-8"), "text/javascript; charset=utf-8")
        if path == "/api/demo-login" and method == "POST":
            if not self.local_demo():
                return self.reply(404, {"error": "Local demo login is disabled"})
            session = SESSIONS.get(self.body().get("id"))
            if not session:
                return self.reply(400, {"error": "Unknown demo operator"})
            with core.db() as conn:
                conn.execute("BEGIN IMMEDIATE")
                core.audit(conn, session["principal"], "demo.session.selected", {"seed": False, "local_demo": True})
            return self.reply(200, {"token": session["token"]})
        if path == "/api/demo-data" and method == "GET":
            user = self.principal()
            if not user:
                return self.reply(401, {"error": "Valid token required"})
            if not core.DEMO or user["tenant"] != "acme":
                return self.reply(404, {"error": "Demo directory unavailable for this workspace"})
            with core.db() as conn:
                subjects = [json.loads(row[0]) for row in conn.execute("SELECT document FROM demo_subjects WHERE tenant=? ORDER BY id", (user["tenant"],))]
            return self.reply(200, {"subjects": subjects, "operators": OPERATORS, "scenarios": SCENARIOS, "local_login": self.local_demo()})
        return super().route(method)

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    if core.DEMO and host not in ("127.0.0.1", "localhost"):
        raise RuntimeError("Demo mode must bind to loopback")
    if not core.TOKENS:
        raise RuntimeError("Configure AUTHLY_TOKENS")
    for principal in core.TOKENS.values():
        if not all(isinstance(principal.get(k), str) and principal[k] for k in ("tenant", "name", "role")) or principal["role"] not in ("admin", "analyst", "viewer"):
            raise RuntimeError("Invalid token principal")
    core.init()
    seed_demo()
    print(f"AUTHLY extended app: http://{host}:{port}", flush=True)
    core.ThreadingHTTPServer((host, port), Application).serve_forever()
