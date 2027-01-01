"""讲评页的语法高亮和增删对比。需要 Node.js，没有时跳过。"""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

PAGE = Path(__file__).parents[1] / "algotrace" / "review.html"
NODE = shutil.which("node")
CPP = '''#include <bits/stdc++.h>
/* 第一行
   int x */
int main() {
\tlong long a = 1'000'000LL; // "不是字符串"
\tstring s = "a\\"/*b*/", r = R"(x
"y")"; char c = '\\'';
\tif (a<b && x1 > 0x1F) cout << f(a) << 1e-9;
}
'''
PY = "@cache\ndef f(x):  # 注释\n    '''多行\n    return'''\n    return f\"{x}\" if x != 0 else None\n"


@unittest.skipUnless(NODE, "没有 Node.js")
class Page(unittest.TestCase):
    def run_js(self, call, *args):
        text = PAGE.read_text("utf-8")
        part = text[text.index("// ── 语法高亮"):text.index("// ── 高亮和对比结束")]
        code = f"{part}\nprocess.stdout.write(JSON.stringify({call}(...JSON.parse(require('fs').readFileSync(0,'utf8')))))"
        r = subprocess.run([NODE, "-e", code], input=json.dumps(args).encode(), capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr.decode("utf-8", "replace"))
        return json.loads(r.stdout)

    def paint(self, text, lang):
        rows = self.run_js("paint", text, lang)
        self.assertEqual("\n".join("".join(s for _, s in row) for row in rows), text)       # 不增减任何字符
        return [{s: c for c, s in row if c} for row in rows]

    def test_cpp(self):
        rows = self.paint(CPP, "cpp")
        self.assertEqual(rows[0], {"#include <bits/stdc++.h>": "p"})
        self.assertEqual((rows[1], rows[2]), ({"/* 第一行": "c"}, {"   int x */": "c"}))
        self.assertEqual(rows[3], {"int": "t", "main": "f"})
        self.assertEqual(rows[4], {"long": "t", "1'000'000LL": "n", '// "不是字符串"': "c"})
        self.assertEqual(rows[5]['"a\\"/*b*/"'], "s")
        self.assertEqual((rows[5]['R"(x'], rows[6]['"y")"'], rows[6]["'\\''"]), ("s", "s", "s"))
        self.assertEqual(rows[7], {"if": "k", "0x1F": "n", "f": "f", "1e-9": "n"})

    def test_python_and_unknown(self):
        rows = self.paint(PY, "py")
        self.assertEqual((rows[0], rows[1]), ({"@cache": "p"}, {"def": "k", "f": "f", "# 注释": "c"}))
        self.assertEqual((rows[2], rows[3]), ({"'''多行": "s"}, {"    return'''": "s"}))
        self.assertEqual(rows[4]["None"], "k")
        self.assertEqual(self.paint("<b>if</b>\n", "xyz"), [{}, {}])

    def test_unfinished(self):
        for text in ('"abc\nint x;', "/* abc\nint x;", 'R"(abc\n', "'", "'''a\nb", "#", "", "\\"):
            for lang in ("cpp", "py", "java", "js"):
                self.paint(text, lang)
        self.assertEqual(self.paint('"abc\nint x;', "cpp")[1], {"int": "t"})

    def test_diff(self):
        old = ["a", "  for (int i = 1; i <= n; i++)", "b", "gone"]
        new = ["a", "  for (int i = n; i >= 1; i--)", "b", "c"]
        rows = self.run_js("diff", old, new)
        self.assertEqual([x[:3] for x in rows], [[" ", 0, 0], ["-", 1, -1], ["+", -1, 1], [" ", 2, 2], ["-", 3, -1], ["+", -1, 3]])
        marked = lambda text, parts: [text[a:b] for a, b in parts]
        self.assertEqual(marked(old[1], rows[1][3]), ["1", "<", "n", "++"])
        self.assertEqual(marked(new[1], rows[2][3]), ["n", ">", "1", "--"])
        self.assertEqual((rows[4][3], rows[5][3]), ([], []))      # 完全不同的两行不标行内改动


if __name__ == "__main__":
    unittest.main()
