(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const state = { role: 'employee', user: null, page: 'dashboard', monitor: null, modelReady: false, modelError: null,
    monitorTimer: null, dashboardTimer: null, adminTimer: null, toastTimer: null };
  const api = async (url, options = {}) => {
    const response = await fetch(url, { credentials: 'same-origin', ...options,
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) } });
    const type = response.headers.get('content-type') || '';
    const body = type.includes('application/json') ? await response.json() : await response.text();
    if (!response.ok) throw new Error(body?.detail || body?.message || `Request failed (${response.status})`);
    return body;
  };
  const esc = (value) => String(value ?? '').replace(/[&<>"']/g, ch => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[ch]));
  const fmt = (value, digits = 1) => Number.isFinite(Number(value)) ? Number(value).toFixed(digits) : '0';

  function toast(message, isError = false) {
    const el = $('#toast'); el.textContent = message; el.classList.toggle('error', isError);
    el.classList.add('show'); clearTimeout(state.toastTimer);
    state.toastTimer = setTimeout(() => el.classList.remove('show'), 3300);
  }

  function setAuthRole(role) {
    state.role = role;
    $$('.role-tab').forEach(btn => btn.classList.toggle('active', btn.dataset.role === role));
    $('#company-wrap').classList.toggle('hidden', role !== 'admin');
    $('#username-wrap').classList.toggle('hidden', role === 'guest');
    $('#password-wrap').classList.toggle('hidden', role === 'guest');
    $('#guest-wrap').classList.toggle('hidden', role !== 'guest');
    $('#auth-title').textContent = role === 'guest' ? 'Continue as a personal user' : 'Sign in to your account';
    $('#auth-subtitle').textContent = role === 'admin' ? 'Choose your company to manage its wellbeing workspace.' :
      role === 'guest' ? 'Explore a personal dashboard with a display name.' : 'Continue to your wellbeing dashboard.';
    $('#company').required = role === 'admin';
    $('#username').required = role !== 'guest'; $('#password').required = role !== 'guest';
    $('#guest-name').required = role === 'guest';
    $('#show-employee-register').classList.toggle('hidden', role !== 'employee');
    $('#show-admin-register').classList.toggle('hidden', role !== 'admin');
    $('#demo-hint').classList.toggle('hidden', role === 'guest');
  }

  async function loadCompanies() {
    try {
      const companies = await api('/api/companies');
      const select = $('#company');
      select.innerHTML = '<option value="">Choose your company</option>' + companies.map(c =>
        `<option value="${esc(c.name)}">${esc(c.name)}</option>`).join('');
    } catch (error) { toast(error.message, true); }
  }

  function showRegister(kind) {
    const panel = $('#register-panel'), form = $('#register-form');
    panel.classList.remove('hidden');
    if (kind === 'employee') {
      $('#register-title').textContent = 'Create employee account';
      form.innerHTML = `
        <label class="field">Display name<input name="display_name" autocomplete="name" required></label>
        <label class="field">Username<input name="username" autocomplete="username" required></label>
        <label class="field">Invite key<input name="invite_key" autocomplete="off" required></label>
        <label class="field">Password<input name="password" type="password" autocomplete="new-password" minlength="8" required></label>
        <label class="field">Confirm password<input name="confirm_password" type="password" autocomplete="new-password" minlength="8" required></label>
        <button class="button primary full" type="submit">Create account</button>`;
    } else {
      $('#register-title').textContent = 'Register company and admin';
      form.innerHTML = `
        <label class="field">Company name<input name="company_name" required></label>
        <label class="field">Admin display name<input name="display_name" autocomplete="name" required></label>
        <label class="field">Admin username<input name="username" autocomplete="username" required></label>
        <label class="field">Password<input name="password" type="password" autocomplete="new-password" minlength="8" required></label>
        <label class="field">Confirm password<input name="confirm_password" type="password" autocomplete="new-password" minlength="8" required></label>
        <button class="button primary full" type="submit">Register company</button>`;
    }
    form.dataset.kind = kind;
    panel.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  async function authSubmit(event) {
    event.preventDefault();
    const button = $('#login-submit'); button.disabled = true;
    try {
      if (state.role === 'guest') {
        const result = await api('/api/guest', { method: 'POST', body: JSON.stringify({ display_name: $('#guest-name').value }) });
        enterApp(result.user); return;
      }
      const result = await api('/api/login', { method: 'POST', body: JSON.stringify({
        role: state.role, username: $('#username').value, password: $('#password').value,
        company_name: $('#company').value
      }) });
      enterApp(result.user);
    } catch (error) { toast(error.message, true); }
    finally { button.disabled = false; }
  }

  async function registerSubmit(event) {
    event.preventDefault();
    const form = event.currentTarget, values = Object.fromEntries(new FormData(form));
    const endpoint = form.dataset.kind === 'employee' ? '/api/register/employee' : '/api/register/admin';
    try {
      const result = await api(endpoint, { method: 'POST', body: JSON.stringify(values) });
      toast(result.message || 'Account created.'); enterApp(result.user);
    } catch (error) { toast(error.message, true); }
  }

  function enterApp(user) {
    state.user = user; state.page = 'dashboard';
    $('#auth-view').classList.add('hidden'); $('#app-view').classList.remove('hidden');
    const name = user.display_name || user.username || 'Personal user';
    $('#user-name').textContent = name; $('#avatar').textContent = name.trim().charAt(0).toUpperCase() || 'U';
    $$('.nav-item').forEach(b => b.classList.remove('hidden'));
    $('#page-title').textContent = user.role === 'admin' ? 'Company Dashboard' : 'My Dashboard';
    renderPage();
    if (user.role === 'admin') state.adminTimer = setInterval(() => { if (state.page === 'dashboard') renderAdmin(); }, 15000);
    else state.dashboardTimer = setInterval(() => { if (state.page === 'dashboard') renderEmployee(); }, 10000);
  }

  async function logout() {
    stopMonitoring(false);
    clearInterval(state.dashboardTimer); clearInterval(state.adminTimer);
    try { await api('/api/logout', { method: 'POST', body: '{}' }); } catch (_) { /* local sign out still proceeds */ }
    state.user = null; $('#app-view').classList.add('hidden'); $('#auth-view').classList.remove('hidden');
    $('#login-form').reset(); setAuthRole('employee'); toast('You have signed out.');
  }

  function setPage(page) {
    if (state.user?.role === 'admin' && page === 'dashboard') page = 'dashboard';
    state.page = page;
    $$('.nav-item').forEach(b => b.classList.toggle('active', b.dataset.page === page));
    $('#page-title').textContent = state.user?.role === 'admin' && page === 'dashboard' ? 'Company Dashboard' :
      ({ dashboard: 'My Dashboard', alerts: 'Alerts', settings: 'Settings' }[page] || 'Dashboard');
    renderPage();
  }

  function renderPage() {
    if (!state.user) return;
    if (state.user.role === 'admin' && state.page === 'dashboard') renderAdmin();
    else if (state.page === 'alerts') renderAlertsPage();
    else if (state.page === 'settings') renderSettings();
    else renderEmployee();
  }

  const riskColor = score => score < 30 ? 'var(--green)' : score < 60 ? 'var(--amber)' : score < 80 ? 'var(--red)' : '#d83e54';
  const riskLevel = score => score < 30 ? 'Low' : score < 60 ? 'Moderate' : score < 80 ? 'High' : 'Critical';
  const dateLabel = value => {
    if (!value) return '—'; const d = new Date(value); return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  };
  function alertMarkup(alerts, compact = false) {
    if (!alerts?.length) return '<div class="empty-state">No alerts right now. You are all caught up.</div>';
    return `<div class="alert-list">${alerts.slice(0, compact ? 4 : 30).map(a => {
      const score = Number(a.risk_score || 0), icon = score >= 80 ? '!' : '↗';
      return `<div class="alert-item"><div class="alert-icon">${icon}</div><div><strong>${esc(a.message || `${riskLevel(score)} risk observed`)}</strong><p>Risk score ${fmt(score)}% · ${esc(riskLevel(score))}</p><div class="alert-time">${esc(dateLabel(a.created_at))}</div></div></div>`;
    }).join('')}</div>`;
  }

  function employeeDashboardMarkup(data) {
    const latest = data.latest || {}, score = Number(latest.risk_score || 0), level = latest.risk_level || riskLevel(score).toLowerCase();
    const features = latest.features || {};
    const active = !!state.monitor;
    const metrics = [
      ['⌨', 'Typing speed', fmt(features.typing_speed_kpm ?? 0, 0), 'kpm'],
      ['⌫', 'Backspace frequency', fmt((features.backspace_freq ?? 0) * 100), '%'],
      ['◷', 'Idle time', fmt(features.idle_time_sec ?? 0, 0), 'sec'],
      ['↻', 'Activity gaps', fmt(features.app_switch_count ?? 0, 0), 'events'],
      ['◴', 'Session duration', fmt(features.session_duration_min ?? 0), 'min'],
      ['◎', 'Risk score', fmt(score), '%']
    ];
    return `
      <div class="welcome-row"><div><h2>Welcome back, ${esc(state.user.display_name || state.user.username || 'there')}</h2><p class="subtle">${esc(state.user.company_name || 'Personal workspace')} · Your wellbeing overview</p></div><div class="button-row"><button class="button ghost export-button">Export</button></div></div>
      <div class="monitor-card"><div class="monitor-copy"><div class="monitor-icon">◉</div><div><strong>${active ? 'Monitoring is active' : state.modelReady ? 'Start a monitoring session' : state.modelError ? 'Model unavailable' : 'Loading existing model'}</strong><p>${state.modelError ? 'The existing model could not be loaded; monitoring is disabled.' : 'Browser activity is measured only while this page is open. No text is saved.'}</p></div></div><button id="monitor-button" class="button ${active ? 'danger' : 'primary'}" ${!active && !state.modelReady ? 'disabled' : ''}>${active ? 'Stop monitoring' : state.modelReady ? 'Start monitoring' : 'Please wait'}</button></div>
      <div class="dashboard-grid"><section class="card risk-card"><p class="section-kicker">CURRENT BURNOUT RISK</p><div class="risk-ring" style="--score:${Math.max(0,Math.min(100,score))*3.6}deg;--ring-color:${riskColor(score)}"><div class="risk-center"><div class="risk-value">${fmt(score)}<small>%</small></div><div class="risk-level" style="color:${riskColor(score)}">${esc(level)}</div></div></div><p class="risk-caption">${latest.recorded_at ? `Last updated ${esc(dateLabel(latest.recorded_at))}` : 'Start monitoring to record your first score'}</p></section>
      <section class="card metric-area"><p class="section-kicker">BEHAVIORAL SIGNALS</p><div class="metric-grid">${metrics.map(m => `<div class="metric-card"><div class="metric-icon">${m[0]}</div><div class="metric-label">${m[1]}</div><div class="metric-value">${m[2]} <span class="metric-unit">${m[3]}</span></div></div>`).join('')}</div></section></div>
      <div class="lower-grid"><section class="card"><div class="card-heading"><h3>7-day burnout trend</h3><span class="subtle">Daily risk history</span></div><div class="chart-wrap"><canvas id="risk-chart" aria-label="Risk score over the last seven days"></canvas>${data.history?.length ? '' : '<div class="chart-empty">Your trend will appear after a monitoring session.</div>'}</div></section>
      <section class="card"><div class="card-heading"><h3>Recent alerts</h3><div class="button-row"><button class="text-button" data-mark-read>Mark read</button><button class="text-button" data-open-page="alerts">View all</button></div></div>${alertMarkup(data.alerts, true)}</section></div>`;
  }

  function drawChart(canvas, records, detail = false) {
    if (!canvas) return;
    const box = canvas.getBoundingClientRect(), dpr = window.devicePixelRatio || 1;
    if (box.width <= 0) return;
    canvas.width = Math.round(box.width * dpr); canvas.height = Math.round(box.height * dpr);
    const ctx = canvas.getContext('2d'); ctx.scale(dpr, dpr);
    const w = box.width, h = box.height, pad = { l: 30, r: 10, t: 12, b: 25 };
    const list = (records || []).map(r => ({ x: new Date(r.recorded_at).getTime(), y: Number(r.risk_score) })).filter(p => Number.isFinite(p.x) && Number.isFinite(p.y));
    ctx.clearRect(0, 0, w, h); ctx.font = '9px DM Sans, sans-serif';
    ctx.strokeStyle = '#26344a'; ctx.fillStyle = '#74839a'; ctx.lineWidth = 1;
    [0, 25, 50, 75, 100].forEach(v => { const y = h - pad.b - (h-pad.t-pad.b)*v/100; ctx.beginPath(); ctx.moveTo(pad.l,y); ctx.lineTo(w-pad.r,y); ctx.stroke(); ctx.fillText(`${v}`,3,y+3); });
    if (list.length < 1) return;
    const min = list[0].x, max = list[list.length-1].x || min+1, span = Math.max(max-min,1);
    const px = x => pad.l + (x-min)/span*(w-pad.l-pad.r), py = y => h-pad.b-(h-pad.t-pad.b)*Math.max(0,Math.min(100,y))/100;
    const gradient = ctx.createLinearGradient(0,pad.t,0,h-pad.b); gradient.addColorStop(0,'#8257ed42'); gradient.addColorStop(1,'#8257ed00');
    ctx.beginPath(); list.forEach((p,i) => i ? ctx.lineTo(px(p.x),py(p.y)) : ctx.moveTo(px(p.x),py(p.y)));
    ctx.lineTo(px(list[list.length-1].x),h-pad.b); ctx.lineTo(px(list[0].x),h-pad.b); ctx.closePath(); ctx.fillStyle=gradient; ctx.fill();
    ctx.beginPath(); list.forEach((p,i) => i ? ctx.lineTo(px(p.x),py(p.y)) : ctx.moveTo(px(p.x),py(p.y)));
    ctx.strokeStyle='#9a7aff';ctx.lineWidth=2;ctx.stroke();
    list.forEach(p=>{ctx.beginPath();ctx.arc(px(p.x),py(p.y),2.5,0,Math.PI*2);ctx.fillStyle='#c1adff';ctx.fill()});
    const start = new Date(min), end = new Date(max);
    ctx.fillStyle='#74839a';ctx.fillText(start.toLocaleDateString([], {month:'short',day:'numeric'}),pad.l,h-5);
    const label=end.toLocaleDateString([], {month:'short',day:'numeric'});ctx.fillText(label,Math.max(pad.l,w-pad.r-ctx.measureText(label).width),h-5);
  }

  async function renderEmployee() {
    if (!state.user || state.user.role === 'admin') return;
    try {
      const data = await api('/api/dashboard');
      $('#page-content').innerHTML = employeeDashboardMarkup(data);
      drawChart($('#risk-chart'), data.history);
      $('#monitor-button')?.addEventListener('click', () => state.monitor ? stopMonitoring() : startMonitoring());
      $('[data-open-page="alerts"]')?.addEventListener('click', () => setPage('alerts'));
      $('[data-mark-read]')?.addEventListener('click', async () => { try { await api('/api/alerts/read',{method:'POST',body:'{}'}); toast('Alerts marked as read.'); renderEmployee(); } catch(e) { toast(e.message,true); } });
    } catch (error) { handleApiError(error); }
  }

  async function renderAdmin() {
    if (!state.user || state.user.role !== 'admin') return;
    try {
      const [summary, employees] = await Promise.all([api('/api/admin/summary'), api('/api/admin/employees')]);
      $('#page-content').innerHTML = `
        <div class="welcome-row"><div><h2>${esc(state.user.company_name || 'Company')} overview</h2><p class="subtle">Workplace wellbeing summary and employee risk history.</p></div><div class="button-row"><button id="invite-button" class="button primary">＋ Generate invite key</button><button class="button ghost export-button">Export</button><button id="refresh-admin" class="button ghost" aria-label="Refresh">↻</button></div></div>
        <div class="admin-summary">
          <div class="card summary-card"><div class="summary-icon">♙</div><div><div class="summary-label">Total employees</div><div class="summary-value">${summary.total || 0}</div></div></div>
          <div class="card summary-card"><div class="summary-icon">◉</div><div><div class="summary-label">Average risk score</div><div class="summary-value">${fmt(summary.avg_risk || 0)}%</div></div></div>
          <div class="card summary-card"><div class="summary-icon">↗</div><div><div class="summary-label">Elevated risk</div><div class="summary-value">${summary.high_risk || 0}</div></div></div>
          <div class="card summary-card"><div class="summary-icon">✓</div><div><div class="summary-label">Low risk</div><div class="summary-value">${summary.low_risk || 0}</div></div></div>
        </div>
        <section class="card"><div class="card-heading"><div><h3>Employee overview</h3><p class="subtle">Select an employee to see their seven-day risk trend.</p></div><span class="risk-badge">${employees.length} ${employees.length === 1 ? 'employee' : 'employees'}</span></div>
          <div class="table-wrap"><table class="employee-table"><thead><tr><th>EMPLOYEE</th><th>USERNAME</th><th>RISK LEVEL</th><th>SCORE</th><th>LAST ACTIVE</th><th>DETAILS</th></tr></thead><tbody>${employees.length ? employees.map(emp => {
            const score = Number(emp.risk_score || 0), level = emp.risk_level || 'unknown';
            return `<tr><td>${esc(emp.display_name || emp.username)}</td><td>${esc(emp.username)}</td><td><span class="risk-badge ${esc(level)}">${esc(level)}</span></td><td>${emp.risk_score == null ? '—' : `${fmt(score)}%`}</td><td>${esc(dateLabel(emp.last_login))}</td><td><button class="button ghost small" data-employee="${Number(emp.id)}" data-name="${esc(emp.display_name || emp.username)}" data-username="${esc(emp.username)}" data-last-login="${esc(emp.last_login ? dateLabel(emp.last_login) : 'Never')}" data-level="${esc(level)}" data-score="${score}">View</button></td></tr>`;
          }).join('') : '<tr><td colspan="6"><div class="empty-state">No employees registered yet. Generate an invite key to get started.</div></td></tr>'}</tbody></table></div></section>`;
      $('#invite-button').addEventListener('click', generateInvite);
      $('#refresh-admin').addEventListener('click', renderAdmin);
      $$('[data-employee]').forEach(btn => btn.addEventListener('click', () => showEmployee({
        id:Number(btn.dataset.employee),name:btn.dataset.name,username:btn.dataset.username,
        lastLogin:btn.dataset.lastLogin,level:btn.dataset.level,score:Number(btn.dataset.score)
      })));
    } catch (error) { handleApiError(error); }
  }

  async function showEmployee(employee) {
    const {id,name,username,lastLogin,level,score}=employee;
    $('#detail-name').textContent = name;
    $('#detail-content').innerHTML = `<div class="detail-stats"><div class="detail-stat"><strong>${esc(lastLogin || 'Never')}</strong><span>Last login</span></div><div class="detail-stat"><strong>${esc(username || '—')}</strong><span>Username</span></div><div class="detail-stat"><strong>${esc((level || 'unknown').toUpperCase())}</strong><span>Risk level</span></div><div class="detail-stat"><strong>${fmt(score)}%</strong><span>Risk score</span></div></div><div class="empty-state">Loading employee history…</div>`;
    $('#detail-dialog').showModal();
    try {
      const records = await api(`/api/admin/employees/${id}/history`);
      $('#detail-content').innerHTML = `<div class="detail-stats"><div class="detail-stat"><strong>${esc(lastLogin || 'Never')}</strong><span>Last login</span></div><div class="detail-stat"><strong>${esc(username || '—')}</strong><span>Username</span></div><div class="detail-stat"><strong>${esc((level || 'unknown').toUpperCase())}</strong><span>Risk level</span></div><div class="detail-stat"><strong>${fmt(score)}%</strong><span>Risk score</span></div></div><section class="card"><div class="card-heading"><h3>7-day risk trend</h3><span class="subtle">${records.length} records</span></div><div class="chart-wrap detail-chart"><canvas id="detail-chart"></canvas>${records.length ? '' : '<div class="chart-empty">No risk history recorded yet.</div>'}</div></section><section class="card section-gap"><h3>Recent risk readings</h3>${records.length ? `<div class="table-wrap"><table class="employee-table"><thead><tr><th>TIME</th><th>SCORE</th><th>LEVEL</th></tr></thead><tbody>${records.slice(-10).reverse().map(r => `<tr><td>${esc(dateLabel(r.recorded_at))}</td><td>${fmt(r.risk_score)}%</td><td>${esc(r.risk_level)}</td></tr>`).join('')}</tbody></table></div>` : '<p class="subtle">Risk readings appear when the employee starts monitoring.</p>'}</section>`;
      drawChart($('#detail-chart'), records, true);
    } catch (error) { $('#detail-content').innerHTML = `<div class="empty-state">${esc(error.message)}</div>`; }
  }

  async function generateInvite() {
    try {
      const result = await api('/api/admin/invites', { method: 'POST', body: '{}' });
      try { await navigator.clipboard.writeText(result.invite_key); toast(`Invite copied: ${result.invite_key}`); }
      catch (_) { window.prompt('Copy this employee invite key (expires in 7 days):', result.invite_key); }
    } catch (error) { toast(error.message, true); }
  }

  async function renderAlertsPage() {
    try {
      const alerts = await api('/api/alerts');
      $('#page-content').innerHTML = `<div class="welcome-row"><div><h2>Alerts & notifications</h2><p class="subtle">Risk alerts for your account.</p></div><div class="button-row"><button id="enable-notifications" class="button ghost">Enable browser notifications</button><button id="refresh-alerts" class="button ghost">Refresh</button><button id="mark-read" class="button primary">Mark all read</button></div></div><section class="card">${alertMarkup(alerts)}</section>`;
      $('#refresh-alerts').addEventListener('click',renderAlertsPage);
      $('#mark-read').addEventListener('click', async () => { try { await api('/api/alerts/read', { method: 'POST', body: '{}' }); toast('Alerts marked as read.'); renderAlertsPage(); } catch (e) { toast(e.message,true); } });
      $('#enable-notifications').addEventListener('click', async () => {
        if (!('Notification' in window)) return toast('This browser does not support notifications.', true);
        const permission = await Notification.requestPermission();
        toast(permission === 'granted' ? 'Browser notifications are enabled.' : 'Notification permission was not granted.', permission !== 'granted');
      });
    } catch (error) { handleApiError(error); }
  }

  function renderSettings() {
    const user = state.user;
    $('#page-content').innerHTML = `<div class="welcome-row"><div><h2>Settings & account</h2><p class="subtle">Account details and monitoring information.</p></div></div><div class="settings-grid"><section class="card"><h3>Account</h3><div class="settings-row"><span>Display name</span><span>${esc(user.display_name || '—')}</span></div><div class="settings-row"><span>Username</span><span>${esc(user.username || 'Personal user')}</span></div><div class="settings-row"><span>Role</span><span>${esc(user.role)}</span></div><div class="settings-row"><span>Company</span><span>${esc(user.company_name || 'Personal / Guest')}</span></div><div class="settings-row"><span>App version</span><span>BurnoutShield 2.0.0</span></div></section><section class="card"><h3>Browser monitoring</h3><div class="privacy-callout"><strong>Monitoring scope</strong><br>Signals are collected only after you start monitoring and only from activity visible to this browser page. The browser does not read key text, passwords, or activity in other apps. The existing model and nine-feature prediction logic are used.</div><p class="subtle section-gap">Risk scores are saved to the same SQLite-backed history used by the desktop application.</p></section></div>`;
  }

  function buildMonitor() {
    return { started: Date.now(), keys: 0, backspaces: 0, errors: 0, pressed: new Map(),
      dwell: [], flights: [], lastRelease: null, lastActivity: null, idle: [], switches: 0,
      mouse: [], lastScore: null, notifyLast: 0 };
  }
  function registerActivity(event) {
    const m = state.monitor; if (!m) return;
    const now = performance.now();
    if (m.lastActivity !== null) {
      const gap = (now - m.lastActivity) / 1000;
      if (gap >= 2) { m.idle.push(gap); m.switches += 1; if (m.idle.length > 200) m.idle.shift(); }
    }
    m.lastActivity = now;
    if (event?.type === 'mousemove') {
      const dpr = window.devicePixelRatio || 1;
      m.mouse.push([(window.screenX + event.clientX) * dpr, (window.screenY + event.clientY) * dpr, now / 1000]);
      if (m.mouse.length > 300) m.mouse.shift();
    }
  }
  function keyDown(event) {
    if (!state.monitor || event.target?.type === 'password') return;
    registerActivity(event); const m = state.monitor; m.keys += 1;
    const code = event.code || event.key;
    if (code === 'Backspace') { m.backspaces += 1; m.errors += 1; }
    m.pressed.set(code, performance.now());
  }
  function keyUp(event) {
    if (!state.monitor || event.target?.type === 'password') return;
    const m = state.monitor, now = performance.now(), code = event.code || event.key;
    if (m.pressed.has(code)) { m.dwell.push(Math.max(10, Math.min(2000, now - m.pressed.get(code)))); if (m.dwell.length > 500) m.dwell.shift(); m.pressed.delete(code); }
    if (m.lastRelease !== null) { m.flights.push(Math.max(0, Math.min(5000, now - m.lastRelease))); if (m.flights.length > 500) m.flights.shift(); }
    m.lastRelease = now;
  }
  function mean(values) { return values.length ? values.reduce((a,b)=>a+b,0)/values.length : 0; }
  function std(values) { const avg=mean(values); return Math.sqrt(mean(values.map(v=>(v-avg)**2))); }
  function monitorFeatures() {
    const m = state.monitor, minutes = Math.max((Date.now()-m.started)/60000,0.01), velocities=[];
    for (let i=1;i<m.mouse.length;i++) { const [x1,y1,t1]=m.mouse[i-1], [x2,y2,t2]=m.mouse[i]; const dt=t2-t1; if (dt>0) velocities.push(Math.hypot(x2-x1,y2-y1)/dt); }
    const averageDwell = m.dwell.length ? mean(m.dwell) : 250;
    const flightStd = m.flights.length > 1 ? std(m.flights) : 120;
    const avgVelocity=mean(velocities), velocityVar=velocities.length ? mean(velocities.map(v=>(v-avgVelocity)**2)) : 1.2;
    return {
      typing_speed_kpm: Number((m.keys/minutes).toFixed(2)),
      backspace_freq: Number((m.backspaces/Math.max(m.keys,1)).toFixed(4)),
      idle_time_sec: Number(m.idle.reduce((a,b)=>a+b,0).toFixed(1)),
      app_switch_count: m.switches,
      session_duration_min: Number(minutes.toFixed(2)),
      dwell_time_mean: Number(averageDwell.toFixed(2)),
      flight_time_std: Number(flightStd.toFixed(2)),
      error_rate: Number(Math.min(1,m.errors/Math.max(m.keys,1)).toFixed(4)),
      mouse_velocity_var: Number(velocityVar.toFixed(4))
    };
  }
  async function monitorTick() {
    if (!state.monitor) return;
    const features=monitorFeatures();
    try {
      const result=await api('/api/monitoring/predict',{method:'POST',body:JSON.stringify({features})});
      const monitor=state.monitor, score=Number(result.risk_score);
      if (monitor) monitor.lastScore=score;
      const highNotice=score>=80 && monitor && score-monitor.notifyLast>5;
      const moderateNotice=score>=60 && monitor && monitor.notifyLast<60;
      if ((highNotice || moderateNotice) && 'Notification' in window && Notification.permission==='granted') {
        new Notification(highNotice?'⚠️ High Burnout Risk!':'🟡 Moderate Burnout',{body:highNotice?`Risk at ${fmt(score,0)}%. Please take an immediate break.`:`Risk at ${fmt(score,0)}%. Consider a short break.`});
        monitor.notifyLast=score;
      }
      if (state.page==='dashboard') renderEmployee();
    } catch(error) { if (error.message.includes('session')) { handleApiError(error); stopMonitoring(false); } else toast(error.message,true); }
  }
  function startMonitoring() {
    if (state.user?.role === 'admin' || state.monitor) return;
    state.monitor=buildMonitor();
    window.addEventListener('keydown',keyDown,true); window.addEventListener('keyup',keyUp,true);
    window.addEventListener('mousemove',registerActivity,true);
    monitorTick(); state.monitorTimer=setInterval(monitorTick,5000);
    renderEmployee(); toast('Monitoring started for this browser page.');
  }
  function stopMonitoring(showToast = true) {
    if (!state.monitor) return;
    clearInterval(state.monitorTimer); state.monitorTimer=null;
    window.removeEventListener('keydown',keyDown,true); window.removeEventListener('keyup',keyUp,true);
    window.removeEventListener('mousemove',registerActivity,true); state.monitor=null;
    if (state.user?.role !== 'admin' && state.page === 'dashboard') renderEmployee();
    if (showToast) toast('Monitoring stopped.');
  }

  function exportMenu() {
    $('#export-dialog').showModal();
  }
  function handleApiError(error) {
    if (/session|sign in/i.test(error.message)) { stopMonitoring(false); $('#app-view').classList.add('hidden'); $('#auth-view').classList.remove('hidden'); state.user=null; }
    toast(error.message,true);
  }

  document.addEventListener('click', event => { if (event.target.closest('.export-button')) exportMenu(); });
  $$('.role-tab').forEach(button => button.addEventListener('click', () => {
    setAuthRole(button.dataset.role); if (button.dataset.role === 'admin') loadCompanies();
  }));
  $('#login-form').addEventListener('submit',authSubmit);
  $('#show-employee-register').addEventListener('click',()=>showRegister('employee'));
  $('#show-admin-register').addEventListener('click',()=>showRegister('admin'));
  $('#register-form').addEventListener('submit',registerSubmit);
  $('#close-register').addEventListener('click',()=>$('#register-panel').classList.add('hidden'));
  $('#logout-button').addEventListener('click',logout);
  $('#close-detail').addEventListener('click',()=>$('#detail-dialog').close());
  $('#close-export').addEventListener('click',()=>$('#export-dialog').close());
  $('#export-csv').addEventListener('click',()=>{ $('#export-dialog').close(); window.location.href='/api/export.csv'; });
  $('#export-html').addEventListener('click',()=>{ $('#export-dialog').close(); window.location.href='/api/export.html'; });
  $$('.nav-item').forEach(button=>button.addEventListener('click',()=>setPage(button.dataset.page)));
  window.addEventListener('resize',()=>{ if(state.page==='dashboard'&&state.user?.role!=='admin') $('#risk-chart')&&renderEmployee(); });
  window.addEventListener('beforeunload',()=>{ clearInterval(state.monitorTimer); });

  async function init() {
    try { const data=await api('/api/me'); enterApp(data.user); }
    catch (_) { $('#auth-view').classList.remove('hidden'); $('#app-view').classList.add('hidden'); }
    const pollModel = async () => {
      const status = await api('/api/status').catch(()=>null);
      if (!status) return;
      const becameReady = !state.modelReady && status.model_ready;
      state.modelReady = !!status.model_ready; state.modelError = status.model_error || null;
      if (becameReady && state.user?.role !== 'admin' && state.page === 'dashboard') renderEmployee();
      if (becameReady) toast('The existing model is ready.');
      if (!state.modelReady && !state.modelError) setTimeout(pollModel,1500);
    };
    pollModel();
  }
  setAuthRole('employee'); init();
})();
