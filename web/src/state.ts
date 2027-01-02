// 页面共用的状态：在哪一页、读到的数据、和算迹服务的通信。数字都由接口算好，页面只负责显示。
import type { ReactNode } from 'react'

/** 接口返回的内容。字段见 algotrace/routes.py。 */
export type Data = any
export type Page = (...args: string[]) => ReactNode | Promise<ReactNode | Desk>
/** 「题目」页：上方的一行和算砚的网址。 */
export class Desk {
  bar: ReactNode
  url: string
  constructor(bar: ReactNode, url: string) { this.bar = bar; this.url = url }
}
/** page 是独立网页，frame 是嵌在别的网页里，panel 是 DeepSeek Harness 的面板。 */
export type Host = 'page' | 'frame' | 'panel'

export const s = {
  host: 'page' as Host,
  /** 接口地址的前缀和令牌。面板里由插件代为加上令牌。 */
  base: '', token: '',
  /** DeepSeek Harness 里是否另外装有算砚插件。 */
  beside: false,
  /** 算迹被嵌在别的网页里时不显示导航。 */
  bare: false,
  /** 手动展开或收起导航栏后的选择。「题目」页内嵌算砚时另记，离开后恢复。 */
  wide: {} as { desk?: boolean; page?: boolean },
  R: null as Data,
  route: { group: '', page: '', args: [] as string[] },
  contests: [] as Data[],
  /** 不计入统计的比赛。 */
  off: new Set<string>(),
  names: false,
  notice: '', failed: '',
  /** 最近一次读到的更新情况，和更新窗口是否打开。 */
  update: null as Data, updating: false,
  pick: { students: new Set<string>(), leave: null as string | null, to: '', day: '', keep: false },
  find: { text: '', category: '', archived: false },
  view: null as ReactNode, desk: null as Desk | null,
  /** 每次重新打开页面加一，页面回到顶部，表单恢复原样。 */
  opened: 0,
  pages: {} as Record<string, Page>,
  /** 个人使用时另有一套页面。 */
  mine: {} as Record<string, Page>,
}

// ── 通知页面重画 ──
let version = 0
const watching = new Set<() => void>()
export const watch = (f: () => void) => { watching.add(f); return () => { watching.delete(f) } }
export const current = () => version
export const paint = () => { version++; watching.forEach(f => f()) }

// ── 接口 ──
export const send = (path: string, body?: object) => fetch(s.base + path, {
  method: body ? 'POST' : 'GET',
  headers: { ...(s.token && { 'X-Token': s.token }), ...(body && { 'Content-Type': 'application/json' }) },
  body: body && JSON.stringify(body),
}).catch(() => { throw Error(s.host === 'panel' ? '无法连接算迹，请确认插件仍在运行' : '无法连接算迹，请确认命令行窗口仍在运行') })

export async function api(path: string, body?: object): Promise<Data> {
  const r = await send(path, body), text = await r.text()
  if (r.ok) return JSON.parse(text)
  let message = text
  try { message = JSON.parse(text).error ?? text } catch { /* 不是 JSON，原样显示 */ }
  throw Error(message)
}

// ── 地址：班级编号/页面/参数，全部学生时班级编号写 all ──
export const group = (): Data => s.R?.groups.find((g: Data) => g.id === s.route.group)
export const self = () => s.R?.me.mode === 'me'
export const nm = (id: string): string => self() ? '我' : s.names && s.R.names[id] || id
export const at = (group: string, page: string, ...args: (string | number)[]) => [group || 'all', page, ...args].map(encodeURIComponent).join('/')
export const link = (page: string, ...args: (string | number)[]) => at(s.route.group, page, ...args)
export const href = (to: string) => '#' + to + (s.bare ? '&bare' : '')
let panelAddress = ''
const address = () => s.host === 'panel' ? panelAddress : location.hash.slice(1)
export function parse(text: string) {
  const [path = '', ...flags] = text.split('&')
  const [group = '', page = '', ...args] = path.split('/').map(x => { try { return decodeURIComponent(x) } catch { return '' } })
  return { group: group === 'bare' ? '' : group, page, args, bare: group === 'bare' || flags.includes('bare') }
}
export function move(to: string) {
  if (s.host === 'panel') { panelAddress = to; void draw() }
  else if (location.hash === href(to)) void draw()
  else location.hash = href(to)
}
export const go = (page: string, ...args: (string | number)[]) => move(link(page, ...args))
export const query = (o: Record<string, unknown> = {}) =>
  '?' + new URLSearchParams(Object.entries({ group: s.route.group, ...o }).filter(([, v]) => v).map(([k, v]) => [k, String(v)]))
