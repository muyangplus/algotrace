'use strict';
// 个人使用：选用法、登录、取回自己的比赛、个人首页和各页。在 app.js 之前载入，用到的小部件在那里。
const mine = { base: '', url: '', username: '', list: null, page: 1, keyword: '', picked: new Set(), urls: '', poll: 0, other: false, running: false };
const MY_MENU = [['home', 'home', '首页'], ['contests', 'cup', '比赛'], ['students', 'up', '成绩跟踪'], ['weak', 'aim', '弱点分析'], ['events', 'flag', '目标赛事'], ['setup', 'gear', '设置']];
const MY_UNDER = { contest: 'contests', event: 'events', 'event-new': 'events', pick: 'setup', login: 'setup' };
const MY_STEPS = ['训练', '比赛', '讲评', '补弱', '再测'], IDLE = '暂无比赛', only = t => `<section class="card">${t}</section>`;
const isoDay = t => { const d = new Date(String(t).replace(/([+-]\d\d)(\d\d)$/, '$1:$2')); return isNaN(d) ? '' : `${d.getFullYear() === new Date().getFullYear() ? '' : d.getFullYear() + '/'}${d.getMonth() + 1}/${d.getDate()}` };
const emptyMine = () => nothing(IDLE, '请登录个人 OJ 账号，选择已参加的比赛。', `<a class="btn go" href="${link(mine.base ? 'pick' : 'login')}">取得比赛</a>`);
const latest = p => p.look.find(x => !x.done);
// 走到哪一步：看讲评、补弱、等下一场
const stage = p => latest(p) ? 2 : p.train.some(x => !x.done) ? 3 : 4;
function myTasks(p) {
  return [...p.look.map(x => [x.done, `查看 ${esc(x.label)} ${esc(x.title)} 的讲评`, x.done ? '' : `得分率 ${pc(x.rate)}，全体平均 ${pc(x.average)}`, link('contest', p.id, 'code', x.label), '查看讲评']),
  ...p.train.map(x => [x.done, `训练${esc(x.topic)}`, x.done ? '' : [x.rate == null ? '未考查' : `得分率 ${pc(x.rate)}`, level(x.from, x.to)].filter(Boolean).join('，'), link('weak', x.topic), '查看丢分题目', x.topic])];
}
const myRound = p => {
  const st = stage(p), seen = p.look.filter(x => x.done).length;
  return { names: MY_STEPS, notes: [p.no < 2 ? '首场摸底' : p.trained.length ? `${p.trained.length} 个知识点` : '无记录', esc(p.title), p.look.length ? `已查看 ${seen} / ${p.look.length}` : '无待看讲评', p.train.length ? `${p.train.length} 个知识点` : '无需补弱', '下一场比赛'],
    now: st, done: j => j < st, href: [link('students'), link('contest', p.id), link('contest', p.id, 'code', ...(latest(p) ? [latest(p).label] : [])), link('weak'), link('pick')], title: `第 ${p.no} 轮` };
};
const goalCard = (A, E) => only(`<h3>我的目标</h3>${A.chosen.length ? '' : '<p class="hint">选择目标赛事后，此处显示与目标的差距和优先训练的知识点。</p>'}${goalPicker(E, A.chosen, '')}${goalRows(A, R.me.id)}`);
const runningCard = L => L.map(x => `<section class="card lockd">${ic('lock')}<div><h3>${esc(x.title)} ${x.end * 1000 > Date.now() ? `正在进行，${clock(x.end)} 结束` : '取得时比赛未结束'}</h3><p class="hint">${x.end * 1000 > Date.now() ? '结束后重新取得比赛，即可查看讲评。' : '重新取得比赛后，即可查看讲评。'}</p></div><a class="btn" href="${link('pick')}">重新取得</a></section>`).join('');

