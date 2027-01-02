// 个人使用：选择使用方式、登录、取得自己的比赛、个人首页和各页。
import { useRef, useState } from 'react'
import { Locked, Topics } from './contests.tsx'
import { GoalCard } from './events.tsx'
import { A, Acts, Btn, Card, Cell, type Five, Form, Head, Hero, Hint, Icon, Lk, Nothing, Picker, Tabs, type Task, Todo, Top, Trend, useWidth, Waiting } from './parts.tsx'
import { Review } from './review.tsx'
import { Again } from './setup.tsx'
import { Version } from './update.tsx'
import { Remember, Secrets } from './vault.tsx'
import { change4, Track } from './students.tsx'
import { api, at, begun, change, clock, type Data, days, draw, go, level, link, md, move, pc, query, s, scoped, two } from './state.ts'

/** 登录的站点、正在选的比赛。 */
const blank = () => ({ base: '', url: '', username: '', list: null as Data, keyword: '', picked: new Set<number>(), urls: '', other: false, plain: false, remember: null as boolean | null, running: false })
let me = blank()
const isoDay = (t: unknown) => { const d = new Date(String(t).replace(/([+-]\d\d)(\d\d)$/, '$1:$2')); return isNaN(+d) ? '' : `${d.getFullYear() === new Date().getFullYear() ? '' : d.getFullYear() + '/'}${d.getMonth() + 1}/${d.getDate()}` }
const Empty = () => <Nothing t="暂无比赛" p="请登录个人 OJ 账号，选择已参加的比赛。"><A className="btn go" to={link(me.base ? 'pick' : 'login')}>取得比赛</A></Nothing>
const setMode = async (mode: string) => { await api('/api/me/mode', { mode }); move(at('', mode === 'me' ? 'login' : 'home')) }

/** 教学使用的设置页里，说明现在的使用方式。 */
export const Whose = () => { const used = s.R.contests.length || s.R.groups.length; return <Card><h3>使用方式</h3><Hint>当前为教学使用。{used ? '学生个人使用时，请指定另一个文件夹：python -m algotrace web <文件夹>' : '个人使用仅显示本人的成绩、代码、弱点和目标。'}</Hint>{!used && <Acts><Btn on={() => setMode('me')}>改为个人使用</Btn></Acts>}</Card> }
export const start = () => <><Head t="开始使用" n="请选择使用方式。取得比赛前，可以在「设置」中更改" /><div className="two who"><Card><h3>个人使用</h3><p>使用个人 OJ 账号，仅查看本人的成绩、代码、弱点和目标。</p><Acts><Btn go on={() => setMode('me')}>选择个人使用</Btn></Acts></Card><Card><h3>教学使用</h3><p>管理班级和备赛组，讲评学生代码，发布题目和比赛。</p><Acts><Btn on={() => setMode('teacher')}>选择教学使用</Btn></Acts></Card></div></>

