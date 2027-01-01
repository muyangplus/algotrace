'use strict';
// 页面只负责显示，数字都由接口算好。地址是 #班级编号/页面/参数，全部学生时班级编号写 all。
const TOKEN = document.querySelector('meta[name=token]').content;
const $ = id => document.getElementById(id), esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const pc = r => r == null ? '–' : Math.round(r * 100) + '%', md = d => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
const ymd = d => `${d.slice(0, 4)}/${md(d)}`, begun = t => { const d = new Date(t * 1000); return `${d.getMonth() + 1}/${d.getDate()}` };
const days = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);
const WEAK = .4, KIND = { teach: '授课', prep: '备赛', day: '日常' };
const STATE = { ok: ['达到', 'up'], gap: ['有差距', 'down'], low: ['没练到这个难度', 'w'], no: ['没练过', ''] };
const HUE = ['程序基础', '基础算法', '排序', '搜索', '数据结构', '动态规划', '树与图', '数论', '组合数学', '概率与博弈', '线性代数', '多项式与分析', '字符串算法', '计算几何', '其他'];

async function api(path, body) {
  let r;
  try {
    r = await fetch(path, { method: body ? 'POST' : 'GET', headers: { 'X-Token': TOKEN, ...(body && { 'Content-Type': 'application/json' }) }, body: body && JSON.stringify(body) });
  } catch { throw Error('连不上算迹，请看命令行窗口是不是关掉了') }
  const text = await r.text();
  if (r.ok) return JSON.parse(text);
  let message = text;
  try { message = JSON.parse(text).error } catch { }
  throw Error(message);
}

// ── 状态 ──
// 算砚只在用 127.0.0.1 打开时才能嵌进来
if (location.hostname === 'localhost') location.hostname = '127.0.0.1';
let R, route = { group: '', page: 'home', args: [] }, showNames = false, turn = 0, notice = '';
const off = new Set(), pick = { students: new Set(), leave: null, to: '', day: '' }, find = { text: '', category: '', archived: false };
const G = () => R.groups.find(g => g.id === route.group), self = () => R?.me.mode === 'me', nm = id => self() ? '我' : showNames && R.names[id] || id;
const link = (page, ...args) => '#' + [route.group || 'all', page, ...args].map(encodeURIComponent).join('/');
const go = (page, ...args) => { const h = link(page, ...args); if (location.hash === h) draw(); else location.hash = h };
const query = (o = {}) => '?' + new URLSearchParams(Object.entries({ group: route.group, ...o }).filter(([, v]) => v));
// 只计入选中的比赛
let contests = [];
const scoped = o => query({ ...o, contests: off.size ? contests.filter(c => !off.has(c.id)).map(c => c.id).join(',') : '' });
const since = (s, g) => R.members.find(m => m.student === s && m.group === g && (!m.to || m.to > R.today));

