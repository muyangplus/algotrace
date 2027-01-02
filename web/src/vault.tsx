// 加密保存的密码和密钥：表单中的「记住」选项，「设置」中的管理。
import { useState } from 'react'
import { Acts, Btn, Card, Form, Hint } from './parts.tsx'
import { api, type Data, say } from './state.ts'

/** 默认不勾选，保存过的默认勾选；取消勾选后提交，即删除已保存的内容。 */
export const Remember = ({ what, on, vault }: { what: string; on: boolean; vault: Data }) => <><div className="set mt"><label><input type="checkbox" name="remember" defaultChecked={on} disabled={!vault.ready} />记住{what}</label></div>
  <Hint>{!vault.ready ? '当前的 Python 中未找到可用的加密库，不能保存。' : vault.locked ? '已设置主密码。保存前，请先在「设置」的「已保存的密码和密钥」中输入主密码。' : `勾选后在本机加密保存，下次无需重新填写。公用电脑请勿勾选。`}</Hint></>

const KIND: Record<string, string> = { oj: 'OJ 密码', gauge: '算衡令牌', api: 'API 密钥' }
type Doing = '' | 'master' | 'cancel' | 'clear'
export function Secrets({ V }: { V: Data }) {
  const [doing, turn] = useState<Doing>('')
  const after = async (text: string) => { turn(''); await say(text, true) }
  const save = async (v: Record<string, string>) => {
    if (doing === 'master' && v.password !== v.again) throw Error('两次输入的主密码不一致')
    await api('/api/vault/master', { old: v.old, password: doing === 'master' ? v.password : '' }); await after(doing === 'master' ? '已设置主密码' : '已取消主密码')
  }
  const secret = (name: string, title: string, fresh = false) => <label>{title}<input type="password" name={name} required minLength={fresh ? 8 : undefined} autoComplete="off" /></label>
  return <Card><h3>已保存的密码和密钥</h3><Hint>使用 AES-256-GCM 加密保存在本机。{V.master ? '由主密码保护，每次启动算迹后输入一次。' : '密钥文件存放在用户文件夹中，仅复制数据文件夹无法解密。能够使用当前系统账号的人和程序仍可解密，设置主密码可以降低该风险。'}</Hint>
    {V.error && <p className="warnb" role="alert">{V.error}</p>}
    {V.list.length > 0 ? <ul className="rows">{V.list.map((x: Data) => <li key={x.kind + x.slot}><b className="w4">{KIND[x.kind]}</b><span className="grow">{x.slot}</span><span className="hint">{x.at.slice(0, 10)}</span><Btn on={async () => { await api('/api/vault/remove', { kind: x.kind, slot: x.slot }); await after('已删除') }}>删除</Btn></li>)}</ul> : !V.error && <Hint>暂无已保存的内容。登录 OJ、连接算衡或填写 API 密钥时，勾选「记住」后保存。</Hint>}
    {V.locked && !doing && <Form on={async v => { await api('/api/vault/unlock', v); await after('已解锁') }}><div className="fm">{secret('password', '主密码')}</div><Acts><button className="btn go">解锁</button><Btn on={() => turn('clear')}>忘记主密码</Btn></Acts></Form>}
    {(doing === 'master' || doing === 'cancel') && <Form key={doing} on={save}><div className="fm">{V.master && secret('old', '当前主密码')}{doing === 'master' && <>{secret('password', '新主密码，至少 8 个字符', true)}{secret('again', '再次输入新主密码', true)}</>}</div>{doing === 'master' && <Hint>主密码不保存。忘记后无法找回，只能清除全部内容并重新填写。</Hint>}<Acts><button className="btn go">{doing === 'master' ? '保存主密码' : '取消主密码'}</button><Btn on={() => turn('')}>返回</Btn></Acts></Form>}
    {doing === 'clear' && <Acts><span>将删除全部已保存的密码和密钥，以及主密码，删除后不可恢复。</span><Btn on={async () => { await api('/api/vault/remove', { all: true }); await after('已全部清除') }}>确认清除</Btn><Btn on={() => turn('')}>取消</Btn></Acts>}
    {!doing && !V.locked && V.ready && <Acts>{!V.error && <Btn on={() => turn('master')}>{V.master ? '更换主密码' : '设置主密码'}</Btn>}{V.master && !V.error && <Btn on={() => turn('cancel')}>取消主密码</Btn>}{(V.list.length > 0 || V.master || V.error) && <Btn on={() => turn('clear')}>全部清除</Btn>}</Acts>}</Card>
}
