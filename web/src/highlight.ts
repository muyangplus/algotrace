// 代码的语法高亮和增删对比，不联网；显示时只作为文字放进页面。
/** [类别, 文字] */
export type Piece = [string, string]
/** [标记, 旧行号, 新行号, 行内改动的区间]，行号从 0 起，没有时为 -1 */
export type Change = [string, number, number, [number, number][]]

const KEYS: Record<string, string> = {
  c:'alignas alignof asm auto break case catch class const const_cast consteval constexpr constinit continue co_await co_return co_yield decltype default delete do dynamic_cast else enum explicit export extern false final for friend goto if inline mutable namespace new noexcept nullptr operator override private protected public register reinterpret_cast requires return sizeof static static_assert static_cast struct switch template this thread_local throw true try typedef typeid typename union using virtual volatile while and or not xor NULL',
  py:'False None True and as assert async await break class continue def del elif else except finally for from global if import in is lambda match nonlocal not or pass raise return try while with yield',
  java:'abstract assert break case catch class const continue default do else enum extends false final finally for goto if implements import instanceof interface native new null package private protected public record return static strictfp super switch synchronized this throw throws transient true try var volatile while yield',
  js:'async await break case catch class const continue debugger default delete do else export extends false finally for function if import in instanceof let new null of return static super switch this throw true try typeof undefined var void while with yield'};
const TYPES: Record<string, string> = {
  c:'bool char char8_t char16_t char32_t double float int long short signed unsigned void wchar_t size_t ssize_t string wstring vector map set multimap multiset unordered_map unordered_set unordered_multimap unordered_multiset queue deque stack list forward_list priority_queue pair tuple array bitset stringstream istringstream ostringstream optional variant complex ll ull i64 u64 i128 __int128 __int128_t __uint128_t int8_t int16_t int32_t int64_t uint8_t uint16_t uint32_t uint64_t intptr_t uintptr_t FILE',
  py:'int float str bool list dict set tuple bytes bytearray complex frozenset object type',
  java:'boolean byte char double float int long short void String Integer Long Double Character Boolean Object Math System Scanner BufferedReader PrintWriter StringBuilder List ArrayList LinkedList Map HashMap TreeMap Set HashSet TreeSet Queue Deque ArrayDeque PriorityQueue Arrays Collections BigInteger BigDecimal',
  js:'Array Boolean Date Error JSON Map Math Number Object Promise RegExp Set String Symbol BigInt'};
const LANG: Record<string, string> = {cc:'c',cpp:'c',cxx:'c','c++':'c',h:'c',hpp:'c',c:'c',py:'py',python:'py',py3:'py',python3:'py',java:'java',js:'js',javascript:'js'};
const NUM='(?:0[xX][\\da-fA-F\']+|0[bB][01\']+|(?:\\d[\\d\'_]*\\.?[\\d\'_]*|\\.\\d+)(?:[eE][+-]?\\d+)?)[uUlLfFjn]*',QUOTE='"(?:\\\\[^]|[^"\\\\\\n])*"?|\'(?:\\\\[^]|[^\'\\\\\\n])*\'?';
const END='$(?![^])',CLIKE='(?<c>//(?:\\\\\\n|[^\\n])*|/\\*[^]*?(?:\\*/|'+END+'))';
const RULE: Record<string, string> = {
  c:CLIKE+'|(?<p>(?<=^[ \\t]*)#[ \\t]*(?:include[ \\t]*(?:<[^>\\n]*>|"[^"\\n]*")?|\\w*))|(?<s>(?:u8|[uUL])?R"(?<d>[^\\s()\\\\]{0,16})\\([^]*?(?:\\)\\k<d>"|'+END+')|(?:u8|[uUL])?(?:'+QUOTE+'))',
  java:CLIKE+'|(?<p>@\\w+)|(?<s>"""[^]*?(?:"""|'+END+')|'+QUOTE+')',
  js:CLIKE+'|(?<s>`(?:\\\\[^]|[^`\\\\])*`?|'+QUOTE+')',
  py:'(?<c>#[^\\n]*)|(?<p>(?<=^[ \\t]*)@[\\w.]+)|(?<s>(?:[rRbBfFuU]{1,2})?(?:"""(?:\\\\[^]|[^\\\\])*?(?:"""|'+END+')|\'\'\'(?:\\\\[^]|[^\\\\])*?(?:\'\'\'|'+END+')|'+QUOTE+'))'};