// ── 小部件 ──
const ICON = { code: 'M8 7l-5 5 5 5M16 7l5 5-5 5M13.500 4.500l-3 15', book: 'M4 5c3-1 5.500-.5 8 1.500 2.500-2 5-2.500 8-1.500v14c-3-1-5.500-.5-8 1.500-2.500-2-5-2.500-8-1.500zM12 6.500v14', gear: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M12 3v3M12 18v3M3 12h3M18 12h3M5.600 5.600l2.100 2.100M16.300 16.300l2.100 2.100M18.400 5.600l-2.100 2.100M7.700 16.300l-2.100 2.100', home: 'M3 10.5 12 3l9 7.5M5.5 9v11h13V9M10 20v-6h4v6', cup: 'M7 4h10v5a5 5 0 0 1-10 0zM7 6H4c0 3 1 4.500 3.500 5M17 6h3c0 3-1 4.500-3.500 5M12 14v4M8 20h8', up: 'M3 17l6-6 4 4 8-9M15 6h6v6', aim: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 12h.01', flag: 'M5 21V4M5 4h13l-3 4.500 3 4.500H5', lock: 'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3', people: 'M9 11a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7M2.500 20c.5-4 3-6 6.500-6s6 2 6.500 6M16 4.500a3.500 3.500 0 0 1 0 6.500M18 14.500c2 .8 3.200 2.600 3.500 5.500', plus: 'M12 5v14M5 12h14', ok: 'M4 12.500l5 5L20 6.500' };
const ic = n => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="${ICON[n]}"/></svg>`;
const head = (t, n, r = '') => `<div class="hd"><div><h1>${t}</h1><p>${n}</p></div>${r}</div>`;
const row = x => `<li>${x}</li>`, kind = g => `<span class="tag ${g.kind}">${KIND[g.kind]}</span>`;
const sg = (x, unit = '') => { if (x == null) return '<span class="hint">场次不够</span>'; const n = Math.round(x * 100); return `<span class="${n >= 10 ? 'up' : n <= -10 ? 'down' : ''}">${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(n)}${unit}</span>` };
const TREND = { 1: '<span class="tag up">在进步</span>', '-1': '<span class="tag down">在退步</span>', 0: '' };
const cell = (r, o = {}) => r == null && o.text == null ? '<td>–</td>' : `<td class="h ${o.weak ? 'weak' : ''}" style="--r:${r ?? 0}"><${o.href ? `a href="${o.href}"` : 'span'}>${o.text ?? pc(r)}</${o.href ? 'a' : 'span'}></td>`;
const SCALE = '<div class="key"><span>得分率 ' + [.1, .4, .7, 1].map(r => `<i style="background:color-mix(in srgb,var(--blue) ${5 + r * 34}%,var(--card))"></i>`).join('') + ' 低到高</span><span><i class="p"></i>低于 40%</span></div>';
const topicTag = (t, group) => `<a class="tag" style="--c:oklch(.62 .15 ${(Math.max(0, HUE.indexOf(group)) * 67 + 200) % 360})" href="${link('weak', t)}">${esc(t)}</a>`;
const who = s => `<a href="${link('student', s)}">${esc(nm(s))}</a>`;
const spark = t => { const g = t.contests.map(c => c.gap), n = g.length; if (n < 2) return ''; const x = i => 4 + i * 58 / (n - 1), y = v => 13 - v * 22; return `<svg class="spark" width="66" height="26" role="img" aria-label="与全体平均的差的变化"><path d="M4 13H62" stroke="var(--line2)" stroke-dasharray="2 3"/><path d="M${g.map((v, i) => x(i) + ' ' + y(v)).join('L')}" fill="none" stroke="var(--blue)" stroke-width="2" stroke-linejoin="round"/><circle cx="${x(n - 1)}" cy="${y(g[n - 1])}" r="3" fill="var(--blue)"/></svg>` };
const waiting = list => list.length ? `<div class="next"><div><h3>有 ${list.reduce((a, c) => a + c.count, 0)} 道题的知识点还没确认，没有计入弱点</h3><p>${list.map(c => `${esc(c.title)} ${c.count} 道`).join('，')}</p></div><a class="btn" href="${link('contest', list[0].id, 'topics')}">去确认</a></div>` : '';
const counted = () => self() ? contests.filter(c => !c.locked) : contests;
const picker = () => counted().length > 1 ? `<details class="pk"><summary class="btn">计入 ${counted().length - off.size} 场比赛</summary><div>${counted().map(c => `<label><input type="checkbox" data-count="${esc(c.id)}" ${off.has(c.id) ? '' : 'checked'}>${esc(c.title)}<span class="hint">${begun(c.begin)}</span></label>`).join('')}</div></details>` : '';
const nothing = (t, p = '', a = '') => `<section class="card"><h3>${t}</h3>${p ? `<p class="hint">${p}</p>` : ''}${a ? `<div class="acts">${a}</div>` : ''}</section>`;
const START = nothing('还没有比赛', '先在命令行运行 python -m algotrace connect 加上比赛网址，取得一场比赛，再刷新这一页。');

// ── 今天 ──
const PAGES = {};
PAGES.home = async () => {
  const g = G(), flow = g && g.kind !== 'teach', [T, E, D] = await Promise.all([api('/api/track' + query()), api('/api/events'), g ? flow ? api('/api/round' + query()) : null : api('/api/today')]);
  const ev = Object.fromEntries(E.events.map(e => [e.id, e]));
  const aims = x => (E.goals[x.id] || []).map(i => `${esc(ev[i].name)}${ev[i].date > R.today ? ` 还有 ${days(R.today, ev[i].date)} 天` : ''}`).join('，');
  const fall = T.students.filter(t => t.trend < 0).sort((a, b) => a.change - b.change);
  const falling = `<ul class="rows">${fall.map(t => row(`<b>${who(t.id)}</b>${TREND[-1]}<span class="x">${spark(t)}</span>${sg(t.change)}`)).join('') || row(T.contests.length < 4 ? '不到 4 场比赛，还看不出变化' : '没有人明显退步')}</ul>`;
  const care = `<section class="card"><h3>需要留意</h3>${falling}</section>`;
  if (!T.contests.length) return head(g ? esc(g.name) : '今天', '') + START;
  if (!g) return hub(T, D, aims, care);
  const join = g.students.length ? '' : `<div class="next"><div><h3>还没有学生</h3><p>从已有的学生里选，以前的成绩会一起带过来。</p></div><button class="btn go" data-do="join">加学生</button></div>`;
  const far = E.goals[g.id] && g.students.length ? await api('/api/goals' + query()) : null;
  const goal = `<section class="card"><h3>${g.kind === 'teach' ? '这个班' : '这个组'}的目标</h3>${far ? '' : '<p class="hint">选了目标赛事，这里显示每名学生离目标多远、先练什么。</p>'}${goalPicker(E, E.goals[g.id] || [], '')}</section>`;
  const r = flow && D.round;
  if (g.kind === 'teach' && g.students.length) return teach(g, await api('/api/lessons' + query()), aims(g), falling, far ? distance(far, ev) : '', goal);
  if (!r) return head(`${esc(g.name)} ${kind(g)}`, `${g.students.length} 人${aims(g) ? '，' + aims(g) : ''}`) + waiting(T.pending) + join + (flow && g.students.length ? nothing('这里还没有人参加过比赛', '成员参加一场比赛之后，从那一场开始安排讲评和补弱。') : '') + `<div class="main2">${far ? distance(far, ev) : goal}${care}</div>` + (far ? goal : '');
  const K = tasks(r, g), now = K.findIndex(k => !k[0]), k = K[now];
  const train = new Map(r.fixes.flatMap(f => f.students.map(s => [s, f.topic])).reverse());
  return `<section class="hero"><div><h1>${esc(g.name)}</h1><p class="day">${aims(g) || (g.kind === 'prep' ? '还没有选目标赛事' : `已有 <b>${r.count}</b> 场比赛`)}，<b>${g.students.length}</b> 人</p><div class="do"><b>${k ? '现在先' + k[1] : `等 ${md(r.next_day)} 的下一场比赛`}</b><p>${k ? k[2] : '都安排好了。考完用 connect 取得成绩，再看补上没有。'}</p><a class="btn" href="${k ? k[3] : link('contest', r.contest.id, 'retest')}">${k ? k[4] : '看要考什么'}</a></div></div><div id="loop"></div></section>` + join +
    `<div class="main2">${far ? distance(far, ev) : g.kind === 'prep' ? goal : `<section class="card"><div class="ch"><h3>每名学生</h3><a href="${link('students')}">看每场比赛</a></div><div class="scroll"><table class="list"><thead><tr><th class="l">学生</th><th>${esc(r.contest.title)}</th><th>与平均的差</th><th>变化</th><th></th><th class="l">先练</th></tr></thead><tbody>${T.students.map(t => { const c = t.contests.find(c => c.id === r.contest.id); return `<tr><th>${who(t.id)}</th><td>${c ? pc(c.rate) : '没参加'}</td><td>${c ? sg(c.gap) : '–'}</td><td>${spark(t)}</td><td>${TREND[t.trend]}</td><td class="l">${esc(train.get(t.id) || '') || '<span class="hint">没有明显弱点</span>'}</td></tr>` }).join('')}</tbody></table></div></section>`}
    <section class="card">${todoList('要做的事', K, now)}<h3 class="sub">需要留意</h3>${falling}</section></div>` +
    (g.kind === 'prep' && far ? road(await api('/api/plan' + query()), r) : '') + (far || g.kind === 'day' ? goal : '');
};
// ── 一轮一轮：训练、比赛、讲评、补弱、再测 ──
const todoList = (t, K, now) => `<h3>${t}</h3><ol class="to" style="margin-top:4px">${K.map((k, i) => `<li class="${k[0] ? 'y' : i === now ? 'n' : ''}"><i>${k[0] ? ic('ok') : ''}</i><div><a href="${k[3]}">${k[1]}</a>${k[0] || !k[2] ? '' : `<p class="hint">${k[2]}</p>`}</div></li>`).join('')}</ol>`;
const TAB = ['train', 'scores', 'code', 'fix', 'retest'], stepNames = g => ['训练', g.kind === 'prep' ? '模拟考' : '比赛', '讲评', '补弱', '再测'];
const level = (a, b) => b ? `难度 ${a && a < b ? a + '–' : ''}${b}` : '';
function tasks(r, g) {
  const c = r.contest.id, p = r.hard.find(p => !p.reviewed), left = r.fixes.filter(f => !f.assigned);
  return [[!r.unconfirmed, r.unconfirmed ? `确认 ${r.unconfirmed} 道题的知识点` : '题目的知识点都确认了', '确认后才计入弱点和差距', link('contest', c, 'topics'), '去确认'],
  [!p, p ? `讲评 ${esc(p.label)} ${esc(p.title)}` : '难题都讲评过了', p ? `全体平均 ${Math.round(p.average * 100)} 分，课上打开代码讲` : '', link('contest', c, 'code', ...(p ? [p.label] : [])), '去讲评'],
  [!left.length, left.length ? `布置 ${left.length} 组补弱练习` : r.fixes.length ? '补弱练习都布置了' : '没有要补的知识点', left.slice(0, 2).map(f => `${esc(f.topic)} ${f.students.length} 人`).join('，') + (left.length > 2 ? '等' : ''), link('contest', c, 'fix'), '去布置']];
}
const stepNotes = r => [!r.previous ? '先摸底' : r.trained.length ? `${r.trained.length} 个知识点` : '没有布置过', `${esc(r.contest.title)}`, r.hard.length ? `难题 ${r.hard.filter(p => p.reviewed).length} / ${r.hard.length}` : '没有难题', r.fixes.length ? `${r.fixes.length} 个知识点` : '没有要补的', r.next ? esc(r.next.title) : md(r.next_day)];
// 以前的几轮已经过去了，没讲评完、没布置过的不打勾
const stepDone = (r, j) => r.last ? j < r.stage : j === 2 ? r.hard.every(p => p.reviewed) : j === 0 ? r.trained.length > 0 : j > 2 ? r.fixes.length > 0 : true;
// names、notes、href 都是五项；done(j) 是这一步做完没有，now 是正在做的一步
const fiveBar = (f, cur) => `<div class="step">${f.names.map((t, j) => `<a class="${f.done(j) ? 'y' : j === f.now ? 'n' : ''}" href="${f.href[j]}" ${cur === j ? 'aria-current="true"' : ''}><i>${f.done(j) ? ic('ok') : ''}</i><b>${t}</b><span>${f.notes[j]}</span></a>`).join('')}</div>`;
const roundFive = (r, g) => ({ names: stepNames(g), notes: stepNotes(r), now: r.stage, done: j => stepDone(r, j), href: TAB.map(t => link('contest', r.contest.id, t)), title: `第 ${r.no} ${g.kind === 'prep' ? '轮' : '场'}` });
const stepBar = (r, g, cur) => fiveBar(roundFive(r, g), cur);
function loop(f) {
  const box = $('loop'); if (!box) return;
  const W = box.clientWidth, st = f.now, { names, notes, title: mid } = f, a = 62, b = 142, x0 = Math.max(56, W * .13), x2 = W - x0, xs = [x0, W / 2, x2, W * .66, W * .34], q = 40;
  const seg = [`M${x0} ${a}H${W / 2}`, `M${W / 2} ${a}H${x2}`, `M${x2} ${a}a${q} ${q} 0 0 1 0 ${2 * q}H${xs[3]}`, `M${xs[3]} ${b}H${xs[4]}`, `M${xs[4]} ${b}H${x0}a${q} ${q} 0 0 1 0 ${-2 * q}`];
  const short = t => t.length > 9 ? t.slice(0, 8) + '…' : t;
  box.innerHTML = `<svg role="group" aria-label="${mid}，走到${names[Math.min(st, 4)]}">${[0, 1, 2, 3, 4].sort((i, j) => (i < st) - (j < st)).map(j => `<path d="${seg[j]}" fill="none" stroke="${j < st ? '#fff' : '#ffffff3d'}" stroke-width="7"/>`).join('')}<text class="c" x="${W / 2}" y="111">${mid}</text>${names.map((t, j) => { const x = xs[j], y = j < 3 ? a : b, u = j < 3 ? -35 : 33; return `<a href="${f.href[j]}"><circle cx="${x}" cy="${y}" r="26" fill="transparent"/><circle cx="${x}" cy="${y}" r="${j === st ? 15 : 11}" fill="${j < st ? '#fff' : j === st ? '#ffd24a' : '#15367f'}" stroke="${j > st ? '#8fa6dc' : '#15367f'}" stroke-width="${j > st ? 3 : 4}"/>${j < st ? `<path d="M${x - 4.5} ${y}l3 3.5 6-7" fill="none" stroke="#15367f" stroke-width="2.5"/>` : ''}<text x="${x}" y="${y + u}" ${j === st ? 'style="fill:#ffd24a"' : ''}>${t}</text><text class="s" x="${x}" y="${y + u + (j < 3 ? 17 : 18)}">${short(notes[j])}</text></a>` }).join('')}</svg>`;
}
// 从现在到比赛：能排几轮，先补哪些
function road(P, r) {
  const e = P.event, every = r.every, day = n => new Date(Date.parse(r.next_day) + (n - 1) * every * 864e5).toISOString().slice(0, 10);
  const pickDays = `<label>每轮 <select data-change="every">${[...new Set([1, 7, 14, 21, 28, every])].sort((a, b) => a - b).map(n => `<option value="${n}" ${n === every ? 'selected' : ''}>${n % 7 ? n + ' 天' : n / 7 + ' 周'}</option>`).join('')}</select></label>`;
  const title = `<div class="ch"><h3>从现在到${esc(e.name)}</h3><div class="set">${pickDays}</div></div>`;
  if (!e.date || e.date <= R.today) return `<section class="card">${title}<p class="hint">${e.date ? '比赛日已经过了' : '还没有定比赛日'}，<a href="${link('event', e.id, 'info')}">去填写</a>，就能看到还剩几轮、每轮补什么。</p></section>`;
  const N = Math.max(0, Math.floor(days(r.next_day, e.date) / every) + (r.next_day < e.date ? 1 : 0)), L = P.topics, z = Math.min(P.years, Math.floor(N / 3)), a = Math.min(Math.ceil(L.length / 2), N - z), b = N - a - z, n0 = r.count + 1;
  const span = (from, n) => `第 ${from}${n > 1 ? '–' + (from + n - 1) : ''} 轮`, cut = L.length - a * 2;
  return `<section class="card">${title}<div class="ph">${[[r.count, 'var(--ok)', '已完成', `前 ${r.count} 轮`], [a, '#e0a800', '补弱', `${span(n0, a)}，每轮补 2 个知识点`], [b, 'var(--blue)', '巩固提高', `${span(n0 + a, b)}，按再测结果安排`], [z, 'var(--text)', '整套模拟', `${span(n0 + a + b, z)}，每轮一套往届题目`]].filter(x => x[0] > 0).map(x => `<div style="--f:${Math.max(x[0], 3)};--b:${x[1]}"><b>${x[2]}</b><span>${x[3]}</span></div>`).join('')}</div>${a ? `<ul class="rows" style="margin-top:8px">${Array.from({ length: Math.min(a, 4) }, (_, i) => row(`<b style="width:74px">第 ${n0 + i} 轮</b><span class="hint" style="width:52px">${md(day(i + 1))}</span>${L.slice(i * 2, i * 2 + 2).map(x => `<b>${esc(x.topic)}</b><span class="hint">${level(x.from, x.to)}</span>`).join('')}`)).join('')}</ul>` : ''}<p class="hint" style="margin-top:6px">${cut > 0 ? `轮数不够，还有 ${cut} 个知识点排不下，先排丢分多的。` : '丢分多的知识点先补。每次再测后会重新排。'}</p></section>`;
}
function hub(T, D, aims, care) {
  const two = R.students.filter(s => R.groups.filter(x => x.students.includes(s)).length > 1).length;
  const rows = R.groups.map(x => {
    const r = D.rounds[x.id], L = D.lessons[x.id], t0 = L?.lessons[L.now], K = r ? tasks(r, x).slice(1) : t0 ? lessonTasks(L) : [], k = K.find(k => !k[0]), n = K.filter(k => !k[0]).length, to = h => h.replace(/^#all/, '#' + x.id);
    const [t, p, h, b] = !x.students.length ? ['先加学生', '这里还没有学生', `#${x.id}/class`, '去加学生'] : x.kind === 'teach' && !t0 ? ['先安排课程', '填写每节课讲什么', `#${x.id}/lesson-new`, '去安排'] : x.kind !== 'teach' && !r ? ['还没有人参加过比赛', '', `#${x.id}/home`, '打开'] : k ? [k[1], k[2] + (n > 1 ? `${k[2] ? '。' : ''}后面还有 ${n - 1} 件` : ''), to(k[3]), k[4]] : [t0 ? '看掌握情况' : `等 ${md(r.next_day)} 的下一场比赛`, t0 ? `第 ${t0.no} 节　${esc(t0.topic)}` : '都安排好了', `#${x.id}/home`, '打开'];
    return `<li><div><h3><a href="#${x.id}/home">${esc(x.name)}</a>${kind(x)}</h3><p class="hint">${x.students.length} 人${t0 ? `，第 ${t0.no} 节，共 ${L.lessons.length} 节，${when(t0.day)}上课` : ''}${aims(x) ? '，' + aims(x) : ''}</p></div><div><b>${t}</b><p class="hint">${p}</p></div><a class="btn" href="${h}">${b}</a></li>`;
  });
  return head('今天', `${md(R.today)}，${R.groups.length} 个班级和分组，${R.students.length} 名学生${two ? `，其中 ${two} 人同时在两个以上` : ''}`, `<a class="btn" href="${link('class-new')}">${ic('plus')}新建班级或分组</a>`) + waiting(T.pending) +
    `<div class="main2"><section class="card"><h3>各班各组先做什么</h3>${R.groups.length ? `<ul class="hb">${rows.join('')}</ul>` : '<p class="hint">把学生分成班级或备赛组，就能分开看成绩、目标和每一轮要做的事。</p>'}</section>${care}</div>`;
}
const bar = (f) => { const e = f.estimate, p = v => v / e.max * 100 + '%'; return e.missing.length ? `<div class="st"><span class="hint" style="top:10px;background:var(--card);padding-right:8px">数据不够</span></div>` : `<div class="st">${Object.entries(e.bars).map(([a, v]) => `<span class="l ${a === f.want ? 'g' : ''}" style="left:${p(v)}" title="${esc(a)}线 ${Math.round(v)}"></span>`).join('')}<span class="r" style="left:${p(e.low)};width:calc(${p(e.high)} - ${p(e.low)})"></span><span class="m" style="left:${p(e.value)}" title="估计 ${Math.round(e.value)}"></span></div>` };
// 分数线挨得近时，低的一条写在线的左边；再放不下就不写，鼠标停在线上仍能看到
function scale(e) {
  if (e.missing.length || !Object.keys(e.bars).length) return '';
  let free = 101;
  return `<div class="st">${Object.entries(e.bars).map(([a, v]) => {
    const x = v / e.max * 100, left = x + 24 > Math.min(free, 100);
    if ((left ? x : x + 24) > free) return '';
    free = left ? x - 24 : x;
    return `<span style="left:${x}%;transform:${left ? 'translateX(-100%)' : 'none'}">${esc(a)}线 ${Math.round(v)}</span>`;
  }).join('')}</div>`;
}
const gapText = f => f.gap == null ? '<span class="hint">不能估计</span>' : f.gap > 0 ? `<span>差 <b>${Math.ceil(f.gap)}</b></span>` : `<span class="up">过线 ${Math.floor(-f.gap)}</span>`;
function distance(far, ev) {
  const groups = Map.groupBy ? Map.groupBy(far.students, s => s.event) : far.students.reduce((m, s) => m.set(s.event, [...(m.get(s.event) || []), s]), new Map());
  const ok = far.students.filter(s => s.gap != null), hit = ok.filter(s => s.gap <= 0).length;
  return `<section class="card"><div class="ch"><h3>${ok.length ? `${ok.length} 人有数据，${hit} 人估计能过自己的目标线` : '还不能估计奖项，先看知识点'}</h3>${ok.length ? '<div class="key"><span><i style="background:var(--blue);opacity:.35"></i>估计得分的范围</span><span><i style="width:0;height:13px;border-left:3px solid var(--text);border-radius:0"></i>自己的目标</span></div>' : ''}</div><div class="bd">${[...groups].map(([i, list]) => {
    const axis = scale((list.find(s => s.gap != null) || list[0]).estimate);
    return `<p class="oth"><b><a href="${link('event', i, 'compare')}">${esc(ev[i].name)}</a></b></p>${axis ? `<div class="ax"><span></span>${axis}<span>离目标</span><span>先练</span></div>` : ''}` + list.map(s => `<div><b>${who(s.id)}</b>${bar(s)}${gapText(s)}<span class="p">${s.training[0] ? esc(s.training[0].topic) : '<span class="hint">没有要补的</span>'}</span></div>`).join('')
  }).join('')}</div><p class="hint" style="margin-top:8px">得分用往届题目估计，仅供参考。</p></section>`;
}
const goalPicker = (E, chosen, student) => `<div class="gl2">${chosen.map((i, n) => { const e = E.events.find(e => e.id === i); return `<span class="chip"><a href="${link('event', i, 'compare')}">${esc(e.name)}</a>${n ? `<button class="lk" data-do="goal-first" data-id="${i}" data-s="${student}">设为主要</button>` : chosen.length > 1 ? '<span class="hint">主要</span>' : ''}<button class="lk" data-do="goal-drop" data-id="${i}" data-s="${student}">去掉</button></span>` }).join('')}<select data-change="goal-add" data-s="${student}" aria-label="加一个目标"><option value="">加一个目标</option>${E.events.filter(e => !e.archived && !chosen.includes(e.id)).map(e => `<option value="${e.id}">${esc(e.name)}</option>`).join('')}</select><a href="${link('event-new')}">新建赛事</a></div>`;

