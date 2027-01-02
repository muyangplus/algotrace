// 成绩跟踪和弱点分析。
import { useRef, useState, type PointerEvent } from 'react'
import { A, Btn, Card, Cell, Gain, GoalRows, Goals, Head, Hint, Kind, Lk, Nothing, Picker, resetAims, Scale, Score, Start, Top, Trend, useWidth, Waiting, Who } from './parts.tsx'
import { adjust, join } from './roster.tsx'
import { api, begun, type Data, EPS, group, inside, link, MASTER, nm, pc, query, s, scoped, WEAK, ymd } from './state.ts'

export async function students() {
  const D = await api('/api/track' + scoped())
  if (!D.contests.length) return <><Head t="成绩跟踪" /><Start /></>
  const L = [...D.students].sort((a, b) => (a.change ?? 9) - (b.change ?? 9))
  return <><Head t="成绩跟踪" n="学生在多场比赛中的成绩变化"><Picker /></Head>{L.length ? <Card><Top t="每场比赛的得分率"><Scale /></Top><div className="scroll"><table><thead><tr><th className="l">学生</th>{D.contests.map((c: Data) => <th key={c.id}><A to={link('contest', c.id)}>{c.title}</A><small>{begun(c.begin)}</small></th>)}<th>合计</th><th>相对全体的变化</th><th /></tr></thead><tbody>
    {L.map(t => <tr key={t.id}><th><Who id={t.id} /></th>{D.contests.map((c: Data) => <Cell key={c.id} r={t.contests.find((x: Data) => x.id === c.id)?.rate} />)}<Cell r={t.total} weak={t.total != null && t.total < WEAK} /><td><Gain x={t.change} /></td><td className="l"><Trend x={t.trend} /></td></tr>)}<tr><th>全体平均</th>{D.contests.map((c: Data) => <Cell key={c.id} r={c.average} />)}<Cell r={D.average} /><td /><td /></tr></tbody></table></div>
    <Hint>变化 = 最近两场与全体平均之差 − 最初两场与全体平均之差，单位为百分点，至少参加 4 场。变化达到 10 且名次同向变化时，标为“进步”或“退步”。{s.route.group && '全体平均仅计入比赛当天的成员。'}</Hint></Card> : <Nothing t="暂无学生"><Btn go on={join}>添加学生</Btn></Nothing>}</>
}
/** 最初两场和最近两场与全体平均相比。 */
export function change4(T: Data) {
  if (T.change == null) return '参加的比赛不足 4 场，暂不计算变化'
  const two = (L: Data[]) => L.reduce((a, c) => a + c.gap, 0) / L.length, say = (x: number) => { const n = Math.round(x * 100); return n ? `比全体平均${n > 0 ? '高' : '低'} ${Math.abs(n)} 个百分点` : '与全体平均持平' }
  return `最初两场${say(two(T.contests.slice(0, 2)))}，最近两场${say(two(T.contests.slice(-2)))}`
}

