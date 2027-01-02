// 算迹和外层网页之间的消息。名称和字段是对外接口，见 docs/embedding.md。

/** 外层页面的变量：DeepSeek Harness 的主题里有，嵌在别的网页里时由 embed.ts 写入。 */
export const HOST: Record<string, string> = { page: '--at-host-page', card: '--dsw-alias-bg-base', text: '--dsw-alias-label-primary', text2: '--dsw-alias-label-secondary', line: '--dsw-alias-border-l2', lineStrong: '--dsw-alias-border-l3', accent: '--dsw-static-blue-500', accentFill: '--dsw-static-blue-600', danger: '--dsw-alias-label-danger', warning: '--dsw-alias-label-warning', success: '--dsw-alias-detail-success' }
const COLORS: Record<string, string> = { page: HOST.page!, background: HOST.card!, text: HOST.text!, textSecondary: HOST.text2!, border: HOST.line!, borderStrong: HOST.lineStrong!, accent: HOST.accent!, accentFill: HOST.accentFill!, danger: HOST.danger!, warning: HOST.warning!, success: HOST.success! }
const SCHEMES: Record<string, string> = { light: 'light', dark: 'dark', auto: 'light dark' }

/** 读一条配色消息，后一条完全取代前一条；不认识的名称和不是颜色的值不采用。不是配色消息时返回 null。 */
export function readTheme(data: any, isColor: (value: string) => boolean) {
  if (data?.type !== 'algotrace:theme') return null
  const given = data.colors && typeof data.colors === 'object' ? data.colors : {}
  const colour = (name: string): string => { const v = Object.hasOwn(given, name) ? given[name] : ''; return typeof v === 'string' && v.length <= 200 && !/var\(/i.test(v) && isColor(v) ? v : '' }
  return {
    scheme: typeof data.scheme === 'string' && Object.hasOwn(SCHEMES, data.scheme) ? SCHEMES[data.scheme]! : SCHEMES.auto!,
    colours: Object.entries(COLORS).map(([name, v]) => [v, colour(name) || (name === 'accentFill' ? colour('accent') : '')] as const),
  }
}

/** 允许嵌入算迹的网页；没有设置，或者不是嵌入打开时为空。 */
export const outer = typeof window !== 'undefined' && window.parent !== window && document.querySelector<HTMLMetaElement>('meta[name=algotrace-embed]')?.content || ''
const tell = (m: object) => { if (outer) window.parent.postMessage({ api: 1, ...m }, outer) }
/** 告诉外层现在打开的页面。link 可以接在网址的 # 后面；title 不含学生姓名。 */
export const tellLocation = (link: string, title: string) => tell({ type: 'algotrace:location', link, title })
export function followTheme() {
  if (!outer) return
  addEventListener('message', e => {
    const t = e.origin === outer && e.source === window.parent && readTheme(e.data, v => CSS.supports('color', v))
    if (!t) return
    const { style, dataset } = document.documentElement
    style.colorScheme = t.scheme
    for (const [k, v] of t.colours) { if (v) style.setProperty(k, v); else style.removeProperty(k) }
    dataset.theme = t.colours.some(([, v]) => v) ? 'outer' : ''
  })
  tell({ type: 'algotrace:ready' })
}
