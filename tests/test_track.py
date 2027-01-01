import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from algotrace import classroom, stats, track
from algotrace.classroom import ClassroomError, People, Topics
from algotrace.connect import dump


def contest(root, name, begin, rows, people=None, tags=None, pids="ABC"):
    """rows：场内编号 -> 每题得分，None 是没有提交。people：场内编号 -> (账号, 用户名, 姓名)"""
    folder = root / name
    (folder / "private").mkdir(parents=True)
    (folder / "problems").mkdir()
    problems = [{"pid": i + 1, "label": x, "title": f"{x} 题", "full": 100} for i, x in enumerate(pids)]
    trace = {"title": name, "rule": "oi", "begin": begin, "end": begin + 1, "problems": problems, "checked": 1, "mismatches": [],
             "students": [{"uid": u, "problems": {str(i + 1): {"score": v} for i, v in enumerate(r) if v is not None}} for u, r in rows.items()]}
    (folder / "trace.json").write_text(json.dumps(trace), "utf-8")
    if people:
        (folder / "private/names.json").write_text(json.dumps(
            {a: {"id": k, "username": n, "realname": r} for k, (a, n, r) in people.items()}), "utf-8")
    (folder / "problems/tags.json").write_text(json.dumps({k: {"tags": v, "final": True} for k, v in (tags or {}).items()}), "utf-8")
    return folder


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)


class Classroom(Base):
    def test_same_account_same_person(self):
        # 第二场的编号顺序反过来，仍按账号对应
        contest(self.root, "oj-1", 1, {"S1": [100, 0, 0], "S2": [50, 0, 0]}, {"S1": ("a", "ua", "甲"), "S2": ("b", "ub", "乙")})
        contest(self.root, "oj-2", 2, {"S1": [10, 0, 0], "S2": [90, 0, 0]}, {"S1": ("b", "ub", "乙"), "S2": ("a", "ua", "甲")})
        d = classroom.load(self.root)
        self.assertEqual(d["people"], ["S1", "S2"])
        self.assertEqual([c["scores"]["S1"]["A"] for c in d["contests"]], [1, 0.9])
        self.assertNotIn("甲", json.dumps([{**c, "reviews": 0} for c in d["contests"]], ensure_ascii=False))

    def test_merge_and_split(self):
        contest(self.root, "oj-1", 1, {"S1": [1, 1, 1], "S2": [2, 2, 2]}, {"S1": ("a", "same", "甲"), "S2": ("b", "ub", "乙")})
        contest(self.root, "other-1", 2, {"S1": [3, 3, 3]}, {"S1": ("z", "Same", "丙")})
        p = classroom.register(self.root)
        self.assertEqual(classroom.same_person(self.root, p), [("S1", "S3", "用户名相同")])
        with self.assertRaises(ClassroomError):
            p.merge("S1", "S2", classroom.load(self.root)["contests"])
        p.merge("S1", "S3", classroom.load(self.root)["contests"])
        p.save()
        d = classroom.load(self.root)
        self.assertEqual(d["people"], ["S1", "S2"])
        self.assertIn("S1", d["contests"][1]["scores"])
        p = People(self.root)
        self.assertEqual(classroom.same_person(self.root, p), [])
        self.assertEqual(p.split("S1", ("other", "z")), "S4")      # 空出来的 S3 不再用
        with self.assertRaises(ClassroomError):
            p.split("S1", ("oj", "a"))

    def test_without_accounts(self):
        contest(self.root, "h-1", 1, {"7": [1, 1, 1]})
        contest(self.root, "h-2", 2, {"7": [1, 1, 1]})
        d = classroom.load(self.root)
        self.assertEqual(d["people"], ["S1", "S2"])
        self.assertFalse(d["contests"][0]["matched"])

    def test_changed_files_are_read_again(self):
        f = contest(self.root, "oj-1", 1, {"S1": [100, 0, 0]}, {"S1": ("a", "ua", "甲")})
        self.assertEqual(classroom.load(self.root)["contests"][0]["scores"]["S1"]["A"], 1)
        text = (f / "trace.json").read_text("utf-8")
        dump(f / "trace.json", text.replace('"score": 100', '"score": 500'))      # 长度相同，也要认出来
        self.assertEqual(classroom.load(self.root)["contests"][0]["scores"]["S1"]["A"], 5)
        (f / "trace.json").unlink()
        self.assertEqual(classroom.load(self.root)["contests"], [])

    def test_everyone_at_once(self):
        # 一次算好全体再看每个人，与逐个看的结果相同
        for i in range(5):
            contest(self.root, f"oj-{i}", i, {f"S{k + 1}": [(k * 37 + i * 20 + j * 31) % 101 for j in range(3)] for k in range(6)},
                    {f"S{k + 1}": (k, f"u{k}", "") for k in range(6)}, {x: [t] for x, t in zip("ABC", ("贪心", "最短路", "贪心"))})
        found = classroom.load(self.root)["contests"]
        for c in found[:3]:
            c["members"] = {"S1", "S2", "S3"}
        known, everybody = stats.boards(found), stats.whole(found)
        for who in ("S1", "S5"):
            self.assertEqual(stats.track(found, who), stats.track(found, who, known))
            self.assertEqual(stats.weak(found, who), stats.weak(found, who, everybody))

    def test_topics(self):
        f = contest(self.root, "oj-1", 1, {"S1": [1, 1, 1]}, tags={"A": ["dijkstra", "没听过", "最短路"], "B": ["没听过"]})
        t = Topics(self.root)
        self.assertEqual(t.get(f, "A"), {"topics": ["最短路"], "difficulty": None, "source": "OJ 标签", "ok": True})
        self.assertFalse(t.get(f, "B")["ok"])
        with self.assertRaises(ClassroomError):
            t.set(f, "B", ["没听过"])
        with self.assertRaises(ClassroomError):
            t.confirm(f, "B")
        t.set(f, "B", ["贪心"], 3, "Claude 判断", False)
        t.confirm(f, "B")
        t.save()
        self.assertEqual(Topics(self.root).get(f, "B")["ok"], True)

    def test_guess(self):
        seen = []

        def ask(system, prompt, **kw):
            seen.append(prompt)
            return "<topics>贪心、瞎编的、排序</topics>\n<difficulty>12</difficulty>", {}
        self.assertEqual(classroom.guess("题面", ask), (["贪心", "排序"], 10))
        self.assertIn("题面", seen[0])

    def test_cause(self):
        self.assertEqual(classroom.cause("## 错在哪里\n错误行：3\n错误原因：**算得太慢**\n因为\n## 反例\n"), "算得太慢")
        self.assertEqual(classroom.cause("## 错在哪里\n错误行：无\n错误原因：无\n"), "")
        self.assertEqual(classroom.cause("## 错在哪里\n旧讲评\n"), "")


