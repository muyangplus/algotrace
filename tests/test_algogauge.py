import contextlib
import hashlib
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from algotrace import algogauge, classroom, stats, timeline  # noqa: E402
from algotrace.classroom import ClassroomError  # noqa: E402
from algotrace.review import ReviewError, statement_of  # noqa: E402

TOKEN = "syncoj_test"
CODES = {11: "// 张三 写的\nint main(){return 1;}\n".encode("gbk"), 12: b"int main(){return 2;}\n", 13: b"int main(){return 3;}\n",
         14: b"int main(){return 4;}\n", 21: b"int main(){return 5;}\n", 31: b"int main(){return 6;}\n"}


def version(i, problem, minute, judge=None, **more):
    score = None if judge is None else {"status": "done", "outcome": "AC" if judge == 100 else "WA", "score": judge, "max_score": 100}
    return {"id": i, "rel_path": f"{problem}/{problem}.cpp", "sha256": hashlib.sha256(CODES[i]).hexdigest(), "problem": problem,
            "received_at": f"2026-12-20T08:{minute:02}:00Z", "judge": score, "current": False, "in_matrix": False, **more}


def cell(problem, score, full=100, submitted=True, **more):
    return {"problem": problem, "score": score, "max_score": full, "submitted": submitted, "parse_status": "ok", **more}


def row(i, no, name, *cells):
    return {"player_id": i, "player_no": no, "player_name": name, "cells": list(cells)}


CONTESTS = [{"id": 1, "name": "模拟考 1", "status": "closed", "starts_at": "2026-12-20T08:00:00Z", "ends_at": "2026-12-20T12:00:00Z"},
            {"id": 2, "name": "模拟考 2", "status": "running", "starts_at": None, "ends_at": None}]
ROWS = {1: [row(1, "S001", "张三", cell("sum", 100), cell("sort", 0)),
            row(2, "S002", "李四", cell("sum", None, None)),
            row(3, "S003", "王五", cell("sum", None, None, False), cell("sort", None, None, False))],
        2: [row(4, "S001", "张三", cell("sum", 30)), row(5, "S002", "赵六", cell("sum", 40, submitted=False))]}
VERSIONS = {1: [version(11, "sum", 1, 0), version(12, "sum", 2), version(13, "sum", 3, 100, current=True, in_matrix=True),
                version(14, "sort", 4, 50, current=True, in_matrix=True)],
            2: [version(21, "sum", 5, current=True)], 4: [version(31, "sum", 6, 30, current=True, in_matrix=True)]}


class Fake(BaseHTTPRequestHandler):
    """模拟算衡：每页最多 2 条，只认取数据用到的接口。"""
    gone, seen = set(), []
    integration = True
    made, permissions, asks = [], ["manage_contests"], []       # asks：还要返回几次要求确认

    def log_message(self, *args):
        pass

    def send(self, body, status=200):
        body = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        Fake.seen.append((url.path, self.headers.get("Authorization")))

        def listed(items):
            at = int(q["offset"])
            self.send({"items": items[at:at + 2], "total": len(items)})

        if url.path == "/healthz":
            return self.send({"version": "0.15.0", **({"integration_api": 1} if Fake.integration else {})})
        if self.headers.get("Authorization") != f"Bearer {TOKEN}":
            code = "access_token_expired" if "old" in self.headers.get("Authorization", "") else "access_token_invalid"
            return self.send({"detail": "x", "code": code}, 401)
        if url.path.endswith("/access-tokens/self"):
            return self.send({"name": "x", "permissions": Fake.permissions, "contest_ids": None, "expires_at": None}
                             if Fake.permissions is not None else {"detail": "x", "code": "forbidden"}, 200 if Fake.permissions is not None else 403)
        part = url.path.removeprefix("/api/v1/admin/contests").strip("/").split("/")
        if part == [""]:
            return listed(CONTESTS if q["archived"] == "false" else [])
        cid = int(part[0])
        if part[1:] == ["scores"]:
            return self.send({"columns": [{"ident": "sum", "title": "求和"}, {"ident": "sort", "title": None}], "rows": ROWS[cid]})
        if part[1:] == ["judge", "versions"]:
            return listed(VERSIONS[int(q["player_id"])])
        if part[-1] == "content":
            i = int(part[3])
            return self.send({"detail": "x", "code": "gone"}, 410) if i in Fake.gone else self.send(CODES[i])
        self.send({"detail": "没有这个接口"}, 404)


    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if Fake.asks:
            code, answer = Fake.asks.pop(0)
            return self.send({"detail": "x", "code": answer, "details": {"confirm": code, "summary": {"影响": 1}}}, 409)
        if any(c["slug"] == body["slug"] for c, _ in Fake.made):
            return self.send({"detail": "场次标识已存在"}, 409)
        Fake.made.append((body, self.headers.get("X-Confirm")))
        self.send({"id": 9, **body})


class AlgoGaugeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Fake.gone, Fake.seen, Fake.integration = set(), [], True
        Fake.made, Fake.permissions, Fake.asks = [], ["manage_contests"], []
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def run_main(self, *argv, token=TOKEN):
        out = io.StringIO()
        with mock.patch.dict("os.environ", {"ALGOGAUGE_TOKEN": token}), contextlib.redirect_stdout(out):
            algogauge.main(list(argv), lambda trace: "<html>")
        return out.getvalue()

    def fetch(self, cid, *more):
        out = self.run_main("fetch", self.url + "/contests", str(cid), "--out", str(self.root), *more)
        return next(self.root.glob(f"*-{cid}")), out

    def test_list(self):
        out = self.run_main("list", self.url)
        self.assertIn("1：模拟考 1，已结束", out)
        self.assertIn("2：模拟考 2，进行中", out)
        self.assertEqual(Fake.seen[0], ("/healthz", None))      # 先看版本，这一步不带令牌

    def test_fetch(self):
        folder, out = self.fetch(1)
        trace = json.loads((folder / "trace.json").read_text("utf-8"))
        self.assertEqual([p["label"] for p in trace["problems"]], ["sum", "sort"])
        one, two = trace["students"]                            # 没参加的不在里面
        self.assertEqual([s["score"] for s in one["problems"]["1"]["submissions"]], [0, None, 100])
        self.assertEqual(one["problems"]["1"]["counted"], 2)
        self.assertEqual((one["problems"]["2"]["score"], trace["checked"]), (0, 2))
        self.assertEqual([m["pid"] for m in trace["mismatches"]], [2])      # 版本 50 分，成绩表 0 分
        self.assertIsNone(two["problems"]["1"]["score"])        # 没有分数不是 0 分
        self.assertIn("1 份代码未评测", out)
        self.assertIn("sum、sort 的题面", out)
        # 没评测过的中间版本不取；GBK 认得出；注释里的姓名去掉
        self.assertEqual(sorted(p.name for p in (folder / "code").iterdir()),
                         ["S1-sort-1.cpp", "S1-sum-1.cpp", "S1-sum-3.cpp", "S2-sum-1.cpp"])
        for path in folder.rglob("*"):
            if path.is_file():
                text = path.read_text("utf-8")
                self.assertNotIn(TOKEN, text)
                if "private" not in path.parts:
                    self.assertNotIn("张三", text)
                    self.assertNotIn("S001", text)
        with self.assertRaisesRegex(ReviewError, "缺少题面"):
            statement_of(folder, "sum")

        Fake.seen = []                                          # 再取一次不重复下载
        self.assertIn("新取得 0 份", self.fetch(1)[1])
        self.assertFalse([p for p, _ in Fake.seen if p.endswith("content")])

    def test_ungraded_is_not_zero(self):
        self.fetch(1)
        contest, = classroom.load(self.root)["contests"]
        self.assertEqual(contest["scores"], {"S1": {"sum": 1, "sort": 0}, "S2": {"sort": None}})    # sum 没评测，sort 没提交
        self.assertEqual(contest["id"].rsplit("-", 1)[1], "1")

        # 班里只有 S2 时，sum 没有人有分数，平均改用所有参加的人
        contest["members"] = ["S2"]
        for p in contest["problems"]:
            p.update(ok=True, topics=["求和"])
        self.assertEqual(stats.by_topic([contest], "S1")[0]["problems"][0]["average"], 1)
        self.assertEqual(stats.rates(contest), [0])
        self.assertEqual(stats.track([contest], "S1")["contests"][0]["average"], 0)

    def test_same_number_other_person(self):
        self.fetch(1)
        folder, out = self.fetch(2)
        self.assertIn("1 个考号", out)
        self.assertIn("考试未结束", out)
        names = json.loads((folder / "private" / "names.json").read_text("utf-8"))
        self.assertEqual({k: v["id"] for k, v in names.items()}, {"S001": "S1", "S002@2": "S3"})
        self.assertEqual(json.loads((self.fetch(2)[0] / "private" / "names.json").read_text("utf-8")), names)

    def test_lost_code(self):
        Fake.gone = {13}
        with mock.patch.dict(CODES, {14: b"broken"}):
            folder, out = self.fetch(1)
        self.assertIn("2 份代码取得失败或内容不完整", out)
        Fake.gone = set()
        self.assertIn("新取得 2 份", self.fetch(1)[1])

    def test_site_name(self):
        self.assertEqual(self.fetch(1, "--site", "school")[0].name, "school-1")
        with self.assertRaises(SystemExit):
            self.fetch(1, "--site", "../x")

    def new(self, *answers, name="周测", start="2099-03-01T08:30"):
        with mock.patch("builtins.input", side_effect=answers):
            return self.run_main("new", self.url, name, "--start", start, "--hours", "2.5")

    def test_new_contest(self):
        self.assertIn("已取消", self.new("n"))
        self.assertEqual(Fake.made, [])
        self.assertIn("已新建场次 9", self.new("y"))
        plan, code = Fake.made[0]
        begin, end = (timeline.timestamp(plan[k]) for k in ("starts_at", "ends_at"))
        self.assertEqual((time.strftime("%Y-%m-%d %H:%M", time.localtime(begin)), end - begin), ("2099-03-01 08:30", 9000))
        self.assertEqual((plan["name"], plan["status"], code), ("周测", "draft", None))
        with self.assertRaisesRegex(SystemExit, "未重复新建"):        # 不会重复建
            self.new("y")
        self.assertIn("已有同名", self.new("n", name="模拟考 1"))
        for more, why in (({"start": "2020-01-01T08:00"}, "不能早于"), ({"start": "明天"}, "格式应为"), ({"name": " "}, "名称")):
            with self.assertRaisesRegex(SystemExit, why):
                self.new(**more)
        for Fake.permissions, why in ((["read_results"], "无新建场次的权限"), (None, "不支持用令牌新建场次")):
            with self.assertRaisesRegex(SystemExit, why):
                self.new("y", name="另一场")
        self.assertEqual(len(Fake.made), 1)

    def test_server_asks_to_confirm(self):
        Fake.asks = [("c1", "confirmation_required"), ("c2", "confirmation_changed")]
        self.assertIn("请重新核对", self.new("y", "y", "y"))      # 每次都重新问人
        self.assertEqual(Fake.made[0][1], "c2")
        Fake.asks = [("c3", "confirmation_required")]
        self.assertIn("已取消", self.new("y", "n", name="另一场"))
        self.assertEqual(len(Fake.made), 1)

    def test_summary(self):
        self.assertEqual(algogauge.summary_lines({
            "title": "删除场次", "contests": {"total": 1, "items": ["m1"]}, "players": {"total": 60, "items": ["S1", "S2"]},
            "counts": {"代码": 3}, "changes": ["状态改为进行中"], "confirm_text": "m1", "new": [1]}),
            ["删除场次", "场次 1 个：m1", "考号 60 个：S1、S2 等", "代码：3", "状态改为进行中", "输入的名称：m1", "new：[1]"])

    def test_errors(self):
        for argv, token, text in ((("list", self.url), "bad", "令牌无效"), (("list", self.url), "old", "已过期"),
                                  (("list", "10.0.0.5"), TOKEN, "请填写"), (("list", "http://127.0.0.1:1"), TOKEN, "无法连接"),
                                  (("list", self.url), "中文", "令牌不能包含"),
                                  (("fetch", self.url, "9", "--out", str(self.root)), TOKEN, "未找到场次 9")):
            with self.subTest(text), self.assertRaisesRegex(SystemExit, text):
                self.run_main(*argv, token=token)
        Fake.integration = False
        with self.assertRaisesRegex(SystemExit, "版本过低"):
            self.run_main("list", self.url)

    def test_address(self):
        self.assertEqual(algogauge.address(" HTTP://10.0.0.5:8000/contests/3?x=1 "), "http://10.0.0.5:8000")
        for bad in ("http://user:pw@host/", "ftp://x", ""):
            with self.assertRaises(ClassroomError):
                algogauge.address(bad)


if __name__ == "__main__":
    unittest.main()
