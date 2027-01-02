// 时段分数图：一名学生每道题一张图，横轴是时间，纵轴是得分，每个点是一次提交。网页和保存的 report.html 共用。
import { useRef, useState, type PointerEvent } from 'react'
import { useWidth } from './parts.tsx'
import { type Data, two } from './state.ts'

const time = (t: number, full = false) => { const d = new Date(t * 1e3); return `${two(d.getHours())}:${two(d.getMinutes())}${full ? ':' + two(d.getSeconds()) : ''}` }
const day = (t: number) => { const d = new Date(t * 1e3); return `${d.getMonth() + 1}/${d.getDate()}` }
const date = (t: number) => { const d = new Date(t * 1e3); return `${d.getFullYear()}/${d.getMonth() + 1}/${d.getDate()}` }
const passed = (t: number, begin: number) => { const m = Math.floor((t - begin) / 60); return m < 0 ? '开赛前' : `${Math.floor(m / 60)}:${two(m % 60)}` }
const colour = (x: string) => x === 'AC' ? 'var(--ok)' : ['WA', 'RE'].includes(x) ? 'var(--bad)' : ['TLE', 'MLE', 'OLE', 'PA', 'PE'].includes(x) ? 'var(--warn)' : 'var(--t2)'
/** 比赛的时间和赛制，写成一句话。 */
export const about = (D: Data) => `${date(D.begin)} ${time(D.begin)} 至 ${D.end - D.begin > 86400 ? date(D.end) + ' ' : ''}${time(D.end)}，${D.ruleText}`

interface Range { from: number; to: number; fit: boolean }
/** 横轴：平时用整场比赛；提交只占比赛的一小段时（开放很久的练习），只画有提交的那一段。 */
function range(D: Data): Range {
  const T: number[] = D.students.flatMap((x: Data) => Object.values<Data>(x.problems).flatMap(p => p.submissions.map((y: Data) => y.time)))
  const a = Math.min(...T), b = Math.max(...T), pad = Math.max(60, (b - a) * .04)
  if (!T.length) return { from: D.begin, to: D.end, fit: false }
  return b - a > (D.end - D.begin) / 2 ? { from: Math.min(D.begin, a), to: Math.max(D.end, b), fit: false } : { from: a - pad, to: b + pad, fit: true }
}

const L = 36, R = 14, T = 26, B = 46, H = 210
function Chart({ D, p, rec, span }: { D: Data; p: Data; rec: Data; span: Range }) {
  const box = useRef<HTMLDivElement>(null), tip = useRef<HTMLDivElement>(null), W = useWidth(box), [now, show] = useState(-1)
  const { from, to } = span, x = (t: number) => L + (t - from) / (to - from) * (W - L - R), y = (v: number) => H - B - v / p.full * (H - B - T)
  const step = [60, 300, 600, 900, 1800, 3600, 7200, 14400, 43200, 86400, 604800].find(n => (to - from) / n * 52 < W - L - R) || 2592000, ticks: number[] = []
  for (let t = span.fit ? Math.ceil(from / step) * step : from; t <= to && W > 0; t += step) ticks.push(t)
  const P: { s: Data; x: number; y: number }[] = rec.submissions.map((s: Data) => ({ s, x: x(s.time), y: s.score == null ? H - B + 14 : y(s.score) })), ok = P.filter(q => q.s.score != null)
  // 结果和上一次不同、又不挤在一起时，写出结果
  const names: { s: string; x: number; y: number }[] = []
  let last = '', at = -99
  P.forEach((q, i) => {
    if (q.s.score == null) return
    if (q.s.status !== last && q.x - at > 26) { const low = i ? q.y > P[i - 1]!.y : P[1] && P[1].x - q.x < 26 && P[1].y < q.y; names.push({ s: q.s.status, x: q.x, y: low ? q.y + 21 : q.y - 13 }); at = q.x }
    last = q.s.status
  })
  const near = (e: PointerEvent<SVGSVGElement>) => { const q = e.clientX - e.currentTarget.getBoundingClientRect().left; show(P.reduce((m, c, i) => Math.abs(c.x - q) < Math.abs(P[m]!.x - q) ? i : m, 0)) }
  const c = P[now]
  return <div className="plot tl0" ref={box}>{W > 0 && <svg height={H} role="img" tabIndex={0} aria-label={`${p.title}，${P.length} 次提交，成绩 ${rec.score ?? '未评测'}`} onPointerMove={near} onPointerDown={near} onPointerLeave={() => show(-1)} onBlur={() => show(-1)}
    onKeyDown={e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); show(Math.max(0, Math.min(P.length - 1, now + d))) } }}>
    {[0, p.full / 2, p.full].map(v => <g key={v}><path d={`M${L} ${y(v)}H${W - R}`} stroke="var(--line)" /><text x={L - 7} y={y(v) + 4} textAnchor="end">{v}</text></g>)}
    {ticks.map(t => <text key={t} x={x(t)} y={H - 6} textAnchor={x(t) < L + 16 ? 'start' : x(t) > W - R - 16 ? 'end' : 'middle'}>{to - from > 86400 ? day(t) : time(t)}</text>)}
    {c && <path d={`M${c.x} ${T}V${H - B + 16}`} stroke="var(--t2)" />}
    {ok.length > 0 && <path fill="none" stroke="var(--blue)" strokeWidth="2" strokeLinejoin="round" d={`M${ok[0]!.x},${ok[0]!.y}${ok.slice(1).map(q => `H${q.x}V${q.y}`).join('')}H${W - R}`} />}
    {P.map((q, i) => q.s.score == null ? <circle key={i} cx={q.x} cy={q.y} r="4" fill="var(--card)" stroke="var(--t2)" strokeWidth="1.5" /> : <g key={i}>{i === rec.counted && <circle cx={q.x} cy={q.y} r="9" fill="none" stroke="var(--text)" strokeWidth="1.5" />}<circle cx={q.x} cy={q.y} r="5" fill={colour(q.s.status)} stroke="var(--card)" strokeWidth="2" /></g>)}
    {names.map((n, i) => <text key={i} className="st0" x={n.x} y={n.y} textAnchor="middle">{n.s}</text>)}
  </svg>}{c && <div className="tip" ref={tip} style={c.x > W * .55 ? { right: W - c.x + 14, top: T } : { left: c.x + 14, top: T }}><b>{c.s.score == null ? c.s.status : `${c.s.score} / ${p.full}  ${c.s.status}`}</b><div>{time(c.s.time, true)}，开赛后 {passed(c.s.time, D.begin)}</div><div>第 {now + 1} 次提交，当前成绩 {c.s.total}</div>{now === rec.counted && <div>计入成绩</div>}</div>}</div>
}

