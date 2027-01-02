import { existsSync, readdirSync, readFileSync, writeFileSync } from 'node:fs'
import type { UserConfig } from 'tsdown'

// DeepSeek Harness 页面里已有的模块，插件不能再带一份，否则会出现两个 React
const HOST = ['react', 'react/jsx-runtime', 'react-dom', 'react-dom/client']
/** 样式表作为文字放进程序，去掉注释和多余的空白。 */
const styles = {
  name: 'styles',
  resolveId: (id: string) => id.endsWith('/style.css') ? '\0styles' : null,
  load: (id: string) => id === '\0styles' ? `export default ${JSON.stringify(readFileSync(new URL('src/style.css', import.meta.url), 'utf8').replace(/\/\*.*?\*\//gs, '').replace(/\s+/g, ' ').replace(/ ?([{};,]) ?/g, '$1'))}` : null,
}
/** 把用到的第三方程序的许可证写到构建结果旁边。 */
const licenses = {
  name: 'licenses',
  generateBundle(_: unknown, bundle: Record<string, { type: string; moduleIds?: string[] }>) {
    const used = new Set(Object.values(bundle).flatMap(x => x.moduleIds ?? []).map(id => id.replaceAll('\\', '/')).flatMap(id => /^\0?(.*\/node_modules\/(?:@[^/]+\/)?[^/]+)\//.exec(id)?.[1] ?? []))
    writeFileSync(new URL('../algotrace/pages/LICENSES.txt', import.meta.url), '本文件夹中的 js 包含以下第三方程序，由 web/ 构建时生成。\n\n' + [...used].filter(x => existsSync(x + '/package.json')).sort().map(x => {
      const { name, version, license } = JSON.parse(readFileSync(x + '/package.json', 'utf8')), file = readdirSync(x).find(f => /^licen[cs]e/i.test(f))
      if (!file) throw Error(name + ' 没有许可证文件')
      return `${name} ${version}（${license}）\n\n${readFileSync(`${x}/${file}`, 'utf8').replace(/\r/g, '').trim()}\n`
    }).join('\n' + '─'.repeat(40) + '\n\n'))
  },
}
const base: UserConfig = {
  outDir: '../algotrace/pages',
  format: 'iife',
  platform: 'browser',
  target: 'chrome123',
  dts: false,
  clean: false,
  minify: true,
  hash: false,
  define: { 'process.env.NODE_ENV': '"production"' },
  plugins: [styles],
  deps: { alwaysBundle: () => true },
}

export default [
  // 独立网页
  { ...base, plugins: [styles, licenses], entry: { app: 'src/main.tsx' }, outputOptions: { entryFileNames: 'app.js' } },
  // 与比赛数据一起保存的时段分数图
  { ...base, entry: { report: 'src/report.tsx' }, outputOptions: { entryFileNames: 'report.js' } },
  // DeepSeek Harness 的面板
  {
    ...base,
    entry: { panel: 'src/panel.tsx' },
    format: 'cjs',
    deps: { neverBundle: HOST, alwaysBundle: (id: string) => !HOST.includes(id) },
    outputOptions: {
      entryFileNames: 'panel.js',
      codeSplitting: false,
      banner: 'window.__ModuleLoader__.load({ id: "@muyangplus/algotrace", factory: (require) => {',
      intro: 'var module = { exports: {} }; var exports = module.exports;',
      footer: 'return module.exports; } });',
    },
  },
] satisfies UserConfig[]
