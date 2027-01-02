// DeepSeek Harness 插件的 Node.js 部分：用模拟的 webServer，实际启动算迹
import assert from 'node:assert/strict'
import { once } from 'node:events'
import { mkdtempSync, rmSync } from 'node:fs'
import { createServer, request } from 'node:http'
import type { AddressInfo } from 'node:net'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { test } from 'node:test'
// @ts-expect-error 插件不经过构建，没有类型
import * as plugin from '../../dsh/host.js'

const server = { authorize() {}, host: '127.0.0.1' }, data = join(tmpdir(), 'x')
test('不能使用时说明原因', () => {
  const why = (s: object, c: object, host = '127.0.0.1:3080') => plugin.refusal({ ...server, ...s }, { data, ...c }, host) ?? ''
  assert.equal(why({}, {}), '')
  assert.equal(why({ host: '::1' }, {}, '[::1]:3080'), '')
  assert.match(why({ authorize: undefined }, {}), /0\.2\.3/)
  for (const [s, host] of [[{ host: '192.168.1.5' }, '192.168.1.5:3080'], [{}, 'x.example.com'], [{}, '127.0.0.1.example.com:80'], [{ host: undefined }, undefined]] as const) assert.match(why(s, {}, host ?? '127.0.0.1'), /其他计算机/)
  assert.equal(why({ host: '192.168.1.5' }, { remote: true }), '')
  assert.match(why({}, { data: '' }), /data/)
  assert.match(why({}, { data: 'data' }), /完整路径/)
})
test('转发请求，停用时一并结束', async () => {
  const folder = mkdtempSync(join(tmpdir(), 'at-')), routes: { path: string; handler: Parameters<typeof createServer>[1] }[] = [], off: (() => void)[] = []
  plugin.apply({ webServer: { ...server, register: (r: (typeof routes)[0]) => { routes.push(r); return () => {} } }, effect: (f: () => () => void) => off.push(f()) }, { data: folder })
  const web = createServer((req, res) => void routes.find(r => req.url!.startsWith(r.path))!.handler!(req as never, res as never)).listen(0, '127.0.0.1')
  await once(web, 'listening')
  const call = (path: string, method = 'GET', headers = {}, body = '') => new Promise<[number, any, any]>((ok, no) => request({ port: (web.address() as AddressInfo).port, host: '127.0.0.1', path: '/algotrace' + path, method, headers: { ...headers, ...(body && { 'content-length': Buffer.byteLength(body) }) } }, r => { let t = ''; r.on('data', d => t += d).on('end', () => ok([r.statusCode!, JSON.parse(t), r.headers])) }).on('error', no).end(body))
  const json = { 'content-type': 'application/json' }
  try {
    const [status, R, headers] = await call('/api/roster?names=1')
    assert.deepEqual([status, R.named, R.students, headers['cache-control']], [200, false, [], 'no-store'])
    assert.equal((await call('/api/me/mode', 'POST', {}, '{"mode":"teacher"}'))[0], 405)
    assert.equal((await call('/api/me/mode', 'POST', json, '{"mode":"teacher"}'))[0], 200)
    assert.equal((await call('/api/me/mode', 'POST', json, '{"mode":"?"}'))[1].error, '请选择使用方式')
    assert.equal((await call('/api/roster', 'GET', { host: 'evil.example' }))[0], 403)
    const second = new plugin.Service({ data: folder })        // 同一个文件夹不能打开两次
    await assert.rejects(second.open(), /已在另一个算迹网页/)
    off.forEach(f => f())
    // 第一个结束以后，文件夹可以再打开
    for (let n = 0; ; n++) try { const s = new plugin.Service({ data: folder }); await s.open(); s.close(); await once(s.child, 'close'); break } catch (e) { if (n > 20) throw e; await new Promise(r => setTimeout(r, 200)) }
  } finally { off.forEach(f => f()); web.close(); web.closeAllConnections(); rmSync(folder, { recursive: true, force: true }) }
})
test('没有合适的 Python', () => assert.rejects(new plugin.Service({ data, python: '/none/python' }).open(), /python 指定的程序/))
