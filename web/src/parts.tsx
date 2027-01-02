// 各页共用的小部件。
import { Popover } from '@base-ui/react/popover'
import { Fragment, useLayoutEffect, useRef, useState, useSyncExternalStore, type ComponentProps, type FormEvent, type ReactNode, type RefObject } from 'react'
import { act, api, begun, change, counted, current, type Data, draw, href, KIND, link, move, nm, paint, pc, s, self, watch } from './state.ts'

const ICON: Record<string, string> = {
  code: 'M8 7l-5 5 5 5M16 7l5 5-5 5M13.500 4.500l-3 15', book: 'M4 5c3-1 5.500-.5 8 1.500 2.500-2 5-2.500 8-1.500v14c-3-1-5.500-.5-8 1.500-2.500-2-5-2.500-8-1.500zM12 6.500v14',
  gear: 'M12 9a3 3 0 1 0 0 6 3 3 0 0 0 0-6M12 3v3M12 18v3M3 12h3M18 12h3M5.600 5.600l2.100 2.100M16.300 16.300l2.100 2.100M18.400 5.600l-2.100 2.100M7.700 16.300l-2.100 2.100',
  home: 'M3 10.5 12 3l9 7.5M5.5 9v11h13V9M10 20v-6h4v6', cup: 'M7 4h10v5a5 5 0 0 1-10 0zM7 6H4c0 3 1 4.500 3.500 5M17 6h3c0 3-1 4.500-3.500 5M12 14v4M8 20h8',
  up: 'M3 17l6-6 4 4 8-9M15 6h6v6', aim: 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M12 12h.01', flag: 'M5 21V4M5 4h13l-3 4.500 3 4.500H5',
  lock: 'M6 11h12v9H6zM8.500 11V8a3.500 3.500 0 0 1 7 0v3', plus: 'M12 5v14M5 12h14', ok: 'M4 12.500l5 5L20 6.500', down: 'M6 9l6 6 6-6', bar: 'M4 5h16v14H4zM9.500 5v14',
  people: 'M9 11a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7M2.500 20c.5-4 3-6 6.500-6s6 2 6.500 6M16 4.500a3.500 3.500 0 0 1 0 6.500M18 14.500c2 .8 3.200 2.600 3.500 5.500',
}
export const Icon = ({ n, size = 17 }: { n: string; size?: number }) => <svg className="ic" width={size} height={size} viewBox="0 0 24 24" aria-hidden><path d={ICON[n]} /></svg>

/** 页面共用的状态变化时重画。 */
export const useShared = () => useSyncExternalStore(watch, current, current)
export function useWidth(box: RefObject<HTMLElement | null>) {
  const [width, set] = useState(0)
  useLayoutEffect(() => {
    const e = box.current
    if (!e) return
    const read = () => set(e.clientWidth), look = new ResizeObserver(read)
    read(); look.observe(e)
    return () => look.disconnect()
  }, [])
  return width
}

// ── 链接、按钮和表单 ──
/** 算迹页面之间的链接。面板里没有自己的地址，由程序转到对应的页面。 */
export function A({ to, ...rest }: { to: string } & Omit<ComponentProps<'a'>, 'href'>) {
  if (s.host !== 'panel') return <a href={href(to)} {...rest} />
  return <a role="link" tabIndex={0} {...rest} onClick={() => move(to)} onKeyDown={e => { if (e.key === 'Enter') move(to) }} />
}
/** 别的程序的网页。只接受网址。 */
export const Out = ({ url, children, className = 'btn' }: { url: string; children: ReactNode; className?: string }) =>
  /^https?:\/\//.test(url || '') ? <a className={className} href={url} target="_blank" rel="noopener">{children}</a> : null
