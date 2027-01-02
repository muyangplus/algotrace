// 比赛：得分、知识点、代码讲评、时段分数图，以及备赛和日常训练的一轮。
import { A, Btn, Card, Form, Head, Hint, Icon, Next, Nothing, Scale, Cell, Start, Steps, type Tab, Tabs, Top, Who } from './parts.tsx'
import { Review } from './review.tsx'
import { five, Fixes, Retest, TAB, Trained } from './rounds.tsx'
import { about, Timeline } from './timeline.tsx'
import { api, begun, change, clock, type Data, group, link, nm, pc, query, s } from './state.ts'

export const contests = () => s.contests.length ? contest(s.contests.at(-1).id) : <><Head t="比赛" /><Start /></>
export async function contest(id = '', tab = 'scores', label = '', student = '') {
  const g = group(), D = await api('/api/contest' + query({ id }))
  if (D.locked && tab !== 'scores') return <><Head t={D.title} n="进行中" /><Locked D={D} /></>
  if (tab === 'timeline') return timeline(id, D, label)
  const n = D.problems.filter((p: Data) => !p.ok).length, r = g && g.kind !== 'teach' && D.students.length ? (await api('/api/round' + query({ id }))).round : null
  const W = r?.last && ['fix', 'retest'].includes(tab) ? await api('/api/works') : null
  if (!['scores', 'topics', 'code'].includes(tab) && !(r && TAB.includes(tab))) tab = 'scores'
  const tabs: Tab[] = [['scores', '得分', `${D.students.length} 人`, link('contest', id, 'scores')], ['topics', '知识点', n ? `${n} 道待确认` : '已全部确认', link('contest', id, 'topics')], ['code', '代码和讲评', D.code ? '' : '无代码', link('contest', id, 'code')]]
  return <><Head t={r && g.kind === 'prep' ? `第 ${r.no} 轮　${D.title}` : D.title} n={`${begun(D.begin)}，${D.students.length} 人参加，${D.problems.length} 道题${D.mismatches ? `，与榜单核对有 ${D.mismatches} 格不一致` : ''}`} />
    {r ? <Steps f={five(r, g)} now={tab === 'topics' ? 1 : TAB.indexOf(tab)} /> : <Tabs list={tabs} now={tab} />}
    {tab === 'topics' ? <Topics id={id} D={D} /> : tab === 'code' ? <Code id={id} D={D} r={r} label={label} student={student} /> : tab === 'train' ? <Trained r={r} /> : tab === 'fix' ? <Fixes r={r} g={g} W={W} /> : tab === 'retest' ? <Retest r={r} g={g} W={W} /> : <Scores id={id} D={D} />}
    {r && ['scores', 'topics'].includes(tab) && <p><A to={link('contest', id, tab === 'topics' ? 'scores' : 'topics')}>{tab === 'topics' ? '查看得分' : n ? `${n} 道题的知识点待确认` : '查看各题的知识点'}</A></p>}</>
}
export const Locked = ({ D }: { D: Data }) => <Card className="lockd"><Icon n="lock" size={24} /><div><h3>比赛结束后可查看讲评</h3><Hint>{D.title} {clock(D.end)} 结束。结束前不提供代码讲评和知识点，本场比赛暂不计入弱点。结束后请重新取得本场比赛。</Hint></div></Card>

