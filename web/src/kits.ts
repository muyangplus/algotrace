// 选题、发布题目、创建比赛：记住选好的题、填的内容和正在走的一步。换页再回来还在，刷新后清空。
import { api, type Data, draw, level, paint } from './state.ts'

/** 一组选题条件。 */
export interface Want { topic: string; count: number; min?: number | null; max?: number | null }
/** 正在走的一步：先预演，确认后才执行。 */
export interface Flow { busy: boolean; writing?: boolean; line: string; error?: string; view?: Data; to: string; o: Options; again: (login?: object) => unknown }
interface Options { title?: (to: string) => string; about?: string; button?: string; done?: (view: Data) => unknown; next?: (view: Data) => unknown }
export interface Kit { key: string; form: Record<string, string>; W: Data; groups: Want[]; picks: Data[] | null; error: string; want?: string; flow: Flow | null; at?: number; swapping: number | null; title?: string; plan?: unknown; sent?: boolean }

export const kits: Record<string, Kit> = {}
export const kit = (key: string) => kits[key] ||= { key, form: {}, W: null, groups: [], picks: null, error: '', flow: null, swapping: null }
/** 算砚里的站点、团队和登录信息。密码和令牌只留在内存里。 */
export const oj = { sites: null as Data[] | null, loaded: false, error: '', places: {} as Record<string, Data>, logins: {} as Record<string, object> }

const sleep = (ms: number) => new Promise(r => setTimeout(r, ms))
/** 后台的事做完才返回；say 收到最近一行进度。 */
export async function run(path: string, body: object, say?: (line: string) => void): Promise<Data> {
  const { job } = await api(path, body)
  for (let wait = 150; ; wait = Math.min(wait * 1.4, 1000)) {
    const j = await api('/api/works/job?id=' + job)
    if (!j.running) { if (j.error) throw Error(j.error); return j.result }
    say?.(j.lines.at(-1) || '')
    await sleep(wait)
  }
}
const message = (e: unknown) => (e as Error).message
/** 内容变了，预演就作废；正在执行的不能动。 */
export const drop = (k: Kit) => { if (!k.flow?.writing) k.flow = null }
export const canPick = (W: Data) => W.ready && W.folder && W.can.publish && W.can.pick
export const cond = (g: Want) => `${g.topic} ${g.count} 道${g.max ? '，' + level(g.min, g.max) : ''}`

// ── 选题 ──
export async function fill(k: Kit, groups: Want[]) {
  Object.assign(k, { groups, picks: null, error: '' }); drop(k); paint()
  const want = k.want
  try { const found = await run('/api/works/pick', { groups }); if (k.want === want) k.picks = found } catch (e) { if (k.want === want) k.error = message(e) }
  paint()
}
/** 条件变了才重新选；选题是随机的，换页再回来不能变。 */
export function ensure(k: Kit, groups: Want[]) {
  const now = JSON.stringify(groups)
  if (k.want !== now) { k.want = now; if (groups.length) void fill(k, groups) }
}
export async function swap(k: Kit, i: number) {
  if (k.swapping != null || k.flow?.writing || !k.picks) return
  const dirs = (L: Data[]): string[] => L.flatMap(g => g.problems.map((q: Data) => q.dir)), used = new Set(dirs(k.picks)), others = new Set(dirs(k.picks.filter((_, j) => j !== i)))
  drop(k); k.swapping = i; paint()
  try {
    // 选题是随机的，多试几次，直到有没用过的
    for (let n = 0; n < 4; n++) {
      const [g] = await run('/api/works/pick', { groups: [k.groups[i]] })
      if (dirs([g]).some(d => !used.has(d)) && !dirs([g]).some(d => others.has(d))) { k.picks[i] = g; return }
    }
    throw Error(`题库中没有其他可更换的题目：${cond(k.groups[i]!)}`)
  } finally { k.swapping = null; paint() }
}
/** 一道题在选中的站点和团队上发布过没有。 */
export const isOut = (q: Data, W: Data) => q.published.some((p: Data) => p.connection === W.site && String(p.place ?? '') === W.place)

// ── 发布到哪里 ──
export async function loadSites() {
  Object.assign(oj, { sites: [], loaded: false, error: '' })
  try { oj.sites = await run('/api/works/sites', {}) } catch (e) { oj.error = message(e) }
  oj.loaded = true; paint()
}
/** 算衡的连接不在这里选。 */
export const sites = () => (oj.sites || []).filter(x => x.oj !== 'syncoj')
/** 选中的站点。记住的站点已经删除时，改为算砚正在用的。 */
export function site(W: Data) {
  const L = sites(), x = L.find(x => x.id === W.site) || L.find(x => x.active) || L[0]
  if (x && x.id !== W.site) Object.assign(W, { site: x.id, place: '' })
  return x
}
/** 换站点或团队，所有的预演都作废。 */
export function choose(at: { site?: string; place: string }) {
  for (const k of Object.values(kits)) if (k.W) { Object.assign(k.W, at); drop(k) }
  paint()
}
export async function loadPlaces(id: string, login?: object) {
  const P: Data = oj.places[id] = { busy: true }
  paint()
  if (login) oj.logins[id] = login
  try {
    const r = await run('/api/works/places', { site: id, ...oj.logins[id] })
    if (r.state === 'login') { delete oj.logins[id]; Object.assign(P, { login: true, token: r.token, message: r.message }) } else P.list = r.places
  } catch (e) { P.error = message(e) }
  P.busy = false; paint()
}