// ── 授课：备课、讲课、课堂讲评、课后练习、掌握情况 ──
const LTAB = ['prep', 'teach', 'class', 'home', 'check'], LNAME = ['备课', '讲课', '课堂讲评', '课后练习', '掌握情况'], MASTER = .6;
const when = d => { const n = days(R.today, d); return n === 0 ? '今天' : n === 1 ? '明天' : `${md(d)} ` };
const lh = (x, t) => link('lesson', x.id, t);
function lessonTasks(D) {
  const x = D.lessons[D.now], b = D.lessons[D.now - 1], st = x.stage, h = t => lh(x, t);
  return [[st > 0, st > 0 ? '已经备好课' : `备好第 ${x.no} 节课`, b && b.known > b.ok ? `先复习${esc(b.topic)}，${b.known - b.ok} 人还没掌握` : '选例题', h('prep'), '去备课'],
  [st > 1, st > 1 ? `讲完了${esc(x.topic)}` : `讲${esc(x.topic)}`, '带上学生常犯的错', h('teach'), '去讲课'],
  [st > 2, st > 2 ? '课堂练习讲评过了' : '讲评课堂练习', '学生当堂做几道题，取得成绩', h('class'), '去讲评'],
  [st > 3, st > 3 ? '课后练习已布置' : '布置课后练习', '按课堂练习分成两组', h('home'), '去布置']];
}
const lessonFive = D => { const x = D.lessons[D.now]; return { names: LNAME, notes: [x.stage > 0 ? '备好了' : '选例题', esc(x.topic), x.stage > 2 ? '讲评过了' : '当堂做题', x.stage > 3 ? '已布置' : '分两组', x.known ? `${x.ok} / ${x.known} 人掌握` : '还没有成绩'], now: x.stage, done: j => j < x.stage, href: LTAB.map(t => lh(x, t)), title: `第 ${x.no} 节` } };
function teach(g, D, aims, falling, far, goal) {
  const L = D.lessons, x = L[D.now];
  if (!x) return head(`${esc(g.name)} ${kind(g)}`, `${g.students.length} 人${aims ? '，' + aims : ''}`) + `<div class="next"><div><h3>先安排课程</h3><p>填写每节课讲哪个知识点，就能跟着备课、讲课，看每名学生掌握了没有。</p></div><a class="btn go" href="${link('lesson-new')}">安排课程</a></div><div class="main2">${far || goal}<section class="card"><h3>需要留意</h3>${falling}</section></div>${far ? goal : ''}`;
  const K = lessonTasks(D), n = K.findIndex(k => !k[0]), k = K[n] || [0, '看掌握情况', x.stage > 4 ? '这节课都做完了' : '课后练习有成绩后，关联到这节课', lh(x, 'check'), '去看'], V = L.filter(x => x.over).slice(-6), last = V.at(-1), stuck = D.students.filter(s => s.streak > 1).sort((a, b) => b.streak - a.streak), lack = D.students.filter(s => s.lacking.length), e = D.event;
  return `<section class="hero"><div><h1>${esc(g.name)}</h1><p class="day">第 <b>${x.no}</b> 节，共 ${L.length} 节，${when(x.day)}上课，<b>${g.students.length}</b> 人</p><div class="do"><b>现在先${k[1]}</b><p>${k[2]}</p><a class="btn" href="${k[3]}">${k[4]}</a></div></div><div id="loop"></div></section>
  <div class="main2"><section class="card">${last ? `<div class="ch"><h3>${last.known ? `第 ${last.no} 节讲${esc(last.topic)}，${last.known} 人有成绩，${last.ok} 人掌握了` : `第 ${last.no} 节讲${esc(last.topic)}，还没有成绩`}</h3><div class="key"><span><i class="p"></i>没掌握，低于 60%</span></div></div><div class="scroll"><table><thead><tr><th class="l">学生</th>${V.map(l => `<th><a href="${lh(l, 'check')}">第 ${l.no} 节</a><small>${esc(l.topic)}</small></th>`).join('')}<th>共掌握</th></tr></thead><tbody>${D.students.map(s => `<tr><th>${who(s.id)}</th>${V.map(l => cell(s.each[l.id], { href: lh(l, 'check'), weak: s.each[l.id] != null && s.each[l.id] < MASTER })).join('')}<td><b>${Object.values(s.each).filter(r => r != null && r >= MASTER - 1e-9).length}</b> / ${Object.keys(s.each).length} 节</td></tr>`).join('')}</tbody></table></div><p class="hint" style="margin-top:8px">上课以后的课堂练习、课后练习，和比赛里考到这个知识点的题都算在内。“–”是还没有成绩。</p>` : '<h3>还没有上过课</h3><p class="hint">上完第一节课，这里显示每名学生掌握了哪些。</p>'}</section>
  <section class="card">${todoList('要做的事', K, n)}<h3 class="sub">需要留意</h3><ul class="rows">${stuck.map(s => row(`<b>${who(s.id)}</b><span class="x hint">连续 ${s.streak} 节没掌握</span>`)).join('') || row('没有人连续两节没掌握')}</ul>${lack.length ? `<h3 class="sub">要补课</h3><ul class="rows">${lack.map(s => row(`<b>${who(s.id)}</b><span class="hint">${s.lacking.map(x => esc(x.topic)).join('、')}</span>`)).join('')}</ul>` : ''}</section></div>
  <section class="card"><div class="ch"><h3>课程进度</h3><a class="btn" href="${link('lesson-new')}">加几节课</a></div><div class="crs">${L.map(l => `<a class="${l === x ? 'n' : l.over ? '' : 'f'}" href="${lh(l, l.over && l !== x ? 'check' : 'prep')}"><span>${l.no}　${md(l.day)}</span><b>${esc(l.topic)}</b>${l.over && l.known ? `<div class="meter"><i style="width:${l.ok / l.known * 100}%"></i></div><span>${l.ok} / ${l.known} 人掌握</span>` : ''}</a>`).join('')}</div></section>` +
    (e && e.need ? `<div class="next"><div><h3>课程覆盖了${esc(e.name)}的 ${e.need - e.left.length} / ${e.need} 个往届知识点</h3><p>${e.left.length ? `还没排进课程：${e.left.map(esc).join('、')}` : '都排进去了'}</p></div></div>` : '') + far + goal;
}
PAGES['lesson-new'] = async () => G()?.kind !== 'teach' ? nothing('先在左侧选一个授课的班级') : head('安排课程', '一行一节课，以后可以再加、再改') + `<section class="card"><form data-form="lessons"><div class="fm"><label>第一节的日期<input type="date" name="first" value="${R.today}" required></label><label>每隔几天一节<input type="number" name="every" min="1" max="90" value="7"></label></div><textarea name="text" rows="8" required placeholder="前缀和&#10;二分答案&#10;2027-03-06 最短路" aria-label="每节课讲的知识点"></textarea><p class="hint">写知识点的名称或常用的别名。某一节日期不同时，把日期写在前面，后面的从那天接着排。上过的课也可以补录。</p><div class="acts"><button class="btn go">加入课程</button></div></form></section>`;
PAGES.lesson = async (id, tab = 'prep') => {
  const g = G();
  if (g?.kind !== 'teach') return nothing('先在左侧选一个授课的班级');
  if (!id) { const D = await api('/api/lessons' + query()), x = D.lessons[D.now]; if (!x) return PAGES['lesson-new'](); id = route.args[0] = x.id; tab = LTAB[Math.min(x.stage, 4)] }
  if (!LTAB.includes(tab)) tab = 'prep';
  const [x, W] = await Promise.all([api('/api/lesson' + query({ id })), ['class', 'home'].includes(tab) ? api('/api/works') : null]), on = x.examples.filter(p => p.chosen), known = x.students.filter(s => s.after != null), ok = known.filter(s => s.after >= MASTER - 1e-9);
  const f = { names: LNAME, notes: [`${on.length} 道例题`, esc(x.topic), x.class.length ? `${x.practice.problems.length} 道题` : '还没有成绩', x.assigned ? '已布置' : '分两组', known.length ? `${ok.length} / ${known.length} 人掌握` : '还没有成绩'], now: x.stage, done: j => j < x.stage, href: LTAB.map(t => lh(x, t)) };
  return head(`第 ${x.no} 节　${esc(x.topic)}`, `${when(x.day)}上课，共 ${x.count} 节，${x.students.length} 人`, `<span class="q">${x.previous ? `<a class="btn" href="${lh(x.previous, tab)}">上一节</a>` : ''}${x.next ? `<a class="btn" href="${lh(x.next, tab)}">下一节</a>` : ''}</span>`) + fiveBar(f, LTAB.indexOf(tab)) + LESSON[tab](x, { on, known, ok, W, d: usual(x) });
};
const mark = (x, key, t, p, b) => `<div class="next"><div><h3>${x[key] ? '这一步做完了' : t}</h3><p>${x[key] ? '' : p}</p></div><button class="btn ${x[key] ? '' : 'go'}" data-do="lesson-mark" data-id="${x.id}" data-key="${key}" data-on="${x[key] ? '' : 1}">${x[key] ? '改为没做完' : b}</button></div>`;
const linker = (x, key, t) => `<section class="card"><h3>${t}</h3><p class="hint">练习在 OJ 上建成一场比赛，用 connect 取得成绩后，在这里选它。里面的题都算这节课的知识点。</p><div class="gl2" style="margin-top:10px">${x[key].map(i => { const c = x.contests.find(c => c.id === i); return `<span class="chip">${c ? `<a href="${link('contest', i)}">${esc(c.title)}</a>` : esc(i)}<button class="lk" data-do="unlink" data-id="${x.id}" data-key="${key}" data-c="${esc(i)}">去掉</button></span>` }).join('')}<select data-change="link" data-id="${x.id}" data-key="${key}" aria-label="选一场比赛"><option value="">选一场比赛</option>${x.contests.filter(c => !x.class.includes(c.id) && !x.home.includes(c.id)).map(c => `<option value="${esc(c.id)}">${begun(c.begin)}　${esc(c.title)}</option>`).join('')}</select></div></section>`;
// 例题的平均难度，练习按它上下浮动；例题都没有难度时是 0
const usual = x => { const L = x.examples.filter(p => p.difficulty); return L.length ? Math.round(L.reduce((a, p) => a + p.difficulty, 0) / L.length) : 0 };
const near = (d, a, b) => d ? { min: Math.max(1, d + a), max: Math.max(1, Math.min(10, d + b)) } : {};
const LESSON = {
  prep(x, { on }) {
    const b = x.previous, seen = x.students.filter(s => s.before != null), m = b ? b.missed : [];
    return `<div class="two"><section class="card"><h3>先复习${b ? esc(b.topic) : ''}</h3>${!b ? '<p class="hint">第一节课，没有要复习的。</p>' : !b.known ? '<p class="hint">上一节课还没有成绩。</p>' : m.length ? `<p style="margin-top:6px"><b>${m.length}</b> 人还没掌握：${people(m)}</p><p class="hint" style="margin-top:4px">${m.length >= x.students.length / 2 ? '至少一半人没掌握，建议开头再讲一遍。' : '多数人会了，可以课后单独补。'}</p>` : '<p class="hint">有成绩的都掌握了，可以直接讲新内容。</p>'}</section>
    <section class="card"><h3>这节课讲</h3><form data-form="lesson" data-id="${x.id}"><div class="fm"><label>知识点<input type="text" name="topic" value="${esc(x.topic)}" list="topics" required></label><label>日期<input type="date" name="day" value="${x.day}" required></label></div><datalist id="topics">${x.names.map(t => `<option>${esc(t)}</option>`).join('')}</datalist><div class="acts"><button class="btn">保存</button><button type="button" class="lk" data-do="lesson-remove" data-id="${x.id}">删除这节课</button></div></form><p class="hint" style="margin-top:6px">${seen.length ? `上课前考过，${seen.length} 人做过，${seen.filter(s => s.before >= MASTER - 1e-9).length} 人已达到 60%。` : '上课前没有考过，当作新内容讲。'}</p></section></div>
    <section class="card"><div class="ch"><h3>例题，已选 ${on.length} 道</h3><button class="btn" data-do="copy" data-text="${esc(x.topic)} 3 道">复制选题条件</button></div><p class="hint">比赛考过的题和往届题目里，考这个知识点的自动列出来。</p>${x.examples.length ? `<ul class="rows">${x.examples.map(p => row(`<label class="q"><input type="checkbox" data-example="${esc(p.id)}" data-id="${x.id}" ${p.chosen ? 'checked' : ''}><b>${esc(p.title)}</b></label><span class="hint">${esc(p.from)}${p.difficulty ? `，难度 ${p.difficulty}` : ''}</span><span class="x hint">${p.rate == null ? '学生没做过' : `这个班平均 ${Math.round(p.rate * 100)} 分`}</span>`)).join('')}</ul>` : '<p style="margin-top:8px">还没有这个知识点的题。</p>'}</section>` + mark(x, 'prepared', '备好课了吗', '选好的例题会按难度从低到高列在“讲课”里。', '备好了');
  },
  teach: (x, { on }) => (on.length ? on.map((p, i) => `<section class="card"><div class="ch"><h3>例 ${i + 1}　${esc(p.title)}</h3><span class="hint">${esc(p.from)}${p.difficulty ? `，难度 ${p.difficulty}` : ''}</span></div>${p.notes.length ? `<p class="hint" style="margin-top:4px">学生在这道题上犯过的错：</p><ul class="rows">${p.notes.map(n => row(`${n.cause ? `<span class="tag w">${esc(n.cause)}</span>` : ''}<span style="flex:1 1 220px">${esc(n.summary)}</span><a class="x" href="${link('contest', p.contest, 'code', p.label, n.student)}">看讲评</a>`)).join('')}</ul>` : `<p class="hint" style="margin-top:4px">${p.contest ? `还没有讲评过的代码。<a href="${link('contest', p.contest, 'code', p.label)}">去讲评</a>` : '往届题目，学生没做过，可以当堂练。'}</p>`}</section>`).join('') : nothing('还没有选例题', '在“备课”里选好例题，这里列出学生犯过的错。')) + mark(x, 'taught', '讲完了吗', '接着让学生当堂做几道题。', '讲完了'),
  class(x, { W, d }) {
    const P = x.practice, low = P.students.filter(s => s.rate < MASTER - 1e-9).length;
    const make = !x.class.length && canPick(W) && W.can.contest ? maker(`${route.group}/${x.id}/class`, W, { head: '课堂练习', hint: '学生当堂做，成绩取得后在下面关联。', title: `${x.topic}课堂练习`, start: `${x.day > R.today ? x.day : R.today}T14:00`, hours: 1, groups: [{ topic: x.topic, count: 2, ...near(d, -1, 0) }] }) : '';
    return make + linker(x, 'class', make ? '关联已有的比赛' : '课堂练习') + (P.students.length ? `<section class="card"><h3>${P.students.length - low} 人过关，${low} 人需要帮</h3><div class="scroll"><table><thead><tr><th class="l">学生</th>${P.problems.map(p => `<th><a href="${link('contest', p.contest, 'code', p.label)}">${esc(p.label)}</a><small>${esc(p.title)}</small></th>`).join('')}<th>得分率</th></tr></thead><tbody>${P.students.map(s => `<tr><th>${who(s.id)}</th>${s.cells.map((v, i) => v === false ? '<td>–</td>' : v === null ? '<td class="hint">没有提交</td>' : cell(v, { href: v < 1 ? link('contest', P.problems[i].contest, 'code', P.problems[i].label, s.id) : '' })).join('')}<td><b class="${s.rate < MASTER - 1e-9 ? 'down' : ''}">${pc(s.rate)}</b></td></tr>`).join('')}</tbody></table></div><p class="hint">得分低的排在前面。点没有满分的格子，讲评那份代码。</p></section>` : x.class.length ? nothing('这场练习里没有这个班的学生') : '') + mark(x, 'reviewed', '没过关的都讲到了吗', '接下来按课堂练习的结果分组布置课后练习。', '讲评完了');
  },
  home(x, { W, d }) {
    const P = x.practice.students, lo = P.filter(s => s.rate < MASTER - 1e-9).map(s => s.id), hi = P.filter(s => s.rate >= MASTER - 1e-9).map(s => s.id);
    const ready = canPick(W) && P.length && !x.assigned;
    const part = (t, g, a, b, k, i) => { const q = { topic: x.topic, count: 3, ...near(d, a, b) }; return row(`<div style="flex:1 1 300px"><p><b>${t}</b>　<span class="hint">${g.length} 人，${esc(cond(q))}</span></p><p style="margin-top:4px">${people(g) || '没有人'}</p>${k ? shown(k, i, W) : ''}</div>${k ? kitButtons(k, W, i) : `<button class="btn" data-do="copy" data-text="${esc(cond(q))}">复制选题条件</button>`}${k && k.flow && k.at === i ? `<div style="flex:1 0 100%">${flow(k)}</div>` : ''}`) };
    const two = k => `<section class="card"><h3>按课堂练习分两组</h3>${k ? where(k, W) : ''}<ul class="rows">${part('巩固组', lo, -2, -1, k, 0)}${part('提高组', hi, 0, 1, k, 1)}</ul>${k || !W || x.assigned ? '' : nudge(W)}</section>`;
    return (ready ? kit(`${route.group}/${x.id}/home`, k => { k.W = W; ensure(k, [[-2, -1], [0, 1]].map(r => ({ topic: x.topic, count: 3, ...near(d, ...r) }))); return two(k) }) : P.length ? two() : nothing('还没有课堂练习的成绩', '关联课堂练习之后，这里按得分率 60% 分成两组。')) + mark(x, 'assigned', '课后练习布置好了吗', '在 OJ 上布置好之后标一下。', '标为已布置') + linker(x, 'home', '课后练习的成绩');
  },
  check(x, { known, ok }) {
    const p = r => 4 + r * 92 + '%', bad = known.filter(s => !ok.includes(s)).map(s => s.id);
    return (known.length ? `<section class="card"><div class="ch"><h3>${known.length} 人有成绩，${ok.length} 人掌握了${esc(x.topic)}</h3><div class="key"><span><i class="o"></i>上课前</span><span><i class="f"></i>现在</span><span><i class="d"></i>掌握线 60%</span></div></div><div class="scroll"><table class="list"><thead><tr><th class="l">学生</th><th>得分率</th><th>上课前</th><th>现在</th><th>题数</th></tr></thead><tbody>${x.students.map(s => `<tr><th>${who(s.id)}</th><td style="width:40%"><div class="db"><span class="g" style="left:${p(MASTER)}"></span>${s.before != null && s.after != null ? `<span class="w" style="left:${p(Math.min(s.before, s.after))};width:${Math.abs(s.before - s.after) * 92}%"></span>` : ''}${s.before == null ? '' : `<span class="a" style="left:${p(s.before)}"></span>`}${s.after == null ? '' : `<span class="b" style="left:${p(s.after)}"></span>`}</div></td><td>${s.before == null ? '没考过' : pc(s.before)}</td><td><b class="${s.after != null && s.after < MASTER - 1e-9 ? 'down' : ''}">${s.after == null ? '还没有成绩' : pc(s.after)}</b></td><td>${s.count}</td></tr>`).join('')}</tbody></table></div><p class="hint">课堂练习、课后练习，和上课以后比赛里考到${esc(x.topic)}的题都算在内。</p></section>` : nothing('还没有成绩', '关联课堂练习或课后练习，或者以后的比赛考到这个知识点，这里就会显示。')) +
      (bad.length ? `<div class="next"><div><h3>${bad.length} 人还没掌握</h3><p>${people(bad)}${x.next ? `。会列在第 ${x.next.no} 节的课前复习里。` : ''}</p></div>${x.next ? `<a class="btn" href="${lh(x.next, 'prep')}">看第 ${x.next.no} 节</a>` : ''}</div>` : '') + linker(x, 'home', '课后练习的成绩');
  },
};
// ── 题目：算砚的页面 ──
// 算砚的页面放在单独的位置，换到别的页面再回来时不用重新打开
let deskUrl = '', poll = 0;
PAGES.problems = async () => {
  const D = await api('/api/problems' + (PAGES.problems.seen ? '' : '?again=1')), p = D.plugin, j = D.job;
  PAGES.problems.seen = true;
  const title = '题目', note = '出题、验题、造数据在算砚里做', busy = j.running;
  clearTimeout(poll);
  if (busy) poll = setTimeout(() => route.page === 'problems' && draw(true), 700);
  const log = j.lines.length && (busy || j.error) ? `<ul class="rows">${j.lines.slice(-6).map(t => row(esc(t))).join('')}</ul>` : '', fail = j.error && !busy ? `<p class="warnb" role="alert" style="white-space:pre-wrap">${esc(j.error)}</p>` : '';
  if (!p.ready || busy && j.kind === 'install') return head(title, note) + `<section class="card"><h3>${busy ? '正在安装算砚' : p.version ? '算砚的版本太旧' : '还没有安装算砚'}</h3><p class="hint">算砚负责题目：出题、验题、造数据、发布题目、创建比赛。装在你的用户文件夹里，不需要管理员权限，不改动电脑上的其他设置。没有 Node.js 时会一起下载，约 40 到 60 MB。</p>${log}${fail}${busy ? '' : `<div class="acts"><button class="btn go" data-do="install">${p.version ? '更新' : '一键安装'}</button></div>`}</section>`;
  if (!D.folder || route.args[0] === 'folder') return head(title, note) + `<section class="card"><h3>题目放在哪个文件夹</h3><p class="hint">写完整的位置。已经在用算砚的，写原来的题目文件夹。</p><form data-form="folder"><input type="text" name="path" value="${esc(D.folder)}" required placeholder="例如 D:\\题目" aria-label="题目文件夹" style="max-width:520px"><div class="set" style="margin-top:10px"><label><input type="checkbox" name="create">没有这个文件夹时新建</label></div><div class="acts"><button class="btn go">使用这个文件夹</button></div></form></section>`;
  if (busy || !D.page) return head(title, note) + `<section class="card"><h3>${busy ? '正在启动算砚' : '算砚 ' + esc(p.version)}</h3><p class="hint">题目文件夹：${esc(D.folder)}　<a href="${link('problems', 'folder')}">换一个</a></p>${fail}${busy ? '' : '<div class="acts"><button class="btn go" data-do="open-desk">打开</button></div>'}</section>`;
  const W = (await api('/api/weak' + query())).topics.filter(t => t.weak).slice(0, 5);
  const bar = `<div class="dk"><b>${G() ? esc(G().name) : '全体学生'}的弱点</b>${W.map(t => `<button class="chip" data-do="copy" data-text="${esc(t.topic)}" title="复制名称，到下面搜索">${esc(t.topic)} ${pc(t.rate)}</button>`).join('') || '<span class="hint">没有得分率低于 40% 的知识点</span>'}<span class="x"><a href="${link('problems', 'folder')}">换文件夹</a>　<button class="lk" data-do="install">更新算砚</button></span></div>`;
  if (!D.page.embeds) return head(title, note) + bar + `<section class="card"><h3>这个版本的算砚不能嵌进来</h3><p class="hint">算砚 ${esc(p.version)} 要在新窗口里打开。更新到 0.10.0 或更高版本，就直接显示在这里。</p><div class="acts"><button class="btn go" data-do="install">更新</button><a class="btn" href="${esc(D.page.url)}" target="_blank" rel="noopener">在新窗口打开算砚</a></div></section>`;
  return { desk: bar, url: D.page.url };
};
// 让算砚跟着算迹的明暗和配色。消息的写法见算砚仓库的 docs/api.md
const dark = matchMedia('(prefers-color-scheme: dark)');
function paintDesk() {
  const frame = document.querySelector('#desk iframe');
  if (!frame) return;
  const css = getComputedStyle(document.documentElement), colors = {};
  for (const [name, own] of Object.entries({ page: 'page', background: 'card', text: 'text', textSecondary: 't2', border: 'line', borderStrong: 'line2', accent: 'brand', accentFill: 'fill', danger: 'bad', warning: 'warn', success: 'ok' })) colors[name] = css.getPropertyValue('--' + own).trim();
  frame.contentWindow.postMessage({ type: 'algohone:theme', scheme: css.colorScheme, colors }, new URL(deskUrl).origin);
}
dark.addEventListener('change', paintDesk);
addEventListener('message', e => {
  const frame = document.querySelector('#desk iframe');
  if (frame && e.source === frame.contentWindow && e.origin === new URL(deskUrl).origin && e.data?.type === 'algohone:ready') paintDesk();
});
function showDesk(v) {
  const box = $('desk');
  box.hidden = !v; $('out').hidden = !!v;
  if (!v) return;
  if (deskUrl !== v.url) { deskUrl = v.url; box.innerHTML = '<div id="dkbar"></div><iframe title="算砚" allow="clipboard-write"></iframe>'; box.querySelector('iframe').src = v.url }
  $('dkbar').innerHTML = v.desk;
}

