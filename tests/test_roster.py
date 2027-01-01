import contextlib
import io
import json
import threading
import unittest
from datetime import datetime
from http.client import HTTPConnection
from unittest import mock

from algotrace import classroom, roster, stats, track
from algotrace.classroom import ClassroomError
from algotrace.roster import Roster
from algotrace.web import Web
from tests.test_track import Base, contest


def at(text):
    return int(datetime.fromisoformat(text + "T14:00").timestamp())


class Members(Base):
    def setUp(self):
        super().setUp()
        self.r = Roster(self.root)
        self.a, self.b = self.r.add_group("基础课", "teach")["id"], self.r.add_group("提高课", "teach")["id"]
        self.r.move(["S1", "S2", "S10"], "2026-10-01", self.a)

    def test_dates(self):
        r = self.r
        r.move(["S2"], "2026-11-22", self.b, self.a)
        self.assertEqual(r.at(self.a, "2026-11-21"), ["S1", "S2", "S10"])
        self.assertEqual(r.at("基础课", "2026-11-22"), ["S1", "S10"])
        self.assertEqual(r.at(self.b, "2026-11-22"), ["S2"])
        self.assertEqual(r.at(self.a, "2026-09-30"), [])
        # 同时在两个里
        r.move(["S1"], "2026-12-01", self.b)
        self.assertEqual([g["id"] for g in r.groups_of("S1", "2026-12-01")], [self.a, self.b])
        self.assertEqual([g["id"] for g in r.groups_of("S1", "2026-11-30")], [self.a])

    def test_plan(self):
        r = self.r
        p = r.plan(["S1", "S9"], "2026-12-01", self.b, self.a)
        self.assertEqual((p["go"], len(p["errors"])), (["S1"], 1))
        with self.assertRaises(ClassroomError):
            r.move(["S1", "S9"], "2026-12-01", self.b, self.a)
        self.assertEqual(r.at(self.b, "2026-12-01"), [])        # 一个不行就都不改
        self.assertIn("生效日期应晚于", r.plan(["S1"], "2026-10-01", None, self.a)["errors"][0])
        self.assertEqual(r.plan(["S1"], "2026-12-01", self.a)["skip"], ["S1"])
        for bad in ({"to": None}, {"to": self.a, "leave": self.a}, {"to": "没有"}):
            with self.assertRaises(ClassroomError):
                r.plan(["S1"], "2026-12-01", **bad)
        with self.assertRaises(ClassroomError):
            r.plan(["S1"], "12/1", self.b)
        # 已经在要去的班里，只离开原来的
        r.move(["S1"], "2026-11-01", self.b)
        r.move(["S1", "S2"], "2026-12-01", self.b, self.a)
        self.assertEqual(r.at(self.b, "2026-12-01"), ["S1", "S2"])
        self.assertEqual(len([m for m in r.members if m["student"] == "S1" and m["group"] == self.b]), 1)
        self.assertIn("继续留在", r.changes[-1]["text"])

    def test_return(self):
        r = self.r
        r.move(["S1"], "2026-11-01", None, self.a)
        self.assertIn("当天仍在", r.plan(["S1"], "2026-10-20", self.a)["errors"][0])
        r.move(["S1"], "2026-12-01", self.a)
        self.assertEqual([("S1" in r.at(self.a, d)) for d in ("2026-10-31", "2026-11-15", "2026-12-01")], [True, False, True])
        r.move(["S2"], "2027-02-01", self.b)
        self.assertIn("已安排加入", r.plan(["S2"], "2027-01-01", self.b)["errors"][0])

    def test_undo_and_save(self):
        r, before = self.r, None
        before = json.dumps(r.members)
        c = r.move(["S1", "S2"], "2026-12-01", self.b, self.a)
        r.save()
        r = Roster(self.root)
        with self.assertRaises(ClassroomError):
            r.undo("c0")
        r.undo(c["id"])
        self.assertEqual(json.dumps(r.members), before)
        used = {m["id"] for m in r.members} | {c["id"]}
        r.move(["S1"], "2026-12-01", self.b)
        self.assertNotIn(r.members[-1]["id"], used)
        r.undo()
        r.undo()
        with self.assertRaises(ClassroomError):
            r.undo()

    def test_groups(self):
        r = self.r
        for name, kind in (("基础课", "day"), ("", "day"), ("x" * 31, "day"), ("新", "other")):
            with self.assertRaises(ClassroomError):
                r.add_group(name, kind)
        r.rename_group(self.a, "基础课")
        with self.assertRaises(ClassroomError):
            r.rename_group(self.a, "提高课")
        with self.assertRaises(ClassroomError):
            r.remove_group(self.a)
        r.remove_group(self.b)
        self.assertNotEqual(r.add_group("提高课", "day")["id"], self.b)

    def test_merge(self):
        r = self.r
        r.move(["S2"], "2026-11-01", None, self.a)
        r.move(["S3"], "2026-10-15", self.a)
        r.move(["S3"], "2026-12-01", self.b)
        self.assertTrue(r.merge("S2", "S3"))
        self.assertEqual([(m["group"], m["from"], m["to"]) for m in reversed(r.history("S2"))],
                         [(self.a, "2026-10-01", None), (self.b, "2026-12-01", None)])
        self.assertFalse(r.merge("S2", "S77"))


