// 备赛和日常训练的一轮：训练、比赛、讲评、补弱、再测。
import { A, Btn, Card, Copy, Hint, Icon, Lk, Next, Nothing, People, type Five, type Task, Top, Who } from './parts.tsx'
import { Maker, PickButtons, Shown, Where, FlowBox, useKit, Nudge } from './works.tsx'
import { canPick, ensure, type Kit } from './kits.ts'
import { change, type Data, days, level, link, md, pc, s } from './state.ts'

export const TAB = ['train', 'scores', 'code', 'fix', 'retest']
export function tasks(r: Data): Task[] {
  const c = r.contest.id, p = r.hard.find((p: Data) => !p.reviewed), left = r.fixes.filter((f: Data) => !f.assigned)
  return [
    { done: !r.unconfirmed, title: r.unconfirmed ? `确认 ${r.unconfirmed} 道题的知识点` : '题目的知识点已全部确认', note: '确认后计入弱点和差距', to: link('contest', c, 'topics'), act: '确认知识点' },
    { done: !p, title: p ? `讲评 ${p.label} ${p.title}` : '难题已全部讲评', note: p ? `全体平均 ${Math.round(p.average * 100)} 分，建议在课上结合代码讲评` : '', to: link('contest', c, 'code', ...(p ? [p.label] : [])), act: '讲评代码' },
    { done: !left.length, title: left.length ? `布置 ${left.length} 组补弱练习` : r.fixes.length ? '补弱练习已全部布置' : '无需补弱', note: left.slice(0, 2).map((f: Data) => `${f.topic} ${f.students.length} 人`).join('，') + (left.length > 2 ? '等' : ''), to: link('contest', c, 'fix'), act: '布置练习' },
  ]
}
export function five(r: Data, g: Data): Five {
  const seen = r.hard.filter((p: Data) => p.reviewed).length
  return {
    title: `第 ${r.no} ${g.kind === 'prep' ? '轮' : '场'}`, names: ['训练', g.kind === 'prep' ? '模拟考' : '比赛', '讲评', '补弱', '再测'], to: TAB.map(t => link('contest', r.contest.id, t)), now: r.stage,
    notes: [!r.previous ? '首场摸底' : r.trained.length ? `${r.trained.length} 个知识点` : '未布置', r.contest.title, r.hard.length ? `难题 ${seen} / ${r.hard.length}` : '无难题', r.fixes.length ? `${r.fixes.length} 个知识点` : '无需补弱', r.next ? r.next.title : md(r.next_day)],
    // 以前的几轮已经过去了，没讲评完、没布置过的不打勾
    done: j => r.last ? j < r.stage : j === 2 ? seen === r.hard.length : j === 0 ? r.trained.length > 0 : j > 2 ? r.fixes.length > 0 : true,
  }
}

/** 从现在到比赛：能排几轮，先补哪些。 */
export function Road({ P, r }: { P: Data; r: Data }) {
  const e = P.event, every: number = r.every, today = s.R.today, day = (n: number) => new Date(Date.parse(r.next_day) + (n - 1) * every * 864e5).toISOString().slice(0, 10)
  const title = <Top t={`从现在到${e.name}`}><div className="set"><label>每轮 <select value={every} onChange={x => void setEvery(x.target.value)}>{[...new Set([1, 7, 14, 21, 28, every])].sort((a, b) => a - b).map(n => <option key={n} value={n}>{n % 7 ? n + ' 天' : n / 7 + ' 周'}</option>)}</select></label></div></Top>
  if (!e.date || e.date <= today) return <Card>{title}<Hint>{e.date ? '比赛日已过' : '未设置比赛日'}。<A to={link('event', e.id, 'info')}>填写比赛日</A>后，此处显示剩余轮数和各轮的补弱内容。</Hint></Card>
  const N = Math.max(0, Math.floor(days(r.next_day, e.date) / every) + (r.next_day < e.date ? 1 : 0)), L = P.topics, z = Math.min(P.years, Math.floor(N / 3)), a = Math.min(Math.ceil(L.length / 2), N - z), b = N - a - z, n0 = r.count + 1
  const span = (from: number, n: number) => `第 ${from}${n > 1 ? '–' + (from + n - 1) : ''} 轮`, cut = L.length - a * 2
  const part: [number, string, string, string][] = [[r.count, 'var(--ok)', '已完成', `前 ${r.count} 轮`], [a, '#e0a800', '补弱', `${span(n0, a)}，每轮补 2 个知识点`], [b, 'var(--blue)', '巩固提高', `${span(n0 + a, b)}，按再测结果安排`], [z, 'var(--text)', '整套模拟考', `${span(n0 + a + b, z)}，每轮一套往届题目`]]
  return <Card>{title}<div className="ph">{part.filter(x => x[0] > 0).map(x => <div key={x[2]} style={{ '--f': Math.max(x[0], 3), '--b': x[1] } as object}><b>{x[2]}</b><span>{x[3]}</span></div>)}</div>
    {a > 0 && <ul className="rows">{Array.from({ length: Math.min(a, 4) }, (_, i) => <li key={i}><b className="w5">第 {n0 + i} 轮</b><span className="hint w3">{md(day(i + 1))}</span>{L.slice(i * 2, i * 2 + 2).map((x: Data) => <span key={x.topic} className="q"><b>{x.topic}</b><span className="hint">{level(x.from, x.to)}</span></span>)}</li>)}</ul>}
    <Hint>{cut > 0 ? `剩余轮数不足，${cut} 个知识点未能排入，已优先安排丢分较多的知识点。` : '优先安排丢分较多的知识点，每次再测后重新安排。'}</Hint></Card>
}
const setEvery = (days: string) => change('/api/round/every', { group: s.route.group, days })
const Every = ({ r }: { r: Data }) => <label>比赛间隔 <input key={r.every} type="number" min="1" max="90" defaultValue={r.every} className="w5" onBlur={e => { if (e.target.value && +e.target.value !== r.every) void setEvery(e.target.value) }} onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur() }} /> 天</label>

