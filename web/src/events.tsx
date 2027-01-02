// 目标赛事：赛事列表、差距、奖项参考、训练单、往届题目、考纲。
import { useState, type ReactNode } from 'react'
import { A, Acts, Btn, Card, Form, GoalRows, Goals, Head, Hint, Icon, Lk, Nothing, Tabs, Top } from './parts.tsx'
import { api, change, type Data, days, go, link, nm, pc, query, s, say, self, ymd } from './state.ts'

export const GoalCard = ({ A: aim, E }: { A: Data; E: Data }) => <Card><h3>我的目标</h3>{!aim.chosen.length && <Hint>选择目标赛事后，此处显示与目标的差距和优先训练的知识点。</Hint>}<Goals E={E} chosen={aim.chosen} /><GoalRows aim={aim} id={s.R.me.id} /></Card>
export async function events() {
  const [aim, E] = await Promise.all([self() && s.contests.length ? api('/api/goals') : null, api('/api/events')])
  return <><Head t="目标赛事" n={self() ? '数量不限，可选择多个作为目标' : '数量不限，班级、分组和学生均可选择多个目标'}><A className="btn go" to={link('event-new')}><Icon n="plus" />新建赛事</A></Head>{aim && E.events.length > 0 && <GoalCard A={aim} E={E} />}{E.events.length ? <List E={E} /> : <Nothing t="暂无赛事" p="可以建立任意赛事，例如校赛、市赛、省选、夏令营选拔。仅名称为必填项。" />}</>
}
function List({ E }: { E: Data }) {
  const [find, set] = useState(s.find), put = (x: object) => set(s.find = { ...find, ...x }), q = find.text.trim().toLowerCase()
  const L: Data[] = E.events.filter((e: Data) => e.archived === find.archived && (!find.category || e.category === find.category) && (e.name + e.category).toLowerCase().includes(q)).sort((a: Data, b: Data) => (a.date || '9').localeCompare(b.date || '9'))
  const data = (e: Data) => [e.count.papers && `往届 ${e.count.papers} 道`, e.count.outline && '考纲', e.count.lines && '分数线'].filter(Boolean).join('、')
  return <Card><div className="set"><input type="text" className="find" value={find.text} placeholder="搜索赛事" aria-label="搜索赛事" onChange={e => put({ text: e.target.value })} /><select aria-label="分类" value={find.category} onChange={e => put({ category: e.target.value })}><option value="">全部分类</option>{[...new Set<string>(E.events.map((e: Data) => e.category).filter(Boolean))].map(c => <option key={c}>{c}</option>)}</select><label><input type="checkbox" checked={find.archived} onChange={e => put({ archived: e.target.checked })} />显示已归档</label></div>
    {L.length ? <div className="scroll"><table className="list"><thead><tr><th className="l">赛事</th><th className="l">比赛日</th><th className="l">参加对象</th><th className="l">资料</th><th /></tr></thead><tbody>{L.map(e => <tr key={e.id}><th><A to={link('event', e.id, e.count.papers ? 'compare' : 'info')}>{e.name}</A><small>{[e.category, e.scoring === 'points' ? '按得分' : '按过题数'].filter(Boolean).join('，')}</small></th><td className="l">{e.date ? <>{ymd(e.date)}{e.date > E.today && <span className="hint"> 还有 {days(E.today, e.date)} 天</span>}</> : <span className="hint">未设置</span>}</td><td className="l">{[...e.groups, e.students ? `${e.students} 人自选` : ''].filter(Boolean).join('、') || '–'}</td><td className="l hint">{data(e) || '未录入'}</td><td><A className="btn" to={link('event-new', e.id)}>复制</A></td></tr>)}</tbody></table></div> : <Hint>未找到符合条件的赛事。</Hint>}</Card>
}

/** 一个赛事的基本信息，新建和修改时共用。 */
const Fields = ({ e, all }: { e: Data; all: Data[] }) => <><div className="fm"><label>名称<input type="text" name="name" defaultValue={e.name} maxLength={30} required placeholder="例如 校赛、省选、夏令营选拔" /></label><label>分类<input type="text" name="category" defaultValue={e.category} maxLength={12} list="at-cats" placeholder="自定义，例如 校内" /></label><label>计分方式<select name="scoring" defaultValue={e.scoring || 'points'}><option value="points">按得分，有部分分</option><option value="solved">按过题数，没有部分分</option></select></label><label>比赛日<input type="date" name="date" defaultValue={e.date || ''} /></label><label>题数<input type="number" name="problems" min="1" max="50" defaultValue={e.problems ?? ''} /></label><label>每题满分<input type="number" name="full" min="1" defaultValue={e.full ?? ''} placeholder="默认 100" /></label><label>时长，小时<input type="number" name="hours" min="0.5" step="0.5" defaultValue={e.hours ?? ''} /></label></div>
  <datalist id="at-cats">{[...new Set([...all.map(x => x.category), '全国', '省市', '校内', '选拔', 'XCPC'].filter(Boolean))].map(c => <option key={c}>{c}</option>)}</datalist></>