// ── 设置 ──
PAGES.setup = async () => {
  const [{ makeup: m }, W] = await Promise.all([api('/api/settings'), api('/api/works')]);
  return head('设置', '') + ME.whose() + parts(W) + `<section class="card"><h3>补课规则</h3><p class="hint">默认不用。打开之后，学生加入一个授课班时，列出加入以前讲过、他又没有达到的课。</p><form data-form="makeup"><div class="set" style="margin-top:10px"><label><input type="checkbox" name="on" ${m.on ? 'checked' : ''}>使用补课规则</label><label>得分率低于 <input type="number" name="line" min="1" max="100" value="${m.line}" style="width:76px;min-height:36px;padding:0 8px"> % 要补</label><label><input type="checkbox" name="other" ${m.other ? 'checked' : ''}>上课以前的比赛成绩也算</label></div><p class="hint" style="margin-top:8px">没有成绩的课也列为要补。</p><div class="acts"><button class="btn go">保存</button></div></form></section>`;
};

// ── 学生与班级 ──
const pendingDay = m => m.from > R.today ? `${ymd(m.from)} 加入` : m.to ? `${ymd(m.to)} 离开` : '';
PAGES.class = async () => {
  const g = G(), list = g ? [...g.students, ...R.students.filter(s => !g.students.includes(s) && since(s, g.id))] : R.students;
  const check = s => `<input type="checkbox" data-sel="${s}" ${pick.students.has(s) ? 'checked' : ''} aria-label="选 ${esc(nm(s))}">`;
  const all = list.length ? `<button class="lk" data-do="all">${list.every(s => pick.students.has(s)) ? '全不选' : '全选'}</button>` : '';
  const undo = R.undo ? `<div class="next"><div><h3>最近一次调整</h3><p>${esc(R.undo.text)}</p></div><button class="btn" data-do="undo" data-id="${R.undo.id}">撤销</button></div>` : '';
  const form = await moveForm(list);
  if (!g) return head('学生与班级', `${R.students.length} 名学生，${R.groups.length} 个班级和分组`, `<a class="btn go" href="${link('class-new')}">${ic('plus')}新建班级或分组</a>`) + undo +
    (R.groups.length ? `<section class="card"><h3>班级和分组</h3><ul class="rows">${R.groups.map(x => row(`<b style="flex:1 1 170px">${esc(x.name)}</b>${kind(x)}<span>${x.students.length} 人</span><a class="btn" href="#${x.id}/class">管理学生</a>`)).join('')}</ul></section>` : '') +
    (R.students.length ? `<section class="card"><div class="ch"><h3>调整班级</h3>${all}</div>${pick.to && !pick.students.size && R.groups.some(x => x.id === pick.to) ? `<p class="warnb">勾选要加入${esc(R.groups.find(x => x.id === pick.to).name)}的学生。</p>` : ''}<div class="scroll"><table class="list mx"><thead><tr><th class="l">学生</th>${R.groups.map(x => `<th>${esc(x.name)}</th>`).join('')}</tr></thead><tbody>${list.map(s => `<tr><th><span class="q">${check(s)}${who(s)}</span></th>${R.groups.map(x => { const m = since(s, x.id), old = !m && R.members.find(m => m.student === s && m.group === x.id); return `<td>${m ? `${ic('ok')}${pendingDay(m) ? ` <span class="hint">${pendingDay(m)}</span>` : ''}` : old ? `<span class="hint">${ymd(old.to)} 离开</span>` : ''}</td>` }).join('')}</tr>`).join('')}</tbody></table></div>${form}</section>` : START);
  const gone = R.students.filter(s => !since(s, g.id) && R.members.some(m => m.student === s && m.group === g.id));
  return head(`${esc(g.name)} ${kind(g)}`, `${g.students.length} 人`, `<span class="q"><button class="btn" data-do="rename">改名</button>${R.members.some(m => m.group === g.id) ? '' : '<button class="btn" data-do="remove">删除</button>'}</span>`) + undo +
    `<section class="card"><div class="ch"><h3>学生</h3><span class="q"><button class="btn" data-do="join">加学生</button>${all}</span></div>${list.length ? `<div class="scroll"><table class="list"><thead><tr><th class="l">学生</th><th class="l">加入</th><th class="l">同时还在</th></tr></thead><tbody>${list.map(s => { const m = since(s, g.id); return `<tr><th><span class="q">${check(s)}${who(s)}</span></th><td class="l">${ymd(m.from)}${pendingDay(m) ? ` <span class="tag w">${m.to ? pendingDay(m) : '还没到日期'}</span>` : ''}</td><td class="l hint">${R.groups.filter(x => x !== g && x.students.includes(s)).map(x => esc(x.name)).join('、') || '–'}</td></tr>` }).join('')}</tbody></table></div>${form}` : '<p class="hint" style="margin-top:8px">还没有学生。点“加学生”，从已有的学生里勾选，可以一次选多人。</p>'}${gone.length ? `<p class="hint" style="margin-top:12px">离开的学生：${gone.map(who).join('、')}。在这里时的成绩仍然算进当时的班级统计。</p>` : ''}</section>`;
};
const moving = () => ({ students: [...pick.students], day: pick.day || R.today, leave: pick.leave ?? route.group, to: pick.to === 'out' ? '' : pick.to });
async function moveForm(list) {
  pick.students.forEach(s => list.includes(s) || pick.students.delete(s));
  if (!pick.students.size) return `<p class="hint" style="margin-top:10px">${R.groups.length ? '勾选学生，可以一起加入、换到别的班级或分组，或者退出。' : '先新建一个班级或分组，再把学生放进去。'}</p>`;
  const v = moving();
  let plan = '';
  if (pick.to) {
    try {
      const p = await api('/api/roster/plan', v), n = p.go.length + p.stay.length;
      plan = `<div class="warnb"><b>${p.errors.length ? '还不能这样改' : '会这样改'}</b><ul>${p.lines.map(t => `<li>· ${esc(t)}</li>`).join('')}${p.errors.length || !n ? '' : '<li>· 以前的成绩、讲评和弱点都保留，以前的班级统计不变</li>'}</ul></div>` + (p.errors.length || !n ? '' : '<div class="acts"><button class="btn go" data-do="move">确认</button><button class="btn" data-do="cancel">取消</button><span class="hint">确认后还可以撤销。</span></div>');
    } catch (e) { plan = `<div class="warnb">${esc(e.message)}</div>` }
  }
  return `<div class="mvb"><b>调整班级，已选 ${pick.students.size} 人：${v.students.map(s => esc(nm(s))).join('、')}</b><label>离开<select data-change="leave"><option value="">不离开，原来的都留着</option>${R.groups.map(x => `<option value="${x.id}" ${x.id === v.leave ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label><label>去哪里<select data-change="to"><option value="">请选择</option>${R.groups.filter(x => x.id !== v.leave).map(x => `<option value="${x.id}" ${x.id === pick.to ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}${v.leave ? `<option value="out" ${pick.to === 'out' ? 'selected' : ''}>不去别处，只退出</option>` : ''}</select></label><label>从哪天起<input type="date" data-change="day" value="${v.day}"></label></div>${plan}`;
}
PAGES['class-new'] = async () => head('新建班级或分组', '数量不限，以后可以改名') + `<section class="card"><form data-form="group"><div class="fm"><label>名称<input type="text" name="name" maxlength="30" required placeholder="例如 周六普及班"></label><label>做什么<select name="kind"><option value="teach">授课</option><option value="prep">备赛</option><option value="day">日常</option></select></label></div><div class="acts"><button class="btn go">新建，然后加学生</button></div></form></section>`;

// ── 目标赛事 ──
const COUNT = { papers: n => `往届 ${n} 道`, outline: () => '考纲', lines: () => '分数线' };
PAGES.events = async () => {
  const E = await api('/api/events'); PAGES.events.data = E;
  return head('目标赛事', self() ? '数量不限，可以选几个做目标' : '数量不限，一个班级或分组、一名学生都可以选几个', `<a class="btn go" href="${link('event-new')}">${ic('plus')}新建赛事</a>`) + (E.events.length ? `<section class="card"><div class="set"><input type="text" id="find" value="${esc(find.text)}" placeholder="搜索赛事" aria-label="搜索赛事" style="margin:0;width:220px"><select data-change="category" aria-label="分类"><option value="">全部分类</option>${[...new Set(E.events.map(e => e.category).filter(Boolean))].map(c => `<option ${c === find.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select><label><input type="checkbox" data-change="archived" ${find.archived ? 'checked' : ''}>看已归档的</label></div><div id="found">${eventRows(E)}</div></section>` : nothing('还没有赛事', '什么赛事都可以建，例如校赛、市赛、省选、夏令营选拔，只有名称必须填。'));
};
function eventRows(E) {
  const q = find.text.trim().toLowerCase(), L = E.events.filter(e => e.archived === find.archived && (!find.category || e.category === find.category) && (e.name + e.category).toLowerCase().includes(q)).sort((a, b) => (a.date || '9').localeCompare(b.date || '9'));
  return L.length ? `<div class="scroll"><table class="list"><thead><tr><th class="l">赛事</th><th class="l">比赛日</th><th class="l">谁在准备</th><th class="l">资料</th><th></th></tr></thead><tbody>${L.map(e => `<tr><th><a href="${link('event', e.id, e.count.papers ? 'compare' : 'info')}">${esc(e.name)}</a><small>${[e.category, e.scoring === 'points' ? '按分' : '按过题数'].filter(Boolean).map(esc).join('，')}</small></th><td class="l">${e.date ? `${ymd(e.date)}${e.date > E.today ? ` <span class="hint">还有 ${days(E.today, e.date)} 天</span>` : ''}` : '<span class="hint">没有定</span>'}</td><td class="l">${[...e.groups.map(esc), e.students ? `${e.students} 人自己选的` : ''].filter(Boolean).join('、') || '<span class="hint">–</span>'}</td><td class="l hint">${Object.keys(COUNT).filter(k => e.count[k]).map(k => COUNT[k](e.count[k])).join('、') || '还没有录入'}</td><td><a class="btn" href="${link('event-new', e.id)}">复制</a></td></tr>`).join('')}</tbody></table></div>` : '<p class="hint" style="margin-top:12px">没有符合的赛事。</p>';
}
const fields = (e, all) => `<div class="fm"><label>名称<input type="text" name="name" value="${esc(e.name)}" maxlength="30" required placeholder="例如 校赛、省选、夏令营选拔"></label><label>分类<input type="text" name="category" value="${esc(e.category)}" maxlength="12" list="cats" placeholder="自己起名，例如 校内"></label><label>成绩怎样算<select name="scoring"><option value="points">按分，有部分分</option><option value="solved" ${e.scoring === 'solved' ? 'selected' : ''}>按过题数，没有部分分</option></select></label><label>比赛日<input type="date" name="date" value="${e.date || ''}"></label><label>题数<input type="number" name="problems" min="1" max="50" value="${e.problems ?? ''}"></label><label>每题满分<input type="number" name="full" min="1" value="${e.full ?? ''}" placeholder="不填按 100"></label><label>时长，小时<input type="number" name="hours" min="0.5" step="0.5" value="${e.hours ?? ''}"></label></div><datalist id="cats">${[...new Set([...all.map(e => e.category), '全国', '省市', '校内', '选拔', 'XCPC'].filter(Boolean))].map(c => `<option>${esc(c)}</option>`).join('')}</datalist>`;
PAGES['event-new'] = async from => {
  const E = await api('/api/events'), copy = E.events.find(e => e.id === from), t = E.templates[+(from || '').slice(1)], e = copy ? { ...copy, name: copy.name + ' 副本' } : from?.[0] === 't' && t || {};
  return head('新建赛事', copy ? `照${esc(copy.name)}复制，往届题目、考纲和分数线一起带过来` : '只有名称必须填') + `<section class="card"><label class="hint">从哪里开始<select data-change="from" style="display:block;margin-top:4px"><option value="">空白</option><optgroup label="模板，只带赛制">${E.templates.map((x, i) => `<option value="t${i}" ${from === 't' + i ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</optgroup>${E.events.length ? `<optgroup label="复制">${E.events.map(x => `<option value="${x.id}" ${x.id === from ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</optgroup>` : ''}</select></label><form data-form="event" data-copy="${copy ? copy.id : ''}">${fields(e, E.events)}<div class="acts"><button class="btn go">建立</button><span class="hint">往届题目、考纲和分数线建好后再录，不录也能用。</span></div></form></section>`;
};
const TABS = { compare: '差距', award: '奖项参考', train: '训练单', papers: '往届题目', outline: '考纲', info: '基本信息' };
PAGES.event = async (id, tab = 'compare', student = '') => {
  if (!TABS[tab]) tab = 'compare';
  const [D, all] = await Promise.all([api('/api/event' + query({ id, student })), api('/api/events')]), e = D.event, name = self() ? '我' : student ? esc(nm(student)) : '全体学生';
  const ok = D.compare.filter(x => x.past && x.state === 'ok').length, n = D.compare.filter(x => x.past).length, years = [...new Set(e.papers.map(p => p.year))], unit = e.scoring === 'points' ? '分' : '题';
  const sub = { compare: n ? `${n} 个知识点，达到 ${ok} 个` : '还没有往届题目', award: D.estimate.missing.length ? '数据不足' : `把握${D.estimate.sure}`, train: D.training.length ? `先补 ${D.training.slice(0, 2).map(x => esc(x.topic)).join('、')}` : '没有要补的', papers: `${e.papers.length} 道`, outline: e.outline.length ? `${e.outline.length} 个知识点` : '还没有录入', info: [e.problems && `${e.problems} 题`, e.hours && `${e.hours} 小时`].filter(Boolean).join('，') || '可以不填' };
  const choose = D.people.length && !self() ? `<select data-change="whose" data-id="${id}" data-tab="${tab}" aria-label="看谁"><option value="">全体学生</option>${D.people.map(s => `<option value="${s}" ${s === student ? 'selected' : ''}>${esc(nm(s))}</option>`).join('')}</select>` : '';
  return head(esc(e.name) + (e.archived ? ' <span class="tag">已归档</span>' : ''), [e.category, all.scoring[e.scoring], e.date && `${ymd(e.date)} 比赛`].filter(Boolean).map(esc).join('，'), choose) +
    `<div class="sg">${Object.entries(TABS).map(([k, t]) => `<a href="${link('event', id, k, ...(student ? [student] : []))}" ${k === tab ? 'aria-current="true"' : ''}><b>${t}</b><span>${sub[k]}</span></a>`).join('')}</div>` + EVENT[tab](e, D, { name, years, unit, all, student });
};
const paste = (kind, id, hint, example) => `<section class="card"><h3>录入</h3><p class="hint">${hint}</p><form data-form="paste" data-id="${id}" data-kind="${kind}"><textarea name="text" rows="4" placeholder="${example}"></textarea><div class="acts"><button class="btn go">加入</button></div></form></section>`;
const dropBtn = (e, kind, i) => `<button class="lk" data-do="drop" data-id="${e.id}" data-kind="${kind}" data-index="${i}">删除</button>`;
const EVENT = {
  compare(e, D, { name, years }) {
    if (!D.compare.length) return nothing('还不能比较', '先录入往届题目或考纲。', `<a class="btn" href="${link('event', e.id, 'papers')}">录入往届题目</a>`);
    const st = Object.fromEntries(D.compare.map(x => [x.topic, x.state])), worst = p => ['no', 'low', 'gap', 'ok'].find(s => p.topics.some(t => st[t] === s)), rate = e.scoring === 'points' ? '得分率' : '过题率';
    return (years.length ? `<section class="card"><div class="ch"><h3>${name}做往届题目，知识点够不够</h3><div class="key">${[['达到', '--ok'], ['有差距', '--bad'], ['没练到或没练过', '--dot']].map(([t, c]) => `<span><i style="background:var(${c})"></i>${t}</span>`).join('')}</div></div><div class="scroll"><table><tbody>${years.map(y => { const P = e.papers.filter(p => p.year === y); return `<tr><th>${esc(y)}</th>${P.map(p => `<td class="pb ${worst(p)}"><b>${esc(p.label)} ${esc(p.title)}</b><small>${p.topics.map(esc).join('、')}，难度 ${p.difficulty}${p.passed == null ? '' : `，正赛 ${p.passed}% 通过`}</small></td>`).join('')}</tr>` }).join('')}</tbody></table></div></section>` : '') +
      `<section class="card"><h3>每个知识点</h3><div class="scroll"><table class="list"><thead><tr><th class="l">知识点</th><th>往届考过</th><th>赛事难度</th><th>现在稳的难度</th><th>${rate}</th><th class="l">差距</th></tr></thead><tbody>${D.compare.map(x => `<tr><th>${esc(x.topic)}${x.outside ? '<small>考纲外</small>' : ''}</th><td>${x.past ? x.past + ' 次' : '只在考纲里'}</td><td>${x.level}</td><td>${x.steady || '–'}</td><td>${pc(x.rate)}</td><td class="l"><span class="tag ${STATE[x.state][1]}">${STATE[x.state][0]}</span></td></tr>`).join('')}</tbody></table></div><p class="hint">${rate}只用不低于赛事难度减 1 的题算，没有填难度的题也算在内，满 60% 算“达到”。${e.scoring === 'solved' ? '满分才算过题。' : ''}</p></section>`;
  },
  award(e, D, { name, unit }) {
    const A = D.estimate, bars = Object.keys(A.bars), at = (y, a) => { const v = e.lines.filter(l => l.year === y && l.award === a).map(l => l.value); return v.length ? v.reduce((x, y) => x + y) / v.length : null };
    return (A.missing.length ? `<section class="card"><h3>数据不足，先不给参考</h3><p class="hint">还缺：</p><ul class="rows">${A.missing.map(m => row(esc(m))).join('')}</ul></section>` :
      `<section class="card"><div class="nums"><div><b>${Math.round(A.low)}–${Math.round(A.high)}</b><span>${name}估计能得的${unit}数</span></div>${bars.map(a => `<div><b>${Math.round(A.bars[a])}</b><span>${esc(a)}线，各年平均</span></div>`).join('')}<div><b>${A.sure}</b><span>把握</span></div></div><div class="scroll"><table class="list"><thead><tr><th class="l">年份或赛站</th><th>估计</th><th>范围</th>${bars.map(a => `<th>${esc(a)}线</th>`).join('')}</tr></thead><tbody>${A.years.map(y => `<tr><th>${esc(y.year)}</th><td><b>${Math.round(y.value * 10) / 10}</b></td><td>${Math.round(y.low)}–${Math.round(y.high)}</td>${bars.map(a => `<td>${at(y.year, a) == null ? '–' : Math.round(at(y.year, a))}</td>`).join('')}</tr>`).join('')}</tbody></table></div><p class="hint">每道往届题先看同知识点、难度相近的题得了几成，没有就只看难度相近的题，并把范围放宽。没有计入考场发挥和各地名额的变化，仅供参考。</p></section>`) +
      paste('lines', e.id, `分数线，每行一条：年份或赛站、地区、奖项、${unit}数，用空格或逗号隔开，也可以从表格粘贴。`, e.scoring === 'points' ? '2025 本省 一等 分数' : '2025西安 全国 银牌 题数').replace('<h3>录入</h3>', '<h3>录入分数线</h3>') + (e.lines.length ? `<section class="card"><h3>已录入 ${e.lines.length} 条</h3><ul class="rows">${e.lines.map((l, i) => row(`<b>${esc(l.year)}</b><span>${esc(l.region)}</span><span>${esc(l.award)}</span><span>${l.value}</span><span class="x">${dropBtn(e, 'lines', i)}</span>`)).join('')}</ul></section>` : '');
  },
  train(e, D, { name, unit }) {
    return `<section class="card"><div class="ch"><h3>${name}的训练单</h3></div><p class="hint">${e.papers.length ? '按往届题目估计，丢分多的先补。从现在稳的难度往上，一级一级练到赛事难度。' : '还没有往届题目，先按弱点列出。'}</p>${D.training.length ? `<ol class="rows">${D.training.map((x, i) => row(`<b>${i + 1}</b><b>${esc(x.topic)}</b><span class="hint">${x.to ? `难度 ${x.from && x.from < x.to ? x.from + '–' : ''}${x.to}` : ''}</span><span class="x hint">${x.lost == null ? `得分率 ${pc(x.rate)}` : `平均每年约丢 ${x.lost < 10 ? x.lost.toFixed(1) : Math.round(x.lost)} ${unit}`}</span>`)).join('')}</ol>` : `<p style="margin-top:8px">${e.papers.length ? '往届知识点都达到了。' : '没有明显弱点。'}</p>`}</section>`;
  },
  papers: e => paste('papers', e.id, '每行一道：年份或赛站、题号、题名、知识点、难度（1–10），后面可以加正赛通过率。用空格或逗号隔开，也可以从表格粘贴。一道题有几个知识点时用顿号连起来。同一年同一题号再录一次是更新。只录索引，不收题面和数据。', '2025 A 题名 模拟、字符串 3') +
    (e.papers.length ? `<section class="card"><h3>已录入 ${e.papers.length} 道</h3><div class="scroll"><table class="list"><thead><tr><th class="l">年份或赛站</th><th class="l">题目</th><th class="l">知识点</th><th>难度</th><th>正赛通过率</th><th></th></tr></thead><tbody>${e.papers.map((p, i) => `<tr><td class="l">${esc(p.year)}</td><th>${esc(p.label)} ${esc(p.title)}</th><td class="l">${p.topics.map(esc).join('、')}</td><td>${p.difficulty}</td><td>${p.passed == null ? '–' : p.passed + '%'}</td><td>${dropBtn(e, 'papers', i)}</td></tr>`).join('')}</tbody></table></div></section>` : ''),
  outline: e => paste('outline', e.id, '每行一个：知识点、难度（1–10）。考纲里有、往届没考过的知识点也会出现在差距里。', '队列 3') + (e.outline.length ? `<section class="card"><h3>已录入 ${e.outline.length} 个知识点</h3><ul class="olx">${e.outline.map((x, i) => `<li>${esc(x.topic)} <span class="hint">难度 ${x.difficulty}</span>${dropBtn(e, 'outline', i)}</li>`).join('')}</ul></section>` : ''),
  info: (e, D, { all }) => `<section class="card"><form data-form="event" data-id="${e.id}">${fields(e, all.events)}<div class="acts"><button class="btn go">保存</button></div></form></section><section class="card"><div class="acts" style="margin:0"><a class="btn" href="${link('event-new', e.id)}">复制一份再改</a><button class="btn" data-do="archive" data-id="${e.id}" data-on="${e.archived ? '' : 1}">${e.archived ? '取消归档' : '归档'}</button>${all.events.find(x => x.id === e.id).groups.length || all.events.find(x => x.id === e.id).students ? '' : `<button class="btn" data-do="event-remove" data-id="${e.id}">删除</button>`}<span class="hint">归档后不再出现在选目标的地方，资料都还在。</span></div></section>`,
};

// ── 成绩跟踪 ──
PAGES.students = async () => {
  const D = await api('/api/track' + scoped());
  if (!D.contests.length) return head('成绩跟踪', '') + START;
  const L = D.students.slice().sort((a, b) => (a.change ?? 9) - (b.change ?? 9));
  return head('成绩跟踪', '每名学生在多场比赛里的变化', picker()) + (L.length ? `<section class="card"><div class="ch"><h3>每场比赛的得分率</h3>${SCALE}</div><div class="scroll"><table><thead><tr><th class="l">学生</th>${D.contests.map(c => `<th><a href="${link('contest', c.id)}">${esc(c.title)}</a><small>${begun(c.begin)}</small></th>`).join('')}<th>合计</th><th>相对全体的变化</th><th></th></tr></thead><tbody>${L.map(t => `<tr><th>${who(t.id)}</th>${D.contests.map(c => cell(t.contests.find(x => x.id === c.id)?.rate)).join('')}${cell(t.total, { weak: t.total != null && t.total < WEAK })}<td>${sg(t.change)}</td><td class="l">${TREND[t.trend]}</td></tr>`).join('')}<tr><th>全体平均</th>${D.contests.map(c => cell(c.average)).join('')}${cell(D.average)}<td></td><td></td></tr></tbody></table></div><p class="hint">变化按“与全体平均的差”算：最近两场减去最初两场，单位是百分点，至少参加 4 场。变化达到 10，并且名次也同方向变化，才标“在进步”或“在退步”。${route.group ? '全体平均只算比赛当天的成员。' : ''}</p></section>` : nothing('还没有学生', '', '<button class="btn go" data-do="join">加学生</button>'));
};
PAGES.student = async id => {
  const g = G(), [D, aim, E, C] = await Promise.all([api('/api/student' + scoped({ id })), g?.students.includes(id) ? api('/api/goals' + query({ student: id })) : null, g ? api('/api/events') : null, g?.kind === 'teach' ? api('/api/lessons' + query()) : null]), T = D.track, now = D.members.filter(m => !m.to || m.to > R.today);
  const two = L => L.reduce((a, c) => a + c.gap, 0) / L.length, say = x => { const n = Math.round(x * 100); return n ? `比全体平均${n > 0 ? '高' : '低'} ${Math.abs(n)} 个百分点` : '与全体平均持平' };
  return head(`${esc(nm(id))} ${TREND[T.trend]}`, T.change == null ? '参加的比赛不到 4 场，还看不出变化' : `最初两场${say(two(T.contests.slice(0, 2)))}，最近两场${say(two(T.contests.slice(-2)))}`, picker()) +
    `<section class="card"><div class="ch"><h3>${now.length ? `现在在 ${now.length} 个班级或分组里` : '还不在任何班级或分组里'}</h3><button class="btn" data-do="adjust" data-s="${id}">调整班级</button></div>${D.members.length ? `<ol class="tl">${D.members.slice().sort((a, b) => !!(a.to && a.to <= R.today) - !!(b.to && b.to <= R.today)).map(m => { const x = R.groups.find(x => x.id === m.group); return `<li class="${m.to && m.to <= R.today ? 'o' : ''}"><div><b>${esc(x.name)}</b> ${kind(x)} <span class="hint">${ymd(m.from)} 加入${m.to ? `，${ymd(m.to)} 离开` : ''}</span></div></li>` }).join('')}</ol>` : ''}</section>` +
    (C ? courses(C, id) : '') +
    (aim ? `<section class="card"><div class="ch"><h3>${aim.own ? '自己的目标' : '目标，跟全组一样'}</h3>${aim.own ? `<button class="lk" data-do="goal-reset" data-s="${id}">改回跟全组一样</button>` : ''}</div>${goalPicker(E, aim.chosen, id)}${goalRows(aim, id)}</section>` : '') +
    (T.contests.length ? trackCard(D) : nothing('选中的比赛都没有参加')) +
    `<section class="card"><h3>弱点</h3>${D.weak.length ? D.weak.map(w => `<div style="margin-top:14px"><p>${topicTag(w.topic)} <b>${pc(w.rate)}</b> <span class="hint">全体 ${pc(w.everyone)}，考过 ${w.problems.length} 道${w.sure ? '' : '，题少，仅供参考'}</span>　<span class="tag o">${w.shared ? '全体也弱，课上讲' : '自己弱，单独补'}</span></p><div class="scroll" style="margin-top:4px"><table class="list"><tbody>${w.problems.map(p => `<tr><th><a href="${link('contest', p.contest)}">${esc(p.label)} ${esc(p.title)}</a><small>${esc(D.contests.find(c => c.id === p.contest)?.title)}</small></th><td>${pc(p.rate)}</td><td class="l wr" style="width:58%">${p.review ? `<a href="${link('contest', p.contest, 'code', p.label, id)}">看讲评</a> ${p.review.cause ? `<span class="tag w">${esc(p.review.cause)}</span> ` : ''}${esc(p.review.summary)}` : `<a href="${link('contest', p.contest, 'code', p.label, id)}">看代码</a>`}</td></tr>`).join('')}</tbody></table></div></div>`).join('') : '<p class="hint">没有得分率低于 40% 且考过 2 道以上的知识点。</p>'}</section>`;
};
const goalRows = (aim, id) => `${aim.goals.map(f => `<div style="margin-top:16px"><div class="ch"><b>${esc(f.name)}${f.gap == null ? '' : f.gap > 0 ? `：估计 ${Math.round(f.estimate.value)}，离${esc(f.want)}线差 ${Math.ceil(f.gap)}` : `：估计 ${Math.round(f.estimate.value)}，能过${esc(f.want)}线`}</b>${Object.keys(f.estimate.bars).length ? `<label class="hint">奖项 <select data-change="award" data-s="${id}" data-id="${f.event}">${Object.keys(f.estimate.bars).map(a => `<option ${a === f.want ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select></label>` : ''}</div>${f.estimate.missing.length ? `<p class="hint">还不能估计：${f.estimate.missing.map(esc).join('；')}。</p>` : `<div class="one"><div class="ax">${scale(f.estimate)}</div>${bar(f)}</div>`}${f.training.length ? `<p style="margin-top:6px">先练 ${f.training.map(x => esc(x.topic)).join('、')}　<a href="${link('event', f.event, 'train', id)}">看训练单</a></p>` : ''}</div>`).join('')}`;
function trackCard(D) {
  const T = D.track;
  return `<section class="card"><div class="ch"><h3>每场比赛的得分率</h3><div class="key"><span><i class="a"></i>${esc(nm(D.id))}</span><span><i class="b"></i>全体平均</span></div></div><div class="plot" id="plot"></div><div class="scroll"><table class="list"><thead><tr><th class="l">比赛</th><th>得分率</th><th>全体平均</th><th>与平均的差</th><th>名次</th></tr></thead><tbody>${D.contests.slice().reverse().map(c => { const t = T.contests.find(x => x.id === c.id); return `<tr><th><a href="${link('contest', c.id)}">${esc(c.title)}</a><small>${begun(c.begin)}${t && !D.scores[c.id].inside ? '，当时不在这里' : ''}</small></th>${t ? `<td>${pc(t.rate)}</td><td>${pc(t.average)}</td><td>${sg(t.gap)}</td><td>${t.rank} / ${t.count}</td>` : '<td colspan="4" class="hint">没有参加</td>'}</tr>` }).join('')}</tbody></table></div></section>`;
}
function courses(C, id) {
  const s = C.students.find(s => s.id === id), L = s ? C.lessons.filter(x => s.each[x.id] != null) : [], ok = L.filter(x => s.each[x.id] >= MASTER - 1e-9).length;
  return (L.length ? `<section class="card"><h3>${L.length} 节课有成绩，掌握了 ${ok} 节</h3><div class="crs">${L.map(x => `<a href="${lh(x, 'check')}"><span>第 ${x.no} 节</span><b>${esc(x.topic)}</b><span class="${s.each[x.id] < MASTER - 1e-9 ? 'down' : ''}">${pc(s.each[x.id])}${s.each[x.id] < MASTER - 1e-9 ? '，没掌握' : ''}</span></a>`).join('')}</div></section>` : '') +
    (s?.lacking.length ? `<section class="card"><h3>要补 ${s.lacking.length} 节课</h3><p class="hint">加入以前讲过，还没有达到 ${C.makeup.line}%。</p><ul class="rows">${s.lacking.map(x => row(`<a href="${lh(x, 'prep')}"><b>${esc(x.topic)}</b></a><span class="hint">${ymd(x.day)} 讲的</span><span class="x hint">${x.rate == null ? '没有成绩' : pc(x.rate)}</span>`)).join('')}</ul></section>` : '');
}
function plot(D) {
  const b = $('plot'); if (!b) return;
  const l = D.contests, W = b.clientWidth, H = 230, x = i => l.length < 2 ? W / 2 : 62 + (W - 102) * i / (l.length - 1), y = r => 26 + (H - 58) * (1 - r), every = Math.ceil(l.length * 74 / W);
  const me = l.map(c => D.track.contests.find(t => t.id === c.id)?.rate ?? null), path = a => { let o = '', on = 0; a.forEach((r, i) => { if (r == null) on = 0; else { o += (on ? 'L' : 'M') + x(i) + ' ' + y(r); on = 1 } }); return o };
  b.innerHTML = `<svg role="img" aria-label="得分率的变化，数字见下表">${[0, .5, 1].map(r => `<path d="M46 ${y(r)}H${W - 16}" stroke="var(--line)"/><text x="38" y="${y(r) + 4}" text-anchor="end">${pc(r)}</text>`).join('')}<path id="cur" stroke="var(--t2)"/><path d="${path(D.averages)}" fill="none" stroke="var(--t2)" stroke-width="2" stroke-dasharray="5 4"/><path d="${path(me)}" fill="none" stroke="var(--blue)" stroke-width="2.5" stroke-linejoin="round"/>${me.map((r, i) => r == null ? '' : `<circle cx="${x(i)}" cy="${y(r)}" r="5" fill="var(--blue)" stroke="var(--card)" stroke-width="2"/>`).join('')}${l.map((c, i) => i % every ? '' : `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${begun(c.begin)}</text>`).join('')}</svg><div class="tip" hidden></div>`;
  const t = b.querySelector('.tip'), near = e => { const q = e.clientX - b.getBoundingClientRect().left; return l.reduce((m, _, i) => Math.abs(x(i) - q) < Math.abs(x(m) - q) ? i : m, 0) };
  b.onpointermove = e => { const i = near(e); $('cur').setAttribute('d', `M${x(i)} 20V${H - 30}`); t.hidden = false; t.innerHTML = `${esc(l[i].title)}<br>${me[i] == null ? '没有参加' : `${esc(nm(D.id))} ${pc(me[i])}`}<br>全体平均 ${pc(D.averages[i])}`; t.style.left = (x(i) + 14 + t.offsetWidth > W ? x(i) - 14 - t.offsetWidth : x(i) + 14) + 'px'; t.style.top = '24px' };
  b.onpointerleave = () => { t.hidden = true; $('cur').removeAttribute('d') };
}

// ── 弱点分析 ──
PAGES.weak = async name => {
  if (name) return topicPage(name);
  const D = await api('/api/weak' + scoped()), W = D.topics.filter(t => t.weak), groups = [...new Set(D.topics.map(t => t.group))];
  if (!D.contests.length) return head('弱点分析', '') + START;
  return head('弱点分析', W.length ? `全体最弱的是${W.slice(0, 3).map(w => esc(w.topic)).join('、')}` : '全体没有得分率低于 40% 的知识点', picker()) + waiting(D.pending) + (D.topics.length ? `<section class="card"><div class="ch"><h3>各知识点的得分率</h3>${SCALE}</div><div class="scroll"><table><thead><tr><th class="l">知识点</th>${D.contests.map(c => `<th>${esc(c.title)}<small>${begun(c.begin)}</small></th>`).join('')}<th>合计</th><th>低于 40% 的学生</th></tr></thead><tbody>${groups.map(g => `<tr><th colspan="2"><small style="margin:0">${esc(g)}</small></th></tr>` + D.topics.filter(t => t.group === g).map(t => `<tr><th><a href="${link('weak', t.topic)}">${esc(t.topic)}</a><small>${t.count} 道</small></th>${t.cells.map(r => cell(r)).join('')}${cell(t.rate, { weak: t.weak })}<td>${t.low || '–'}</td></tr>`).join('')).join('')}</tbody></table></div><p class="hint">弱点：得分率低于 40%，并且至少考过 2 道题。点知识点，看是哪些题、哪些学生丢的分。</p></section>` : nothing('还没有确认过知识点的题', '确认之后才能分析弱点。'));
};
async function topicPage(name) {
  const D = await api('/api/topic' + scoped({ name })), d = D.detail;
  return head(`${esc(name)} ${D.weak ? '<span class="tag w">弱点</span>' : ''}`, `${esc(D.group)}，考过 ${D.problems.length} 道${D.sure ? '' : '，题少，仅供参考'}`, picker()) + waiting(D.pending) +
    `<section class="card"><div class="nums"><div><b>${pc(D.rate)}</b><span>全体得分率</span></div><div><b>${D.students.filter(s => s.rate < WEAK).length} / ${D.students.length}</b><span>名学生低于 40%</span></div>${d ? `<div><b>${d.reviewed}</b><span>份代码讲评过</span></div>` : ''}</div>${d ? `<div class="loss" role="img" aria-label="丢分去向">${Object.values(d.lost).map((v, i) => v ? `<i style="flex:${v};background:var(--l${i + 1})"></i>` : '').join('')}</div><div class="key"><span>丢的分</span>${Object.entries(d.lost).map(([k, v], i) => v ? `<span><i style="background:var(--l${i + 1})"></i>${k} ${pc(v)}</span>` : '').join('')}</div>${Object.keys(d.causes).length ? `<p style="margin-top:10px">错误原因：${Object.entries(d.causes).map(([k, n]) => `<span class="tag w">${esc(k)}</span> ${n} 份`).join('　')}</p>` : ''}` : ''}</section>
    <section class="card"><div class="ch"><h3>谁在哪道题丢分</h3>${SCALE}</div><div class="scroll"><table><thead><tr><th class="l">学生</th>${D.problems.map(p => `<th><a href="${link('contest', p.contest)}">${esc(p.label)} ${esc(p.title)}</a><small>${esc(D.titles[p.contest])}${p.difficulty ? `，难度 ${p.difficulty}` : ''}</small></th>`).join('')}<th>合计</th></tr></thead><tbody>${D.students.map(s => `<tr><th>${who(s.id)}</th>${s.cells.map(v => v === false ? '<td>–</td>' : v === null ? '<td class="hint">没有提交</td>' : cell(v)).join('')}${cell(s.rate, { weak: s.rate < WEAK })}</tr>`).join('')}</tbody></table></div>${route.group ? '<p class="hint">全体得分率按比赛当天的成员算，后来加入的学生在表里显示自己的全部成绩。</p>' : ''}</section>`;
}

// ── 比赛 ──
PAGES.contests = async () => contests.length ? PAGES.contest(contests.at(-1).id) : head('比赛', '') + START;
PAGES.contest = async (id, tab = 'scores', label = '', student = '') => {
  const g = G(), D = await api('/api/contest' + query({ id }));
  if (D.locked && tab !== 'scores') return head(esc(D.title), '还没有结束') + lockedCard(D);
  const n = D.problems.filter(p => !p.ok).length, flow = g && g.kind !== 'teach' && D.students.length;
  const r = flow ? (await api('/api/round' + query({ id }))).round : null, W = r?.last && ['fix', 'retest'].includes(tab) ? await api('/api/works') : null;
  if (!['scores', 'topics', 'code'].includes(tab) && !r) tab = 'scores';
  const sub = `${begun(D.begin)}，${D.students.length} 人参加，${D.problems.length} 道题${D.mismatches ? `，和榜单核对有 ${D.mismatches} 格不一致` : ''}`;
  const tabs = r ? stepBar(r, g, tab === 'topics' ? 1 : TAB.indexOf(tab)) : `<div class="sg">${[['scores', '得分', `${D.students.length} 人`], ['topics', '知识点', n ? `${n} 道待确认` : '都确认了'], ['code', '代码和讲评', D.code ? '' : '没有代码']].map(([k, t, s]) => `<a href="${link('contest', id, k)}" ${k === tab ? 'aria-current="true"' : ''}><b>${t}</b><span>${s}</span></a>`).join('')}</div>`;
  const title = head(r && g.kind === 'prep' ? `第 ${r.no} 轮　${esc(D.title)}` : esc(D.title), sub) + tabs;
  const more = r && ['scores', 'topics'].includes(tab) ? `<p><a href="${link('contest', id, tab === 'topics' ? 'scores' : 'topics')}">${tab === 'topics' ? '看得分' : n ? `有 ${n} 道题的知识点要确认` : '看每道题的知识点'}</a></p>` : '';
  return title + (tab === 'topics' ? topicForm(id, D) : tab === 'code' ? codePage(id, D, r, label, student) : tab === 'scores' ? scoreTable(id, D) : ROUND[tab](r, g, W)) + more;
};
const clock = t => { const d = new Date(t * 1000), z = n => String(n).padStart(2, '0'), day = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5); return `${day ? `${d.getFullYear() === new Date().getFullYear() ? '' : d.getFullYear() + '/'}${d.getMonth() + 1}/${d.getDate()} ` : '今天 '}${z(d.getHours())}:${z(d.getMinutes())}` };
const lockedCard = D => `<section class="card lockd">${ic('lock')}<div><h3>比赛结束后才能看讲评</h3><p class="hint">${esc(D.title)} ${clock(D.end)} 结束。结束前不讲评代码，也不显示题目的知识点，这场先不计入弱点。结束后再取一次，就能看到。</p></div></section>`;
const topicForm = (id, D) => `<section class="card"><div class="ch"><h3>每道题考什么</h3>${D.problems.some(p => !p.ok && p.topics.length) ? `<button class="btn go" data-do="confirm" data-id="${esc(id)}">全部确认</button>` : ''}</div><p class="hint">确认后才计入弱点。几个知识点用顿号隔开，难度 1–10，可以不填。</p><datalist id="topics">${D.names.map(t => `<option>${esc(t)}</option>`).join('')}</datalist>${D.problems.map(p => `<form class="tp" data-form="topics" data-id="${esc(id)}" data-label="${esc(p.label)}"><b>${esc(p.label)} ${esc(p.title)}</b><input type="text" name="topics" list="topics" required value="${esc(p.topics.join('、'))}" aria-label="${esc(p.label)} 的知识点" placeholder="例如 最短路"><input type="number" name="difficulty" min="1" max="10" value="${p.difficulty ?? ''}" aria-label="${esc(p.label)} 的难度" placeholder="难度"><button class="btn">${p.ok ? '保存' : '确认'}</button><span class="hint">${p.ok ? '<span class="tag up">已计入</span>' : ''} ${esc(p.source)}</span></form>`).join('')}</section>`;
const scoreTable = (id, D) => (D.students.length ? `<section class="card"><div class="ch"><h3>每道题的得分率</h3>${SCALE}</div><div class="scroll"><table><thead><tr><th>名次</th><th class="l">学生</th>${D.problems.map(p => `<th>${esc(p.label)}<small>${esc(p.title)}</small></th>`).join('')}<th>合计</th></tr></thead><tbody>${D.students.map(s => `<tr><td>${s.rank}</td><th>${who(s.id)}</th>${s.cells.map(v => v === null ? '<td class="hint">没有提交</td>' : v === false ? '<td class="hint">还没评测</td>' : cell(v)).join('')}<td><b>${pc(s.rate)}</b></td></tr>`).join('')}<tr><td></td><th>全体平均</th>${D.problems.map(p => cell(p.average)).join('')}<td>${pc(D.average)}</td></tr></tbody></table></div></section>` : nothing(`比赛那天，${esc(G()?.name)}里没有人参加`, '班级统计只算比赛当天的成员。学生自己的成绩在学生页里都能看到。'));
function codePage(id, D, r, label, student) {
  const todo = r ? r.hard.filter(p => !p.reviewed || r.marked.includes(p.label)).map(p => `<div class="next"><div><h3>${esc(p.label)} ${esc(p.title)} ${p.reviewed ? '标为讲评过了' : '还没讲评'}</h3><p>全体平均 ${Math.round(p.average * 100)} 分。${p.reviewed ? '' : '用下面的讲评，或者自己讲完后标一下。'}</p></div><button class="btn" data-do="reviewed" data-id="${esc(id)}" data-label="${esc(p.label)}" data-on="${p.reviewed ? '' : 1}">${p.reviewed ? '取消' : '标为已讲评'}</button></div>`).join('') : '';
  const safe = s => s.replace(/[^\p{L}\p{N}_]/gu, '_');
  return todo + (D.code ? `<iframe class="rv" title="代码讲评" allow="clipboard-write" src="/review/${encodeURIComponent(id)}/#${[safe(label), student].map(encodeURIComponent).join(',')}"></iframe>` : nothing('这场比赛没有代码', '用 connect 取得的比赛才有代码。从算衡取得时，令牌要能读代码。'));
}
const people = list => list.map(who).join('、');
const ROUND = {
  train: (r, g) => !r.previous ? nothing('这是第一场，之前没有布置过训练', '先考一场摸底，才知道每名学生该练什么。') : !r.trained.length ? nothing(`${esc(r.previous.title)}之后没有布置过训练`, '在那一场的“补弱”里布置过，这里才有记录。') :
    `<section class="card"><h3>考前练了什么</h3><p class="hint">${esc(r.previous.title)}之后布置的，以及这场考到后的得分率。练习有没有做完，要到 OJ 上看。</p><div class="scroll"><table class="list"><thead><tr><th class="l">知识点</th><th class="l">学生和这场的得分率</th></tr></thead><tbody>${r.trained.map(f => `<tr><th>${esc(f.topic)}</th><td class="l wr">${f.after == null ? `${people(f.students)}　<span class="hint">这场没考到</span>` : f.students.map(s => `${who(s)} ${f.each[s] == null ? '没参加' : pc(f.each[s])}`).join('，')}</td></tr>`).join('')}</tbody></table></div></section>`,
  fix(r, g, W) {
    if (W && canPick(W) && r.fixes.some(f => !f.assigned)) return kit(`${g.id}/${r.contest.id}/fix`, k => { k.W = W; const L = r.fixes.filter(f => !f.assigned); ensure(k, L.map(f => ({ topic: f.topic, min: f.from, max: f.to, count: 3 }))); return ROUND.fixes(r, g, W, k, f => L.indexOf(f)) });
    return ROUND.fixes(r, g, W);
  },
  fixes(r, g, W, k, at) {
    const half = f => f.students.length >= g.students.length / 2, left = r.fixes.filter(f => !f.assigned);
    const say = f => `${f.topic} 3 道${f.to ? '，' + level(f.from, f.to) : ''}`;
    const item = f => row(`<div style="flex:1 1 300px"><p><b>${esc(f.topic)}</b> <span class="hint">${level(f.from, f.to)}，${f.students.length} 人</span></p><p style="margin-top:4px">${people(f.students)}</p>${f.examples.length ? `<p class="hint" style="margin-top:4px">往届题目：${f.examples.map(x => `${esc(x.event)} ${esc(x.year)} ${esc(x.label)} ${esc(x.title)}（难度 ${x.difficulty}）`).join('，')}</p>` : ''}${k && !f.assigned ? shown(k, at(f), W) : ''}</div>${f.assigned ? `<span class="up">${ic('ok')} ${md(f.day)} 已布置</span><button class="lk" data-do="assign" data-id="${esc(r.contest.id)}" data-topic="${esc(f.topic)}" data-undo="1">取消</button>` : `${k ? kitButtons(k, W, at(f)) : `<button class="btn" data-do="copy" data-text="${esc(say(f))}">复制选题条件</button>`}<button class="btn ${k ? '' : 'go'}" data-do="assign" data-id="${esc(r.contest.id)}" data-topic="${esc(f.topic)}">标为已布置</button>${k && k.flow && k.at === at(f) ? `<div style="flex:1 0 100%">${flow(k)}</div>` : ''}`}`);
    const block = (t, p, L) => L.length ? `<section class="card"><h3>${t}</h3><p class="hint">${p}</p><ul class="rows">${L.map(item).join('')}</ul></section>` : '';
    return (r.unconfirmed ? `<div class="next"><div><h3>还有 ${r.unconfirmed} 道题的知识点没确认</h3><p>先确认，分组才准。</p></div><a class="btn" href="${link('contest', r.contest.id, 'topics')}">去确认</a></div>` : '') +
      (k ? `<section class="card">${where(k, W)}</section>` : '') +
      (left.length > 1 ? `<div class="next"><div><h3>还有 ${left.length} 组没布置</h3><p>在 OJ 上布置好之后，标一下，下一场比赛会看这些知识点补上没有。</p></div><button class="btn" data-do="assign" data-id="${esc(r.contest.id)}">全部标为已布置</button></div>` : '') +
      (r.fixes.length ? block('课上一起补', '至少一半学生都需要。', r.fixes.filter(half)) + block('分组补', '只有少数人需要，单独练。', r.fixes.filter(f => !half(f))) : nothing(r.last ? '没有要补的' : '这一场之后没有布置过练习', r.last ? '没有人有得分率低于 40%、至少考过 2 道题的知识点。' : '')) +
      (r.last ? `<p class="hint">每名学生取最该补的两个知识点：${g.kind === 'prep' ? '有往届题目时按估计丢分多少，没有时按弱点' : '得分率低于 40%、至少考过 2 道题的'}。</p>${W && !k && left.length ? nudge(W) : ''}` : '');
  },
  retest(r, g, W) {
    if (r.last) {
      const A = r.fixes.filter(f => f.assigned), make = A.length && canPick(W) && W.can.contest;
      if (make) return maker(`${g.id}/${r.contest.id}/retest`, W, { head: `下一场比赛：再测补过的知识点`, hint: '要放进这些知识点，才知道补上没有。', extra: '补过的学生', title: g.kind === 'prep' ? `第 ${r.no + 1} 轮模拟考` : `第 ${r.no + 1} 场训练赛`, start: `${r.next_day > R.today ? r.next_day : R.today}T14:00`, hours: 3, groups: A.map(f => ({ topic: f.topic, min: f.from, max: f.to, count: 1, note: people(f.students) })) }) + `<section class="card"><div class="set"><label>隔 <input type="number" min="1" max="90" value="${r.every}" data-change="every" style="width:72px;min-height:36px;padding:0 8px"> 天一场</label></div></section>`;
      return `<section class="card"><div class="ch"><h3>下一场比赛：${md(r.next_day)}</h3><div class="set"><label>隔 <input type="number" min="1" max="90" value="${r.every}" data-change="every" style="width:72px;min-height:36px;padding:0 8px"> 天一场</label></div></div>${A.length ? `<p class="hint">要放进这些知识点，才知道补上没有。</p><ul class="rows">${A.map(f => row(`<b>${esc(f.topic)}</b><span class="hint">${level(f.from, f.to)}</span><span class="x hint">${f.students.length} 人补过</span>`)).join('')}</ul><div class="acts"><button class="btn" data-do="copy" data-text="${esc(A.map(f => `${f.topic}${f.to ? '，' + level(f.from, f.to) : ''}`).join('\n'))}">复制选题条件</button></div>` : `<p class="hint">还没有布置补弱练习。<a href="${link('contest', r.contest.id, 'fix')}">先去布置</a></p>`}<p class="hint" style="margin-top:8px">比赛在 OJ 上创建。考完用 connect 取得成绩，这里会自动出现结果。</p>${A.length ? nudge(W) : ''}</section>`;
    }
    const on = r.retest.filter(f => f.after != null), none = r.retest.filter(f => f.after == null), p = v => 4 + v * 92 + '%';
    if (!r.retest.length) return nothing('这一场之后没有布置过练习，没有可以比较的');
    return `<section class="card"><div class="ch"><h3>${on.length ? `补过 ${r.retest.length} 个知识点，${esc(r.next.title)}考到 ${on.length} 个，${on.filter(f => f.after >= .6).length} 个达到了` : `${esc(r.next.title)}没有考到补过的知识点`}</h3>${on.length ? '<div class="key"><span><i class="o"></i>补之前</span><span><i class="f"></i>再测</span><span><i class="d"></i>达到线 60%</span></div>' : ''}</div>${on.length ? `<div class="scroll"><table class="list"><thead><tr><th class="l">知识点</th><th>得分率</th><th>补之前</th><th>再测</th><th class="l">结果</th></tr></thead><tbody>${on.map(f => `<tr><th>${esc(f.topic)}<small>${f.students.length} 人</small></th><td style="width:40%"><div class="db"><span class="g" style="left:${p(.6)}"></span>${f.before == null ? '' : `<span class="w" style="left:${p(Math.min(f.after, f.before))};width:${Math.abs(f.after - f.before) * 92}%"></span><span class="a" style="left:${p(f.before)}"></span>`}<span class="b" style="left:${p(f.after)}"></span></div></td><td>${f.before == null ? '没练过' : pc(f.before)}</td><td><b>${pc(f.after)}</b></td><td class="l">${f.after >= .6 ? '<span class="tag up">达到了</span>' : f.before != null && f.after > f.before + .05 ? '<span class="tag w">有进步，继续补</span>' : '<span class="tag down">还要补</span>'}</td></tr>`).join('')}</tbody></table></div>` : ''}${none.length ? `<p class="hint" style="margin-top:8px">没考到：${none.map(f => esc(f.topic)).join('、')}。下次组卷要放进去，否则不知道补上没有。</p>` : ''}<p class="hint" style="margin-top:8px">只算补过这个知识点的学生。题目难度不同，结果仅供参考。</p></section>`;
  },
};

// ── 外框 ──
const MENU = [['home', 'home', '今天'], ['contests', 'cup', '比赛'], ['problems', 'code', '题目'], ['students', 'up', '成绩跟踪'], ['weak', 'aim', '弱点分析'], ['events', 'flag', '目标赛事'], ['class', 'people', '学生与班级'], ['setup', 'gear', '设置']], UNDER = { 'lesson-new': 'lesson', contest: 'contests', student: 'students', event: 'events', 'event-new': 'events', 'class-new': 'class' };
function nav() {
  if (R.me.mode !== 'teacher') return ME.nav();
  document.body.classList.remove('first');
  const on = UNDER[route.page] || route.page;
  $('nav').innerHTML = `<b>算迹 AlgoTrace</b><select id="gsel" data-change="group" aria-label="看哪个班级或分组"><option value="">全部</option>${R.groups.map(g => `<option value="${g.id}" ${g.id === route.group ? 'selected' : ''}>${esc(g.name)}</option>`).join('')}</select><div class="gl" role="group" aria-label="看哪个班级或分组"><button data-group="" aria-pressed="${!route.group}"><span>全部</span><small>${R.students.length} 人</small></button>${R.groups.map(g => `<button data-group="${g.id}" aria-pressed="${g.id === route.group}" title="${esc(g.name)}"><span>${esc(g.name)}</span><small>${KIND[g.kind]}</small></button>`).join('')}</div>${(G()?.kind === 'teach' ? [MENU[0], ['lesson', 'book', '每节课'], ...MENU.slice(1)] : MENU).map(([p, i, t]) => `<a href="${link(p)}" ${p === on ? 'aria-current="true"' : ''}>${ic(i)}${p === 'contests' && G()?.kind === 'prep' ? '每一轮' : t}</a>`).join('')}<i></i><label><input type="checkbox" data-change="names" ${showNames ? 'checked' : ''}>显示姓名</label>`;
  $('nav').querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  const L = $('list'), id = route.args[0];
  L.hidden = !(['contests', 'contest'].includes(route.page) && contests.length || ['student'].includes(route.page) && R.students.length);
  if (!L.hidden) L.innerHTML = route.page === 'student' ? (G()?.students || R.students).map(s => `<a class="it" href="${link('student', s)}" ${s === id ? 'aria-current="true"' : ''}><span class="ln"><b>${esc(nm(s))}</b></span></a>`).join('') : contests.slice().reverse().map(c => `<a class="it" href="${link('contest', c.id)}" ${c.id === (id || contests.at(-1).id) ? 'aria-current="true"' : ''}><span class="ln"><b>${esc(c.title)}</b><span>${c.locked ? '进行中' : begun(c.begin)}</span></span></a>`).join('');
  L.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' });
}
async function draw(keep) {
  const mine = ++turn, [group, page, ...args] = location.hash.slice(1).split('/').map(x => { try { return decodeURIComponent(x) } catch { return '' } });
  const top = $('out').scrollTop;
  try {
    R = await api('/api/roster' + (showNames ? '?names=1' : ''));
    if (mine !== turn) return;
    const next = { group: R.groups.some(g => g.id === group) ? group : '', page: PAGES[page] ? page : 'home', args }, own = R.me.mode !== 'teacher';
    if (own) Object.assign(next, ME.allow(page));
    if (next.page !== 'class' || next.group !== route.group) { if (!pick.keep) { pick.students.clear(); pick.to = ''; pick.leave = null; pick.day = '' } }
    pick.keep = false; route = next;
    contests = R.contests;
    off.forEach(i => contests.some(c => c.id === i) || off.delete(i));
    const html = await (own && ME.pages[route.page] || PAGES[route.page])(...args);
    if (mine !== turn) return;
    nav();
    showDesk(html.desk === undefined ? null : html);
    $('out').innerHTML = html.desk !== undefined ? '<h1>题目</h1>' : (notice ? `<p class="warnb" role="status">${esc(notice)}</p>` : '') + html;
    if (own) { const paint = await ME.paint(); if (mine !== turn) return; paint?.(); window.onresize = paint }
    else if ($('loop')) { const g = G(), f = g.kind === 'teach' ? lessonFive(await api('/api/lessons' + query())) : roundFive((await api('/api/round' + query())).round, g); if (mine !== turn) return; loop(f); window.onresize = () => loop(f) }
    else if (route.page === 'student' && $('plot')) { const D = await api('/api/student' + scoped({ id: args[0] })); if (mine !== turn) return; plot(D); window.onresize = () => plot(D) } else window.onresize = null;
  } catch (e) {
    if (mine !== turn) return;
    if (R) nav();
    showDesk(null);
    $('out').innerHTML = `<section class="card" role="alert"><h3>${esc(e.message)}</h3><div class="acts"><button class="btn" data-do="again">重试</button></div></section>`;
  }
  notice = '';
  document.title = ($('out').querySelector('h1')?.innerText.trim() || '') + ' · 算迹';
  $('out').scrollTop = keep === true ? top : 0;
}
const say = text => { notice = text; return draw(text ? false : true) };
// 做一件事，出错就把原因显示在页面上方，已填的内容不丢
async function act(f) {
  try { await f() } catch (e) {
    $('out').querySelector('.failed')?.remove();
    $('out').insertAdjacentHTML('afterbegin', `<p class="warnb failed" role="alert">${esc(e.message)}</p>`);
    $('out').scrollTop = 0;
  }
}
const aims = async student => student ? (await api('/api/goals' + query({ student }))).chosen : (await api('/api/events')).goals[self() ? 'me' : route.group] || [];
const setAims = async (s, f) => { await api('/api/goals', { group: route.group, student: s, events: f(await aims(s)) }); draw(true) };
const DO = {
  ...WORK.do, ...ME.do,
  again: () => draw(), all: () => { const g = G(), L = g ? g.students : R.students, on = L.every(s => pick.students.has(s)); L.forEach(s => pick.students[on ? 'delete' : 'add'](s)); draw(true) },
  join() { const to = route.group; Object.assign(pick, { to, leave: '', day: '', keep: true }); pick.students.clear(); location.hash = '#all/class' },
  adjust(d) { Object.assign(pick, { to: '', leave: null, day: '', keep: true }); pick.students.clear(); pick.students.add(d.s); location.hash = (G()?.students.includes(d.s) ? '#' + route.group : '#all') + '/class' },
  cancel: () => { pick.students.clear(); pick.to = ''; draw(true) },
  async move() { await api('/api/roster/move', moving()); pick.students.clear(); pick.to = ''; pick.leave = null; draw() },
  async undo(d) { await api('/api/roster/undo', { change: d.id }); draw(true) },
  async rename() { const g = G(), h = $('out').querySelector('.hd'); h.innerHTML = `<form data-form="rename" class="q"><input type="text" name="name" value="${esc(g.name)}" maxlength="30" required aria-label="新名称" style="margin:0"><button class="btn go">保存</button></form>`; h.querySelector('input').select() },
  async remove() { await api('/api/roster/group', { id: route.group, remove: true }); location.hash = '#all/class' },
  'goal-drop': d => setAims(d.s, L => L.filter(i => i !== d.id)), 'goal-first': d => setAims(d.s, L => [d.id, ...L.filter(i => i !== d.id)]), 'goal-reset': d => setAims(d.s, () => []),
  async drop(d) { await api('/api/event/drop', { id: d.id, kind: d.kind, index: +d.index }); draw(true) },
  async archive(d) { await api('/api/event/state', { id: d.id, archived: !!d.on }); draw(true) },
  async 'event-remove'(d) { await api('/api/event/state', { id: d.id, remove: true }); go('events') },
  async reviewed(d) { await api('/api/round/reviewed', { group: route.group, contest: d.id, label: d.label, on: !!d.on }); draw(true) },
  async assign(d) { await api('/api/round/assign', { group: route.group, contest: d.id, topic: d.topic, undo: !!d.undo }); draw(true) },
  async copy(d, t) { await navigator.clipboard.writeText(d.text); const old = t.textContent; t.textContent = '已复制'; setTimeout(() => t.textContent = old, 1500) },
  async 'lesson-mark'(d) { await api('/api/lesson/save', { group: route.group, id: d.id, fields: { [d.key]: !!d.on } }); const i = LTAB.indexOf(route.args[1]); if (d.on && i < 4) go('lesson', d.id, LTAB[i + 1]); else draw(true) },
  async 'lesson-remove'(d) { await api('/api/lesson/remove', { group: route.group, id: d.id }); go('home') },
  async unlink(d) { const x = await api('/api/lesson' + query({ id: d.id })); await api('/api/lesson/save', { group: route.group, id: d.id, fields: { [d.key]: x[d.key].filter(i => i !== d.c) } }); draw(true) },
  async install() { await api('/api/problems/install', {}); draw(true) },
  async 'open-desk'() { await api('/api/problems/open', {}); draw(true) },
  async confirm(d) { await api('/api/contest/topics', { contest: d.id, all: true }); draw(true) },
};
const CHANGE = {
  ...WORK.change, ...ME.change,
  group: t => switchGroup(t.value), names: t => { showNames = t.checked; draw(true) },
  leave: t => { pick.leave = t.value; if (pick.to === t.value || !t.value && pick.to === 'out') pick.to = ''; draw(true) }, to: t => { pick.to = t.value; draw(true) }, day: t => { if (t.value) { pick.day = t.value; draw(true) } },
  category: t => { find.category = t.value; $('found').innerHTML = eventRows(PAGES.events.data) }, archived: t => { find.archived = t.checked; $('found').innerHTML = eventRows(PAGES.events.data) },
  link: async (t, d) => { if (!t.value) return; const x = await api('/api/lesson' + query({ id: d.id })); await api('/api/lesson/save', { group: route.group, id: d.id, fields: { [d.key]: [...x[d.key], t.value] } }); draw(true) },
  every: async t => { await api('/api/round/every', { group: route.group, days: t.value }); draw(true) },
  from: t => go('event-new', ...(t.value ? [t.value] : [])), whose: (t, d) => go('event', d.id, d.tab, ...(t.value ? [t.value] : [])),
  'goal-add': (t, d) => t.value && setAims(d.s, L => [...L, t.value]), award: async (t, d) => { await api('/api/goals', { group: route.group, student: d.s, event: d.id, award: t.value }); draw(true) },
};
const FORM = {
  ...WORK.form, ...ME.form,
  async group(v) { const r = await api('/api/roster/group', v); location.hash = `#${r.group.id}/class` },
  async lessons(v) { await api('/api/lesson/add', { group: route.group, ...v }); go('home') },
  async lesson(v, d) { await api('/api/lesson/save', { group: route.group, id: d.id, fields: v }); say('已保存') },
  async makeup(v) { await api('/api/settings', { on: !!v.on, line: v.line, other: !!v.other }); say('已保存') },
  async folder(v) { await api('/api/problems/folder', { path: v.path, create: !!v.create }); await api('/api/problems/open', {}); go('problems') },
  async rename(v) { await api('/api/roster/group', { id: route.group, name: v.name }); draw(true) },
  async event(v, d) { const r = await api('/api/event/save', { fields: v, id: d.id, copy: d.copy }); if (d.id) say('已保存'); else go('event', r.id, d.copy ? 'compare' : 'papers') },
  async paste(v, d, form) { const r = await api('/api/event/paste', { id: d.id, kind: d.kind, text: v.text }); await say([r.added && `加入 ${r.added} 条`, r.updated && `更新 ${r.updated} 条`, r.bad.length && `${r.bad.length} 条没有录入，留在下面：${r.bad.slice(0, 3).map(b => `${b[0]}（${b[1]}）`).join('；')}`].filter(Boolean).join('；') || '没有内容'); const t = $('out').querySelector('textarea'); if (t) t.value = r.bad.map(b => b[0]).join('\n') },
  async topics(v, d) { await api('/api/contest/topics', { contest: d.id, label: d.label, topics: v.topics.split(/[、,，;；]+/).map(t => t.trim()).filter(Boolean), difficulty: v.difficulty }); draw(true) },
};
const switchGroup = g => { const p = ['students', 'weak', 'class', 'events', 'contests', 'problems', 'setup'].includes(route.page) ? route.page : 'home'; location.hash = `#${g || 'all'}/${p}` };
addEventListener('hashchange', () => draw());
addEventListener('click', e => {
  document.querySelectorAll('.pk[open]').forEach(x => { if (!x.contains(e.target)) x.open = false });
  const t = e.target.closest('button'); if (!t) return;
  if (t.dataset.group !== undefined) switchGroup(t.dataset.group); else if (DO[t.dataset.do]) act(() => DO[t.dataset.do](t.dataset, t));
});
addEventListener('change', e => {
  const t = e.target, d = t.dataset;
  if (d.sel) { pick.students[t.checked ? 'add' : 'delete'](d.sel); draw(true) }
  else if (d.example) act(async () => { await api('/api/lesson/save', { group: route.group, id: d.id, fields: { examples: [...document.querySelectorAll('[data-example]:checked')].map(x => x.dataset.example) } }); draw(true) });
  else if (d.count) { if (t.checked) off.delete(d.count); else if (off.size < counted().length - 1) off.add(d.count); else { t.checked = true; return } draw(true).then(() => { const k = document.querySelector('.pk'); if (k) k.open = true }) }
  else if (CHANGE[d.change]) act(() => CHANGE[d.change](t, d));
});
addEventListener('input', e => { if (e.target.id === 'find') { find.text = e.target.value; $('found').innerHTML = eventRows(PAGES.events.data) } });
addEventListener('submit', e => { e.preventDefault(); const f = e.target; act(() => FORM[f.dataset.form](Object.fromEntries(new FormData(f)), f.dataset, f)) });
draw();