export const Trained = ({ r }: { r: Data }) => !r.previous ? <Nothing t="首场比赛，此前未布置训练" p="首场比赛用于摸底，之后据此安排每名学生的训练内容。" />
  : !r.trained.length ? <Nothing t={`${r.previous.title}之后未布置训练`} p="在该场比赛的「补弱」中布置后，此处显示记录。" />
    : <Card><h3>赛前训练</h3><Hint>列出{r.previous.title}之后布置的训练，以及本场比赛中相应知识点的得分率。练习的完成情况请在 OJ 上查看。</Hint><div className="scroll"><table className="list"><thead><tr><th className="l">知识点</th><th className="l">学生和本场得分率</th></tr></thead><tbody>{r.trained.map((f: Data) => <tr key={f.topic}><th>{f.topic}</th><td className="l wr">{f.after == null ? <><People list={f.students} />　<span className="hint">本场未考查</span></> : f.students.map((x: string, i: number) => <span key={x}>{i ? '，' : ''}<Who id={x} /> {f.each[x] == null ? '未参加' : pc(f.each[x])}</span>)}</td></tr>)}</tbody></table></div></Card>

/** 补弱：给每组学生布置练习。装好算砚时直接选题和发布，否则提供选题条件。 */
export function Fixes({ r, g, W }: { r: Data; g: Data; W: Data }) {
  const left: Data[] = r.fixes.filter((f: Data) => !f.assigned), ready = W && canPick(W) && left.length > 0
  const kit = useKit(`${g.id}/${r.contest.id}/fix`, k => { if (ready) { k.W = W; ensure(k, left.map(f => ({ topic: f.topic, min: f.from, max: f.to, count: 3 }))) } }), k: Kit | null = ready ? kit : null
  const half = (f: Data) => f.students.length >= g.students.length / 2
  const assign = (topic?: string, undo = false) => change('/api/round/assign', { group: g.id, contest: r.contest.id, topic, undo })
  const block = (t: string, p: string, L: Data[]) => L.length > 0 && <Card><h3>{t}</h3><Hint>{p}</Hint><ul className="rows">{L.map(f => {
    const i = left.indexOf(f)
    return <li key={f.topic}><div className="grow"><p><b>{f.topic}</b> <span className="hint">{[level(f.from, f.to), `${f.students.length} 人`].filter(Boolean).join('，')}</span></p><p className="mt"><People list={f.students} /></p>{f.examples.length > 0 && <Hint>往届题目：{f.examples.map((x: Data) => `${x.event} ${x.year} ${x.label} ${x.title}（难度 ${x.difficulty}）`).join('，')}</Hint>}{k && i >= 0 && <Shown k={k} i={i} W={W} />}</div>
      {f.assigned ? <><span className="up"><Icon n="ok" /> {md(f.day)} 已布置</span><Lk on={() => assign(f.topic, true)}>取消</Lk></>
        : <>{k ? <PickButtons k={k} W={W} i={i} /> : <Copy text={`${f.topic} 3 道${f.to ? '，' + level(f.from, f.to) : ''}`} />}<Btn go={!k} on={() => assign(f.topic)}>标为已布置</Btn>{k?.flow && k.at === i && <div className="full"><FlowBox k={k} /></div>}</>}</li>
  })}</ul></Card>
  return <>{r.unconfirmed > 0 && <Next t={`${r.unconfirmed} 道题的知识点待确认`} p="确认后分组结果更准确。"><A className="btn" to={link('contest', r.contest.id, 'topics')}>确认知识点</A></Next>}
    {k && <Card><Where k={k} W={W} /></Card>}
    {left.length > 1 && <Next t={`${left.length} 组练习待布置`} p="在 OJ 上布置后请标为已布置，下一场比赛将检查这些知识点的再测结果。"><Btn on={() => assign()}>全部标为已布置</Btn></Next>}
    {r.fixes.length ? <>{block('课上集中补弱', '至少一半学生需要。', r.fixes.filter(half))}{block('分组补弱', '少数学生需要，单独训练。', r.fixes.filter((f: Data) => !half(f)))}</> : <Nothing t={r.last ? '无需补弱' : '该场比赛之后未布置练习'} p={r.last && '所有学生均无得分率低于 40% 且至少考查 2 道题的知识点。'} />}
    {r.last && <Hint>每名学生选取优先级最高的两个知识点：{g.kind === 'prep' ? '有往届题目时按估计丢分排序，无往届题目时按弱点排序' : '得分率低于 40% 且至少考查 2 道题'}。</Hint>}{r.last && W && !k && left.length > 0 && <Nudge W={W} />}</>
}

