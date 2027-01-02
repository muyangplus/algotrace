// 选题、发布题目、创建比赛的界面。逻辑在 kits.ts。
import { Fragment, useEffect, type ReactNode } from 'react'
import { agree, canPick, choose, drop, ensure, fill, isOut, kit, type Kit, loadPlaces, loadSites, make, oj, practice, site, sites, step, swap, type Want } from './kits.ts'
import { A, Acts, Btn, Card, Copy, Form, Hint, Lk, Out, useShared } from './parts.tsx'
import { fetchExam, Fetching } from './setup.tsx'
import { api, type Data, draw, link, paint, two } from './state.ts'

/** 取出一块的内容，变化时重画。setup 在显示之后执行，用来开始选题。 */
export function useKit(key: string, setup?: (k: Kit) => void) {
  useShared()
  const k = kit(key)
  useEffect(() => { setup?.(k) })
  return k
}
export const Nudge = ({ W }: { W: Data }) => canPick(W) ? null : <Hint>{!W.ready ? '安装算砚后，可以在此直接选题和发布。' : !W.folder ? '选择题目文件夹后，可以在此直接选题和发布。' : `当前的算砚 ${W.version} 不支持在此发布，请更新。`}<A to={link('problems')}>{!W.ready ? '安装算砚' : !W.folder ? '选择题目文件夹' : '更新算砚'}</A></Hint>

const OnOj = ({ q, W }: { q: Data; W: Data }) => isOut(q, W) ? <span className="tag up">已在 OJ</span> : <span className="tag w">未发布</span>
const Lack = ({ p }: { p: Data }) => p.missing ? <span className="hint">题库缺少 {p.missing} 道{p.skipped.used ? `，${p.skipped.used} 道已用于其他比赛计划` : p.skipped.unfinished ? `，${p.skipped.unfinished} 道资料不齐全` : ''}。<A to={link('problems')}>前往出题</A></span> : null
/** 选好的一组题。 */
export function Shown({ k, i, W }: { k: Kit; i: number; W: Data }) {
  const g = k.picks?.[i]
  if (k.error) return <Hint>选题失败：{k.error} <Lk on={() => fill(k, k.groups)}>重试</Lk></Hint>
  return g ? <p className="mt">{g.problems.map((q: Data) => <span key={q.dir} className="pq"><b>{q.title}</b> <span className="hint">难度 {q.difficulty ?? '未填写'}</span> <OnOj q={q} W={W} /></span>)} <Lack p={g} /></p> : <Hint>正在选题…</Hint>
}
export const PickButtons = ({ k, W, i }: { k: Kit; W: Data; i: number }) => k.picks?.[i] ? <><Btn on={() => swap(k, i)}>{k.swapping === i ? '正在更换…' : '更换题目'}</Btn>{k.picks[i].problems.length > 0 && W.site && <Btn go on={() => practice(k, W, i)}>发布练习</Btn>}</> : null

