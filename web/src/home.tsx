// 首页：全部班级的待办，或者一个班级、分组走到哪一步。
import type { ReactNode } from 'react'
import { A, Card, Goals, Gain, Head, Hero, Hint, Icon, Kind, Next, Nothing, Btn, Spark, Start, Todo, Trend, Waiting, Who, Gap, Bar, Lines, type Task } from './parts.tsx'
import { join } from './roster.tsx'
import { five, Road, tasks } from './rounds.tsx'
import { Course, lessonFive, lessonTasks, Mastery } from './lessons.tsx'
import { api, at, type Data, days, group, link, md, pc, query, s, when } from './state.ts'

/** 每名学生离目标多远，按目标分开列。 */
export function Distance({ far, E }: { far: Data; E: Data }) {
  const ok = far.students.filter((x: Data) => x.gap != null), hit = ok.filter((x: Data) => x.gap <= 0).length
  const events: string[] = [...new Set<string>(far.students.map((x: Data) => x.event))]
  return <Card><div className="ch"><h3>{ok.length ? `${ok.length} 人有数据，${hit} 人预计达到目标线` : '数据不足，暂不估计奖项'}</h3>{ok.length > 0 && <div className="key"><span><i style={{ background: 'var(--blue)', opacity: .35 }} />估计得分的范围</span><span><i className="bar" />目标线</span></div>}</div>
    <div className="bd">{events.map(i => {
      const list = far.students.filter((x: Data) => x.event === i), axis = list.find((x: Data) => x.gap != null) || list[0], e = axis.estimate
      return [<p key={i} className="oth"><b><A to={link('event', i, 'compare')}>{E.events.find((x: Data) => x.id === i)?.name}</A></b></p>,
        !e.missing.length && Object.keys(e.bars).length > 0 && <div key={i + 'x'} className="ax"><span /><Lines e={e} /><span>与目标之差</span><span>优先训练</span></div>,
        ...list.map((x: Data) => <div key={i + x.id}><b><Who id={x.id} /></b><Bar f={x} /><Gap f={x} /><span className="p">{x.training[0] ? x.training[0].topic : <span className="hint">无需补弱</span>}</span></div>)]
    })}</div><Hint>得分依据往届题目估计，仅供参考。</Hint></Card>
}

export async function home() {
  const g = group(), flow = g && g.kind !== 'teach'
  const [T, E, D] = await Promise.all([api('/api/track' + query()), api('/api/events'), g ? flow ? api('/api/round' + query()) : null : api('/api/today')])
  /** 一个班级或分组的目标，写成一句话。 */
  const aims = (id: string) => (E.goals[id] || []).map((i: string) => { const e = E.events.find((e: Data) => e.id === i); return e.name + (e.date > s.R.today ? ` 还有 ${days(s.R.today, e.date)} 天` : '') }).join('，')
  const fall = T.students.filter((t: Data) => t.trend < 0).sort((a: Data, b: Data) => a.change - b.change)
  const falling = <ul className="rows">{fall.map((t: Data) => <li key={t.id}><b><Who id={t.id} /></b><Trend x={-1} /><span className="x"><Spark t={t} /></span><Gain x={t.change} /></li>)}{!fall.length && <li>{T.contests.length < 4 ? '不足 4 场比赛，暂不计算变化' : '暂无明显退步的学生'}</li>}</ul>
  const care = <Card><h3>重点关注</h3>{falling}</Card>
  if (!T.contests.length) return <><Head t={g ? g.name : '首页'} /><Start /></>
  if (!g) return <Hub T={T} D={D} aims={aims} care={care} />

  const size: number = g.students.length, aim = aims(g.id), title = <>{g.name} <Kind g={g} /></>
  const add = !size && <Next t="暂无学生" p="请从已有学生中选择，历史成绩会一并保留。"><Btn go on={join}>添加学生</Btn></Next>
  const far = E.goals[g.id] && size ? await api('/api/goals' + query()) : null
  const goal = <Card><h3>{g.kind === 'teach' ? '班级' : '分组'}目标</h3>{!far && <Hint>选择目标赛事后，此处显示每名学生与目标的差距和优先训练的知识点。</Hint>}<Goals E={E} chosen={E.goals[g.id] || []} /></Card>
  const gaps = far && <Distance far={far} E={E} />
  if (g.kind === 'teach' && size) {
    const L = await api('/api/lessons' + query()), x = L.lessons[L.now]
    if (!x) return <><Head t={title} n={`${size} 人${aim ? '，' + aim : ''}`} /><Next t="安排课程" p="填写每节课的知识点后，可按步骤备课、讲课，并查看每名学生的掌握情况。"><A className="btn go" to={link('lesson-new')}>安排课程</A></Next><div className="main2">{gaps || goal}{care}</div>{far && goal}</>
    const K = lessonTasks(L), now = K.findIndex(k => !k.done), e = L.event
    const k = K[now] || { title: '查看掌握情况', note: x.stage > 4 ? '本节课的步骤已全部完成' : '取得课后练习的成绩后，请关联到本节课', to: link('lesson', x.id, 'check'), act: '查看' }
    return <><Hero t={g.name} day={<>第 <b>{x.no}</b> 节，共 {L.lessons.length} 节，{when(x.day)}上课，<b>{size}</b> 人</>} what={'当前待办：' + k.title} note={k.note} to={k.to} act={k.act} f={lessonFive(x)} />
      <Mastery D={L}><Todo t="待办事项" list={K} now={now} /></Mastery><Course D={L} />
      {e && e.need > 0 && <Next t={`课程覆盖了${e.name}的 ${e.need - e.left.length} / ${e.need} 个往届知识点`} p={e.left.length ? `未排入课程：${e.left.join('、')}` : '已全部排入课程'} />}{gaps}{goal}</>
  }

  const r = flow && D.round
  if (!r) return <><Head t={title} n={`${size} 人${aim ? '，' + aim : ''}`} /><Waiting list={T.pending} />{add}{flow && size > 0 && <Nothing t="暂无成员参加过比赛" p="成员参加首场比赛后，从该场比赛开始安排讲评和补弱。" />}<div className="main2">{gaps || goal}{care}</div>{far && goal}</>
  const K = tasks(r), now = K.findIndex(k => !k.done), k = K[now]
  const train = new Map<string, string>(r.fixes.flatMap((f: Data) => f.students.map((x: string) => [x, f.topic])).reverse())
  const plan = g.kind === 'prep' && far ? await api('/api/plan' + query()) : null
  return <><Hero t={g.name} day={<>{aim || (g.kind === 'prep' ? '未选择目标赛事' : <>已有 <b>{r.count}</b> 场比赛</>)}，<b>{size}</b> 人</>} f={five(r, g)}
    what={k ? '当前待办：' + k.title : `下一场比赛：${md(r.next_day)}`} note={k ? k.note : '本轮待办已完成。下一场比赛结束后，请用 connect 取得成绩，查看再测结果。'} to={k ? k.to : link('contest', r.contest.id, 'retest')} act={k ? k.act : '查看再测安排'} />{add}
    <div className="main2">{gaps || (g.kind === 'prep' ? goal : <Card><div className="ch"><h3>学生情况</h3><A to={link('students')}>查看各场比赛</A></div><div className="scroll"><table className="list"><thead><tr><th className="l">学生</th><th>{r.contest.title}</th><th>与平均之差</th><th>变化</th><th /><th className="l">优先训练</th></tr></thead><tbody>{T.students.map((t: Data) => {
      const c = t.contests.find((c: Data) => c.id === r.contest.id)
      return <tr key={t.id}><th><Who id={t.id} /></th><td>{c ? pc(c.rate) : '未参加'}</td><td>{c ? <Gain x={c.gap} /> : '–'}</td><td><Spark t={t} /></td><td><Trend x={t.trend} /></td><td className="l">{train.get(t.id) || <span className="hint">无明显弱点</span>}</td></tr>
    })}</tbody></table></div></Card>)}
      <Card><Todo t="待办事项" list={K} now={now} /><h3 className="sub">重点关注</h3>{falling}</Card></div>
    {plan && <Road P={plan} r={r} />}{(far || g.kind === 'day') && goal}</>
}