type Press = { on: () => unknown; go?: boolean } & Omit<ComponentProps<'button'>, 'onClick'>
export const Btn = ({ on, go, className = '', ...rest }: Press) => <button type="button" className={`btn ${go ? 'go ' : ''}${className}`} onClick={() => void act(on)} {...rest} />
/** 样子像链接的按钮。 */
export const Lk = ({ on, go: _, ...rest }: Press) => <button type="button" className="lk" onClick={() => void act(on)} {...rest} />
export function Copy({ text, go, children = '复制选题条件' }: { text: string; go?: boolean; children?: ReactNode }) {
  const [done, set] = useState(false)
  return <Btn go={go} on={async () => { await copy(text); set(true); setTimeout(() => set(false), 1500) }}>{done ? '已复制' : children}</Btn>
}
export async function copy(text: string) {
  try { await navigator.clipboard.writeText(text) } catch {
    const t = document.createElement('textarea')
    t.value = text; document.body.append(t); t.select()
    const ok = document.execCommand('copy')
    t.remove()
    if (!ok) throw Error('无法复制，请手动选择')
  }
}
export type Values = Record<string, string>
export function Form({ on, ...rest }: { on: (v: Values) => unknown } & Omit<ComponentProps<'form'>, 'onSubmit'>) {
  const submit = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); const v = Object.fromEntries(new FormData(e.currentTarget)) as Values; void act(() => on(v)) }
  return <form {...rest} onSubmit={submit} />
}
/** 选中一项就执行，然后恢复为提示文字。 */
export const Choose = ({ label, hint, list, on }: { label: string; hint: string; list: [string, string][]; on: (v: string) => unknown }) =>
  <select value="" aria-label={label} onChange={e => { const v = e.target.value; if (v) void act(() => on(v)) }}><option value="">{hint}</option>{list.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>

// ── 版面 ──
export const Head = ({ t, n, children }: { t: ReactNode; n?: ReactNode; children?: ReactNode }) => <div className="hd"><div><h1>{t}</h1><p>{n}</p></div>{children}</div>
export const Card = ({ className = '', children }: { className?: string; children: ReactNode }) => <section className={'card ' + className}>{children}</section>
/** 标题在左，说明或按钮在右。 */
export const Top = ({ t, children }: { t: ReactNode; children?: ReactNode }) => <div className="ch"><h3>{t}</h3>{children}</div>
export const Hint = ({ children }: { children: ReactNode }) => <p className="hint">{children}</p>
export const Acts = ({ children }: { children: ReactNode }) => <div className="acts">{children}</div>
export const Next = ({ t, p, children }: { t: ReactNode; p?: ReactNode; children?: ReactNode }) => <div className="next"><div><h3>{t}</h3><p>{p}</p></div>{children}</div>
export const Nothing = ({ t, p, children }: { t: ReactNode; p?: ReactNode; children?: ReactNode }) => <Card><h3>{t}</h3>{p && <Hint>{p}</Hint>}{children && <Acts>{children}</Acts>}</Card>
export const Start = () => <Nothing t="暂无比赛" p="请在命令行运行 python -m algotrace connect <比赛网址> 取得比赛，然后刷新本页。" />
export const Warn = ({ children, role = 'status' }: { children: ReactNode; role?: string }) => <div className="warnb" role={role}>{children}</div>
/** 一组内容之间加上分隔文字。 */
export const Join = ({ list, by = '、' }: { list: ReactNode[]; by?: string }) => <>{list.map((x, i) => <Fragment key={i}>{i ? by : ''}{x}</Fragment>)}</>
export type Tab = [name: string, title: ReactNode, note: ReactNode, to: string, done?: boolean]
export const Tabs = ({ list, now }: { list: Tab[]; now?: string }) => <nav className="sg" aria-label="本页内容">{list.map(([k, t, n, to, done]) => <A key={k} to={to} aria-current={k === now ? 'true' : undefined}><b>{done && <Icon n="ok" size={15} />}{t}</b><span>{n}</span></A>)}</nav>

// ── 学生、得分率 ──
export const Who = ({ id }: { id: string }) => <A to={link('student', id)}>{nm(id)}</A>
export const People = ({ list }: { list: string[] }) => <Join list={list.map(x => <Who id={x} />)} />
export const Kind = ({ g }: { g: Data }) => <span className={'tag ' + g.kind}>{KIND[g.kind]}</span>
export function Gain({ x }: { x: number | null }) {
  if (x == null) return <span className="hint">场次不足</span>
  const n = Math.round(x * 100)
  return <span className={n >= 10 ? 'up' : n <= -10 ? 'down' : ''}>{n > 0 ? '+' : n < 0 ? '−' : ''}{Math.abs(n)}</span>
}
export const Trend = ({ x }: { x: number }) => x ? <span className={'tag ' + (x > 0 ? 'up' : 'down')}>{x > 0 ? '进步' : '退步'}</span> : null
export function Cell({ r, weak, to }: { r: number | null | undefined; weak?: boolean; to?: string }) {
  if (r == null) return <td>–</td>
  return <td className={'h' + (weak ? ' weak' : '')} style={{ '--r': r } as object}>{to ? <A to={to}>{pc(r)}</A> : <span>{pc(r)}</span>}</td>
}
/** 一道题的得分率：false 是没参加，null 是没提交。 */
export const Score = ({ v, to }: { v: number | null | false; to?: string }) => v === false ? <td>–</td> : v === null ? <td className="hint">未提交</td> : <Cell r={v} to={to} />
export const Scale = () => <div className="key"><span>得分率 {[.1, .4, .7, 1].map(r => <i key={r} style={{ background: `color-mix(in srgb,var(--blue) ${5 + r * 34}%,var(--card))` }} />)} 低到高</span><span><i className="p" />低于 40%</span></div>
export function Spark({ t }: { t: Data }) {
  const g: number[] = t.contests.map((c: Data) => c.gap), n = g.length
  if (n < 2) return null
  const x = (i: number) => 4 + i * 58 / (n - 1), y = (v: number) => 13 - v * 22
  return <svg className="spark" width="66" height="26" role="img" aria-label="与全体平均之差的变化"><path d="M4 13H62" stroke="var(--line2)" strokeDasharray="2 3" /><path d={'M' + g.map((v, i) => `${x(i)} ${y(v)}`).join('L')} fill="none" stroke="var(--blue)" strokeWidth="2" strokeLinejoin="round" /><circle cx={x(n - 1)} cy={y(g[n - 1]!)} r="3" fill="var(--blue)" /></svg>
}
export const Waiting = ({ list }: { list: Data[] }) => list.length ? <Next t={`有 ${list.reduce((a, c) => a + c.count, 0)} 道题的知识点待确认，未计入弱点`} p={list.map(c => `${c.title} ${c.count} 道`).join('，')}><A className="btn" to={link('contest', list[0].id, 'topics')}>确认知识点</A></Next> : null
/** 选择计入哪些比赛。 */
export function Picker() {
  const box = useRef<HTMLSpanElement>(null), L = counted()
  useShared()
  if (L.length < 2) return null
  const turn = (id: string) => { if (s.off.has(id)) s.off.delete(id); else if (s.off.size < L.length - 1) s.off.add(id); else return; paint(); void draw(true) }
  return <span ref={box}><Popover.Root><Popover.Trigger className="btn">计入 {L.length - s.off.size} 场比赛<Icon n="down" size={15} /></Popover.Trigger>
    <Popover.Portal container={box}><Popover.Positioner sideOffset={4} align="end" className="pop"><Popover.Popup className="menu" aria-label="计入的比赛">{L.map(c => <label key={c.id}><input type="checkbox" checked={!s.off.has(c.id)} onChange={() => turn(c.id)} />{c.title}<span className="hint">{begun(c.begin)}</span></label>)}</Popover.Popup></Popover.Positioner></Popover.Portal></Popover.Root></span>
}

// ── 待办和五个步骤 ──
/** 一项待办。to 是处理它的页面，act 是按钮上的文字。 */
export interface Task { done: boolean; title: string; note: string; to: string; act: string }
export const Todo = ({ t, list, now }: { t: string; list: Task[]; now: number }) => <><h3>{t}</h3><ol className="to">{list.map((k, i) => <li key={i} className={k.done ? 'y' : i === now ? 'n' : ''}><i>{k.done && <Icon n="ok" size={13} />}</i><div><A to={k.to}>{k.title}</A>{!k.done && k.note && <Hint>{k.note}</Hint>}</div></li>)}</ol></>
/** 一轮或一节课的五个步骤。now 是正在做的一步。 */
export interface Five { title: string; names: string[]; notes: string[]; to: string[]; now: number; done: (i: number) => boolean }
export const Steps = ({ f, now }: { f: Five; now: number }) => <Tabs now={f.names[now]} list={f.names.map((t, i) => [t, t, f.notes[i], f.to[i]!, f.done(i)])} />
export function Loop({ f }: { f: Five }) {
  const box = useRef<HTMLDivElement>(null), W = useWidth(box), st = f.now, a = 62, b = 142, q = 40, x0 = Math.max(56, W * .13), x2 = W - x0
  const xs = [x0, W / 2, x2, W * .66, W * .34], short = (t: string) => t.length > 9 ? t.slice(0, 8) + '…' : t
  const seg = [`M${x0} ${a}H${W / 2}`, `M${W / 2} ${a}H${x2}`, `M${x2} ${a}a${q} ${q} 0 0 1 0 ${2 * q}H${xs[3]}`, `M${xs[3]} ${b}H${xs[4]}`, `M${xs[4]} ${b}H${x0}a${q} ${q} 0 0 1 0 ${-2 * q}`]
  return <div className="loop" ref={box}>{W > 0 && <svg role="group" aria-label={`${f.title}，当前步骤：${f.names[Math.min(st, 4)]}`}>
    {[0, 1, 2, 3, 4].sort((i, j) => +(i < st) - +(j < st)).map(j => <path key={j} d={seg[j]} fill="none" stroke={j < st ? '#fff' : '#ffffff3d'} strokeWidth="7" />)}<text className="c" x={W / 2} y="111">{f.title}</text>
    {f.names.map((t, j) => { const x = xs[j]!, y = j < 3 ? a : b, u = j < 3 ? -35 : 33; return <A key={t} to={f.to[j]!}><circle cx={x} cy={y} r="26" fill="transparent" /><circle cx={x} cy={y} r={j === st ? 15 : 11} fill={j < st ? '#fff' : j === st ? '#ffd24a' : '#15367f'} stroke={j > st ? '#8fa6dc' : '#15367f'} strokeWidth={j > st ? 3 : 4} />{j < st && <path d={`M${x - 4.5} ${y}l3 3.5 6-7`} fill="none" stroke="#15367f" strokeWidth="2.5" />}<text x={x} y={y + u} style={j === st ? { fill: '#ffd24a' } : undefined}>{t}</text><text className="s" x={x} y={y + u + (j < 3 ? 17 : 18)}>{short(f.notes[j]!)}</text></A> })}
  </svg>}</div>
}
/** 首页上方的横幅：在做哪一轮，下一步做什么。 */
export const Hero = ({ t, day, what, note, to, act, f }: { t: string; day: ReactNode; what: string; note: string; to: string; act: string; f: Five }) =>
  <section className="hero"><div><h1>{t}</h1><p className="day">{day}</p><div className="do"><b>{what}</b><p>{note}</p><A className="btn" to={to}>{act}</A></div></div><Loop f={f} /></section>

// ── 目标和差距 ──
export function Bar({ f }: { f: Data }) {
  const e = f.estimate, p = (v: number) => v / e.max * 100 + '%'
  if (e.missing.length) return <div className="st"><span className="hint none">数据不足</span></div>
  return <div className="st">{Object.entries<number>(e.bars).map(([a, v]) => <span key={a} className={'l' + (a === f.want ? ' g' : '')} style={{ left: p(v) }} title={`${a}线 ${Math.round(v)}`} />)}<span className="r" style={{ left: p(e.low), width: p(e.high - e.low) }} /><span className="m" style={{ left: p(e.value) }} title={`估计 ${Math.round(e.value)}`} /></div>
}
/** 分数线挨得近时，低的一条写在线的左边；再放不下就不写，鼠标停在线上仍能看到。 */
export function Lines({ e }: { e: Data }) {
  if (e.missing.length || !Object.keys(e.bars).length) return null
  let free = 101
  return <div className="st">{Object.entries<number>(e.bars).map(([a, v]) => {
    const x = v / e.max * 100, left = x + 24 > Math.min(free, 100)
    if ((left ? x : x + 24) > free) return null
    free = left ? x - 24 : x
    return <span key={a} style={{ left: x + '%', transform: left ? 'translateX(-100%)' : 'none' }}>{a}线 {Math.round(v)}</span>
  })}</div>
}
export const Gap = ({ f }: { f: Data }) => f.gap == null ? <span className="hint">无法估计</span> : f.gap > 0 ? <span>差 <b>{Math.ceil(f.gap)}</b></span> : <span className="up">过线 {Math.floor(-f.gap)}</span>
const setAims = async (student: string, f: (L: string[]) => string[]) => {
  const now: string[] = student ? (await api(`/api/goals?${new URLSearchParams({ group: s.route.group, student })}`)).chosen : (await api('/api/events')).goals[self() ? 'me' : s.route.group] || []
  await api('/api/goals', { group: s.route.group, student, events: f(now) })
  await draw(true)
}
/** 选择目标赛事；student 为空时是整个班级或分组的目标。 */
export const Goals = ({ E, chosen, student = '' }: { E: Data; chosen: string[]; student?: string }) => <div className="gl2">{chosen.map((i, n) => <span key={i} className="chip"><A to={link('event', i, 'compare')}>{E.events.find((e: Data) => e.id === i)?.name}</A>{n ? <Lk on={() => setAims(student, L => [i, ...L.filter(x => x !== i)])}>设为主要目标</Lk> : chosen.length > 1 && <span className="hint">主要目标</span>}<Lk on={() => setAims(student, L => L.filter(x => x !== i))}>移除</Lk></span>)}
  <Choose label="添加目标赛事" hint="添加目标赛事" list={E.events.filter((e: Data) => !e.archived && !chosen.includes(e.id)).map((e: Data) => [e.id, e.name])} on={v => setAims(student, L => [...L, v])} /><A to={link('event-new')}>新建赛事</A></div>
export const resetAims = (student: string) => setAims(student, () => [])
/** 一名学生离每个目标多远。 */
export const GoalRows = ({ aim, id }: { aim: Data; id: string }) => aim.goals.map((f: Data) => <div key={f.event} className="aim"><div className="ch"><b>{f.name}{f.gap == null ? '' : f.gap > 0 ? `：估计 ${Math.round(f.estimate.value)}，距${f.want}线 ${Math.ceil(f.gap)}` : `：估计 ${Math.round(f.estimate.value)}，预计达到${f.want}线`}</b>{Object.keys(f.estimate.bars).length > 0 && <label className="hint">奖项 <select value={f.want ?? ''} onChange={e => void change('/api/goals', { group: s.route.group, student: id, event: f.event, award: e.target.value })}>{Object.keys(f.estimate.bars).map(a => <option key={a}>{a}</option>)}</select></label>}</div>
  {f.estimate.missing.length ? <Hint>无法估计：{f.estimate.missing.join('；')}。</Hint> : <div className="one"><div className="ax"><Lines e={f.estimate} /></div><Bar f={f} /></div>}
  {f.training.length > 0 && <p className="mt">优先训练：{f.training.map((x: Data) => x.topic).join('、')}　<A to={link('event', f.event, 'train', id)}>查看训练单</A></p>}</div>)
