import json
import shutil
import subprocess
import threading
import unittest
import urllib.request

from algotrace import __version__, events, web
from algotrace.classroom import ClassroomError, Topics
from algotrace.events import Events, compare, estimate, paper_cells, training
from algotrace.local import PAGES
from algotrace.roster import Roster
from tests.test_roster import Server, at
from tests.test_track import Base, contest


def made(name, rows, problems):
    """rows：学生 -> 每题得分率；problems：(知识点, 难度)"""
    labels = "ABCDEF"[:len(problems)]
    return {"id": name, "title": name, "begin": 1, "reviews": {}, "scores": {k: dict(zip(labels, v)) for k, v in rows.items()},
            "problems": [{"label": x, "title": x, "topics": [t], "difficulty": d, "ok": True} for x, (t, d) in zip(labels, problems)]}


class Store(Base):
    def setUp(self):
        super().setUp()
        self.e = Events(self.root)

    def test_only_name_is_needed(self):
        a = self.e.put({"name": " 校赛 "})
        self.assertEqual((a["name"], a["scoring"], a["problems"], a["papers"]), ("校赛", "points", None, []))
        self.assertEqual((compare(a, []), training(a, []), bool(estimate(a, [])["missing"])), ([], [], True))
        for bad in ({"name": ""}, {"name": "校赛"}, {"name": "x", "scoring": "?"}, {"name": "x", "date": "5/1"}, {"name": "x", "problems": 1.5},
                    {"name": "x", "full": "nan"}, {"name": "x", "hours": "x"}, {"name": "x" * 31}):
            with self.assertRaises(ClassroomError, msg=bad):
                self.e.put(bad)
        self.assertEqual(len(self.e.list), 1)

    def test_copy_edit_archive_remove(self):
        a = self.e.put({"name": "市赛", "category": "省市"})
        self.e.paste(a["id"], "papers", "2025 A 甲 模拟 2")
        b = self.e.put({"name": "市赛二"}, copy=a["id"])
        self.e.drop(b["id"], "papers", 0)
        self.assertEqual((b["category"], len(a["papers"]), len(b["papers"])), ("省市", 1, 0))        # 改副本不影响原来的
        with self.assertRaises(ClassroomError):
            self.e.put({"name": "市赛"}, b["id"])
        self.assertEqual(b["name"], "市赛二")
        self.e.archive(b["id"])
        self.e.choose("g1", [b["id"]])
        with self.assertRaises(ClassroomError):
            self.e.remove(b["id"])
        self.e.choose("g1", [])
        self.e.remove(b["id"])
        self.e.save()
        again = Events(self.root)
        self.assertEqual([x["name"] for x in again.list], ["市赛"])
        self.assertNotEqual(again.put({"name": "新的"})["id"], b["id"])        # 删掉的编号不再用

    def test_paste(self):
        a = self.e.put({"name": "a"})["id"]
        r = self.e.paste(a, "papers", "2025 A Hello World 区间 DP 3 40%\n\n2025\tB\t题 二\tdijkstra、模拟\t5\n2025 C 丙 瞎写 3\n2025 D 丁 模拟 11\n2025 E")
        self.assertEqual((r["added"], r["updated"], len(r["bad"])), (2, 0, 3))
        p = self.e.get(a)["papers"]
        self.assertEqual((p[0]["title"], p[0]["topics"], p[0]["difficulty"], p[0]["passed"]), ("Hello World", ["区间 DP"], 3, 40))
        self.assertEqual((p[1]["title"], p[1]["topics"]), ("题 二", ["最短路", "模拟"]))
        r = self.e.paste(a, "papers", "2025,A,新题名,模拟,4")
        self.assertEqual((r["added"], r["updated"], p[0]["title"], p[0]["passed"]), (0, 1, "新题名", None))
        self.assertEqual(self.e.paste(a, "outline", "区间 DP 3\n队列 2\n队列 4\n队列\n模拟、队列 3")["added"], 2)
        self.assertEqual(self.e.get(a)["outline"][1]["difficulty"], 4)
        r = self.e.paste(a, "lines", "2025 本省 一等 260\n2025 本省 一等 x\n2025 一等 260")
        self.assertEqual((r["added"], len(r["bad"])), (1, 2))
        for kind in ("none", "name"):
            with self.assertRaises(ClassroomError):
                self.e.paste(a, kind, "x")
        for index in (-1, 9, "0", None):
            with self.assertRaises(ClassroomError):
                self.e.drop(a, "papers", index)
        self.assertEqual(paper_cells("2025 A 题名 模拟"), ["2025", "A", "题名", "模拟"])

    def test_goals(self):
        a, b = (self.e.put({"name": x})["id"] for x in "ab")
        self.e.choose("g1", [a, b, a])
        self.assertEqual((self.e.chosen("g1", "S1"), self.e.own("g1", "S1")), ([a, b], False))
        self.e.choose("g1", [b], "S1")
        self.assertEqual((self.e.chosen("g1", "S1"), self.e.chosen("g1", "S2"), self.e.chosen("g2", "S1")), ([b], [a, b], []))
        self.e.paste(b, "lines", "2024 省 一等 200\n2025 省 一等 220\n2025 省 二等 100")
        self.assertEqual(events.levels(self.e.get(b)), {"一等": 210, "二等": 100})
        self.assertEqual(self.e.wanted("g1", "S1", b), "一等")
        self.e.want("g1", "S1", b, "二等")
        self.assertEqual((self.e.wanted("g1", "S1", b), self.e.wanted("g1", "S2", b), self.e.wanted("g1", "S1", a)), ("二等", "一等", None))
        with self.assertRaises(ClassroomError):
            self.e.want("g1", "S1", b, "特等")
        # 两个编号是同一个人
        self.e.choose("g1", [a], "S2")
        self.e.choose("g2", [a], "S1")
        self.assertTrue(self.e.merge("S2", "S1"))
        self.assertEqual((self.e.chosen("g1", "S2"), self.e.chosen("g2", "S2"), self.e.wanted("g1", "S2", b)), ([a], [a], "二等"))
        self.assertFalse(any(k.endswith("/S1") for k in self.e.goals))
        self.e.choose("g1", [], "S2")
        self.assertEqual(self.e.chosen("g1", "S2"), [a, b])


