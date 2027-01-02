// 学生与班级：建立班级和分组，调整成员。
import { A, Btn, Card, Form, Head, Hint, Icon, Kind, Next, Lk, Start, Top, useShared, Who } from './parts.tsx'
import { useState } from 'react'
import { act, api, at, change, type Data, draw, group, move, nm, paint, s, since, ymd } from './state.ts'

/** 从已有学生中选人，加入现在的班级。 */
export function join() { s.pick.students.clear(); Object.assign(s.pick, { to: s.route.group, leave: '', day: '', keep: true }); move(at('', 'class')) }
/** 调整一名学生的班级。 */
export function adjust(id: string) { s.pick.students.clear(); s.pick.students.add(id); Object.assign(s.pick, { to: '', leave: null, day: '', keep: true }); move(at(group()?.students.includes(id) ? s.route.group : '', 'class')) }
const pendingDay = (m: Data) => m.from > s.R.today ? `${ymd(m.from)} 加入` : m.to ? `${ymd(m.to)} 离开` : ''
const moving = () => ({ students: [...s.pick.students], day: s.pick.day || s.R.today, leave: s.pick.leave ?? s.route.group, to: s.pick.to === 'out' ? '' : s.pick.to })
const turn = (id: string) => { const { students } = s.pick; if (!students.delete(id)) students.add(id); paint(); void draw(true) }
function Pick({ id }: { id: string }) {
  useShared()
  return <span className="q"><input type="checkbox" checked={s.pick.students.has(id)} onChange={() => turn(id)} aria-label={`选择 ${nm(id)}`} /><Who id={id} /></span>
}

