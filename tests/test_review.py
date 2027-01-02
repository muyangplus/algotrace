import functools
import http.client
import json
import os
import shutil
import stat
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from algotrace import claude_cli, review as R
from algotrace.sandbox import risky, run
from algotrace.studio import Studio

# Windows 上文件被占用时删不掉临时文件夹，不算测试失败；Python 3.9 没有这个参数
KEEP_GOING = {"ignore_cleanup_errors": True} if sys.version_info >= (3, 10) else {}
STATEMENT = """# 数子段

时间限制 1000 ms，内存限制 256 MB

## 题目描述

n 个正整数，数有多少个连续子段的和不超过 k。

## 样例

<input>3 100
1 2 3</input><output>6</output>
"""
STUDENT = """#include <iostream>
using namespace std;
int n,k,a[200010];
int main(){
    cin >> n >> k;
    for(int i = 1;i <= n;i++) cin >> a[i];
    long long s = 0,ans = 0;
    int l = 1;
    for(int r = 1;r <= n;r++){
        s += a[r];
        if(s > k){
            s -= a[l];
            l++;
        }
        ans += r - l + 1;
    }
    cout << ans;
}
"""
FIXED = STUDENT.replace("if(s > k)", "while(s > k)")
BRUTE = """#include <iostream>
using namespace std;
int main(){int n,k,a[99],c=0;cin>>n>>k;for(int i=0;i<n;i++)cin>>a[i];
for(int i=0;i<n;i++)for(int j=i,s=0;j<n;j++){s+=a[j];c+=s<=k;}cout<<c;}
"""
GEN = """#include <iostream>
#include <random>
#include <cstdlib>
using namespace std;
int main(int c,char**v){mt19937 r(atoi(v[1]));int z=atoi(v[2]),n=z==9?200000:r()%(z*3)+1;
cout<<n<<' '<<r()%6+1<<'\\n';while(n--)cout<<r()%5+1<<' ';}
"""


def answer(code):
    return ("## 一句话\n**退得不够**\n## 你的思路\n1. 双指针\n## 错在哪里\n错误行：11-14\n只退一步\n## 反例\n走一遍\n"
            f"## 改好的代码\n```cpp\n{code}```\n## 怎么改\n1. 换成 while\n## 记住一点\n想想够不够\n")


class Fake:
    """按顺序给出回答；备题的问题单独回答。"""
    def __init__(self, *answers, brute=BRUTE):
        self.answers, self.prompts, self.brute = list(answers), [], brute

    def __call__(self, system, prompt, on_text=lambda s: None, **kw):
        self.prompts.append(prompt)
        if "<brute>" in prompt:
            return f"<unique>yes</unique>\n<brute>\n```cpp\n{self.brute}```\n</brute>\n<gen>\n{GEN}</gen>", {"usd": 0.1}
        text = self.answers.pop(0)
        for i in range(0, len(text), 9):
            on_text(text[i:i + 9])
        return text, {"usd": 0.1}


def contest(root):
    folder = Path(root)
    for d in ("problems", "code", "private"):
        (folder / d).mkdir()
    (folder / "problems/B.md").write_text(STATEMENT, "utf-8")
    (folder / "code/S1-B-1.cpp").write_text(STUDENT, "utf-8")
    (folder / "private/names.json").write_text('{"SECRET":1}', "utf-8")
    (folder / "contest.json").write_text(json.dumps({
        "contest": {"title": "周赛"}, "problems": [{"displayId": "B", "displayTitle": "数子段"}],
        "submissions": [{"uid": "S1", "displayId": "B", "score": 40, "code": "code/S1-B-1.cpp"}]}), "utf-8")
    return folder


