// 用 Hydro 源码里的 stat() 原函数算对照结果：node golden_from_hydro.mjs <Hydro 仓库> > tests/golden.json
import fs from 'node:fs';
import { stripTypeScriptTypes } from 'node:module';
const src = fs.readFileSync(`${process.argv[2]}/packages/hydrooj/src/model/contest.ts`, 'utf8');
const cut = (rule) => {
    const from = src.indexOf('    stat(', src.indexOf(`const ${rule} = buildContestRule(`));
    return src.slice(from, src.indexOf('\n    },', from) + 6);
};
const STATUS = { STATUS_ACCEPTED: 1, STATUS_COMPILE_ERROR: 7, STATUS_CANCELED: 9, STATUS_FORMAT_ERROR: 31 };
const Counter = () => new Proxy({}, { get: (t, k) => t[k] ?? 0 });
const sumBy = (a, k) => a.reduce((s, x) => s + x[k], 0);
const stat = {};
for (const rule of ['acm', 'oi', 'strictioi', 'ledo']) {
    const js = stripTypeScriptTypes(`const o = {${cut(rule)}};`, { mode: 'transform' });
    stat[rule] = new Function('STATUS', 'Counter', 'sumBy', 'isLocked', `${js}; return o.stat;`)(STATUS, Counter, sumBy, () => false);
}
stat.ioi = stat.oi;
let seed = 12345;
const rnd = (n) => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor((seed / 2147483648) * n); };
const cases = [];
for (const rule of ['acm', 'oi', 'ioi', 'strictioi', 'ledo']) {
    for (let c = 0; c < 60; c++) {
        const journal = [];
        for (let i = 0, n = 1 + rnd(7); i < n; i++) {
            const status = [1, 2, 3, 6, 7, 31, 0, 2][rnd(8)];
            const subtasks = [7, 31, 0].includes(status) ? undefined
                : Object.fromEntries([1, 2, 3].map((k) => [k, { score: status === 1 ? [30, 30, 40][k - 1] : rnd(4) * 10, status }]));
            const score = subtasks ? sumBy(Object.values(subtasks), 'score') : 0;
            const id = (1796457600 + i * 60).toString(16).padStart(8, '0') + String(i).padStart(16, '0');
            const rid = { id, getTimestamp: () => new Date(parseInt(id.slice(0, 8), 16) * 1000) };
            journal.push({ rid, pid: 1, status, score, subtasks });
        }
        const tdoc = { pids: [1], beginAt: new Date(1796457600000), score: { 1: 50 } };
        const res = stat[rule].call({ submitAfterAccept: rule === 'oi' }, tdoc, journal);
        // stat() 会改写 journal，这里的文件名是改写之后的，与真实导出相同
        const names = journal.map((j) => `U5_P1_R${j.rid.id}_S${j.status || 0}@${j.score}.cc`);
        const d = res.detail[1];
        cases.push({ rule, names, rid: d.rid.id, score: rule === 'acm' ? (d.status === 1 ? 50 : 0) : res.score });
    }
}
console.log(JSON.stringify(cases));
