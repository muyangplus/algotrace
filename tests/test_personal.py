"""学生个人使用：只取自己的，比赛没结束不讲评，别人的信息不落盘。HOJ 是模拟的，站点的回答按它的源码写。"""
import json
import sys
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from algotrace import classroom, connect, hoj_client, personal, review, stats  # noqa: E402
from algotrace.hoj_client import HIDDEN, HojClient, parse_site  # noqa: E402
from algotrace.web import Web  # noqa: E402

CODE = "#include <cstdio>\nint main() { int n; scanf(\"%d\", &n); printf(\"%d\", n); }\n"
OTHERS = ("乙同学", "丙同学", "user_b", "user_c", "uid-b", "uid-c")


def contest(cid, title, day, status, problems, scores, **more):
    """scores：用户 -> 每道题依次交出的得分。"""
    subs, no = [], cid * 1000
    for who, row in scores.items():
        for (label, _, _), tries in zip(problems, row):
            for i, score in enumerate(tries):
                no += 1
                subs.append({"uid": f"uid-{who}", "username": f"user_{who}", "submitId": no, "displayId": label, "status": 0 if score == 100 else 8,
                             "score": score, "submitTime": f"2026-{day}T0{i}:{no % 50:02}:00.000+0000", "language": "C++ 17"})
    return {"id": cid, "title": title, "type": 1, "oiRankScoreType": "Recent", "author": "teacher", "status": status, "gid": None,
            "startTime": f"2026-{day}T00:00:00.000+0000", "endTime": f"2026-{day}T04:00:00.000+0000", "problems": problems, "subs": subs, "scores": scores, **more}


def site():
    a, b, c = [("A", "求和", "模拟"), ("B", "送信", "最短路")], [("A", "排队", "排序"), ("B", "公交", "最短路")], [("A", "月赛题", "贪心")]
    return {x["id"]: x for x in (
        contest(1, "周赛一", "12-05", 1, a, {"me": [[60, 100], [20]], "b": [[100], [100]], "c": [[0], []]}),
        contest(2, "周赛二", "12-12", 1, b, {"me": [[100], [30]], "b": [[100], [50]], "c": [[40], [10]]}),
        contest(3, "月赛", "12-31", 0, c, {"me": [[50]], "b": [[100]]}),
        contest(4, "没参加的", "12-20", 1, a, {"b": [[100], [100]]}))}