export function Retest({ r, g, W }: { r: Data; g: Data; W: Data }) {
  if (r.last) {
    const A_: Data[] = r.fixes.filter((f: Data) => f.assigned)
    if (A_.length && W && canPick(W) && W.can.contest) return <><Maker id={`${g.id}/${r.contest.id}/retest`} W={W} head="下一场比赛：再测已补弱的知识点" hint="请包含以下知识点，用于检查补弱结果。" extra="补弱学生" title={g.kind === 'prep' ? `第 ${r.no + 1} 轮模拟考` : `第 ${r.no + 1} 场训练赛`} start={`${r.next_day > s.R.today ? r.next_day : s.R.today}T14:00`} hours={3}
      groups={A_.map(f => ({ topic: f.topic, min: f.from, max: f.to, count: 1 }))} notes={A_.map(f => <People list={f.students} />)} /><Card><div className="set"><Every r={r} /></div></Card></>
    return <Card><Top t={`下一场比赛：${md(r.next_day)}`}><div className="set"><Every r={r} /></div></Top>{A_.length ? <><Hint>请包含以下知识点，用于检查补弱结果。</Hint><ul className="rows">{A_.map(f => <li key={f.topic}><b>{f.topic}</b><span className="hint">{level(f.from, f.to)}</span><span className="x hint">{f.students.length} 人已补弱</span></li>)}</ul><div className="acts"><Copy text={A_.map(f => `${f.topic}${f.to ? '，' + level(f.from, f.to) : ''}`).join('\n')} /></div></> : <Hint>未布置补弱练习。<A to={link('contest', r.contest.id, 'fix')}>布置练习</A></Hint>}
      <Hint>请在 OJ 上创建比赛。比赛结束后用 connect 取得成绩，此处自动显示结果。</Hint>{A_.length > 0 && W && <Nudge W={W} />}</Card>
  }
  const on = r.retest.filter((f: Data) => f.after != null), none = r.retest.filter((f: Data) => f.after == null)
  if (!r.retest.length) return <Nothing t="该场比赛之后未布置练习，无可比较的结果" />
  return <Card><Top t={on.length ? `已补弱 ${r.retest.length} 个知识点，${r.next.title}考查 ${on.length} 个，${on.filter((f: Data) => f.after >= .6).length} 个达到` : `${r.next.title}未考查已补弱的知识点`}>{on.length > 0 && <Before a="补弱前" b="再测" line="达到线 60%" />}</Top>
    {on.length > 0 && <div className="scroll"><table className="list"><thead><tr><th className="l">知识点</th><th>得分率</th><th>补弱前</th><th>再测</th><th className="l">结果</th></tr></thead><tbody>{on.map((f: Data) => <tr key={f.topic}><th>{f.topic}<small>{f.students.length} 人</small></th><td className="w40"><Move a={f.before} b={f.after} /></td><td>{f.before == null ? '未练习' : pc(f.before)}</td><td><b>{pc(f.after)}</b></td><td className="l">{f.after >= .6 ? <span className="tag up">达到</span> : f.before != null && f.after > f.before + .05 ? <span className="tag w">有进步，继续补弱</span> : <span className="tag down">未达到</span>}</td></tr>)}</tbody></table></div>}
    {none.length > 0 && <Hint>未考查：{none.map((f: Data) => f.topic).join('、')}。请在下次组卷时包含，以检查补弱结果。</Hint>}<Hint>仅计入已补弱该知识点的学生。各场题目难度不同，结果仅供参考。</Hint></Card>
}
export const Before = ({ a, b, line }: { a: string; b: string; line: string }) => <div className="key"><span><i className="o" />{a}</span><span><i className="f" />{b}</span><span><i className="d" />{line}</span></div>
/** 前后两次的得分率画在一条线上。 */
export function Move({ a, b }: { a: number | null; b: number | null }) {
  const p = (v: number) => 4 + v * 92 + '%'
  return <div className="db"><span className="g" style={{ left: p(.6) }} />{a != null && b != null && <span className="w" style={{ left: p(Math.min(a, b)), width: Math.abs(a - b) * 92 + '%' }} />}{a != null && <span className="a" style={{ left: p(a) }} />}{b != null && <span className="b" style={{ left: p(b) }} />}</div>
}
