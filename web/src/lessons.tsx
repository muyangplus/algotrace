// 授课：备课、讲课、课堂讲评、课后练习、掌握情况。
import { useState, type ReactNode } from 'react'
import { A, Btn, Card, Cell, Choose, Copy, type Five, Form, Head, Hint, Lk, Next, Nothing, People, Score, Steps, type Task, Top, Who } from './parts.tsx'
import { Before, Move } from './rounds.tsx'
import { FlowBox, Maker, Nudge, PickButtons, Shown, useKit, Where } from './works.tsx'
import { canPick, cond, ensure, type Kit } from './kits.ts'
import { api, begun, change, type Data, draw, EPS, go, group, link, MASTER, md, pc, query, s, say, when } from './state.ts'

const TAB = ['prep', 'teach', 'class', 'home', 'check'], NAMES = ['备课', '讲课', '课堂讲评', '课后练习', '掌握情况']
const to = (x: Data, tab: string) => link('lesson', x.id, tab), ok = (r: number | null | undefined) => r != null && r >= MASTER - EPS
export function lessonTasks(D: Data): Task[] {
  const x = D.lessons[D.now], b = D.lessons[D.now - 1], st = x.stage
  return [
    { done: st > 0, title: st > 0 ? '备课已完成' : `准备第 ${x.no} 节课`, note: b && b.known > b.ok ? `复习${b.topic}，${b.known - b.ok} 人未掌握` : '选择例题', to: to(x, 'prep'), act: '开始备课' },
    { done: st > 1, title: st > 1 ? `已讲授${x.topic}` : `讲授${x.topic}`, note: '结合学生的常见错误', to: to(x, 'teach'), act: '查看例题' },
    { done: st > 2, title: st > 2 ? '课堂练习已讲评' : '讲评课堂练习', note: '组织课堂练习并取得成绩', to: to(x, 'class'), act: '讲评代码' },
    { done: st > 3, title: st > 3 ? '课后练习已布置' : '布置课后练习', note: '按课堂练习的得分率分为两组', to: to(x, 'home'), act: '布置练习' },
  ]
}
const base = (x: Data) => ({ title: `第 ${x.no} 节`, names: NAMES, now: x.stage, done: (j: number) => j < x.stage, to: TAB.map(t => to(x, t)) })
export const lessonFive = (x: Data): Five => ({ ...base(x), notes: [x.stage > 0 ? '已完成' : '选择例题', x.topic, x.stage > 2 ? '已讲评' : '课堂练习', x.stage > 3 ? '已布置' : '分为两组', x.known ? `${x.ok} / ${x.known} 人掌握` : '暂无成绩'] })

