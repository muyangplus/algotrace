// 外框：导航、比赛列表、当前页面。
import { Select } from '@base-ui/react/select'
import { useEffect, useLayoutEffect, useRef, type ReactNode } from 'react'
import * as contests from './contests.tsx'
import * as events from './events.tsx'
import { home } from './home.tsx'
import { writing } from './kits.ts'
import * as lessons from './lessons.tsx'
import * as me from './me.tsx'
import { A, Btn, Card, Icon, useShared, useWidth } from './parts.tsx'
import * as roster from './roster.tsx'
import * as setup from './setup.tsx'
import * as students from './students.tsx'
import { at, begun, type Data, draw, go, group, KIND, link, move, nm, paint, s, self } from './state.ts'
import { css } from './style.ts'
import { Updates } from './update.tsx'

s.pages = {
  home, lesson: lessons.lesson, 'lesson-new': lessons.lessonNew, contests: contests.contests, contest: contests.contest, problems: setup.problems, students: students.students, student: students.student,
  weak: students.weak, events: events.events, event: events.event, 'event-new': events.eventNew, class: roster.roster, 'class-new': roster.classNew, setup: setup.setup,
}
s.mine = { start: me.start, login: me.login, pick: me.pick, home: me.home, contests: me.contests, contest: me.contest, students: me.students, weak: me.weak, setup: me.setup }

type Item = [page: string, icon: string, title: string]
const MENU: Item[] = [['home', 'home', '首页'], ['lesson', 'book', '课程'], ['contests', 'cup', '比赛'], ['problems', 'code', '题目'], ['students', 'up', '成绩跟踪'], ['weak', 'aim', '弱点分析'], ['events', 'flag', '目标赛事'], ['class', 'people', '学生与班级'], ['setup', 'gear', '设置']]
const UNDER: Record<string, string> = { 'lesson-new': 'lesson', contest: 'contests', student: 'students', event: 'events', 'event-new': 'events', 'class-new': 'class', pick: 'setup', login: 'setup' }
/** 换班级时留在同一页；那一页只属于原来的班级时，回到首页。 */
const switchGroup = (id: string) => move(at(id, ['students', 'weak', 'class', 'events', 'contests', 'problems', 'setup'].includes(s.route.page) ? s.route.page : 'home'))
/** 现在的页面叫什么，不含学生姓名。 */
export const title = () => { const page = UNDER[s.route.page] || s.route.page; return page === 'contests' && group()?.kind === 'prep' ? '训练轮次' : MENU.find(m => m[0] === page)?.[2] ?? '开始使用' }

