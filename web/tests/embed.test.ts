import assert from 'node:assert/strict'
import { test } from 'node:test'
import { readTheme } from '../src/embed.ts'

const isColor = (x: string) => /^#|^rgb/.test(x), read = (data: unknown) => readTheme(data, isColor)
test('外层网页的配色', () => {
  const t = read({ type: 'algotrace:theme', scheme: 'dark', colors: { text: '#fff', accent: '#00f', border: 'var(--x)', danger: 'url(x)', page: '#' + 'f'.repeat(200), other: '#111' } })!, c = Object.fromEntries(t.colours)
  assert.equal(t.scheme, 'dark')
  assert.deepEqual([c['--dsw-alias-label-primary'], c['--dsw-static-blue-600'], c['--dsw-alias-border-l2'], c['--dsw-alias-label-danger'], c['--at-host-page']], ['#fff', '#00f', '', '', ''])
  assert.equal(read({ type: 'algotrace:theme', scheme: 'constructor' })!.scheme, 'light dark')
  for (const x of [null, 'text', { type: 'algohone:theme' }]) assert.equal(read(x), null)
})
