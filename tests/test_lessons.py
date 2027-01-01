import unittest

from algotrace import classroom, lessons
from algotrace.classroom import ClassroomError
from algotrace.events import Events
from algotrace.lessons import Lessons
from algotrace.roster import Roster
from tests.test_events import made
from tests.test_roster import Server, at
from tests.test_track import Base, contest


class Course(Base):
    def setUp(self):
        super().setUp()
        self.l = Lessons(self.root)
        self.l.add("g1", "dijkstra\n2026-12-20 栈\n队列", "2026-12-01", 7)
        self.rows = self.l.of("g1")
        self.data = [made("c0", {"S1": [.2, 1], "S2": [1, 0]}, [("最短路", 5), ("栈", 2)]),
                     made("c1", {"S1": [.8, .5], "S2": [.4, None]}, [("最短路", 5), ("模拟", 2)])]
        self.data[0]["begin"], self.data[1]["begin"] = at("2026-11-20"), at("2026-12-01")

    def test_add_and_change(self):
        self.assertEqual([(x["topic"], x["day"]) for x in self.rows], [("最短路", "2026-12-01"), ("栈", "2026-12-20"), ("队列", "2026-12-27")])
        for text, first in (("栈\n瞎写", "2026-12-01"), ("", "2026-12-01"), ("栈", "12/1"), ("2026-13-01 栈", "2026-12-01"), ("栈\n" * 201, "2026-12-01")):
            with self.assertRaises(ClassroomError):
                self.l.add("g1", text, first)
        self.assertEqual(len(self.rows), 3)        # 有一行不对就都不加
        self.l.change("g1", "l1", {"examples": ["a", "a"], "prepared": 1})
        self.l.change("g1", "l1", {"topic": "最短路", "day": "2026-12-30"})
        self.assertEqual((self.rows[-1]["id"], self.rows[-1]["examples"]), ("l1", ["a"]))
        self.l.change("g1", "l1", {"topic": "模拟"})
        self.assertIsNone(self.rows[-1]["examples"])
        for bad in ({"topic": "x"}, {"day": ""}, {"class": "c0"}, {"examples": [1]}):
            with self.assertRaises(ClassroomError):
                self.l.change("g1", "l1", bad)
        self.l.remove("g1", "l1")
        self.l.save()
        again = Lessons(self.root)
        again.add("g1", "图", "2027-01-01")
        self.assertEqual([x["id"] for x in again.of("g1")], ["l2", "l3", "l4"])

    def test_now_and_stage(self):
        self.assertEqual([lessons.now(self.rows, d) for d in ("2026-11-01", "2026-12-01", "2026-12-25", "2027-02-01")], [0, 0, 1, 2])
        self.assertIsNone(lessons.now([], "2026-12-01"))
        for i, k in enumerate(lessons.MARKS):
            self.assertEqual(lessons.stage(self.rows[0]), i)
            self.rows[0][k] = True
        self.assertEqual((lessons.stage(self.rows[0]), lessons.now(self.rows, "2026-12-05")), (4, 1))
        self.rows[0]["home"] = ["c1"]
        self.assertEqual(lessons.stage(self.rows[0]), 5)
        self.assertEqual([x["id"] for x in lessons.over(self.rows, "2026-12-05")], ["l1"])

    def test_master(self):
        x = self.rows[0]
        self.assertEqual((lessons.rates(x, self.data, "S1", False), lessons.rates(x, self.data, "S1")), ([.2], [.8]))
        # 关联的练习，里面的题都算，不管什么知识点、什么时候
        x["class"] = ["c1"]
        self.assertEqual(lessons.rates(x, self.data, "S1"), [.8, .5])
        self.assertEqual(lessons.missed(x, self.data, ["S1", "S2", "S9"]), ["S2"])
        self.assertEqual([r["id"] for r in lessons.practice(x, self.data, ["S1", "S2", "S9"])["students"]], ["S2", "S1"])
        self.assertEqual(lessons.practice(x, self.data, ["S2"])["students"][0]["rate"], .2)
        self.assertEqual((lessons.streak(self.rows, self.data, "S2"), lessons.streak(self.rows, self.data, "S1")), (1, 0))

    def test_choices(self):
        e = Events(self.root)
        e.paste(e.put({"name": "a"})["id"], "papers", "2025 A 甲 最短路 3\n2025 B 乙 最短路 7\n2025 C 丙 最短路 8")
        self.data[0]["reviews"] = {("S1", "A"): {"cause": "思路不对", "summary": "x"}, ("S9", "A"): {"cause": "", "summary": "y"}}
        x = self.rows[0]
        found = lessons.choices(x, self.data, e, ["S1", "S2"])
        self.assertEqual([(p["title"], p["chosen"]) for p in found], [("A 甲", True), ("A A", True), ("A A", True), ("B 乙", False), ("C 丙", False)])
        self.assertEqual((found[1]["notes"], found[1]["rate"]), ([{"student": "S1", "cause": "思路不对", "summary": "x"}], .6))
        x["examples"], x["class"] = [found[3]["id"]], ["c1"]
        self.assertEqual([p["title"] for p in lessons.choices(x, self.data, e, ["S1"]) if p["chosen"]], ["B 乙"])

    def test_makeup(self):
        r = Roster(self.root)
        g = r.add_group("班", "teach")["id"]
        self.l.groups[g] = self.rows
        r.move(["S1"], "2026-11-01", g)
        r.move(["S2"], "2026-12-25", g)
        lack = lambda who: [(x["topic"], x["rate"]) for x in lessons.lacking(self.l, r, g, self.data, who, "2026-12-28")]
        self.assertEqual(lack("S2"), [])        # 默认不用
        self.l.set_makeup(True, 60, False)
        self.assertEqual((lack("S2"), lack("S1")), ([("最短路", .4), ("栈", None)], []))
        self.l.set_makeup(True, "60", True)        # 上课以前的成绩也算：(1 + 0.4) / 2
        self.assertEqual(lack("S2"), [("栈", 0)])
        for bad in (0, "", 101):
            with self.assertRaises(ClassroomError):
                self.l.set_makeup(True, bad, True)


