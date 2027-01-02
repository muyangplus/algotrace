// 更新：「设置」中的版本信息和更新设置，以及询问是否更新的窗口。
import { Dialog } from '@base-ui/react/dialog'
import { useEffect, useRef, useState } from 'react'
import { writing } from './kits.ts'
import { Acts, Btn, Card, Form, Hint } from './parts.tsx'
import { Markdown } from './review.tsx'
import { api, clock, type Data, draw, paint, s, send } from './state.ts'

const sleep = (ms: number) => new Promise(r => setTimeout(r, ms))
const DONE = 'algotrace-updated'
const program = () => s.host === 'panel' ? ' DeepSeek Harness' : '打开算迹的程序'
/** 更新日志里的标题改为加粗，链接只留文字。 */
export const plain = (t: string) => t.replace(/^#+\s*(.+)$/gm, '**$1**').replace(/\[([^\]]+)\]\([^)\s]*\)/g, '$1')
const Notes = ({ list }: { list: Data[] }) => <div className="notes said" tabIndex={0} role="group" aria-label="更新日志">{list.map((n, i) => <details key={n.version} open={!i}><summary>{n.version}</summary><Markdown text={plain(n.text) || '该版本未提供更新日志。'} /></details>)}</div>

async function look() { s.update = await api('/api/update'); paint() }
const ask = () => { s.updating = true; paint() }
/** 正在填写内容或已打开其他窗口时，不打断。 */
const occupied = () => { const e = document.activeElement; return !!document.querySelector('[role=dialog]') || writing() || e instanceof HTMLElement && e.matches('input:not([type=checkbox], [type=radio]), textarea, select') }

/** 定期读取更新情况，需要时打开窗口。嵌在其他网页中时不主动打开。 */
export function Updates() {
  useEffect(() => {
    let off = false
    const see = async () => {
      if (document.visibilityState !== 'visible' || s.updating) return
      try { await look() } catch { return }
      if (!off && s.update.ask && s.host !== 'frame' && !occupied()) ask()
    }
    const done = s.host === 'page' && sessionStorage.getItem(DONE)
    if (done) { sessionStorage.removeItem(DONE); setTimeout(() => { s.notice = done; paint() }, 800) }
    // 算迹启动后稍等片刻才检查
    const first = setTimeout(see, 6000), timer = setInterval(see, 60000)
    return () => { off = true; clearTimeout(first); clearInterval(timer) }
  }, [])
  return s.updating && s.update ? <Window /> : null
}

type Phase = '' | 'install' | 'restart'
function Window() {
  const box = useRef<HTMLDivElement>(null), later = useRef<HTMLButtonElement>(null), [phase, turn] = useState<Phase>(''), [bad, warn] = useState(''), U = s.update
  useEffect(() => { const t = setInterval(() => { if (phase !== 'restart') void look().catch(() => {}) }, phase ? 700 : 3000); return () => clearInterval(t) }, [phase])
  const close = () => {
    if (phase) return
    s.updating = false; paint()
    if (U.ask) void api('/api/update', { do: 'later' }).then(u => { s.update = u; paint() }, () => {})
    if (s.route.page === 'setup') void draw(true)
  }
  const restart = async () => {
    turn('restart')
    await api('/api/update', { do: 'restart' })
    // 新的算迹不接受这一页原来的令牌，以此判断已经重新启动
    for (let i = 0; i < 60; i++) {
      await sleep(1000)
      const r = await send('/api/update').catch(() => null)
      if (r?.status === 403) { sessionStorage.setItem(DONE, `已更新到 ${s.update.installed}`); return location.reload() }
    }
    throw Error('算迹未能重新启动。请在命令行重新运行 python -m algotrace web。')
  }
  const go = async () => {
    warn('')
    try {
      if (!U.restart) { turn('install'); s.update = await api('/api/update', { do: 'install', version: U.latest }); paint() }
      if (s.update.restart && s.update.restartable) await restart()
    } catch (e) { warn((e as Error).message) }
    turn('')
  }
  const wait = U.restart && !U.restartable, none = !U.restart && !U.installable, busy = !phase && U.tasks.length > 0
  return <div ref={box}><Dialog.Root open onOpenChange={on => { if (!on) close() }} disablePointerDismissal><Dialog.Portal container={box}><Dialog.Backdrop className="veil" /><Dialog.Popup className="dialog up0" initialFocus={later}>
    <Dialog.Title render={<h3 />}>{U.restart ? wait ? '更新已安装' : '重新启动后使用新版本' : none ? '暂无可安装的更新' : `更新到 ${U.latest}`}</Dialog.Title>
    {!none && <Hint>{wait ? `已安装 ${U.installed}，当前运行的仍为 ${U.running}。请重新启动${program()}，在此之前部分操作可能失败。` : U.restart ? `已安装 ${U.installed}，当前运行的仍为 ${U.running}。重新启动后自动刷新页面，未保存的内容将丢失，请先保存。`
      : `当前版本 ${U.running}。${U.restartable ? '安装后自动重新启动并刷新页面，未保存的内容将丢失，请先保存。' : `安装后需要重新启动${program()}。`}比赛、代码和班级等数据不受影响。`}</Hint>}
    {!U.restart && !none && <Notes list={U.notes} />}
    {busy && <p className="warnb mt" role="status">正在进行：{U.tasks.join('、')}。请在完成后更新。</p>}
    {phase && <p className="warnb mt" role="status">{phase === 'restart' ? '正在重新启动，完成后自动刷新页面' : U.say || '正在准备更新'}</p>}
    {bad && <p className="warnb down mt pre" role="alert">{bad}</p>}
    <div className="acts end"><button ref={later} type="button" className="btn" disabled={!!phase} onClick={close}>{wait || none ? '关闭' : '稍后'}</button>{!wait && !none && <Btn go disabled={!!phase || busy} on={go}>{U.restart ? '重新启动' : U.restartable ? '更新并重新启动' : '更新'}</Btn>}</div>
  </Dialog.Popup></Dialog.Portal></Dialog.Root></div>
}

const LINES: [string, (m: Data) => boolean][] = [['直接连接', m => m.id === m.source], ['GitHub 加速源', m => m.source === 'github' && m.id !== 'github'], ['npm 镜像源', m => m.source === 'npm' && m.id !== 'npm']]
/** 「设置」中的版本和更新设置。 */
export function Version({ U }: { U: Data }) {
  const [busy, wait] = useState(false), { settings: o } = U
  useEffect(() => { s.update = U; paint() }, [U])
  const save = async (settings: object) => { await api('/api/update', { do: 'settings', settings }); await draw(true) }
  const check = async () => { wait(true); try { await api('/api/update', { do: 'check' }) } catch { /* 原因记在 error 里 */ } wait(false); await draw(true) }
  const turn = (name: string, text: string, off = false) => <label><input type="checkbox" checked={o[name] && !off} disabled={off} onChange={e => void save({ [name]: e.target.checked })} />{text}</label>
  return <Card><h3>版本与更新</h3><ul className="rows"><li><b>{U.running}</b><span className={U.available || U.restart ? 'up' : 'hint'}>{U.restart ? `已安装 ${U.installed}，重新启动后生效` : U.available ? `可更新到 ${U.latest}` : U.latest ? '已是最新版本' : '尚未检查更新'}</span><span className="hint grow">{U.checked && `上次检查：${clock(U.checked)}`}</span>
    <Btn disabled={busy || !!U.active} on={check}>{busy ? '正在检查…' : '检查更新'}</Btn>{(U.installable || U.restart) && <Btn go on={ask}>{U.restart ? U.restartable ? '重新启动' : '查看说明' : `更新到 ${U.latest}`}</Btn>}</li></ul>
    {U.error && <p className="warnb pre" role="alert">{U.error}</p>}{U.manual && <p className="warnb">{U.manual}</p>}
    <div className="set mt">{turn('check', '每天检查更新')}{turn('auto', '自动安装新版本', !o.check)}</div>
    <Hint>{o.check && o.auto ? U.git ? '安装前先询问。程序由 Git 取得，存在未提交的改动时不更新。' : '网页打开时，安装前先询问；网页未打开时，由 Agent 平台中的算迹在后台安装。' : '发现新版本时，仅在「设置」处标记，不主动询问。'}更新不改动数据文件夹。{U.last && `最近一次更新：${U.last.from} 至 ${U.last.to}，${clock(U.last.at)}。`}</Hint>
    <details className="more" open={o.proxy !== '' || o.mirror !== 'auto' || undefined}><summary>更新线路和代理</summary><Form key={o.mirror + o.proxy} on={save}><div className="fm"><label>更新线路<select name="mirror" defaultValue={o.mirror}><option value="auto">自动选择</option>{LINES.map(([label, fits]) => <optgroup key={label} label={label}>{U.mirrors.filter(fits).map((m: Data) => <option key={m.id} value={m.id}>{m.name}</option>)}</optgroup>)}</select></label><label>代理地址，选填<input type="text" name="proxy" defaultValue={o.proxy} placeholder="例如 http://127.0.0.1:7890" /></label></div><Hint>检查新版本和下载均使用所选线路。自动选择时优先直接连接，无法连接时使用加速源和镜像源，下载使用最快的线路。任何线路提供的内容，签名正确才会安装。</Hint><Acts><button className="btn go">保存</button></Acts></Form></details></Card>
}