// ── 登录和取得比赛 ──
export const login = () => signIn()
async function signIn(why = '') {
  const V = await api('/api/vault'), saved = (base: string) => V.list.some((x: Data) => x.kind === 'oj' && x.slot === base)
  const { accounts } = s.R.me, a = me.other ? {} : accounts.find((a: Data) => a.base === me.base) || accounts.at(-1) || {}
  return <><Head t="连接 OJ 账号" n="目前支持 HOJ" />{why && <p className="warnb" role="alert">{why}</p>}<Card><Form key={String(me.plain)} on={async v => {
    me.url = v.url!.trim(); me.username = v.username!; me.remember = !!v.remember
    const r = await api('/api/me/login', v)
    if (r.plain) { me.plain = true; return draw(true) }
    Object.assign(me, { base: r.base, plain: false, remember: null, list: null, other: false }); me.picked.clear(); go('pick')
  }}><div className="fm"><label>OJ 网址<input type="text" name="url" required defaultValue={me.url || a.base || ''} placeholder="https://oj.example.com" /></label><label>用户名<input type="text" name="username" required autoComplete="off" defaultValue={me.username || a.username || ''} /></label><label>密码<input type="password" name="password" required autoComplete="off" /></label></div>
    {me.plain && <><p className="warnb" role="alert">该网址未使用 https，密码将以明文传输。如需继续，请重新输入密码并登录。</p><input type="hidden" name="plain" value="1" /></>}<Remember what="密码" on={me.remember ?? saved(me.url || a.base)} vault={V} /><Hint>密码仅在本机用于登录，不发送给第三方。未勾选时不保存，关闭算迹后需要重新登录。</Hint><Acts><button className="btn go">登录</button></Acts></Form></Card></>
}
async function look(page: number) {
  const L = me.list = await api('/api/me/contests?' + new URLSearchParams({ base: me.base, page: String(page), keyword: me.keyword }))
  // 交过、还没取得的先勾上；取得时没结束、现在结束了的也要再取
  L.contests.forEach((c: Data) => { if (c.joined && !c.have || c.wait && c.status === 1) me.picked.add(c.id) })
}
const state = (c: Data) => c.have ? c.wait ? '取得时比赛未结束' : '已取得' : c.joined ? '已提交' : c.status === -1 ? '未开始' : c.status === 0 ? '进行中' : ''
export async function pick() {
  const [H, J] = await Promise.all([api('/api/me/home'), api('/api/me/job')])
  if (J.running) return <><Head t="正在取得比赛" n={`${J.done} / ${J.total} 场`} /><Card><div className="pg"><i style={{ width: J.done / J.total * 100 + '%' }} /></div><Hint>{J.say || '正在连接'}</Hint><Again page="pick" /></Card></>
  if (me.running) {
    me.running = false; me.picked.clear(); me.list = null
    if (!J.errors.length) { me.urls = ''; setTimeout(() => go('home')); return <Head t="已取得比赛" /> }
  }
  me.base ||= H.signed[0] || ''
  if (!H.signed.includes(me.base)) return signIn()
  try { if (!me.list) await look(1) } catch (e) {
    // 保存的密码不能用了，改为重新输入
    if ((await api('/api/me/home')).signed.includes(me.base)) throw e
    return signIn((e as Error).message)
  }
  return <><Head t="选择比赛" n="标为“已提交”的比赛已自动勾选。站点不列出团队比赛，请在下方粘贴网址" />{J.errors.length > 0 && <div className="warnb" role="alert">{J.errors.map((e: string, i: number) => <p key={i}>{e}</p>)}</div>}<Choice /></>
}
function Choice() {
  const L = me.list, [, redraw] = useState(0), n = me.picked.size, page = (by: number) => async () => { await look(L.page + by); await draw(true) }
  const turn = (id: number) => { if (!me.picked.delete(id)) me.picked.add(id); redraw(x => x + 1) }
  return <><Card><Form className="q" on={async v => { me.keyword = v.keyword!.trim(); await look(1); await draw(true) }}><input type="text" name="keyword" className="find" defaultValue={me.keyword} placeholder="搜索比赛" aria-label="搜索比赛" /><button className="btn">搜索</button></Form>
    {L.contests.length ? <ul className="rows">{L.contests.map((c: Data) => <li key={c.id}><label className="q"><input type="checkbox" checked={me.picked.has(c.id)} disabled={c.status === -1} onChange={() => turn(c.id)} /><b>{c.title}</b></label><span className="hint">{isoDay(c.begin)}</span><span className="x hint">{state(c)}</span></li>)}</ul> : <Hint>未找到符合条件的比赛。</Hint>}
    {(L.page > 1 || L.more) && <Acts>{L.page > 1 && <Btn on={page(-1)}>上一页</Btn>}{L.more && <Btn on={page(1)}>下一页</Btn>}<span className="hint">第 {L.page} 页，共 {L.total} 场</span></Acts>}</Card>
    <Card><Form on={async v => { me.urls = v.urls!; await api('/api/me/fetch', { base: me.base, ids: [...me.picked], urls: v.urls }); me.running = true; await draw() }}><label><b>粘贴比赛网址</b><textarea name="urls" rows={2} placeholder={`${me.base}/contest/1001`} aria-label="比赛网址，每行一个" defaultValue={me.urls} /></label><Hint>仅取得本人的提交和代码。榜单仅用于计算全体平均和名次，不保存他人的姓名和成绩。</Hint><Acts><button className="btn go">取得{n > 0 && ` ${n} 场`}</button></Acts></Form></Card></>
}