/** D 是 timeline.build 的结果，students 里另有 id 和显示的名称 name。 */
export function Timeline({ D, first = '' }: { D: Data; first?: string }) {
  const [who, set] = useState(Math.max(0, D.students.findIndex((x: Data) => x.id === first))), x = D.students[who], span = range(D)
  return <>{[D.note, ...D.warnings, D.mismatches.length ? `有 ${D.mismatches.length} 格与榜单不一致，请先核对。` : ''].filter(Boolean).map((t: string, i: number) => <p key={i} className="warnb">{t}</p>)}
    <div className="set"><label>学生 <select value={who} onChange={e => set(+e.target.value)}>{D.students.map((y: Data, i: number) => <option key={i} value={i}>{y.name || '学生 ' + y.uid}（{y.total} 分）</option>)}</select></label><span>总分 <b className="big">{x.total}</b></span>
      <div className="key dots"><span><i style={{ background: 'var(--ok)' }} />AC</span><span><i style={{ background: 'var(--bad)' }} />WA / RE</span><span><i style={{ background: 'var(--warn)' }} />TLE / MLE / PA 等</span><span><i style={{ background: 'var(--t2)' }} />CE / SE</span><span><i className="ring" />计入成绩</span><span><i className="open" />未评测</span></div></div>
    <div className="charts">{D.problems.map((p: Data) => { const rec = x.problems[p.pid]; return <section key={p.pid} className="card"><div className="ch"><h3>{p.label}　{p.title}</h3>{rec && <span className="hint">{rec.submissions.length} 次提交</span>}<b>{rec ? rec.score ?? '未评测' : '–'} / {p.full}</b></div>{rec ? <Chart D={D} p={p} rec={rec} span={span} /> : <p className="none0">未提交</p>}</section> })}</div>
    <section className="card"><h3>提交明细</h3><div className="scroll"><table className="list"><thead><tr><th className="l">题目</th><th>提交时间</th><th>开赛后</th><th className="l">结果</th><th>本次得分</th><th>当前成绩</th><th className="l">语言</th></tr></thead><tbody>{D.problems.flatMap((p: Data) => (x.problems[p.pid]?.submissions || []).map((y: Data, i: number) => <tr key={p.pid + '-' + i}><th>{p.label}</th><td>{time(y.time, true)}</td><td>{passed(y.time, D.begin)}</td><td className="l">{y.status}{i === x.problems[p.pid].counted && '，计入成绩'}</td><td>{y.score ?? '–'}</td><td>{y.total}</td><td className="l">{y.lang}</td></tr>))}</tbody></table></div></section></>
}
