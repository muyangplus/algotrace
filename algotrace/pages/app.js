'use strict';
// 页面只负责显示，数字都由接口算好。地址是 #班级编号/页面/参数，全部学生时班级编号写 all。
const TOKEN = document.querySelector('meta[name=token]').content;
const $ = id => document.getElementById(id), esc = s => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const pc = r => r == null ? '–' : Math.round(r * 100) + '%', md = d => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`;
const ymd = d => `${d.slice(0, 4)}/${md(d)}`, begun = t => { const d = new Date(t * 1000); return `${d.getMonth() + 1}/${d.getDate()}` };
const days = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5);
const WEAK = .4, KIND = { teach: '授课', prep: '备赛', day: '日常' };
const STATE = { ok: ['达到', 'up'], gap: ['有差距', 'down'], low: ['难度不足', 'w'], no: ['未练习', ''] };
const HUE = ['程序基础', '基础算法', '排序', '搜索', '数据结构', '动态规划', '树与图', '数论', '组合数学', '概率与博弈', '线性代数', '多项式与分析', '字符串算法', '计算几何', '其他'];

async function api(path, body) {
  let r;
  try {
    r = await fetch(path, { method: body ? 'POST' : 'GET', headers: { 'X-Token': TOKEN, ...(body && { 'Content-Type': 'application/json' }) }, body: body && JSON.stringify(body) });
  } catch { throw Error('无法连接算迹，请确认命令行窗口仍在运行') }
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
const sg = (x, unit = '') => { if (x == null) return '<span class="hint">场次不足</span>'; const n = Math.round(x * 100); return `<span class="${n >= 10 ? 'up' : n <= -10 ? 'down' : ''}">${n > 0 ? '+' : n < 0 ? '−' : ''}${Math.abs(n)}${unit}</span>` };
const TREND = { 1: '<span class="tag up">进步</span>', '-1': '<span class="tag down">退步</span>', 0: '' };
const cell = (r, o = {}) => r == null && o.text == null ? '<td>–</td>' : `<td class="h ${o.weak ? 'weak' : ''}" style="--r:${r ?? 0}"><${o.href ? `a href="${o.href}"` : 'span'}>${o.text ?? pc(r)}</${o.href ? 'a' : 'span'}></td>`;
const SCALE = '<div class="key"><span>得分率 ' + [.1, .4, .7, 1].map(r => `<i style="background:color-mix(in srgb,var(--blue) ${5 + r * 34}%,var(--card))"></i>`).join('') + ' 低到高</span><span><i class="p"></i>低于 40%</span></div>';
const topicTag = (t, group) => `<a class="tag" style="--c:oklch(.62 .15 ${(Math.max(0, HUE.indexOf(group)) * 67 + 200) % 360})" href="${link('weak', t)}">${esc(t)}</a>`;
const who = s => `<a href="${link('student', s)}">${esc(nm(s))}</a>`;
const spark = t => { const g = t.contests.map(c => c.gap), n = g.length; if (n < 2) return ''; const x = i => 4 + i * 58 / (n - 1), y = v => 13 - v * 22; return `<svg class="spark" width="66" height="26" role="img" aria-label="与全体平均之差的变化"><path d="M4 13H62" stroke="var(--line2)" stroke-dasharray="2 3"/><path d="M${g.map((v, i) => x(i) + ' ' + y(v)).join('L')}" fill="none" stroke="var(--blue)" stroke-width="2" stroke-linejoin="round"/><circle cx="${x(n - 1)}" cy="${y(g[n - 1])}" r="3" fill="var(--blue)"/></svg>` };
const waiting = list => list.length ? `<div class="next"><div><h3>有 ${list.reduce((a, c) => a + c.count, 0)} 道题的知识点待确认，未计入弱点</h3><p>${list.map(c => `${esc(c.title)} ${c.count} 道`).join('，')}</p></div><a class="btn" href="${link('contest', list[0].id, 'topics')}">确认知识点</a></div>` : '';
const counted = () => self() ? contests.filter(c => !c.locked) : contests;
const picker = () => counted().length > 1 ? `<details class="pk"><summary class="btn">计入 ${counted().length - off.size} 场比赛</summary><div>${counted().map(c => `<label><input type="checkbox" data-count="${esc(c.id)}" ${off.has(c.id) ? '' : 'checked'}>${esc(c.title)}<span class="hint">${begun(c.begin)}</span></label>`).join('')}</div></details>` : '';
const nothing = (t, p = '', a = '') => `<section class="card"><h3>${t}</h3>${p ? `<p class="hint">${p}</p>` : ''}${a ? `<div class="acts">${a}</div>` : ''}</section>`;
const START = nothing('暂无比赛', '请在命令行运行 python -m algotrace connect &lt;比赛网址&gt; 取得比赛，然后刷新本页。');

// ── 今天 ──
const PAGES = {};
PAGES.home = async () => {
  const g = G(), flow = g && g.kind !== 'teach', [T, E, D] = await Promise.all([api('/api/track' + query()), api('/api/events'), g ? flow ? api('/api/round' + query()) : null : api('/api/today')]);
  const ev = Object.fromEntries(E.events.map(e => [e.id, e]));
  const aims = x => (E.goals[x.id] || []).map(i => `${esc(ev[i].name)}${ev[i].date > R.today ? ` 还有 ${days(R.today, ev[i].date)} 天` : ''}`).join('，');
  const fall = T.students.filter(t => t.trend < 0).sort((a, b) => a.change - b.change);
  const falling = `<ul class="rows">${fall.map(t => row(`<b>${who(t.id)}</b>${TREND[-1]}<span class="x">${spark(t)}</span>${sg(t.change)}`)).join('') || row(T.contests.length < 4 ? '不足 4 场比赛，暂不计算变化' : '暂无明显退步的学生')}</ul>`;
  const care = `<section class="card"><h3>重点关注</h3>${falling}</section>`;
  if (!T.contests.length) return head(g ? esc(g.name) : '首页', '') + START;
  if (!g) return hub(T, D, aims, care);
  const join = g.students.length ? '' : `<div class="next"><div><h3>暂无学生</h3><p>请从已有学生中选择，历史成绩会一并保留。</p></div><button class="btn go" data-do="join">添加学生</button></div>`;
  const far = E.goals[g.id] && g.students.length ? await api('/api/goals' + query()) : null;
  const goal = `<section class="card"><h3>${g.kind === 'teach' ? '班级' : '分组'}目标</h3>${far ? '' : '<p class="hint">选择目标赛事后，此处显示每名学生与目标的差距和优先训练的知识点。</p>'}${goalPicker(E, E.goals[g.id] || [], '')}</section>`;
  const r = flow && D.round;
  if (g.kind === 'teach' && g.students.length) return teach(g, await api('/api/lessons' + query()), aims(g), falling, far ? distance(far, ev) : '', goal);
  if (!r) return head(`${esc(g.name)} ${kind(g)}`, `${g.students.length} 人${aims(g) ? '，' + aims(g) : ''}`) + waiting(T.pending) + join + (flow && g.students.length ? nothing('暂无成员参加过比赛', '成员参加首场比赛后，从该场比赛开始安排讲评和补弱。') : '') + `<div class="main2">${far ? distance(far, ev) : goal}${care}</div>` + (far ? goal : '');
  const K = tasks(r, g), now = K.findIndex(k => !k[0]), k = K[now];
  const train = new Map(r.fixes.flatMap(f => f.students.map(s => [s, f.topic])).reverse());
  return `<section class="hero"><div><h1>${esc(g.name)}</h1><p class="day">${aims(g) || (g.kind === 'prep' ? '未选择目标赛事' : `已有 <b>${r.count}</b> 场比赛`)}，<b>${g.students.length}</b> 人</p><div class="do"><b>${k ? '当前待办：' + k[1] : `下一场比赛：${md(r.next_day)}`}</b><p>${k ? k[2] : '本轮待办已完成。下一场比赛结束后，请用 connect 取得成绩，查看再测结果。'}</p><a class="btn" href="${k ? k[3] : link('contest', r.contest.id, 'retest')}">${k ? k[4] : '查看再测安排'}</a></div></div><div id="loop"></div></section>` + join +
    `<div class="main2">${far ? distance(far, ev) : g.kind === 'prep' ? goal : `<section class="card"><div class="ch"><h3>学生情况</h3><a href="${link('students')}">查看各场比赛</a></div><div class="scroll"><table class="list"><thead><tr><th class="l">学生</th><th>${esc(r.contest.title)}</th><th>与平均之差</th><th>变化</th><th></th><th class="l">优先训练</th></tr></thead><tbody>${T.students.map(t => { const c = t.contests.find(c => c.id === r.contest.id); return `<tr><th>${who(t.id)}</th><td>${c ? pc(c.rate) : '未参加'}</td><td>${c ? sg(c.gap) : '–'}</td><td>${spark(t)}</td><td>${TREND[t.trend]}</td><td class="l">${esc(train.get(t.id) || '') || '<span class="hint">无明显弱点</span>'}</td></tr>` }).join('')}</tbody></table></div></section>`}
    <section class="card">${todoList('待办事项', K, now)}<h3 class="sub">重点关注</h3>${falling}</section></div>` +
    (g.kind === 'prep' && far ? road(await api('/api/plan' + query()), r) : '') + (far || g.kind === 'day' ? goal : '');
};
// ── 一轮一轮：训练、比赛、讲评、补弱、再测 ──
const todoList = (t, K, now) => `<h3>${t}</h3><ol class="to" style="margin-top:4px">${K.map((k, i) => `<li class="${k[0] ? 'y' : i === now ? 'n' : ''}"><i>${k[0] ? ic('ok') : ''}</i><div><a href="${k[3]}">${k[1]}</a>${k[0] || !k[2] ? '' : `<p class="hint">${k[2]}</p>`}</div></li>`).join('')}</ol>`;
const TAB = ['train', 'scores', 'code', 'fix', 'retest'], stepNames = g => ['训练', g.kind === 'prep' ? '模拟考' : '比赛', '讲评', '补弱', '再测'];
const level = (a, b) => b ? `难度 ${a && a < b ? a + '–' : ''}${b}` : '';
function tasks(r, g) {
  const c = r.contest.id, p = r.hard.find(p => !p.reviewed), left = r.fixes.filter(f => !f.assigned);
  return [[!r.unconfirmed, r.unconfirmed ? `确认 ${r.unconfirmed} 道题的知识点` : '题目的知识点已全部确认', '确认后计入弱点和差距', link('contest', c, 'topics'), '确认知识点'],
  [!p, p ? `讲评 ${esc(p.label)} ${esc(p.title)}` : '难题已全部讲评', p ? `全体平均 ${Math.round(p.average * 100)} 分，建议在课上结合代码讲评` : '', link('contest', c, 'code', ...(p ? [p.label] : [])), '讲评代码'],
  [!left.length, left.length ? `布置 ${left.length} 组补弱练习` : r.fixes.length ? '补弱练习已全部布置' : '无需补弱', left.slice(0, 2).map(f => `${esc(f.topic)} ${f.students.length} 人`).join('，') + (left.length > 2 ? '等' : ''), link('contest', c, 'fix'), '布置练习']];
}
const stepNotes = r => [!r.previous ? '首场摸底' : r.trained.length ? `${r.trained.length} 个知识点` : '未布置', `${esc(r.contest.title)}`, r.hard.length ? `难题 ${r.hard.filter(p => p.reviewed).length} / ${r.hard.length}` : '无难题', r.fixes.length ? `${r.fixes.length} 个知识点` : '无需补弱', r.next ? esc(r.next.title) : md(r.next_day)];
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
  box.innerHTML = `<svg role="group" aria-label="${mid}，当前步骤：${names[Math.min(st, 4)]}">${[0, 1, 2, 3, 4].sort((i, j) => (i < st) - (j < st)).map(j => `<path d="${seg[j]}" fill="none" stroke="${j < st ? '#fff' : '#ffffff3d'}" stroke-width="7"/>`).join('')}<text class="c" x="${W / 2}" y="111">${mid}</text>${names.map((t, j) => { const x = xs[j], y = j < 3 ? a : b, u = j < 3 ? -35 : 33; return `<a href="${f.href[j]}"><circle cx="${x}" cy="${y}" r="26" fill="transparent"/><circle cx="${x}" cy="${y}" r="${j === st ? 15 : 11}" fill="${j < st ? '#fff' : j === st ? '#ffd24a' : '#15367f'}" stroke="${j > st ? '#8fa6dc' : '#15367f'}" stroke-width="${j > st ? 3 : 4}"/>${j < st ? `<path d="M${x - 4.5} ${y}l3 3.5 6-7" fill="none" stroke="#15367f" stroke-width="2.5"/>` : ''}<text x="${x}" y="${y + u}" ${j === st ? 'style="fill:#ffd24a"' : ''}>${t}</text><text class="s" x="${x}" y="${y + u + (j < 3 ? 17 : 18)}">${short(notes[j])}</text></a>` }).join('')}</svg>`;
}
// 从现在到比赛：能排几轮，先补哪些
function road(P, r) {
  const e = P.event, every = r.every, day = n => new Date(Date.parse(r.next_day) + (n - 1) * every * 864e5).toISOString().slice(0, 10);
  const pickDays = `<label>每轮 <select data-change="every">${[...new Set([1, 7, 14, 21, 28, every])].sort((a, b) => a - b).map(n => `<option value="${n}" ${n === every ? 'selected' : ''}>${n % 7 ? n + ' 天' : n / 7 + ' 周'}</option>`).join('')}</select></label>`;
  const title = `<div class="ch"><h3>从现在到${esc(e.name)}</h3><div class="set">${pickDays}</div></div>`;
  if (!e.date || e.date <= R.today) return `<section class="card">${title}<p class="hint">${e.date ? '比赛日已过' : '未设置比赛日'}。<a href="${link('event', e.id, 'info')}">填写比赛日</a>后，此处显示剩余轮数和各轮的补弱内容。</p></section>`;
  const N = Math.max(0, Math.floor(days(r.next_day, e.date) / every) + (r.next_day < e.date ? 1 : 0)), L = P.topics, z = Math.min(P.years, Math.floor(N / 3)), a = Math.min(Math.ceil(L.length / 2), N - z), b = N - a - z, n0 = r.count + 1;
  const span = (from, n) => `第 ${from}${n > 1 ? '–' + (from + n - 1) : ''} 轮`, cut = L.length - a * 2;
  return `<section class="card">${title}<div class="ph">${[[r.count, 'var(--ok)', '已完成', `前 ${r.count} 轮`], [a, '#e0a800', '补弱', `${span(n0, a)}，每轮补 2 个知识点`], [b, 'var(--blue)', '巩固提高', `${span(n0 + a, b)}，按再测结果安排`], [z, 'var(--text)', '整套模拟考', `${span(n0 + a + b, z)}，每轮一套往届题目`]].filter(x => x[0] > 0).map(x => `<div style="--f:${Math.max(x[0], 3)};--b:${x[1]}"><b>${x[2]}</b><span>${x[3]}</span></div>`).join('')}</div>${a ? `<ul class="rows" style="margin-top:8px">${Array.from({ length: Math.min(a, 4) }, (_, i) => row(`<b style="width:74px">第 ${n0 + i} 轮</b><span class="hint" style="width:52px">${md(day(i + 1))}</span>${L.slice(i * 2, i * 2 + 2).map(x => `<b>${esc(x.topic)}</b><span class="hint">${level(x.from, x.to)}</span>`).join('')}`)).join('')}</ul>` : ''}<p class="hint" style="margin-top:6px">${cut > 0 ? `剩余轮数不足，${cut} 个知识点未能排入，已优先安排丢分较多的知识点。` : '优先安排丢分较多的知识点，每次再测后重新安排。'}</p></section>`;
}
function hub(T, D, aims, care) {
  const two = R.students.filter(s => R.groups.filter(x => x.students.includes(s)).length > 1).length;
  const rows = R.groups.map(x => {
    const r = D.rounds[x.id], L = D.lessons[x.id], t0 = L?.lessons[L.now], K = r ? tasks(r, x).slice(1) : t0 ? lessonTasks(L) : [], k = K.find(k => !k[0]), n = K.filter(k => !k[0]).length, to = h => h.replace(/^#all/, '#' + x.id);
    const [t, p, h, b] = !x.students.length ? ['添加学生', '暂无学生', `#${x.id}/class`, '添加学生'] : x.kind === 'teach' && !t0 ? ['安排课程', '填写每节课的知识点', `#${x.id}/lesson-new`, '安排课程'] : x.kind !== 'teach' && !r ? ['暂无成员参加过比赛', '', `#${x.id}/home`, '查看'] : k ? [k[1], k[2] + (n > 1 ? `${k[2] ? '。' : ''}另有 ${n - 1} 项待办` : ''), to(k[3]), k[4]] : [t0 ? '查看掌握情况' : `下一场比赛：${md(r.next_day)}`, t0 ? `第 ${t0.no} 节　${esc(t0.topic)}` : '本轮待办已完成', `#${x.id}/home`, '查看'];
    return `<li><div><h3><a href="#${x.id}/home">${esc(x.name)}</a>${kind(x)}</h3><p class="hint">${x.students.length} 人${t0 ? `，第 ${t0.no} 节，共 ${L.lessons.length} 节，${when(t0.day)}上课` : ''}${aims(x) ? '，' + aims(x) : ''}</p></div><div><b>${t}</b><p class="hint">${p}</p></div><a class="btn" href="${h}">${b}</a></li>`;
  });
  return head('首页', `${md(R.today)}，${R.groups.length} 个班级和分组，${R.students.length} 名学生${two ? `，其中 ${two} 人同时属于两个以上` : ''}`, `<a class="btn" href="${link('class-new')}">${ic('plus')}新建班级或分组</a>`) + waiting(T.pending) +
    `<div class="main2"><section class="card"><h3>各班级和分组的待办</h3>${R.groups.length ? `<ul class="hb">${rows.join('')}</ul>` : '<p class="hint">建立班级或分组后，可分别查看成绩、目标和待办事项。</p>'}</section>${care}</div>`;
}
const bar = (f) => { const e = f.estimate, p = v => v / e.max * 100 + '%'; return e.missing.length ? `<div class="st"><span class="hint" style="top:10px;background:var(--card);padding-right:8px">数据不足</span></div>` : `<div class="st">${Object.entries(e.bars).map(([a, v]) => `<span class="l ${a === f.want ? 'g' : ''}" style="left:${p(v)}" title="${esc(a)}线 ${Math.round(v)}"></span>`).join('')}<span class="r" style="left:${p(e.low)};width:calc(${p(e.high)} - ${p(e.low)})"></span><span class="m" style="left:${p(e.value)}" title="估计 ${Math.round(e.value)}"></span></div>` };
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
const gapText = f => f.gap == null ? '<span class="hint">无法估计</span>' : f.gap > 0 ? `<span>差 <b>${Math.ceil(f.gap)}</b></span>` : `<span class="up">过线 ${Math.floor(-f.gap)}</span>`;
function distance(far, ev) {
  const groups = Map.groupBy ? Map.groupBy(far.students, s => s.event) : far.students.reduce((m, s) => m.set(s.event, [...(m.get(s.event) || []), s]), new Map());
  const ok = far.students.filter(s => s.gap != null), hit = ok.filter(s => s.gap <= 0).length;
  return `<section class="card"><div class="ch"><h3>${ok.length ? `${ok.length} 人有数据，${hit} 人预计达到目标线` : '数据不足，暂不估计奖项'}</h3>${ok.length ? '<div class="key"><span><i style="background:var(--blue);opacity:.35"></i>估计得分的范围</span><span><i style="width:0;height:13px;border-left:3px solid var(--text);border-radius:0"></i>目标线</span></div>' : ''}</div><div class="bd">${[...groups].map(([i, list]) => {
    const axis = scale((list.find(s => s.gap != null) || list[0]).estimate);
    return `<p class="oth"><b><a href="${link('event', i, 'compare')}">${esc(ev[i].name)}</a></b></p>${axis ? `<div class="ax"><span></span>${axis}<span>与目标之差</span><span>优先训练</span></div>` : ''}` + list.map(s => `<div><b>${who(s.id)}</b>${bar(s)}${gapText(s)}<span class="p">${s.training[0] ? esc(s.training[0].topic) : '<span class="hint">无需补弱</span>'}</span></div>`).join('')
  }).join('')}</div><p class="hint" style="margin-top:8px">得分依据往届题目估计，仅供参考。</p></section>`;
}
const goalPicker = (E, chosen, student) => `<div class="gl2">${chosen.map((i, n) => { const e = E.events.find(e => e.id === i); return `<span class="chip"><a href="${link('event', i, 'compare')}">${esc(e.name)}</a>${n ? `<button class="lk" data-do="goal-first" data-id="${i}" data-s="${student}">设为主要目标</button>` : chosen.length > 1 ? '<span class="hint">主要目标</span>' : ''}<button class="lk" data-do="goal-drop" data-id="${i}" data-s="${student}">移除</button></span>` }).join('')}<select data-change="goal-add" data-s="${student}" aria-label="添加目标赛事"><option value="">添加目标赛事</option>${E.events.filter(e => !e.archived && !chosen.includes(e.id)).map(e => `<option value="${e.id}">${esc(e.name)}</option>`).join('')}</select><a href="${link('event-new')}">新建赛事</a></div>`;