// ── 首页 ──
const done = (contest: string, what: string, on: boolean) => change('/api/me/done', { contest, what, on })
const tasks = (p: Data): Task[] => [
  ...p.look.map((x: Data) => ({ done: x.done, title: `查看 ${x.label} ${x.title} 的讲评`, note: `得分率 ${pc(x.rate)}，全体平均 ${pc(x.average)}`, to: link('contest', p.id, 'code', x.label), act: '查看讲评' })),
  ...p.train.map((x: Data) => ({ done: x.done, title: `训练${x.topic}`, note: [x.rate == null ? '未考查' : `得分率 ${pc(x.rate)}`, level(x.from, x.to)].filter(Boolean).join('，'), to: link('weak', x.topic), act: '查看丢分题目' })),
]
/** 看讲评、补弱、等下一场。 */
function five(p: Data): Five {
  const next = p.look.find((x: Data) => !x.done), now = next ? 2 : p.train.some((x: Data) => !x.done) ? 3 : 4, seen = p.look.filter((x: Data) => x.done).length
  return { title: `第 ${p.no} 轮`, names: ['训练', '比赛', '讲评', '补弱', '再测'], now, done: j => j < now, to: [link('students'), link('contest', p.id), link('contest', p.id, 'code', ...(next ? [next.label] : [])), link('weak'), link('pick')],
    notes: [p.no < 2 ? '首场摸底' : p.trained.length ? `${p.trained.length} 个知识点` : '无记录', p.title, p.look.length ? `已查看 ${seen} / ${p.look.length}` : '无待看讲评', p.train.length ? `${p.train.length} 个知识点` : '无需补弱', '下一场比赛'] }
}
const Running = ({ list }: { list: Data[] }) => list.map((x, i) => { const on = x.end * 1000 > Date.now(); return <Card key={i} className="lockd"><Icon n="lock" size={24} /><div><h3>{x.title} {on ? `正在进行，${clock(x.end)} 结束` : '取得时比赛未结束'}</h3><Hint>{on ? '结束后重新取得比赛，即可查看讲评。' : '重新取得比赛后，即可查看讲评。'}</Hint></div><A className="btn" to={link('pick')}>重新取得</A></Card> })
export async function home() {
  const H = await api('/api/me/home'), p = H.plan
  if (!p) return <><Head t="首页" /><Running list={H.running} />{!H.running.length && <Empty />}</>
  const [aim, E, D] = await Promise.all([api('/api/goals'), api('/api/events'), api('/api/student' + scoped({ id: s.R.me.id }))]), main = E.events.find((e: Data) => e.id === aim.chosen[0])
  const K = tasks(p), now = K.findIndex(k => !k.done), k = K[now], today = s.R.today
  return <><Hero t="我的训练" day={main ? <>{main.name}{main.date > today && <> 还有 <b>{days(today, main.date)}</b> 天</>}</> : <>已有 <b>{p.no}</b> 场比赛</>} f={five(p)} what={k ? '当前待办：' + k.title : '等待下一场比赛'} note={k ? k.note : '本轮待办已完成。下一场比赛结束后，请取得比赛并查看再测结果。'} to={k ? k.to : link('pick')} act={k ? k.act : '取得比赛'} /><Running list={H.running} />
    <div className="main2"><div className="col"><GoalCard A={aim} E={E} /><Track D={D} /></div><Card>{K.length ? <Todo t="待办事项" list={K} now={now} /> : <><h3>待办事项</h3><Hint>本场比赛无待看讲评，也无明显弱点。</Hint></>}{p.train.map((x: Data) => <Lk key={x.topic} on={() => done(p.id, '练 ' + x.topic, !x.done)}>{x.done ? `取消「${x.topic}」的完成标记` : `将「${x.topic}」标为已训练`}</Lk>)}{p.unconfirmed > 0 && <Hint>{p.unconfirmed} 道题未填写知识点，未计入弱点。<A to={link('contest', p.id, 'topics')}>填写知识点</A></Hint>}</Card></div></>
}