class Numbers(Base):
    def test_only_members_of_the_day(self):
        names = {"S1": ("a", "a", "甲"), "S2": ("b", "b", "乙"), "S3": ("c", "c", "丙")}
        for i, day in enumerate(("2026-10-17", "2026-10-31", "2026-11-14", "2026-11-28")):
            contest(self.root, f"oj-{i}", at(day), {"S1": [100, 100, 100], "S2": [0, 0, 0], "S3": [40, 40, 40]}, names, {x: ["最短路"] for x in "ABC"})
        r = Roster(self.root)
        g = r.add_group("组", "prep")["id"]
        r.move(["S1", "S2"], "2026-10-01", g)
        r.move(["S3"], "2026-11-01", g, None)
        r.move(["S2"], "2026-11-01", None, g)
        r.save()
        data = classroom.load(self.root)["contests"]
        mine = r.limit(data, g)
        self.assertEqual([round(stats.rate(c), 2) for c in mine], [.5, .5, .7, .7])
        self.assertEqual([round(stats.rate(c), 2) for c in data], [.47] * 4)
        t = stats.track(mine, "S3")        # 加入以前的也显示，和当天的成员比
        self.assertEqual([(x["rank"], x["count"]) for x in t["contests"]], [(2, 3), (2, 3), (2, 2), (2, 2)])
        self.assertAlmostEqual(stats.by_topic(mine)[0]["rate"], .6)
        self.assertEqual(stats.weak(mine, "S2")[0]["everyone"], stats.by_topic(mine)[0]["rate"])
        # 比赛时班里还没有人：全体没有数字，学生和所有参加的人比
        late = r.add_group("新组", "day")["id"]
        r.move(["S2"], "2026-12-20", late)
        empty = r.limit(data, late)
        self.assertEqual((stats.rate(empty[0]), stats.by_topic(empty), stats.weak(empty)), (None, [], []))
        self.assertEqual(stats.track(empty, "S2")["contests"][0]["count"], 3)
        self.assertEqual(round(stats.weak(empty, "S2")[0]["everyone"], 2), .47)

    def test_commands(self):
        contest(self.root, "oj-1", at("2026-10-17"), {"S1": [100, 0, 0], "S2": [0, 0, 0]}, {"S1": ("a", "a", "甲"), "S2": ("b", "b", "乙")})

        def run(main, *args, answer="y"):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), mock.patch("builtins.input", return_value=answer):
                main(list(args))
            return out.getvalue()
        root = ["--root", str(self.root)]
        run(roster.main, *root, "new", "基础课", "--kind", "teach")
        self.assertIn("未作调整", run(roster.main, *root, "move", "S1", "--to", "基础课", "--day", "2026-10-01", answer="n"))
        self.assertEqual(Roster(self.root).members, [])
        run(roster.main, *root, "move", "S1", "--to", "基础课", "--day", "2026-10-01")
        text = run(roster.main, *root, "list")
        self.assertIn("基础课（授课）：1 人\n  S1", text)
        self.assertNotIn("甲", text)
        self.assertIn("甲", run(roster.main, *root, "list", "--names"))
        text = run(track.main, str(self.root), "--group", "基础课")
        self.assertIn("1 场比赛，1 名学生", text)
        with self.assertRaises(SystemExit):
            run(roster.main, *root, "move", "S99", "--to", "基础课")
        run(roster.main, *root, "undo")
        self.assertEqual(Roster(self.root).members, [])