const save = async (v: object, id?: string, copy?: string) => { const r = await api('/api/event/save', { fields: v, id, copy }); if (id) await say('已保存'); else go('event', r.id, copy ? 'compare' : 'papers') }
export async function eventNew(from = '') {
  const E = await api('/api/events'), copy = E.events.find((e: Data) => e.id === from), e = copy ? { ...copy, name: copy.name + ' 副本' } : from[0] === 't' && E.templates[+from.slice(1)] || {}
  return <><Head t="新建赛事" n={copy ? `复制自${copy.name}，包含往届题目、考纲和分数线` : '仅名称为必填项'} /><Card><div className="fm"><label>创建方式<select value={from} onChange={x => go('event-new', ...(x.target.value ? [x.target.value] : []))}><option value="">空白赛事</option><optgroup label="模板，仅包含赛制">{E.templates.map((x: Data, i: number) => <option key={i} value={'t' + i}>{x.name}</option>)}</optgroup>{E.events.length > 0 && <optgroup label="复制">{E.events.map((x: Data) => <option key={x.id} value={x.id}>{x.name}</option>)}</optgroup>}</select></label></div>
    <Form on={v => save(v, undefined, copy?.id)}><Fields e={e} all={E.events} /><div className="acts"><button className="btn go">新建赛事</button><span className="hint">往届题目、考纲和分数线可在新建后录入，均为选填。</span></div></Form></Card></>
}