// ── 比赛 ──
export const contests = () => s.contests.length ? contest(s.contests.at(-1).id) : <><Head t="比赛" /><Empty /></>
export async function contest(id = '', tab = 'scores', label = '') {
  const [D, M] = await Promise.all([api('/api/contest' + query({ id })), api('/api/me/contest' + query({ id }))]), mine = D.students[0], P: Data[] = M.problems
  if (D.locked) return <><Head t={D.title} n={`${begun(D.begin)}，取得时比赛未结束`} /><Locked D={D} /><Card><h3>当前可查看的内容</h3><ul className="rows"><li><b>提交记录</b><span className="hint">{P.reduce((a, p) => a + p.list.length, 0)} 次，得分请在 OJ 上查看</span></li><li><b>结束时间</b><span className="hint">以 OJ 的时间为准，与本机时钟无关</span></li></ul><Acts><A className="btn" to={link('pick')}>重新取得</A></Acts></Card></>
  if (!['scores', 'topics', 'code'].includes(tab)) tab = 'scores'
  const n = D.problems.filter((p: Data) => !p.ok).length, sum = (k: string) => P.reduce((a, p) => a + (p[k] || 0), 0), seen = M.look.filter((x: Data) => x.done).length, ready = M.look.filter((x: Data) => !x.reviewed)
  return <><Head t={D.title} n={`${begun(D.begin)}，我 ${sum('score')} / ${sum('full')} 分，第 ${mine.rank} 名，共 ${D.overall.count} 人`} />
    <Tabs now={tab} list={[['scores', '得分过程', `${P.length} 道题`, link('contest', id, 'scores')], ['topics', '知识点', n ? `${n} 道待填写` : '已全部确认', link('contest', id, 'topics')], ['code', '代码和讲评', !D.code ? '无代码' : M.look.length ? `已查看 ${seen} / ${M.look.length}` : '', link('contest', id, 'code')]]} />
    {tab === 'scores' ? <div className="two">{P.map(p => <Card key={p.label}><div className="ch"><h3>{p.label} {p.title}</h3><b>{p.score ?? 0} / {p.full}</b></div>{p.list.length > 0 && <Runs list={p.list} full={p.full} begin={M.begin} end={M.end} />}<Hint>{p.list.length ? `提交 ${p.list.length} 次，` : '未提交，'}全体平均 {pc(p.average)}</Hint></Card>)}</div>
      : tab === 'topics' ? n || label === 'edit' ? <Topics id={id} D={D} /> : <Card><Top t="各题的知识点"><A className="btn" to={link('contest', id, 'topics', 'edit')}>修改</A></Top><div className="scroll"><table className="list"><thead><tr><th className="l">题目</th><th className="l">知识点</th><th>我</th><th>全体平均</th></tr></thead><tbody>{D.problems.map((p: Data, i: number) => <tr key={p.label}><th>{p.label} {p.title}</th><td className="l">{p.topics.map((t: string) => <span key={t}><A className="tag" to={link('weak', t)}>{t}</A> </span>)}</td><Cell r={mine.cells[i] || 0} /><td>{pc(p.average)}</td></tr>)}</tbody></table></div></Card>
        : !D.code ? <Nothing t="该比赛无代码" p="可能的原因：站点不允许查看代码；或代码中可能含有身份信息，已存放在该比赛的 private/check 文件夹中。" />
          : <>{ready.length > 0 && <Card><h3>无需讲评的题目</h3><ul className="rows">{ready.map((x: Data) => <li key={x.label}><b>{x.label} {x.title}</b><span className="hint">得分率 {pc(x.rate)}</span><Btn className="x" on={() => done(id, x.label, !x.done)}>{x.done ? '取消标记' : '标为已看懂'}</Btn></li>)}</ul></Card>}<Review base={`/review/${encodeURIComponent(id)}`} label={label} student={s.R.me.id} /></>}</>
}
/** 一道题在一场比赛里的得分过程，横轴是比赛的时间。 */
function Runs({ list, full, begin, end }: { list: Data[]; full: number; begin: number; end: number }) {
  const box = useRef<HTMLDivElement>(null), W = useWidth(box), x = (t: number) => 40 + (W - 56) * Math.min(1, Math.max(0, (t - begin) / (end - begin))), y = (v: number) => 14 + 100 * (1 - v / full), L = list.filter(r => r.score != null)
  const time = (t: number) => { const d = new Date(t * 1000); return end - begin > 86400 ? `${d.getMonth() + 1}/${d.getDate()}` : `${d.getHours()}:${two(d.getMinutes())}` }
  return <div className="plot" ref={box}>{W > 0 && <svg height="150" role="img" aria-label={`得分过程：${L.map(r => r.score).join('，') || '未评测'}`}>{[0, .5, 1].map(k => <g key={k}><path d={`M40 ${y(k * full)}H${W - 16}`} stroke="var(--line)" /><text x="32" y={y(k * full) + 4} textAnchor="end">{k * full}</text><text x={40 + (W - 56) * k} y="140" textAnchor={k === 1 ? 'end' : k ? 'middle' : 'start'}>{time(begin + (end - begin) * k)}</text></g>)}
    {L.length > 0 && <path d={L.map((r, i) => i ? `H${x(r.time)}V${y(r.score)}` : `M${x(r.time)} ${y(r.score)}`).join('') + `H${W - 16}`} fill="none" stroke="var(--blue)" strokeWidth="2.5" />}{L.map((r, i) => <circle key={i} cx={x(r.time)} cy={y(r.score)} r="5.5" fill={`var(${r.score >= full ? '--ok' : '--bad'})`} stroke="var(--card)" strokeWidth="2"><title>{`${time(r.time)} ${r.status} ${r.score} 分`}</title></circle>)}</svg>}</div>
}