/** 全部班级和分组今天先做什么。 */
function Hub({ T, D, aims, care }: { T: Data; D: Data; aims: (id: string) => string; care: ReactNode }) {
  const { groups, students, today } = s.R, both = students.filter((x: string) => groups.filter((g: Data) => g.students.includes(x)).length > 1).length
  const rows = groups.map((g: Data) => {
    const r = D.rounds[g.id], L = D.lessons[g.id], x = L?.lessons[L.now]
    // 待办里的链接要指向这个班级
    const K: Task[] = (r ? tasks(r).slice(1) : x ? lessonTasks(L) : []).map(k => ({ ...k, to: k.to.replace(/^[^/]*/, g.id) })), left = K.filter(k => !k.done), k = left[0], goal = aims(g.id)
    const [t, p, to, act] = !g.students.length ? ['添加学生', '暂无学生', at(g.id, 'class'), '添加学生'] : g.kind === 'teach' && !x ? ['安排课程', '填写每节课的知识点', at(g.id, 'lesson-new'), '安排课程']
      : g.kind !== 'teach' && !r ? ['暂无成员参加过比赛', '', at(g.id, 'home'), '查看'] : k ? [k.title, k.note + (left.length > 1 ? `${k.note ? '。' : ''}另有 ${left.length - 1} 项待办` : ''), k.to, k.act]
        : [x ? '查看掌握情况' : `下一场比赛：${md(r.next_day)}`, x ? `第 ${x.no} 节　${x.topic}` : '本轮待办已完成', at(g.id, 'home'), '查看']
    return <li key={g.id}><div><h3><A to={at(g.id, 'home')}>{g.name}</A><Kind g={g} /></h3><Hint>{g.students.length} 人{x ? `，第 ${x.no} 节，共 ${L.lessons.length} 节，${when(x.day)}上课` : ''}{goal && '，' + goal}</Hint></div><div><b>{t}</b><Hint>{p}</Hint></div><A className="btn" to={to}>{act}</A></li>
  })
  return <><Head t="首页" n={`${md(today)}，${groups.length} 个班级和分组，${students.length} 名学生${both ? `，其中 ${both} 人同时属于两个以上` : ''}`}><A className="btn" to={link('class-new')}><Icon n="plus" />新建班级或分组</A></Head><Waiting list={T.pending} />
    <div className="main2"><Card><h3>各班级和分组的待办</h3>{groups.length ? <ul className="hb">{rows}</ul> : <Hint>建立班级或分组后，可分别查看成绩、目标和待办事项。</Hint>}</Card>{care}</div></>
}