const STATE: Record<string, [string, string]> = { ok: ['达到', 'up'], gap: ['有差距', 'down'], low: ['难度不足', 'w'], no: ['未练习', ''] }
type Props = { e: Data; D: Data; all: Data; name: string; years: string[]; unit: string }
export async function event(id = '', tab = 'compare', student = '') {
  if (!VIEW[tab]) tab = 'compare'
  const [D, all] = await Promise.all([api('/api/event' + query({ id, student })), api('/api/events')]), e = D.event, past = D.compare.filter((x: Data) => x.past)
  const to = (k: string, who = student) => link('event', id, k, ...(who ? [who] : [])), View = VIEW[tab]!
  const note: Record<string, string> = { compare: past.length ? `${past.length} 个知识点，达到 ${past.filter((x: Data) => x.state === 'ok').length} 个` : '暂无往届题目', award: D.estimate.missing.length ? '数据不足' : `把握${D.estimate.sure}`, train: D.training.length ? `优先：${D.training.slice(0, 2).map((x: Data) => x.topic).join('、')}` : '无需补弱', papers: `${e.papers.length} 道`, outline: e.outline.length ? `${e.outline.length} 个知识点` : '未录入', info: [e.problems && `${e.problems} 题`, e.hours && `${e.hours} 小时`].filter(Boolean).join('，') || '选填' }
  return <><Head t={<>{e.name}{e.archived && <> <span className="tag">已归档</span></>}</>} n={[e.category, all.scoring[e.scoring], e.date && `${ymd(e.date)} 比赛`].filter(Boolean).join('，')}>{D.people.length > 0 && !self() && <select aria-label="选择学生" value={student} onChange={x => go('event', id, tab, ...(x.target.value ? [x.target.value] : []))}><option value="">全体学生</option>{D.people.map((x: string) => <option key={x} value={x}>{nm(x)}</option>)}</select>}</Head>
    <Tabs now={tab} list={[['compare', '差距'], ['award', '奖项参考'], ['train', '训练单'], ['papers', '往届题目'], ['outline', '考纲'], ['info', '基本信息']].map(([k, t]) => [k!, t, note[k!], to(k!)])} />
    <View e={e} D={D} all={all} name={self() ? '我' : student ? nm(student) : '全体学生'} years={[...new Set<string>(e.papers.map((p: Data) => p.year))]} unit={e.scoring === 'points' ? '分' : '题'} /></>
}
/** 粘贴多行录入。没录进去的几行留在输入框里。 */
function Paste({ e, kind, t = '录入', hint, example }: { e: Data; kind: string; t?: string; hint: string; example: string }) {
  const [text, set] = useState('')
  return <Card><h3>{t}</h3><Hint>{hint}</Hint><Form on={async () => {
    const r = await api('/api/event/paste', { id: e.id, kind, text })
    set(r.bad.map((b: string[]) => b[0]).join('\n'))
    await say([r.added && `加入 ${r.added} 条`, r.updated && `更新 ${r.updated} 条`, r.bad.length && `${r.bad.length} 条未录入，已保留在输入框中：${r.bad.slice(0, 3).map((b: string[]) => `${b[0]}（${b[1]}）`).join('；')}`].filter(Boolean).join('；') || '未填写内容', true)
  }}><textarea rows={4} placeholder={example} aria-label={t} value={text} onChange={x => set(x.target.value)} /><div className="acts"><button className="btn go">加入</button></div></Form></Card>
}
const Drop = ({ e, kind, i }: { e: Data; kind: string; i: number }) => <Lk on={() => change('/api/event/drop', { id: e.id, kind, index: i })}>删除</Lk>
const VIEW: Record<string, (p: Props) => ReactNode> = {
  compare({ e, D, name, years }) {
    if (!D.compare.length) return <Nothing t="资料不足，无法比较" p="请先录入往届题目或考纲。"><A className="btn" to={link('event', e.id, 'papers')}>录入往届题目</A></Nothing>
    const state = Object.fromEntries(D.compare.map((x: Data) => [x.topic, x.state])), worst = (p: Data) => ['no', 'low', 'gap', 'ok'].find(k => p.topics.some((t: string) => state[t] === k)), rate = e.scoring === 'points' ? '得分率' : '过题率'
    return <>{years.length > 0 && <Card><Top t={`${name}与往届题目的差距`}><div className="key">{[['达到', '--ok'], ['有差距', '--bad'], ['难度不足或未练习', '--dot']].map(([t, c]) => <span key={t}><i style={{ background: `var(${c})` }} />{t}</span>)}</div></Top><div className="scroll"><table><tbody>{years.map(y => <tr key={y}><th>{y}</th>{e.papers.filter((p: Data) => p.year === y).map((p: Data) => <td key={p.label} className={'pb ' + worst(p)}><b>{p.label} {p.title}</b><small>{p.topics.join('、')}，难度 {p.difficulty}{p.passed != null && `，正赛 ${p.passed}% 通过`}</small></td>)}</tr>)}</tbody></table></div></Card>}
      <Card><h3>各知识点的差距</h3><div className="scroll"><table className="list"><thead><tr><th className="l">知识点</th><th>往届考查</th><th>赛事难度</th><th>已掌握难度</th><th>{rate}</th><th className="l">差距</th></tr></thead><tbody>{D.compare.map((x: Data) => <tr key={x.topic}><th>{x.topic}{x.outside && <small>考纲外</small>}</th><td>{x.past ? x.past + ' 次' : '仅考纲'}</td><td>{x.level}</td><td>{x.steady || '–'}</td><td>{pc(x.rate)}</td><td className="l"><span className={'tag ' + STATE[x.state]![1]}>{STATE[x.state]![0]}</span></td></tr>)}</tbody></table></div><Hint>{rate}按难度不低于赛事难度减 1 的题目计算，未填写难度的题目一并计入，满 60% 为“达到”。{e.scoring === 'solved' && '满分计为过题。'}</Hint></Card></>
  },
  award({ e, D, name, unit }) {
    const F = D.estimate, bars = Object.keys(F.bars), mean = (y: string, a: string) => { const v: number[] = e.lines.filter((l: Data) => l.year === y && l.award === a).map((l: Data) => l.value); return v.length ? Math.round(v.reduce((x, y) => x + y) / v.length) : '–' }
    return <>{F.missing.length ? <Card><h3>数据不足，暂不提供参考</h3><Hint>缺少以下数据：</Hint><ul className="rows">{F.missing.map((m: string) => <li key={m}>{m}</li>)}</ul></Card>
      : <Card><div className="nums"><div><b>{Math.round(F.low)}–{Math.round(F.high)}</b><span>{name}估计{unit}数</span></div>{bars.map(a => <div key={a}><b>{Math.round(F.bars[a])}</b><span>{a}线，各年平均</span></div>)}<div><b>{F.sure}</b><span>把握</span></div></div><div className="scroll"><table className="list"><thead><tr><th className="l">年份或赛站</th><th>估计</th><th>范围</th>{bars.map(a => <th key={a}>{a}线</th>)}</tr></thead><tbody>{F.years.map((y: Data) => <tr key={y.year}><th>{y.year}</th><td><b>{Math.round(y.value * 10) / 10}</b></td><td>{Math.round(y.low)}–{Math.round(y.high)}</td>{bars.map(a => <td key={a}>{mean(y.year, a)}</td>)}</tr>)}</tbody></table></div><Hint>每道往届题目依据同知识点、难度相近题目的得分率估计；缺少此类题目时，仅依据难度相近的题目，并放宽范围。未计入考场发挥和各地名额变化，仅供参考。</Hint></Card>}
      <Paste e={e} kind="lines" t="录入分数线" hint={`分数线，每行一条：年份或赛站、地区、奖项、${unit}数，以空格或逗号分隔，也可从表格粘贴。`} example={e.scoring === 'points' ? '2025 本省 一等 分数' : '2025西安 全国 银牌 题数'} />
      {e.lines.length > 0 && <Card><h3>已录入 {e.lines.length} 条</h3><ul className="rows">{e.lines.map((l: Data, i: number) => <li key={i}><b>{l.year}</b><span>{l.region}</span><span>{l.award}</span><span>{l.value}</span><span className="x"><Drop e={e} kind="lines" i={i} /></span></li>)}</ul></Card>}</>
  },
  train: ({ e, D, name, unit }) => <Card><h3>{name}的训练单</h3><Hint>{e.papers.length ? '按往届题目估计的丢分从多到少排列。训练难度从已掌握难度逐级提高到赛事难度。' : '暂无往届题目，按弱点列出。'}</Hint>{D.training.length ? <ol className="rows">{D.training.map((x: Data, i: number) => <li key={x.topic}><b>{i + 1}</b><b>{x.topic}</b><span className="hint">{x.to ? `难度 ${x.from && x.from < x.to ? x.from + '–' : ''}${x.to}` : ''}</span><span className="x hint">{x.lost == null ? `得分率 ${pc(x.rate)}` : `平均每年约丢 ${x.lost < 10 ? x.lost.toFixed(1) : Math.round(x.lost)} ${unit}`}</span></li>)}</ol> : <p className="mt">{e.papers.length ? '往届题目的知识点均已达到。' : '无明显弱点。'}</p>}</Card>,
  papers: ({ e }) => <><Paste e={e} kind="papers" hint="每行一道：年份或赛站、题号、题名、知识点、难度（1–10），正赛通过率选填。以空格或逗号分隔，也可从表格粘贴。多个知识点以顿号分隔。年份和题号相同时更新原有记录。仅录入索引，不包含题面和数据。" example="2025 A 题名 模拟、字符串 3" />
    {e.papers.length > 0 && <Card><h3>已录入 {e.papers.length} 道</h3><div className="scroll"><table className="list"><thead><tr><th className="l">年份或赛站</th><th className="l">题目</th><th className="l">知识点</th><th>难度</th><th>正赛通过率</th><th /></tr></thead><tbody>{e.papers.map((p: Data, i: number) => <tr key={i}><td className="l">{p.year}</td><th>{p.label} {p.title}</th><td className="l">{p.topics.join('、')}</td><td>{p.difficulty}</td><td>{p.passed == null ? '–' : p.passed + '%'}</td><td><Drop e={e} kind="papers" i={i} /></td></tr>)}</tbody></table></div></Card>}</>,
  outline: ({ e }) => <><Paste e={e} kind="outline" hint="每行一个：知识点、难度（1–10）。考纲包含而往届未考查的知识点同样列入差距。" example="队列 3" />{e.outline.length > 0 && <Card><h3>已录入 {e.outline.length} 个知识点</h3><ul className="olx">{e.outline.map((x: Data, i: number) => <li key={i}>{x.topic} <span className="hint">难度 {x.difficulty}</span><Drop e={e} kind="outline" i={i} /></li>)}</ul></Card>}</>,
  info({ e, all }) {
    const used = all.events.find((x: Data) => x.id === e.id)
    return <><Card><Form on={v => save(v, e.id)}><Fields e={e} all={all.events} /><div className="acts"><button className="btn go">保存</button></div></Form></Card><Card><Acts><A className="btn" to={link('event-new', e.id)}>复制赛事</A><Btn on={() => change('/api/event/state', { id: e.id, archived: !e.archived })}>{e.archived ? '取消归档' : '归档'}</Btn>{!used.groups.length && !used.students && <Btn on={async () => { await api('/api/event/state', { id: e.id, remove: true }); go('events') }}>删除</Btn>}<span className="hint">归档后不再列入可选目标，资料仍然保留。</span></Acts></Card></>
  },
}
