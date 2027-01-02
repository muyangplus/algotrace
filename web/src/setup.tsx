// 「题目」页：安装和显示算砚。「设置」页：算砚、算衡和补课规则。
import { useEffect, useRef, useState } from 'react'
import { run } from './kits.ts'
import { A, Acts, Btn, Card, Copy, Form, Head, Hint, Lk, Out, Top, useShared } from './parts.tsx'
import { Whose } from './me.tsx'
import { Remember, Secrets } from './vault.tsx'
import { Version } from './update.tsx'
import { act, api, begun, type Data, Desk, draw, go, group, link, note, pc, paint, query, s, say } from './state.ts'

// ── 题目 ──
let seen = false
const install = async () => { await api('/api/problems/install', {}); await draw(true) }
const open = async () => { await api('/api/problems/open', {}); await draw(true) }
/** 后台的事没做完时，隔一会儿再读一次。 */
export function Again({ page }: { page: string }) {
  useEffect(() => { const t = setTimeout(() => { if (s.route.page === page) void draw(true) }, 700); return () => clearTimeout(t) })
  useShared()
  return null
}
export async function problems(part = '') {
  // 插件里已经有算砚时，在侧边栏使用，不再启动第二份
  const head = <Head t="题目" n="由算砚提供出题、验题和造数据功能" />
  if (s.host === 'panel' && s.beside) return <>{head}<Card><h3>请使用侧边栏中的「算砚」</h3><Hint>当前的 DeepSeek Harness 已安装算砚插件，出题、验题和造数据请在其中进行。</Hint></Card></>
  const D = await api('/api/problems' + (seen ? '' : '?again=1')), p = D.plugin, j = D.job, busy = j.running
  seen = true
  const fail = j.error && !busy && <p className="warnb pre" role="alert">{j.error}</p>
  if (!p.ready || busy && j.kind === 'install') return <>{head}<Card><h3>{busy ? '正在安装算砚' : p.version ? '算砚版本过低' : '未安装算砚'}</h3><Hint>算砚负责出题、验题、造数据、发布题目和创建比赛。程序安装在用户文件夹中，不需要管理员权限，不改动其他系统设置。未安装 Node.js 时一并下载，约 40 至 60 MB。</Hint>{j.lines.length > 0 && (busy || j.error) && <ul className="rows">{j.lines.slice(-6).map((t: string, i: number) => <li key={i}>{t}</li>)}</ul>}{fail}{busy ? <Again page="problems" /> : <Acts><Btn go on={install}>{p.version ? '更新' : '安装算砚'}</Btn></Acts>}</Card></>
  if (!D.folder || part === 'folder') return <>{head}<Card><h3>题目文件夹</h3><Hint>请填写完整路径。已使用算砚的，请填写现有的题目文件夹。</Hint><Form on={async v => { await api('/api/problems/folder', { path: v.path, create: !!v.create }); await api('/api/problems/open', {}); go('problems') }}><input type="text" name="path" defaultValue={D.folder} required placeholder="例如 D:\题目" aria-label="题目文件夹" /><div className="set mt"><label><input type="checkbox" name="create" />文件夹不存在时新建</label></div><Acts><button className="btn go">保存并启动算砚</button></Acts></Form></Card></>
  const change = <A to={link('problems', 'folder')}>更换文件夹</A>
  if (busy || !D.page) return <>{head}<Card><h3>{busy ? '正在启动算砚' : '算砚 ' + p.version}</h3><Hint>题目文件夹：{D.folder}　{change}</Hint>{fail}{busy ? <Again page="problems" /> : <Acts><Btn go on={open}>启动算砚</Btn></Acts>}</Card></>
  const W = (await api('/api/weak' + query())).topics.filter((t: Data) => t.weak).slice(0, 5)
  const bar = <div className="dk"><b>{group()?.name ?? '全体学生'}的弱点</b>{W.map((t: Data) => <Copy key={t.topic} text={t.topic}>{t.topic} {pc(t.rate)}</Copy>)}{!W.length && <span className="hint">无得分率低于 40% 的知识点</span>}<span className="x q">{change}<Lk on={install}>更新算砚</Lk></span></div>
  // 算砚只接受直接打开它的网页，算迹自己被嵌入时不能再显示在里面
  if (s.host !== 'page') return <>{head}{bar}<Card><h3>请在新窗口中使用算砚</h3><Hint>算迹在其他程序中显示时，无法在此嵌入算砚。</Hint><Acts><Out className="btn go" url={D.page.url}>在新窗口打开算砚</Out></Acts></Card></>
  if (!D.page.embeds) return <>{head}{bar}<Card><h3>当前版本的算砚不支持嵌入</h3><Hint>算砚 {p.version} 需要在新窗口中打开。更新到 0.10.0 或更高版本后，可直接在此显示。</Hint><Acts><Btn go on={install}>更新</Btn><Out url={D.page.url}>在新窗口打开算砚</Out></Acts></Card></>
  return new Desk(bar, D.page.url)
}
const COLOUR = { page: 'page', background: 'card', text: 'text', textSecondary: 't2', border: 'line', borderStrong: 'line2', accent: 'brand', accentFill: 'fill', danger: 'bad', warning: 'warn', success: 'ok' }
/** 算砚的页面。换到别的页面再回来时不用重新打开，所以一直留着，只是隐藏。 */
export function DeskFrame() {
  const frame = useRef<HTMLIFrameElement>(null), [url, set] = useState('')
  useShared()
  if (s.desk && s.desk.url !== url) set(s.desk.url)
  useEffect(() => {
    if (!url) return
    const { origin } = new URL(url), box = frame.current!, dark = matchMedia('(prefers-color-scheme: dark)')
    // 让算砚跟着算迹的明暗和配色。消息的写法见算砚仓库的 docs/api.md
    const tell = () => { const css = getComputedStyle(box), scheme = css.colorScheme; box.contentWindow?.postMessage({ type: 'algohone:theme', scheme: ['light', 'dark'].includes(scheme) ? scheme : 'auto', colors: Object.fromEntries(Object.entries(COLOUR).map(([k, v]) => [k, css.getPropertyValue('--' + v).trim()])) }, origin) }
    const hear = (e: MessageEvent) => { if (e.source === box.contentWindow && e.origin === origin && e.data?.type === 'algohone:ready') tell() }
    addEventListener('message', hear); dark.addEventListener('change', tell)
    return () => { removeEventListener('message', hear); dark.removeEventListener('change', tell) }
  }, [url])
  return url ? <section className="desk" hidden={!s.desk}><h1 className="sr">题目</h1>{s.desk?.bar}<iframe ref={frame} title="算砚" allow="clipboard-write" src={url} /></section> : null
}