/** 最近几节课每名学生的掌握情况，右侧是待办和需要留意的学生。 */
export function Mastery({ D, children }: { D: Data; children: ReactNode }) {
  const V = D.lessons.filter((x: Data) => x.over).slice(-6), last = V.at(-1), stuck = D.students.filter((x: Data) => x.streak > 1).sort((a: Data, b: Data) => b.streak - a.streak), lack = D.students.filter((x: Data) => x.lacking.length)
  return <div className="main2"><Card>{last ? <><Top t={`第 ${last.no} 节　${last.topic}：${last.known ? `${last.known} 人有成绩，${last.ok} 人掌握` : '暂无成绩'}`}><div className="key"><span><i className="p" />未掌握，低于 60%</span></div></Top><div className="scroll"><table><thead><tr><th className="l">学生</th>{V.map((l: Data) => <th key={l.id}><A to={to(l, 'check')}>第 {l.no} 节</A><small>{l.topic}</small></th>)}<th>掌握节数</th></tr></thead><tbody>{D.students.map((x: Data) => <tr key={x.id}><th><Who id={x.id} /></th>{V.map((l: Data) => <Cell key={l.id} r={x.each[l.id]} to={to(l, 'check')} weak={x.each[l.id] != null && !ok(x.each[l.id])} />)}<td><b>{Object.values<number | null>(x.each).filter(ok).length}</b> / {Object.keys(x.each).length} 节</td></tr>)}</tbody></table></div><Hint>计入上课后的课堂练习、课后练习，以及比赛中考查该知识点的题目。“–”表示暂无成绩。</Hint></> : <><h3>暂无已上的课</h3><Hint>完成第一节课后，此处显示每名学生的掌握情况。</Hint></>}</Card>
    <Card>{children}<h3 className="sub">重点关注</h3><ul className="rows">{stuck.map((x: Data) => <li key={x.id}><b><Who id={x.id} /></b><span className="x hint">连续 {x.streak} 节未掌握</span></li>)}{!stuck.length && <li>暂无连续两节未掌握的学生</li>}</ul>{lack.length > 0 && <><h3 className="sub">待补课</h3><ul className="rows">{lack.map((x: Data) => <li key={x.id}><b><Who id={x.id} /></b><span className="hint">{x.lacking.map((y: Data) => y.topic).join('、')}</span></li>)}</ul></>}</Card></div>
}
export const Course = ({ D }: { D: Data }) => <Card><Top t="课程进度"><A className="btn" to={link('lesson-new')}>添加课程</A></Top><div className="crs">{D.lessons.map((l: Data, i: number) => <A key={l.id} className={i === D.now ? 'n' : l.over ? '' : 'f'} to={to(l, l.over && i !== D.now ? 'check' : 'prep')}><span>{l.no}　{md(l.day)}</span><b>{l.topic}</b>{l.over && l.known > 0 && <><div className="meter"><i style={{ width: l.ok / l.known * 100 + '%' }} /></div><span>{l.ok} / {l.known} 人掌握</span></>}</A>)}</div></Card>

export const lessonNew = () => group()?.kind !== 'teach' ? <Nothing t="请在左侧选择授课班级" /> : <><Head t="安排课程" n="每行一节课，之后可以添加和修改" /><Card><Form on={async v => { await api('/api/lesson/add', { group: s.route.group, ...v }); go('home') }}><div className="fm"><label>第一节的日期<input type="date" name="first" defaultValue={s.R.today} required /></label><label>上课间隔，天<input type="number" name="every" min="1" max="90" defaultValue="7" /></label></div>
  <textarea name="text" rows={8} required placeholder={'前缀和\n二分答案\n2027-03-06 最短路'} aria-label="每节课讲的知识点" /><Hint>填写知识点的名称或常用别名。某节课的日期不同时，在行首写明日期，之后的课程从该日期顺延。已上的课可以补录。</Hint><div className="acts"><button className="btn go">加入课程</button></div></Form></Card></>