const ME = {
  // 教师功能不出现；还没选用法时只有开始页
  allow(page) {
    if (!self()) return { page: 'start', group: '' };
    return { page: ME.pages[page] || ['events', 'event', 'event-new'].includes(page) ? page === 'start' ? 'home' : page : 'home', group: '' };
  },
  nav() {
    const first = !self(), on = MY_UNDER[route.page] || route.page, L = $('list'), id = route.args[0] || contests.at(-1)?.id;
    document.body.classList.toggle('first', first);
    $('nav').innerHTML = first ? '' : `<b>算迹 AlgoTrace</b><p class="mh">${esc(R.me.accounts.map(a => a.username).filter(Boolean)[0] || '个人使用')}</p>${MY_MENU.map(([p, i, t]) => `<a href="${link(p)}" ${p === on ? 'aria-current="true"' : ''}>${ic(i)}${t}</a>`).join('')}<i></i>`;
    $('nav').querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
    L.hidden = first || !['contests', 'contest'].includes(route.page) || !contests.length;
    if (!L.hidden) L.innerHTML = contests.slice().reverse().map(c => `<a class="it" href="${link('contest', c.id)}" ${c.id === id ? 'aria-current="true"' : ''}><span class="ln"><b>${esc(c.title)}</b><span>${c.locked ? '进行中' : begun(c.begin)}</span></span></a>`).join('');
  },
  // 画图要知道宽度，页面放好以后才画
  async paint() {
    const jobs = [];
    if ($('loop') && ME.plan) { const f = myRound(ME.plan); jobs.push(() => loop(f)) }
    if ($('plot')) { const D = await api('/api/student' + scoped({ id: R.me.id })); jobs.push(() => plot(D)) }
    if (document.querySelector('[data-run]')) jobs.push(runs);
    return jobs.length ? () => jobs.forEach(f => f()) : null;
  },
  whose: () => only(`<h3>使用方式</h3><p class="hint">当前为教学使用。${R.contests.length || R.groups.length ? '学生个人使用时，请指定另一个文件夹：python -m algotrace web &lt;文件夹&gt;' : '个人使用仅显示本人的成绩、代码、弱点和目标。'}</p>${R.contests.length || R.groups.length ? '' : '<div class="acts"><button class="btn" data-do="mode" data-mode="me">改为个人使用</button></div>'}`),
  pages: {
    start: () => head('开始使用', '请选择使用方式。取得比赛前，可以在「设置」中更改') + `<div class="two who"><section class="card"><h3>个人使用</h3><p>使用个人 OJ 账号，仅查看本人的成绩、代码、弱点和目标。</p><div class="acts"><button class="btn go" data-do="mode" data-mode="me">选择个人使用</button></div></section><section class="card"><h3>教学使用</h3><p>管理班级和备赛组，讲评学生代码，发布题目和比赛。</p><div class="acts"><button class="btn" data-do="mode" data-mode="teacher">选择教学使用</button></div></section></div>`,
    login() {
      const a = mine.other ? {} : R.me.accounts.find(a => a.base === mine.base) || R.me.accounts.at(-1) || {};
      return head('连接 OJ 账号', '目前支持 HOJ') + only(`<form data-form="my-login"><div class="fm"><label>OJ 网址<input type="text" name="url" required value="${esc(mine.url || a.base || '')}" placeholder="https://oj.example.com"></label><label>用户名<input type="text" name="username" required autocomplete="off" value="${esc(mine.username || a.username || '')}"></label><label>密码<input type="password" name="password" required autocomplete="off"></label></div>${mine.plain ? '<p class="warnb" role="alert">该网址未使用 https，密码将以明文传输。如需继续，请重新输入密码并登录。</p><input type="hidden" name="plain" value="1">' : ''}<p class="hint" style="margin-top:10px">密码仅在本机用于登录，不保存，也不发送给第三方。关闭算迹后需要重新登录。</p><div class="acts"><button class="btn go">登录</button></div></form>`);
    },
    async pick() {
      const H = await api('/api/me/home'), J = await api('/api/me/job');
      if (J.running) { clearTimeout(mine.poll); mine.poll = setTimeout(() => route.page === 'pick' && draw(true), 700) }
      if (J.running) return head('正在取得比赛', `${J.done} / ${J.total} 场`) + only(`<div class="pg"><i style="width:${J.done / J.total * 100}%"></i></div><p class="hint">${esc(J.say || '正在连接')}</p>`);
      if (mine.running) {
        mine.running = false; mine.picked.clear(); mine.list = null;
        if (!J.errors.length) { mine.urls = ''; setTimeout(() => go('home')); return head('已取得比赛', '') }
      }
      mine.base ||= H.signed[0] || '';
      if (!H.signed.includes(mine.base)) return ME.pages.login();
      if (!mine.list) await ME.look(1);
      const L = mine.list, state = c => c.have ? c.wait ? '取得时比赛未结束' : '已取得' : c.joined ? '已提交' : c.status === -1 ? '未开始' : c.status === 0 ? '进行中' : '';
      const fail = J.errors.length ? `<div class="warnb" role="alert">${J.errors.map(e => `<p>${esc(e)}</p>`).join('')}</div>` : '';
      return head('选择比赛', '标为“已提交”的比赛已自动勾选。站点不列出团队比赛，请在下方粘贴网址') + fail + only(`<form data-form="my-search" class="q"><input type="text" name="keyword" value="${esc(mine.keyword)}" placeholder="搜索比赛" aria-label="搜索比赛" style="margin:0"><button class="btn">搜索</button></form>
        ${L.contests.length ? `<ul class="rows" style="margin-top:8px">${L.contests.map(c => `<li><label class="q"><input type="checkbox" data-change="my-pick" data-id="${+c.id}" ${mine.picked.has(c.id) ? 'checked' : ''} ${c.status === -1 ? 'disabled' : ''}><b>${esc(c.title)}</b></label><span class="hint">${isoDay(c.begin)}</span><span class="x hint">${state(c)}</span></li>`).join('')}</ul>` : '<p class="hint" style="margin-top:12px">未找到符合条件的比赛。</p>'}
        ${L.page > 1 || L.more ? `<div class="acts">${L.page > 1 ? '<button class="btn" data-do="my-page" data-by="-1">上一页</button>' : ''}${L.more ? '<button class="btn" data-do="my-page" data-by="1">下一页</button>' : ''}<span class="hint">第 ${L.page} 页，共 ${L.total} 场</span></div>` : ''}`) +
        only(`<form data-form="my-fetch"><label><b>粘贴比赛网址</b><textarea name="urls" rows="2" placeholder="${esc(mine.base)}/contest/1001" aria-label="比赛网址，每行一个">${esc(mine.urls)}</textarea></label><p class="hint" style="margin-top:8px">仅取得本人的提交和代码。榜单仅用于计算全体平均和名次，不保存他人的姓名和成绩。</p><div class="acts"><button class="btn go">取得${mine.picked.size ? ` ${mine.picked.size} 场` : ''}</button></div></form>`);
    },
    async home() {
      const H = await api('/api/me/home'), p = ME.plan = H.plan;
      if (!p) return head('首页', '') + runningCard(H.running) + (H.running.length ? '' : emptyMine());
      const [A, E, D] = await Promise.all([api('/api/goals'), api('/api/events'), api('/api/student' + scoped({ id: R.me.id }))]), ev = Object.fromEntries(E.events.map(e => [e.id, e]));
      const K = myTasks(p), now = K.findIndex(k => !k[0]), k = K[now], main = ev[A.chosen[0]];
      return `<section class="hero"><div><h1>我的训练</h1><p class="day">${main ? esc(main.name) + (main.date > R.today ? ` 还有 <b>${days(R.today, main.date)}</b> 天` : '') : `已有 <b>${p.no}</b> 场比赛`}</p><div class="do"><b>${k ? '当前待办：' + k[1] : '等待下一场比赛'}</b><p>${k ? k[2] : '本轮待办已完成。下一场比赛结束后，请取得比赛并查看再测结果。'}</p></div><a class="btn" href="${k ? k[3] : link('pick')}">${k ? k[4] : '取得比赛'}</a></div><div id="loop"></div></section>` + runningCard(H.running) +
        `<div class="main2"><div class="col">${goalCard(A, E)}${trackCard(D)}</div><div class="col"><section class="card">${K.length ? todoList('待办事项', K, now) : '<h3>待办事项</h3><p class="hint">本场比赛无待看讲评，也无明显弱点。</p>'}${p.train.map(x => `<button class="lk" data-do="my-done" data-id="${esc(p.id)}" data-what="练 ${esc(x.topic)}" data-on="${x.done ? '' : 1}">${x.done ? `取消「${esc(x.topic)}」的完成标记` : `将「${esc(x.topic)}」标为已训练`}</button>`).join('')}${p.unconfirmed ? `<p class="hint" style="margin-top:10px">${p.unconfirmed} 道题未填写知识点，未计入弱点。<a href="${link('contest', p.id, 'topics')}">填写知识点</a></p>` : ''}</section></div></div>`;
    },
    contests: () => contests.length ? ME.pages.contest(contests.at(-1).id) : head('比赛', '') + emptyMine(),
    async contest(id, tab = 'scores', label = '') {
      const [D, M] = await Promise.all([api('/api/contest' + query({ id })), api('/api/me/contest' + query({ id }))]), me = D.students[0];
      if (D.locked) return head(esc(D.title), `${begun(D.begin)}，取得时比赛未结束`) + lockedCard(D) + only(`<h3>当前可查看的内容</h3><ul class="rows">${row(`<b>提交记录</b><span class="hint">${M.problems.reduce((a, p) => a + p.list.length, 0)} 次，得分请在 OJ 上查看</span>`)}${row('<b>结束时间</b><span class="hint">以 OJ 的时间为准，与本机时钟无关</span>')}</ul><div class="acts"><a class="btn" href="' + link('pick') + '">重新取得</a></div>`);
      if (!['scores', 'topics', 'code'].includes(tab)) tab = 'scores';
      const n = D.problems.filter(p => !p.ok).length, got = M.problems.reduce((a, p) => a + (p.score || 0), 0), full = M.problems.reduce((a, p) => a + p.full, 0), seen = M.look.filter(x => x.done).length;
      const tabs = `<div class="sg">${[['scores', '得分过程', `${M.problems.length} 道题`], ['topics', '知识点', n ? `${n} 道待填写` : '已全部确认'], ['code', '代码和讲评', !D.code ? '无代码' : M.look.length ? `已查看 ${seen} / ${M.look.length}` : '']].map(([k, t, s]) => `<a href="${link('contest', id, k)}" ${k === tab ? 'aria-current="true"' : ''}><b>${t}</b><span>${s}</span></a>`).join('')}</div>`;
      return head(esc(D.title), `${begun(D.begin)}，我 ${got} / ${full} 分，第 ${me.rank} 名，共 ${D.overall.count} 人`) + tabs + MY_TAB[tab](id, D, M, me, label);
    },
    async students() {
      if (!contests.some(c => !c.locked)) return head('成绩跟踪', '') + emptyMine();
      const D = await api('/api/student' + scoped({ id: R.me.id })), T = D.track, two = L => L.reduce((a, c) => a + c.gap, 0) / L.length;
      const say = x => { const n = Math.round(x * 100); return n ? `比全体平均${n > 0 ? '高' : '低'} ${Math.abs(n)} 个百分点` : '与全体平均持平' };
      return head(`成绩跟踪 ${TREND[T.trend]}`, T.change == null ? '参加的比赛不足 4 场，暂不计算变化' : `最初两场${say(two(T.contests.slice(0, 2)))}，最近两场${say(two(T.contests.slice(-2)))}`, picker()) + trackCard(D);
    },
    async weak(name) {
      if (!contests.some(c => !c.locked)) return head('弱点分析', '') + emptyMine();
      const D = await api('/api/me/topics' + scoped()), W = D.topics.filter(t => t.weak), titles = Object.fromEntries(D.contests.map(c => [c.id, c.title]));
      const lost = t => `<section class="card"><h3>${esc(t.topic)}的题目</h3><p class="hint">得分率 ${pc(t.rate)}，全体 ${pc(t.everyone)}${t.sure ? '' : '，题少，仅供参考'}</p><ul class="rows">${t.problems.map(p => row(`<b>${esc(p.label)} ${esc(p.title)}</b><span class="hint">${esc(titles[p.contest])}，我 ${pc(p.rate)}，全体平均 ${pc(p.average)}</span><a class="x" href="${link('contest', p.contest, 'code', p.label)}">查看代码和讲评</a>`)).join('')}</ul></section>`;
      if (name) { const t = D.topics.find(t => t.topic === name); return head(`${esc(name)} ${t?.weak ? '<span class="tag w">弱点</span>' : ''}`, `<a href="${link('weak')}">查看全部知识点</a>`) + (t ? lost(t) : nothing('已取得的比赛未考查该知识点')) }
      return head('弱点分析', `${W.length ? `${W.length} 个弱点` : '无弱点'}。弱点指得分率低于 40% 且至少考查 2 道题的知识点`, picker()) + waiting(D.pending) +
        (D.topics.length ? only(`<h3>各知识点的得分率</h3><div class="scroll"><table class="list"><thead><tr><th class="l">知识点</th><th>我</th><th>全体</th><th>考查题数</th></tr></thead><tbody>${D.topics.map(t => `<tr><th><a href="${link('weak', t.topic)}">${esc(t.topic)}</a>${t.weak ? ' <span class="tag w">弱点</span>' : ''}</th>${cell(t.rate)}<td>${pc(t.everyone)}</td><td>${t.count} 道</td></tr>`).join('')}</tbody></table></div>`) + W.slice(0, 2).map(lost).join('') : nothing('暂无已填写知识点的题目', '填写知识点后可分析弱点。'));
    },
    async events() {
      const [A, E] = await Promise.all([contests.length ? api('/api/goals') : null, api('/api/events')]);
      return (await PAGES.events()).replace('</div><section', `</div>${A && E.events.length ? goalCard(A, E) : ''}<section`);
    },
    setup: () => head('设置', '') + only(`<h3>使用方式</h3><p class="hint">当前为个人使用。${R.contests.length ? '教学使用时，请指定另一个文件夹：python -m algotrace web &lt;文件夹&gt;' : ''}</p>${R.contests.length ? '' : '<div class="acts"><button class="btn" data-do="mode" data-mode="teacher">改为教学使用</button></div>'}`) +
      only(`<h3>OJ 账号</h3>${R.me.accounts.length ? `<ul class="rows">${R.me.accounts.map(a => row(`<b>${esc(a.site)}</b><span class="hint">${esc(a.username || '')}${a.last ? `，最近取得：${md(a.last)}` : ''}</span><button class="btn x" data-do="my-again" data-base="${esc(a.base)}">取得比赛</button>`)).join('')}</ul>` : ''}<div class="acts"><button class="btn ${R.me.accounts.length ? '' : 'go'}" data-do="my-again" data-base="">${R.me.accounts.length ? '连接另一个站点' : '连接账号'}</button></div>`) +
      only('<h3>代码讲评</h3><p class="hint">代码讲评需要使用本人的 Agent 平台账号或 API 密钥，并符合服务商的年龄要求，例如 Claude 账号持有人须年满 18 岁。不使用代码讲评时，其他页面不受影响，可以将题目标为已看懂。</p>') +
      only(`<h3>我的数据</h3><p class="hint">数据仅保存在本机，不会上传给教师或算迹的作者。讲评时，仅向所选的模型服务发送题面和去除身份信息后的代码。</p><div class="acts">${mine.sure ? '<span>将删除比赛、代码、讲评和目标赛事，删除后不可恢复。</span><button class="btn" data-do="my-clear">确认删除</button><button class="btn" data-do="my-keep">取消</button>' : '<button class="btn" data-do="my-ask">删除全部数据</button>'}</div>`),
  },
  async look(page) {
    const L = await api('/api/me/contests?' + new URLSearchParams({ base: mine.base, page, keyword: mine.keyword }));
    mine.list = L; mine.page = L.page;
    // 交过、还没取回的先勾上；取回时没结束、现在结束了的也要再取
    L.contests.forEach(c => { if (c.joined && !c.have || c.wait && c.status === 1) mine.picked.add(c.id) });
  },
  do: {
    async mode(d) { await api('/api/me/mode', { mode: d.mode }); document.body.classList.remove('first'); location.hash = d.mode === 'me' ? '#all/login' : '#all/home'; draw() },
    'my-again': d => { Object.assign(mine, { base: d.base, url: '', username: '', plain: false, list: null, other: !d.base }); mine.picked.clear(); go(d.base ? 'pick' : 'login') },
    async 'my-page'(d) { await ME.look(mine.page + +d.by); draw(true) },
    async 'my-done'(d) { await api('/api/me/done', { contest: d.id, what: d.what, on: !!d.on }); draw(true) },
    'my-ask': () => { mine.sure = true; draw(true) }, 'my-keep': () => { mine.sure = false; draw(true) },
    async 'my-clear'() { await api('/api/me/clear', { sure: true }); Object.assign(mine, { base: '', url: '', username: '', list: null, urls: '', sure: false }); mine.picked.clear(); location.hash = '#all/start'; draw() },
  },
  change: {
    'my-pick': (t, d) => { mine.picked[t.checked ? 'add' : 'delete'](+d.id); const b = $('out').querySelector('[data-form=my-fetch] .go'); if (b) b.textContent = '取得' + (mine.picked.size ? ` ${mine.picked.size} 场` : '') },
  },
  form: {
    async 'my-login'(v) {
      mine.url = v.url.trim(); mine.username = v.username;
      const r = await api('/api/me/login', v);
      if (r.plain) { mine.plain = true; return draw(true) }
      Object.assign(mine, { base: r.base, plain: false, list: null, page: 1, other: false }); mine.picked.clear(); go('pick');
    },
    async 'my-search'(v) { mine.keyword = v.keyword.trim(); await ME.look(1); draw(true) },
    async 'my-fetch'(v) {
      mine.urls = v.urls;
      await api('/api/me/fetch', { base: mine.base, ids: [...mine.picked], urls: v.urls });
      mine.running = true; draw();
    },
  },
};
const MY_TAB = {
  scores: (id, D, M) => `<div class="two">${M.problems.map(p => only(`<div class="ch"><h3>${esc(p.label)} ${esc(p.title)}</h3><b>${p.score ?? 0} / ${p.full}</b></div>${p.list.length ? `<div class="plot" data-run="${esc(JSON.stringify({ begin: M.begin, end: M.end, full: p.full, list: p.list }))}"></div>` : ''}<p class="hint">${p.list.length ? `提交 ${p.list.length} 次，` : '未提交，'}全体平均 ${pc(p.average)}</p>`)).join('')}</div>`,
  topics: (id, D, M, me, label) => D.problems.some(p => !p.ok) || label === 'edit' ? topicForm(id, D) : only(`<div class="ch"><h3>各题的知识点</h3><a class="btn" href="${link('contest', id, 'topics', 'edit')}">修改</a></div><div class="scroll"><table class="list"><thead><tr><th class="l">题目</th><th class="l">知识点</th><th>我</th><th>全体平均</th></tr></thead><tbody>${D.problems.map((p, i) => `<tr><th>${esc(p.label)} ${esc(p.title)}</th><td class="l">${p.topics.map(t => `<a class="tag" href="${link('weak', t)}">${esc(t)}</a>`).join(' ')}</td>${cell(me.cells[i] || 0)}<td>${pc(p.average)}</td></tr>`).join('')}</tbody></table></div>`),
  code(id, D, M, me, label) {
    if (!D.code) return nothing('该比赛无代码', '可能的原因：站点不允许查看代码；或代码中可能含有身份信息，已存放在该比赛的 private/check 文件夹中。');
    const L = M.look.filter(x => !x.reviewed), safe = s => s.replace(/[^\p{L}\p{N}_]/gu, '_');
    return (L.length ? only(`<h3>无需讲评的题目</h3><ul class="rows">${L.map(x => row(`<b>${esc(x.label)} ${esc(x.title)}</b><span class="hint">得分率 ${pc(x.rate)}</span><button class="btn x" data-do="my-done" data-id="${esc(id)}" data-what="${esc(x.label)}" data-on="${x.done ? '' : 1}">${x.done ? '取消标记' : '标为已看懂'}</button>`)).join('')}</ul>`) : '') +
      `<iframe class="rv" title="代码讲评" allow="clipboard-write" src="/review/${encodeURIComponent(id)}/#${[safe(label), R.me.id].map(encodeURIComponent).join(',')}"></iframe>`;
  },
};
// 一道题在一场比赛里的得分过程，横轴是比赛的时间
function runs() {
  document.querySelectorAll('[data-run]').forEach(b => {
    const r = JSON.parse(b.dataset.run), W = b.clientWidth, x = t => 40 + (W - 56) * Math.min(1, Math.max(0, (t - r.begin) / (r.end - r.begin))), y = s => 14 + 100 * (1 - s / r.full), L = r.list.filter(s => s.score != null), wide = r.end - r.begin > 864e2;
    const at = t => { const d = new Date(t * 1000); return wide ? `${d.getMonth() + 1}/${d.getDate()}` : `${d.getHours()}:${String(d.getMinutes()).padStart(2, '0')}` };
    b.innerHTML = `<svg style="height:150px" role="img" aria-label="得分过程：${L.map(s => s.score).join('，') || '未评测'}">${[0, .5, 1].map(k => `<path d="M40 ${y(k * r.full)}H${W - 16}" stroke="var(--line)"/><text x="32" y="${y(k * r.full) + 4}" text-anchor="end">${k * r.full}</text>`).join('')}${L.length ? `<path d="${L.map((s, i) => i ? `H${x(s.time)}V${y(s.score)}` : `M${x(s.time)} ${y(s.score)}`).join('')}H${W - 16}" fill="none" stroke="var(--blue)" stroke-width="2.5"/>` : ''}${L.map(s => `<circle cx="${x(s.time)}" cy="${y(s.score)}" r="5.5" fill="var(${s.score >= r.full ? '--ok' : '--bad'})" stroke="var(--card)" stroke-width="2"><title>${at(s.time)} ${esc(s.status)} ${s.score} 分</title></circle>`).join('')}${[0, .5, 1].map(k => `<text x="${40 + (W - 56) * k}" y="140" text-anchor="${k === 1 ? 'end' : k ? 'middle' : 'start'}">${at(r.begin + (r.end - r.begin) * k)}</text>`).join('')}</svg>`;
  });
}
