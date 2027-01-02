// 代码讲评：左侧是代码和改动，右侧是讲评。讲评一边生成一边显示。
import { Fragment, useEffect, useRef, useState, type ReactNode } from 'react'
import { type Change, colour, diff, type Piece } from './highlight.ts'
import { Btn, copy } from './parts.tsx'
import { EngineDialog } from './engine.tsx'
import { type Data, safe, send, self } from './state.ts'

const text = async (r: Response) => { const t = await r.text(); try { return JSON.parse(t).error ?? t } catch { return t } }
/** 讲评的接口。出错时抛出服务端写的原因。 */
export async function ask(path: string, body?: object): Promise<Data> {
  const r = await send(path, body)
  if (!r.ok) throw Error(await text(r))
  return r.json()
}

// ── 很小的 Markdown：标题以外的段落、列表、表格、代码块、加粗、行内代码 ──
const inline = (t: string): ReactNode[] => t.split(/(`[^`]+`|\*\*.+?\*\*)/).map((x, i) => x[0] === '`' && x.length > 2 ? <code key={i}>{x.slice(1, -1)}</code> : x.startsWith('**') && x.length > 4 ? <strong key={i}>{inline(x.slice(2, -2))}</strong> : x)
const cells = (l: string) => l.trim().replace(/^\||\|$/g, '').split(/(?<!\\)\|/).map(x => x.trim().replace(/\\\|/g, '|'))
export function Markdown({ text }: { text: string }) {
  const a = text.split('\n'), out: ReactNode[] = []
  let list: { ol: boolean; start: number; items: string[] } | null = null
  const end = () => { if (list) { const { ol, start, items } = list, li = items.map((x, i) => <li key={i}>{inline(x)}</li>); out.push(ol ? <ol key={out.length} start={start}>{li}</ol> : <ul key={out.length}>{li}</ul>); list = null } }
  for (let i = 0; i < a.length; i++) {
    const l = a[i]!, m = l.match(/^\s*(?:([-*])|(\d+)[.、])\s+(.*)/)
    if (/^\s*```/.test(l)) {
      end()
      const lang = l.trim().slice(3).trim(), b: string[] = []
      while (++i < a.length && !/^\s*```/.test(a[i]!)) b.push(a[i]!)
      out.push(<Block key={out.length} text={b.join('\n')} lang={lang} />)
    } else if (/^\s*\|/.test(l)) {
      end()
      const rows: string[] = [], rule = (x?: string) => /^\s*\|[\s:|-]+$/.test(x || ''), head = rule(a[i + 1])
      for (; i < a.length && /^\s*\|/.test(a[i]!); i++) if (!rule(a[i])) rows.push(a[i]!)
      i--
      out.push(<div key={out.length} className="scroll"><table><tbody>{rows.map((r, j) => <tr key={j}>{cells(r).map((c, k) => head && !j ? <th key={k}>{inline(c)}</th> : <td key={k}>{inline(c)}</td>)}</tr>)}</tbody></table></div>)
    } else if (m) {
      if (!list || list.ol !== !!m[2]) { end(); list = { ol: !!m[2], start: +(m[2] || 1), items: [] } }
      list.items.push(m[3]!)
    } else if (l.trim()) {
      if (list && /^\s{2,}/.test(l)) list.items[list.items.length - 1] += ' ' + l.trim()
      else { end(); out.push(<p key={out.length}>{inline(l.replace(/^#+\s*/, '').trim())}</p>) }
    }
  }
  end()
  return <>{out}</>
}
const Pieces = ({ row }: { row: Piece[] }) => <>{row.map(([c, t], i) => c ? <span key={i} className={'c-' + c}>{t}</span> : t)}</>
const Block = ({ text, lang }: { text: string; lang: string }) => <pre>{lang === 'diff' ? text.split('\n').map((l, i) => <div key={i} className={l[0] === '-' ? 'del' : l[0] === '+' ? 'add' : ''}>{l || ' '}</div>) : colour(text, lang).map((r, i) => <Fragment key={i}>{i > 0 && '\n'}<Pieces row={r} /></Fragment>)}</pre>

// ── 代码 ──
/** 一行里的各段，marks 里的区间另外标出。 */
function Line({ row, marks }: { row: Piece[]; marks: [number, number][] }) {
  const out: ReactNode[] = []
  let at = 0
  for (const [c, t] of row) {
    for (let i = 0; i < t.length;) {
      const p = at + i, m = marks.find(x => x[1] > p), on = !!m && m[0] <= p, end = Math.min(t.length, m ? (on ? m[1] : m[0]) - at : t.length), x = t.slice(i, end), piece = c ? <span className={'c-' + c}>{x}</span> : x
      out.push(on ? <mark key={p}>{piece}</mark> : <Fragment key={p}>{piece}</Fragment>)
      i = end
    }
    at += t.length
  }
  return <>{out}</>
}
const lines = (t?: string) => (t || '').replace(/\r\n?/g, '\n').replace(/\n$/, '')
/** 讲评里写的“错误行”。 */
export function wrong(t: string) {
  const out = new Set<number>(), m = t.match(/错误行[：:]\s*([\d\s,，、\-–~到至]+)/)
  m?.[1]!.split(/[,，、]/).forEach(x => { const [a, b] = x.split(/[-–~到至]/).map(Number); if (a) for (let i = a; i <= (b || a); i++) out.add(i) })
  return out
}
const TABS = ['原代码', '改动', '改好的代码']
function Code({ R, lang, busy, tab, turn, note }: { R: Data; lang: string; busy: boolean; tab: number; turn: (i: number) => void; note: string }) {
  const box = useRef<HTMLDivElement>(null), [said, say] = useState(''), bad = tab ? new Set<number>() : wrong(parts(R.text || '')['错在哪里'] || '')
  const key = JSON.stringify([tab, R.code, R.fixed]), old = lines(R.code), fix = lines(R.fixed)
  // 换一页时，转到第一处错误或改动
  useEffect(() => { const b = box.current!, x = b.querySelector<HTMLElement>(tab === 1 ? '.del,.add' : '.hit'); b.scrollTop = tab < 2 && x ? Math.max(0, x.offsetTop - b.offsetTop - b.clientHeight / 3) : 0 }, [key])
  const a = colour(old, lang), b = tab && R.fixed ? colour(fix, lang) : [], D: Change[] = tab === 1 && R.fixed ? diff(old.split('\n'), fix.split('\n')) : []
  const row = (i: number, no: (number | string)[], row: Piece[], cls: string, mark?: string, marks: [number, number][] = []) => <div key={i} className={cls}>{no.map((n, j) => <i key={j}>{n}</i>)}{mark != null && <b>{mark}</b>}<span><Line row={row} marks={marks} /></span></div>
  const del = D.filter(x => x[0] === '-').length, add = D.filter(x => x[0] === '+').length
  return <div className="code"><div className="tabs" role="tablist">{TABS.map((t, i) => <button key={t} type="button" role="tab" aria-selected={i === tab} disabled={i > 0 && (!R.fixed || busy)} onClick={() => turn(i)}>{t}</button>)}{tab === 1 ? <span className="sum" role="img" aria-label={`删除 ${del} 行，新增 ${add} 行`}><b className="down">−{del}</b><b className="up">+{add}</b></span> : <span>{note}</span>}
    <button type="button" onClick={() => void copy(tab && R.fixed ? R.fixed : R.code).then(() => '已复制', () => '无法复制，请手动选择').then(t => { say(t); setTimeout(() => say(''), 1500) })}>{said || (tab === 1 ? '复制改好的代码' : '复制代码')}</button></div>
    <div className={'lines' + (tab === 1 ? ' both' : '')} ref={box} tabIndex={0}><div>{D.length ? D.map(([m, i, j, marks], n) => row(n, [i < 0 ? '' : i + 1, j < 0 ? '' : j + 1], (m === '+' ? b[j] : a[i])!, m === '-' ? 'del' : m === '+' ? 'add' : '', m, marks)) : (tab === 2 && R.fixed ? b : a).map((r, i) => row(i, [i + 1], r, bad.has(i + 1) ? 'hit' : ''))}</div></div></div>
}

// ── 讲评 ──
const TITLES = ['一句话', '你的思路', '错在哪里', '反例', '怎么改', '记住一点']
export const parts = (t: string): Record<string, string> => Object.fromEntries(t.split(/^## /m).slice(1).map(x => { const n = x.indexOf('\n'); return n < 0 ? [x.trim(), ''] : [x.slice(0, n).trim(), x.slice(n + 1).trim()] }))
function Text({ R, busy, solo }: { R: Data; busy: boolean; solo: boolean }) {
  const p = parts(R.text || ''), b = R.before, c = b?.case
  const io = (t: string, x: string, k = '') => <div className={k}><span>{t}</span><pre>{x.trim()}</pre></div>
  return <div className="said">{b?.error && <p className="warnb">未在本机运行该代码：{b.error}</p>}{R.after && !R.ok && !busy && <p className="warnb">改好的代码未全部通过本机验证，请勿直接提供给学生。</p>}
    {!R.text && !busy && !b && <p className="empty">请选择{solo ? '提交' : '学生和提交'}，然后点击「开始讲评」。</p>}
    {TITLES.filter(t => p[t] != null || t === '反例' && c).map(t => <section key={t} className={'card' + (t === '一句话' ? ' lead' : '')}>{t !== '一句话' && <h3>{t}</h3>}{t === '反例' && c && <div className="io">{io('输入', c.input)}{io(`你的输出${c.status === 'OK' ? '' : `（${c.status}）`}`, c.yours || '（无输出）', 'no')}{io('正确输出', c.right, 'yes')}</div>}
      {p[t] != null && <Markdown text={t === '错在哪里' ? p[t].replace(/^[*\s]*错误(行|原因)[：:].*\n?/gm, '') : p[t]} />}</section>)}
    {R.verdict && <section className="card"><details><summary className="hint">教师参考：验证过程</summary><Markdown text={R.verdict} />{R.seconds && <p className="hint">用时：{Object.entries(R.seconds).map(([k, v]) => `${k} ${v} 秒`).join('，')}</p>}</details></section>}</div>
}
const STEPS = [['备题', '备题'], ['找到反例', '寻找反例'], ['讲完主要错误', '思路和主要错误'], ['讲解写完', '反例和改法'], ['全部完成', '验证改好的代码']] as const
function Steps({ at, began }: { at: Data; began: number }) {
  const [, tick] = useState(0)
  useEffect(() => { if (!began) return; const t = setInterval(() => tick(x => x + 1), 1000); return () => clearInterval(t) }, [began])
  const now = began ? STEPS.findIndex(([k]) => at[k] == null) : -1
  return <ol className="prog">{STEPS.map(([k, t], i) => <li key={k} className={at[k] != null ? 'ok' : i === now ? 'now' : ''}>{t}{at[k] != null ? `：第 ${at[k]} 秒` : i === now && `：${Math.round((Date.now() - began) / 1e3)} 秒`}</li>)}</ol>
}

/** base 是这场比赛的讲评接口的前缀。label 和 student 是先选中的题目和学生。 */
export function Review({ base, label = '', student = '', onTitle }: { base: string; label?: string; student?: string; onTitle?: (title: string, note: string) => void }) {
  const [L, setL] = useState<Data>(null), [name, pick] = useState(''), [R, setR] = useState<Data>(null), [tab, turn] = useState(0), [err, fail] = useState(''), [big, grow] = useState(false), [setting, set] = useState(false)
  // 正在讲评时，开始的时间和已经做完的步骤
  const [began, begin] = useState(0), [took, step] = useState<Data>({}), live = useRef(true), busy = began > 0
  const items: Data[] = L?.items || [], now = items.find(x => x.name === name), last = (problem: string, who?: string) => items.findLast(x => x.problem === problem && (who == null || x.who === who)) || null
  const list = async () => { const found = await ask(base + '/api/list'); if (live.current) setL(found); return found }
  const open = async (next?: string) => {
    pick(next || ''); setR(null); turn(0); fail('')
    if (!next) return
    try { const v = await ask(`${base}/api/get?name=${encodeURIComponent(next)}`); if (live.current) pick(cur => { if (cur === next) setR(v); return cur }) } catch (e) { fail((e as Error).message) }
  }
  useEffect(() => {
    live.current = true
    list().then(found => {
      onTitle?.(found.title, found.note)
      const p = found.problems.some((p: Data) => p.id === safe(label)) ? safe(label) : found.problems[0]?.id, own = found.items.filter((x: Data) => x.problem === p), who = own.some((x: Data) => x.who === student) ? student : own[0]?.who
      return open(own.findLast((x: Data) => x.who === who)?.name)
    }).catch(e => fail(e.message))
    return () => { live.current = false }
  }, [base, label, student])
  // 命令行里也可能讲评，隔一会儿更新哪些已经讲评过
  useEffect(() => { if (busy) return; const t = setInterval(() => { if (!document.hidden) list().catch(() => {}) }, 15000); return () => clearInterval(t) }, [base, busy])
  async function go() {
    const got: Data = { code: R.code, text: '' }, put = () => { if (live.current) setR({ ...got }) }
    begin(Date.now()); step({}); fail(''); turn(0); put()
    try {
      const r = await send(base + '/api/review', { name })
      if (!r.ok) throw Error(await text(r))
      const read = r.body!.getReader(), dec = new TextDecoder()
      let buf = '', end = false
      for (;;) {
        const { done, value } = await read.read()
        if (done) break
        buf += dec.decode(value, { stream: true })
        const rows = buf.split('\n')
        buf = rows.pop()!
        for (const row of rows) {
          const [t, v] = JSON.parse(row)
          if (t === 'text') got.text += v; else if (t === 'facts') got.before = v; else if (t === 'time') { if (live.current) step(v) } else if (t === 'error') throw Error(v)
          else if (t === 'done') { Object.assign(got, v); end = true }
        }
        put()
      }
      if (!end) throw Error('连接中断，请查看命令行窗口中的错误信息。')
      await list()
    } catch (e) { if (live.current) fail((e as Error).message) }
    if (live.current) begin(0)
  }
  const score = (x: Data) => x.score == null ? '未评测' : x.score + ' 分', people = [...new Set<string>(items.filter(x => x.problem === now?.problem).map(x => x.who))]
  const at = R?.seconds || took
  return <div className={'rv' + (big ? ' large' : '')}><div className="bar0"><label>题目<select value={now?.problem ?? ''} disabled={busy} onChange={e => { const p = e.target.value; void open((last(p, now?.who) || last(p, items.find(x => x.problem === p)?.who))?.name) }}>{L?.problems.map((p: Data) => <option key={p.id} value={p.id}>{p.id}　{p.title}</option>)}</select></label>
    {!L?.solo && <label>学生<select value={now?.who ?? ''} disabled={busy} onChange={e => void open(last(now!.problem, e.target.value)?.name)}>{people.map(w => <option key={w} value={w}>{w}　{score(last(now!.problem, w))}</option>)}</select></label>}
    <label>提交<select value={name} disabled={busy} onChange={e => void open(e.target.value)}>{items.filter(x => x.problem === now?.problem && x.who === now?.who).reverse().map((x, i) => <option key={x.name} value={x.name}>第 {x.no} 次　{score(x)}{!i && '（最后一次）'}{x.done && '　已讲评'}</option>)}</select></label>
    <Btn go disabled={!R || busy} on={go}>{R?.text && !busy ? '重新讲评' : '开始讲评'}</Btn><span className="x q"><Btn aria-pressed={big} on={() => grow(!big)}>放大字号</Btn><Btn on={() => set(true)}>设置</Btn></span></div>
    {(busy || R?.seconds) && <Steps at={at} began={began} />}{err && <p className="warnb" role="alert">{err}</p>}
    {R && <div className="cols"><Code R={R} lang={name.match(/\.(\w+)$/)?.[1] || 'cpp'} busy={busy} tab={tab} turn={turn} note={L.solo || self() ? `${now?.problem} 题` : `${now?.who}，${now?.problem} 题`} /><Text R={R} busy={busy} solo={!!L.solo} /></div>}
    {setting && <EngineDialog base={base} close={() => set(false)} />}</div>
}
