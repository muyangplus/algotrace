// 与比赛数据一起保存的 report.html：只有时段分数图，离线也能打开。
import { createRoot } from 'react-dom/client'
import { css } from './style.ts'
import { about, Timeline } from './timeline.tsx'

const D = JSON.parse(document.getElementById('data')!.textContent!)
document.title = D.title + ' · 时段分数图'
createRoot(document.getElementById('root')!).render(<div data-at="report"><style>{css}</style><main className="out"><div className="hd"><div><h1>{D.title}</h1><p>{about(D)}</p></div></div>{D.students.length ? <Timeline D={D} /> : <p className="warnb">暂无提交记录。</p>}</main></div>)
