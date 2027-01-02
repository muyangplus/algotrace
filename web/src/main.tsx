// 独立网页的入口；也用于嵌在别的网页里，和 python -m algotrace review 的讲评页。
import { useState } from 'react'
import { createRoot } from 'react-dom/client'
import { App, Root } from './app.tsx'
import { followTheme, outer, tellLocation } from './embed.ts'
import { Review } from './review.tsx'
import { draw, s } from './state.ts'

const meta = (name: string) => document.querySelector<HTMLMetaElement>(`meta[name=${name}]`)?.content ?? ''
/** 在命令行打开一场比赛的讲评时，只有这一页。 */
function Alone() {
  const [[title, note], set] = useState(['', ''])
  return <div className="shell"><main className="out"><div className="body"><div className="hd"><div><h1>{title}</h1><p>{note}</p></div></div><Review base="" onTitle={(t, n) => { document.title = t + ' · 代码讲评'; set([t, n]) }} /></div></main></div>
}

// 算砚的登录 Cookie 只发给同名的地址，所以统一用 127.0.0.1
if (location.hostname === 'localhost') location.hostname = '127.0.0.1'
else {
  s.token = meta('token')
  const root = createRoot(document.getElementById('root')!)
  if (meta('page') === 'review') root.render(<Root><Alone /></Root>)
  else {
    s.host = outer ? 'frame' : 'page'
    followTheme()
    addEventListener('hashchange', () => void draw())
    root.render(<Root><App onMove={tellLocation} /></Root>)
    void draw()
  }
}
