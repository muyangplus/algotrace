import json
import shutil
import subprocess
import unittest
from pathlib import Path

PAGE = Path(__file__).parents[1] / "algotrace" / "pages" / "works.js"
# 载入页面脚本，用假的接口预演一次，再做 STEPS 里的操作
RUN = r"""
const fs = require('fs'), src = fs.readFileSync(process.argv[1], 'utf8');
global.addEventListener = () => {}; global.document = { querySelectorAll: () => [] };
global.esc = x => String(x ?? ''); global.row = x => `<li>${x}</li>`; global.link = (...x) => x.join('/'); global.draw = () => {};
let result, path;
global.api = async to => { if (!to.startsWith('/api/works/job')) { path = to; return { job: 1 } } return { running: false, result: path.endsWith('/contest') ? preview : result } };
const { kits, oj, WORK, flow, practice, make } = new Function(src + ';return { kits, oj, WORK, flow, practice, make }')();
const q = dir => ({ dir, title: dir.toUpperCase(), published: [] });
const k = kits.x = { key: 'x', render: () => '', form: { title: '周测', start: '2099-03-01T08:30', hours: 3, rule: 'oi' }, groups: [{ topic: '栈', count: 1 }], picks: [{ problems: [q('a')] }], W: { site: 'one', place: '7', gauge: {} } };
oj.sites = [{ id: 'one', name: '甲站', oj: 'hoj' }, { id: 'two', name: '乙站', oj: 'hoj' }]; oj.places.one = { list: [{ id: 7, name: '一班' }] };
const preview = { state: 'preview', code: 'c', items: [] }, out = {};
(async () => {
  result = preview; await practice(k, k.W, 0); out.publish = flow(k);
  WORK.change.site({ value: 'two' }); out.site = flow(k);
  await practice(k, k.W, 0); out.second = flow(k);
  WORK.change.place({ value: '9' }); out.place = flow(k);
  await practice(k, k.W, 0);
  result = [{ problems: [q('b')] }]; await WORK.do.swap({ key: 'x', i: 0 }); out.swap = flow(k); out.now = k.picks[0].problems[0].dir;
  // 预演的结果回来以前换了站点
  result = preview; const late = practice(k, k.W, 0); WORK.change.site({ value: 'one' }); await late; out.late = flow(k);
  // 执行当中换站点：说明和发布记录都跟着真正发布的站点
  await practice(k, k.W, 0); result = { state: 'done', items: [{ problem: 'b', status: 'ok', notes: [] }] };
  const doing = WORK.do.agree({ key: 'x' }); WORK.change.site({ value: 'two' }); await doing; out.record = k.picks[0].problems[0].published;
  // 两步之间改名称，第二步仍是开始时的名称
  k.flow = null; k.W.site = 'one'; k.W.place = '7'; result = { state: 'nothing', items: [] };
  const two = make(k); k.form.title = '新名称'; await two; out.contest = flow(k);
  console.log(JSON.stringify(out));
})();
"""


@unittest.skipUnless(shutil.which("node"), "没有 Node.js")
class WorksPage(unittest.TestCase):
    def test_preview_follows_choice(self):
        r = subprocess.run(["node", "-e", RUN, str(PAGE)], capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertIn("将发布到甲站的「一班」", out["publish"])
        self.assertIn("将发布到乙站（全站）", out["second"])
        for name in ("site", "place", "swap", "late"):      # 内容变了，预演作废
            self.assertEqual(out[name], "", name)
        self.assertEqual(out["now"], "b")
        self.assertEqual(out["record"], [{"connection": "one", "place": None, "pid": None}])
        self.assertIn("将在甲站的「一班」创建比赛「周测」", out["contest"])


if __name__ == "__main__":
    unittest.main()
