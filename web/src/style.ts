// 样式：配色取自 style.json（三个程序共用），外层页面给出配色时用外层的。
import { HOST } from './embed.ts'
import rules from './style.css'
import S from './style.json' with { type: 'json' }

type Name = keyof typeof S.light
const SHORT: Record<Name, string> = { page: 'page', card: 'card', text: 'text', text2: 't2', line: 'line', lineStrong: 'line2', accent: 'blue', accentText: 'brand', accentFill: 'fill', danger: 'bad', warning: 'warn', success: 'ok' }
const own = (k: Name) => `light-dark(${S.light[k]},${S.dark[k]})`
const vars = (Object.keys(SHORT) as Name[]).map(k => `--${SHORT[k]}:${HOST[k] ? `var(${HOST[k]},${own(k)})` : own(k)}`).join(';')
/** 外层给了配色时，文字用的蓝色和页面底色跟着外层的颜色算。 */
const follow = '--brand:color-mix(in srgb,var(--blue) 72%,var(--text))'
export const css = `[data-at]{${vars}}[data-at=panel],[data-theme=outer] [data-at]{${follow}}[data-at=panel]{--page:color-mix(in srgb,var(--text) 4%,var(--card))}${rules}`
