import json
import unittest
from unittest import mock

from algotrace import claude_cli, plans
from algotrace.classroom import ClassroomError
from algotrace.events import Events
from algotrace.plans import Plans
from algotrace.roster import Roster
from tests.test_events import made
from tests.test_roster import Server, at
from tests.test_track import Base, contest


class Rounds(Base):
    def setUp(self):
        super().setUp()
        # S1 最短路弱，S2 都弱，S3 都会
        rows = {"S1": [1, 0], "S2": [0, .2], "S3": [1, 1]}
        self.data = [made(f"c{i}", rows, [("模拟", 2), ("最短路", 5)]) for i in range(3)]
        for i, c in enumerate(self.data):
            c["begin"] = at(f"2026-12-{i * 7 + 1:02d}")
            c["members"] = set(rows)
        self.p = Plans(self.root)

    def look(self, which=None, n=3):
        return plans.look(self.root, "g1", self.data[:n], ["S1", "S2", "S3"], lambda who: None, which)

    def test_suggest(self):
        r = plans.suggest(self.data, ["S1", "S2", "S3"], lambda who: None)
        self.assertEqual([(x["topic"], x["students"]) for x in r], [("最短路", ["S1", "S2"]), ("模拟", ["S2"])])
        # 有往届题目时按丢分安排
        e = Events(self.root)
        a = e.get(e.put({"name": "a"})["id"])
        e.paste(a["id"], "papers", "2025 A 甲 栈 2")
        r = plans.suggest(self.data, ["S3"], lambda who: a)
        self.assertEqual([(x["topic"], x["to"]) for x in r], [("栈", 2)])

    def test_stage(self):
        r = self.look()
        self.assertEqual((r["no"], r["last"], r["stage"], r["next_day"], r["previous"]["id"]), (3, True, 2, "2026-12-29", "c1"))
        self.assertEqual([(p["label"], p["reviewed"]) for p in r["hard"]], [("B", False)])         # A 平均 67 分不算难题
        self.p.reviewed("g1", "c2", "B")
        self.p.set_every("g1", 7)
        self.p.save()
        r = self.look()
        self.assertEqual((r["stage"], r["next_day"]), (3, "2026-12-22"))
        self.p.assign("g1", "c2", r["fixes"], "2026-12-16")
        self.p.save()
        self.assertEqual(self.look()["stage"], 4)
        self.p.reviewed("g1", "c2", "B", False)
        self.p.unassign("g1", "c2", "模拟")
        self.p.save()
        r = self.look()
        self.assertEqual((r["stage"], [f["assigned"] for f in r["fixes"]]), (2, [True, False]))
        # 知识点没确认也停在讲评之前；写过讲评的题算讲评过
        self.data[2]["reviews"] = {("S1", "B"): {}}
        self.data[2]["problems"][0]["ok"] = False
        r = self.look()
        self.assertEqual((r["stage"], r["unconfirmed"], r["hard"][0]["reviewed"]), (2, 1, True))
        for bad in (0, 91, "", "x"):
            with self.assertRaises(ClassroomError):
                self.p.set_every("g1", bad)

    def test_retest_uses_what_was_assigned(self):
        self.p.assign("g1", "c1", self.look(n=2)["fixes"], "2026-12-09")
        self.p.save()
        self.data[2]["scores"]["S1"]["B"] = .9
        del self.data[2]["scores"]["S2"]
        r = self.look("c1")
        self.assertEqual((r["last"], r["next"]["id"], len(r["fixes"])), (False, "c2", 2))
        a = r["retest"][0]
        self.assertEqual((a["topic"], a["before"], a["after"], a["each"]), ("最短路", .1, .9, {"S1": .9, "S2": None}))
        self.assertIsNone(r["retest"][1]["after"])
        self.assertEqual(len(self.look("c2")["trained"]), 2)
        self.assertEqual(self.look("c0")["fixes"], [])        # 没布置过的不列出建议
        self.assertIsNone(self.look("没有"))
        self.assertIsNone(plans.look(self.root, "g1", [], [], lambda who: None))

    def test_merge(self):
        self.p.assign("g1", "c1", [{"topic": "栈", "from": 1, "to": 2, "students": ["S1", "S3"]}], "2026-12-09")
        self.p.save()
        Roster(self.root).save()
        for x in plans.merge_students(self.root, "S1", "S3"):
            x.save()
        self.assertEqual(Plans(self.root).round("g1", "c1")["fixes"][0]["students"], ["S1"])