/** 只计入选中的比赛。 */
export const scoped = (o: Record<string, unknown> = {}) =>
  query({ ...o, contests: s.off.size ? s.contests.filter(c => !s.off.has(c.id)).map(c => c.id).join(',') : '' })
export const since = (student: string, group: string): Data =>
  s.R.members.find((m: Data) => m.student === student && m.group === group && (!m.to || m.to > s.R.today))
export const counted = () => self() ? s.contests.filter(c => !c.locked) : s.contests

// ── 打开页面 ──
let turn = 0
/** 下一次显示页面时的说明，只显示一次。 */
let told = ''
export const note = (text: string) => { told = text }
/** 读数据并显示现在的地址。keep 表示留在原处，只更新数字。 */
export async function draw(keep = false) {
  const mine = ++turn, want = parse(address())
  try {
    const R = await api('/api/roster' + (s.names ? '?names=1' : ''))
    if (mine !== turn) return
    s.R = R
    s.bare = s.host === 'frame' && want.bare
    const own = R.me.mode !== 'teacher'
    let page = s.pages[want.page] ? want.page : 'home', group = R.groups.some((g: Data) => g.id === want.group) ? want.group : ''
    if (own) {
      group = ''
      page = R.me.mode !== 'me' ? 'start' : want.page !== 'start' && (s.mine[want.page] || ['events', 'event', 'event-new'].includes(want.page)) ? want.page : 'home'
    }
    const { pick } = s
    if ((page !== 'class' || group !== s.route.group) && !pick.keep) { pick.students.clear(); Object.assign(pick, { to: '', leave: null, day: '' }) }
    pick.keep = false
    s.route = { group, page, args: want.args }
    s.contests = R.contests
    s.off.forEach(i => { if (!s.contests.some(c => c.id === i)) s.off.delete(i) })
    const view = await (own && s.mine[page] || s.pages[page]!)(...want.args)
    if (mine !== turn) return
    s.desk = view instanceof Desk ? view : null
    s.view = view instanceof Desk ? null : view
    s.failed = ''
  } catch (e) {
    if (mine !== turn) return
    s.desk = s.view = null
    s.failed = (e as Error).message
  }
  if (!keep) s.opened++
  s.notice = told
  told = ''
  paint()
}
/** 做完一件事，在页面上方说明。 */
export const say = (text: string, keep = false) => { told = text; return draw(keep) }
/** 做一件事，出错就把原因显示在页面上方，已填的内容不丢。 */
export async function act(f: () => unknown) {
  try { await f() } catch (e) { s.failed = (e as Error).message; paint() }
}
/** 提交改动，然后更新页面上的数字。 */
export const change = (path: string, body: object) => act(async () => { await api(path, body); await draw(true) })

// ── 文字 ──
export const pc = (r: number | null | undefined) => r == null ? '–' : Math.round(r * 100) + '%'
export const md = (d: string) => `${+d.slice(5, 7)}/${+d.slice(8, 10)}`
export const ymd = (d: string) => `${d.slice(0, 4)}/${md(d)}`
export const begun = (t: number) => { const d = new Date(t * 1000); return `${d.getMonth() + 1}/${d.getDate()}` }
export const days = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 864e5)
export const two = (n: number) => String(n).padStart(2, '0')
export const clock = (t: number) => {
  const d = new Date(t * 1000), day = Math.round((new Date(d).setHours(0, 0, 0, 0) - new Date().setHours(0, 0, 0, 0)) / 864e5)
  return `${day ? `${d.getFullYear() === new Date().getFullYear() ? '' : d.getFullYear() + '/'}${d.getMonth() + 1}/${d.getDate()} ` : '今天 '}${two(d.getHours())}:${two(d.getMinutes())}`
}
export const when = (d: string) => { const n = days(s.R.today, d); return n === 0 ? '今天' : n === 1 ? '明天' : `${md(d)} ` }
export const level = (a?: number | null, b?: number | null) => b ? `难度 ${a && a < b ? a + '–' : ''}${b}` : ''
/** 代码文件名里题号的写法，与 classroom.safe 相同。 */
export const safe = (label: string) => label.replace(/[^\p{L}\p{N}_]/gu, '_')
export const WEAK = .4, MASTER = .6, EPS = 1e-9
export const KIND: Record<string, string> = { teach: '授课', prep: '备赛', day: '日常' }
/** 学生现在是否在所选的班级或分组里。 */
export const inside = (id: string): boolean => !!group()?.students.includes(id)
