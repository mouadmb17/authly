// AUTHLY ODRL engine service.
// Wraps the open-source ODRL Evaluator (https://github.com/odrl-force/ODRL-Evaluator).
// It does not take authorization decisions: it returns the ODRL Compliance Report
// produced by the evaluator, plus a structured summary of that same report.
'use strict';
const http = require('http');
const { ODRLEvaluator, ODRLEngineMultipleSteps, turtleStringToStore, prefixes } = require('odrl-evaluator');
const { write } = require('@jeswr/pretty-turtle');

const HOST = process.env.ODRL_ENGINE_HOST || '127.0.0.1';
const PORT = Number(process.env.ODRL_ENGINE_PORT || 8181);
const MAX_BODY = 2 * 1024 * 1024;
const VERSION = require('odrl-evaluator/package.json').version;
const CR = 'https://w3id.org/force/compliance-report#';
const RDF_TYPE = 'http://www.w3.org/1999/02/22-rdf-syntax-ns#type';
const evaluator = new ODRLEvaluator(new ODRLEngineMultipleSteps());

async function quads(text, label) {
  if (typeof text !== 'string' || !text.trim()) throw Object.assign(new Error(label + ' is required'), { status: 400 });
  try { return (await turtleStringToStore(text)).getQuads(null, null, null, null); }
  catch (e) { throw Object.assign(new Error(label + ' is not valid Turtle: ' + e.message), { status: 400 }); }
}

function term(t) { return t.termType === 'Literal' ? { value: t.value, datatype: t.datatype && t.datatype.value } : { iri: t.value }; }

// Structured view of the compliance report. Field names mirror the report vocabulary.
function summarise(report) {
  const nodes = new Map();
  const node = id => { if (!nodes.has(id)) nodes.set(id, { id, types: [], props: {} }); return nodes.get(id); };
  for (const q of report) {
    const n = node(q.subject.value);
    if (q.predicate.value === RDF_TYPE) n.types.push(q.object.value.replace(CR, ''));
    else {
      const key = q.predicate.value.replace(CR, '');
      (n.props[key] = n.props[key] || []).push(term(q.object));
    }
  }
  const one = (n, k) => (n.props[k] || [])[0];
  const premise = id => {
    const n = nodes.get(id); if (!n) return { id };
    const out = { id, type: n.types[0], satisfaction: (one(n, 'satisfactionState') || {}).iri?.replace(CR, '') };
    if (one(n, 'constraintLeftOperand')) out.leftOperandValue = one(n, 'constraintLeftOperand');
    if (one(n, 'constraintOperator')) out.operator = one(n, 'constraintOperator').iri;
    if (n.props.constraintRightOperand) out.rightOperand = n.props.constraintRightOperand;
    if (one(n, 'constraint')) out.constraint = one(n, 'constraint').iri;
    return out;
  };
  const rules = [];
  for (const n of nodes.values()) {
    const type = n.types.find(t => ['PermissionReport', 'ProhibitionReport', 'DutyReport', 'RuleReport'].includes(t));
    if (!type) continue;
    rules.push({
      report: n.id, type,
      rule: (one(n, 'rule') || {}).iri,
      activation: ((one(n, 'activationState') || {}).iri || '').replace(CR, '') || null,
      attempt: ((one(n, 'attemptState') || {}).iri || '').replace(CR, '') || null,
      premises: (n.props.premiseReport || []).map(p => premise(p.iri))
    });
  }
  const policies = [...nodes.values()].filter(n => n.types.includes('PolicyReport')).map(n => ({
    report: n.id, policy: (one(n, 'policy') || {}).iri, request: (one(n, 'policyRequest') || {}).iri, created: (one(n, 'created') || {}).value
  }));
  return { policies, rules };
}

function send(res, status, body) {
  const data = JSON.stringify(body);
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8', 'Content-Length': Buffer.byteLength(data) });
  res.end(data);
}

const server = http.createServer((req, res) => {
  if (req.method === 'GET' && req.url === '/health') return send(res, 200, { status: 'ok', engine: 'odrl-evaluator', version: VERSION, reasoner: 'ODRLEngineMultipleSteps (EYE-js)' });
  if (req.method !== 'POST' || req.url !== '/evaluate') return send(res, 404, { error: 'Not found' });
  let size = 0; const chunks = [];
  req.on('data', c => { size += c.length; if (size > MAX_BODY) { send(res, 413, { error: 'Body too large' }); req.destroy(); } else chunks.push(c); });
  req.on('end', async () => {
    if (res.writableEnded) return;
    const started = process.hrtime.bigint();
    try {
      let body; try { body = JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch { throw Object.assign(new Error('Body must be JSON'), { status: 400 }); }
      const [policy, request, sotw] = await Promise.all([quads(body.policy, 'policy'), quads(body.request, 'request'), quads(body.state_of_the_world, 'state_of_the_world')]);
      const report = await evaluator.evaluate(policy, request, sotw);
      const turtle = await write(report, { prefixes: { ...prefixes, cr: CR } });
      send(res, 200, { engine: 'odrl-evaluator', version: VERSION, duration_ms: Number(process.hrtime.bigint() - started) / 1e6, report_turtle: turtle, report: summarise(report) });
    } catch (e) {
      send(res, e.status || 500, { error: e.message || String(e) });
    }
  });
});
server.listen(PORT, HOST, () => console.log(`AUTHLY ODRL engine (odrl-evaluator ${VERSION}) on http://${HOST}:${PORT}`));