class Fake(BaseHTTPRequestHandler):
    contests, seen, hidden, roles, group = {}, [], False, [], 0

    def log_message(self, *args):
        pass

    def answer(self, data=None, status=200, msg="success", token=False):
        body = json.dumps({"status": status, "msg": msg, "data": data}).encode()
        self.send_response(200)
        if token:
            self.send_header("Authorization", "secret-token")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.route(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def do_GET(self):
        self.route({k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()})

    def route(self, q):
        path = urlsplit(self.path).path.rsplit("/", 1)[1]
        Fake.seen.append((path, q))
        if path == "login":
            if q["password"] != "right-pass":
                return self.answer(status=400, msg="用户名或密码错误！")
            who = q["username"].split("_")[1]
            return self.answer({"uid": f"uid-{who}", "username": q["username"], "roleList": Fake.roles}, token=True)
        if self.headers["Authorization"] != "secret-token":
            return self.answer(status=401, msg="请先登录")
        keep = ("id", "title", "type", "oiRankScoreType", "author", "status", "gid", "startTime", "endTime")
        if path == "get-contest-list":
            found = [c for c in Fake.contests.values() if q.get("keyword", "") in c["title"]]
            return self.answer({"total": len(found), "records": [{k: c[k] for k in keep} for c in found]})
        if path == "get-group-auth":
            return self.answer(Fake.group)
        if path == "get-problem-detail":
            tag = {f"P{c['id']}{p[0]}": p[2] for c in Fake.contests.values() for p in c["problems"]}.get(q["problemId"])
            return self.answer({"problem": {}, "tags": [{"name": tag}]}) if tag else self.answer(status=403, msg="不公开")
        c = next((c for c in Fake.contests.values() if c["id"] == int(q.get("cid") or q.get("contestID") or 0)), None)
        if path == "contest-submissions":
            found = [s for s in c["subs"] if q["onlyMine"] != "true" or s["uid"] == "uid-me"]
            return self.answer({"total": len(found), "records": found[:int(q["limit"])]})
        if path == "get-contest-rank":
            return self.answer({"total": len(c["scores"]), "records": [
                {"uid": f"uid-{w}", "username": f"user_{w}", "realname": {"me": "甲同学", "b": "乙同学", "c": "丙同学"}[w],
                 "submissionInfo": {p[0]: t[-1] for p, t in zip(c["problems"], row) if t}} for w, row in c["scores"].items()]})
        if path == "get-contest-info":
            return self.answer({k: c[k] for k in keep})
        if path == "get-contest-problem":
            return self.answer([{"displayId": p[0], "displayTitle": p[1]} for p in c["problems"]])
        if path == "get-contest-problem-details":
            p = next(p for p in c["problems"] if p[0] == q["displayId"])
            return self.answer({"tags": [{"name": p[2]}] if c["status"] != 1 else [], "problem": {"problemId": f"P{c['id']}{p[0]}", "title": p[1], "description": "输出 n", "timeLimit": 1000, "memoryLimit": 256}})
        if path == "get-submission-detail":
            return self.answer({"submission": {"code": HIDDEN.replace("enabled ", "enabled \n") + " outside the contest" if Fake.hidden else CODE}})
        self.answer(status=404, msg="no such api")


class Base(unittest.TestCase):
    def setUp(self):
        Fake.contests, Fake.seen, Fake.hidden, Fake.roles, Fake.group = site(), [], False, [], 0
        for name, value in (("RETRY", (0, 0)), ("INTERVAL", 0)):
            self.addCleanup(setattr, hoj_client, name, getattr(hoj_client, name))
            setattr(hoj_client, name, value)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        tmp = tempfile.TemporaryDirectory()
        self.root = Path(tmp.name)
        self.addCleanup(tmp.cleanup)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def mode(self, mode="me"):
        me = personal.Me(self.root)
        me.choose(mode)
        me.save()

    def client(self, name="user_me"):
        client = HojClient(self.base)
        client.login(name, "right-pass")
        return client

    def sync(self, *ids, client=None):
        client = client or self.client()
        for cid in ids:
            found = connect.sync(client, cid, connect.place(self.root, self.base, cid), lambda d: "page", lambda t: None, self.root)
        return found

    def folder(self, cid):
        return connect.place(self.root, self.base, cid)


class Take(Base):
    def test_only_mine(self):
        self.mode()
        self.sync(1, 2)
        self.assertEqual({q["onlyMine"] for p, q in Fake.seen if p == "contest-submissions"}, {"true"})
        for f in self.root.rglob("*"):
            if f.is_file():
                text = f.read_text("utf-8")
                for word in (*OTHERS, "right-pass", "secret-token"):
                    self.assertNotIn(word, text, f)
        data = classroom.load(self.root)
        self.assertEqual(data["people"], ["S1"])
        first = data["contests"][0]
        self.assertEqual(first["overall"], {"count": 3, "rank": 2, "average": {"A": 2 / 3, "B": 1.2 / 3}})
        # 赛后比赛里没有标签，到公开题库里找
        self.assertEqual([p["topics"] for p in first["problems"]], [["模拟"], ["最短路"]])

    def test_same_numbers_as_teacher(self):
        """全体平均、名次和弱点，与教师取全部数据算出来的一样。"""
        self.mode()
        self.sync(1, 2)
        mine = classroom.load(self.root)["contests"]
        with tempfile.TemporaryDirectory() as other:
            for cid in (1, 2):
                connect.sync(self.client(), cid, connect.place(other, self.base, cid), lambda d: "page", lambda t: None, Path(other))
            full = classroom.load(Path(other))["contests"]
        for a, b in zip(stats.track(mine, "S1")["contests"], stats.track(full, "S1")["contests"]):
            for k in a:
                self.assertAlmostEqual(a[k], b[k]) if isinstance(a[k], float) else self.assertEqual(a[k], b[k])
        for a, b in zip(stats.weak(mine, "S1"), stats.weak(full, "S1")):
            self.assertEqual((a["topic"], a["rate"], a["shared"]), (b["topic"], b["rate"], b["shared"]))
            self.assertAlmostEqual(a["everyone"], b["everyone"])
        self.assertEqual([w["topic"] for w in stats.weak(mine, "S1")], ["最短路"])

    def test_locked_until_end(self):
        self.mode()
        self.sync(3)
        folder = self.folder(3)
        self.assertFalse((folder / "code").exists() or (folder / "problems").exists())
        self.assertFalse({"get-submission-detail", "get-contest-problem-details", "get-problem-detail"} & {p for p, _ in Fake.seen})
        c = classroom.load(self.root)["contests"][0]
        self.assertEqual((c["locked"], c["problems"][0]["ok"]), (True, False))
        # 手动放进代码也不讲评、不备题
        (folder / "code").mkdir()
        (folder / "code/S1-A-1.cpp").write_text(CODE, "utf-8")
        for f in (lambda: review.review(folder, "S1-A-1.cpp"), lambda: review.prepare(folder, "A")):
            with self.assertRaisesRegex(review.ReviewError, "比赛未结束"):
                f()
        self.assertIsNone(Web(self.root).studio(folder.name))
        # 结束后再取一次就解开
        Fake.contests[3]["status"] = 1
        self.sync(3)
        self.assertFalse(review.locked(folder))
        self.assertEqual(classroom.load(self.root)["contests"][0]["problems"][0]["topics"], ["贪心"])

    def test_lock_follows_account(self):
        """锁不锁看账号能不能管理比赛，不看选的用法。"""
        self.assertTrue(self.sync(3)["trace"]["locked"])
        Fake.contests[3]["gid"], Fake.group = 9, 5
        self.assertFalse(self.sync(3)["trace"]["locked"])
        Fake.contests[3]["gid"], Fake.group = 9, 3
        self.assertTrue(self.sync(3)["trace"]["locked"])
        Fake.roles = ["root"]
        self.assertFalse(self.sync(3)["trace"]["locked"])
        Fake.roles, Fake.contests[3]["author"] = [], "user_me"
        self.assertFalse(self.sync(3)["trace"]["locked"])

    def test_refused(self):
        self.mode()
        with self.assertRaisesRegex(hoj_client.HojError, "没有提交记录"):
            self.sync(4)
        self.assertFalse(self.folder(4).exists())
        Fake.hidden = True      # 站点关掉看代码，返回的英文不能当成代码
        self.assertEqual(self.sync(1)["denied"], 3)
        self.assertFalse((self.folder(1) / "code").exists())
        me = personal.Me(self.root)
        with self.assertRaisesRegex(hoj_client.HojError, "更换账号前"):
            me.use(self.base, "uid-b", "user_b")
        with self.assertRaisesRegex(classroom.ClassroomError, "已有比赛"):
            me.choose("teacher")

    def test_acm(self):
        from algotrace.hoj import overall
        data = {"problems": [{"displayId": "A"}, {"displayId": "B"}], "rank": [
            {"uid": "x", "submissionInfo": {"A": {"isAC": True}, "B": {"errorNum": 2}}}, {"uid": "y", "submissionInfo": {"A": {"isAC": True}, "B": {"isAC": True}}}]}
        self.assertEqual(overall(data, "x"), {"count": 2, "rank": 2, "average": {"A": 1, "B": .5}})

    def test_site(self):
        for text in ("https://oj.example.com", "https://oj.example.com/home", "https://oj.example.com/contest/7/rank", "https://oj.example.com/contest?page=2"):
            self.assertEqual(parse_site(text), "https://oj.example.com", text)
        self.assertEqual(parse_site("https://example.com/oj/problem/P1"), "https://example.com/oj")
        with self.assertRaises(hoj_client.HojError):
            parse_site("oj.example.com")


class Pages(Base):
    def setUp(self):
        super().setUp()
        self.web = Web(self.root, lambda: "2027-01-01")
        server = self.web.server()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def call(self, path, body=None, status=200):
        c = HTTPConnection("127.0.0.1", self.port)
        c.request("POST" if body is not None else "GET", path, json.dumps(body) if body is not None else None, {"X-Token": self.web.token})
        r = c.getresponse()
        text = r.read().decode()
        c.close()
        self.assertEqual(r.status, status, text)
        return json.loads(text)

    def test_all(self):
        self.assertIsNone(self.call("/api/roster")["me"]["mode"])
        self.call("/api/me/home", status=400)
        self.call("/api/me/mode", {"mode": "me"})
        wrong = self.call("/api/me/login", {"url": self.base, "username": "user_me", "password": "secret-wrong"}, 400)
        self.assertNotIn("secret-wrong", wrong["error"])
        self.assertEqual(self.call("/api/me/login", {"url": "http://oj.example.com", "username": "a", "password": "b"}), {"plain": True})
        self.call("/api/me/login", {"url": self.base + "/home", "username": "user_me", "password": "right-pass"})
        found = {c["id"]: c for c in self.call(f"/api/me/contests?base={self.base}")["contests"]}
        self.assertEqual({k: c["joined"] for k, c in found.items()}, {1: True, 2: True, 3: True, 4: False})
        self.call("/api/me/fetch", {"base": self.base, "ids": [1, 2, 3], "urls": self.base + "/contest/4"})
        while self.call("/api/me/job")["running"]:
            time.sleep(.05)
        job = self.call("/api/me/job")
        self.assertEqual((job["done"], len(job["errors"])), (4, 1), job)
        self.assertIn("比赛 4", job["errors"][0])

        home = self.call("/api/me/home")
        self.assertEqual([x["title"] for x in home["running"]], ["月赛"])
        plan = home["plan"]
        self.assertEqual((plan["title"], plan["no"], [x["label"] for x in plan["look"]]), ("周赛二", 2, ["B"]))
        self.assertEqual([x["topic"] for x in plan["train"]], ["最短路"])
        self.call("/api/me/done", {"contest": plan["id"], "what": "B", "on": True})
        self.assertTrue(self.call("/api/me/home")["plan"]["look"][0]["done"])

        one = self.call("/api/me/contest?id=" + self.folder(1).name)
        self.assertEqual([s["score"] for s in one["problems"][0]["list"]], [60, 100])
        live = self.folder(3).name
        self.assertTrue(self.call("/api/contest?id=" + live)["locked"])
        self.call("/api/contest/topics", {"contest": live, "label": "A", "topics": ["贪心"]}, 400)
        # 没结束的不计入成绩跟踪和弱点
        self.assertEqual(len(self.call("/api/student?id=S1")["contests"]), 2)
        topics = {t["topic"]: t for t in self.call("/api/me/topics")["topics"]}
        self.assertNotIn("贪心", topics)
        self.assertTrue(topics["最短路"]["weak"])

        # 目标赛事记在自己名下
        eid = self.call("/api/event/save", {"fields": {"name": "校赛"}})["id"]
        self.call("/api/goals", {"events": [eid]})
        self.assertEqual([g["name"] for g in self.call("/api/goals")["goals"]], ["校赛"])
        self.assertEqual(self.call("/api/events")["events"][0]["groups"], ["我"])
        self.call("/api/event?id=" + eid)

        self.call("/api/me/clear", {}, 400)
        (self.root / "别的.txt").write_text("留着", "utf-8")
        self.call("/api/me/clear", {"sure": True})
        self.assertEqual([p.name for p in self.root.iterdir() if p.is_file() or any(p.iterdir())], ["别的.txt"])
        self.assertIsNone(self.call("/api/roster")["me"]["mode"])


if __name__ == "__main__":
    unittest.main()