const LoginForm = ({ v, on }: { v: Data; on: (login: object) => unknown }) => <Form className="set mt" on={x => on({ [v.token ? 'token' : 'password']: x.secret })}>{v.message && <p className="full down" role="alert">{v.message}</p>}<label>{v.token ? '算衡的访问令牌' : '该站点的登录密码'} <input type="password" name="secret" required autoComplete="off" /></label><button className="btn go">继续</button><span className="hint">仅用于算砚登录，算迹不保存，关闭页面后需要重新输入。</span></Form>
/** 选择发布到哪个站点和团队。 */
export function Where({ k, W }: { k: Kit; W: Data }) {
  useShared()
  useEffect(() => { if (!oj.sites) void loadSites() })
  if (!oj.loaded) return <Hint>正在读取站点…</Hint>
  if (oj.error) return <Hint>{oj.error} <Lk on={loadSites}>重试</Lk></Hint>
  const x = site(W), P = x && oj.places[x.id]
  if (!x) return <Hint>算砚中没有站点连接。请在<A to={link('problems')}>题目</A>页面的「OJ」中添加，然后 <Lk on={loadSites}>重新读取</Lk></Hint>
  const unit = x.oj === 'hoj' ? '团队' : '域'
  return <><div className="set"><label>发布到 <select value={x.id} disabled={k.flow?.writing} onChange={e => choose({ site: e.target.value, place: '' })}>{sites().map(y => <option key={y.id} value={y.id}>{y.name}</option>)}</select></label>
    {x.places && (P?.list ? <label>{unit} <select value={W.place} disabled={k.flow?.writing} onChange={e => choose({ place: e.target.value })}><option value="">{x.oj === 'hoj' ? '全站' : '站点连接中填写的域'}</option>{P.list.map((y: Data) => <option key={y.id} value={String(y.id)}>{y.name}</option>)}</select></label> : <>{W.place && <span>{unit} {W.place}</span>}<Lk on={() => loadPlaces(x.id)}>{P?.busy ? '正在读取…' : `选择${unit}`}</Lk></>)}</div>
    {P?.login ? <LoginForm v={P} on={login => loadPlaces(x.id, login)} /> : P?.error && <Hint>{P.error}</Hint>}</>
}

// ── 预演和执行 ──
const DONE: Record<string, string> = { ok: '已发布', same: '无需发布', failed: '失败', 'not-run': '未执行' }
const COLOUR: Record<string, string> = { create: 'up', update: 'w', same: '', blocked: 'down' }
const Item = ({ x, name }: { x: Data; name?: string }) => <li><b>{name || x.problem}</b>{name && <span className="hint">{x.problem}</span>}<span className={'tag ' + (x.status === 'failed' ? 'down' : COLOUR[x.change])}>{x.status ? DONE[x.status] : x.label}</span>{x.pid ? <span className="hint">题号 {x.pid}</span> : x.change === 'create' && !x.status && <span className="hint">题号由 OJ 决定</span>}{(x.change === 'blocked' || x.status === 'failed') && <span>{x.message}</span>}
  {x.notes.length > 0 && <ul className="hint full">{x.notes.slice(0, 8).map((t: string, i: number) => <li key={i}>· {t}</li>)}{x.notes.length > 8 && <li>· 另有 {x.notes.length - 8} 处</li>}</ul>}</li>
export function FlowBox({ k }: { k: Kit }) {
  useShared()
  const f = k.flow, v = f?.view
  if (!f) return null
  const Box = ({ t, children, acts }: { t: ReactNode; children?: ReactNode; acts?: ReactNode }) => <div className="warnb wk" role="status"><b>{t}</b>{children}{acts && <Acts>{acts}</Acts>}</div>
  const close = (t: string) => <Btn on={() => { k.flow = null; paint() }}>{t}</Btn>, again = <Btn on={() => f.again()}>重新预演</Btn>
  if (f.busy) return Box({ t: f.line + '…' })
  if (f.error) return Box({ t: '操作失败', children: <p className="pre">{f.error}</p>, acts: <>{again}{close('关闭')}</> })
  if (v.state === 'login') return Box({ t: '需要登录', children: <LoginForm v={v} on={f.again} />, acts: close('取消') })
  const names: Record<string, string> = Object.fromEntries((k.picks || []).flatMap(g => g.problems.map((q: Data) => [q.dir, q.title])))
  const items = v.items ? <ul className="rows">{v.items.map((x: Data) => <Item key={x.problem} x={x} name={names[x.problem]} />)}</ul> : v.problems?.length > 0 && <ul className="rows">{v.problems.map((p: Data) => <li key={p.pid}><b>{p.pid}</b><span>{names[p.problem] || p.problem}</span>{!p.published && <span className="tag w">无发布记录，请确认该题已在 OJ 上</span>}</li>)}</ul>
  if (v.state === 'preview') return Box({
    t: <>{v.changed && '内容有变化，请重新核对。'}{f.o.title?.(f.to) || `将发布到${f.to}`}</>, acts: <><Btn go on={() => agree(k)}>{f.o.button || '确认发布'}</Btn>{close('取消')}</>,
    children: <>{f.o.about && <p>{f.o.about}</p>}{items}{(v.warnings || []).map((t: string, i: number) => <p key={i}>注意：{t}</p>)}<Hint>以上为预演结果，尚未执行。{v.items ? '新建的题目默认隐藏。' : v.code && !v.problems?.length ? v.message : ''}</Hint></>,
  })
  if (v.state === 'blocked') return Box({ t: '部分题目无法发布，未执行任何操作', children: items, acts: <>{again}{close('关闭')}</> })
  if (v.state === 'partial') return Box({ t: '部分题目发布失败，已发布的题目不会撤回', children: <>{items}<Hint>处理后请重新预演，仅发布其余题目。{v.message}</Hint></>, acts: <>{again}{close('关闭')}</> })
  return Box({ t: v.state === 'nothing' ? '无需发布，OJ 上已是最新内容' : v.message || '已完成', children: <>{items}{v.items && v.state === 'done' && <Hint>新建的题目处于隐藏状态。请在 OJ 上公开，或加入作业、训练，学生方可查看。</Hint>}</>, acts: close('关闭') })
}