@unittest.skipUnless(shutil.which("g++"), "需要 g++")
class Sandbox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(**KEEP_GOING)
        cls.addClassCleanup(cls.tmp.cleanup)

    def go(self, body, **kw):
        exe, error = R.compile_cpp("#include <iostream>\n#include <vector>\n#include <cstdlib>\nint main(){" + body + "}", Path(self.tmp.name))
        self.assertEqual(error, "")
        return run([exe], **kw)

    def test_limits(self):
        r = self.go("int a,b;std::cin>>a>>b;std::cout<<a+b;", text="1 2")
        self.assertEqual((r.status, r.out), ("OK", "3"))
        self.assertEqual(self.go("volatile int x=1;while(x);", seconds=0.5).status, "TLE")
        self.assertEqual(self.go("return 3;").status, "RE")
        self.assertEqual(self.go("for(;;)std::cout<<\"0123456789012345678901234567890123456789\";", seconds=20).status, "OLE")
        r = self.go("std::vector<char*>v;for(;;){char*p=new char[1<<20];for(int i=0;i<1<<20;i+=4096)p[i]=1;v.push_back(p);}", mb=64, seconds=10)
        self.assertEqual(r.status, "MLE")
        # 申请失败的内存不计入峰值，按错误输出判断。输出地址是为了避免编译器省去申请
        for body in ("volatile int n=1000000000;std::vector<int> v(n);std::cout<<(void*)v.data();", "std::vector<int> v;for(;;)v.push_back(1);"):
            self.assertEqual(self.go(body, mb=256, seconds=10).status, "MLE", body)
        use = "volatile char*p=new char[235<<20];for(int i=0;i<235<<20;i+=4096)p[i]=1;"
        self.assertEqual(self.go(use + "return 1;", mb=256, seconds=10).status, "RE")
        if sys.platform != "win32":     # Windows 上按峰值推断
            self.assertEqual(self.go(use + "abort();", mb=256, seconds=10).status, "RE")
        # 错误输出很多时不阻塞，也不计入输出
        r = self.go("for(int i=0;i<200000;i++)std::cerr<<\"0123456789\";std::cout<<1;", seconds=10)
        self.assertEqual((r.status, r.out), ("OK", "1"))

    def test_no_secrets_in_environment(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "k"}):
            self.assertEqual(self.go("std::cout<<(getenv(\"ANTHROPIC_API_KEY\")?1:0);").out, "0")

    @unittest.skipUnless(sys.platform == "win32", "只有 Windows 限制子进程")
    def test_no_child_process(self):
        self.assertNotEqual(self.go("std::cout<<system(\"echo hi\");").out.strip()[:2], "hi")


class Pieces(unittest.TestCase):
    def test_risky(self):
        self.assertEqual(risky(STUDENT), [])
        self.assertEqual(risky("#include <bits/stdc++.h>\nint fork_count; void f(){ make_system(); }"), [])
        for bad in ('system("x");', "#include <windows.h>", '#include "/etc/passwd"', 'freopen("a.in","r",stdin);', "ifstream f;",
                    "#include <winsock2.h>", "asm(\"nop\");", "sys\\\ntem(\"x\")"):
            self.assertTrue(risky(bad), bad)

    def test_smallest_case_is_easy_by_hand(self):
        cases = ["2 2 1000000000000000\n1 1\n1 2 3\n1 2 1", "2 3 5\n1 1\n1 2 3\n1 2 1\n2", "3 3 3\n1 1 1\n" + "1 2 3\n" * 3]
        self.assertEqual(min(cases, key=R.hand_size), cases[1])

    def test_samples_and_limits(self):
        self.assertEqual(R.samples(STATEMENT), [("3 100\n1 2 3\n", "6")])
        self.assertEqual(R.samples("## 样例\n<input>1 &lt; 2</input><output>a</output>\n## 说明\n<input>x</input><output>y</output>"), [("1 < 2\n", "a")])
        self.assertEqual(R.limits(STATEMENT), (1.0, 256))


