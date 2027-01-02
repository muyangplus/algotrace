// 讲评页的语法高亮和增删对比
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { colour, diff } from '../src/highlight.ts'

const CPP = `#include <bits/stdc++.h>
/* 第一行
   int x */
int main() {
\tlong long a = 1'000'000LL; // "不是字符串"
\tstring s = "a\\"/*b*/", r = R"(x
"y")"; char c = '\\'';
\tif (a<b && x1 > 0x1F) cout << f(a) << 1e-9;
}
`
const PY = `@cache\ndef f(x):  # 注释\n    '''多行\n    return'''\n    return f"{x}" if x != 0 else None\n`
/** 每行里有颜色的文字 -> 种类 */
function paint(text: string, lang: string) {
  const rows = colour(text, lang)
  assert.equal(rows.map(r => r.map(x => x[1]).join('')).join('\n'), text)       // 不增减任何字符
  return rows.map(r => Object.fromEntries(r.filter(x => x[0]).map(([c, t]) => [t, c])))
}

test('C++', () => {
  const r = paint(CPP, 'cpp')
  assert.deepEqual(r.slice(0, 5), [{ '#include <bits/stdc++.h>': 'p' }, { '/* 第一行': 'c' }, { '   int x */': 'c' }, { int: 't', main: 'f' }, { long: 't', "1'000'000LL": 'n', '// "不是字符串"': 'c' }])
  assert.deepEqual([r[5]!['"a\\"/*b*/"'], r[5]!['R"(x'], r[6]!['"y")"'], r[6]!["'\\''"]], ['s', 's', 's', 's'])
  assert.deepEqual(r[7], { if: 'k', '0x1F': 'n', f: 'f', '1e-9': 'n' })
})
test('Python 和不认识的语言', () => {
  const r = paint(PY, 'py')
  assert.deepEqual(r.slice(0, 4), [{ '@cache': 'p' }, { def: 'k', f: 'f', '# 注释': 'c' }, { "'''多行": 's' }, { "    return'''": 's' }])
  assert.equal(r[4]!.None, 'k')
  assert.deepEqual(paint('<b>if</b>\n', 'xyz'), [{}, {}])
})
test('没有写完的代码', () => {
  for (const text of ['"abc\nint x;', '/* abc\nint x;', 'R"(abc\n', "'", "'''a\nb", '#', '', '\\']) for (const lang of ['cpp', 'py', 'java', 'js']) paint(text, lang)
  assert.deepEqual(paint('"abc\nint x;', 'cpp')[1], { int: 't' })
})
test('增删对比', () => {
  const a = ['a', '  for (int i = 1; i <= n; i++)', 'b', 'gone'], b = ['a', '  for (int i = n; i >= 1; i--)', 'b', 'c'], rows = diff(a, b)
  assert.deepEqual(rows.map(x => x.slice(0, 3)), [[' ', 0, 0], ['-', 1, -1], ['+', -1, 1], [' ', 2, 2], ['-', 3, -1], ['+', -1, 3]])
  const marked = (t: string, m: [number, number][]) => m.map(([i, j]) => t.slice(i, j))
  assert.deepEqual(marked(a[1]!, rows[1]![3]), ['1', '<', 'n', '++'])
  assert.deepEqual(marked(b[1]!, rows[2]![3]), ['n', '>', '1', '--'])
  assert.deepEqual([rows[4]![3], rows[5]![3]], [[], []])      // 完全不同的两行不标行内改动
})
