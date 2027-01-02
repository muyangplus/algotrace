// DeepSeek Harness 的面板：左侧列表里的一项，和打开后的页面。
import { useEffect } from 'react'
import { App, Root } from './app.tsx'
import { Icon } from './parts.tsx'
import { draw, s } from './state.ts'

s.host = 'panel'
s.base = '/algotrace'
/** 同时装有算砚插件时，题目在算砚里处理。没有安装时，这个地址不返回 JSON。 */
const look = async () => { s.beside = await fetch('/algohone/api/verify').then(r => r.json()).then(x => x.ok === true, () => false) }
function Panel() {
  useEffect(() => { void look().then(() => draw(!!s.R)) }, [])
  return <Root><App /></Root>
}
/** slots 是 DeepSeek Harness 提供的界面位置。 */
interface Context { effect: (run: () => () => void, name: string) => void; slots: { inject: (slot: string, run: () => unknown) => () => void; register: (at: object, view: unknown) => unknown } }
export const inject = ['slots']
export function apply(ctx: Context) {
  ctx.effect(() => {
    const off = [
      ctx.slots.inject('sidebar.panellist', () => ctx.slots.register({ name: 'sidebar.panellist', id: 'algotrace', order: 31, label: () => '算迹' }, ({ size }: { size: number }) => <Icon n="up" size={size} />)),
      ctx.slots.inject('main', () => ctx.slots.register({ name: 'main', key: 'algotrace' }, Panel)),
    ]
    return () => off.forEach(f => f())
  }, 'algotrace: panel')
}
