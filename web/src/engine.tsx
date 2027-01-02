// 讲评方式：选择 Agent 平台或 API、模型和思考深度。
import { Dialog } from '@base-ui/react/dialog'
import { useEffect, useRef, useState } from 'react'
import { Btn, Hint } from './parts.tsx'
import { ask } from './review.tsx'
import type { Data } from './state.ts'

const ABOUT = { agent: '使用本机已登录的平台，消耗该平台的额度。', api: '按服务商的标准计费。密钥默认仅保存在内存中，关闭程序后需要重新填写；也可以预先设置环境变量。' }
const flat = (u: string) => u.trim().replace(/\/+$/, ''), hostOf = (u: string) => { try { return new URL(u).hostname } catch { return '' } }
interface Choice { kind: 'agent' | 'api'; agent: string; base: string; key: string; model: string; effort: string; remember: boolean }

export function EngineDialog({ base: root, close }: { base: string; close: () => void }) {
  const box = useRef<HTMLDivElement>(null), [S, load] = useState<Data>(null), [v, put] = useState<Choice | null>(null), [models, list] = useState<string[] | null>(null), [bad, warn] = useState(''), [busy, wait] = useState(false)
  useEffect(() => { ask(root + '/api/engine').then(x => { const own = x.agents.some((a: Data) => a.id === x.engine); load(x); put({ kind: own ? 'agent' : 'api', agent: own ? x.engine : x.agents[0].id, base: x.base, key: '', model: x.models[own ? x.engine : x.base] || '', effort: x.effort, remember: x.saved.includes(x.base) }) }).catch(e => warn(e.message)) }, [root])
  const a = v && S.agents.find((x: Data) => x.id === v.agent), p = v && S.presets.find((x: Data) => x.base === flat(v.base)), api = v?.kind === 'api', claude = p?.id === 'claude'
  /** 换了平台或服务商，模型改为那里上次用的。 */
  const turn = (x: Partial<Choice>) => { const n = { ...v!, key: '', ...x }; put({ ...n, model: S.models[n.kind === 'api' ? flat(n.base) : n.agent] || '', remember: S.saved.includes(flat(n.base)) }); list(null); warn('') }
  const save = async () => {
    if (api && !v.model.trim() && !claude) return warn('请填写模型名称')
    try { await ask(root + '/api/engine', { engine: api ? 'api' : v!.agent, model: v!.model, effort: v!.effort, ...(api && { key: v.key, base: v.base, ...(S.vault.ready && { remember: v.remember }) }) }); close() } catch (e) { warn((e as Error).message) }
  }
  const fetchModels = async () => { warn(''); wait(true); try { list((await ask(root + '/api/models', { base: v!.base, key: v!.key })).models) } catch (e) { warn((e as Error).message) } wait(false) }
  const have = p ? p.key : S && v && flat(v.base) === S.base && S.key, host = v ? hostOf(v.base) : ''
  const to = !v ? '' : !api ? a.to : claude ? S.host || 'Anthropic' : p?.local || ['localhost', '127.0.0.1'].includes(host) ? '' : p ? `${p.label}（${host}）` : host || '所填写的地址'
  return <div ref={box}><Dialog.Root open onOpenChange={on => { if (!on) close() }}><Dialog.Portal container={box}><Dialog.Backdrop className="veil" /><Dialog.Popup className="dialog"><Dialog.Title render={<h3 />}>讲评方式</Dialog.Title>
    {v && <form onSubmit={e => { e.preventDefault(); void save() }}><div className="set">{([['agent', 'Agent 平台'], ['api', 'API']] as const).map(([k, t]) => <label key={k}><input type="radio" name="kind" checked={v.kind === k} onChange={() => turn({ kind: k })} />{t}</label>)}</div><Hint>{ABOUT[v.kind]}</Hint>
      {!api ? <label>平台<select value={v.agent} onChange={e => turn({ agent: e.target.value })}>{S.agents.map((x: Data) => <option key={x.id} value={x.id}>{x.label}{!x.ready && '（未检测到）'}</option>)}</select></label>
        : <><label>服务商<select value={p?.id ?? ''} onChange={e => turn({ base: S.presets.find((x: Data) => x.id === e.target.value)?.base ?? '' })}>{S.presets.map((x: Data) => <option key={x.id} value={x.id}>{x.label}</option>)}<option value="">自定义（OpenAI 兼容）</option></select></label>
          <label>接口地址<input type="text" value={v.base} readOnly={claude} onChange={e => put({ ...v, base: e.target.value })} autoComplete="off" spellCheck={false} placeholder="https://" /></label>
          <label>API 密钥<input type="password" value={v.key} onChange={e => put({ ...v, key: e.target.value })} autoComplete="off" placeholder={have ? '已填写，留空则不修改' : p?.local ? '本机服务通常不需要' : p?.env ? '未填写，也可设置环境变量 ' + p.env : '未填写'} /></label>
          <div className="set"><label><input type="checkbox" checked={v.remember} disabled={!S.vault.ready} onChange={e => put({ ...v, remember: e.target.checked })} />记住密钥</label></div><Hint>{!S.vault.ready ? '当前的 Python 中未找到可用的加密库，不能保存。' : S.vault.locked ? '已设置主密码，请先输入主密码：网页在「设置」页，命令行请重新运行命令。' : '勾选后在本机加密保存。公用电脑请勿勾选。'}</Hint></>}
      <label>模型<span className="q"><input type="text" value={v.model} onChange={e => put({ ...v, model: e.target.value })} list="at-models" autoComplete="off" spellCheck={false} placeholder={api ? claude ? '默认为 opus' : '请填写或选择模型名称' : '留空则使用平台的默认模型'} />{api && <Btn disabled={busy} on={fetchModels}>{models ? `已取得 ${models.length} 个模型` : '取得模型清单'}</Btn>}</span><datalist id="at-models">{models?.map(x => <option key={x} value={x} />)}</datalist></label>
      <label>思考深度<select value={v.effort} onChange={e => put({ ...v, effort: e.target.value })}><option value="low">低，耗时较短</option><option value="medium">中</option><option value="high">高，耗时较长</option></select></label>
      <p className="warnb">{!api && !a.ready && '未检测到该平台，请先安装并登录。'}{to ? `讲评时，题面和去除身份信息后的代码将发送给${/^[\w(]/.test(to) ? ' ' : ''}${to}。学生姓名不发送。` : '使用本机的模型服务，题面和代码不发送到其他计算机。'}</p>
      {bad && <p className="warnb down" role="alert">{bad}</p>}<div className="acts end"><Btn on={close}>取消</Btn><button className="btn go">保存</button></div></form>}
    {!v && <><Hint>{bad || '正在读取'}</Hint><div className="acts end"><Btn on={close}>关闭</Btn></div></>}</Dialog.Popup></Dialog.Portal></Dialog.Root></div>
}