// ── 授课：备课、讲课、课堂讲评、课后练习、掌握情况 ──
const LTAB = ['prep', 'teach', 'class', 'home', 'check'], LNAME = ['备课', '讲课', '课堂讲评', '课后练习', '掌握情况'], MASTER = .6;
const when = d => { const n = days(R.today, d); return n === 0 ? '今天' : n === 1 ? '明天' : `${md(d)} ` };
const lh = (x, t) => link('lesson', x.id, t);
function lessonTasks(D) {
  const x = D.lessons[D.now], b = D.lessons[D.now - 1], st = x.stage, h = t => lh(x, t);
  return [[st > 0, st > 0 ? '备课已完成' : `准备第 ${x.no} 节课`, b && b.known > b.ok ? `复习${esc(b.topic)}，${b.known - b.ok} 人未掌握` : '选择例题', h('prep'), '开始备课'],
  [st > 1, st > 1 ? `已讲授${esc(x.topic)}` : `讲授${esc(x.topic)}`, '结合学生的常见错误', h('teach'), '查看例题'],
  [st > 2, st > 2 ? '课堂练习已讲评' : '讲评课堂练习', '组织课堂练习并取得成绩', h('class'), '讲评代码'],
  [st > 3, st > 3 ? '课后练习已布置' : '布置课后练习', '按课堂练习的得分率分为两组', h('home'), '布置练习']];
}
const lessonFive = D => { const x = D.lessons[D.now]; return { names: LNAME, notes: [x.stage > 0 ? '已完成' : '选择例题', esc(x.topic), x.stage > 2 ? '已讲评' : '课堂练习', x.stage > 3 ? '已布置' : '分为两组', x.known ? `${x.ok} / ${x.known} 人掌握` : '暂无成绩'], now: x.stage, done: j => j < x.stage, href: LTAB.map(t => lh(x, t)), title: `第 ${x.no} 节` } };
function teach(g, D, aims, falling, far, goal) {
  const L = D.lessons, x = L[D.now];
  if (!x) return head(`${esc(g.name)} ${kind(g)}`, `${g.students.length} 人${aims ? '，' + aims : ''}`) + `<div class="next"><div><h3>安排课程</h3><p>填写每节课的知识点后，可按步骤备课、讲课，并查看每名学生的掌握情况。</p></div><a class="btn go" href="${link('lesson-new')}">安排课程</a></div><div class="main2">${far || goal}<section class="card"><h3>重点关注</h3>${falling}</section></div>${far ? goal : ''}`;
  const K = lessonTasks(D), n = K.findIndex(k => !k[0]), k = K[n] || [0, '查看掌握情况', x.stage > 4 ? '本节课的步骤已全部完成' : '取得课后练习的成绩后，请关联到本节课', lh(x, 'check'), '查看'], V = L.filter(x => x.over).slice(-6), last = V.at(-1), stuck = D.students.filter(s => s.streak > 1).sort((a, b) => b.streak - a.streak), lack = D.students.filter(s => s.lacking.length), e = D.event;
  return `<section class="hero"><div><h1>${esc(g.name)}</h1><p class="day">第 <b>${x.no}</b> 节，共 ${L.length} 节，${when(x.day)}上课，<b>${g.students.length}</b> 人</p><div class="do"><b>当前待办：${k[1]}</b><p>${k[2]}</p><a class="btn" href="${k[3]}">${k[4]}</a></div></div><div id="loop"></div></section>
  <div class="main2"><section class="card">${last ? `<div class="ch"><h3>${last.known ? `第 ${last.no} 节　${esc(last.topic)}：${last.known} 人有成绩，${last.ok} 人掌握` : `第 ${last.no} 节　${esc(last.topic)}：暂无成绩`}</h3><div class="key"><span><i class="p"></i>未掌握，低于 60%</span></div></div><div class="scroll"><table><thead><tr><th class="l">学生</th>${V.map(l => `<th><a href="${lh(l, 'check')}">第 ${l.no} 节</a><small>${esc(l.topic)}</small></th>`).join('')}<th>掌握节数</th></tr></thead><tbody>${D.students.map(s => `<tr><th>${who(s.id)}</th>${V.map(l => cell(s.each[l.id], { href: lh(l, 'check'), weak: s.each[l.id] != null && s.each[l.id] < MASTER })).join('')}<td><b>${Object.values(s.each).filter(r => r != null && r >= MASTER - 1e-9).length}</b> / ${Object.keys(s.each).length} 节</td></tr>`).join('')}</tbody></table></div><p class="hint" style="margin-top:8px">计入上课后的课堂练习、课后练习，以及比赛中考查该知识点的题目。“–”表示暂无成绩。</p>` : '<h3>暂无已上的课</h3><p class="hint">完成第一节课后，此处显示每名学生的掌握情况。</p>'}</section>
  <section class="card">${todoList('待办事项', K, n)}<h3 class="sub">重点关注</h3><ul class="rows">${stuck.map(s => row(`<b>${who(s.id)}</b><span class="x hint">连续 ${s.streak} 节未掌握</span>`)).join('') || row('暂无连续两节未掌握的学生')}</ul>${lack.length ? `<h3 class="sub">待补课</h3><ul class="rows">${lack.map(s => row(`<b>${who(s.id)}</b><span class="hint">${s.lacking.map(x => esc(x.topic)).join('、')}</span>`)).join('')}</ul>` : ''}</section></div>
  <section class="card"><div class="ch"><h3>课程进度</h3><a class="btn" href="${link('lesson-new')}">添加课程</a></div><div class="crs">${L.map(l => `<a class="${l === x ? 'n' : l.over ? '' : 'f'}" href="${lh(l, l.over && l !== x ? 'check' : 'prep')}"><span>${l.no}　${md(l.day)}</span><b>${esc(l.topic)}</b>${l.over && l.known ? `<div class="meter"><i style="width:${l.ok / l.known * 100}%"></i></div><span>${l.ok} / ${l.known} 人掌握</span>` : ''}</a>`).join('')}</div></section>` +
    (e && e.need ? `<div class="next"><div><h3>课程覆盖了${esc(e.name)}的 ${e.need - e.left.length} / ${e.need} 个往届知识点</h3><p>${e.left.length ? `未排入课程：${e.left.map(esc).join('、')}` : '已全部排入课程'}</p></div></div>` : '') + far + goal;
}
PAGES['lesson-new'] = async () => G()?.kind !== 'teach' ? nothing('请在左侧选择授课班级') : head('安排课程', '每行一节课，之后可以添加和修改') + `<section class="card"><form data-form="lessons"><div class="fm"><label>第一节的日期<input type="date" name="first" value="${R.today}" required></label><label>上课间隔，天<input type="number" name="every" min="1" max="90" value="7"></label></div><textarea name="text" rows="8" required placeholder="前缀和&#10;二分答案&#10;2027-03-06 最短路" aria-label="每节课讲的知识点"></textarea><p class="hint">填写知识点的名称或常用别名。某节课的日期不同时，在行首写明日期，之后的课程从该日期顺延。已上的课可以补录。</p><div class="acts"><button class="btn go">加入课程</button></div></form></section>`;
PAGES.lesson = async (id, tab = 'prep') => {
  const g = G();
  if (g?.kind !== 'teach') return nothing('请在左侧选择授课班级');
  if (!id) { const D = await api('/api/lessons' + query()), x = D.lessons[D.now]; if (!x) return PAGES['lesson-new'](); id = route.args[0] = x.id; tab = LTAB[Math.min(x.stage, 4)] }
  if (!LTAB.includes(tab)) tab = 'prep';
  const [x, W] = await Promise.all([api('/api/lesson' + query({ id })), ['class', 'home'].includes(tab) ? api('/api/works') : null]), on = x.examples.filter(p => p.chosen), known = x.students.filter(s => s.after != null), ok = known.filter(s => s.after >= MASTER - 1e-9);
  const f = { names: LNAME, notes: [`${on.length} 道例题`, esc(x.topic), x.class.length ? `${x.practice.problems.length} 道题` : '暂无成绩', x.assigned ? '已布置' : '分为两组', known.length ? `${ok.length} / ${known.length} 人掌握` : '暂无成绩'], now: x.stage, done: j => j < x.stage, href: LTAB.map(t => lh(x, t)) };
  return head(`第 ${x.no} 节　${esc(x.topic)}`, `${when(x.day)}上课，共 ${x.count} 节，${x.students.length} 人`, `<span class="q">${x.previous ? `<a class="btn" href="${lh(x.previous, tab)}">上一节</a>` : ''}${x.next ? `<a class="btn" href="${lh(x.next, tab)}">下一节</a>` : ''}</span>`) + fiveBar(f, LTAB.indexOf(tab)) + LESSON[tab](x, { on, known, ok, W, d: usual(x) });
};
const mark = (x, key, t, p, b) => `<div class="next"><div><h3>${x[key] ? '本步骤已完成' : t}</h3><p>${x[key] ? '' : p}</p></div><button class="btn ${x[key] ? '' : 'go'}" data-do="lesson-mark" data-id="${x.id}" data-key="${key}" data-on="${x[key] ? '' : 1}">${x[key] ? '标为未完成' : b}</button></div>`;
const linker = (x, key, t) => `<section class="card"><h3>${t}</h3><p class="hint">请在 OJ 上将练习创建为比赛，用 connect 取得成绩后在此选择。其中的题目均计入本节课的知识点。</p><div class="gl2" style="margin-top:10px">${x[key].map(i => { const c = x.contests.find(c => c.id === i); return `<span class="chip">${c ? `<a href="${link('contest', i)}">${esc(c.title)}</a>` : esc(i)}<button class="lk" data-do="unlink" data-id="${x.id}" data-key="${key}" data-c="${esc(i)}">移除</button></span>` }).join('')}<select data-change="link" data-id="${x.id}" data-key="${key}" aria-label="选择比赛"><option value="">选择比赛</option>${x.contests.filter(c => !x.class.includes(c.id) && !x.home.includes(c.id)).map(c => `<option value="${esc(c.id)}">${begun(c.begin)}　${esc(c.title)}</option>`).join('')}</select></div></section>`;
// 例题的平均难度，练习按它上下浮动；例题都没有难度时是 0
const usual = x => { const L = x.examples.filter(p => p.difficulty); return L.length ? Math.round(L.reduce((a, p) => a + p.difficulty, 0) / L.length) : 0 };
const near = (d, a, b) => d ? { min: Math.max(1, d + a), max: Math.max(1, Math.min(10, d + b)) } : {};
const LESSON = {
  prep(x, { on }) {
    const b = x.previous, seen = x.students.filter(s => s.before != null), m = b ? b.missed : [];
    return `<div class="two"><section class="card"><h3>课前复习${b ? '：' + esc(b.topic) : ''}</h3>${!b ? '<p class="hint">本节为第一节课，无需复习。</p>' : !b.known ? '<p class="hint">上一节课暂无成绩。</p>' : m.length ? `<p style="margin-top:6px"><b>${m.length}</b> 人未掌握：${people(m)}</p><p class="hint" style="margin-top:4px">${m.length >= x.students.length / 2 ? '至少一半学生未掌握，建议课前重新讲解。' : '多数学生已掌握，可以课后单独辅导。'}</p>` : '<p class="hint">有成绩的学生均已掌握，可以直接讲授新内容。</p>'}</section>
    <section class="card"><h3>本节课</h3><form data-form="lesson" data-id="${x.id}"><div class="fm"><label>知识点<input type="text" name="topic" value="${esc(x.topic)}" list="topics" required></label><label>日期<input type="date" name="day" value="${x.day}" required></label></div><datalist id="topics">${x.names.map(t => `<option>${esc(t)}</option>`).join('')}</datalist><div class="acts"><button class="btn">保存</button><button type="button" class="lk" data-do="lesson-remove" data-id="${x.id}">删除本节课</button></div></form><p class="hint" style="margin-top:6px">${seen.length ? `上课前已考查，${seen.length} 人有成绩，${seen.filter(s => s.before >= MASTER - 1e-9).length} 人达到 60%。` : '上课前未考查，按新内容讲授。'}</p></section></div>
    <section class="card"><div class="ch"><h3>例题：已选 ${on.length} 道</h3><button class="btn" data-do="copy" data-text="${esc(x.topic)} 3 道">复制选题条件</button></div><p class="hint">列出已有比赛和往届题目中考查该知识点的题目。</p>${x.examples.length ? `<ul class="rows">${x.examples.map(p => row(`<label class="q"><input type="checkbox" data-example="${esc(p.id)}" data-id="${x.id}" ${p.chosen ? 'checked' : ''}><b>${esc(p.title)}</b></label><span class="hint">${esc(p.from)}${p.difficulty ? `，难度 ${p.difficulty}` : ''}</span><span class="x hint">${p.rate == null ? '学生未做过' : `班级平均 ${Math.round(p.rate * 100)} 分`}</span>`)).join('')}</ul>` : '<p style="margin-top:8px">暂无该知识点的题目。</p>'}</section>` + mark(x, 'prepared', '完成备课', '所选例题按难度从低到高列在「讲课」中。', '标为已完成');
  },
  teach: (x, { on }) => (on.length ? on.map((p, i) => `<section class="card"><div class="ch"><h3>例 ${i + 1}　${esc(p.title)}</h3><span class="hint">${esc(p.from)}${p.difficulty ? `，难度 ${p.difficulty}` : ''}</span></div>${p.notes.length ? `<p class="hint" style="margin-top:4px">学生的常见错误：</p><ul class="rows">${p.notes.map(n => row(`${n.cause ? `<span class="tag w">${esc(n.cause)}</span>` : ''}<span style="flex:1 1 220px">${esc(n.summary)}</span><a class="x" href="${link('contest', p.contest, 'code', p.label, n.student)}">查看讲评</a>`)).join('')}</ul>` : `<p class="hint" style="margin-top:4px">${p.contest ? `暂无已讲评的代码。<a href="${link('contest', p.contest, 'code', p.label)}">讲评代码</a>` : '往届题目，学生未做过，可用于课堂练习。'}</p>`}</section>`).join('') : nothing('未选择例题', '在「备课」中选择例题后，此处列出学生的常见错误。')) + mark(x, 'taught', '完成讲课', '下一步组织课堂练习。', '标为已完成'),
  class(x, { W, d }) {
    const P = x.practice, low = P.students.filter(s => s.rate < MASTER - 1e-9).length;
    const make = !x.class.length && canPick(W) && W.can.contest ? maker(`${route.group}/${x.id}/class`, W, { head: '课堂练习', hint: '供学生在课堂上完成，取得成绩后在下方关联。', title: `${x.topic}课堂练习`, start: `${x.day > R.today ? x.day : R.today}T14:00`, hours: 1, groups: [{ topic: x.topic, count: 2, ...near(d, -1, 0) }] }) : '';
    return make + linker(x, 'class', make ? '关联已有的比赛' : '课堂练习') + (P.students.length ? `<section class="card"><h3>${P.students.length - low} 人达标，${low} 人未达标</h3><div class="scroll"><table><thead><tr><th class="l">学生</th>${P.problems.map(p => `<th><a href="${link('contest', p.contest, 'code', p.label)}">${esc(p.label)}</a><small>${esc(p.title)}</small></th>`).join('')}<th>得分率</th></tr></thead><tbody>${P.students.map(s => `<tr><th>${who(s.id)}</th>${s.cells.map((v, i) => v === false ? '<td>–</td>' : v === null ? '<td class="hint">未提交</td>' : cell(v, { href: v < 1 ? link('contest', P.problems[i].contest, 'code', P.problems[i].label, s.id) : '' })).join('')}<td><b class="${s.rate < MASTER - 1e-9 ? 'down' : ''}">${pc(s.rate)}</b></td></tr>`).join('')}</tbody></table></div><p class="hint">按得分率从低到高排列。点击未满分的单元格，可讲评对应的代码。</p></section>` : x.class.length ? nothing('该练习中没有本班学生') : '') + mark(x, 'reviewed', '完成课堂讲评', '下一步按课堂练习的结果分组布置课后练习。', '标为已完成');
  },
  home(x, { W, d }) {
    const P = x.practice.students, lo = P.filter(s => s.rate < MASTER - 1e-9).map(s => s.id), hi = P.filter(s => s.rate >= MASTER - 1e-9).map(s => s.id);
    const ready = canPick(W) && P.length && !x.assigned;
    const part = (t, g, a, b, k, i) => { const q = { topic: x.topic, count: 3, ...near(d, a, b) }; return row(`<div style="flex:1 1 300px"><p><b>${t}</b>　<span class="hint">${g.length} 人，${esc(cond(q))}</span></p><p style="margin-top:4px">${people(g) || '无'}</p>${k ? shown(k, i, W) : ''}</div>${k ? kitButtons(k, W, i) : `<button class="btn" data-do="copy" data-text="${esc(cond(q))}">复制选题条件</button>`}${k && k.flow && k.at === i ? `<div style="flex:1 0 100%">${flow(k)}</div>` : ''}`) };
    const two = k => `<section class="card"><h3>按课堂练习的结果分组</h3>${k ? where(k, W) : ''}<ul class="rows">${part('巩固组', lo, -2, -1, k, 0)}${part('提高组', hi, 0, 1, k, 1)}</ul>${k || !W || x.assigned ? '' : nudge(W)}</section>`;
    return (ready ? kit(`${route.group}/${x.id}/home`, k => { k.W = W; ensure(k, [[-2, -1], [0, 1]].map(r => ({ topic: x.topic, count: 3, ...near(d, ...r) }))); return two(k) }) : P.length ? two() : nothing('暂无课堂练习的成绩', '关联课堂练习后，此处按得分率 60% 分为两组。')) + mark(x, 'assigned', '完成布置', '在 OJ 上布置后，请标为已布置。', '标为已布置') + linker(x, 'home', '课后练习的成绩');
  },
  check(x, { known, ok }) {
    const p = r => 4 + r * 92 + '%', bad = known.filter(s => !ok.includes(s)).map(s => s.id);
    return (known.length ? `<section class="card"><div class="ch"><h3>${known.length} 人有成绩，${ok.length} 人掌握${esc(x.topic)}</h3><div class="key"><span><i class="o"></i>上课前</span><span><i class="f"></i>现在</span><span><i class="d"></i>掌握线 60%</span></div></div><div class="scroll"><table class="list"><thead><tr><th class="l">学生</th><th>得分率</th><th>上课前</th><th>现在</th><th>题数</th></tr></thead><tbody>${x.students.map(s => `<tr><th>${who(s.id)}</th><td style="width:40%"><div class="db"><span class="g" style="left:${p(MASTER)}"></span>${s.before != null && s.after != null ? `<span class="w" style="left:${p(Math.min(s.before, s.after))};width:${Math.abs(s.before - s.after) * 92}%"></span>` : ''}${s.before == null ? '' : `<span class="a" style="left:${p(s.before)}"></span>`}${s.after == null ? '' : `<span class="b" style="left:${p(s.after)}"></span>`}</div></td><td>${s.before == null ? '未考查' : pc(s.before)}</td><td><b class="${s.after != null && s.after < MASTER - 1e-9 ? 'down' : ''}">${s.after == null ? '暂无成绩' : pc(s.after)}</b></td><td>${s.count}</td></tr>`).join('')}</tbody></table></div><p class="hint">计入课堂练习、课后练习，以及上课后比赛中考查${esc(x.topic)}的题目。</p></section>` : nothing('暂无成绩', '关联课堂练习或课后练习，或后续比赛考查该知识点后，此处显示掌握情况。')) +
      (bad.length ? `<div class="next"><div><h3>${bad.length} 人未掌握</h3><p>${people(bad)}${x.next ? `。已列入第 ${x.next.no} 节的课前复习。` : ''}</p></div>${x.next ? `<a class="btn" href="${lh(x.next, 'prep')}">查看第 ${x.next.no} 节</a>` : ''}</div>` : '') + linker(x, 'home', '课后练习的成绩');
  },
};
// ── 题目：算砚的页面 ──
// 算砚的页面放在单独的位置，换到别的页面再回来时不用重新打开
let deskUrl = '', poll = 0;
PAGES.problems = async () => {
  const D = await api('/api/problems' + (PAGES.problems.seen ? '' : '?again=1')), p = D.plugin, j = D.job;
  PAGES.problems.seen = true;
  const title = '题目', note = '由算砚提供出题、验题和造数据功能', busy = j.running;
  clearTimeout(poll);
  if (busy) poll = setTimeout(() => route.page === 'problems' && draw(true), 700);
  const log = j.lines.length && (busy || j.error) ? `<ul class="rows">${j.lines.slice(-6).map(t => row(esc(t))).join('')}</ul>` : '', fail = j.error && !busy ? `<p class="warnb" role="alert" style="white-space:pre-wrap">${esc(j.error)}</p>` : '';
  if (!p.ready || busy && j.kind === 'install') return head(title, note) + `<section class="card"><h3>${busy ? '正在安装算砚' : p.version ? '算砚版本过低' : '未安装算砚'}</h3><p class="hint">算砚负责出题、验题、造数据、发布题目和创建比赛。程序安装在用户文件夹中，不需要管理员权限，不改动其他系统设置。未安装 Node.js 时一并下载，约 40 至 60 MB。</p>${log}${fail}${busy ? '' : `<div class="acts"><button class="btn go" data-do="install">${p.version ? '更新' : '安装算砚'}</button></div>`}</section>`;
  if (!D.folder || route.args[0] === 'folder') return head(title, note) + `<section class="card"><h3>题目文件夹</h3><p class="hint">请填写完整路径。已使用算砚的，请填写现有的题目文件夹。</p><form data-form="folder"><input type="text" name="path" value="${esc(D.folder)}" required placeholder="例如 D:\\题目" aria-label="题目文件夹" style="max-width:520px"><div class="set" style="margin-top:10px"><label><input type="checkbox" name="create">文件夹不存在时新建</label></div><div class="acts"><button class="btn go">保存并启动算砚</button></div></form></section>`;
  if (busy || !D.page) return head(title, note) + `<section class="card"><h3>${busy ? '正在启动算砚' : '算砚 ' + esc(p.version)}</h3><p class="hint">题目文件夹：${esc(D.folder)}　<a href="${link('problems', 'folder')}">更换文件夹</a></p>${fail}${busy ? '' : '<div class="acts"><button class="btn go" data-do="open-desk">启动算砚</button></div>'}</section>`;
  const W = (await api('/api/weak' + query())).topics.filter(t => t.weak).slice(0, 5);
  const bar = `<div class="dk"><b>${G() ? esc(G().name) : '全体学生'}的弱点</b>${W.map(t => `<button class="chip" data-do="copy" data-text="${esc(t.topic)}" title="复制知识点名称，用于搜索题目">${esc(t.topic)} ${pc(t.rate)}</button>`).join('') || '<span class="hint">无得分率低于 40% 的知识点</span>'}<span class="x"><a href="${link('problems', 'folder')}">更换文件夹</a>　<button class="lk" data-do="install">更新算砚</button></span></div>`;
  if (!D.page.embeds) return head(title, note) + bar + `<section class="card"><h3>当前版本的算砚不支持嵌入</h3><p class="hint">算砚 ${esc(p.version)} 需要在新窗口中打开。更新到 0.10.0 或更高版本后，可直接在此显示。</p><div class="acts"><button class="btn go" data-do="install">更新</button><a class="btn" href="${esc(D.page.url)}" target="_blank" rel="noopener">在新窗口打开算砚</a></div></section>`;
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
  return head('设置', '') + ME.whose() + parts(W) + `<section class="card"><h3>补课规则</h3><p class="hint">默认关闭。启用后，学生加入授课班级时，列出加入前已讲授且该学生未达标的课程。</p><form data-form="makeup"><div class="set" style="margin-top:10px"><label><input type="checkbox" name="on" ${m.on ? 'checked' : ''}>启用补课规则</label><label>得分率低于 <input type="number" name="line" min="1" max="100" value="${m.line}" style="width:76px;min-height:36px;padding:0 8px"> % 时需要补课</label><label><input type="checkbox" name="other" ${m.other ? 'checked' : ''}>计入上课前的比赛成绩</label></div><p class="hint" style="margin-top:8px">无成绩的课程同样列为待补课。</p><div class="acts"><button class="btn go">保存</button></div></form></section>`;
};