export async function lesson(id = '', tab = '') {
  if (group()?.kind !== 'teach') return <Nothing t="请在左侧选择授课班级" />
  if (!id) {
    const D = await api('/api/lessons' + query()), x = D.lessons[D.now]
    if (!x) return lessonNew()
    id = x.id; tab = TAB[Math.min(x.stage, 4)]!
  }
  if (!TAB.includes(tab)) tab = 'prep'
  const [x, W] = await Promise.all([api('/api/lesson' + query({ id })), ['class', 'home'].includes(tab) ? api('/api/works') : null])
  const known = x.students.filter((y: Data) => y.after != null), good = known.filter((y: Data) => ok(y.after)), View = VIEW[tab]!
  const f = { ...base(x), notes: [`${x.examples.filter((p: Data) => p.chosen).length} 道例题`, x.topic, x.class.length ? `${x.practice.problems.length} 道题` : '暂无成绩', x.assigned ? '已布置' : '分为两组', known.length ? `${good.length} / ${known.length} 人掌握` : '暂无成绩'] }
  return <><Head t={`第 ${x.no} 节　${x.topic}`} n={`${when(x.day)}上课，共 ${x.count} 节，${x.students.length} 人`}><span className="q">{x.previous && <A className="btn" to={to(x.previous, tab)}>上一节</A>}{x.next && <A className="btn" to={to(x.next, tab)}>下一节</A>}</span></Head>
    <Steps f={f} now={TAB.indexOf(tab)} /><View x={x} W={W} /></>
}
const save = (x: Data, fields: object) => change('/api/lesson/save', { group: s.route.group, id: x.id, fields })
/** 标记一个步骤做完了，然后转到下一步。 */
const Mark = ({ x, k, t, p, b = '标为已完成' }: { x: Data; k: string; t: string; p: string; b?: string }) => <Next t={x[k] ? '本步骤已完成' : t} p={!x[k] && p}><Btn go={!x[k]} on={async () => {
  await api('/api/lesson/save', { group: s.route.group, id: x.id, fields: { [k]: !x[k] } })
  const i = TAB.indexOf(s.route.args[1] || 'prep')
  if (!x[k] && i >= 0 && i < 4) go('lesson', x.id, TAB[i + 1]!); else await draw(true)
}}>{x[k] ? '标为未完成' : b}</Btn></Next>
const Linker = ({ x, k, t }: { x: Data; k: string; t: string }) => <Card><h3>{t}</h3><Hint>请在 OJ 上将练习创建为比赛，用 connect 取得成绩后在此选择。其中的题目均计入本节课的知识点。</Hint><div className="gl2">{x[k].map((i: string) => { const c = x.contests.find((c: Data) => c.id === i); return <span key={i} className="chip">{c ? <A to={link('contest', i)}>{c.title}</A> : i}<Lk on={() => save(x, { [k]: x[k].filter((y: string) => y !== i) })}>移除</Lk></span> })}
  <Choose label="选择比赛" hint="选择比赛" list={x.contests.filter((c: Data) => !x.class.includes(c.id) && !x.home.includes(c.id)).map((c: Data) => [c.id, `${begun(c.begin)}　${c.title}`])} on={v => save(x, { [k]: [...x[k], v] })} /></div></Card>
/** 例题的平均难度，练习按它上下浮动；例题都没有难度时是 0。 */
const usual = (x: Data) => { const L = x.examples.filter((p: Data) => p.difficulty); return L.length ? Math.round(L.reduce((a: number, p: Data) => a + p.difficulty, 0) / L.length) : 0 }
const near = (d: number, a: number, b: number) => d ? { min: Math.max(1, d + a), max: Math.max(1, Math.min(10, d + b)) } : {}
const source = (p: Data) => `${p.from}${p.difficulty ? `，难度 ${p.difficulty}` : ''}`