class Pages(Server):
    def test_flow(self):
        contest(self.root, "oj-2", at("2026-12-10"), {"S1": [0, 50, None], "S2": [100, 100, 100]},
                {"S1": ("a", "a", "甲"), "S2": ("b", "b", "乙")}, {"A": ["模拟"]})
        classroom.register(self.root)
        r = Roster(self.root)
        g, other = r.add_group("基础课", "teach")["id"], r.add_group("日常", "day")["id"]
        r.move(["S1"], "2026-12-01", g)
        r.save()
        post = lambda path, **v: self.call("POST", path, {"group": g, **v})
        get = lambda path: self.call("GET", f"{path}{'&' if '?' in path else '?'}group={g}")[1]
        self.assertEqual(get("/api/lessons")["lessons"], [])
        self.assertEqual(post("/api/lesson/add", text="模拟\n栈", first="2026-12-10", every="21")[1], {"count": 2})
        d = get("/api/lessons")
        self.assertEqual((d["now"], d["lessons"][0]["ok"], d["lessons"][0]["known"], d["students"][0]["streak"]), (1, 0, 1, 1))
        self.assertEqual(post("/api/lesson/save", id="l1", fields={"class": ["oj-2"], "taught": True})[0], 200)
        d = get("/api/lesson?id=l1")
        self.assertEqual((d["practice"]["students"][0]["cells"], d["students"][0]["after"], d["next"]["topic"]), ([0, .5, None], .5 / 3, "栈"))
        self.assertEqual(get("/api/lesson?id=l2")["previous"]["missed"], ["S1"])
        self.assertEqual(self.call("GET", "/api/today")[1]["lessons"][g]["now"], 1)
        # 补课规则打开后，调整班级时说明要补什么
        plan = lambda: len(self.call("POST", "/api/roster/plan", {"students": ["S2"], "to": g, "day": "2027-01-01"})[1]["lines"])
        self.assertEqual(plan(), 1)
        self.assertEqual(self.call("POST", "/api/settings", {"on": True, "line": 60, "other": True})[0], 200)
        self.assertTrue(self.call("GET", "/api/settings")[1]["makeup"]["on"])
        self.assertEqual(plan(), 2)        # 第二节课昨天刚上过，第一节他已经会了，所以只补第二节
        for path, bad in (("save", {"id": "l1", "fields": {"class": ["none"]}}), ("save", {"id": "l9", "fields": {}}), ("save", {"id": "l1"}), ("add", {"text": "x"}),
                          ("add", {"group": other, "text": "栈"}), ("remove", {"id": "l9"})):
            self.assertEqual(post("/api/lesson/" + path, **bad)[0], 400, bad)
        self.assertEqual(self.call("POST", "/api/settings", {"line": "x"})[0], 400)
        self.assertEqual(post("/api/lesson/remove", id="l1")[0], 200)


if __name__ == "__main__":
    unittest.main()
