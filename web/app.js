'use strict';
/* AUTHLY console. All decisions shown here come from the server, which calls the ODRL engine. */
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const state = { token: sessionStorage.getItem('authly_token') || '', me: null, env: sessionStorage.getItem('authly_env') || 'production',
  data: null, page: location.hash.slice(1) || 'overview', filters: {}, accounts: [], lastResult: null, engine: null, policy: null };

const L = {
  role: { admin: 'Administrador', analyst: 'Analista', viewer: 'Solo lectura' },
  cls: { public: 'Pública', internal: 'Interna', confidential: 'Confidencial', restricted: 'Restringida' },
  operand: { purpose: 'Finalidad', spatial: 'Ubicación', device: 'Dispositivo', payAmount: 'Importe', dateTime: 'Fecha y hora' },
  op: { eq: 'es', neq: 'no es', lt: 'menor que', lteq: 'como máximo', gt: 'mayor que', gteq: 'como mínimo', isAnyOf: 'es uno de', isNoneOf: 'no es ninguno de' },
  action: { read: 'Leer', modify: 'Modificar', delete: 'Eliminar', distribute: 'Distribuir', archive: 'Archivar', print: 'Imprimir', display: 'Mostrar', use: 'Usar', reproduce: 'Copiar', transfer: 'Transferir', play: 'Reproducir', execute: 'Ejecutar', derive: 'Derivar', annotate: 'Anotar', anonymize: 'Anonimizar', approve: 'Aprobar' },
  values: {
    purpose: { payment: 'Pago a proveedor', payroll: 'Gestión de nóminas', marketing: 'Marketing', litigation: 'Litigio', 'legal-review': 'Revisión legal', support: 'Soporte a clientes', development: 'Desarrollo', audit: 'Auditoría' },
    spatial: { eu: 'Unión Europea', us: 'Estados Unidos', apac: 'Asia-Pacífico', latam: 'Latinoamérica' },
    device: { managed: 'Equipo gestionado', unmanaged: 'Equipo no gestionado' }
  },
  reason: { PERMISSION_ACTIVE: 'Hay un permiso ODRL activo y ninguna prohibición activa.', PROHIBITION_ACTIVE: 'Una prohibición ODRL está activa; las prohibiciones prevalecen (odrl:conflict odrl:prohibit).', NO_ACTIVE_PERMISSION: 'Ningún permiso ODRL quedó activo para esta petición; se deniega por defecto.' },
  sat: { Satisfied: 'Cumplida', Unsatisfied: 'No cumplida' },
  premise: { TargetReport: 'Recurso', PartyReport: 'Persona', ActionReport: 'Acción', ConstraintReport: 'Restricción' },
  event: { 'access.evaluated': 'Evaluación de acceso', 'access.engine_error': 'Error del motor', 'tests.run': 'Ejecución de pruebas', 'tests.engine_error': 'Error del motor en pruebas', 'request.created': 'Solicitud creada', 'request.approved': 'Solicitud aprobada', 'request.rejected': 'Solicitud rechazada', 'workspace.seeded': 'Carga inicial' }
};
const KIND = { people: 'Persona', resources: 'Recurso', roles: 'Rol', grants: 'Asignación', rules: 'Regla', tests: 'Prueba' };
const eventLabel = k => L.event[k] || (KIND[k.split('.')[0]] || k.split('.')[0]) + ' ' + ({ created: 'creada', updated: 'modificada', deleted: 'eliminada' }[k.split('.')[1]] || k.split('.')[1]);
const valueLabel = (operand, v) => Array.isArray(v) ? v.map(x => valueLabel(operand, x)).join(', ') : operand === 'payAmount' ? money(v) : operand === 'dateTime' ? fmtDate(v) : (L.values[operand]?.[v] || v);
const money = v => v == null ? '—' : Number(v).toLocaleString('es-ES', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 });
const fmtDate = v => v ? new Date(v).toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short' }) : '—';
const fmtShort = v => v ? new Date(v).toLocaleString('es-ES', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' }) : '—';
const by = (list, id) => (list || []).find(x => x.id === id);
const can = { edit: () => state.me?.role === 'admin', run: () => ['admin', 'analyst'].includes(state.me?.role) };
const decisionBadge = d => d === 'allow' ? '<span class="badge green">Permitido</span>' : d === 'deny' ? '<span class="badge red">Denegado</span>' : '<span class="badge">—</span>';
const statusBadge = on => on ? '<span class="badge green">Activo</span>' : '<span class="badge">Inactivo</span>';

const NAV = [
  ['Visión general', [['overview', '◫', 'Resumen']]],
  ['Identidades y recursos', [['people', '◉', 'Personas'], ['resources', '▤', 'Recursos'], ['roles', '◈', 'Roles'], ['grants', '⇄', 'Asignaciones']]],
  ['Políticas ODRL', [['rules', '§', 'Reglas'], ['policy', '{ }', 'Política ODRL'], ['lab', '⚗', 'Laboratorio ODRL']]],
  ['Evaluación', [['check', '✓', 'Comprobar acceso'], ['tests', '▶', 'Pruebas'], ['requests', '✉', 'Solicitudes']]],
  ['Registro', [['activity', '≡', 'Actividad']]]
];
const TITLES = Object.fromEntries(NAV.flatMap(([, items]) => items.map(([k, , t]) => [k, t])));

// ---------------- API ----------------
async function api(path, opts = {}) {
  const sep = path.includes('?') ? '&' : '?';
  const res = await fetch('/api/' + path + sep + 'env=' + state.env, { method: opts.method || 'GET',
    headers: { Authorization: 'Bearer ' + state.token, ...(opts.body ? { 'Content-Type': 'application/json' } : {}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (res.status === 401) { state.token = ''; sessionStorage.removeItem('authly_token'); await signIn(); throw new Error('Sesión renovada, repite la acción'); }
  const type = res.headers.get('Content-Type') || '';
  const body = type.includes('json') ? await res.json() : await res.text();
  if (!res.ok) throw new Error(body.error || 'Error ' + res.status);
  return body;
}
function toast(msg, err) { const t = $('#toast'); t.textContent = msg; t.className = 'toast' + (err ? ' err' : ''); t.hidden = false; clearTimeout(t._h); t._h = setTimeout(() => t.hidden = true, 4200); }

async function signIn(id) {
  const info = await fetch('/api/session/accounts').then(r => r.json());
  state.accounts = info.accounts;
  if (!info.local_login) { renderTokenLogin(); throw new Error('login'); }
  const want = id || sessionStorage.getItem('authly_account') || 'lucia';
  const res = await fetch('/api/session/switch', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: want }) });
  const body = await res.json();
  if (!res.ok) throw new Error(body.error);
  state.token = body.token; state.me = body.user;
  sessionStorage.setItem('authly_token', body.token); sessionStorage.setItem('authly_account', want);
}
function renderTokenLogin() {
  $('#view').innerHTML = `<div class="card" style="max-width:420px;margin:60px auto"><h1>Iniciar sesión</h1><p class="sub">Introduce el token de acceso configurado por tu administrador.</p>
  <form class="form" id="token-form"><label class="field"><span>Token</span><input type="password" name="token" required autocomplete="off"></label><button class="btn primary">Entrar</button></form></div>`;
  $('#token-form').onsubmit = async e => { e.preventDefault(); state.token = new FormData(e.target).get('token'); sessionStorage.setItem('authly_token', state.token); boot(); };
}

// ---------------- shell ----------------
function renderNav() {
  const pending = (state.data?.requests || []).filter(r => r.status === 'pending').length;
  const failed = (state.data?.tests || []).filter(t => t.last_run && !t.last_run.passed).length;
  $('#nav').innerHTML = NAV.map(([group, items]) => `<div class="nav-group">${group}</div>` + items.map(([k, ico, t]) =>
    `<button class="nav-item ${state.page === k ? 'active' : ''}" data-nav="${k}"><span class="ico">${ico}</span>${t}${k === 'requests' && pending ? `<span class="count">${pending}</span>` : ''}${k === 'tests' && failed ? `<span class="count">${failed}</span>` : ''}</button>`).join('')).join('');
  $('#crumbs').innerHTML = `Northwind Technologies / ${state.env === 'production' ? 'Producción' : 'Preproducción'} / <b>${esc(TITLES[state.page] || '')}</b>`;
  const me = state.me;
  $('#account').innerHTML = me ? `<button class="account-btn" data-action="account-menu"><span class="avatar">${esc(me.name.split(' ').map(x => x[0]).join('').slice(0, 2))}</span><div><strong>${esc(me.name)}</strong><small>${L.role[me.role]}</small></div></button>` : '';
}
async function engineStatus() {
  try {
    const h = await fetch('/api/health').then(r => r.json());
    state.engine = h.engine;
    const ok = h.engine.status === 'ok';
    $('#engine-status').innerHTML = `<span class="dot ${ok ? 'ok' : 'bad'}"></span><span>${ok ? `Motor ODRL conectado<br><small>${esc(h.engine.engine)} ${esc(h.engine.version)}</small>` : 'Motor ODRL no disponible'}</span>`;
  } catch { $('#engine-status').innerHTML = '<span class="dot bad"></span><span>Servidor no disponible</span>'; }
}
async function load() { state.data = await api('snapshot'); }
async function refresh() { await load(); render(); }
function go(page) { state.page = page; location.hash = page; $('#sidebar').classList.remove('open'); render(); window.scrollTo(0, 0); }

function render() {
  renderNav();
  const view = $('#view');
  if (!state.data) { view.innerHTML = '<div class="loading">Cargando…</div>'; return; }
  const fn = PAGES[state.page] || PAGES.overview;
  try { view.innerHTML = fn(); after[state.page]?.(); } catch (e) { console.error(e); view.innerHTML = `<div class="error-box">No se pudo mostrar la página: ${esc(e.message)}</div>`; }
}
const head = (title, sub, actions = '') => `<div class="page-head"><div><h1>${title}</h1><p class="sub">${sub}</p></div><div class="toolbar" style="margin:0">${actions}</div></div>`;
const empty = (msg, action = '') => `<div class="empty">${msg}${action ? `<div style="margin-top:12px">${action}</div>` : ''}</div>`;

function table(id, columns, rows, opts = {}) {
  const f = state.filters[id] || (state.filters[id] = { q: '', status: '', page: 0 });
  let list = rows.filter(r => !f.q || JSON.stringify(opts.search ? opts.search(r) : r).toLowerCase().includes(f.q.toLowerCase()));
  if (opts.statusFilter) list = list.filter(r => !f.status || opts.statusFilter(r) === f.status);
  const size = opts.size || 15, pages = Math.max(1, Math.ceil(list.length / size)); f.page = Math.min(f.page, pages - 1);
  const slice = list.slice(f.page * size, f.page * size + size);
  const statuses = opts.statuses ? `<select data-filter-status="${id}"><option value="">Todos los estados</option>${opts.statuses.map(([v, t]) => `<option value="${v}" ${f.status === v ? 'selected' : ''}>${t}</option>`).join('')}</select>` : '';
  return `<div class="toolbar"><input type="search" placeholder="Buscar…" value="${esc(f.q)}" data-filter-q="${id}">${statuses}${opts.tools || ''}</div>
  <div class="table-wrap"><table><thead><tr>${columns.map(c => `<th>${c[0]}</th>`).join('')}</tr></thead><tbody>
  ${slice.length ? slice.map(r => `<tr class="${opts.open ? 'click' : ''}" ${opts.open ? `data-open="${opts.open}:${esc(r.id)}"` : ''}>${columns.map(c => `<td>${c[1](r)}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${columns.length}">${empty(rows.length ? 'Ningún resultado coincide con los filtros.' : (opts.empty || 'Todavía no hay registros.'))}</td></tr>`}
  </tbody></table></div>
  <div class="pager">${list.length} resultado${list.length === 1 ? '' : 's'} · página ${f.page + 1} de ${pages}<button class="btn sm" data-page="${id}:-1" ${f.page ? '' : 'disabled'}>Anterior</button><button class="btn sm" data-page="${id}:1" ${f.page < pages - 1 ? '' : 'disabled'}>Siguiente</button></div>`;
}

// ---------------- helpers ----------------
const ruleSentence = r => {
  const scope = `${r.action === '*' ? 'cualquier acción' : `<b>${esc(L.action[r.action] || r.action)}</b>`} sobre recursos ${r.resource_type === '*' ? 'de cualquier tipo' : `de tipo <b>${esc(r.resource_type)}</b>`}`;
  const cond = `${esc(L.operand[r.left_operand])} ${esc(L.op[r.operator])} <b>${esc(valueLabel(r.left_operand, r.value))}</b>`;
  return r.kind === 'prohibition' ? `<span class="sentence">Prohibir ${scope} cuando ${cond}.</span>` : `<span class="sentence">Permitir ${scope} solo si ${cond}.</span>`;
};
const decisionsFrom = acts => acts.filter(a => a.kind === 'access.evaluated');
function personAccess(pid) {
  const d = state.data; return d.grants.filter(g => g.person_id === pid).map(g => ({ g, role: by(d.roles, g.role_id), res: by(d.resources, g.resource_id) }));
}

// ---------------- pages ----------------
const PAGES = {
  overview() {
    const d = state.data, dec = decisionsFrom(d.activity);
    const allow = dec.filter(e => e.outcome === 'allow').length, deny = dec.filter(e => e.outcome === 'deny').length;
    const tests = d.tests.filter(t => t.last_run), passed = tests.filter(t => t.last_run.passed).length;
    const pending = d.requests.filter(r => r.status === 'pending');
    const perms = d.grants.filter(g => g.enabled).reduce((n, g) => n + (by(d.roles, g.role_id)?.actions.length || 0), 0);
    const soon = d.grants.filter(g => g.expires_at && new Date(g.expires_at) > new Date() && new Date(g.expires_at) - new Date() < 45 * 864e5);
    const days = [...Array(14)].map((_, i) => { const x = new Date(); x.setHours(0, 0, 0, 0); x.setDate(x.getDate() - 13 + i); return x; });
    const series = days.map(day => { const n = dec.filter(e => new Date(e.at).toDateString() === day.toDateString()); return { day, a: n.filter(e => e.outcome === 'allow').length, d: n.filter(e => e.outcome === 'deny').length }; });
    const max = Math.max(1, ...series.map(s => s.a + s.d));
    const kpi = (label, value, hint, page) => `<div class="card kpi ${page ? 'click' : ''}" ${page ? `data-nav="${page}" role="button"` : ''}><div class="label">${label}</div><div class="value">${value}</div><div class="hint">${hint}</div></div>`;
    return head('Resumen', 'Estado de las identidades, las políticas ODRL y las decisiones de acceso de Northwind Technologies.',
      can.run() ? '<button class="btn" data-nav="check">Comprobar acceso</button><button class="btn primary" data-action="run-all">Ejecutar pruebas</button>' : '') +
      `<div class="grid kpis">
        ${kpi('Personas activas', d.people.filter(p => p.enabled).length, `${d.people.length} en el directorio`, 'people')}
        ${kpi('Recursos protegidos', d.resources.filter(r => r.enabled).length, `${new Set(d.resources.map(r => r.resource_type)).size} tipos`, 'resources')}
        ${kpi('Permisos ODRL', perms, `${d.grants.filter(g => g.enabled).length} asignaciones activas`, 'policy')}
        ${kpi('Reglas activas', d.rules.filter(r => r.enabled).length, `${d.rules.filter(r => r.enabled && r.kind === 'prohibition').length} prohibiciones`, 'rules')}
        ${kpi('Solicitudes pendientes', pending.length, 'Requieren revisión humana', 'requests')}
        ${kpi('Pruebas superadas', tests.length ? `${passed}/${tests.length}` : '—', tests.length ? 'Última ejecución contra el motor' : 'Sin ejecutar todavía', 'tests')}
      </div>
      <div class="grid two" style="margin-top:14px">
        <div class="card"><div class="card-head"><h2>Decisiones de acceso · últimos 14 días</h2><div class="legend"><span><i style="background:var(--green)"></i>Permitidas ${allow}</span><span><i style="background:var(--red)"></i>Denegadas ${deny}</span></div></div>
          ${dec.length ? `<div class="bars">${series.map(s => `<div class="bar" title="${s.day.toLocaleDateString('es-ES')}: ${s.a} permitidas, ${s.d} denegadas"><i class="a" style="height:${s.a / max * 120}px"></i><i class="d" style="height:${s.d / max * 120}px"></i></div>`).join('')}</div>
          <div class="bar-labels">${series.map((s, i) => `<span>${i % 2 ? '' : s.day.getDate()}</span>`).join('')}</div>` : empty('Aún no hay evaluaciones. Ejecuta las pruebas o comprueba un acceso.')}
        </div>
        <div class="card"><div class="card-head"><h2>Pendiente de revisar</h2></div>
          ${pending.length || soon.length || tests.some(t => !t.last_run.passed) ? `<div class="feed">
            ${pending.map(r => `<div class="feed-item"><span class="badge amber">Solicitud</span><span>${esc(by(d.people, r.person_id)?.name)} pide <b>${esc(by(d.roles, r.role_id)?.name)}</b> en ${esc(by(d.resources, r.resource_id)?.name)}</span></div>`).join('')}
            ${soon.map(g => `<div class="feed-item"><span class="badge blue">Caduca</span><span>${esc(by(d.people, g.person_id)?.name)} · ${esc(by(d.resources, g.resource_id)?.name)} el ${fmtDate(g.expires_at)}</span></div>`).join('')}
            ${tests.filter(t => !t.last_run.passed).map(t => `<div class="feed-item"><span class="badge red">Prueba</span><span>${esc(t.name)}</span></div>`).join('')}
          </div>` : empty('No hay tareas pendientes.')}
        </div>
      </div>
      <div class="card" style="margin-top:14px"><div class="card-head"><h2>Actividad reciente</h2><button class="btn sm" data-nav="activity">Ver todo</button></div>
        ${d.activity.length ? `<div class="feed">${d.activity.slice(0, 8).map(feedItem).join('')}</div>` : empty('Sin actividad.')}
      </div>`;
  },
  people() {
    const d = state.data;
    return head('Personas', 'Identidades de la organización a las que se conceden permisos ODRL (odrl:assignee).', can.edit() ? '<button class="btn primary" data-action="new:people">Añadir persona</button>' : '') +
      table('people', [
        ['Nombre', p => `${esc(p.name)}<small>${esc(p.email)}</small>`], ['Departamento', p => esc(p.department)], ['Puesto', p => esc(p.title)],
        ['Accesos', p => `${d.grants.filter(g => g.person_id === p.id && g.enabled).length}`], ['Estado', p => statusBadge(p.enabled)]
      ], d.people, { open: 'people', statuses: [['on', 'Activas'], ['off', 'Inactivas']], statusFilter: p => p.enabled ? 'on' : 'off', empty: 'Añade la primera persona para empezar a asignar accesos.' });
  },
  resources() {
    const d = state.data;
    return head('Recursos', 'Activos protegidos (odrl:target). Su tipo determina qué reglas les aplican.', can.edit() ? '<button class="btn primary" data-action="new:resources">Añadir recurso</button>' : '') +
      table('resources', [
        ['Recurso', r => `${esc(r.name)}<small>${esc(r.id)}</small>`], ['Tipo', r => `<span class="chip">${esc(r.resource_type)}</span>`], ['Departamento', r => esc(r.department)],
        ['Clasificación', r => `<span class="badge ${r.classification === 'restricted' ? 'red' : r.classification === 'confidential' ? 'amber' : ''}">${L.cls[r.classification]}</span>`],
        ['Importe', r => r.amount == null ? '<span class="muted">—</span>' : money(r.amount)], ['Personas con acceso', r => new Set(d.grants.filter(g => g.resource_id === r.id && g.enabled).map(g => g.person_id)).size], ['Estado', r => statusBadge(r.enabled)]
      ], d.resources, { open: 'resources', statuses: [['restricted', 'Restringidos'], ['confidential', 'Confidenciales'], ['internal', 'Internos']], statusFilter: r => r.classification });
  },
  roles() {
    const d = state.data;
    return head('Roles', 'Conjuntos de acciones ODRL. Cada asignación de un rol genera un odrl:Permission por acción.', can.edit() ? '<button class="btn primary" data-action="new:roles">Crear rol</button>' : '') +
      table('roles', [
        ['Rol', r => `${esc(r.name)}<small>${esc(r.description)}</small>`], ['Acciones ODRL', r => `<div class="chips">${r.actions.map(a => `<span class="chip">${a === 'approve' ? 'authly:' : 'odrl:'}${a}</span>`).join('')}</div>`],
        ['Asignaciones', r => d.grants.filter(g => g.role_id === r.id).length], ['Estado', r => statusBadge(r.enabled)]
      ], d.roles, { open: 'roles' });
  },
  grants() {
    const d = state.data;
    return head('Asignaciones', 'Quién tiene qué rol sobre qué recurso, con justificación y caducidad opcional.', can.edit() ? '<button class="btn primary" data-action="new:grants">Asignar acceso</button>' : can.run() ? '<button class="btn primary" data-action="new:requests">Solicitar acceso</button>' : '') +
      table('grants', [
        ['Persona', g => esc(by(d.people, g.person_id)?.name || g.person_id)], ['Rol', g => esc(by(d.roles, g.role_id)?.name || g.role_id)], ['Recurso', g => esc(by(d.resources, g.resource_id)?.name || g.resource_id)],
        ['Motivo', g => `<small>${esc(g.reason)}</small>`], ['Caducidad', g => g.expires_at ? (new Date(g.expires_at) < new Date() ? `<span class="badge red">Caducada</span>` : fmtDate(g.expires_at)) : '<span class="muted">Sin caducidad</span>'], ['Estado', g => statusBadge(g.enabled)]
      ], d.grants, { open: 'grants', search: g => [by(d.people, g.person_id)?.name, by(d.roles, g.role_id)?.name, by(d.resources, g.resource_id)?.name, g.reason], statuses: [['on', 'Activas'], ['off', 'Inactivas']], statusFilter: g => g.enabled ? 'on' : 'off' });
  },
  rules() {
    const d = state.data;
    return head('Reglas', 'Condiciones basadas en atributos. Las restricciones se añaden como odrl:constraint a los permisos; las prohibiciones generan odrl:Prohibition.', can.edit() ? '<button class="btn primary" data-action="new:rules">Crear regla</button>' : '') +
      table('rules', [
        ['Regla', r => `${esc(r.name)}<small>${ruleSentence(r)}</small>`], ['Tipo', r => r.kind === 'prohibition' ? '<span class="badge red">Prohibición</span>' : '<span class="badge blue">Restricción</span>'],
        ['ODRL', r => `<span class="chip">odrl:${esc(r.left_operand)} odrl:${esc(r.operator)}</span>`], ['Estado', r => statusBadge(r.enabled)]
      ], d.rules, { open: 'rules', statuses: [['constraint', 'Restricciones'], ['prohibition', 'Prohibiciones']], statusFilter: r => r.kind }) +
      `<div class="info-box" style="margin-top:12px">Operandos disponibles: los que el motor ODRL Evaluator 0.6.0 puede resolver (finalidad, ubicación, dispositivo, importe y fecha). El importe se toma del recurso; los demás, del contexto de la petición.</div>`;
  },
  policy() {
    const p = state.policy;
    return head('Política ODRL', 'Documento ODRL 2.2 (Turtle) generado a partir de las asignaciones y reglas activas de este entorno.',
      '<button class="btn" data-action="reload-policy">Regenerar</button><a class="btn primary" id="dl-policy" href="#">Descargar .ttl</a>') +
      (p ? `<div class="grid kpis" style="margin-bottom:14px"><div class="card kpi"><div class="label">Reglas ODRL</div><div class="value">${p.rules}</div><div class="hint">Permisos y prohibiciones</div></div>
        <div class="card kpi"><div class="label">Estrategia de conflicto</div><div class="value" style="font-size:16px">odrl:prohibit</div><div class="hint">Prevalece la prohibición</div></div>
        <div class="card kpi"><div class="label">Huella SHA-256</div><div class="value" style="font-size:13px;word-break:break-all">${p.sha256.slice(0, 24)}…</div><div class="hint">Cambia con cada modificación</div></div></div>
        <pre class="code">${esc(p.policy_turtle)}</pre>` : '<div class="loading">Generando política…</div>');
  },
  lab() {
    return head('Laboratorio ODRL', 'Envía al motor una política, una petición y un estado del mundo escritos a mano (Turtle) y consulta el informe de cumplimiento.',
      can.run() ? '<button class="btn" data-action="lab-sample">Cargar ejemplo</button><button class="btn primary" data-action="lab-run">Evaluar en el motor</button>' : '') +
      (can.run() ? '' : '<div class="info-box">Tu rol permite consultar, pero no enviar evaluaciones al motor.</div>') +
      `<div class="grid half"><div class="grid"><label class="field"><span>Política (odrl:Set / Offer / Agreement)</span><textarea id="lab-policy" rows="14" spellcheck="false"></textarea></label>
        <label class="field"><span>Petición (odrl:Request)</span><textarea id="lab-request" rows="8" spellcheck="false"></textarea></label>
        <label class="field"><span>Estado del mundo</span><textarea id="lab-sotw" rows="5" spellcheck="false"></textarea></label></div>
        <div id="lab-result">${empty('El resultado del motor aparecerá aquí.')}</div></div>`;
  },
  check() {
    const d = state.data, f = state.check || (state.check = { person_id: 'sara', resource_id: 'inv-2048', action: 'approve', purpose: 'payment', spatial: 'eu', device: 'managed', at: '' });
    const opt = (list, sel, label = x => x.name) => list.map(x => `<option value="${esc(x.id)}" ${x.id === sel ? 'selected' : ''}>${esc(label(x))}</option>`).join('');
    const ctxSel = (k, none) => `<select name="${k}"><option value="">${none}</option>${Object.entries(L.values[k]).map(([v, t]) => `<option value="${v}" ${f[k] === v ? 'selected' : ''}>${t}</option>`).join('')}</select>`;
    return head('Comprobar acceso', 'AUTHLY compila la política ODRL del recurso, construye la petición y la envía al motor ODRL Evaluator.') +
      `<div class="grid two"><div class="card"><form class="form" id="check-form">
        <div class="row"><label class="field"><span>Persona</span><select name="person_id">${opt(d.people, f.person_id, p => p.name + (p.enabled ? '' : ' (inactiva)'))}</select></label>
        <label class="field"><span>Recurso</span><select name="resource_id">${opt(d.resources, f.resource_id)}</select></label></div>
        <div class="row"><label class="field"><span>Acción</span><select name="action">${d.vocabulary.actions.map(a => `<option value="${a}" ${a === f.action ? 'selected' : ''}>${L.action[a] || a}</option>`).join('')}</select></label>
        <label class="field"><span>Finalidad</span>${ctxSel('purpose', 'Sin indicar')}</label></div>
        <div class="row"><label class="field"><span>Ubicación</span>${ctxSel('spatial', 'Sin indicar')}</label><label class="field"><span>Dispositivo</span>${ctxSel('device', 'Sin indicar')}</label></div>
        <label class="field"><span>Fecha de evaluación (vacío = ahora)</span><input type="datetime-local" name="at" value="${esc(f.at)}"></label>
        <div class="actions-row"><button class="btn primary" ${can.run() ? '' : 'disabled'}>Evaluar acceso</button></div>
        ${can.run() ? '' : '<div class="info-box">Tu rol es de solo lectura: no puede ejecutar evaluaciones.</div>'}
      </form></div><div id="check-result">${state.lastResult ? resultView(state.lastResult) : `<div class="card">${empty('Elige una persona, un recurso y una acción, y pulsa «Evaluar acceso».')}</div>`}</div></div>`;
  },
  tests() {
    const d = state.data, ran = d.tests.filter(t => t.last_run), passed = ran.filter(t => t.last_run.passed).length;
    const f = state.filters.tests || (state.filters.tests = { q: '', status: '', page: 0 });
    return head('Pruebas', 'Casos con resultado esperado que se ejecutan contra el motor ODRL real.', (can.edit() ? '<button class="btn" data-action="new:tests">Nueva prueba</button>' : '') + (can.run() ? '<button class="btn primary" data-action="run-all">Ejecutar todas</button>' : '')) +
      `<div class="grid kpis" style="margin-bottom:14px"><div class="card kpi"><div class="label">Casos</div><div class="value">${d.tests.length}</div><div class="hint">${ran.length} ejecutados</div></div>
       <div class="card kpi"><div class="label">Tasa de acierto</div><div class="value">${ran.length ? Math.round(passed / ran.length * 100) + '%' : '—'}</div><div class="progress"><i style="width:${ran.length ? passed / ran.length * 100 : 0}%"></i></div></div>
       <div class="card kpi"><div class="label">Fallidas</div><div class="value" style="color:${ran.length - passed ? 'var(--red)' : 'inherit'}">${ran.length - passed}</div><div class="hint">Esperado ≠ obtenido</div></div>
       <div class="card kpi"><div class="label">Cobertura</div><div class="value">${new Set(d.tests.map(t => t.resource_id)).size}/${d.resources.length}</div><div class="hint">Recursos con pruebas · ${new Set(d.tests.flatMap(t => d.rules.filter(r => r.resource_type === '*' || r.resource_type === by(d.resources, t.resource_id)?.resource_type).map(r => r.id))).size}/${d.rules.length} reglas</div></div></div>` +
      table('tests', [
        ['Caso', t => `${esc(t.name)}<small>${esc(by(d.people, t.person_id)?.name)} · ${esc(L.action[t.action] || t.action)} · ${esc(by(d.resources, t.resource_id)?.name)}</small>`],
        ['Contexto', t => `<small>${Object.entries(t.context).map(([k, v]) => k === 'at' ? fmtShort(v) : valueLabel(k, v)).join(' · ') || '—'}</small>`],
        ['Esperado', t => decisionBadge(t.expected)], ['Obtenido', t => t.last_run ? decisionBadge(t.last_run.actual) : '<span class="muted">Sin ejecutar</span>'],
        ['Resultado', t => !t.last_run ? '—' : t.last_run.passed ? '<span class="badge green">Superada</span>' : '<span class="badge red">Fallida</span>'],
        ['', t => can.run() ? `<button class="btn sm" data-run-test="${esc(t.id)}">Ejecutar</button>` : '']
      ], d.tests, { open: 'tests', statuses: [['passed', 'Superadas'], ['failed', 'Fallidas'], ['never', 'Sin ejecutar']], statusFilter: t => !t.last_run ? 'never' : t.last_run.passed ? 'passed' : 'failed', size: 25 });
  },
  requests() {
    const d = state.data;
    return head('Solicitudes', 'Aprobación humana de nuevos accesos. Aprobar crea una asignación; no es una decisión del motor ODRL.', can.run() ? '<button class="btn primary" data-action="new:requests">Solicitar acceso</button>' : '') +
      table('requests', [
        ['Persona', r => esc(by(d.people, r.person_id)?.name)], ['Acceso solicitado', r => `${esc(by(d.roles, r.role_id)?.name)}<small>${esc(by(d.resources, r.resource_id)?.name)}</small>`],
        ['Justificación', r => `<small>${esc(r.reason)}</small>`], ['Solicitado por', r => `${esc(r.requested_by)}<small>${fmtShort(r.created_at)}</small>`],
        ['Estado', r => ({ pending: '<span class="badge amber">Pendiente</span>', approved: '<span class="badge green">Aprobada</span>', rejected: '<span class="badge red">Rechazada</span>' }[r.status])],
        ['Revisión', r => r.reviewed_by ? `${esc(r.reviewed_by)}<small>${esc(r.comment)}</small>` : '—']
      ], [...d.requests].sort((a, b) => (a.status === 'pending' ? 0 : 1) - (b.status === 'pending' ? 0 : 1) || b.created_at.localeCompare(a.created_at)),
      { open: 'requests', search: r => [by(d.people, r.person_id)?.name, r.reason, r.requested_by], statuses: [['pending', 'Pendientes'], ['approved', 'Aprobadas'], ['rejected', 'Rechazadas']], statusFilter: r => r.status });
  },
  activity() {
    const d = state.data;
    return head('Actividad', 'Registro de solo escritura: evaluaciones, cambios de datos, solicitudes y ejecuciones de pruebas.', can.run() ? '<a class="btn" id="dl-csv" href="#">Exportar CSV</a>' : '') +
      table('activity', [
        ['Fecha', e => fmtDate(e.at)], ['Evento', e => esc(eventLabel(e.kind))], ['Actor', e => `${esc(e.actor)}<small>${L.role[e.actor_role] || e.actor_role}</small>`],
        ['Detalle', e => `<small>${esc(eventDetail(e))}</small>`],
        ['Resultado', e => e.outcome === 'allow' || e.outcome === 'deny' ? decisionBadge(e.outcome) : e.outcome === 'error' || e.outcome === 'failed' ? `<span class="badge red">${e.outcome === 'error' ? 'Error' : 'Con fallos'}</span>` : '<span class="badge">Correcto</span>']
      ], d.activity, { open: 'activity', size: 20, statuses: [['access', 'Evaluaciones'], ['tests', 'Pruebas'], ['request', 'Solicitudes'], ['change', 'Cambios']], statusFilter: e => e.kind.startsWith('access') ? 'access' : e.kind.startsWith('tests') ? 'tests' : e.kind.startsWith('request') ? 'request' : 'change' });
  }
};
function eventDetail(e) {
  const x = e.data || {};
  if (e.kind === 'access.evaluated') return `${x.person} · ${L.action[x.action] || x.action} · ${x.resource}`;
  if (e.kind === 'tests.run') return `${x.passed}/${x.total} superadas`;
  if (e.kind.startsWith('request.')) return `${by(state.data.people, x.request?.person_id)?.name || ''} · ${by(state.data.resources, x.request?.resource_id)?.name || ''}`;
  if (x.after || x.before) return (x.after || x.before).name || (x.after || x.before).id;
  return x.error || '';
}
const feedItem = e => `<div class="feed-item"><time>${fmtShort(e.at)}</time><span>${esc(eventLabel(e.kind))} — ${esc(eventDetail(e))} <span class="muted">(${esc(e.actor)})</span></span>${e.outcome === 'allow' || e.outcome === 'deny' ? decisionBadge(e.outcome) : ''}</div>`;

function resultView(r) {
  const d = state.data, ruleName = row => {
    const m = row.authly || {};
    if (m.type === 'permission') return `Permiso: ${esc(m.role)} → ${esc(by(d.people, m.person_id)?.name || m.person_id)} · ${esc(L.action[m.action] || m.action)}`;
    if (m.type === 'prohibition') return `Prohibición: ${esc(m.rule)}`;
    return esc(row.rule);
  };
  const relevant = r.rules.filter(x => x.activation === 'Active' || x.authly?.person_id === r.person_id || x.type === 'ProhibitionReport');
  const others = r.rules.length - relevant.length;
  return `<div class="decision ${r.decision}"><div class="card-head" style="margin:0"><div><div class="big">${r.decision === 'allow' ? 'Permitido' : 'Denegado'}</div>
    <div>${esc(r.person)} · ${esc(L.action[r.action] || r.action)} · ${esc(r.resource)}</div></div><div class="muted" style="text-align:right;font-size:12px">${esc(r.engine.name)} ${esc(r.engine.version)}<br>${r.engine.duration_ms} ms en el motor</div></div>
    <p style="margin:10px 0 0">${L.reason[r.reason]}</p></div>
    <div class="card" style="margin-top:12px"><div class="card-head"><h2>Informe de cumplimiento del motor</h2><span class="muted">${r.rules.length} reglas evaluadas</span></div>
    ${relevant.length ? relevant.map(x => `<div class="rule-report ${x.activation === 'Active' ? 'active' : ''} ${x.type === 'ProhibitionReport' ? 'prohib' : ''}">
      <div style="display:flex;justify-content:space-between;gap:8px"><span>${ruleName(x)}</span><span class="badge ${x.activation === 'Active' ? (x.type === 'ProhibitionReport' ? 'red' : 'green') : ''}">${x.activation === 'Active' ? 'Activa' : 'Inactiva'}</span></div>
      <div class="premises">${x.premises.map(p => `<span class="badge ${p.satisfaction === 'Satisfied' ? 'green' : 'red'}" title="${esc(p.constraint || '')}">${L.premise[p.type] || p.type}: ${L.sat[p.satisfaction] || 'Sin estado'}${p.leftOperandValue && p.leftOperandValue.value !== undefined ? ` (${esc(p.leftOperandValue.value || 'sin valor')})` : p.leftOperandValue?.iri ? ` (${esc(p.leftOperandValue.iri.split(':').pop())})` : ''}</span>`).join('')}</div></div>`).join('') : empty('El motor no devolvió informes de reglas para este recurso: no existe ningún permiso sobre él.')}
    ${others ? `<p class="muted" style="margin:8px 0 0">${others} permiso(s) de otras personas sobre el recurso también se evaluaron y quedaron inactivos.</p>` : ''}
    <p class="muted" style="margin:10px 0 0;font-size:12px">${esc(r.interpretation)}</p></div>
    <div class="card" style="margin-top:12px"><div class="tabs" id="inspector-tabs">${[['policy', 'Política'], ['request', 'Petición'], ['state_of_the_world', 'Estado del mundo'], ['report', 'Informe (Turtle)']].map(([k, t], i) => `<button class="tab ${i ? '' : 'active'}" data-inspect="${k}">${t}</button>`).join('')}</div>
    <pre class="code" id="inspector">${esc(r.odrl.policy)}</pre></div>`;
}

// ---------------- forms & drawers ----------------
function openDrawer(html) { $('#drawer').innerHTML = html; $('#drawer').hidden = false; $('#backdrop').hidden = false; $('#drawer').querySelector('input,select,textarea,button')?.focus(); }
function closeDrawer() { $('#drawer').hidden = true; $('#backdrop').hidden = true; }
const field = (label, input) => `<label class="field"><span>${label}</span>${input}</label>`;
const inp = (name, v, attrs = '') => `<input name="${name}" value="${esc(v ?? '')}" ${attrs}>`;
const sel = (name, options, v) => `<select name="${name}">${options.map(([k, t]) => `<option value="${esc(k)}" ${String(k) === String(v ?? '') ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>`;
const toLocal = iso => iso ? new Date(new Date(iso).getTime() - new Date().getTimezoneOffset() * 6e4).toISOString().slice(0, 16) : '';
const fromLocal = v => v ? new Date(v).toISOString() : null;

function formFor(kind, r = {}) {
  const d = state.data, ro = !can.edit() || kind === 'requests' && !can.run();
  const people = d.people.map(p => [p.id, p.name]), resources = d.resources.map(x => [x.id, x.name]), roles = d.roles.map(x => [x.id, x.name]);
  const enabled = kind !== 'requests' ? `<label class="check"><input type="checkbox" name="enabled" ${r.enabled !== false ? 'checked' : ''}> Activo</label>` : '';
  const types = [...new Set(d.resources.map(x => x.resource_type))].map(t => [t, t]);
  const f = {
    people: () => field('Nombre completo', inp('name', r.name, 'required')) + `<div class="row">${field('Correo', inp('email', r.email, 'type="email" required'))}${field('Departamento', inp('department', r.department, 'required list="departments"'))}</div>` + field('Puesto', inp('title', r.title, 'required')) + `<datalist id="departments">${[...new Set(d.people.map(p => p.department))].map(x => `<option value="${esc(x)}">`).join('')}</datalist>`,
    resources: () => field('Nombre', inp('name', r.name, 'required')) + `<div class="row">${field('Tipo (minúsculas)', inp('resource_type', r.resource_type, 'required pattern="[a-z0-9][a-z0-9-]*" list="rtypes"'))}${field('Departamento', inp('department', r.department, 'required'))}</div>
      <div class="row">${field('Clasificación', sel('classification', Object.entries(L.cls), r.classification || 'internal'))}${field('Responsable', inp('owner', r.owner, 'required'))}</div>
      <div class="row">${field('Importe en EUR (opcional)', inp('amount', r.amount, 'type="number" min="0" step="0.01"'))}${field('Moneda', inp('currency', r.currency || 'EUR', 'maxlength="3"'))}</div><datalist id="rtypes">${types.map(([t]) => `<option value="${t}">`).join('')}</datalist>`,
    roles: () => field('Nombre', inp('name', r.name, 'required')) + field('Descripción', inp('description', r.description)) +
      field('Acciones ODRL', `<div class="checks">${d.vocabulary.actions.map(a => `<label><input type="checkbox" name="actions" value="${a}" ${(r.actions || []).includes(a) ? 'checked' : ''}>${L.action[a] || a} <span class="muted">${a === 'approve' ? 'authly' : 'odrl'}:${a}</span></label>`).join('')}</div>`),
    grants: () => field('Persona', sel('person_id', people, r.person_id)) + field('Rol', sel('role_id', roles, r.role_id)) + field('Recurso', sel('resource_id', resources, r.resource_id)) + field('Motivo', inp('reason', r.reason, 'required')) + field('Caducidad (opcional)', inp('expires_at', toLocal(r.expires_at), 'type="datetime-local"')),
    requests: () => field('Persona que necesita el acceso', sel('person_id', people, r.person_id)) + field('Rol', sel('role_id', roles, r.role_id)) + field('Recurso', sel('resource_id', resources, r.resource_id)) + field('Justificación', inp('reason', r.reason, 'required')) + field('Caducidad (opcional)', inp('expires_at', toLocal(r.expires_at), 'type="datetime-local"')),
    rules: () => {
      const operand = r.left_operand || 'purpose';
      return field('Nombre', inp('name', r.name, 'required')) + field('Descripción', inp('description', r.description)) +
        `<div class="row">${field('Tipo', sel('kind', [['constraint', 'Restricción (condición del permiso)'], ['prohibition', 'Prohibición']], r.kind))}${field('Acción', sel('action', [['*', 'Cualquier acción'], ...d.vocabulary.actions.map(a => [a, L.action[a] || a])], r.action || '*'))}</div>
        ${field('Tipo de recurso', sel('resource_type', [['*', 'Cualquier tipo'], ...types], r.resource_type || '*'))}
        <div class="row">${field('Atributo (odrl:leftOperand)', sel('left_operand', Object.entries(L.operand), operand))}${field('Operador', sel('operator', Object.entries(L.op).map(([k, t]) => [k, `${t} (${k})`]), r.operator || 'eq'))}</div>
        <div id="value-field">${valueInput(operand, r.value)}</div>`;
    },
    tests: () => field('Nombre del caso', inp('name', r.name, 'required')) + `<div class="row">${field('Persona', sel('person_id', people, r.person_id))}${field('Recurso', sel('resource_id', resources, r.resource_id))}</div>
      <div class="row">${field('Acción', sel('action', d.vocabulary.actions.map(a => [a, L.action[a] || a]), r.action))}${field('Resultado esperado', sel('expected', [['allow', 'Permitido'], ['deny', 'Denegado']], r.expected))}</div>
      <div class="row">${['purpose', 'spatial', 'device'].map(k => field(L.operand[k], sel('ctx_' + k, [['', 'Sin indicar'], ...Object.entries(L.values[k])], r.context?.[k]))).join('')}${field('Fecha de evaluación', inp('ctx_at', toLocal(r.context?.at), 'type="datetime-local"'))}</div>`
  }[kind]();
  return `<form class="form" id="record-form" data-kind="${kind}" data-id="${esc(r.id || '')}" data-version="${r.version || ''}"><fieldset ${ro ? 'disabled' : ''} style="border:0;padding:0;margin:0;display:grid;gap:12px">${f}${enabled}
    <div class="actions-row">${r.id && kind !== 'requests' ? '<button type="button" class="btn danger" data-action="delete">Eliminar</button>' : ''}<button type="button" class="btn" data-action="close">Cancelar</button><button class="btn primary">${kind === 'requests' ? 'Enviar solicitud' : 'Guardar'}</button></div></fieldset></form>`;
}
function valueInput(operand, value) {
  if (operand === 'payAmount') return field('Valor (EUR)', inp('value', value, 'type="number" step="0.01" required'));
  if (operand === 'dateTime') return field('Valor (fecha)', inp('value', toLocal(value), 'type="datetime-local" required'));
  const vals = Array.isArray(value) ? value : value ? [value] : [];
  return field('Valores (marca uno; varios solo con «es uno de» / «no es ninguno de»)', `<div class="checks">${Object.entries(L.values[operand]).map(([k, t]) => `<label><input type="checkbox" name="value" value="${k}" ${vals.includes(k) ? 'checked' : ''}>${t}</label>`).join('')}</div>`);
}
function collect(form) {
  const kind = form.dataset.kind, fd = new FormData(form), o = {};
  for (const [k, v] of fd.entries()) if (!['actions', 'value', 'enabled'].includes(k) && !k.startsWith('ctx_')) o[k] = v;
  if (kind !== 'requests') o.enabled = !!form.querySelector('[name=enabled]')?.checked;
  if (form.dataset.version) o.version = Number(form.dataset.version);
  if (kind === 'roles') o.actions = fd.getAll('actions');
  if (kind === 'resources') o.amount = o.amount === '' ? null : Number(o.amount);
  if (kind === 'grants' || kind === 'requests') o.expires_at = fromLocal(o.expires_at);
  if (kind === 'rules') {
    const vals = fd.getAll('value');
    o.value = o.left_operand === 'payAmount' ? Number(vals[0]) : o.left_operand === 'dateTime' ? fromLocal(vals[0]) : ['isAnyOf', 'isNoneOf'].includes(o.operator) ? vals : vals[0];
  }
  if (kind === 'tests') o.context = Object.fromEntries(['purpose', 'spatial', 'device'].map(k => [k, fd.get('ctx_' + k)]).filter(([, v]) => v).concat(fd.get('ctx_at') ? [['at', fromLocal(fd.get('ctx_at'))]] : []));
  return o;
}

function openRecord(kind, id) {
  const d = state.data, r = id ? by(d[kind], id) : null;
  if (kind === 'activity') return openDrawer(`<div class="drawer-head"><div><h1>${esc(eventLabel(r.kind))}</h1><p class="sub">${fmtDate(r.at)} · ${esc(r.actor)}</p></div><button class="icon-btn" data-action="close">✕</button></div><pre class="code">${esc(JSON.stringify(r.data, null, 2))}</pre>`);
  const title = r ? (r.name || KIND[kind] || 'Solicitud') : ({ people: 'Añadir persona', resources: 'Añadir recurso', roles: 'Crear rol', grants: 'Asignar acceso', rules: 'Crear regla', tests: 'Nueva prueba', requests: 'Solicitar acceso' }[kind]);
  let extra = '';
  if (r && kind === 'people') {
    const acc = personAccess(r.id), dec = decisionsFrom(d.activity).filter(e => e.data.person === r.name).slice(0, 6);
    extra = `<div class="section"><h3>Accesos</h3>${acc.length ? `<div class="table-wrap"><table><tbody>${acc.map(a => `<tr><td>${esc(a.res?.name)}<small>${esc(a.role?.name)}</small></td><td><div class="chips">${(a.role?.actions || []).map(x => `<span class="chip">${x}</span>`).join('')}</div></td><td>${a.g.expires_at ? '<small>hasta ' + fmtDate(a.g.expires_at) + '</small>' : ''}</td></tr>`).join('')}</tbody></table></div>` : empty('Sin accesos asignados.')}</div>
      <div class="section"><h3>Decisiones recientes</h3>${dec.length ? `<div class="feed">${dec.map(feedItem).join('')}</div>` : '<p class="muted">Sin evaluaciones registradas.</p>'}</div>
      ${can.run() ? `<div class="section"><button class="btn" data-check-person="${esc(r.id)}">Comprobar un acceso de esta persona</button></div>` : ''}`;
  }
  if (r && kind === 'resources') {
    const acc = d.grants.filter(g => g.resource_id === r.id), rules = d.rules.filter(x => x.resource_type === '*' || x.resource_type === r.resource_type);
    extra = `<div class="section"><h3>Quién tiene acceso</h3>${acc.length ? `<div class="table-wrap"><table><tbody>${acc.map(g => `<tr><td>${esc(by(d.people, g.person_id)?.name)}</td><td>${esc(by(d.roles, g.role_id)?.name)}</td><td>${statusBadge(g.enabled && by(d.people, g.person_id)?.enabled)}</td></tr>`).join('')}</tbody></table></div>` : empty('Nadie tiene acceso.')}</div>
      <div class="section"><h3>Reglas que le aplican</h3>${rules.length ? rules.map(x => `<p style="margin:4px 0">${ruleSentence(x)}</p>`).join('') : '<p class="muted">Ninguna.</p>'}</div>`;
  }
  if (r && kind === 'tests' && r.last_run) {
    extra = `<div class="section"><h3>Última ejecución</h3><dl class="meta"><dt>Fecha</dt><dd>${fmtDate(r.last_run.at)}</dd><dt>Esperado</dt><dd>${decisionBadge(r.expected)}</dd><dt>Obtenido</dt><dd>${decisionBadge(r.last_run.actual)}</dd><dt>Motivo</dt><dd>${esc(L.reason[r.last_run.reason] || r.last_run.error || '—')}</dd><dt>Tiempo del motor</dt><dd>${r.last_run.duration_ms ?? '—'} ms</dd></dl></div>`;
  }
  if (kind === 'requests' && r) {
    const reviewable = r.status === 'pending' && can.edit() && r.requested_by !== state.me.name;
    return openDrawer(`<div class="drawer-head"><div><h1>Solicitud de acceso</h1><p class="sub">${esc(r.requested_by)} · ${fmtDate(r.created_at)}</p></div><button class="icon-btn" data-action="close">✕</button></div>
      <dl class="meta"><dt>Persona</dt><dd>${esc(by(d.people, r.person_id)?.name)}</dd><dt>Rol</dt><dd>${esc(by(d.roles, r.role_id)?.name)}</dd><dt>Recurso</dt><dd>${esc(by(d.resources, r.resource_id)?.name)}</dd><dt>Justificación</dt><dd>${esc(r.reason)}</dd><dt>Caducidad</dt><dd>${r.expires_at ? fmtDate(r.expires_at) : 'Sin caducidad'}</dd><dt>Estado</dt><dd>${r.status}</dd>${r.reviewed_by ? `<dt>Revisada por</dt><dd>${esc(r.reviewed_by)} — ${esc(r.comment)}</dd>` : ''}</dl>
      ${reviewable ? `<form class="form" id="review-form" data-id="${esc(r.id)}" data-version="${r.version}">${field('Comentario', '<input name="comment" required>')}<div class="actions-row"><button class="btn danger" value="rejected">Rechazar</button><button class="btn primary" value="approved">Aprobar</button></div></form><p class="muted">Al aprobar se crea una asignación y la política ODRL se regenera automáticamente.</p>` : r.status === 'pending' ? `<div class="info-box">${r.requested_by === state.me.name ? 'No puedes revisar tu propia solicitud.' : 'Solo un administrador puede revisarla.'}</div>` : ''}`);
  }
  openDrawer(`<div class="drawer-head"><div><h1>${esc(title)}</h1>${r ? `<p class="sub">Versión ${r.version} · ${esc(r.updated_by || '')} ${r.updated_at ? '· ' + fmtShort(r.updated_at) : ''}</p>` : ''}</div><button class="icon-btn" data-action="close">✕</button></div>${formFor(kind, r || {})}${extra}`);
}

// ---------------- after-render hooks ----------------
const after = {
  policy: async () => {
    const a = $('#dl-policy'); a.onclick = e => { e.preventDefault(); download('odrl/policy.ttl', `authly-${state.env}.ttl`); };
    if (!state.policy) { try { state.policy = await api('odrl/policy'); if (state.page === 'policy') render(); } catch (e) { $('#view').insertAdjacentHTML('afterbegin', `<div class="error-box">${esc(e.message)}</div>`); } }
  },
  activity: () => { const a = $('#dl-csv'); if (a) a.onclick = e => { e.preventDefault(); download('activity.csv', `authly-actividad-${state.env}.csv`); }; },
  lab: () => { if (!$('#lab-policy').value) labSample(); },
  check: () => { const f = $('#check-form'); f.onchange = () => { const fd = new FormData(f); state.check = Object.fromEntries(fd.entries()); }; }
};
async function download(path, name) {
  try { const res = await fetch('/api/' + path + '?env=' + state.env, { headers: { Authorization: 'Bearer ' + state.token } }); if (!res.ok) throw new Error((await res.json()).error);
    const url = URL.createObjectURL(await res.blob()); const a = document.createElement('a'); a.href = url; a.download = name; a.click(); URL.revokeObjectURL(url); } catch (e) { toast(e.message, true); }
}
async function labSample() {
  try {
    const p = state.policy || (state.policy = await api('odrl/policy'));
    $('#lab-policy').value = p.policy_turtle;
    $('#lab-request').value = `@prefix odrl: <http://www.w3.org/ns/odrl/2/> .\n@prefix sotw: <https://w3id.org/force/sotw#> .\n@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n\n<urn:authly:request:lab> a odrl:Request ;\n    odrl:permission <urn:authly:request-permission:lab> .\n\n<urn:authly:request-permission:lab> a odrl:Permission ;\n    odrl:assignee <urn:authly:person:sara> ;\n    odrl:action <urn:authly:action:approve> ;\n    odrl:target <urn:authly:asset:inv-2048> ;\n    sotw:context [ odrl:leftOperand odrl:payAmount ; odrl:operator odrl:eq ; odrl:rightOperand "8400"^^xsd:decimal ] .\n`;
    $('#lab-sotw').value = `@prefix dct: <http://purl.org/dc/terms/> .\n@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n@prefix temp: <http://example.com/request/> .\n@prefix ex: <http://example.org/> .\n\n<urn:authly:sotw:lab> a ex:Sotw ;\n    ex:includes temp:currentTime .\ntemp:currentTime dct:issued "${new Date().toISOString().slice(0, 19)}Z"^^xsd:dateTime .\n`;
  } catch (e) { toast(e.message, true); }
}

// ---------------- events ----------------
document.addEventListener('click', async e => {
  const t = e.target.closest('[data-nav],[data-action],[data-open],[data-page],[data-run-test],[data-inspect],[data-check-person],[data-account]');
  if (!t) { if (!e.target.closest('.menu-pop')) $('.menu-pop')?.remove(); return; }
  if (t.dataset.nav) return go(t.dataset.nav);
  if (t.dataset.open) { const [k, id] = t.dataset.open.split(':'); return openRecord(k, id); }
  if (t.dataset.page) { const [id, step] = t.dataset.page.split(':'); state.filters[id].page += Number(step); return render(); }
  if (t.dataset.inspect) { document.querySelectorAll('#inspector-tabs .tab').forEach(b => b.classList.toggle('active', b === t)); $('#inspector').textContent = state.lastResult.odrl[t.dataset.inspect]; return; }
  if (t.dataset.checkPerson) { state.check = { ...(state.check || {}), person_id: t.dataset.checkPerson }; state.lastResult = null; closeDrawer(); return go('check'); }
  if (t.dataset.account) { $('.menu-pop')?.remove(); try { await signIn(t.dataset.account); state.policy = null; state.lastResult = null; await refresh(); toast('Sesión iniciada como ' + state.me.name); } catch (err) { toast(err.message, true); } return; }
  if (t.dataset.runTest) { t.disabled = true; t.textContent = 'Evaluando…'; try { const r = await api('tests/run', { method: 'POST', body: { ids: [t.dataset.runTest] } }); toast(r.passed ? 'Prueba superada' : 'Prueba fallida', !r.passed); await refresh(); } catch (err) { toast(err.message, true); t.disabled = false; t.textContent = 'Ejecutar'; } return; }
  const a = t.dataset.action;
  if (a === 'close') return closeDrawer();
  if (a?.startsWith('new:')) return openRecord(a.slice(4));
  if (a === 'account-menu') {
    if ($('.menu-pop')) return $('.menu-pop').remove();
    const pop = document.createElement('div'); pop.className = 'menu-pop';
    pop.innerHTML = `<div class="label">Cambiar de cuenta</div>${state.accounts.map(u => `<button data-account="${u.id}"><span class="avatar">${u.name.split(' ').map(x => x[0]).join('')}</span><span>${esc(u.name)}<br><small class="muted">${esc(u.title)} · ${L.role[u.role]}</small></span>${u.id === state.me.id ? '<span class="badge green" style="margin-left:auto">Actual</span>' : ''}</button>`).join('')}`;
    document.body.append(pop); return;
  }
  if (a === 'run-all') { t.disabled = true; const old = t.textContent; t.textContent = 'Ejecutando contra el motor…'; try { const r = await api('tests/run', { method: 'POST', body: {} }); toast(`${r.passed}/${r.total} pruebas superadas`, r.failed > 0); await refresh(); } catch (err) { toast(err.message, true); } t.disabled = false; t.textContent = old; return; }
  if (a === 'reload-policy') { state.policy = null; render(); return; }
  if (a === 'lab-sample') return labSample();
  if (a === 'lab-run') {
    const out = $('#lab-result'); out.innerHTML = '<div class="loading">Evaluando en el motor…</div>';
    try { const r = await api('odrl/lab', { method: 'POST', body: { policy: $('#lab-policy').value, request: $('#lab-request').value, state_of_the_world: $('#lab-sotw').value } });
      out.innerHTML = `<div class="decision ${r.decision}"><div class="big">${r.decision === 'allow' ? 'Permitido' : 'Denegado'}</div><p style="margin:6px 0 0">${L.reason[r.reason]}</p><p class="muted" style="margin:6px 0 0;font-size:12px">${r.engine.name} ${r.engine.version} · ${r.engine.duration_ms} ms · ${r.active_permissions.length} permisos activos · ${r.active_prohibitions.length} prohibiciones activas</p></div>
        <div class="card" style="margin-top:12px"><h3>Reglas activas</h3>${[...r.active_permissions, ...r.active_prohibitions].map(x => `<div class="chip" style="margin:3px 0">${esc(x)}</div>`).join('') || '<p class="muted">Ninguna.</p>'}</div>
        <div class="card" style="margin-top:12px"><h3>Informe de cumplimiento (Turtle)</h3><pre class="code">${esc(r.report_turtle)}</pre></div>`;
    } catch (err) { out.innerHTML = `<div class="error-box">${esc(err.message)}</div>`; }
    return;
  }
  if (a === 'delete') {
    const form = $('#record-form'); if (!confirm('¿Eliminar este registro? Quedará constancia en la actividad.')) return;
    try { await api(`${form.dataset.kind}/${form.dataset.id}`, { method: 'DELETE' }); closeDrawer(); state.policy = null; toast('Registro eliminado'); await refresh(); } catch (err) { toast(err.message, true); }
  }
});
document.addEventListener('input', e => {
  const q = e.target.dataset.filterQ; if (!q) return;
  state.filters[q].q = e.target.value; state.filters[q].page = 0;
  const pos = e.target.selectionStart; render(); const el = document.querySelector(`[data-filter-q="${q}"]`); el.focus(); el.setSelectionRange(pos, pos);
});
document.addEventListener('change', e => {
  if (e.target.dataset.filterStatus) { const id = e.target.dataset.filterStatus; state.filters[id].status = e.target.value; state.filters[id].page = 0; return render(); }
  if (e.target.name === 'left_operand' && e.target.closest('#record-form')) $('#value-field').innerHTML = valueInput(e.target.value);
});
document.addEventListener('submit', async e => {
  const form = e.target; if (!['record-form', 'check-form', 'review-form'].includes(form.id)) return;
  e.preventDefault();
  const btn = e.submitter; if (btn) btn.disabled = true;
  try {
    if (form.id === 'check-form') {
      const fd = new FormData(form), o = Object.fromEntries(fd.entries()); state.check = o;
      $('#check-result').innerHTML = '<div class="card"><div class="loading">Evaluando en el motor ODRL…</div></div>';
      try { state.lastResult = await api('evaluate', { method: 'POST', body: { person_id: o.person_id, resource_id: o.resource_id, action: o.action, context: { purpose: o.purpose, spatial: o.spatial, device: o.device, at: fromLocal(o.at) } } });
        $('#check-result').innerHTML = resultView(state.lastResult); load().then(renderNav);
      } catch (err) { $('#check-result').innerHTML = `<div class="error-box">No hay decisión: ${esc(err.message)}</div>`; }
    } else if (form.id === 'review-form') {
      await api(`requests/${form.dataset.id}/review`, { method: 'POST', body: { outcome: btn.value, comment: form.comment.value, version: Number(form.dataset.version) } });
      closeDrawer(); state.policy = null; toast(btn.value === 'approved' ? 'Solicitud aprobada: se ha creado la asignación' : 'Solicitud rechazada'); await refresh();
    } else {
      const kind = form.dataset.kind, body = collect(form), id = form.dataset.id;
      await api(kind === 'requests' ? 'requests' : id ? `${kind}/${id}` : kind, { method: id && kind !== 'requests' ? 'PUT' : 'POST', body });
      closeDrawer(); state.policy = null; toast(kind === 'requests' ? 'Solicitud enviada' : 'Cambios guardados'); await refresh();
    }
  } catch (err) { toast(err.message, true); }
  if (btn) btn.disabled = false;
});
$('#backdrop').onclick = closeDrawer;
document.addEventListener('keydown', e => { if (e.key === 'Escape') { closeDrawer(); $('.menu-pop')?.remove(); } });
$('#menu').onclick = () => $('#sidebar').classList.toggle('open');
$('#env').onchange = async e => { state.env = e.target.value; sessionStorage.setItem('authly_env', state.env); state.policy = null; state.lastResult = null; try { await refresh(); } catch (err) { toast(err.message, true); } };
window.addEventListener('hashchange', () => { const p = location.hash.slice(1); if (p && p !== state.page && PAGES[p]) { state.page = p; render(); } });

async function boot() {
  $('#env').value = state.env;
  engineStatus(); setInterval(engineStatus, 30000);
  try {
    if (!state.token) await signIn();
    const info = await fetch('/api/session/accounts').then(r => r.json()); state.accounts = info.accounts;
    state.me = await api('me');
    await load(); render();
  } catch (e) { if (e.message !== 'login') $('#view').innerHTML = `<div class="error-box">No se pudo cargar AUTHLY: ${esc(e.message)}</div>`; }
}
boot();