/** 导航栏是否展开。与算砚、DeepSeek Harness 或其他网页的侧边栏并排时，以及窗口较窄时，自动收起为图标。 */
const open = (width: number) => s.wide[s.desk ? 'desk' : 'page'] ?? (s.host === 'page' && !s.desk && width > 1100)
function Nav({ wide }: { wide: boolean }) {
  const box = useRef<HTMLElement>(null), on = UNDER[s.route.page] || s.route.page, g = group(), mine = self()
  useEffect(() => { box.current?.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'nearest' }) }, [on])
  const fold = wide ? '收起导航栏' : '展开导航栏', menu = MENU.filter(([p]) => mine ? !['lesson', 'problems', 'class'].includes(p) : p !== 'lesson' || g?.kind === 'teach')
  return <nav className={'nav' + (wide ? '' : ' slim')} ref={box} aria-label="主菜单"><div className="top"><b>算迹 AlgoTrace</b><button type="button" className="fold" title={fold} aria-label={fold} aria-expanded={wide} onClick={() => { s.wide[s.desk ? 'desk' : 'page'] = !wide; paint() }}><Icon n="bar" /></button></div>{mine ? <p className="who0">{s.R.me.accounts.find((a: Data) => a.username)?.username || '个人使用'}</p> : <Groups />}
    {menu.map(([p, i, t]) => { const name = p === 'contests' && g?.kind === 'prep' ? '训练轮次' : t; return <A key={p} className="item" to={link(p)} title={name} aria-current={p === on ? 'page' : undefined}><Icon n={i} /><span>{name}</span>{p === 'setup' && (s.update?.available || s.update?.restart) && <small className="new">新</small>}</A> })}
    <div className="gap" />{!mine && s.R.named && <label className="item" title="显示姓名"><input type="checkbox" checked={s.names} onChange={e => { s.names = e.target.checked; paint(); void draw(true) }} /><span>显示姓名</span></label>}</nav>
}
/** 选择班级或分组。 */
function Groups() {
  const box = useRef<HTMLDivElement>(null), g = group(), list = [{ id: '', name: '全部', students: s.R.students }, ...s.R.groups], note = (x: Data) => `${KIND[x.kind] ? KIND[x.kind] + '，' : ''}${x.students.length} 人`, now = g || list[0]
  return <div ref={box}><Select.Root value={s.route.group} onValueChange={v => switchGroup(v ?? '')} items={list.map(x => ({ value: x.id, label: x.name }))}><Select.Trigger className="pick" aria-label="选择班级或分组"><span><b>{now.name}</b><small>{note(now)}</small></span><span className="short">{now.name.replace(/[^\p{Script=Han}\p{L}]/gu, '').slice(0, 2)}</span><Icon n="down" size={15} /></Select.Trigger>
    <Select.Portal container={box}><Select.Positioner sideOffset={4} align="start" alignItemWithTrigger={false} className="pop"><Select.Popup className="menu">{list.map(x => <Select.Item key={x.id} value={x.id} className="opt"><Select.ItemText>{x.name}</Select.ItemText><small>{note(x)}</small></Select.Item>)}</Select.Popup></Select.Positioner></Select.Portal></Select.Root></div>
}
/** 比赛页和学生页左侧的列表。 */
function List() {
  const box = useRef<HTMLElement>(null), { page, args } = s.route, race = ['contests', 'contest'].includes(page), now = args[0] || (race && s.contests.at(-1)?.id)
  const list: [string, string, string][] = race ? s.contests.toReversed().map(c => [c.id, c.title, c.locked ? '进行中' : begun(c.begin)]) : page === 'student' ? (group()?.students || s.R.students).map((x: string) => [x, nm(x), '']) : []
  useEffect(() => { box.current?.querySelector('[aria-current]')?.scrollIntoView({ block: 'nearest', inline: 'center' }) }, [now])
  return list.length ? <aside className="side" ref={box} aria-label={race ? '比赛列表' : '学生列表'}>{list.map(([id, t, note]) => <A key={id} to={link(race ? 'contest' : 'student', id)} aria-current={id === now ? 'true' : undefined}><b>{t}</b><span>{note}</span></A>)}</aside> : null
}

/** 所有样式都限定在这个元素里，不影响外层的页面。 */
export const Root = ({ children }: { children: ReactNode }) => <div data-at={s.host}><style>{css}</style>{children}</div>
export function App({ onMove }: { onMove?: (link: string, title: string) => void }) {
  const main = useRef<HTMLElement>(null), shell = useRef<HTMLDivElement>(null), width = useWidth(shell), version = useShared(), { route } = s, place = [route.group || 'all', route.page, ...route.args].join('/')
  useLayoutEffect(() => { if (main.current) main.current.scrollTop = 0 }, [s.opened])
  useLayoutEffect(() => { if (s.failed && main.current) main.current.scrollTop = 0 }, [s.failed])
  useEffect(() => {
    if (!s.R) return
    const h1 = main.current?.querySelector('h1')?.innerText.trim()
    if (s.host === 'page') document.title = (h1 || title()) + ' · 算迹'
    onMove?.(link(route.page, ...route.args), title())
  }, [place, version])
  useEffect(() => { const stay = (e: BeforeUnloadEvent) => { if (writing()) e.preventDefault() }; addEventListener('beforeunload', stay); return () => removeEventListener('beforeunload', stay) }, [])
  const first = route.page === 'start'
  return <div ref={shell} className={'shell' + (first ? ' first' : '')}>{s.R && !s.bare && !first && <Nav wide={open(width)} />}{s.R && !s.desk && <List />}
    {!s.desk && <main className="out" ref={main} tabIndex={-1}>{!s.R && !s.failed && <p className="hint">正在读取</p>}{s.notice && <p className="warnb" role="status">{s.notice}</p>}{s.failed && (s.view ? <p className="warnb" role="alert">{s.failed}</p> : <Card><h3 role="alert">{s.failed}</h3><div className="acts"><Btn on={() => draw()}>重试</Btn><Btn on={() => go('home')}>返回首页</Btn></div></Card>)}<div key={s.opened} className="body">{s.view}</div></main>}<setup.DeskFrame /><Updates /></div>
}