def made(scores, topics=(("最短路",), ("贪心",)), ok=True, reviews=None):
    """每场两题。scores：每场一个 {学生: (A, B)}"""
    return [{"id": f"c{i}", "title": f"第 {i} 场", "begin": i, "matched": True, "reviews": (reviews or {}).get(i, {}),
             "problems": [{"label": x, "title": x, "topics": list(t), "difficulty": 3, "ok": ok} for x, t in zip("AB", topics)],
             "scores": {w: dict(zip("AB", v)) for w, v in row.items()}} for i, row in enumerate(scores)]


class Stats(unittest.TestCase):
    def test_change(self):
        cs = made([{"a": (.2, .2), "b": (.8, .8)}] * 2 + [{"b": (1, 1)}] + [{"a": (.9, .9), "b": (.5, .5)}] * 2)
        t = stats.track(cs, "a")
        self.assertEqual(len(t["contests"]), 4)         # 没参加的不计
        self.assertAlmostEqual(t["change"], .2 + .3)
        self.assertEqual((t["trend"], stats.track(cs, "b")["trend"]), (1, -1))
        self.assertIsNone(stats.track(cs[:3], "a")["change"])

    def test_always_full_is_not_progress(self):
        # 题变难，满分学生与平均的差变大，但名次没有变
        cs = made([{"a": (1, 1), "b": (.9, .9)}] * 2 + [{"a": (1, 1), "b": (.2, .2)}] * 2)
        t = stats.track(cs, "a")
        self.assertGreater(t["change"], .3)
        self.assertEqual(t["trend"], 0)

    def test_weak(self):
        notes = {0: {("a", "A"): {"cause": "算得太慢"}}, 1: {("a", "A"): {"cause": ""}}}
        cs = made([{"a": (None, 1), "b": (1, 1)}, {"a": (.5, 1), "b": (1, 1)}], reviews=notes)
        w = stats.weak(cs, "a")
        self.assertEqual([x["topic"] for x in w], ["最短路"])
        self.assertEqual((w[0]["rate"], w[0]["everyone"], w[0]["shared"], w[0]["sure"]), (.25, .625, False, False))
        self.assertEqual({k: round(v, 3) for k, v in w[0]["lost"].items()}, {"没有提交": .667, "0 分": 0, "部分分": .333})
        self.assertEqual((w[0]["reviewed"], w[0]["causes"]), (2, {"算得太慢": 1}))
        self.assertEqual(stats.weak(cs), [])
        self.assertEqual(stats.weak(cs[:1], "a"), [])           # 只考过一道，不下结论

    def test_unconfirmed_not_counted(self):
        cs = made([{"a": (0, 0)}] * 3, ok=False)
        self.assertEqual(stats.by_topic(cs), [])

    def test_two_topics_count_for_each(self):
        cs = made([{"a": (0, 1)}], topics=(("最短路", "贪心"), ("贪心",)))
        self.assertEqual({x["topic"]: x["rate"] for x in stats.by_topic(cs, "a")}, {"最短路": 0, "贪心": .5})


class Command(Base):
    def run_(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            track.main([str(self.root), *args])
        return out.getvalue()

    def test_command(self):
        who = {"S1": ("a", "ua", "王小明"), "S2": ("b", "ub", "乙")}
        for i in range(4):
            contest(self.root, f"oj-{i}", i, {"S1": [10 * i, 0, 100], "S2": [100, 90, 100]}, who, {"A": ["最短路"], "B": ["背包"]})
        text = self.run_()
        self.assertNotIn("王小明", text)
        self.assertIn("4 道题的知识点没有确认", text)
        self.assertIn("王小明", self.run_("--names", "--student", "S1"))
        text = self.run_("--set", "oj-0/C", "贪心", "--difficulty", "3", "--student", "S1")
        self.assertIn("背包 DP 0%，考过 4 道，全体也弱", text)
        self.assertIn("3 道题的知识点没有确认", text)
        with self.assertRaises(SystemExit):
            self.run_("--student", "S9")


if __name__ == "__main__":
    unittest.main()