/** 填写和确认每道题的知识点。 */
export const Topics = ({ id, D }: { id: string; D: Data }) => <Card><Top t="各题的知识点">{D.problems.some((p: Data) => !p.ok && p.topics.length) && <Btn go on={() => change('/api/contest/topics', { contest: id, all: true })}>全部确认</Btn>}</Top><Hint>确认后计入弱点。多个知识点以顿号分隔；难度为 1–10，选填。</Hint><datalist id="at-topics">{D.names.map((t: string) => <option key={t}>{t}</option>)}</datalist>
  {D.problems.map((p: Data) => <Form key={p.label + p.topics + p.difficulty + p.ok} className="tp" on={v => change('/api/contest/topics', { contest: id, label: p.label, topics: v.topics!.split(/[、,，;；]+/).map(t => t.trim()).filter(Boolean), difficulty: v.difficulty })}><b>{p.label} {p.title}</b><input type="text" name="topics" list="at-topics" required defaultValue={p.topics.join('、')} aria-label={`${p.label} 的知识点`} placeholder="例如 最短路" /><input type="number" name="difficulty" min="1" max="10" defaultValue={p.difficulty ?? ''} aria-label={`${p.label} 的难度`} placeholder="难度" /><button className="btn">{p.ok ? '保存' : '确认'}</button><span className="hint">{p.ok && <span className="tag up">已计入</span>} {p.source}</span></Form>)}</Card>

const Scores = ({ id, D }: { id: string; D: Data }) => D.students.length ? <Card><Top t="各题得分率"><span className="q wrap"><Scale />{!D.locked && <A className="btn" to={link('contest', id, 'timeline')}>时段分数图</A>}</span></Top><div className="scroll"><table><thead><tr><th>名次</th><th className="l">学生</th>{D.problems.map((p: Data) => <th key={p.label}>{p.label}<small>{p.title}</small></th>)}<th>合计</th></tr></thead><tbody>
  {D.students.map((x: Data) => <tr key={x.id}><td>{x.rank}</td><th><Who id={x.id} /></th>{x.cells.map((v: number | null | false, i: number) => v === null ? <td key={i} className="hint">未提交</td> : v === false ? <td key={i} className="hint">未评测</td> : <Cell key={i} r={v} />)}<td><b>{pc(x.rate)}</b></td></tr>)}<tr><td /><th>全体平均</th>{D.problems.map((p: Data) => <Cell key={p.label} r={p.average} />)}<td>{pc(D.average)}</td></tr></tbody></table></div></Card>
  : <Nothing t={`比赛当天${group()?.name ?? ''}无成员参加`} p="班级统计仅计入比赛当天的成员。学生的全部成绩可在学生页查看。" />

function Code({ id, D, r, label, student }: { id: string; D: Data; r: Data; label: string; student: string }) {
  const hard = r ? r.hard.filter((p: Data) => !p.reviewed || r.marked.includes(p.label)) : []
  return <>{hard.map((p: Data) => <Next key={p.label} t={`${p.label} ${p.title} ${p.reviewed ? '已标为已讲评' : '待讲评'}`} p={`全体平均 ${Math.round(p.average * 100)} 分。${p.reviewed ? '' : '可使用下方的代码讲评，或自行讲评后标为已讲评。'}`}><Btn on={() => change('/api/round/reviewed', { group: s.route.group, contest: id, label: p.label, on: !p.reviewed })}>{p.reviewed ? '取消标记' : '标为已讲评'}</Btn></Next>)}
    {D.code ? <Review base={`/review/${encodeURIComponent(id)}`} label={label} student={student} /> : <Nothing t="该比赛无代码" p="仅用 connect 取得的比赛包含代码。从算衡取得时，令牌需要具有读取代码的权限。" />}</>
}

/** 一场比赛的时段分数图，只列出所选范围内的学生。 */
async function timeline(id: string, D: Data, student: string) {
  const T = await api('/api/timeline?' + new URLSearchParams({ id })), inside = new Set(D.students.map((x: Data) => x.id))
  const students = T.students.filter((x: Data) => inside.has(x.id)).map((x: Data) => ({ ...x, name: nm(x.id) }))
  return <><Head t={`${D.title}　时段分数图`} n={about(T)}><A className="btn" to={link('contest', id, 'scores')}>查看得分</A></Head>{students.length ? <Timeline D={{ ...T, students }} first={student} /> : <Nothing t="所选范围内无学生参加该比赛" />}</>
}