@unittest.skipUnless(shutil.which("g++"), "需要 g++")
class Flow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(**KEEP_GOING)
        self.addCleanup(self.tmp.cleanup)
        self.folder = contest(self.tmp.name)

    def test_review(self):
        ask, seen = Fake(answer(FIXED)), []
        r = R.review(self.folder, "S1-B-1.cpp", lambda k, v: seen.append(k), ask=ask)
        self.assertTrue(r["ok"])
        case = r["before"]["case"]
        self.assertLessEqual(len(case["input"].split()), 5)      # 反例要小，最多 3 个数
        self.assertIn(case["input"], ask.prompts[-1])
        self.assertIn(" 11|         if(s > k){", ask.prompts[-1])
        self.assertNotIn("SECRET", "".join(ask.prompts))
        self.assertLess(seen.index("facts"), seen.index("text"))
        text = (self.folder / "review/S1-B-1.md").read_text("utf-8")
        self.assertIn("-        if(s > k){\n+        while(s > k){", text)
        # 改好的代码用同样的数据再测，正确答案不重新算
        prep, cache = R.prepare(self.folder, "B", ask=None), {}
        # 平时到时间就停，慢的电脑上两次测的组数会不同；这里只测 20 组，时间放宽
        with mock.patch.object(R, "fuzz", functools.partial(R.fuzz, budget=120, each=20)):
            a = R.examine(FIXED, STATEMENT, prep, [], self.folder / "prep/bin", cache)
            with mock.patch.object(R, "run", wraps=R.run) as runs:
                b = R.examine(FIXED, STATEMENT, prep, [], self.folder / "prep/bin", cache)
        self.assertEqual(a["tests"], 60)
        self.assertEqual((a["tests"], a["bad"]), (b["tests"], b["bad"]))
        self.assertLessEqual(runs.call_count, b["tests"] + 3)
        # 第二次不再备题
        ask = Fake(answer(FIXED))
        R.review(self.folder, "S1-B-1.cpp", ask=ask)
        self.assertEqual(len(ask.prompts), 1)

    def test_wrong_fix_is_repaired_or_reported(self):
        self.assertTrue(R.review(self.folder, "S1-B-1.cpp", ask=Fake(answer(STUDENT), answer(FIXED)))["ok"])
        r = R.review(self.folder, "S1-B-1.cpp", ask=Fake(answer(STUDENT), answer(STUDENT)))
        self.assertFalse(r["ok"])
        self.assertIn("未全部通过", R.verdict(r))

    def test_wrong_brute_is_rejected(self):
        with self.assertRaisesRegex(R.ReviewError, "备题失败"):
            R.prepare(self.folder, "B", ask=Fake(brute=BRUTE.replace("s<=k", "s<k-99")))

    def test_teacher_files(self):
        d = self.folder / "given/B"
        d.mkdir(parents=True)
        (d / "std.cpp").write_text(FIXED, "utf-8")
        (d / "1.in").write_text("3 3\n1 1 3", "utf-8")
        (d / "1.ans").write_text("4\n", "utf-8")
        ask = Fake(answer(FIXED))
        r = R.review(self.folder, "S1-B-1.cpp", ask=ask)
        self.assertEqual(r["before"]["data"], {"count": 1, "failed": [("1", "WA")]})
        self.assertEqual(r["after"]["data"]["failed"], [])
        self.assertIn("<reference>", ask.prompts[-1])

    def test_risky_code_is_not_run(self):
        (self.folder / "code/S1-B-2.cpp").write_text("#include <cstdlib>\nint main(){system(\"x\");}", "utf-8")
        r = R.review(self.folder, "S1-B-2.cpp", ask=Fake(answer(FIXED)))
        self.assertIn("启动其他程序", r["before"]["error"])

    def test_page(self):
        studio = Studio(self.folder)
        server = ThreadingHTTPServer(("127.0.0.1", 0), studio.handler())
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        port = server.server_address[1]

        def call(method, path, body=None, **headers):
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=60)
            c.request(method, path, json.dumps(body) if body else None, headers)
            r = c.getresponse()
            return r.status, r.read().decode()

        ok = {"X-Token": studio.token}
        self.assertIn(studio.token, call("GET", "/")[1])
        self.assertEqual(call("GET", "/", Host="evil.example")[0], 403)
        self.assertEqual(call("GET", "/api/list")[0], 403)
        item = json.loads(call("GET", "/api/list", **ok)[1])["items"][0]
        self.assertEqual((item["who"], item["score"], item["done"]), ("S1", 40, False))
        self.assertEqual(call("GET", "/api/get?name=../private/names.json", **ok)[0], 404)
        with mock.patch.object(claude_cli, "ask", Fake(answer(FIXED))):
            status, text = call("POST", "/api/review", {"name": "S1-B-1.cpp"}, **ok)
        last = json.loads(text.splitlines()[-1])
        self.assertEqual((status, last[0], last[1]["ok"]), (200, "done", True))
        call("POST", "/api/engine", {"engine": "api", "key": "sk-secret"}, **ok)
        text = call("GET", "/api/engine", **ok)[1]
        self.assertTrue(json.loads(text)["key"])
        self.assertNotIn("sk-secret", text)


@unittest.skipIf(os.name == "nt", "假的 claude 命令是 shell 脚本")
class Cli(unittest.TestCase):
    def test_claude_code(self):
        with tempfile.TemporaryDirectory() as d:
            exe = Path(d) / "claude"
            lines = [{"type": "stream_event", "event": {"delta": {"type": "text_delta", "text": t}}} for t in ("你", "好")]
            lines.append({"type": "result", "is_error": False, "result": "你好", "total_cost_usd": 0.2, "usage": {"output_tokens": 3}})
            exe.write_text(f'#!/bin/sh\necho "$@" > {d}/args\necho "$ANTHROPIC_API_KEY" > {d}/key\ncat > {d}/in\ncat <<\'X\'\n'
                           + "\n".join(json.dumps(x) for x in lines) + "\nX\n")
            exe.chmod(exe.stat().st_mode | stat.S_IXUSR)
            got = []
            with mock.patch.object(claude_cli.shutil, "which", lambda n: str(exe)), \
                    mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-secret"}):
                text, usage = claude_cli.ask("系统", "代码", got.append)
            self.assertEqual((text, got, usage["usd"]), ("你好", ["你", "好"], 0.2))
            self.assertEqual((Path(d) / "key").read_text().strip(), "")      # 不会悄悄改用密钥计费
            self.assertEqual((Path(d) / "in").read_text(), "代码")
            self.assertNotIn("代码", (Path(d) / "args").read_text())

    def test_not_signed_in(self):
        with mock.patch.object(claude_cli.shutil, "which", lambda n: None):
            with self.assertRaisesRegex(claude_cli.ModelError, "未找到 claude"):
                claude_cli.ask("", "")


if __name__ == "__main__":
    unittest.main()