// ── 成绩、弱点、设置 ──
const ended = () => s.contests.some(c => !c.locked)
export async function students() {
  if (!ended()) return <><Head t="成绩跟踪" /><Empty /></>
  const D = await api('/api/student' + scoped({ id: s.R.me.id }))
  return <><Head t={<>成绩跟踪 <Trend x={D.track.trend} /></>} n={change4(D.track)}><Picker /></Head><Track D={D} /></>
}
export async function weak(name = '') {
  if (!ended()) return <><Head t="弱点分析" /><Empty /></>
  const D = await api('/api/me/topics' + scoped()), W = D.topics.filter((t: Data) => t.weak), title = Object.fromEntries(D.contests.map((c: Data) => [c.id, c.title]))
  const lost = (t: Data) => <Card key={t.topic}><h3>{t.topic}的题目</h3><Hint>得分率 {pc(t.rate)}，全体 {pc(t.everyone)}{!t.sure && '，题少，仅供参考'}</Hint><ul className="rows">{t.problems.map((p: Data) => <li key={p.contest + p.label}><b>{p.label} {p.title}</b><span className="hint">{title[p.contest]}，我 {pc(p.rate)}，全体平均 {pc(p.average)}</span><A className="x" to={link('contest', p.contest, 'code', p.label)}>查看代码和讲评</A></li>)}</ul></Card>
  if (name) { const t = D.topics.find((t: Data) => t.topic === name); return <><Head t={<>{name} {t?.weak && <span className="tag w">弱点</span>}</>} n={<A to={link('weak')}>查看全部知识点</A>} />{t ? lost(t) : <Nothing t="已取得的比赛未考查该知识点" />}</> }
  return <><Head t="弱点分析" n={`${W.length ? `${W.length} 个弱点` : '无弱点'}。弱点指得分率低于 40% 且至少考查 2 道题的知识点`}><Picker /></Head><Waiting list={D.pending} />{D.topics.length ? <><Card><h3>各知识点的得分率</h3><div className="scroll"><table className="list"><thead><tr><th className="l">知识点</th><th>我</th><th>全体</th><th>考查题数</th></tr></thead><tbody>{D.topics.map((t: Data) => <tr key={t.topic}><th><A to={link('weak', t.topic)}>{t.topic}</A>{t.weak && <> <span className="tag w">弱点</span></>}</th><Cell r={t.rate} /><td>{pc(t.everyone)}</td><td>{t.count} 道</td></tr>)}</tbody></table></div></Card>{W.slice(0, 2).map(lost)}</> : <Nothing t="暂无已填写知识点的题目" p="填写知识点后可分析弱点。" />}</>
}
const again = (base: string) => { me = { ...blank(), keyword: me.keyword, urls: me.urls, base, other: !base }; go(base ? 'pick' : 'login') }
export const setup = async () => { const { me: { accounts }, contests } = s.R, [V, U] = await Promise.all([api('/api/vault'), api('/api/update')]); return <><Head t="设置" /><Card><h3>使用方式</h3><Hint>当前为个人使用。{contests.length > 0 && '教学使用时，请指定另一个文件夹：python -m algotrace web <文件夹>'}</Hint>{!contests.length && <Acts><Btn on={() => setMode('teacher')}>改为教学使用</Btn></Acts>}</Card>
  <Card><h3>OJ 账号</h3>{accounts.length > 0 && <ul className="rows">{accounts.map((a: Data) => <li key={a.base}><b>{a.site}</b><span className="hint">{a.username || ''}{a.last && `，最近取得：${md(a.last)}`}</span><Btn className="x" on={() => again(a.base)}>取得比赛</Btn></li>)}</ul>}<Acts><Btn go={!accounts.length} on={() => again('')}>{accounts.length ? '连接另一个站点' : '连接账号'}</Btn></Acts></Card>
  <Card><h3>代码讲评</h3><Hint>代码讲评需要使用本人的 Agent 平台账号或 API 密钥，并符合服务商的年龄要求，例如 Claude 账号持有人须年满 18 岁。不使用代码讲评时，其他页面不受影响，可以将题目标为已看懂。</Hint></Card><Secrets V={V} /><Version U={U} /><Clear /></> }
function Clear() {
  const [sure, ask] = useState(false)
  return <Card><h3>我的数据</h3><Hint>数据仅保存在本机，不会上传给教师或算迹的作者。讲评时，仅向所选的模型服务发送题面和去除身份信息后的代码。</Hint><Acts>{sure ? <><span>将删除比赛、代码、讲评、目标赛事，以及已保存的密码和密钥，删除后不可恢复。</span><Btn on={async () => { await api('/api/me/clear', { sure: true }); me = blank(); move(at('', 'start')) }}>确认删除</Btn><Btn on={() => ask(false)}>取消</Btn></> : <Btn on={() => ask(true)}>删除全部数据</Btn>}</Acts></Card>
}
