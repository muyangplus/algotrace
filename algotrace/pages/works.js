'use strict';
// 选题、发布题目、创建比赛、算衡。在 app.js 之前载入，用到的小部件在那里。
// 一个 kit 是页面上的一块：选好的题、填的内容、正在走的一步。换页再回来还在，刷新后清空。
const kits = {}, oj = { sites: null, places: {}, logins: {}, exams: null, error: '' };
const WEB = u => /^https?:\/\//.test(u || '') ? esc(u) : '';
const sleep = ms => new Promise(r => setTimeout(r, ms));
// 后台的事做完才返回；say 收到最近一行进度
async function run(path, body, say) {
  const { job } = await api(path, body);
  for (let wait = 150; ; wait = Math.min(wait * 1.4, 1000)) {
    const j = await api('/api/works/job?id=' + job);
    if (!j.running) { if (j.error) throw Error(j.error); return j.result }
    say?.(j.lines.at(-1) || '');
    await sleep(wait);
  }
}
const kit = (key, render) => { const k = kits[key] ||= { key, form: {} }; k.render = render; return `<div data-kit="${esc(key)}">${render(k)}</div>` };
const paint = k => { const box = [...document.querySelectorAll('[data-kit]')].find(x => x.dataset.kit === k.key); if (box) box.innerHTML = k.render(k) };
// 内容变了，预演就作废；正在执行的不能动
const drop = k => { if (!k.flow?.writing) k.flow = null };
const paintAll = () => Object.values(kits).forEach(paint);
const canPick = W => W.ready && W.folder && W.can.publish && W.can.pick;
const nudge = W => `<p class="hint">${!W.ready ? '安装算砚后，可以在此直接选题和发布。' : !W.folder ? '选择题目文件夹后，可以在此直接选题和发布。' : `当前的算砚 ${esc(W.version)} 不支持在此发布，请更新。`}<a href="${link('problems')}">${!W.ready ? '安装算砚' : !W.folder ? '选择题目文件夹' : '更新算砚'}</a></p>`;

// ── 选题 ──
const cond = g => `${g.topic} ${g.count} 道${g.max ? '，' + level(g.min, g.max) : ''}`;
async function fill(k, groups) {
  k.groups = groups; k.picks = null; k.error = ''; drop(k);
  try { k.picks = await run('/api/works/pick', { groups }) } catch (e) { k.error = e.message }
  paint(k);
}
// 条件变了才重新选；选题是随机的，换页再回来不能变
function ensure(k, groups) {
  const now = JSON.stringify(groups);
  if (k.want !== now) { k.want = now; if (groups.length) fill(k, groups) }
}
const isOut = (q, W) => q.published.some(p => p.connection === W.site && String(p.place ?? '') === W.place);
const outTag = (q, W) => isOut(q, W) ? '<span class="tag up">已在 OJ</span>' : '<span class="tag w">未发布</span>';
const lack = p => p.missing ? `<span class="hint">题库缺少 ${p.missing} 道${p.skipped.used ? `，${p.skipped.used} 道已用于其他比赛计划` : p.skipped.unfinished ? `，${p.skipped.unfinished} 道资料不齐全` : ''}。<a href="${link('problems')}">前往出题</a></span>` : '';
const shown = (k, i, W) => k.error ? `<p class="hint">选题失败：${esc(k.error)} <button class="lk" data-do="repick" data-key="${esc(k.key)}">重试</button></p>` : !k.picks ? '<p class="hint">正在选题…</p>' : `<p style="margin-top:6px">${k.picks[i].problems.map(q => `<span class="pq"><b>${esc(q.title)}</b> <span class="hint">难度 ${q.difficulty ?? '未填写'}</span> ${outTag(q, W)}</span>`).join('')} ${lack(k.picks[i])}</p>`;