export async function student(id = '') {
  const g = group(), today = s.R.today
  const [D, aim, E, C] = await Promise.all([api('/api/student' + scoped({ id })), inside(id) ? api('/api/goals' + query({ student: id })) : null, g ? api('/api/events') : null, g?.kind === 'teach' ? api('/api/lessons' + query()) : null])
  const T = D.track, gone = (m: Data) => !!m.to && m.to <= today, now = D.members.filter((m: Data) => !gone(m)), mine = C?.students.find((x: Data) => x.id === id)
  const L = mine ? C.lessons.filter((x: Data) => mine.each[x.id] != null) : [], good = (x: Data) => mine.each[x.id] >= MASTER - EPS
  return <><Head t={<>{nm(id)} <Trend x={T.trend} /></>} n={change4(T)}><Picker /></Head>
    <Card><Top t={now.length ? `所在班级和分组：${now.length} 个` : '未加入班级或分组'}><Btn on={() => adjust(id)}>调整班级</Btn></Top>{D.members.length > 0 && <ol className="tl">{[...D.members].sort((a, b) => +gone(a) - +gone(b)).map((m, i) => { const x = s.R.groups.find((x: Data) => x.id === m.group); return <li key={i} className={gone(m) ? 'o' : ''}><div><b>{x.name}</b> <Kind g={x} /> <span className="hint">{ymd(m.from)} 加入{m.to && `，${ymd(m.to)} 离开`}</span></div></li> })}</ol>}</Card>
    {L.length > 0 && <Card><h3>{L.length} 节课有成绩，已掌握 {L.filter(good).length} 节</h3><div className="crs">{L.map((x: Data) => <A key={x.id} to={link('lesson', x.id, 'check')}><span>第 {x.no} 节</span><b>{x.topic}</b><span className={good(x) ? '' : 'down'}>{pc(mine.each[x.id])}{!good(x) && '，未掌握'}</span></A>)}</div></Card>}
    {mine?.lacking.length > 0 && <Card><h3>待补课：{mine.lacking.length} 节</h3><Hint>加入前已讲授，得分率未达到 {C.makeup.line}%。</Hint><ul className="rows">{mine.lacking.map((x: Data) => <li key={x.id}><A to={link('lesson', x.id, 'prep')}><b>{x.topic}</b></A><span className="hint">{ymd(x.day)} 讲授</span><span className="x hint">{x.rate == null ? '暂无成绩' : pc(x.rate)}</span></li>)}</ul></Card>}
    {aim && <Card><Top t={aim.own ? '个人目标' : '目标：与班级或分组相同'}>{aim.own && <Lk on={() => resetAims(id)}>恢复为班级或分组目标</Lk>}</Top><Goals E={E} chosen={aim.chosen} student={id} /><GoalRows aim={aim} id={id} /></Card>}
    {T.contests.length ? <Track D={D} /> : <Nothing t="未参加所选比赛" />}
    <Card><h3>弱点</h3>{D.weak.map((w: Data) => <div key={w.topic} className="aim"><p><A className="tag" to={link('weak', w.topic)}>{w.topic}</A> <b>{pc(w.rate)}</b> <span className="hint">全体 {pc(w.everyone)}，考查 {w.problems.length} 道{!w.sure && '，题少，仅供参考'}</span>　<span className="tag o">{w.shared ? '共同弱点，建议课上讲解' : '个人弱点，建议单独训练'}</span></p><div className="scroll"><table className="list"><tbody>{w.problems.map((p: Data) => <tr key={p.contest + p.label}><th><A to={link('contest', p.contest)}>{p.label} {p.title}</A><small>{D.contests.find((c: Data) => c.id === p.contest)?.title}</small></th><td>{pc(p.rate)}</td><td className="l wr w60"><A to={link('contest', p.contest, 'code', p.label, id)}>{p.review ? '查看讲评' : '查看代码'}</A>{p.review && <> {p.review.cause && <><span className="tag w">{p.review.cause}</span> </>}{p.review.summary}</>}</td></tr>)}</tbody></table></div></div>)}{!D.weak.length && <Hint>暂无得分率低于 40% 且至少考查 2 道题的知识点。</Hint>}</Card></>
}

/** 一名学生每场比赛的得分率。 */
export function Track({ D }: { D: Data }) {
  const T = D.track
  return <Card><Top t="每场比赛的得分率"><div className="key"><span><i className="a" />{nm(D.id)}</span><span><i className="b" />全体平均</span></div></Top><Plot D={D} /><div className="scroll"><table className="list"><thead><tr><th className="l">比赛</th><th>得分率</th><th>全体平均</th><th>与平均之差</th><th>名次</th></tr></thead><tbody>{D.contests.toReversed().map((c: Data) => { const t = T.contests.find((x: Data) => x.id === c.id); return <tr key={c.id}><th><A to={link('contest', c.id)}>{c.title}</A><small>{begun(c.begin)}{t && !D.scores[c.id].inside && '，当时不在本班级或分组'}</small></th>{t ? <><td>{pc(t.rate)}</td><td>{pc(t.average)}</td><td><Gain x={t.gap} /></td><td>{t.rank} / {t.count}</td></> : <td colSpan={4} className="hint">未参加</td>}</tr> })}</tbody></table></div></Card>
}
function Plot({ D }: { D: Data }) {
  const box = useRef<HTMLDivElement>(null), W = useWidth(box), [now, show] = useState(-1), l: Data[] = D.contests, H = 230, every = Math.ceil(l.length * 74 / (W || 1))
  const x = (i: number) => l.length < 2 ? W / 2 : 62 + (W - 102) * i / (l.length - 1), y = (r: number) => 26 + (H - 58) * (1 - r)
  const me: (number | null)[] = l.map(c => D.track.contests.find((t: Data) => t.id === c.id)?.rate ?? null)
  // 没参加的一场断开，不连线
  const path = (a: (number | null)[]) => { let o = '', on = false; a.forEach((r, i) => { if (r != null) o += `${on ? 'L' : 'M'}${x(i)} ${y(r)}`; on = r != null }); return o }
  const near = (e: PointerEvent<HTMLDivElement>) => { const q = e.clientX - e.currentTarget.getBoundingClientRect().left; show(l.reduce((m, _, i) => Math.abs(x(i) - q) < Math.abs(x(m) - q) ? i : m, 0)) }
  return <div className="plot" ref={box} onPointerMove={near} onPointerLeave={() => show(-1)}>{W > 0 && <svg height={H} role="img" aria-label="得分率的变化，数字见下表">{[0, .5, 1].map(r => <g key={r}><path d={`M46 ${y(r)}H${W - 16}`} stroke="var(--line)" /><text x="38" y={y(r) + 4} textAnchor="end">{pc(r)}</text></g>)}{now >= 0 && <path d={`M${x(now)} 20V${H - 30}`} stroke="var(--t2)" />}
    <path d={path(D.averages)} fill="none" stroke="var(--t2)" strokeWidth="2" strokeDasharray="5 4" /><path d={path(me)} fill="none" stroke="var(--blue)" strokeWidth="2.5" strokeLinejoin="round" />{me.map((r, i) => r != null && <circle key={i} cx={x(i)} cy={y(r)} r="5" fill="var(--blue)" stroke="var(--card)" strokeWidth="2" />)}{l.map((c, i) => i % every ? null : <text key={c.id} x={x(i)} y={H - 8} textAnchor="middle">{begun(c.begin)}</text>)}</svg>}
    {l[now] && <div className="tip" style={x(now) > W * .55 ? { right: W - x(now) + 14, top: 24 } : { left: x(now) + 14, top: 24 }}>{l[now].title}<br />{me[now] == null ? '未参加' : `${nm(D.id)} ${pc(me[now])}`}<br />全体平均 {pc(D.averages[now])}</div>}</div>
}