class Pages(Server):
    def setUp(self):
        super().setUp()
        self.folder = contest(self.root, "oj-2", at("2026-12-10"), {"S1": [0, 50, None], "S2": [0, 0, 30]},
                              {"S1": ("b", "b", "乙"), "S2": ("a", "a", "甲")}, {"A": ["模拟"], "B": ["模拟"], "C": ["模拟"]})
        (self.folder / "code").mkdir()
        (self.folder / "code/S1-A-1.cpp").write_text("int main(){}", "utf-8")
        (self.folder / "contest.json").write_text(json.dumps({
            "contest": {"title": "周赛"}, "submissions": [{"code": "code/S1-A-1.cpp", "score": 0}], "problems": [{"displayId": "A", "displayTitle": "甲"}]}), "utf-8")
        self.call("GET", "/api/roster")
        r = Roster(self.root)
        self.g = r.add_group("日常", "day")["id"]
        r.add_group("空的", "prep")
        r.move(["S1", "S2"], "2026-12-01", self.g)
        r.save()

    def test_round(self):
        get = lambda: self.call("GET", f"/api/round?group={self.g}")[1]["round"]
        self.assertEqual((get()["count"], get()["stage"], get()["fixes"][0]["examples"]), (1, 2, []))
        for label in "ABC":
            self.assertEqual(self.call("POST", "/api/round/reviewed", {"group": self.g, "contest": "oj-2", "label": label, "on": True})[0], 200)
        self.assertEqual(get()["stage"], 3)
        self.assertEqual(self.call("POST", "/api/round/assign", {"group": self.g, "contest": "oj-2"})[0], 200)
        self.assertEqual((get()["stage"], get()["fixes"][0]["day"]), (4, "2027-01-01"))
        self.assertEqual(self.call("POST", "/api/round/assign", {"group": self.g})[0], 400)        # 没有要布置的了
        self.assertEqual(self.call("POST", "/api/round/assign", {"group": self.g, "topic": "模拟", "undo": True})[0], 200)
        self.assertEqual(get()["stage"], 3)
        self.assertEqual(self.call("POST", "/api/round/every", {"group": self.g, "days": "7"})[0], 200)
        self.assertEqual(get()["next_day"], "2026-12-17")
        rounds = self.call("GET", "/api/today")[1]["rounds"]
        self.assertEqual(sorted(x and x["count"] or 0 for x in rounds.values()), [0, 1])
        for path, bad in (("reviewed", {"label": "Z"}), ("reviewed", {"contest": "oj-1", "label": "A"}), ("every", {"days": 0}), ("assign", {"group": "x"})):
            self.assertEqual(self.call("POST", "/api/round/" + path, {"group": self.g, **bad})[0], 400, bad)
        empty = next(k for k, v in rounds.items() if not v)
        self.assertEqual(self.call("POST", "/api/round/reviewed", {"group": empty, "label": "A"})[0], 400)
        self.assertIsNone(self.call("GET", f"/api/plan?group={empty}")[1]["event"])

    def test_review_page(self):
        base = "/review/oj-2"
        page = self.call("GET", base + "/", **{"X-Token": ""})[1]
        self.assertIn(f'BASE="{base}"', page)
        self.assertEqual(self.call("GET", base + "/api/list", **{"X-Token": ""})[0], 403)
        # 场内的 S1 是账号 b，全部比赛里叫 S2
        item = self.call("GET", base + "/api/list")[1]["items"][0]
        self.assertEqual((item["name"], item["who"]), ("S1-A-1.cpp", "S2"))
        self.assertEqual(self.call("GET", base + "/api/get?name=S1-A-1.cpp")[1]["code"], "int main(){}")
        self.assertEqual(self.call("GET", base + "/api/get?name=../private/names.json")[0], 404)
        for path in ("/review/oj-1/", "/review/..%2Foj-2/", "/review/none/api/list"):
            self.assertEqual(self.call("GET", path)[0], 404, path)
        self.assertTrue(self.call("GET", "/api/contest?id=oj-2")[1]["code"])
        self.assertEqual(self.call("POST", base + "/api/engine", {"engine": "api", "key": "sk-secret"})[0], 200)
        self.assertTrue(self.call("GET", base + "/api/engine")[1]["key"])
        self.call("POST", base + "/api/engine", {"engine": "cli"})
        # 讲评的时候其他页面仍然能用
        seen = []

        def ask(*a, **k):
            seen.append(self.call("GET", "/api/roster")[0])
            seen.append(self.call("POST", base + "/api/review", {"name": "S1-A-1.cpp"})[0])
            raise claude_cli.ClaudeError("停")
        with mock.patch("algotrace.studio.review", lambda *a: a[-1]()), mock.patch.object(claude_cli, "ask", ask):
            text = self.call("POST", base + "/api/review", {"name": "S1-A-1.cpp"})[1]
        self.assertEqual((seen, "停" in text), ([200, 409], True))


if __name__ == "__main__":
    unittest.main()