type Props = { x: Data; W: Data }
const VIEW: Record<string, (p: Props) => ReactNode> = {
  prep({ x }) {
    const b = x.previous, seen = x.students.filter((y: Data) => y.before != null), m = b ? b.missed : []
    return <><div className="two"><Card><h3>课前复习{b && '：' + b.topic}</h3>{!b ? <Hint>本节为第一节课，无需复习。</Hint> : !b.known ? <Hint>上一节课暂无成绩。</Hint> : m.length ? <><p className="mt"><b>{m.length}</b> 人未掌握：<People list={m} /></p><Hint>{m.length >= x.students.length / 2 ? '至少一半学生未掌握，建议课前重新讲解。' : '多数学生已掌握，可以课后单独辅导。'}</Hint></> : <Hint>有成绩的学生均已掌握，可以直接讲授新内容。</Hint>}</Card>
      <Card><h3>本节课</h3><Form key={x.topic + x.day} on={async v => { await api('/api/lesson/save', { group: s.route.group, id: x.id, fields: v }); await say('已保存') }}><div className="fm"><label>知识点<input type="text" name="topic" defaultValue={x.topic} list="at-topics" required /></label><label>日期<input type="date" name="day" defaultValue={x.day} required /></label></div><datalist id="at-topics">{x.names.map((t: string) => <option key={t}>{t}</option>)}</datalist><div className="acts"><button className="btn">保存</button><Lk on={async () => { await api('/api/lesson/remove', { group: s.route.group, id: x.id }); go('home') }}>删除本节课</Lk></div></Form>
        <Hint>{seen.length ? `上课前已考查，${seen.length} 人有成绩，${seen.filter((y: Data) => ok(y.before)).length} 人达到 60%。` : '上课前未考查，按新内容讲授。'}</Hint></Card></div>
      <Examples x={x} />
      <Mark x={x} k="prepared" t="完成备课" p="所选例题按难度从低到高列在「讲课」中。" /></>
  },
  teach({ x }) {
    const on = x.examples.filter((p: Data) => p.chosen)
    return <>{on.map((p: Data, i: number) => <Card key={p.id}><Top t={`例 ${i + 1}　${p.title}`}><span className="hint">{source(p)}</span></Top>{p.notes.length ? <><Hint>学生的常见错误：</Hint><ul className="rows">{p.notes.map((n: Data, j: number) => <li key={j}>{n.cause && <span className="tag w">{n.cause}</span>}<span className="grow">{n.summary}</span><A className="x" to={link('contest', p.contest, 'code', p.label, n.student)}>查看讲评</A></li>)}</ul></> : <Hint>{p.contest ? <>暂无已讲评的代码。<A to={link('contest', p.contest, 'code', p.label)}>讲评代码</A></> : '往届题目，学生未做过，可用于课堂练习。'}</Hint>}</Card>)}
      {!on.length && <Nothing t="未选择例题" p="在「备课」中选择例题后，此处列出学生的常见错误。" />}<Mark x={x} k="taught" t="完成讲课" p="下一步组织课堂练习。" /></>
  },
  class({ x, W }) {
    const P = x.practice, low = P.students.filter((y: Data) => !ok(y.rate)).length, make = !x.class.length && canPick(W) && W.can.contest
    return <>{make && <Maker id={`${s.route.group}/${x.id}/class`} W={W} head="课堂练习" hint="供学生在课堂上完成，取得成绩后在下方关联。" title={`${x.topic}课堂练习`} start={`${x.day > s.R.today ? x.day : s.R.today}T14:00`} hours={1} groups={[{ topic: x.topic, count: 2, ...near(usual(x), -1, 0) }]} />}<Linker x={x} k="class" t={make ? '关联已有的比赛' : '课堂练习'} />
      {P.students.length ? <Card><h3>{P.students.length - low} 人达标，{low} 人未达标</h3><div className="scroll"><table><thead><tr><th className="l">学生</th>{P.problems.map((p: Data) => <th key={p.contest + p.label}><A to={link('contest', p.contest, 'code', p.label)}>{p.label}</A><small>{p.title}</small></th>)}<th>得分率</th></tr></thead><tbody>{P.students.map((y: Data) => <tr key={y.id}><th><Who id={y.id} /></th>{y.cells.map((v: number | null | false, i: number) => <Score key={i} v={v} to={typeof v === 'number' && v < 1 ? link('contest', P.problems[i].contest, 'code', P.problems[i].label, y.id) : undefined} />)}<td><b className={ok(y.rate) ? '' : 'down'}>{pc(y.rate)}</b></td></tr>)}</tbody></table></div><Hint>按得分率从低到高排列。点击未满分的单元格，可讲评对应的代码。</Hint></Card> : x.class.length > 0 && <Nothing t="该练习中没有本班学生" />}
      <Mark x={x} k="reviewed" t="完成课堂讲评" p="下一步按课堂练习的结果分组布置课后练习。" /></>
  },
  home: Homework,
  check({ x }) {
    const known = x.students.filter((y: Data) => y.after != null), bad = known.filter((y: Data) => !ok(y.after)).map((y: Data) => y.id)
    return <>{known.length ? <Card><Top t={`${known.length} 人有成绩，${known.length - bad.length} 人掌握${x.topic}`}><Before a="上课前" b="现在" line="掌握线 60%" /></Top><div className="scroll"><table className="list"><thead><tr><th className="l">学生</th><th>得分率</th><th>上课前</th><th>现在</th><th>题数</th></tr></thead><tbody>{x.students.map((y: Data) => <tr key={y.id}><th><Who id={y.id} /></th><td className="w40"><Move a={y.before} b={y.after} /></td><td>{y.before == null ? '未考查' : pc(y.before)}</td><td><b className={y.after != null && !ok(y.after) ? 'down' : ''}>{y.after == null ? '暂无成绩' : pc(y.after)}</b></td><td>{y.count}</td></tr>)}</tbody></table></div><Hint>计入课堂练习、课后练习，以及上课后比赛中考查{x.topic}的题目。</Hint></Card> : <Nothing t="暂无成绩" p="关联课堂练习或课后练习，或后续比赛考查该知识点后，此处显示掌握情况。" />}
      {bad.length > 0 && <Next t={`${bad.length} 人未掌握`} p={<><People list={bad} />{x.next && `。已列入第 ${x.next.no} 节的课前复习。`}</>}>{x.next && <A className="btn" to={to(x.next, 'prep')}>查看第 {x.next.no} 节</A>}</Next>}<Linker x={x} k="home" t="课后练习的成绩" /></>
  },
}
/** 选择例题。连续勾选时以这里的选择为准，不等服务端返回。 */
function Examples({ x }: { x: Data }) {
  const [on, set] = useState(() => new Set<string>(x.examples.filter((p: Data) => p.chosen).map((p: Data) => p.id)))
  const turn = (id: string) => { const next = new Set(on); if (!next.delete(id)) next.add(id); set(next); void save(x, { examples: x.examples.map((p: Data) => p.id).filter((i: string) => next.has(i)) }) }
  return <Card><Top t={`例题：已选 ${on.size} 道`}><Copy text={`${x.topic} 3 道`} /></Top><Hint>列出已有比赛和往届题目中考查该知识点的题目。</Hint>{x.examples.length ? <ul className="rows">{x.examples.map((p: Data) => <li key={p.id}><label className="q"><input type="checkbox" checked={on.has(p.id)} onChange={() => turn(p.id)} /><b>{p.title}</b></label><span className="hint">{source(p)}</span><span className="x hint">{p.rate == null ? '学生未做过' : `班级平均 ${Math.round(p.rate * 100)} 分`}</span></li>)}</ul> : <p className="mt">暂无该知识点的题目。</p>}</Card>
}
/** 课后练习按课堂练习的得分率分为两组。 */
function Homework({ x, W }: Props) {
  const P = x.practice.students, d = usual(x), ready = canPick(W) && P.length > 0 && !x.assigned
  const groups = [[-2, -1], [0, 1]].map(([a, b]) => ({ topic: x.topic, count: 3, ...near(d, a!, b!) }))
  const kit = useKit(`${s.route.group}/${x.id}/home`, k => { if (ready) { k.W = W; ensure(k, groups) } }), k: Kit | null = ready ? kit : null
  const part = (t: string, list: string[], i: number) => <li><div className="grow"><p><b>{t}</b>　<span className="hint">{list.length} 人，{cond(groups[i]!)}</span></p><p className="mt">{list.length ? <People list={list} /> : '无'}</p>{k && <Shown k={k} i={i} W={W} />}</div>{k ? <PickButtons k={k} W={W} i={i} /> : <Copy text={cond(groups[i]!)} />}{k?.flow && k.at === i && <div className="full"><FlowBox k={k} /></div>}</li>
  return <>{P.length ? <Card><h3>按课堂练习的结果分组</h3>{k && <Where k={k} W={W} />}<ul className="rows">{part('巩固组', P.filter((y: Data) => !ok(y.rate)).map((y: Data) => y.id), 0)}{part('提高组', P.filter((y: Data) => ok(y.rate)).map((y: Data) => y.id), 1)}</ul>{!k && !x.assigned && <Nudge W={W} />}</Card> : <Nothing t="暂无课堂练习的成绩" p="关联课堂练习后，此处按得分率 60% 分为两组。" />}
    <Mark x={x} k="assigned" t="完成布置" p="在 OJ 上布置后，请标为已布置。" b="标为已布置" /><Linker x={x} k="home" t="课后练习的成绩" /></>
}
