/* Local demo UX; workspace roles are distinct from simulated subject attributes. */
(() => {
  let directory;
  const originalRender = render;
  const style = document.createElement('style');
  style.textContent = '.demo-banner{background:#fff8e9;border:1px solid #eadfbc;padding:12px 16px;border-radius:7px;margin-bottom:20px;color:#917941;font-size:12px;line-height:1.7}.demo-actions{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}.demo-actions select{max-width:100%}.demo-badge{font-size:10px;color:#b8c9dc;line-height:1.8}.demo-table td{white-space:normal}.demo-table small{overflow-wrap:anywhere}@media(max-width:650px){.demo-badge{display:none}}';
  document.head.append(style);

  async function data() {
    if (!directory) directory = await api('demo-data');
    return directory;
  }
  function restoreDemoContext(scenario) {
    context = JSON.stringify(scenario.context, null, 2);
    result = undefined;
    go('simulator');
    if (analyst()) run();
  }
  async function selectSession(id) {
    if (!confirm('Switch to this fictional local demo operator?')) return;
    try {
      const r = await fetch('/api/demo-login', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id})});
      const payload = await r.json();
      if (!r.ok) throw Error(payload.error);
      sessionStorage.setItem('authly', payload.token);
      location.reload();
    } catch (error) { toast(error.message); }
  }
  async function usersPage() {
    try {
      const d = await data();
      if (page !== 'users') return;
      $('#content').innerHTML = `<div class="demo-banner">All names, email addresses and requests below are fictional. Console operators control AUTHLY; subjects are only attributes used in simulated decisions. Selecting a subject does not change your session.</div><section class="panel"><h2>Demo console operators</h2><p>Admin manages policies; analyst evaluates and exports; viewer reads only. Local demo switching is not production authentication.</p><div class="scroll"><table class="demo-table"><tr><th>NAME</th><th>WORKSPACE ROLE</th><th>ACTION</th></tr>${d.operators.map(u => `<tr><td>${e(u.name)}</td><td>${pill(u.role)}</td><td>${d.local_login ? `<button class="secondary" data-session="${e(u.id)}">Use demo session</button>` : 'Local login unavailable'}</td></tr>`).join('')}</table></div></section><section class="panel"><h2>Fictional authorization subjects</h2><p>No passwords or login accounts exist for these subjects.</p><div class="scroll"><table class="demo-table"><tr><th>SUBJECT</th><th>DEPARTMENT</th><th>SUBJECT ROLE</th><th>TYPE</th><th></th></tr>${d.subjects.map(u => `<tr><td>${e(u.name)}<small>${e(u.email)}</small><small>${e(u.id)}</small></td><td>${e(u.department)}</td><td>${e(u.role)}</td><td>${e(u.type)}</td><td><button class="secondary" data-subject="${e(u.id)}">Simulate request</button></td></tr>`).join('')}</table></div></section><section class="panel"><h2>Ready-to-run scenarios</h2><p>Expected outcomes assume the initial active policies have not been modified.</p><div class="demo-actions">${d.scenarios.map((s,i) => `<button class="secondary" data-scenario="${i}">${e(s.name)}</button>`).join('')}</div></section>`;
      $$('[data-session]').forEach(b => b.onclick = () => selectSession(b.dataset.session));
      $$('[data-subject]').forEach(b => b.onclick = () => {
        const subject = d.subjects.find(u => u.id === b.dataset.subject);
        restoreDemoContext({context:{subject, resource:{id:'project_atlas',classification:'internal'}, action:'read', environment:{device_trusted:true}}});
      });
      $$('[data-scenario]').forEach(b => b.onclick = () => restoreDemoContext(d.scenarios[Number(b.dataset.scenario)]));
    } catch (error) { toast(error.message); }
  }
  async function simulatorTools() {
    const actions = $('#run')?.closest('.actions');
    const editor = $('#context');
    if (actions && editor) {
      actions.style.cssText = 'justify-content:flex-start;position:sticky;top:0;background:white;padding:10px 0;z-index:2;margin:10px 0';
      editor.parentNode.insertBefore(actions, editor);
      $('#run').textContent = 'Evaluar solicitud / Evaluate request';
    }
    if (!me.demo || me.tenant !== 'acme') return;
    try {
      const d = await data();
      if (page !== 'simulator' || !$('#context')) return;
      const tools = document.createElement('div');
      tools.className = 'demo-actions';
      tools.innerHTML = `<select id="demo-scenario" aria-label="Load a fictional scenario"><option value="">Load fictional scenario...</option>${d.scenarios.map((s,i) => `<option value="${i}">${e(s.name)}</option>`).join('')}</select><button class="secondary" id="demo-directory">View fictional users</button>`;
      $('#context').parentNode.insertBefore(tools, $('#context'));
      $('#demo-scenario').onchange = event => { if (event.target.value !== '') restoreDemoContext(d.scenarios[Number(event.target.value)]); };
      $('#demo-directory').onclick = () => go('users');
    } catch (error) { toast(error.message); }
  }
  render = function() {
    const target = page;
    if (target === 'users') page = 'overview';
    originalRender();
    page = target;
    if (!me) return;
    if (me.demo) {
      const workspace = $('.workspace');
      if (workspace) {
        workspace.textContent = 'AUTHLY Demo';
        const label = document.createElement('small');
        label.textContent = 'Fictional workspace - not an Enterprise plan';
        workspace.append(document.createElement('br'), label);
      }
      const banner = document.createElement('div');
      banner.className = 'demo-banner';
      banner.textContent = 'LOCAL DEMO - Fictional identities and sample data. Your current console role is ' + me.role + '. Subject attributes in requests do not change your login.';
      $('main').insertBefore(banner, $('#content'));
      if (me.tenant === 'acme') {
        const nav = document.createElement('button');
        nav.textContent = 'Fictional users';
        nav.dataset.nav = 'users';
        nav.onclick = () => go('users');
        $('nav').append(nav);
      }
    }
    if (target === 'users') {
      $$('nav button').forEach(b => b.classList.toggle('active', b.dataset.nav === 'users'));
      $('h1').textContent = 'Fictional users and demo sessions';
      $('header span').textContent = 'Workspace / fictional users';
      $('#content').innerHTML = '<p>Loading fictional directory...</p>';
      usersPage();
    }
    if (target === 'simulator') simulatorTools();
  };
  if (me) render();
})();