// ── 设置 ──
export async function setup() {
  const [{ makeup: m }, W, V, U] = await Promise.all([api('/api/settings'), api('/api/works'), api('/api/vault'), api('/api/update')])
  return <><Head t="设置" /><Whose /><Programs W={W} V={V} /><Card><h3>补课规则</h3><Hint>默认关闭。启用后，学生加入授课班级时，列出加入前已讲授且该学生未达标的课程。</Hint><Form on={async v => { await api('/api/settings', { on: !!v.on, line: v.line, other: !!v.other }); await say('已保存') }}><div className="set mt"><label><input type="checkbox" name="on" defaultChecked={m.on} />启用补课规则</label><label>得分率低于 <input type="number" name="line" min="1" max="100" defaultValue={m.line} className="w5" /> % 时需要补课</label><label><input type="checkbox" name="other" defaultChecked={m.other} />计入上课前的比赛成绩</label></div><Hint>无成绩的课程同样列为待补课。</Hint><Acts><button className="btn go">保存</button></Acts></Form></Card><Secrets V={V} /><Version U={U} /></>
}
/** 算衡的场次。换页再回来还在。 */
const exams = { list: null as Data[] | null, busy: false, error: '', fetching: '' }
async function loadExams() {
  Object.assign(exams, { busy: true, error: '' }); paint()
  try { exams.list = await run('/api/gauge/exams', {}) } catch (e) { exams.list = []; exams.error = (e as Error).message }
  exams.busy = false; paint()
}
export async function fetchExam(id: number | string) {
  const tell = (t: string) => { if (t) { exams.fetching = t; paint() } }
  tell('正在取得成绩')
  try {
    const r = await run('/api/gauge/fetch', { id: +id }, tell)
    exams.list = null
    note(`已取得 ${r.title}${r.held ? `。${r.held} 份代码可能含有身份信息，已存放在 private/check 中，请人工核对` : ''}`)
    go('contest', r.contest)
  } finally { exams.fetching = ''; paint() }
}
export const Fetching = () => { useShared(); return exams.fetching ? <p className="warnb" role="status">{exams.fetching}</p> : null }
function Programs({ W, V }: { W: Data; V: Data }) {
  useShared()
  const g = W.gauge, [url, set] = useState<string>(g.url), [busy, wait] = useState(false), kept = g.saved && url.trim().replace(/\/+$/, '').toLowerCase() === g.url, plain = g.connected ? g.plain : url.trim() && !/^https:/i.test(url.trim())
  useEffect(() => { if (g.connected && !exams.list && !exams.busy) void loadExams() })
  return <><Card><h3>算砚和算衡</h3><Hint>三个程序均可独立使用。未安装或未连接时，仅相应功能不可用。</Hint><ul className="rows"><li><b className="w4">算砚</b><span className="hint grow">出题、验题、造数据、发布题目、创建比赛。对应「题目」页面</span>{W.ready ? <><span className="up">{W.version}，已接入</span><A className="btn" to={link('problems')}>打开</A></> : <A className="btn go" to={link('problems')}>安装</A>}</li>
    <li><b className="w4">算衡</b><span className="hint grow">原 SyncOJ。部署在考场服务器上，使用令牌新建场次、取得成绩和代码</span>{g.connected ? <><span className="up">已连接</span><Out url={g.url}>打开算衡后台</Out><Btn on={async () => { await api('/api/gauge/leave', {}); exams.list = null; await draw(true) }}>断开</Btn></> : <span className="hint">未连接</span>}</li></ul>
    {!g.connected && <Form on={async v => { wait(true); try { await run('/api/gauge/connect', v) } finally { wait(false) } exams.list = null; await draw(true) }}><div className="fm"><label>算衡管理端的网址<input type="text" name="url" value={url} onChange={e => set(e.target.value)} required placeholder="例如 http://10.0.0.5:8000" /></label><label>访问令牌<input type="password" name="token" autoComplete="off" placeholder={kept ? '已保存，留空则不修改' : g.token ? '留空时使用环境变量中的令牌' : undefined} required={!kept && !g.token} /></label><label>名称，选填<input type="text" name="name" defaultValue={g.name} placeholder="网址可能变化时填写，例如 school" /></label></div><Remember key={String(kept)} what="令牌" on={kept} vault={V} /><Acts><button className="btn go" disabled={busy}>{busy ? '正在连接…' : '连接'}</button><span className="hint">令牌在算衡的「评测」→「题目」→「访问令牌」中签发。</span></Acts></Form>}
    {plain && <Hint>该网址未使用 https，令牌将以明文传输。请仅在考场内网或其他可信网络中使用。</Hint>}</Card>
    {g.connected && <Card><Top t="算衡场次"><Btn on={() => { void act(loadExams) }}>{exams.busy ? '正在读取…' : '刷新'}</Btn></Top><Fetching />{exams.error && <p className="warnb" role="alert">{exams.error}</p>}{exams.list?.length ? <ul className="rows">{exams.list.map(c => <li key={c.id}><b className="grow">{c.name}</b><span className="hint">{c.begin ? begun(c.begin) + '，' : ''}{c.status}</span>{c.folder && <A to={link('contest', c.folder)}>查看成绩</A>}<Btn go={c.over && !c.folder} disabled={!!exams.fetching} on={() => fetchExam(c.id)}>{c.folder ? '重新取得' : '取得成绩'}</Btn></li>)}</ul> : !exams.busy && !exams.error && <Hint>该令牌无可用场次。</Hint>}</Card>}</>
}