class Compare(Base):
    def setUp(self):
        super().setUp()
        self.e = Events(self.root)
        self.id = self.e.put({"name": "a", "full": 100})["id"]
        self.e.paste(self.id, "papers", "2025 A 甲 模拟 2\n2025 B 乙 最短路 5\n2024 A 丙 模拟 3\n2024 B 丁 栈 4")
        self.e.paste(self.id, "outline", "模拟 2\n最短路 5\n栈 4\n队列 3")
        self.data = [made(f"c{i}", {"S1": [1, .5, .9], "S2": [.5, 0, .9]}, [("模拟", 3), ("最短路", 5), ("栈", 1)]) for i in range(4)]

    def test_states(self):
        r = {x["topic"]: x for x in compare(self.e.get(self.id), self.data, "S1")}
        self.assertEqual({k: v["state"] for k, v in r.items()}, {"模拟": "ok", "最短路": "gap", "栈": "low", "队列": "no"})
        self.assertEqual((r["模拟"]["level"], r["模拟"]["past"], r["模拟"]["steady"], r["栈"]["steady"], r["队列"]["past"]), (2, 2, 3, 1, 0))
        # 按过题数算的赛事，没有满分就不算过
        self.e.put({"scoring": "solved"}, self.id)
        r = {x["topic"]: x for x in compare(self.e.get(self.id), self.data, "S1")}
        self.assertEqual((r["最短路"]["rate"], r["模拟"]["rate"]), (0, 1))
        # 没有填难度的题也算
        for c in self.data:
            c["problems"][2]["difficulty"] = None
        self.assertEqual({x["topic"]: x["state"] for x in compare(self.e.get(self.id), self.data, "S1")}["栈"], "gap")

    def test_estimate(self):
        e = self.e.get(self.id)
        self.assertEqual(len(estimate(e, self.data, "S1")["missing"]), 1)        # 缺分数线
        self.e.paste(self.id, "lines", "2025 省 一等 150\n2024 省 一等 130")
        a, b = (estimate(e, self.data, x) for x in ("S1", "S2"))
        self.assertEqual((a["missing"], a["max"], a["bars"]), ([], 200, {"一等": 140}))
        self.assertGreater(a["value"], b["value"])
        self.assertTrue(0 <= a["low"] < a["value"] < a["high"] <= 200)
        self.assertAlmostEqual(next(y["value"] for y in a["years"] if y["year"] == "2025"), 150)
        self.assertIn("至少参加 4 场比赛", estimate(e, self.data[:3], "S1")["missing"])

    def test_training(self):
        e = self.e.get(self.id)
        r = training(e, self.data, "S1")
        self.assertEqual([x["topic"] for x in r], ["最短路", "栈"])        # 达到的和往届没考过的不列
        self.assertEqual((r[0]["lost"], r[1]["from"], r[1]["to"]), (25, 2, 4))
        bare = self.e.put({"name": "没有往届"})
        self.assertEqual([(x["topic"], x["lost"]) for x in training(bare, self.data, "S2")], [("最短路", None)])


