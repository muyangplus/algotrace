// 发布题目和创建比赛：内容变了，预演就作废；执行后的记录跟着真正发布的站点
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { agree, choose, type Flow, kit, make, oj, practice, swap } from '../src/kits.ts'
import type { Data } from '../src/state.ts'

const preview = { state: 'preview', code: 'c', items: [] }
let result: Data, path = ''
globalThis.fetch = (async (to: string) => {
  let value: Data = { job: 1 }
  if (to.startsWith('/api/works/job')) value = { running: false, lines: [], result: path.endsWith('/contest') ? preview : result }
  else path = to
  return { ok: true, text: async () => JSON.stringify(value) }
}) as unknown as typeof fetch

const q = (dir: string) => ({ dir, title: dir.toUpperCase(), published: [] as Data[] })
function fresh() {
  oj.sites = [{ id: 'one', name: '甲站', oj: 'hoj' }, { id: 'two', name: '乙站', oj: 'hoj' }]; oj.places.one = { list: [{ id: 7, name: '一班' }] }
  result = preview
  return Object.assign(kit('x'), { form: { title: '周测', start: '2099-03-01T08:30', hours: '3', rule: 'oi' }, groups: [{ topic: '栈', count: 1 }], picks: [{ problems: [q('a')] }], W: { site: 'one', place: '7', gauge: {} }, flow: null as Flow | null })
}
const go = (k: ReturnType<typeof fresh>) => practice(k, k.W, 0)

test('更换站点、团队或题目后，预演作废', async () => {
  const k = fresh()
  await go(k); assert.equal(k.flow!.to, '甲站的「一班」')
  choose({ site: 'two', place: '' }); assert.equal(k.flow, null)
  await go(k); assert.equal(k.flow!.to, '乙站（全站）')
  choose({ place: '9' }); assert.equal(k.flow, null)
  await go(k)
  result = [{ problems: [q('b')] }]
  await swap(k, 0)
  assert.equal(k.flow, null)
  assert.equal(k.picks![0].problems[0].dir, 'b')
})
test('预演的结果回来以前更换站点', async () => {
  const k = fresh(), late = go(k)
  choose({ site: 'two', place: '' }); await late
  assert.equal(k.flow, null)
})
test('执行时更换站点，记录仍是真正发布的站点', async () => {
  const k = fresh()
  await go(k)
  result = { state: 'done', items: [{ problem: 'a', status: 'ok', notes: [] }] }
  const doing = agree(k)
  choose({ site: 'two', place: '' }); await doing
  assert.deepEqual(k.picks![0].problems[0].published, [{ connection: 'one', place: '7', pid: null }])
})
test('两步之间修改名称，第二步仍是开始时的名称', async () => {
  const k = fresh()
  result = { state: 'nothing', items: [] }
  const two = make(k)
  k.form.title = '新名称'; await two
  assert.equal(k.flow!.o.title!(k.flow!.to), '将在甲站的「一班」创建比赛「周测」')
})
