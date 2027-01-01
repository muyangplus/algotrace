import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from algotrace.anonymize import clean, extension  # noqa: E402
from algotrace.connect import sync  # noqa: E402
from algotrace import hoj_client  # noqa: E402
from algotrace.hoj_client import HojClient, HojError, parse_url  # noqa: E402

CODES = {1: "// 作者 王小明\nint main() { puts(\"YES\"); }\n", 2: "int main() { return 20251234; }\n", 3: None}


def sub(i, uid, minute, status, score):
    return {"uid": uid, "username": f"login_{uid}", "submitId": i, "displayId": "A", "status": status, "score": score,
            "submitTime": f"2026-01-01T00:{minute:02}:00.000+0000", "language": "C++ 17"}


class Fake(BaseHTTPRequestHandler):
    """模拟 HOJ：只认下面这些接口，其余一律报错。"""
    seen = []
    subs = [sub(1, "u1", 5, 8, 60), sub(2, "u1", 6, 0, 100), sub(3, "u2", 7, 0, 100)]
    broken = {}             # 提交编号 -> 还要失败几次

    def log_message(self, *args):
        pass

    def answer(self, data=None, status=200, msg="success", headers=()):
        body = json.dumps({"status": status, "msg": msg, "data": data}).encode()
        self.send_response(200)
        for k, v in headers:
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.route(body)

    def do_GET(self):
        self.route({k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()})

    def route(self, q):
        path = urlsplit(self.path).path
        Fake.seen.append((self.command, path))
        if path == "/moved/api/login":
            self.send_response(302)
            self.send_header("Location", "http://127.0.0.1:1/")
            self.end_headers()
            return
        if path == "/api/login":
            if q["password"] != "right-pass":
                return self.answer(status=400, msg="用户名或密码错误！")
            return self.answer({}, headers=[("Authorization", "tok1")])
        if self.headers["Authorization"] not in ("tok1", "tok2"):
            return self.answer(status=401, msg="请先登录")
        if path == "/api/contest-submissions":
            page = int(q["currentPage"])
            # 每页 2 条，检查翻页；重复给出一条，检查去重
            return self.answer({"total": 101 if page == 1 else 0, "records": Fake.subs if page == 1 else Fake.subs[:1]},
                               headers=[("Refresh-Token", "true"), ("Authorization", "tok2")])
        if path == "/api/get-contest-rank":
            last = {s["uid"]: s["score"] for s in Fake.subs}
            return self.answer({"total": 2, "records": [
                {"uid": u, "username": f"login_{u}", "realname": "王小明", "submissionInfo": {"A": v}} for u, v in last.items()]})
        if path == "/api/get-contest-info":
            return self.answer({"title": "模拟", "type": 1, "oiRankScoreType": "Recent", "author": "teacher",
                                "startTime": "2026-01-01T00:00:00.000+0000", "endTime": "2026-01-01T04:00:00.000+0000"})
        if path == "/api/get-contest-problem":
            return self.answer([{"displayId": "A", "displayTitle": "甲题"}])
        if path == "/api/get-contest-problem-details":
            return self.answer({"tags": [{"name": "贪心"}], "problem": {"problemId": "P1001", "title": "甲题", "description": "输出 YES", "timeLimit": 1000, "memoryLimit": 256}})
        if path == "/api/get-submission-detail":
            if Fake.broken.get(int(q["submitId"])):
                Fake.broken[int(q["submitId"])] -= 1
                return self.answer(status=500, msg="服务器忙")
            return self.answer({"submission": {"code": CODES.get(int(q["submitId"]), "int main() {}\n")}})
        self.answer(status=404, msg="no such api")