// ── 发布到哪里 ──
async function loadSites() {
  oj.sites = []; oj.error = '';
  try { oj.sites = await run('/api/works/sites', {}) } catch (e) { oj.error = e.message }
  oj.loaded = true; paintAll();
}
const ojs = () => (oj.sites || []).filter(s => s.oj !== 'syncoj');
function where(k, W) {
  if (!oj.sites) loadSites();
  if (!oj.loaded) return '<p class="hint">正在读取站点…</p>';
  const L = ojs(), s = L.find(s => s.id === W.site) || L.find(s => s.active) || L[0], P = s && oj.places[s.id];
  if (oj.error) return `<p class="hint">${esc(oj.error)} <button class="lk" data-do="sites">重试</button></p>`;
  if (!s) return `<p class="hint">算砚中没有站点连接。请在<a href="${link('problems')}">题目</a>页面的「OJ」中添加，然后 <button class="lk" data-do="sites">重新读取</button></p>`;
  if (s.id !== W.site) { W.site = s.id; W.place = '' }
  return `<div class="set"><label>发布到 <select data-change="site">${L.map(x => `<option value="${esc(x.id)}" ${x === s ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>${!s.places ? '' : P?.list ? `<label>${s.oj === 'hoj' ? '团队' : '域'} <select data-change="place"><option value="">${s.oj === 'hoj' ? '全站' : '站点连接中填写的域'}</option>${P.list.map(x => `<option value="${esc(x.id)}" ${String(x.id) === W.place ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label>` : `${W.place ? `<span>${s.oj === 'hoj' ? '团队' : '域'} ${esc(W.place)}</span>` : ''}<button class="lk" data-do="places" data-id="${esc(s.id)}">${P?.busy ? '正在读取…' : `选择${s.oj === 'hoj' ? '团队' : '域'}`}</button>`}</div>${P?.login ? loginForm(k, P, 'places', s.id) : P?.error ? `<p class="hint">${esc(P.error)}</p>` : ''}`;
}
async function loadPlaces(id, login) {
  const P = oj.places[id] = { busy: true }; paintAll();
  if (login) oj.logins[id] = login;
  try { const r = await run('/api/works/places', { site: id, ...oj.logins[id] }); if (r.state === 'login') { delete oj.logins[id]; P.login = true; Object.assign(P, { token: r.token, message: r.message }) } else P.list = r.places } catch (e) { P.error = e.message }
  P.busy = false; paintAll();
}
const loginForm = (k, v, form, id = '') => `<form data-form="${form}" data-key="${esc(k.key)}" data-id="${esc(id)}" class="set" style="margin-top:10px">${v.message ? `<p class="warnb" role="alert" style="flex:1 0 100%;margin:0">${esc(v.message)}</p>` : ''}<label>${v.token ? '算衡的访问令牌' : '该站点的登录密码'} <input type="password" name="secret" required autocomplete="off"></label><button class="btn go">继续</button><span class="hint">仅用于算砚登录，算迹不保存，关闭页面后需要重新输入。</span></form>`;

// ── 先预演，确认后才执行 ──
// 站点和团队的名称在开始时记下，之后换了选择，显示的仍是真正要改的那个
function target(site, place) {
  const s = (oj.sites || []).find(s => s.id === site); if (!s) return '';
  const p = oj.places[site]?.list?.find(x => String(x.id) === place)?.name || place;
  return esc(s.name) + (p ? `的「${esc(p)}」` : s.oj === 'hoj' ? '（全站）' : '');
}
async function step(k, path, body, o = {}) {
  if (k.flow?.writing) return;
  const site = body.site, f = k.flow = { busy: true, to: target(site, body.place), line: '正在预演', o, again: login => { if (login) oj.logins[site] = login; return step(k, path, body, o) } };
  paint(k);
  try { f.view = await run(path, { ...body, ...(site && oj.logins[site]) }, t => { if (t) { f.line = t; paint(k) } }) } catch (e) { f.error = e.message }
  f.busy = false;
  if (k.flow !== f) return;       // 预演时改了内容，这次的结果不再用
  if (f.view?.state === 'login') delete oj.logins[site];
  if (f.view?.plan) k.plan = f.view.plan;
  if (f.view?.state === 'nothing' && o.next) return o.next(f.view);
  paint(k);
}
async function agree(k) {
  const f = k.flow, code = f.view.code;
  Object.assign(f, { busy: true, writing: true, line: '正在执行，请勿关闭算迹', error: '' }); paint(k);
  try { f.view = await run('/api/works/confirm', { code }, t => { if (t) { f.line = t; paint(k) } }) } catch (e) { f.view = null; f.error = e.message }
  f.busy = f.writing = false;
  if (f.view?.state === 'done') { await f.o.done?.(f.view); if (f.o.next) return f.o.next(f.view) }
  paint(k);
}
addEventListener('beforeunload', e => { if (Object.values(kits).some(k => k.flow?.writing)) e.preventDefault() });
const DONE = { ok: '已发布', same: '无需发布', failed: '失败', 'not-run': '未执行' };
const STATE_TAG = { create: 'up', update: 'w', same: '', blocked: 'down' };
const itemRow = (x, names) => row(`<b>${esc(names[x.problem] || x.problem)}</b>${names[x.problem] ? `<span class="hint">${esc(x.problem)}</span>` : ''}<span class="tag ${x.status === 'failed' ? 'down' : STATE_TAG[x.change]}">${x.status ? DONE[x.status] : esc(x.label)}</span>${x.pid ? `<span class="hint">题号 ${esc(x.pid)}</span>` : x.change === 'create' && !x.status ? '<span class="hint">题号由 OJ 决定</span>' : ''}${x.change === 'blocked' || x.status === 'failed' ? `<span>${esc(x.message)}</span>` : ''}${x.notes.length ? `<ul class="hint" style="flex:1 0 100%">${x.notes.slice(0, 8).map(t => `<li>· ${esc(t)}</li>`).join('')}${x.notes.length > 8 ? `<li>· 另有 ${x.notes.length - 8} 处</li>` : ''}</ul>` : ''}`);
function flow(k) {
  const f = k.flow, v = f?.view, key = esc(k.key); if (!f) return '';
  const box = (title, inner, acts = '') => `<div class="warnb wk" role="status"><b>${title}</b>${inner}${acts ? `<div class="acts">${acts}</div>` : ''}</div>`;
  const close = t => `<button class="btn" data-do="flow-close" data-key="${key}">${t}</button>`, again = `<button class="btn" data-do="flow-again" data-key="${key}">重新预演</button>`;
  if (f.busy) return box(esc(f.line) + '…', '');
  if (f.error) return box('操作失败', `<p style="white-space:pre-wrap">${esc(f.error)}</p>`, again + close('关闭'));
  if (v.state === 'login') return box('需要登录', loginForm(k, v, 'flow-login'), close('取消'));
  const names = Object.fromEntries((k.picks || []).flatMap(g => g.problems.map(q => [q.dir, q.title])));
  const items = v.items ? `<ul class="rows">${v.items.map(x => itemRow(x, names)).join('')}</ul>` : v.problems?.length ? `<ul class="rows">${v.problems.map(p => row(`<b>${esc(p.pid)}</b><span>${esc(names[p.problem] || p.problem)}</span>${p.published ? '' : '<span class="tag w">无发布记录，请确认该题已在 OJ 上</span>'}`)).join('')}</ul>` : '';
  const warn = (v.warnings || []).map(t => `<p>注意：${esc(t)}</p>`).join('');
  if (v.state === 'preview') return box(`${v.changed ? '内容有变化，请重新核对。' : ''}${f.o.title?.(f.to) || `将发布到${f.to}`}`, (f.o.about ? `<p>${f.o.about}</p>` : '') + items + warn + `<p class="hint">以上为预演结果，尚未执行。${v.items ? '新建的题目默认隐藏。' : v.code && !v.items && !v.problems?.length ? esc(v.message) : ''}</p>`, `<button class="btn go" data-do="agree" data-key="${key}">${f.o.button || '确认发布'}</button>` + close('取消'));
  if (v.state === 'blocked') return box('部分题目无法发布，未执行任何操作', items, again + close('关闭'));
  if (v.state === 'partial') return box('部分题目发布失败，已发布的题目不会撤回', items + `<p class="hint">处理后请重新预演，仅发布其余题目。${esc(v.message)}</p>`, again + close('关闭'));
  return box(v.state === 'nothing' ? '无需发布，OJ 上已是最新内容' : esc(v.message || '已完成'), items + (v.items && v.state === 'done' ? '<p class="hint">新建的题目处于隐藏状态。请在 OJ 上公开，或加入作业、训练，学生方可查看。</p>' : ''), close('关闭'));
}
// 发布几道练习题。发布完要重新读发布记录
const practice = (k, W, i) => { if (k.flow?.writing) return; const dirs = k.picks[i].problems.map(q => q.dir), at = { site: W.site, place: W.place }; k.at = i; return step(k, '/api/works/publish', { ...at, problems: dirs }, { done: v => refresh(k, v, at) }) };
function refresh(k, v, at) {
  const ok = new Set(v.items.filter(x => ['ok', 'same'].includes(x.status)).map(x => x.problem));
  for (const g of k.picks || []) for (const q of g.problems) if (ok.has(q.dir) && !isOut(q, at)) q.published.push({ connection: at.site, place: at.place || null, pid: null });
}
const kitButtons = (k, W, i) => { const key = esc(k.key), P = k.picks?.[i]; return P ? `<button class="btn" data-do="swap" data-key="${key}" data-i="${i}">${k.swapping === i ? '正在更换…' : '更换题目'}</button>${P.problems.length && W.site ? `<button class="btn go" data-do="practice" data-key="${key}" data-i="${i}">发布练习</button>` : ''}` : '' };

// ── 建一场比赛：选好题，填时间，发布题目，再创建 ──
const RULE = { oi: 'OI，赛后公布得分', ioi: 'IOI，实时显示得分', acm: 'ACM，按过题数' };
const localNow = () => { const d = new Date(Date.now() - new Date().getTimezoneOffset() * 6e4); return d.toISOString().slice(0, 16) };
function madeCard(W, key, m) {
  const over = Date.parse(m.start) + m.hours * 36e5 < Date.now(), u = WEB(m.url);
  return `<div class="next" style="margin-top:12px"><div><h3>${m.exam ? '场次' : '比赛'}已创建：${esc(m.title)} ${over ? '' : '<span class="tag up">未结束</span>'}</h3><p>${esc(m.start.replace('T', ' '))} 开始，${m.hours} 小时${m.rule ? `，${m.rule.toUpperCase()} 赛制` : `，算衡场次 ${m.exam}`}。${m.exam ? '名单和考试机请在算衡中设置。' : '修改时间或取消比赛，请在 OJ 上操作。'}</p><p class="hint">${over ? '已结束，请' : '结束后，请'}${m.exam ? '点击「取得成绩」。' : u ? '在命令行运行 connect 取得成绩。' : '用 connect 取得成绩。'}</p></div><span class="q" style="flex-wrap:wrap">${u ? `<a class="btn" href="${u}" target="_blank" rel="noopener">打开${m.exam ? '算衡' : '比赛'}</a>` : ''}${m.exam ? `<button class="btn ${over ? 'go' : ''}" data-do="gauge-fetch" data-id="${m.exam}">取得成绩</button>` : u ? `<button class="btn" data-do="copy" data-text="python -m algotrace connect ${u}">复制 connect 命令</button>` : ''}<button class="lk" data-do="forget" data-key="${esc(key)}">新建另一场</button></span></div>`;
}
function maker(key, W, o) {
  return kit(key, k => {
    k.W = W;
    const m = W.made[key], f = k.form, s = ojs().find(s => s.id === W.site), G0 = W.gauge, exam = f.where === 'exam' && G0.connected;
    if (m) return `<section class="card"><h3>${o.head}</h3>${madeCard(W, key, m)}${m.exam && !k.sent && k.picks ? examPublish(k, m) : ''}${flow(k)}</section>`;
    ensure(k, o.groups);
    const Q = (k.picks || []).flatMap((g, i) => g.problems.map(q => ({ ...q, i }))), n = Q.filter(q => !isOut(q, W)).length, v = (x, d) => esc(f[x] ?? d);
    k.title = o.title;
    const table = k.error || !k.picks ? shown(k, 0, W) : `<div class="scroll"><table class="list"><thead><tr><th class="l">题目</th><th class="l">知识点</th><th>难度</th>${o.extra ? `<th class="l">${o.extra}</th>` : ''}<th class="l">题目状态</th><th></th></tr></thead><tbody>${o.groups.map((g, i) => k.picks[i].problems.map((q, j) => `<tr><th>${esc(q.title)}</th><td class="l">${esc(g.topic)}</td><td>${q.difficulty ?? '–'}</td>${o.extra ? `<td class="l wr">${g.note || ''}</td>` : ''}<td class="l">${exam ? '' : outTag(q, W)}</td><td>${j ? '' : `<button class="lk" data-do="swap" data-key="${esc(key)}" data-i="${i}">${k.swapping === i ? '正在更换…' : '更换题目'}</button>`}</td></tr>`).join('') + (k.picks[i].missing ? `<tr><td class="l" colspan="${o.extra ? 6 : 5}"><b>${esc(g.topic)}</b> ${lack(k.picks[i])}</td></tr>` : '')).join('')}</tbody></table></div>`;
    return `<section class="card"><h3>${o.head}</h3>${o.hint ? `<p class="hint">${o.hint}</p>` : ''}${table}</section><section class="card"><h3>创建比赛</h3>${exam ? '' : `<div style="margin-top:10px">${where(k, W)}</div>`}<form data-form="make" data-key="${esc(key)}"><div class="fm"><label>名称<input type="text" name="title" value="${v('title', o.title)}" maxlength="40" required data-change="kit" data-key="${esc(key)}"></label><label>开始时间<input type="datetime-local" name="start" value="${v('start', o.start)}" min="${localNow()}" required data-change="kit" data-key="${esc(key)}"></label><label>时长，小时<input type="number" name="hours" min="0.5" max="240" step="0.5" value="${v('hours', o.hours)}" required data-change="kit" data-key="${esc(key)}"></label>${G0.connected && G0.create ? `<label>考试平台<select name="where" data-change="kit" data-key="${esc(key)}"><option value="">OJ</option><option value="exam" ${exam ? 'selected' : ''}>算衡考场</option></select></label>` : ''}${exam ? '' : `<label>赛制<select name="rule" data-change="kit" data-key="${esc(key)}">${(s?.rules || []).map(r => `<option value="${esc(r)}" ${r === (f.rule || 'oi') ? 'selected' : ''}>${esc(RULE[r] || r)}</option>`).join('') || '<option value="">该站点不支持创建</option>'}</select></label>`}</div>
    ${k.flow ? '' : `<div class="next" style="margin-top:16px"><div><h3>${exam ? '先新建场次，再发布题目' : n ? `先发布 ${n} 道题，再创建比赛` : '题目均已在 OJ 上，将直接创建比赛'}</h3><p>每一步均先预演，经确认后执行。</p></div><button class="btn go" ${Q.length && (exam || s?.rules.length) ? '' : 'disabled'}>预演</button></div>`}</form>${flow(k)}</section>`;
  });
}
// 新建场次以后，用算砚里同一台算衡的连接把题目发布进去
function examPublish(k, m) {
  if (!oj.sites) loadSites();
  const s = (oj.sites || []).find(s => s.oj === 'syncoj' && s.base.replace(/\/+$/, '').toLowerCase() === m.url);
  return k.flow ? '' : s ? `<div class="acts"><button class="btn go" data-do="exam-publish" data-key="${esc(k.key)}" data-id="${esc(s.id)}">将所选题目发布到场次</button></div>` : `<p class="hint" style="margin-top:8px">发布题目前，请在算砚的「OJ」页添加该算衡，然后 <button class="lk" data-do="sites">重新读取</button></p>`;
}
function make(k) {
  const W = k.W, f = { ...k.form }, dirs = k.picks.flatMap(g => g.problems.map(q => q.dir)), when = `${esc(f.start.replace('T', ' '))} 开始，${f.hours} 小时`;
  if (f.where === 'exam' && W.gauge.connected) return step(k, '/api/gauge/new', { name: f.title, start: f.start, hours: f.hours, key: k.key }, { title: () => `将在算衡新建场次「${esc(f.title)}」`, about: when, button: '确认新建', done: () => { k.flow = null; return draw(true) } });
  const at = { site: W.site, place: W.place };
  const create = () => step(k, '/api/works/contest', { ...at, plan: k.plan, start: f.start, hours: f.hours, rule: f.rule, key: k.key }, { title: to => `将在${to}创建比赛「${esc(f.title)}」`, about: `${when}，${esc(f.rule.toUpperCase())} 赛制，${dirs.length} 道题`, button: '确认创建', done: () => { k.flow = null; return draw(true) } });
  return step(k, '/api/works/publish', { ...at, problems: dirs, plan: { title: f.title, id: k.plan } }, { title: to => `第一步：将题目发布到${to}`, button: '确认发布', done: v => refresh(k, v, at), next: create });
}

// ── 设置里的算砚和算衡 ──
function parts(W) {
  const g = W.gauge, key = 'gauge';
  return kit(key, k => {
    k.W = W;
    if (g.connected && !oj.exams && !oj.examsBusy) loadExams();
    const E = oj.exams || [];
    return `<section class="card"><h3>算砚和算衡</h3><p class="hint">三个程序均可独立使用。未安装或未连接时，仅相应功能不可用。</p><ul class="rows">${row(`<b style="width:64px">算砚</b><span class="hint" style="flex:1 1 260px">出题、验题、造数据、发布题目、创建比赛。对应「题目」页面</span>${W.ready ? `<span class="up">${esc(W.version)}，已接入</span><a class="btn" href="${link('problems')}">打开</a>` : `<a class="btn go" href="${link('problems')}">安装</a>`}`)}${row(`<b style="width:64px">算衡</b><span class="hint" style="flex:1 1 260px">原 SyncOJ。部署在考场服务器上，使用令牌新建场次、取得成绩和代码</span>${g.connected ? `<span class="up">已连接</span><a class="btn" href="${WEB(g.url)}" target="_blank" rel="noopener">打开算衡后台</a><button class="btn" data-do="gauge-leave">断开</button>` : '<span class="hint">未连接</span>'}`)}</ul>
    ${g.connected ? '' : `<form data-form="gauge"><div class="fm"><label>算衡管理端的网址<input type="text" name="url" data-change="gauge-url" value="${esc(g.url)}" required placeholder="例如 http://10.0.0.5:8000"></label><label>访问令牌<input type="password" name="token" autocomplete="off" ${g.token ? 'placeholder="留空时使用环境变量中的令牌"' : 'required'}></label><label>名称，选填<input type="text" name="name" value="${esc(g.name)}" placeholder="网址可能变化时填写，例如 school"></label></div><div class="acts"><button class="btn go">${k.busy ? '正在连接…' : '连接'}</button><span class="hint">令牌在算衡的「评测」→「题目」→「访问令牌」中签发。仅保存在内存中，关闭算迹后需要重新填写。</span></div></form>`}${k.error ? `<p class="warnb" role="alert">${esc(k.error)}</p>` : ''}
    ${g.plain || !g.connected ? `<p class="hint" id="plain" ${g.plain ? '' : 'hidden'}>该网址未使用 https，令牌将以明文传输。请仅在考场内网或其他可信网络中使用。</p>` : ''}</section>` +
      (g.connected ? `<section class="card"><div class="ch"><h3>算衡场次</h3><button class="btn" data-do="exams">${oj.examsBusy ? '正在读取…' : '刷新'}</button></div>${k.fetch ? `<p class="warnb" role="status">${esc(k.fetch)}</p>` : ''}${E.length ? `<ul class="rows">${E.map(c => row(`<b style="flex:1 1 200px">${esc(c.name)}</b><span class="hint">${c.begin ? begun(c.begin) + '，' : ''}${esc(c.status)}</span>${c.folder ? `<a href="${link('contest', c.folder)}">查看成绩</a>` : ''}<button class="btn ${c.over && !c.folder ? 'go' : ''}" data-do="gauge-fetch" data-id="${c.id}">${c.folder ? '重新取得' : '取得成绩'}</button>`)).join('')}</ul>` : `<p class="hint">${oj.examsBusy || k.error ? '' : '该令牌无可用场次。'}</p>`}</section>` : '');
  });
}
async function loadExams() {
  oj.examsBusy = true; const k = kits.gauge; if (k) k.error = '';
  try { oj.exams = await run('/api/gauge/exams', {}) } catch (e) { oj.exams = []; if (k) k.error = e.message }
  oj.examsBusy = false; if (k) paint(k);
}

const theKit = d => kits[d.key], secret = (v, token) => ({ [token ? 'token' : 'password']: v.secret });
const WORK = {
  do: {
    repick: d => fill(theKit(d), theKit(d).groups), sites: () => { oj.loaded = false; oj.sites = null; paintAll() }, places: d => loadPlaces(d.id),
    async swap(d) {
      const k = theKit(d), i = +d.i, used = new Set(k.picks.flatMap(g => g.problems.map(q => q.dir)));
      if (k.swapping != null || k.flow?.writing) return;
      drop(k);
      k.swapping = i; paint(k);
      try {
        let found = null;       // 选题是随机的，多试几次，直到有没用过的
        for (let n = 0; n < 4 && !found; n++) { const [g] = await run('/api/works/pick', { groups: [k.groups[i]] }), others = new Set(k.picks.flatMap((g, j) => j === i ? [] : g.problems.map(q => q.dir))); if (g.problems.some(q => !used.has(q.dir)) && !g.problems.some(q => others.has(q.dir))) found = g }
        if (found) k.picks[i] = found; else throw Error(`题库中没有其他可更换的题目：${cond(k.groups[i])}`);
      } finally { k.swapping = null; paint(k) }
    },
    practice: d => { const k = theKit(d); return practice(k, k.W, +d.i) }, agree: d => agree(theKit(d)), 'flow-again': d => theKit(d).flow.again(), 'flow-close': d => { theKit(d).flow = null; paint(theKit(d)) },
    async forget(d) { await api('/api/works/forget', { key: d.key }); delete kits[d.key]; draw(true) },
    'exam-publish': d => { const k = theKit(d), m = k.W.made[k.key]; return step(k, '/api/works/publish', { site: d.id, place: String(m.exam), once: true, problems: k.picks.flatMap(g => g.problems.map(q => q.dir)), plan: { title: m.title, id: k.plan } }, { title: () => `将把题目发布到算衡场次「${esc(m.title)}」`, done: () => { k.sent = true } }) },
    exams: () => { oj.exams = null; if (kits.gauge) paint(kits.gauge) },
    async 'gauge-leave'() { await api('/api/gauge/leave', {}); oj.exams = null; draw(true) },
    async 'gauge-fetch'(d, t) {
      const k = kits.gauge, tell = x => { t.textContent = '正在取得…'; if (k && x) { k.fetch = x; paint(k) } };
      tell('正在取得成绩');
      try { const r = await run('/api/gauge/fetch', { id: +d.id }, tell); oj.exams = null; if (k) k.fetch = ''; notice = `已取得 ${r.title}${r.held ? `。${r.held} 份代码可能含有身份信息，已存放在 private/check 中，请人工核对` : ''}`; location.hash = link('contest', r.contest) } catch (e) { if (k) { k.fetch = ''; paint(k) } t.textContent = '取得成绩'; throw e }
    },
  },
  change: {
    site: t => { for (const k of Object.values(kits)) if (k.W) { k.W.site = t.value; k.W.place = ''; drop(k) } paintAll() }, place: t => { for (const k of Object.values(kits)) if (k.W) { k.W.place = t.value; drop(k) } paintAll() },
    'gauge-url': t => { document.getElementById('plain').hidden = !t.value.trim() || /^https:/i.test(t.value.trim()) },
    kit: (t, d) => { const k = theKit(d); k.form[t.name] = t.value; drop(k); if (t.name === 'where' || !k.flow) paint(k) },
  },
  form: {
    'flow-login': (v, d) => { const k = theKit(d); return k.flow.again(secret(v, k.flow.view.token)) }, places: (v, d) => loadPlaces(d.id, secret(v, oj.places[d.id].token)),
    make: (v, d) => { const k = theKit(d); if (k.flow) return; k.form = { ...k.form, ...v }; return make(k) },
    async gauge(v) { const k = kits.gauge; k.error = ''; k.busy = true; try { await run('/api/gauge/connect', v) } catch (e) { k.busy = false; k.error = e.message; document.querySelector('[data-kit=gauge] .warnb')?.remove(); document.querySelector('[data-form=gauge]').insertAdjacentHTML('afterend', `<p class="warnb" role="alert">${esc(e.message)}</p>`); return } k.busy = false; oj.exams = null; draw(true) },
  },
};