// ── 弱点分析 ──
export async function weak(name = '') {
  if (name) return topic(name)
  const D = await api('/api/weak' + scoped()), W = D.topics.filter((t: Data) => t.weak), groups: string[] = [...new Set<string>(D.topics.map((t: Data) => t.group))]
  if (!D.contests.length) return <><Head t="弱点分析" /><Start /></>
  return <><Head t="弱点分析" n={W.length ? `全体得分率最低：${W.slice(0, 3).map((w: Data) => w.topic).join('、')}` : '全体无得分率低于 40% 的知识点'}><Picker /></Head><Waiting list={D.pending} />
    {D.topics.length ? <Card><Top t="各知识点的得分率"><Scale /></Top><div className="scroll"><table><thead><tr><th className="l">知识点</th>{D.contests.map((c: Data) => <th key={c.id}>{c.title}<small>{begun(c.begin)}</small></th>)}<th>合计</th><th>低于 40% 的学生</th></tr></thead>{groups.map(g => <tbody key={g}><tr><th colSpan={2} className="part">{g}</th></tr>{D.topics.filter((t: Data) => t.group === g).map((t: Data) => <tr key={t.topic}><th><A to={link('weak', t.topic)}>{t.topic}</A><small>{t.count} 道</small></th>{t.cells.map((r: number | null, i: number) => <Cell key={i} r={r} />)}<Cell r={t.rate} weak={t.weak} /><td>{t.low || '–'}</td></tr>)}</tbody>)}</table></div><Hint>弱点指得分率低于 40% 且至少考查 2 道题的知识点。点击知识点，可查看丢分的题目和学生。</Hint></Card> : <Nothing t="暂无已确认知识点的题目" p="确认知识点后可分析弱点。" />}</>
}
async function topic(name: string) {
  const D = await api('/api/topic' + scoped({ name })), d = D.detail, lost = d ? Object.entries<number>(d.lost).map(([k, v], i) => ({ k, v, c: `var(--l${i + 1})` })).filter(x => x.v) : [], causes = d ? Object.entries<number>(d.causes) : []
  return <><Head t={<>{name} {D.weak && <span className="tag w">弱点</span>}</>} n={`${D.group}，考查 ${D.problems.length} 道${D.sure ? '' : '，题少，仅供参考'}`}><Picker /></Head><Waiting list={D.pending} />
    <Card><div className="nums"><div><b>{pc(D.rate)}</b><span>全体得分率</span></div><div><b>{D.students.filter((x: Data) => x.rate < WEAK).length} / {D.students.length}</b><span>名学生低于 40%</span></div>{d && <div><b>{d.reviewed}</b><span>份代码已讲评</span></div>}</div>{d && <><div className="loss" role="img" aria-label="丢分去向">{lost.map(x => <i key={x.k} style={{ flex: x.v, background: x.c }} />)}</div><div className="key"><span>丢分构成</span>{lost.map(x => <span key={x.k}><i style={{ background: x.c }} />{x.k} {pc(x.v)}</span>)}</div>{causes.length > 0 && <p className="mt">错误原因：{causes.map(([k, n]) => <span key={k}><span className="tag w">{k}</span> {n} 份　</span>)}</p>}</>}</Card>
    <Card><Top t="各学生在各题的得分率"><Scale /></Top><div className="scroll"><table><thead><tr><th className="l">学生</th>{D.problems.map((p: Data) => <th key={p.contest + p.label}><A to={link('contest', p.contest)}>{p.label} {p.title}</A><small>{D.titles[p.contest]}{p.difficulty ? `，难度 ${p.difficulty}` : ''}</small></th>)}<th>合计</th></tr></thead><tbody>{D.students.map((x: Data) => <tr key={x.id}><th><Who id={x.id} /></th>{x.cells.map((v: number | null | false, i: number) => <Score key={i} v={v} />)}<Cell r={x.rate} weak={x.rate < WEAK} /></tr>)}</tbody></table></div>{s.route.group && <Hint>全体得分率仅计入比赛当天的成员；之后加入的学生在表中显示本人的全部成绩。</Hint>}</Card></>
}
