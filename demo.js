/* Workspace UI extension. Authentication restrictions remain server-side. */
(() => {
  let directory;
  const baseRender = render;
  const style = document.createElement('style');
  style.textContent = '.user-tools{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}.user-tools select{max-width:100%}.user-table td{white-space:normal}.user-table small{overflow-wrap:anywhere}.account-actions{display:flex;gap:15px;flex-wrap:wrap}.current-user{font-size:10px;color:#249379}.users-summary{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 20px}.users-summary span{border:1px solid #e4eaf2;background:white;padding:10px 14px;border-radius:6px;color:#8191a6;font-size:12px}';
  document.head.append(style);
  const roleName = role => ({admin:'Administrador',analyst:'Analista',viewer:'Solo lectura'}[role] || role);

  async function data() {
    if (!directory) directory = await api('demo-data');
    return directory;
  }
  function loadRequest(scenario) {
    context = JSON.stringify(scenario.context, null, 2);
    result = undefined;
    go('simulator');
    if (analyst()) run();
  }
  async function switchUser(user) {
    if (!confirm('Cambiar de usuario a ' + user.name + '?')) return;
    try {
      const response = await fetch('/api/demo-login', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({id:user.id})});
      const payload = await response.json();
      if (!response.ok) throw Error(payload.error);
      sessionStorage.setItem('authly', payload.token);
      location.reload();
    } catch (error) { toast(error.message); }
  }
  async function usersPage() {
    try {
      const d = await data();
      if (page !== 'users') return;
      $('#content').innerHTML = `<div class="users-summary"><span>${d.operators.length} usuarios del workspace</span><span>${d.subjects.length} sujetos de autorizacion</span><span>${d.scenarios.length} solicitudes guardadas</span></div><section class="panel"><h2>Usuarios del workspace</h2><p>Los permisos del workspace determinan quien puede gestionar politicas, evaluar solicitudes o consultar auditoria.</p><div class="scroll"><table class="user-table"><tr><th>NOMBRE</th><th>PERMISO EN AUTHLY</th><th>SESION</th><th></th></tr>${d.operators.map(u => {
        const current = me.name === u.name && me.role === u.role;
        return `<tr><td>${e(u.name)}</td><td>${e(roleName(u.role))}</td><td>${current ? '<span class="current-user">Sesion actual</span>' : 'Disponible'}</td><td>${current ? '' : d.local_login ? `<button class="secondary" data-session="${e(u.id)}">Cambiar usuario</button>` : '<span class="muted">Cambio de sesion no disponible</span>'}</td></tr>`;
      }).join('')}</table></div></section><section class="panel"><h2>Directorio de sujetos</h2><p>Selecciona una identidad para evaluar sus atributos. Esto no cambia tu sesion de AUTHLY.</p><div class="scroll"><table class="user-table"><tr><th>IDENTIDAD</th><th>DEPARTAMENTO</th><th>ROL DEL SUJETO</th><th>TIPO</th><th></th></tr>${d.subjects.map(u => `<tr><td>${e(u.name)}<small>${e(u.email)}</small><small>${e(u.id)}</small></td><td>${e(u.department)}</td><td>${e(u.role)}</td><td>${e(u.type)}</td><td><button class="secondary" data-subject="${e(u.id)}">Evaluar acceso</button></td></tr>`).join('')}</table></div></section><section class="panel"><h2>Solicitudes guardadas</h2><p>Carga una solicitud y consulta la decision de tus politicas activas.</p><div class="user-tools">${d.scenarios.map((s,i) => `<button class="secondary" data-scenario="${i}">${e(s.name)}</button>`).join('')}</div></section>`;
      $$('[data-session]').forEach(button => button.onclick = () => switchUser(d.operators.find(u => u.id === button.dataset.session)));
      $$('[data-subject]').forEach(button => button.onclick = () => {
        const subject = d.subjects.find(u => u.id === button.dataset.subject);
        loadRequest({context:{subject,resource:{id:'project_atlas',classification:'internal'},action:'read',environment:{device_trusted:true}}});
      });
      $$('[data-scenario]').forEach(button => button.onclick = () => loadRequest(d.scenarios[Number(button.dataset.scenario)]));
    } catch (error) { toast(error.message); }
  }
  async function simulatorTools() {
    const actions = $('#run')?.closest('.actions');
    const editor = $('#context');
    if (actions && editor) {
      actions.style.cssText = 'justify-content:flex-start;position:sticky;top:0;background:white;padding:10px 0;z-index:2;margin:10px 0';
      editor.parentNode.insertBefore(actions, editor);
      $('#run').textContent = 'Evaluar solicitud';
    }
    if (!me.demo || me.tenant !== 'acme') return;
    try {
      const d = await data();
      if (page !== 'simulator' || !$('#context')) return;
      const tools = document.createElement('div');
      tools.className = 'user-tools';
      tools.innerHTML = `<select id="saved-request" aria-label="Cargar solicitud guardada"><option value="">Cargar solicitud guardada...</option>${d.scenarios.map((s,i) => `<option value="${i}">${e(s.name)}</option>`).join('')}</select><button class="secondary" id="open-users">Ver usuarios</button>`;
      $('#context').parentNode.insertBefore(tools, $('#context'));
      $('#saved-request').onchange = event => { if (event.target.value !== '') loadRequest(d.scenarios[Number(event.target.value)]); };
      $('#open-users').onclick = () => go('users');
    } catch (error) { toast(error.message); }
  }
  render = function() {
    const target = page;
    if (target === 'users') page = 'overview';
    baseRender();
    page = target;
    if (!me) return;
    const workspace = $('.workspace');
    if (workspace) {
      workspace.textContent = me.demo && me.tenant === 'acme' ? 'AUTHLY' : me.tenant;
      const label = document.createElement('small');
      label.textContent = 'Workspace';
      workspace.append(document.createElement('br'), label);
    }
    const profile = $('.profile');
    if (profile) {
      profile.innerHTML = `<strong>${e(me.name)}</strong><br>${e(roleName(me.role))}<div class="account-actions">${me.demo && me.tenant === 'acme' ? '<button id="switch-account">Cambiar usuario</button>' : ''}<button id="disconnect">Cerrar sesion</button></div>`;
      $('#switch-account')?.addEventListener('click', () => go('users'));
      $('#disconnect').onclick = () => { token='';me=null;directory=undefined;sessionStorage.removeItem('authly');login(); };
    }
    if (me.demo && me.tenant === 'acme') {
      const nav = document.createElement('button');
      nav.textContent = 'Usuarios';
      nav.dataset.nav = 'users';
      nav.onclick = () => go('users');
      $('nav').append(nav);
    }
    if (target === 'users') {
      $$('nav button').forEach(button => button.classList.toggle('active', button.dataset.nav === 'users'));
      $('h1').textContent = 'Usuarios y permisos';
      $('.heading p').textContent = 'Consulta las identidades del workspace y evalua sus permisos de acceso.';
      $('header span').textContent = 'Workspace / Usuarios';
      $('#content').innerHTML = '<p>Cargando usuarios...</p>';
      usersPage();
    }
    if (target === 'simulator') simulatorTools();
  };
  if (me) render();
})();