// ── 学生与班级 ──
const pendingDay = m => m.from > R.today ? `${ymd(m.from)} 加入` : m.to ? `${ymd(m.to)} 离开` : '';
PAGES.class = async () => {
  const g = G(), list = g ? [...g.students, ...R.students.filter(s => !g.students.includes(s) && since(s, g.id))] : R.students;
  const check = s => `<input type="checkbox" data-sel="${s}" ${pick.students.has(s) ? 'checked' : ''} aria-label="选择 ${esc(nm(s))}">`;
  const all = list.length ? `<button class="lk" data-do="all">${list.every(s => pick.students.has(s)) ? '取消全选' : '全选'}</button>` : '';
  const undo = R.undo ? `<div class="next"><div><h3>最近一次调整</h3><p>${esc(R.undo.text)}</p></div><button class="btn" data-do="undo" data-id="${R.undo.id}">撤销</button></div>` : '';
  const form = await moveForm(list);
  if (!g) return head('学生与班级', `${R.students.length} 名学生，${R.groups.length} 个班级和分组`, `<a class="btn go" href="${link('class-new')}">${ic('plus')}新建班级或分组</a>`) + undo +
    (R.groups.length ? `<section class="card"><h3>班级和分组</h3><ul class="rows">${R.groups.map(x => row(`<b style="flex:1 1 170px">${esc(x.name)}</b>${kind(x)}<span>${x.students.length} 人</span><a class="btn" href="#${x.id}/class">管理学生</a>`)).join('')}</ul></section>` : '') +
    (R.students.length ? `<section class="card"><div class="ch"><h3>调整班级</h3>${all}</div>${pick.to && !pick.students.size && R.groups.some(x => x.id === pick.to) ? `<p class="warnb">请勾选要加入${esc(R.groups.find(x => x.id === pick.to).name)}的学生。</p>` : ''}<div class="scroll"><table class="list mx"><thead><tr><th class="l">学生</th>${R.groups.map(x => `<th>${esc(x.name)}</th>`).join('')}</tr></thead><tbody>${list.map(s => `<tr><th><span class="q">${check(s)}${who(s)}</span></th>${R.groups.map(x => { const m = since(s, x.id), old = !m && R.members.find(m => m.student === s && m.group === x.id); return `<td>${m ? `${ic('ok')}${pendingDay(m) ? ` <span class="hint">${pendingDay(m)}</span>` : ''}` : old ? `<span class="hint">${ymd(old.to)} 离开</span>` : ''}</td>` }).join('')}</tr>`).join('')}</tbody></table></div>${form}</section>` : START);
  const gone = R.students.filter(s => !since(s, g.id) && R.members.some(m => m.student === s && m.group === g.id));
  return head(`${esc(g.name)} ${kind(g)}`, `${g.students.length} 人`, `<span class="q"><button class="btn" data-do="rename">重命名</button>${R.members.some(m => m.group === g.id) ? '' : '<button class="btn" data-do="remove">删除</button>'}</span>`) + undo +
    `<section class="card"><div class="ch"><h3>学生</h3><span class="q"><button class="btn" data-do="join">添加学生</button>${all}</span></div>${list.length ? `<div class="scroll"><table class="list"><thead><tr><th class="l">学生</th><th class="l">加入</th><th class="l">同时所在</th></tr></thead><tbody>${list.map(s => { const m = since(s, g.id); return `<tr><th><span class="q">${check(s)}${who(s)}</span></th><td class="l">${ymd(m.from)}${pendingDay(m) ? ` <span class="tag w">${m.to ? pendingDay(m) : '未到生效日期'}</span>` : ''}</td><td class="l hint">${R.groups.filter(x => x !== g && x.students.includes(s)).map(x => esc(x.name)).join('、') || '–'}</td></tr>` }).join('')}</tbody></table></div>${form}` : '<p class="hint" style="margin-top:8px">暂无学生。点击「添加学生」，从已有学生中勾选，可以多选。</p>'}${gone.length ? `<p class="hint" style="margin-top:12px">已离开的学生：${gone.map(who).join('、')}。在班期间的成绩仍计入当时的统计。</p>` : ''}</section>`;
};
const moving = () => ({ students: [...pick.students], day: pick.day || R.today, leave: pick.leave ?? route.group, to: pick.to === 'out' ? '' : pick.to });
async function moveForm(list) {
  pick.students.forEach(s => list.includes(s) || pick.students.delete(s));
  if (!pick.students.size) return `<p class="hint" style="margin-top:10px">${R.groups.length ? '勾选学生后，可以批量加入、调换或退出班级和分组。' : '请先新建班级或分组，再添加学生。'}</p>`;
  const v = moving();
  let plan = '';
  if (pick.to) {
    try {
      const p = await api('/api/roster/plan', v), n = p.go.length + p.stay.length;
      plan = `<div class="warnb"><b>${p.errors.length ? '无法调整' : '调整内容'}</b><ul>${p.lines.map(t => `<li>· ${esc(t)}</li>`).join('')}${p.errors.length || !n ? '' : '<li>· 历史成绩、讲评和弱点均保留，历史统计不变</li>'}</ul></div>` + (p.errors.length || !n ? '' : '<div class="acts"><button class="btn go" data-do="move">确认调整</button><button class="btn" data-do="cancel">取消</button><span class="hint">确认后可以撤销。</span></div>');
    } catch (e) { plan = `<div class="warnb">${esc(e.message)}</div>` }
  }
  return `<div class="mvb"><b>调整班级，已选 ${pick.students.size} 人：${v.students.map(s => esc(nm(s))).join('、')}</b><label>离开<select data-change="leave"><option value="">不离开，保留现有班级和分组</option>${R.groups.map(x => `<option value="${x.id}" ${x.id === v.leave ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</select></label><label>加入<select data-change="to"><option value="">请选择</option>${R.groups.filter(x => x.id !== v.leave).map(x => `<option value="${x.id}" ${x.id === pick.to ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}${v.leave ? `<option value="out" ${pick.to === 'out' ? 'selected' : ''}>不加入，仅退出</option>` : ''}</select></label><label>生效日期<input type="date" data-change="day" value="${v.day}"></label></div>${plan}`;
}
PAGES['class-new'] = async () => head('新建班级或分组', '数量不限，可随时重命名') + `<section class="card"><form data-form="group"><div class="fm"><label>名称<input type="text" name="name" maxlength="30" required placeholder="例如 周六普及班"></label><label>类型<select name="kind"><option value="teach">授课</option><option value="prep">备赛</option><option value="day">日常</option></select></label></div><div class="acts"><button class="btn go">新建并添加学生</button></div></form></section>`;

// ── 目标赛事 ──
const COUNT = { papers: n => `往届 ${n} 道`, outline: () => '考纲', lines: () => '分数线' };
PAGES.events = async () => {
  const E = await api('/api/events'); PAGES.events.data = E;
  return head('目标赛事', self() ? '数量不限，可选择多个作为目标' : '数量不限，班级、分组和学生均可选择多个目标', `<a class="btn go" href="${link('event-new')}">${ic('plus')}新建赛事</a>`) + (E.events.length ? `<section class="card"><div class="set"><input type="text" id="find" value="${esc(find.text)}" placeholder="搜索赛事" aria-label="搜索赛事" style="margin:0;width:220px"><select data-change="category" aria-label="分类"><option value="">全部分类</option>${[...new Set(E.events.map(e => e.category).filter(Boolean))].map(c => `<option ${c === find.category ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select><label><input type="checkbox" data-change="archived" ${find.archived ? 'checked' : ''}>显示已归档</label></div><div id="found">${eventRows(E)}</div></section>` : nothing('暂无赛事', '可以建立任意赛事，例如校赛、市赛、省选、夏令营选拔。仅名称为必填项。'));
};
function eventRows(E) {
  const q = find.text.trim().toLowerCase(), L = E.events.filter(e => e.archived === find.archived && (!find.category || e.category === find.category) && (e.name + e.category).toLowerCase().includes(q)).sort((a, b) => (a.date || '9').localeCompare(b.date || '9'));
  return L.length ? `<div class="scroll"><table class="list"><thead><tr><th class="l">赛事</th><th class="l">比赛日</th><th class="l">参加对象</th><th class="l">资料</th><th></th></tr></thead><tbody>${L.map(e => `<tr><th><a href="${link('event', e.id, e.count.papers ? 'compare' : 'info')}">${esc(e.name)}</a><small>${[e.category, e.scoring === 'points' ? '按得分' : '按过题数'].filter(Boolean).map(esc).join('，')}</small></th><td class="l">${e.date ? `${ymd(e.date)}${e.date > E.today ? ` <span class="hint">还有 ${days(E.today, e.date)} 天</span>` : ''}` : '<span class="hint">未设置</span>'}</td><td class="l">${[...e.groups.map(esc), e.students ? `${e.students} 人自选` : ''].filter(Boolean).join('、') || '<span class="hint">–</span>'}</td><td class="l hint">${Object.keys(COUNT).filter(k => e.count[k]).map(k => COUNT[k](e.count[k])).join('、') || '未录入'}</td><td><a class="btn" href="${link('event-new', e.id)}">复制</a></td></tr>`).join('')}</tbody></table></div>` : '<p class="hint" style="margin-top:12px">未找到符合条件的赛事。</p>';
}
const fields = (e, all) => `<div class="fm"><label>名称<input type="text" name="name" value="${esc(e.name)}" maxlength="30" required placeholder="例如 校赛、省选、夏令营选拔"></label><label>分类<input type="text" name="category" value="${esc(e.category)}" maxlength="12" list="cats" placeholder="自定义，例如 校内"></label><label>计分方式<select name="scoring"><option value="points">按得分，有部分分</option><option value="solved" ${e.scoring === 'solved' ? 'selected' : ''}>按过题数，没有部分分</option></select></label><label>比赛日<input type="date" name="date" value="${e.date || ''}"></label><label>题数<input type="number" name="problems" min="1" max="50" value="${e.problems ?? ''}"></label><label>每题满分<input type="number" name="full" min="1" value="${e.full ?? ''}" placeholder="默认 100"></label><label>时长，小时<input type="number" name="hours" min="0.5" step="0.5" value="${e.hours ?? ''}"></label></div><datalist id="cats">${[...new Set([...all.map(e => e.category), '全国', '省市', '校内', '选拔', 'XCPC'].filter(Boolean))].map(c => `<option>${esc(c)}</option>`).join('')}</datalist>`;
PAGES['event-new'] = async from => {
  const E = await api('/api/events'), copy = E.events.find(e => e.id === from), t = E.templates[+(from || '').slice(1)], e = copy ? { ...copy, name: copy.name + ' 副本' } : from?.[0] === 't' && t || {};
  return head('新建赛事', copy ? `复制自${esc(copy.name)}，包含往届题目、考纲和分数线` : '仅名称为必填项') + `<section class="card"><label class="hint">创建方式<select data-change="from" style="display:block;margin-top:4px"><option value="">空白赛事</option><optgroup label="模板，仅包含赛制">${E.templates.map((x, i) => `<option value="t${i}" ${from === 't' + i ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</optgroup>${E.events.length ? `<optgroup label="复制">${E.events.map(x => `<option value="${x.id}" ${x.id === from ? 'selected' : ''}>${esc(x.name)}</option>`).join('')}</optgroup>` : ''}</select></label><form data-form="event" data-copy="${copy ? copy.id : ''}">${fields(e, E.events)}<div class="acts"><button class="btn go">新建赛事</button><span class="hint">往届题目、考纲和分数线可在新建后录入，均为选填。</span></div></form></section>`;
};
const TABS = { compare: '差距', award: '奖项参考', train: '训练单', papers: '往届题目', outline: '考纲', info: '基本信息' };
PAGES.event = async (id, tab = 'compare', student = '') => {
  if (!TABS[tab]) tab = 'compare';
  const [D, all] = await Promise.all([api('/api/event' + query({ id, student })), api('/api/events')]), e = D.event, name = self() ? '我' : student ? esc(nm(student)) : '全体学生';
  const ok = D.compare.filter(x => x.past && x.state === 'ok').length, n = D.compare.filter(x => x.past).length, years = [...new Set(e.papers.map(p => p.year))], unit = e.scoring === 'points' ? '分' : '题';
  const sub = { compare: n ? `${n} 个知识点，达到 ${ok} 个` : '暂无往届题目', award: D.estimate.missing.length ? '数据不足' : `把握${D.estimate.sure}`, train: D.training.length ? `优先：${D.training.slice(0, 2).map(x => esc(x.topic)).join('、')}` : '无需补弱', papers: `${e.papers.length} 道`, outline: e.outline.length ? `${e.outline.length} 个知识点` : '未录入', info: [e.problems && `${e.problems} 题`, e.hours && `${e.hours} 小时`].filter(Boolean).join('，') || '选填' };
  const choose = D.people.length && !self() ? `<select data-change="whose" data-id="${id}" data-tab="${tab}" aria-label="选择学生"><option value="">全体学生</option>${D.people.map(s => `<option value="${s}" ${s === student ? 'selected' : ''}>${esc(nm(s))}</option>`).join('')}</select>` : '';
  return head(esc(e.name) + (e.archived ? ' <span class="tag">已归档</span>' : ''), [e.category, all.scoring[e.scoring], e.date && `${ymd(e.date)} 比赛`].filter(Boolean).map(esc).join('，'), choose) +
    `<div class="sg">${Object.entries(TABS).map(([k, t]) => `<a href="${link('event', id, k, ...(student ? [student] : []))}" ${k === tab ? 'aria-current="true"' : ''}><b>${t}</b><span>${sub[k]}</span></a>`).join('')}</div>` + EVENT[tab](e, D, { name, years, unit, all, student });
};
const paste = (kind, id, hint, example) => `<section class="card"><h3>录入</h3><p class="hint">${hint}</p><form data-form="paste" data-id="${id}" data-kind="${kind}"><textarea name="text" rows="4" placeholder="${example}"></textarea><div class="acts"><button class="btn go">加入</button></div></form></section>`;
const dropBtn = (e, kind, i) => `<button class="lk" data-do="drop" data-id="${e.id}" data-kind="${kind}" data-index="${i}">删除</button>`;
const EVENT = {
  compare(e, D, { name, years }) {
    if (!D.compare.length) return nothing('资料不足，无法比较', '请先录入往届题目或考纲。', `<a class="btn" href="${link('event', e.id, 'papers')}">录入往届题目</a>`);
    const st = Object.fromEntries(D.compare.map(x => [x.topic, x.state])), worst = p => ['no', 'low', 'gap', 'ok'].find(s => p.topics.some(t => st[t] === s)), rate = e.scoring === 'points' ? '得分率' : '过题率';
    return (years.length ? `<section class="card"><div class="ch"><h3>${name}与往届题目的差距</h3><div class="key">${[['达到', '--ok'], ['有差距', '--bad'], ['难度不足或未练习', '--dot']].map(([t, c]) => `<span><i style="background:var(${c})"></i>${t}</span>`).join('')}</div></div><div class="scroll"><table><tbody>${years.map(y => { const P = e.papers.filter(p => p.year === y); return `<tr><th>${esc(y)}</th>${P.map(p => `<td class="pb ${worst(p)}"><b>${esc(p.label)} ${esc(p.title)}</b><small>${p.topics.map(esc).join('、')}，难度 ${p.difficulty}${p.passed == null ? '' : `，正赛 ${p.passed}% 通过`}</small></td>`).join('')}</tr>` }).join('')}</tbody></table></div></section>` : '') +
      `<section class="card"><h3>各知识点的差距</h3><div class="scroll"><table class="list"><thead><tr><th class="l">知识点</th><th>往届考查</th><th>赛事难度</th><th>已掌握难度</th><th>${rate}</th><th class="l">差距</th></tr></thead><tbody>${D.compare.map(x => `<tr><th>${esc(x.topic)}${x.outside ? '<small>考纲外</small>' : ''}</th><td>${x.past ? x.past + ' 次' : '仅考纲'}</td><td>${x.level}</td><td>${x.steady || '–'}</td><td>${pc(x.rate)}</td><td class="l"><span class="tag ${STATE[x.state][1]}">${STATE[x.state][0]}</span></td></tr>`).join('')}</tbody></table></div><p class="hint">${rate}按难度不低于赛事难度减 1 的题目计算，未填写难度的题目一并计入，满 60% 为“达到”。${e.scoring === 'solved' ? '满分计为过题。' : ''}</p></section>`;
  },
  award(e, D, { name, unit }) {
    const A = D.estimate, bars = Object.keys(A.bars), at = (y, a) => { const v = e.lines.filter(l => l.year === y && l.award === a).map(l => l.value); return v.length ? v.reduce((x, y) => x + y) / v.length : null };
    return (A.missing.length ? `<section class="card"><h3>数据不足，暂不提供参考</h3><p class="hint">缺少以下数据：</p><ul class="rows">${A.missing.map(m => row(esc(m))).join('')}</ul></section>` :
      `<section class="card"><div class="nums"><div><b>${Math.round(A.low)}–${Math.round(A.high)}</b><span>${name}估计${unit}数</span></div>${bars.map(a => `<div><b>${Math.round(A.bars[a])}</b><span>${esc(a)}线，各年平均</span></div>`).join('')}<div><b>${A.sure}</b><span>把握</span></div></div><div class="scroll"><table class="list"><thead><tr><th class="l">年份或赛站</th><th>估计</th><th>范围</th>${bars.map(a => `<th>${esc(a)}线</th>`).join('')}</tr></thead><tbody>${A.years.map(y => `<tr><th>${esc(y.year)}</th><td><b>${Math.round(y.value * 10) / 10}</b></td><td>${Math.round(y.low)}–${Math.round(y.high)}</td>${bars.map(a => `<td>${at(y.year, a) == null ? '–' : Math.round(at(y.year, a))}</td>`).join('')}</tr>`).join('')}</tbody></table></div><p class="hint">每道往届题目依据同知识点、难度相近题目的得分率估计；缺少此类题目时，仅依据难度相近的题目，并放宽范围。未计入考场发挥和各地名额变化，仅供参考。</p></section>`) +
      paste('lines', e.id, `分数线，每行一条：年份或赛站、地区、奖项、${unit}数，以空格或逗号分隔，也可从表格粘贴。`, e.scoring === 'points' ? '2025 本省 一等 分数' : '2025西安 全国 银牌 题数').replace('<h3>录入</h3>', '<h3>录入分数线</h3>') + (e.lines.length ? `<section class="card"><h3>已录入 ${e.lines.length} 条</h3><ul class="rows">${e.lines.map((l, i) => row(`<b>${esc(l.year)}</b><span>${esc(l.region)}</span><span>${esc(l.award)}</span><span>${l.value}</span><span class="x">${dropBtn(e, 'lines', i)}</span>`)).join('')}</ul></section>` : '');
  },
  train(e, D, { name, unit }) {
    return `<section class="card"><div class="ch"><h3>${name}的训练单</h3></div><p class="hint">${e.papers.length ? '按往届题目估计的丢分从多到少排列。训练难度从已掌握难度逐级提高到赛事难度。' : '暂无往届题目，按弱点列出。'}</p>${D.training.length ? `<ol class="rows">${D.training.map((x, i) => row(`<b>${i + 1}</b><b>${esc(x.topic)}</b><span class="hint">${x.to ? `难度 ${x.from && x.from < x.to ? x.from + '–' : ''}${x.to}` : ''}</span><span class="x hint">${x.lost == null ? `得分率 ${pc(x.rate)}` : `平均每年约丢 ${x.lost < 10 ? x.lost.toFixed(1) : Math.round(x.lost)} ${unit}`}</span>`)).join('')}</ol>` : `<p style="margin-top:8px">${e.papers.length ? '往届题目的知识点均已达到。' : '无明显弱点。'}</p>`}</section>`;
  },
  papers: e => paste('papers', e.id, '每行一道：年份或赛站、题号、题名、知识点、难度（1–10），正赛通过率选填。以空格或逗号分隔，也可从表格粘贴。多个知识点以顿号分隔。年份和题号相同时更新原有记录。仅录入索引，不包含题面和数据。', '2025 A 题名 模拟、字符串 3') +
    (e.papers.length ? `<section class="card"><h3>已录入 ${e.papers.length} 道</h3><div class="scroll"><table class="list"><thead><tr><th class="l">年份或赛站</th><th class="l">题目</th><th class="l">知识点</th><th>难度</th><th>正赛通过率</th><th></th></tr></thead><tbody>${e.papers.map((p, i) => `<tr><td class="l">${esc(p.year)}</td><th>${esc(p.label)} ${esc(p.title)}</th><td class="l">${p.topics.map(esc).join('、')}</td><td>${p.difficulty}</td><td>${p.passed == null ? '–' : p.passed + '%'}</td><td>${dropBtn(e, 'papers', i)}</td></tr>`).join('')}</tbody></table></div></section>` : ''),
  outline: e => paste('outline', e.id, '每行一个：知识点、难度（1–10）。考纲包含而往届未考查的知识点同样列入差距。', '队列 3') + (e.outline.length ? `<section class="card"><h3>已录入 ${e.outline.length} 个知识点</h3><ul class="olx">${e.outline.map((x, i) => `<li>${esc(x.topic)} <span class="hint">难度 ${x.difficulty}</span>${dropBtn(e, 'outline', i)}</li>`).join('')}</ul></section>` : ''),
  info: (e, D, { all }) => `<section class="card"><form data-form="event" data-id="${e.id}">${fields(e, all.events)}<div class="acts"><button class="btn go">保存</button></div></form></section><section class="card"><div class="acts" style="margin:0"><a class="btn" href="${link('event-new', e.id)}">复制赛事</a><button class="btn" data-do="archive" data-id="${e.id}" data-on="${e.archived ? '' : 1}">${e.archived ? '取消归档' : '归档'}</button>${all.events.find(x => x.id === e.id).groups.length || all.events.find(x => x.id === e.id).students ? '' : `<button class="btn" data-do="event-remove" data-id="${e.id}">删除</button>`}<span class="hint">归档后不再列入可选目标，资料仍然保留。</span></div></section>`,
};

// ── 成绩跟踪 ──
PAGES.students = async () => {
  const D = await api('/api/track' + scoped());
  if (!D.contests.length) return head('成绩跟踪', '') + START;
  const L = D.students.slice().sort((a, b) => (a.change ?? 9) - (b.change ?? 9));
  return head('成绩跟踪', '学生在多场比赛中的成绩变化', picker()) + (L.length ? `<section class="card"><div class="ch"><h3>每场比赛的得分率</h3>${SCALE}</div><div class="scroll"><table><thead><tr><th class="l">学生</th>${D.contests.map(c => `<th><a href="${link('contest', c.id)}">${esc(c.title)}</a><small>${begun(c.begin)}</small></th>`).join('')}<th>合计</th><th>相对全体的变化</th><th></th></tr></thead><tbody>${L.map(t => `<tr><th>${who(t.id)}</th>${D.contests.map(c => cell(t.contests.find(x => x.id === c.id)?.rate)).join('')}${cell(t.total, { weak: t.total != null && t.total < WEAK })}<td>${sg(t.change)}</td><td class="l">${TREND[t.trend]}</td></tr>`).join('')}<tr><th>全体平均</th>${D.contests.map(c => cell(c.average)).join('')}${cell(D.average)}<td></td><td></td></tr></tbody></table></div><p class="hint">变化 = 最近两场与全体平均之差 − 最初两场与全体平均之差，单位为百分点，至少参加 4 场。变化达到 10 且名次同向变化时，标为“进步”或“退步”。${route.group ? '全体平均仅计入比赛当天的成员。' : ''}</p></section>` : nothing('暂无学生', '', '<button class="btn go" data-do="join">添加学生</button>'));
};
PAGES.student = async id => {
  const g = G(), [D, aim, E, C] = await Promise.all([api('/api/student' + scoped({ id })), g?.students.includes(id) ? api('/api/goals' + query({ student: id })) : null, g ? api('/api/events') : null, g?.kind === 'teach' ? api('/api/lessons' + query()) : null]), T = D.track, now = D.members.filter(m => !m.to || m.to > R.today);
  const two = L => L.reduce((a, c) => a + c.gap, 0) / L.length, say = x => { const n = Math.round(x * 100); return n ? `比全体平均${n > 0 ? '高' : '低'} ${Math.abs(n)} 个百分点` : '与全体平均持平' };
  return head(`${esc(nm(id))} ${TREND[T.trend]}`, T.change == null ? '参加的比赛不足 4 场，暂不计算变化' : `最初两场${say(two(T.contests.slice(0, 2)))}，最近两场${say(two(T.contests.slice(-2)))}`, picker()) +
    `<section class="card"><div class="ch"><h3>${now.length ? `所在班级和分组：${now.length} 个` : '未加入班级或分组'}</h3><button class="btn" data-do="adjust" data-s="${id}">调整班级</button></div>${D.members.length ? `<ol class="tl">${D.members.slice().sort((a, b) => !!(a.to && a.to <= R.today) - !!(b.to && b.to <= R.today)).map(m => { const x = R.groups.find(x => x.id === m.group); return `<li class="${m.to && m.to <= R.today ? 'o' : ''}"><div><b>${esc(x.name)}</b> ${kind(x)} <span class="hint">${ymd(m.from)} 加入${m.to ? `，${ymd(m.to)} 离开` : ''}</span></div></li>` }).join('')}</ol>` : ''}</section>` +
    (C ? courses(C, id) : '') +
    (aim ? `<section class="card"><div class="ch"><h3>${aim.own ? '个人目标' : '目标：与班级或分组相同'}</h3>${aim.own ? `<button class="lk" data-do="goal-reset" data-s="${id}">恢复为班级或分组目标</button>` : ''}</div>${goalPicker(E, aim.chosen, id)}${goalRows(aim, id)}</section>` : '') +
    (T.contests.length ? trackCard(D) : nothing('未参加所选比赛')) +
    `<section class="card"><h3>弱点</h3>${D.weak.length ? D.weak.map(w => `<div style="margin-top:14px"><p>${topicTag(w.topic)} <b>${pc(w.rate)}</b> <span class="hint">全体 ${pc(w.everyone)}，考查 ${w.problems.length} 道${w.sure ? '' : '，题少，仅供参考'}</span>　<span class="tag o">${w.shared ? '共同弱点，建议课上讲解' : '个人弱点，建议单独训练'}</span></p><div class="scroll" style="margin-top:4px"><table class="list"><tbody>${w.problems.map(p => `<tr><th><a href="${link('contest', p.contest)}">${esc(p.label)} ${esc(p.title)}</a><small>${esc(D.contests.find(c => c.id === p.contest)?.title)}</small></th><td>${pc(p.rate)}</td><td class="l wr" style="width:58%">${p.review ? `<a href="${link('contest', p.contest, 'code', p.label, id)}">查看讲评</a> ${p.review.cause ? `<span class="tag w">${esc(p.review.cause)}</span> ` : ''}${esc(p.review.summary)}` : `<a href="${link('contest', p.contest, 'code', p.label, id)}">查看代码</a>`}</td></tr>`).join('')}</tbody></table></div></div>`).join('') : '<p class="hint">暂无得分率低于 40% 且至少考查 2 道题的知识点。</p>'}</section>`;
};
const goalRows = (aim, id) => `${aim.goals.map(f => `<div style="margin-top:16px"><div class="ch"><b>${esc(f.name)}${f.gap == null ? '' : f.gap > 0 ? `：估计 ${Math.round(f.estimate.value)}，距${esc(f.want)}线 ${Math.ceil(f.gap)}` : `：估计 ${Math.round(f.estimate.value)}，预计达到${esc(f.want)}线`}</b>${Object.keys(f.estimate.bars).length ? `<label class="hint">奖项 <select data-change="award" data-s="${id}" data-id="${f.event}">${Object.keys(f.estimate.bars).map(a => `<option ${a === f.want ? 'selected' : ''}>${esc(a)}</option>`).join('')}</select></label>` : ''}</div>${f.estimate.missing.length ? `<p class="hint">无法估计：${f.estimate.missing.map(esc).join('；')}。</p>` : `<div class="one"><div class="ax">${scale(f.estimate)}</div>${bar(f)}</div>`}${f.training.length ? `<p style="margin-top:6px">优先训练：${f.training.map(x => esc(x.topic)).join('、')}　<a href="${link('event', f.event, 'train', id)}">查看训练单</a></p>` : ''}</div>`).join('')}`;
function trackCard(D) {
  const T = D.track;
  return `<section class="card"><div class="ch"><h3>每场比赛的得分率</h3><div class="key"><span><i class="a"></i>${esc(nm(D.id))}</span><span><i class="b"></i>全体平均</span></div></div><div class="plot" id="plot"></div><div class="scroll"><table class="list"><thead><tr><th class="l">比赛</th><th>得分率</th><th>全体平均</th><th>与平均之差</th><th>名次</th></tr></thead><tbody>${D.contests.slice().reverse().map(c => { const t = T.contests.find(x => x.id === c.id); return `<tr><th><a href="${link('contest', c.id)}">${esc(c.title)}</a><small>${begun(c.begin)}${t && !D.scores[c.id].inside ? '，当时不在本班级或分组' : ''}</small></th>${t ? `<td>${pc(t.rate)}</td><td>${pc(t.average)}</td><td>${sg(t.gap)}</td><td>${t.rank} / ${t.count}</td>` : '<td colspan="4" class="hint">未参加</td>'}</tr>` }).join('')}</tbody></table></div></section>`;
}
function courses(C, id) {
  const s = C.students.find(s => s.id === id), L = s ? C.lessons.filter(x => s.each[x.id] != null) : [], ok = L.filter(x => s.each[x.id] >= MASTER - 1e-9).length;
  return (L.length ? `<section class="card"><h3>${L.length} 节课有成绩，已掌握 ${ok} 节</h3><div class="crs">${L.map(x => `<a href="${lh(x, 'check')}"><span>第 ${x.no} 节</span><b>${esc(x.topic)}</b><span class="${s.each[x.id] < MASTER - 1e-9 ? 'down' : ''}">${pc(s.each[x.id])}${s.each[x.id] < MASTER - 1e-9 ? '，未掌握' : ''}</span></a>`).join('')}</div></section>` : '') +
    (s?.lacking.length ? `<section class="card"><h3>待补课：${s.lacking.length} 节</h3><p class="hint">加入前已讲授，得分率未达到 ${C.makeup.line}%。</p><ul class="rows">${s.lacking.map(x => row(`<a href="${lh(x, 'prep')}"><b>${esc(x.topic)}</b></a><span class="hint">${ymd(x.day)} 讲授</span><span class="x hint">${x.rate == null ? '暂无成绩' : pc(x.rate)}</span>`)).join('')}</ul></section>` : '');
}
function plot(D) {
  const b = $('plot'); if (!b) return;
  const l = D.contests, W = b.clientWidth, H = 230, x = i => l.length < 2 ? W / 2 : 62 + (W - 102) * i / (l.length - 1), y = r => 26 + (H - 58) * (1 - r), every = Math.ceil(l.length * 74 / W);
  const me = l.map(c => D.track.contests.find(t => t.id === c.id)?.rate ?? null), path = a => { let o = '', on = 0; a.forEach((r, i) => { if (r == null) on = 0; else { o += (on ? 'L' : 'M') + x(i) + ' ' + y(r); on = 1 } }); return o };
  b.innerHTML = `<svg role="img" aria-label="得分率的变化，数字见下表">${[0, .5, 1].map(r => `<path d="M46 ${y(r)}H${W - 16}" stroke="var(--line)"/><text x="38" y="${y(r) + 4}" text-anchor="end">${pc(r)}</text>`).join('')}<path id="cur" stroke="var(--t2)"/><path d="${path(D.averages)}" fill="none" stroke="var(--t2)" stroke-width="2" stroke-dasharray="5 4"/><path d="${path(me)}" fill="none" stroke="var(--blue)" stroke-width="2.5" stroke-linejoin="round"/>${me.map((r, i) => r == null ? '' : `<circle cx="${x(i)}" cy="${y(r)}" r="5" fill="var(--blue)" stroke="var(--card)" stroke-width="2"/>`).join('')}${l.map((c, i) => i % every ? '' : `<text x="${x(i)}" y="${H - 8}" text-anchor="middle">${begun(c.begin)}</text>`).join('')}</svg><div class="tip" hidden></div>`;
  const t = b.querySelector('.tip'), near = e => { const q = e.clientX - b.getBoundingClientRect().left; return l.reduce((m, _, i) => Math.abs(x(i) - q) < Math.abs(x(m) - q) ? i : m, 0) };
  b.onpointermove = e => { const i = near(e); $('cur').setAttribute('d', `M${x(i)} 20V${H - 30}`); t.hidden = false; t.innerHTML = `${esc(l[i].title)}<br>${me[i] == null ? '未参加' : `${esc(nm(D.id))} ${pc(me[i])}`}<br>全体平均 ${pc(D.averages[i])}`; t.style.left = (x(i) + 14 + t.offsetWidth > W ? x(i) - 14 - t.offsetWidth : x(i) + 14) + 'px'; t.style.top = '24px' };
  b.onpointerleave = () => { t.hidden = true; $('cur').removeAttribute('d') };
}

// ── 弱点分析 ──
PAGES.weak = async name => {
  if (name) return topicPage(name);
  const D = await api('/api/weak' + scoped()), W = D.topics.filter(t => t.weak), groups = [...new Set(D.topics.map(t => t.group))];
  if (!D.contests.length) return head('弱点分析', '') + START;
  return head('弱点分析', W.length ? `全体得分率最低：${W.slice(0, 3).map(w => esc(w.topic)).join('、')}` : '全体无得分率低于 40% 的知识点', picker()) + waiting(D.pending) + (D.topics.length ? `<section class="card"><div class="ch"><h3>各知识点的得分率</h3>${SCALE}</div><div class="scroll"><table><thead><tr><th class="l">知识点</th>${D.contests.map(c => `<th>${esc(c.title)}<small>${begun(c.begin)}</small></th>`).join('')}<th>合计</th><th>低于 40% 的学生</th></tr></thead><tbody>${groups.map(g => `<tr><th colspan="2"><small style="margin:0">${esc(g)}</small></th></tr>` + D.topics.filter(t => t.group === g).map(t => `<tr><th><a href="${link('weak', t.topic)}">${esc(t.topic)}</a><small>${t.count} 道</small></th>${t.cells.map(r => cell(r)).join('')}${cell(t.rate, { weak: t.weak })}<td>${t.low || '–'}</td></tr>`).join('')).join('')}</tbody></table></div><p class="hint">弱点指得分率低于 40% 且至少考查 2 道题的知识点。点击知识点，可查看丢分的题目和学生。</p></section>` : nothing('暂无已确认知识点的题目', '确认知识点后可分析弱点。'));
};
async function topicPage(name) {
  const D = await api('/api/topic' + scoped({ name })), d = D.detail;
  return head(`${esc(name)} ${D.weak ? '<span class="tag w">弱点</span>' : ''}`, `${esc(D.group)}，考查 ${D.problems.length} 道${D.sure ? '' : '，题少，仅供参考'}`, picker()) + waiting(D.pending) +
    `<section class="card"><div class="nums"><div><b>${pc(D.rate)}</b><span>全体得分率</span></div><div><b>${D.students.filter(s => s.rate < WEAK).length} / ${D.students.length}</b><span>名学生低于 40%</span></div>${d ? `<div><b>${d.reviewed}</b><span>份代码已讲评</span></div>` : ''}</div>${d ? `<div class="loss" role="img" aria-label="丢分去向">${Object.values(d.lost).map((v, i) => v ? `<i style="flex:${v};background:var(--l${i + 1})"></i>` : '').join('')}</div><div class="key"><span>丢分构成</span>${Object.entries(d.lost).map(([k, v], i) => v ? `<span><i style="background:var(--l${i + 1})"></i>${k} ${pc(v)}</span>` : '').join('')}</div>${Object.keys(d.causes).length ? `<p style="margin-top:10px">错误原因：${Object.entries(d.causes).map(([k, n]) => `<span class="tag w">${esc(k)}</span> ${n} 份`).join('　')}</p>` : ''}` : ''}</section>
    <section class="card"><div class="ch"><h3>各学生在各题的得分率</h3>${SCALE}</div><div class="scroll"><table><thead><tr><th class="l">学生</th>${D.problems.map(p => `<th><a href="${link('contest', p.contest)}">${esc(p.label)} ${esc(p.title)}</a><small>${esc(D.titles[p.contest])}${p.difficulty ? `，难度 ${p.difficulty}` : ''}</small></th>`).join('')}<th>合计</th></tr></thead><tbody>${D.students.map(s => `<tr><th>${who(s.id)}</th>${s.cells.map(v => v === false ? '<td>–</td>' : v === null ? '<td class="hint">未提交</td>' : cell(v)).join('')}${cell(s.rate, { weak: s.rate < WEAK })}</tr>`).join('')}</tbody></table></div>${route.group ? '<p class="hint">全体得分率仅计入比赛当天的成员；之后加入的学生在表中显示本人的全部成绩。</p>' : ''}</section>`;
}

// ── 比赛 ──
PAGES.contests = async () => contests.length ? PAGES.contest(contests.at(-1).id) : head('比赛', '') + START;
PAGES.contest = async (id, tab = 'scores', label = '', student = '') => {
  const g = G(), D = await api('/api/contest' + query({ id }));
  if (D.locked && tab !== 'scores') return head(esc(D.title), '进行中') + lockedCard(D);
  const n = D.problems.filter(p => !p.ok).length, flow = g && g.kind !== 'teach' && D.students.length;
  const r = flow ? (await api('/api/round' + query({ id }))).round : null, W = r?.last && ['fix', 'retest'].includes(tab) ? await api('/api/works') : null;
  if (!['scores', 'topics', 'code'].includes(tab) && !r) tab = 'scores';
  const sub = `${begun(D.begin)}，${D.students.length} 人参加，${D.problems.length} 道题${D.mismatches ? `，与榜单核对有 ${D.mismatches} 格不一致` : ''}`;
  const tabs = r ? stepBar(r, g, tab === 'topics' ? 1 : TAB.indexOf(tab)) : `<div class="sg">${[['scores', '得分', `${D.students.length} 人`], ['topics', '知识点', n ? `${n} 道待确认` : '已全部确认'], ['code', '代码和讲评', D.code ? '' : '无代码']].map(([k, t, s]) => `<a href="${link('contest', id, k)}" ${k === tab ? 'aria-current="true"' : ''}><b>${t}</b><span>${s}</span></a>`).join('')}</div>`;
  const title = head(r && g.kind === 'prep' ? `第 ${r.no} 轮　${esc(D.title)}` : esc(D.title), sub) + tabs;
  const more = r && ['scores', 'topics'].includes(tab) ? `<p><a href="${link('contest', id, tab === 'topics' ? 'scores' : 'topics')}">${tab === 'topics' ? '查看得分' : n ? `${n} 道题的知识点待确认` : '查看各题的知识点'}</a></p>` : '';
  return title + (tab === 'topics' ? topicForm(id, D) : tab === 'code' ? codePage(id, D, r, label, student) : tab === 'scores' ? scoreTable(id, D) : ROUND[tab](r, g, W)) + more;
};
const clock = t => { const d = new Date(t * 1000), z = n => String(n).padStart(2, '0'), day = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5); return `${day ? `${d.getFullYear() === new Date().getFullYear() ? '' : d.getFullYear() + '/'}${d.getMonth() + 1}/${d.getDate()} ` : '今天 '}${z(d.getHours())}:${z(d.getMinutes())}` };
const lockedCard = D => `<section class="card lockd">${ic('lock')}<div><h3>比赛结束后可查看讲评</h3><p class="hint">${esc(D.title)} ${clock(D.end)} 结束。结束前不提供代码讲评和知识点，本场比赛暂不计入弱点。结束后请重新取得本场比赛。</p></div></section>`;
const topicForm = (id, D) => `<section class="card"><div class="ch"><h3>各题的知识点</h3>${D.problems.some(p => !p.ok && p.topics.length) ? `<button class="btn go" data-do="confirm" data-id="${esc(id)}">全部确认</button>` : ''}</div><p class="hint">确认后计入弱点。多个知识点以顿号分隔；难度为 1–10，选填。</p><datalist id="topics">${D.names.map(t => `<option>${esc(t)}</option>`).join('')}</datalist>${D.problems.map(p => `<form class="tp" data-form="topics" data-id="${esc(id)}" data-label="${esc(p.label)}"><b>${esc(p.label)} ${esc(p.title)}</b><input type="text" name="topics" list="topics" required value="${esc(p.topics.join('、'))}" aria-label="${esc(p.label)} 的知识点" placeholder="例如 最短路"><input type="number" name="difficulty" min="1" max="10" value="${p.difficulty ?? ''}" aria-label="${esc(p.label)} 的难度" placeholder="难度"><button class="btn">${p.ok ? '保存' : '确认'}</button><span class="hint">${p.ok ? '<span class="tag up">已计入</span>' : ''} ${esc(p.source)}</span></form>`).join('')}</section>`;
const scoreTable = (id, D) => (D.students.length ? `<section class="card"><div class="ch"><h3>各题得分率</h3>${SCALE}</div><div class="scroll"><table><thead><tr><th>名次</th><th class="l">学生</th>${D.problems.map(p => `<th>${esc(p.label)}<small>${esc(p.title)}</small></th>`).join('')}<th>合计</th></tr></thead><tbody>${D.students.map(s => `<tr><td>${s.rank}</td><th>${who(s.id)}</th>${s.cells.map(v => v === null ? '<td class="hint">未提交</td>' : v === false ? '<td class="hint">未评测</td>' : cell(v)).join('')}<td><b>${pc(s.rate)}</b></td></tr>`).join('')}<tr><td></td><th>全体平均</th>${D.problems.map(p => cell(p.average)).join('')}<td>${pc(D.average)}</td></tr></tbody></table></div></section>` : nothing(`比赛当天${esc(G()?.name)}无成员参加`, '班级统计仅计入比赛当天的成员。学生的全部成绩可在学生页查看。'));
function codePage(id, D, r, label, student) {
  const todo = r ? r.hard.filter(p => !p.reviewed || r.marked.includes(p.label)).map(p => `<div class="next"><div><h3>${esc(p.label)} ${esc(p.title)} ${p.reviewed ? '已标为已讲评' : '待讲评'}</h3><p>全体平均 ${Math.round(p.average * 100)} 分。${p.reviewed ? '' : '可使用下方的代码讲评，或自行讲评后标为已讲评。'}</p></div><button class="btn" data-do="reviewed" data-id="${esc(id)}" data-label="${esc(p.label)}" data-on="${p.reviewed ? '' : 1}">${p.reviewed ? '取消标记' : '标为已讲评'}</button></div>`).join('') : '';
  const safe = s => s.replace(/[^\p{L}\p{N}_]/gu, '_');
  return todo + (D.code ? `<iframe class="rv" title="代码讲评" allow="clipboard-write" src="/review/${encodeURIComponent(id)}/#${[safe(label), student].map(encodeURIComponent).join(',')}"></iframe>` : nothing('该比赛无代码', '仅用 connect 取得的比赛包含代码。从算衡取得时，令牌需要具有读取代码的权限。'));
}
const people = list => list.map(who).join('、');
const ROUND = {
  train: (r, g) => !r.previous ? nothing('首场比赛，此前未布置训练', '首场比赛用于摸底，之后据此安排每名学生的训练内容。') : !r.trained.length ? nothing(`${esc(r.previous.title)}之后未布置训练`, '在该场比赛的「补弱」中布置后，此处显示记录。') :
    `<section class="card"><h3>赛前训练</h3><p class="hint">列出${esc(r.previous.title)}之后布置的训练，以及本场比赛中相应知识点的得分率。练习的完成情况请在 OJ 上查看。</p><div class="scroll"><table class="list"><thead><tr><th class="l">知识点</th><th class="l">学生和本场得分率</th></tr></thead><tbody>${r.trained.map(f => `<tr><th>${esc(f.topic)}</th><td class="l wr">${f.after == null ? `${people(f.students)}　<span class="hint">本场未考查</span>` : f.students.map(s => `${who(s)} ${f.each[s] == null ? '未参加' : pc(f.each[s])}`).join('，')}</td></tr>`).join('')}</tbody></table></div></section>`,
  fix(r, g, W) {
    if (W && canPick(W) && r.fixes.some(f => !f.assigned)) return kit(`${g.id}/${r.contest.id}/fix`, k => { k.W = W; const L = r.fixes.filter(f => !f.assigned); ensure(k, L.map(f => ({ topic: f.topic, min: f.from, max: f.to, count: 3 }))); return ROUND.fixes(r, g, W, k, f => L.indexOf(f)) });
    return ROUND.fixes(r, g, W);
  },
  fixes(r, g, W, k, at) {
    const half = f => f.students.length >= g.students.length / 2, left = r.fixes.filter(f => !f.assigned);
    const say = f => `${f.topic} 3 道${f.to ? '，' + level(f.from, f.to) : ''}`;
    const item = f => row(`<div style="flex:1 1 300px"><p><b>${esc(f.topic)}</b> <span class="hint">${level(f.from, f.to)}，${f.students.length} 人</span></p><p style="margin-top:4px">${people(f.students)}</p>${f.examples.length ? `<p class="hint" style="margin-top:4px">往届题目：${f.examples.map(x => `${esc(x.event)} ${esc(x.year)} ${esc(x.label)} ${esc(x.title)}（难度 ${x.difficulty}）`).join('，')}</p>` : ''}${k && !f.assigned ? shown(k, at(f), W) : ''}</div>${f.assigned ? `<span class="up">${ic('ok')} ${md(f.day)} 已布置</span><button class="lk" data-do="assign" data-id="${esc(r.contest.id)}" data-topic="${esc(f.topic)}" data-undo="1">取消</button>` : `${k ? kitButtons(k, W, at(f)) : `<button class="btn" data-do="copy" data-text="${esc(say(f))}">复制选题条件</button>`}<button class="btn ${k ? '' : 'go'}" data-do="assign" data-id="${esc(r.contest.id)}" data-topic="${esc(f.topic)}">标为已布置</button>${k && k.flow && k.at === at(f) ? `<div style="flex:1 0 100%">${flow(k)}</div>` : ''}`}`);
    const block = (t, p, L) => L.length ? `<section class="card"><h3>${t}</h3><p class="hint">${p}</p><ul class="rows">${L.map(item).join('')}</ul></section>` : '';
    return (r.unconfirmed ? `<div class="next"><div><h3>${r.unconfirmed} 道题的知识点待确认</h3><p>确认后分组结果更准确。</p></div><a class="btn" href="${link('contest', r.contest.id, 'topics')}">确认知识点</a></div>` : '') +
      (k ? `<section class="card">${where(k, W)}</section>` : '') +
      (left.length > 1 ? `<div class="next"><div><h3>${left.length} 组练习待布置</h3><p>在 OJ 上布置后请标为已布置，下一场比赛将检查这些知识点的再测结果。</p></div><button class="btn" data-do="assign" data-id="${esc(r.contest.id)}">全部标为已布置</button></div>` : '') +
      (r.fixes.length ? block('课上集中补弱', '至少一半学生需要。', r.fixes.filter(half)) + block('分组补弱', '少数学生需要，单独训练。', r.fixes.filter(f => !half(f))) : nothing(r.last ? '无需补弱' : '该场比赛之后未布置练习', r.last ? '所有学生均无得分率低于 40% 且至少考查 2 道题的知识点。' : '')) +
      (r.last ? `<p class="hint">每名学生选取优先级最高的两个知识点：${g.kind === 'prep' ? '有往届题目时按估计丢分排序，无往届题目时按弱点排序' : '得分率低于 40% 且至少考查 2 道题'}。</p>${W && !k && left.length ? nudge(W) : ''}` : '');
  },
  retest(r, g, W) {
    if (r.last) {
      const A = r.fixes.filter(f => f.assigned), make = A.length && canPick(W) && W.can.contest;
      if (make) return maker(`${g.id}/${r.contest.id}/retest`, W, { head: `下一场比赛：再测已补弱的知识点`, hint: '请包含以下知识点，用于检查补弱结果。', extra: '补弱学生', title: g.kind === 'prep' ? `第 ${r.no + 1} 轮模拟考` : `第 ${r.no + 1} 场训练赛`, start: `${r.next_day > R.today ? r.next_day : R.today}T14:00`, hours: 3, groups: A.map(f => ({ topic: f.topic, min: f.from, max: f.to, count: 1, note: people(f.students) })) }) + `<section class="card"><div class="set"><label>比赛间隔 <input type="number" min="1" max="90" value="${r.every}" data-change="every" style="width:72px;min-height:36px;padding:0 8px"> 天</label></div></section>`;
      return `<section class="card"><div class="ch"><h3>下一场比赛：${md(r.next_day)}</h3><div class="set"><label>比赛间隔 <input type="number" min="1" max="90" value="${r.every}" data-change="every" style="width:72px;min-height:36px;padding:0 8px"> 天</label></div></div>${A.length ? `<p class="hint">请包含以下知识点，用于检查补弱结果。</p><ul class="rows">${A.map(f => row(`<b>${esc(f.topic)}</b><span class="hint">${level(f.from, f.to)}</span><span class="x hint">${f.students.length} 人已补弱</span>`)).join('')}</ul><div class="acts"><button class="btn" data-do="copy" data-text="${esc(A.map(f => `${f.topic}${f.to ? '，' + level(f.from, f.to) : ''}`).join('\n'))}">复制选题条件</button></div>` : `<p class="hint">未布置补弱练习。<a href="${link('contest', r.contest.id, 'fix')}">布置练习</a></p>`}<p class="hint" style="margin-top:8px">请在 OJ 上创建比赛。比赛结束后用 connect 取得成绩，此处自动显示结果。</p>${A.length ? nudge(W) : ''}</section>`;
    }
    const on = r.retest.filter(f => f.after != null), none = r.retest.filter(f => f.after == null), p = v => 4 + v * 92 + '%';
    if (!r.retest.length) return nothing('该场比赛之后未布置练习，无可比较的结果');
    return `<section class="card"><div class="ch"><h3>${on.length ? `已补弱 ${r.retest.length} 个知识点，${esc(r.next.title)}考查 ${on.length} 个，${on.filter(f => f.after >= .6).length} 个达到` : `${esc(r.next.title)}未考查已补弱的知识点`}</h3>${on.length ? '<div class="key"><span><i class="o"></i>补弱前</span><span><i class="f"></i>再测</span><span><i class="d"></i>达到线 60%</span></div>' : ''}</div>${on.length ? `<div class="scroll"><table class="list"><thead><tr><th class="l">知识点</th><th>得分率</th><th>补弱前</th><th>再测</th><th class="l">结果</th></tr></thead><tbody>${on.map(f => `<tr><th>${esc(f.topic)}<small>${f.students.length} 人</small></th><td style="width:40%"><div class="db"><span class="g" style="left:${p(.6)}"></span>${f.before == null ? '' : `<span class="w" style="left:${p(Math.min(f.after, f.before))};width:${Math.abs(f.after - f.before) * 92}%"></span><span class="a" style="left:${p(f.before)}"></span>`}<span class="b" style="left:${p(f.after)}"></span></div></td><td>${f.before == null ? '未练习' : pc(f.before)}</td><td><b>${pc(f.after)}</b></td><td class="l">${f.after >= .6 ? '<span class="tag up">达到</span>' : f.before != null && f.after > f.before + .05 ? '<span class="tag w">有进步，继续补弱</span>' : '<span class="tag down">未达到</span>'}</td></tr>`).join('')}</tbody></table></div>` : ''}${none.length ? `<p class="hint" style="margin-top:8px">未考查：${none.map(f => esc(f.topic)).join('、')}。请在下次组卷时包含，以检查补弱结果。</p>` : ''}<p class="hint" style="margin-top:8px">仅计入已补弱该知识点的学生。各场题目难度不同，结果仅供参考。</p></section>`;
  },
};

// ── 外框 ──
const MENU = [['home', 'home', '首页'], ['contests', 'cup', '比赛'], ['problems', 'code', '题目'], ['students', 'up', '成绩跟踪'], ['weak', 'aim', '弱点分析'], ['events', 'flag', '目标赛事'], ['class', 'people', '学生与班级'], ['setup', 'gear', '设置']], UNDER = { 'lesson-new': 'lesson', contest: 'contests', student: 'students', event: 'events', 'event-new': 'events', 'class-new': 'class' };
function nav() {
  if (R.me.mode !== 'teacher') return ME.nav();
  document.body.classList.remove('first');
  const on = UNDER[route.page] || route.page;
  $('nav').innerHTML = `<b>算迹 AlgoTrace</b><select id="gsel" data-change="group" aria-label="选择班级或分组"><option value="">全部</option>${R.groups.map(g => `<option value="${g.id}" ${g.id === route.group ? 'selected' : ''}>${esc(g.name)}</option>`).join('')}</select><div class="gl" role="group" aria-label="选择班级或分组"><button data-group="" aria-pressed="${!route.group}"><span>全部</span><small>${R.students.length} 人</small></button>${R.groups.map(g => `<button data-group="${g.id}" aria-pressed="${g.id === route.group}" title="${esc(g.name)}"><span>${esc(g.name)}</span><small>${KIND[g.kind]}</small></button>`).join('')}</div>${(G()?.kind === 'teach' ? [MENU[0], ['lesson', 'book', '课程'], ...MENU.slice(1)] : MENU).map(([p, i, t]) => `<a href="${link(p)}" ${p === on ? 'aria-current="true"' : ''}>${ic(i)}${p === 'contests' && G()?.kind === 'prep' ? '训练轮次' : t}</a>`).join('')}<i></i><label><input type="checkbox" data-change="names" ${showNames ? 'checked' : ''}>显示姓名</label>`;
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
  async paste(v, d, form) { const r = await api('/api/event/paste', { id: d.id, kind: d.kind, text: v.text }); await say([r.added && `加入 ${r.added} 条`, r.updated && `更新 ${r.updated} 条`, r.bad.length && `${r.bad.length} 条未录入，已保留在输入框中：${r.bad.slice(0, 3).map(b => `${b[0]}（${b[1]}）`).join('；')}`].filter(Boolean).join('；') || '未填写内容'); const t = $('out').querySelector('textarea'); if (t) t.value = r.bad.map(b => b[0]).join('\n') },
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