class Pages(Server):
    def setUp(self):
        super().setUp()
        for i in range(4):
            contest(self.root, f"oj-{i + 2}", at(f"2026-12-{i + 10}"), {"S1": [100, 50, None], "S2": [0, 0, 30]},
                    {"S1": ("a", "a", "甲"), "S2": ("b", "b", "乙")}, {"A": ["模拟"], "B": ["最短路"]})
        self.call("GET", "/api/roster")
        r = Roster(self.root)
        self.g = r.add_group("备赛组", "prep")["id"]
        r.move(["S1"], "2026-12-11", self.g)
        r.save()

    def get(self, path):
        status, value = self.call("GET", path)
        self.assertEqual(status, 200, value)
        return value

    def post(self, path, **body):
        status, value = self.call("POST", path, body)
        self.assertEqual(status, 200, value)
        return value

    def test_files(self):
        page = self.call("GET", "/", **{"X-Token": ""})[1]
        self.assertIn(self.web.token, page)
        self.assertNotIn(self.web.token, self.call("GET", "/app.js")[1])
        self.assertNotIn("algotrace-embed", page)
        for path in ("/../web.py", "/app.html", "/pages/app.js"):
            self.assertEqual(self.call("GET", path)[0], 404, path)

    @unittest.skipUnless(shutil.which("node"), "没有 node")
    def test_script_parses(self):
        for name in ("app.js", "panel.js", "report.js"):
            subprocess.run(["node", "--check", str(PAGES / name)], check=True)

    def test_timeline(self):
        path = self.root / "oj-2" / "trace.json"
        trace = json.loads(path.read_text("utf-8"))
        for s in trace["students"]:
            s["name"] = "某人"
        path.write_text(json.dumps(trace, ensure_ascii=False), "utf-8")
        d = self.get("/api/timeline?id=oj-2")
        self.assertEqual([s["id"] for s in d["students"]], ["S1", "S2"])
        self.assertNotIn("某人", json.dumps(d, ensure_ascii=False))
        for bad in ("none", "../oj-2"):
            self.assertEqual(self.call("GET", "/api/timeline?id=" + bad)[0], 400)

    def test_names_can_be_refused(self):
        self.assertEqual(self.get("/api/roster?names=1")["names"]["S1"], "甲")
        self.web.names = False
        d = self.get("/api/roster?names=1")
        self.assertEqual((d["named"], d["names"]), (False, {}))

    def test_embed(self):
        for value, good in (("http://127.0.0.1:8080", True), ("http://localhost:8080", False), ("http://127.0.0.1:0", False), ("http://127.0.0.1:70000", False),
                            ("https://evil.example", False), ("http://127.0.0.1:80; script-src *", False), ("http://127.0.0.1:80\n", False), ("*", False), (None, False)):
            self.assertEqual(web.embedder(value), value if good else "", value)
        for embed, want in (("", "'none'"), ("http://127.0.0.1:8080", "http://127.0.0.1:8080")):
            server = web.Web(self.root, embed=embed).server()
            threading.Thread(target=server.serve_forever, daemon=True).start()
            with urllib.request.urlopen(f"http://127.0.0.1:{server.server_address[1]}/") as r:
                self.assertIn(f"frame-ancestors {want};", r.headers["Content-Security-Policy"])
                self.assertEqual("algotrace-embed" in r.read().decode(), bool(embed))
            server.shutdown()
            server.server_close()

    def test_plugin_version(self):
        """package.json 用于发布到 npm 和安装 DeepSeek Harness 插件，版本号要与算迹相同。"""
        root = PAGES.parents[1]
        v = json.loads((root / "package.json").read_text("utf-8"))["version"]
        self.assertEqual(v.replace("-dev.", ".dev").replace("-rc.", "rc"), __version__)

    def test_folder_is_claimed_once(self):
        first = web.claim(self.root)
        self.assertIsNone(web.claim(self.root))
        first.close()
        web.claim(self.root).close()

    def test_track(self):
        d = self.get("/api/track")
        self.assertEqual((len(d["contests"]), [s["id"] for s in d["students"]]), (5, ["S1", "S2"]))
        self.assertAlmostEqual(d["students"][0]["total"], (100 + 150 * 4) / 1500)
        d = self.get(f"/api/track?group={self.g}&contests=oj-2,oj-3")
        self.assertEqual(([s["id"] for s in d["students"]], [c["id"] for c in d["contests"]]), (["S1"], ["oj-2", "oj-3"]))
        self.assertEqual((d["contests"][0]["average"], d["contests"][1]["average"]), (None, .5))        # 12-10 还没有加入
        self.assertEqual(d["pending"], [{**self.get("/api/roster")["contests"][i], "count": 1} for i in (1, 2)])

    def test_student_and_topics(self):
        d = self.get(f"/api/student?group={self.g}&id=S1")
        self.assertEqual((len(d["contests"]), d["scores"]["oj-2"]["inside"], d["scores"]["oj-3"]["inside"]), (5, False, True))
        self.assertNotIn("甲", json.dumps(d, ensure_ascii=False))
        self.assertEqual({w["topic"] for w in self.get("/api/student?id=S2")["weak"]}, {"模拟", "最短路"})
        self.assertEqual(next(t["low"] for t in self.get("/api/weak")["topics"] if t["topic"] == "最短路"), 1)
        d = self.get("/api/topic?name=%E6%9C%80%E7%9F%AD%E8%B7%AF")
        self.assertEqual([(s["id"], s["rate"]) for s in d["students"]], [("S2", 0), ("S1", .5)])
        for path in ("/api/student?id=S9", "/api/student", "/api/topic?name=x", "/api/contest?id=x", "/api/event?id=x", "/api/goals?group=x"):
            self.assertEqual(self.call("GET", path)[0], 400, path)

    def test_contest_topics(self):
        self.post("/api/contest/topics", contest="oj-1", label="A", topics=["dijkstra"], difficulty="4")
        p = self.get("/api/contest?id=oj-1")["problems"][0]
        self.assertEqual((p["topics"], p["difficulty"], p["ok"], p["average"]), (["最短路"], 4, True, .5))
        known = Topics(self.root)
        known.set(self.root / "oj-1", "B", ["模拟"], 2, "Claude 判断", False)
        known.save()
        self.post("/api/contest/topics", contest="oj-1", all=True)
        self.assertEqual([p["ok"] for p in self.get("/api/contest?id=oj-1")["problems"]], [True, True, False])        # 没有知识点的不能确认
        for bad in ({"contest": "../oj-1", "all": True}, {"contest": "private", "all": True}, {"contest": "oj-1", "label": "Z", "topics": ["模拟"]},
                    {"contest": "oj-1", "label": "A", "topics": []}, {"contest": "oj-1", "label": "A", "topics": ["瞎写"]}):
            self.assertEqual(self.call("POST", "/api/contest/topics", bad)[0], 400, bad)
        self.assertIsNone(self.get("/api/contest?id=oj-2")["students"][0]["cells"][2])

    def test_events_and_goals(self):
        a = self.post("/api/event/save", fields={"name": "校赛"})["id"]
        b = self.post("/api/event/save", fields={"name": "省选"}, copy=a)["id"]
        self.assertEqual(self.post("/api/event/paste", id=a, kind="papers", text="2025 A 甲 最短路 5\n坏的")["added"], 1)
        self.post("/api/goals", group=self.g, events=[a])
        self.post("/api/goals", group=self.g, student="S1", events=[b, a])
        d = self.get("/api/events")
        self.assertEqual((d["events"][0]["groups"], d["events"][0]["students"], d["events"][0]["count"]["papers"]), (["备赛组"], 1, 1))
        d = self.get(f"/api/goals?group={self.g}")
        self.assertEqual((d["chosen"], d["students"][0]["event"], d["students"][0]["gap"]), ([a], b, None))
        d = self.get(f"/api/goals?group={self.g}&student=S1")
        self.assertEqual((d["own"], [x["name"] for x in d["goals"]]), (True, ["省选", "校赛"]))
        d = self.get(f"/api/event?id={a}&group={self.g}&student=S1")
        self.assertEqual((d["people"], d["compare"][0]["state"], d["training"][0]["topic"]), (["S1"], "gap", "最短路"))
        self.assertEqual(self.call("POST", "/api/event/state", {"id": a, "remove": True})[0], 400)
        self.post("/api/event/state", id=a, archived=True)
        self.assertTrue(self.get(f"/api/event?id={a}")["event"]["archived"])
        for path, bad in (("save", {"fields": {"name": ""}}), ("paste", {"id": a, "kind": "x"}), ("drop", {"id": a, "kind": "papers", "index": 5})):
            self.assertEqual(self.call("POST", "/api/event/" + path, bad)[0], 400, bad)
        self.assertEqual(self.call("POST", "/api/goals", {"group": self.g, "events": ["e99"]})[0], 400)
        self.assertEqual(self.call("POST", "/api/goals", {"group": self.g, "student": "S9", "events": [a]})[0], 400)


if __name__ == "__main__":
    unittest.main()
