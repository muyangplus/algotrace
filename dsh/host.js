// DeepSeek Harness 插件的 Node.js 部分：第一次打开面板时启动算迹的网页服务，把面板的请求转给它。
// 请求先由 DeepSeek Harness 检查登录。算迹的令牌只留在这里，不交给页面。
import { execFile, spawn } from 'node:child_process'
import { request } from 'node:http'
import { homedir } from 'node:os'
import { isAbsolute, join } from 'node:path'
import { fileURLToPath } from 'node:url'

export const name = 'algotrace'
export const inject = ['webServer']

const ROOT = fileURLToPath(new URL('..', import.meta.url))
const local = host => /^(127(\.\d{1,3}){3}|localhost|\[?::1\]?)$/i.test(host ?? '')
const hostname = host => { try { return new URL('http://' + host).hostname } catch { return '' } }

/** 不能使用时返回原因。 */
export function refusal(server, config, host) {
  if (typeof server.authorize !== 'function') return 'DeepSeek Harness 版本过低，算迹插件需要 0.2.3 或更高版本'
  if (!config.remote && !(local(server.host) && local(hostname(host)))) return 'DeepSeek Harness 可以从其他计算机访问，算迹插件已停用，以免他人读取学生数据。确认所有访问者均可读取时，请将插件配置 remote 设为 true'
  if (!config.data) return '请先在插件配置中将 data 设为存放比赛的文件夹，使用完整路径，例如 D:\\algotrace\\data'
  if (!isAbsolute(folder(config.data))) return '插件配置 data 应为完整路径'
}
const folder = path => path.startsWith('~/') ? join(homedir(), path.slice(2)) : path

/** 找到能运行的 Python。Windows 的 python 命令可能只是应用商店的占位程序，所以要实际运行一次。 */
async function python(chosen) {
  for (const x of chosen ? [chosen] : process.platform === 'win32' ? ['python', 'py'] : ['python3', 'python']) {
    if (await new Promise(ok => execFile(x, ['-c', 'import sys; sys.exit(sys.version_info < (3, 9))'], { windowsHide: true, timeout: 15000 }, e => ok(!e)))) return x
  }
  throw Error(chosen ? `插件配置 python 指定的程序无法运行，或版本低于 3.9：${chosen}` : '未找到 Python 3.9 或更高版本。已安装时，请在插件配置 python 中填写其完整路径')
}

/** 算迹的网页服务。意外结束后，下一次请求时重新启动。 */
export class Service {
  constructor(config) { this.config = config }
  open() { return this.ready ??= this.start().catch(e => { this.ready = undefined; throw e }) }
  async start() {
    const args = ['-m', 'algotrace', 'web', folder(this.config.data), '--port', '0', '--no-open', '--stop-with-input', ...(this.config.names ? [] : ['--no-names'])]
    const exe = await python(this.config.python)
    if (this.closed) throw Error('算迹插件已停用')
    const child = this.child = spawn(exe, args, { cwd: ROOT, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'], env: { ...process.env, PYTHONUTF8: '1', ALGOTRACE_EMBED_ORIGIN: '' } })
    child.stdin.on('error', () => {})
    let out = '', err = ''
    child.stderr.setEncoding('utf8').on('data', d => { err = (err + d).slice(-4000) })
    const origin = await new Promise((ok, no) => {
      const timer = setTimeout(() => { child.kill(); no(Error('启动算迹超时')) }, 30000)
      child.stdout.setEncoding('utf8').on('data', d => { if (out !== null) { out += d; const m = /http:\/\/127\.0\.0\.1:\d+/.exec(out); if (m) { out = null; clearTimeout(timer); ok(m[0]) } } })
      child.on('error', e => { clearTimeout(timer); no(Error('无法启动算迹：' + e.message)) })
      child.on('close', () => { clearTimeout(timer); if (this.child === child) this.ready = undefined; no(Error(err.trim().split('\n').pop()?.replace(/^\[错误\] /, '') || '算迹未能启动')) })
    })
    const token = /name="token" content="([^"]+)/.exec(await (await fetch(origin)).text())?.[1]
    return { port: Number(new URL(origin).port), token }
  }
  /** 算迹发现输入关闭后自行结束，并关闭由它启动的算砚。 */
  close() { this.closed = true; this.child?.stdin.end() }
}

const fail = (res, status, error) => { if (res.headersSent) return res.destroy(); res.writeHead(status, { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store' }); res.end(JSON.stringify({ error })) }

export function forward(server, service, config) {
  return async (req, res) => {
    const reason = refusal(server, config, req.headers.host)
    if (reason) return fail(res, 403, reason)
    // 别的网站不能直接发出 JSON 请求，浏览器会先询问，这里不回答
    if (req.method !== 'GET' && !(req.method === 'POST' && /^application\/json\b/.test(req.headers['content-type'] ?? ''))) return fail(res, 405, '请求方式不正确')
    let to
    try { to = await service.open() } catch (e) { return fail(res, 503, e.message) }
    const size = req.headers['content-length']
    const out = request({ host: '127.0.0.1', port: to.port, path: req.url.slice('/algotrace'.length), method: req.method, headers: { 'x-token': to.token, ...(size && { 'content-length': size }) } }, r => {
      res.writeHead(r.statusCode, { 'content-type': r.headers['content-type'], 'cache-control': 'no-store', 'x-content-type-options': 'nosniff' })
      r.on('error', () => res.destroy()).pipe(res)
    })
    out.on('error', () => fail(res, 502, '无法连接算迹'))
    res.on('close', () => out.destroy())
    req.pipe(out)
  }
}

/** 配置：data 是存放比赛的文件夹；python 是 Python 程序；names 允许显示姓名；remote 允许从其他计算机使用。 */
export function apply(ctx, config) {
  const own = config ?? {}, service = new Service(own)
  ctx.effect(() => {
    const handler = forward(ctx.webServer, service, own), off = ['/algotrace/api', '/algotrace/review'].map(path => ctx.webServer.register({ kind: 'prefix', path, handler }))
    return () => { off.forEach(f => f()); service.close() }
  }, 'algotrace: service')
}