class Connect(unittest.TestCase):
    def setUp(self):
        Fake.seen, Fake.subs, Fake.broken = [], Fake.subs[:3], {}
        hoj_client.RETRY = (0, 0)
        self.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_sync(self):
        client = HojClient(self.base)
        client.login("t", "right-pass")
        out = Path(self.tmp.name)
        r = sync(client, 7, out, lambda d: "page", say=lambda t: None)
        self.assertEqual((r["new"], r["held"], r["denied"]), (["S1-A-1.cpp"], ["S1-A-2.cpp"], 1))
        self.assertEqual(r["trace"]["mismatches"], [])
        self.assertEqual((out / "code/S1-A-1.cpp").read_text("utf-8"), ' \nint main() { puts("YES"); }\n')
        # 只有 private/ 里有姓名和账号
        for f in out.rglob("*"):
            if f.is_file() and "private" not in f.parts:
                text = f.read_text("utf-8")
                for word in ("王小明", "login_", "u1", "20251234", "teacher"):
                    self.assertNotIn(word, text, f)
        # 再取一次：编号不变，只下载新的一份；没有权限的下次还会再试
        Fake.seen.clear()
        Fake.subs = Fake.subs + [sub(4, "u2", 9, 0, 100)]
        r = sync(client, 7, out, lambda d: "page", say=lambda t: None)
        self.assertEqual(r["new"], ["S2-A-2.cpp"])
        self.assertEqual(sum(p == "/api/get-submission-detail" for _, p in Fake.seen), 2)
        self.assertEqual({p for m, p in Fake.seen if m == "POST"}, {"/api/get-contest-rank"})

    def test_same_number_in_every_contest(self):
        self.addCleanup(setattr, Fake, "subs", Fake.subs)
        client, root = HojClient(self.base), Path(self.tmp.name)
        client.login("t", "right-pass")
        sync(client, 7, root / "oj-7", lambda d: "page", say=lambda t: None, root=root)
        # 下一场里 u2 先交，编号不变；新学生接着编
        Fake.subs = [sub(5, "u2", 1, 0, 100), sub(6, "u3", 2, 0, 100), sub(7, "u1", 3, 0, 100)]
        sync(client, 8, root / "oj-8", lambda d: "page", say=lambda t: None, root=root)
        people = json.loads((root / "oj-8/private/names.json").read_text("utf-8"))
        self.assertEqual({u: p["id"] for u, p in people.items()}, {"u2": "S2", "u3": "S3", "u1": "S1"})
        tags = json.loads((root / "oj-8/problems/tags.json").read_text("utf-8"))
        self.assertEqual(tags, {"A": {"tags": ["贪心"], "final": True, "problemId": "P1001"}})

    def test_failures(self):
        client = HojClient(self.base)
        client.login("t", "right-pass")
        out, lines = Path(self.tmp.name), []
        # 第 1 份失败两次后成功，第 2 份一直失败：其余照取，图照样有
        Fake.broken = {1: 2, 2: 99}
        r = sync(client, 7, out, lambda d: "page", say=lines.append)
        self.assertEqual((r["new"], r["failed"]), (["S1-A-1.cpp"], ["S1-A-2.cpp"]))
        self.assertTrue((out / "report.html").exists())
        self.assertTrue(lines[0].startswith("成绩图已生成"))
        Fake.broken = {}
        r = sync(client, 7, out, lambda d: "page", say=lines.append)
        self.assertEqual((r["new"], r["held"], r["failed"]), ([], ["S1-A-2.cpp"], []))
        data = json.loads((out / "contest.json").read_text("utf-8"))
        self.assertEqual([s.get("code") for s in data["submissions"]], ["code/S1-A-1.cpp", None, None])

    def test_login_errors(self):
        with self.assertRaises(HojError) as e:
            HojClient(self.base).login("t", "secret-wrong")
        self.assertNotIn("secret-wrong", str(e.exception))
        with self.assertRaises(HojError):
            HojClient(self.base).contest(7)
        with self.assertRaises(HojError) as e:
            HojClient(self.base + "/moved").login("t", "right-pass")
        self.assertIn("跳转", str(e.exception))

    def test_command(self):
        env = {**os.environ, "HOJ_USER": "t", "HOJ_PASSWORD": "right-pass", "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, "-m", "algotrace", "connect", self.base + "/contest/7/rank", "--once",
                            "--out", self.tmp.name], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 格不一致", r.stdout)
        kept = "".join(f.read_text("utf-8") for f in Path(self.tmp.name).rglob("*") if f.is_file())
        self.assertIn("已登录", next(Path(self.tmp.name).glob("*/connect.log")).read_text("utf-8"))
        self.assertNotIn("right-pass", r.stdout + r.stderr + kept)
        self.assertNotIn("tok1", r.stdout + r.stderr + kept)


    def test_wrong_password_is_logged(self):
        env = {**os.environ, "HOJ_USER": "someone", "HOJ_PASSWORD": "secret-wrong", "PYTHONIOENCODING": "utf-8"}
        r = subprocess.run([sys.executable, "-m", "algotrace", "connect", self.base + "/contest/7", "--once",
                            "--out", self.tmp.name], cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
        log = (next(Path(self.tmp.name).iterdir()) / "connect.log").read_text("utf-8")
        self.assertEqual(r.returncode, 1)
        self.assertIn("用户名或密码错误", log)
        self.assertNotIn("secret-wrong", log + r.stdout + r.stderr)
        self.assertNotIn("someone", log)


class Url(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_url("https://a.cn/contest/7/rank"), ("https://a.cn", 7))
        self.assertEqual(parse_url("http://a.cn:8080/oj/contest/3"), ("http://a.cn:8080/oj", 3))
        for bad in ("https://a.cn/problem/1", "https://a.cn@b.cn/contest/1", "7"):
            with self.assertRaises(HojError):
                parse_url(bad)


class Clean(unittest.TestCase):
    def test_lines_and_strings(self):
        code = '#include <cstdio>\n/* 张三\n 高一 */ int a; // zhang\nint main(){printf("%d %lld\\n",a);puts("zhangsan");puts("20251234");char c=\'"\';}\n'
        text, reasons = clean(code, "cpp")
        self.assertEqual(reasons, [])
        self.assertEqual(text.count("\n"), code.count("\n"))
        self.assertIn('printf("%d %lld\\n",a)', text)
        self.assertIn("'\"'", text)
        for word in ("张三", "高一", "zhang", "20251234"):
            self.assertNotIn(word, text)

    def test_names_and_doubts(self):
        self.assertEqual(clean("int Tom_2008_sum;", "cpp", ["tom_2008"]), ("int NAME_sum;", []))
        self.assertTrue(clean("int bob;", "cpp", ["bob"])[1])
        self.assertTrue(clean("int 王;", "cpp")[1])
        self.assertTrue(clean("long long x = 13800138000;", "cpp")[1])
        self.assertTrue(clean("x", None)[1])
        self.assertEqual(clean("const int M = 1000000007, P = 998244353, I = 0x3f3f3f3f; int d[100010];", "cpp")[1], [])

    def test_names_keep_code_working(self):
        # 考号和数组大小相同、用户名是关键字时，代码仍要能编译
        code = "int a[1005], s1005;\nint main(){long long n=100100;}\n"
        self.assertEqual(clean(code, "cpp", ["1005", "1001", "main", "long"])[0], code.replace("s1005", "sNAME"))
        self.assertEqual(clean("int mainZhang, x_zhang;", "cpp", ["zhang"])[0], "int mainNAME, x_NAME;")

    def test_python(self):
        text, reasons = clean('"""李四\n"""\nprint("NO")  # 李四\ns = \'li si\'\n', "py", (), "输出 NO")
        self.assertEqual((reasons, text.count("\n")), ([], 4))
        self.assertIn('print("NO")', text)
        self.assertNotIn("李四", text)
        self.assertNotIn("li si", text)

    def test_languages(self):
        self.assertEqual([extension(x) for x in ("C++ 17 With O2", "C", "C With O2", "Java", "JavaScript Node", "Python3", "Pascal")],
                         ["cpp", "c", "c", "java", "js", "py", None])


if __name__ == "__main__":
    unittest.main()