class Server(Base):
    """打开网页服务，给各个接口的测试用。"""

    def setUp(self):
        super().setUp()
        contest(self.root, "oj-1", 1, {"S1": [100, 0, 0], "S2": [0, 0, 0]}, {"S1": ("a", "a", "甲"), "S2": ("b", "b", "乙")})
        self.web = Web(self.root, lambda: "2027-01-01")
        server = self.web.server()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def call(self, method, path, body=None, **headers):
        c = HTTPConnection("127.0.0.1", self.port)
        c.request(method, path, None if body is None else json.dumps(body), {"X-Token": self.web.token, **headers})
        r = c.getresponse()
        text = r.read().decode()
        c.close()
        return r.status, json.loads(text) if r.headers["Content-Type"].startswith("application/json") else text


class Service(Server):
    def test_guard(self):
        self.assertEqual(self.call("GET", "/api/roster", **{"X-Token": ""})[0], 403)
        self.assertEqual(self.call("GET", "/api/roster", Host="evil.example")[0], 403)
        self.assertEqual(self.call("GET", "/api/none")[0], 404)
        self.assertEqual(self.call("POST", "/api/roster/plan", [1])[0], 400)
        with self.assertRaises(ValueError):
            self.web.route("GET", "/api/roster")(None)
        self.assertEqual(self.call("POST", "/api/roster/plan", {}, **{"Content-Length": "x"})[0], 413)

    def test_errors_and_waiting(self):
        # 没料到的错误也要回答；要等别的程序的接口不拖住其他页面
        begun, end = threading.Event(), threading.Event()
        self.addCleanup(end.set)
        self.web.route("GET", "/api/broken")(lambda q: 1 / 0)
        self.web.route("GET", "/api/slow", lock=False)(lambda q: begun.set() or end.wait(10))
        with contextlib.redirect_stderr(io.StringIO()):
            status, value = self.call("GET", "/api/broken")
        self.assertEqual((status, "ZeroDivisionError" in value["error"]), (500, True))
        t = threading.Thread(target=self.call, args=("GET", "/api/slow"))
        t.start()
        self.assertTrue(begun.wait(5))
        self.assertEqual(self.call("GET", "/api/roster")[0], 200)
        end.set()
        t.join()
        (self.root / "roster.json").write_text("{", "utf-8")
        self.assertIn("已损坏", self.call("GET", "/api/roster")[1]["error"])

    def test_flow(self):
        g = self.call("POST", "/api/roster/group", {"name": "基础课", "kind": "teach"})[1]["group"]["id"]
        want = {"students": ["S1", "S2"], "to": g}
        self.assertIn("加入「基础课」", self.call("POST", "/api/roster/plan", want)[1]["lines"][0])
        change = self.call("POST", "/api/roster/move", want)[1]["change"]
        data = self.call("GET", "/api/roster")[1]
        self.assertEqual((data["groups"][0]["students"], data["names"], data["undo"]["id"]), (["S1", "S2"], {}, change["id"]))
        self.assertEqual(self.call("GET", "/api/roster?names=1")[1]["names"]["S1"], "甲")
        for bad in ({"students": ["S9"], "to": g}, {"students": "S1", "to": g}, {"students": ["S1"], "to": "x"},
                    {"students": ["S1"], "to": g, "day": "x"}):
            status, text = self.call("POST", "/api/roster/move", bad)
            self.assertEqual(status, 400, bad)
            self.assertTrue(text["error"])
        self.assertEqual(self.call("POST", "/api/roster/undo", {"change": change["id"]})[0], 200)
        self.assertEqual(self.call("POST", "/api/roster/group", {"id": g, "remove": True})[0], 200)


if __name__ == "__main__":
    unittest.main()