// ── 先预演，确认后才执行 ──
/** 站点和团队的名称在开始时记下，之后换了选择，显示的仍是真正要改的那个。 */
function target(id?: string, place?: string) {
  const x = (oj.sites || []).find(x => x.id === id)
  if (!x) return ''
  const p = place && (oj.places[x.id]?.list?.find((y: Data) => String(y.id) === place)?.name || place)
  return x.name + (p ? `的「${p}」` : x.oj === 'hoj' ? '（全站）' : '')
}
export async function step(k: Kit, path: string, body: Data, o: Options = {}): Promise<unknown> {
  if (k.flow?.writing) return
  const id = body.site, f: Flow = k.flow = { busy: true, to: target(id, body.place), line: '正在预演', o, again: login => { if (login) oj.logins[id] = login; return step(k, path, body, o) } }
  paint()
  try { f.view = await run(path, { ...body, ...(id && oj.logins[id]) }, t => { if (t) { f.line = t; paint() } }) } catch (e) { f.error = message(e) }
  f.busy = false
  if (k.flow !== f) return       // 预演时改了内容，这次的结果不再用
  if (f.view?.state === 'login') delete oj.logins[id]
  if (f.view?.plan) k.plan = f.view.plan
  if (f.view?.state === 'nothing' && o.next) return o.next(f.view)
  paint()
}
export async function agree(k: Kit) {
  const f = k.flow!, { code } = f.view
  Object.assign(f, { busy: true, writing: true, line: '正在执行，请勿关闭算迹', error: '' }); paint()
  try { f.view = await run('/api/works/confirm', { code }, t => { if (t) { f.line = t; paint() } }) } catch (e) { f.view = null; f.error = message(e) }
  f.busy = f.writing = false
  if (f.view?.state === 'done') { await f.o.done?.(f.view); if (f.o.next) return f.o.next(f.view) }
  paint()
}
/** 有没有正在写入 OJ 的操作。 */
export const writing = () => Object.values(kits).some(k => k.flow?.writing)

/** 发布以后记下哪些题已经在 OJ 上。 */
function published(k: Kit, v: Data, at: { site: string; place: string }) {
  const done = new Set(v.items.filter((x: Data) => ['ok', 'same'].includes(x.status)).map((x: Data) => x.problem))
  for (const g of k.picks || []) for (const q of g.problems) if (done.has(q.dir) && !isOut(q, at)) q.published.push({ connection: at.site, place: at.place || null, pid: null })
}
/** 发布一组练习题。 */
export function practice(k: Kit, W: Data, i: number) {
  if (k.flow?.writing) return
  const at = { site: W.site, place: W.place }
  k.at = i
  return step(k, '/api/works/publish', { ...at, problems: k.picks![i].problems.map((q: Data) => q.dir) }, { done: v => published(k, v, at) })
}
/** 创建比赛：先发布题目，再创建。算衡考场先新建场次。 */
export function make(k: Kit) {
  const { W } = k, f: Record<string, string> = { ...k.form }, dirs = k.picks!.flatMap(g => g.problems.map((q: Data) => q.dir)), when = `${f.start!.replace('T', ' ')} 开始，${f.hours} 小时`
  const finish = () => { k.flow = null; return draw(true) }
  if (f.where === 'exam' && W.gauge.connected) return step(k, '/api/gauge/new', { name: f.title, start: f.start, hours: f.hours, key: k.key }, { title: () => `将在算衡新建场次「${f.title}」`, about: when, button: '确认新建', done: finish })
  const at = { site: W.site, place: W.place }
  const create = () => step(k, '/api/works/contest', { ...at, plan: k.plan, start: f.start, hours: f.hours, rule: f.rule, key: k.key }, { title: to => `将在${to}创建比赛「${f.title}」`, about: `${when}，${f.rule!.toUpperCase()} 赛制，${dirs.length} 道题`, button: '确认创建', done: finish })
  return step(k, '/api/works/publish', { ...at, problems: dirs, plan: { title: f.title, id: k.plan } }, { title: to => `第一步：将题目发布到${to}`, button: '确认发布', done: v => published(k, v, at), next: create })
}