export async function roster() {
  const g = group(), { groups, students, members, undo } = s.R, { pick } = s, list: string[] = g ? [...g.students, ...students.filter((x: string) => !g.students.includes(x) && since(x, g.id))] : students
  pick.students.forEach(x => { if (!list.includes(x)) pick.students.delete(x) })
  const v = moving()
  let plan: Data = null
  if (pick.students.size && pick.to) try { plan = await api('/api/roster/plan', v) } catch (e) { plan = { errors: [(e as Error).message], lines: [(e as Error).message], go: [], stay: [] } }
  const every = list.every(x => pick.students.has(x)), name = (id: string) => groups.find((x: Data) => x.id === id)?.name
  const All = list.length > 0 && <Lk on={() => { list.forEach(x => every ? pick.students.delete(x) : pick.students.add(x)); return draw(true) }}>{every ? '取消全选' : '全选'}</Lk>
  const back = undo && <Next t="最近一次调整" p={undo.text}><Btn on={() => change('/api/roster/undo', { change: undo.id })}>撤销</Btn></Next>
  const form = pick.students.size ? <MoveForm v={v} plan={plan} /> : <Hint>{groups.length ? '勾选学生后，可以批量加入、调换或退出班级和分组。' : '请先新建班级或分组，再添加学生。'}</Hint>
  if (!g) return <><Head t="学生与班级" n={`${students.length} 名学生，${groups.length} 个班级和分组`}><A className="btn go" to={at('', 'class-new')}><Icon n="plus" />新建班级或分组</A></Head>{back}
    {groups.length > 0 && <Card><h3>班级和分组</h3><ul className="rows">{groups.map((x: Data) => <li key={x.id}><b className="name">{x.name}</b><Kind g={x} /><span>{x.students.length} 人</span><A className="btn" to={at(x.id, 'class')}>管理学生</A></li>)}</ul></Card>}
    {students.length ? <Card><Top t="调整班级">{All}</Top>{pick.to && !pick.students.size && name(pick.to) && <p className="warnb">请勾选要加入{name(pick.to)}的学生。</p>}<div className="scroll"><table className="list mx"><thead><tr><th className="l">学生</th>{groups.map((x: Data) => <th key={x.id}>{x.name}</th>)}</tr></thead><tbody>{list.map(id => <tr key={id}><th><Pick id={id} /></th>{groups.map((x: Data) => { const m = since(id, x.id), old = !m && members.find((m: Data) => m.student === id && m.group === x.id); return <td key={x.id}>{m ? <><Icon n="ok" />{pendingDay(m) && <span className="hint"> {pendingDay(m)}</span>}</> : old && <span className="hint">{ymd(old.to)} 离开</span>}</td> })}</tr>)}</tbody></table></div>{form}</Card> : <Start />}</>
  const gone = students.filter((x: string) => !since(x, g.id) && members.some((m: Data) => m.student === x && m.group === g.id))
  return <><Title g={g} empty={!members.some((m: Data) => m.group === g.id)} />{back}<Card><Top t="学生"><span className="q"><Btn on={join}>添加学生</Btn>{All}</span></Top>{list.length ? <><div className="scroll"><table className="list"><thead><tr><th className="l">学生</th><th className="l">加入</th><th className="l">同时所在</th></tr></thead><tbody>{list.map(id => { const m = since(id, g.id); return <tr key={id}><th><Pick id={id} /></th><td className="l">{ymd(m.from)}{pendingDay(m) && <> <span className="tag w">{m.to ? pendingDay(m) : '未到生效日期'}</span></>}</td><td className="l hint">{groups.filter((x: Data) => x !== g && x.students.includes(id)).map((x: Data) => x.name).join('、') || '–'}</td></tr> })}</tbody></table></div>{form}</> : <Hint>暂无学生。点击「添加学生」，从已有学生中勾选，可以多选。</Hint>}
    {gone.length > 0 && <Hint>已离开的学生：{gone.map((x: string, i: number) => <span key={x}>{i ? '、' : ''}<Who id={x} /></span>)}。在班期间的成绩仍计入当时的统计。</Hint>}</Card></>
}
function Title({ g, empty }: { g: Data; empty: boolean }) {
  const [edit, set] = useState(false)
  if (edit) return <Form className="hd q" on={async v => { await api('/api/roster/group', { id: g.id, name: v.name }); set(false); await draw(true) }}><input type="text" name="name" defaultValue={g.name} maxLength={30} required autoFocus aria-label="新名称" /><button className="btn go">保存</button><Btn on={() => set(false)}>取消</Btn></Form>
  return <Head t={<>{g.name} <Kind g={g} /></>} n={`${g.students.length} 人`}><span className="q"><Btn on={() => set(true)}>重命名</Btn>{empty && <Btn on={async () => { await api('/api/roster/group', { id: g.id, remove: true }); move(at('', 'class')) }}>删除</Btn>}</span></Head>
}
function MoveForm({ v, plan }: { v: Data; plan: Data }) {
  const { pick, R: { groups } } = s, set = (x: object) => { Object.assign(pick, x); void draw(true) }, can = plan && !plan.errors.length && plan.go.length + plan.stay.length > 0
  return <><div className="mvb"><b>调整班级，已选 {v.students.length} 人：{v.students.map(nm).join('、')}</b><label>离开<select value={v.leave} onChange={e => { const leave = e.target.value; set({ leave, ...(pick.to === leave || !leave && pick.to === 'out' ? { to: '' } : {}) }) }}><option value="">不离开，保留现有班级和分组</option>{groups.map((x: Data) => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
    <label>加入<select value={pick.to} onChange={e => set({ to: e.target.value })}><option value="">请选择</option>{groups.filter((x: Data) => x.id !== v.leave).map((x: Data) => <option key={x.id} value={x.id}>{x.name}</option>)}{v.leave && <option value="out">不加入，仅退出</option>}</select></label><label>生效日期<input type="date" value={v.day} onChange={e => { if (e.target.value) set({ day: e.target.value }) }} /></label></div>
    {plan && <><div className="warnb"><b>{plan.errors.length ? '无法调整' : '调整内容'}</b><ul>{plan.lines.map((t: string, i: number) => <li key={i}>· {t}</li>)}{can && <li>· 历史成绩、讲评和弱点均保留，历史统计不变</li>}</ul></div>{can && <div className="acts"><Btn go on={() => act(async () => { await api('/api/roster/move', v); pick.students.clear(); Object.assign(pick, { to: '', leave: null }); await draw() })}>确认调整</Btn><Btn on={() => { pick.students.clear(); set({ to: '' }) }}>取消</Btn><span className="hint">确认后可以撤销。</span></div>}</>}</>
}
export const classNew = () => <><Head t="新建班级或分组" n="数量不限，可随时重命名" /><Card><Form on={async v => { const r = await api('/api/roster/group', v); move(at(r.group.id, 'class')) }}><div className="fm"><label>名称<input type="text" name="name" maxLength={30} required placeholder="例如 周六普及班" /></label><label>类型<select name="kind"><option value="teach">授课</option><option value="prep">备赛</option><option value="day">日常</option></select></label></div><div className="acts"><button className="btn go">新建并添加学生</button></div></Form></Card></>