// ── 创建比赛 ──
const RULE: Record<string, string> = { oi: 'OI，赛后公布得分', ioi: 'IOI，实时显示得分', acm: 'ACM，按过题数' }
const localNow = () => { const d = new Date(); return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T${two(d.getHours())}:${two(d.getMinutes())}` }
function Made({ k, m }: { k: Kit; m: Data }) {
  const over = Date.parse(m.start) + m.hours * 36e5 < Date.now(), web = /^https?:\/\//.test(m.url || '')
  return <div className="next mt"><div><h3>{m.exam ? '场次' : '比赛'}已创建：{m.title} {!over && <span className="tag up">未结束</span>}</h3><p>{m.start.replace('T', ' ')} 开始，{m.hours} 小时{m.rule ? `，${m.rule.toUpperCase()} 赛制` : `，算衡场次 ${m.exam}`}。{m.exam ? '名单和考试机请在算衡中设置。' : '修改时间或取消比赛，请在 OJ 上操作。'}</p><Hint>{over ? '已结束，请' : '结束后，请'}{m.exam ? '点击「取得成绩」。' : web ? '在命令行运行 connect 取得成绩。' : '用 connect 取得成绩。'}</Hint></div>
    <span className="q wrap"><Out url={m.url}>打开{m.exam ? '算衡' : '比赛'}</Out>{m.exam ? <Btn go={over} on={() => fetchExam(m.exam)}>取得成绩</Btn> : web && <Copy text={`python -m algotrace connect ${m.url}`}>复制 connect 命令</Copy>}
      <Lk on={async () => { await api('/api/works/forget', { key: k.key }); Object.assign(k, { form: {}, picks: null, want: '', flow: null, plan: undefined, sent: false }); await draw(true) }}>新建另一场</Lk></span></div>
}
/** 新建场次以后，用算砚里同一台算衡的连接把题目发布进去。 */
function ToExam({ k, m }: { k: Kit; m: Data }) {
  useEffect(() => { if (!oj.sites) void loadSites() })
  const x = (oj.sites || []).find(x => x.oj === 'syncoj' && x.base.replace(/\/+$/, '').toLowerCase() === m.url)
  if (k.flow) return null
  return x ? <Acts><Btn go on={() => step(k, '/api/works/publish', { site: x.id, place: String(m.exam), once: true, problems: k.picks!.flatMap(g => g.problems.map((q: Data) => q.dir)), plan: { title: m.title, id: k.plan } }, { title: () => `将把题目发布到算衡场次「${m.title}」`, done: () => { k.sent = true } })}>将所选题目发布到场次</Btn></Acts>
    : <Hint>发布题目前，请在算砚的「OJ」页添加该算衡，然后 <Lk on={loadSites}>重新读取</Lk></Hint>
}
interface MakerProps { id: string; W: Data; head: string; hint?: string; title: string; start: string; hours: number; groups: Want[]; extra?: string; notes?: ReactNode[] }
/** 选好题，填时间，发布题目，再创建比赛。 */
export function Maker({ id, W, head, hint, title, start, hours, groups, extra, notes }: MakerProps) {
  const m = W.made[id], k = useKit(id, k => { k.W = W; if (!m) ensure(k, groups) }), f = k.form, G = W.gauge, exam = f.where === 'exam' && G.connected, x = site(W)
  if (m) return <Card><h3>{head}</h3><Fetching /><Made k={k} m={m} />{m.exam && !k.sent && k.picks && <ToExam k={k} m={m} />}<FlowBox k={k} /></Card>
  const Q = (k.picks || []).flatMap(g => g.problems), n = Q.filter(q => !isOut(q, W)).length
  const field = (name: string, d: string | number) => ({ name, value: f[name] ?? d, disabled: k.flow?.writing, onChange: (e: { target: { value: string } }) => { f[name] = e.target.value; drop(k); paint() } })
  return <><Card><h3>{head}</h3>{hint && <Hint>{hint}</Hint>}{k.error || !k.picks ? <Shown k={k} i={0} W={W} /> : <div className="scroll"><table className="list"><thead><tr><th className="l">题目</th><th className="l">知识点</th><th>难度</th>{extra && <th className="l">{extra}</th>}<th className="l">题目状态</th><th /></tr></thead><tbody>{k.groups.map((g, i) => <Fragment key={g.topic}>{k.picks![i].problems.map((q: Data, j: number) => <tr key={q.dir}><th>{q.title}</th><td className="l">{g.topic}</td><td>{q.difficulty ?? '–'}</td>{extra && <td className="l wr">{notes?.[i]}</td>}<td className="l">{!exam && <OnOj q={q} W={W} />}</td><td>{!j && <Lk on={() => swap(k, i)}>{k.swapping === i ? '正在更换…' : '更换题目'}</Lk>}</td></tr>)}{k.picks![i].missing > 0 && <tr><td className="l" colSpan={extra ? 6 : 5}><b>{g.topic}</b> <Lack p={k.picks![i]} /></td></tr>}</Fragment>)}</tbody></table></div>}</Card>
    <Card><h3>创建比赛</h3>{!exam && <div className="mt"><Where k={k} W={W} /></div>}<Form on={v => { if (k.flow || !k.picks) return; Object.assign(f, v); return make(k) }}><div className="fm"><label>名称<input type="text" maxLength={40} required {...field('title', title)} /></label><label>开始时间<input type="datetime-local" min={localNow()} required {...field('start', start)} /></label><label>时长，小时<input type="number" min="0.5" max="240" step="0.5" required {...field('hours', hours)} /></label>
      {G.connected && G.create && <label>考试平台<select {...field('where', '')}><option value="">OJ</option><option value="exam">算衡考场</option></select></label>}{!exam && <label>赛制<select {...field('rule', x?.rules.includes('oi') ? 'oi' : x?.rules[0] ?? '')}>{(x?.rules || []).map((r: string) => <option key={r} value={r}>{RULE[r] || r}</option>)}{!x?.rules.length && <option value="">该站点不支持创建</option>}</select></label>}</div>
      {!k.flow && <div className="next mt"><div><h3>{exam ? '先新建场次，再发布题目' : n ? `先发布 ${n} 道题，再创建比赛` : '题目均已在 OJ 上，将直接创建比赛'}</h3><p>每一步均先预演，经确认后执行。</p></div><button className="btn go" disabled={!Q.length || !exam && !x?.rules.length}>预演</button></div>}</Form><FlowBox k={k} /></Card></>
}