const PATTERN = Object.fromEntries(Object.entries(RULE).map(([k, v]) => [k, new RegExp(v + '|(?<n>(?<![\\w.])' + NUM + ')|(?<w>[\\p{L}_$][\\p{L}\\p{N}_$]*)', 'gmu')]))
const words = (o: Record<string, string>) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, new Set(v.split(' '))]))
const KEYWORD = words(KEYS), TYPE = words(TYPES)

/** 每行一组；不认识的语言原样返回。 */
export function colour(text: string, lang = ''): Piece[][] {
  const k = LANG[lang.toLowerCase()], rows: Piece[][] = [[]]
  const put = (c: string, t: string) => t.split('\n').forEach((x, i) => { if (i) rows.push([]); if (x) rows.at(-1)!.push([c, x]) })
  if (!k) { put('', text); return rows }
  let at = 0
  for (const m of text.matchAll(PATTERN[k]!)) {
    const word = m[0], end = m.index + word.length
    let c = ['c', 'p', 's', 'n'].find(x => m.groups![x] != null) || ''
    if (!c) c = KEYWORD[k]!.has(word) ? 'k' : TYPE[k]!.has(word) ? 't' : /^\s*\(/.test(text.slice(end, end + 9)) ? 'f' : ''
    if (!c) continue
    put('', text.slice(at, m.index)); put(c, word); at = end
  }
  put('', text.slice(at))
  return rows
}

function lcs(a: string[], b: string[]) {
  const n = a.length, m = b.length, d = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1))
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) d[i]![j] = a[i] === b[j] ? d[i + 1]![j + 1]! + 1 : Math.max(d[i + 1]![j]!, d[i]![j + 1]!)
  const out: [string, number, number][] = []
  for (let i = 0, j = 0; i < n || j < m;) {
    if (i < n && j < m && a[i] === b[j]) out.push([' ', i++, j++])
    else if (i < n && (j === m || d[i + 1]![j]! >= d[i]![j + 1]!)) out.push(['-', i++, -1])
    else out.push(['+', -1, j++])
  }
  return out
}
/** 一行里改动的位置 -> [相似程度, 旧行的区间, 新行的区间] */
function within(a: string, b: string): [number, [number, number][], [number, number][]] {
  const cut = (t: string) => t.match(/[\p{L}\p{N}_]+|\s+|[^]/gu) || [], x = cut(a), y = cut(b)
  const r: [[number, number][], [number, number][]] = [[], []], at: [number, number] = [0, 0]
  let same = 0
  for (const [mark, i, j] of lcs(x, y)) {
    const w = mark === '+' ? y[j]! : x[i]!
    if (mark === ' ') { same += w.trim().length; at[0] += w.length; at[1] += w.length; continue }
    const k = mark === '-' ? 0 : 1, last = r[k].at(-1)
    if (last && last[1] === at[k]) last[1] += w.length; else r[k].push([at[k], at[k] + w.length])
    at[k] += w.length
  }
  return [2 * same / Math.max(1, a.replace(/\s/g, '').length + b.replace(/\s/g, '').length), ...r]
}
export function diff(a: string[], b: string[]): Change[] {
  const out = lcs(a, b).map(x => [...x, []] as Change)
  for (let i = 0; i < out.length; i++) {
    if (out[i]![0] === ' ') continue
    let e = i
    while (e < out.length && out[e]![0] !== ' ') e++
    const part = out.slice(i, e), del = part.filter(x => x[0] === '-'), add = part.filter(x => x[0] === '+')
    let from = 0
    for (const d of del) for (let k = from; k < add.length; k++) {
      const [like, x, y] = within(a[d[1]]!, b[add[k]![2]]!)
      if (like >= .5) { d[3] = x; add[k]![3] = y; from = k + 1; break }
    }
    out.splice(i, e - i, ...del, ...add)
    i = e - 1
  }
  return out
}
