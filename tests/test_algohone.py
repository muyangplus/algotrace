import contextlib
import io
import json
import os
import subprocess
from pathlib import Path
from unittest import mock

from algotrace import algohone, classroom
from algotrace.classroom import ClassroomError, Topics
from tests.test_track import Base, contest


class Algohone(Base):
    def setUp(self):
        super().setUp()
        self.data, self.bank = self.root / "data", self.root / "bank"
        self.bank.mkdir()
        env = mock.patch.dict(os.environ, {"AHO_HOME": str(self.root / "home")})
        env.start()
        self.addCleanup(env.stop)

    def problem(self, name, title, tags, published=None, **spec):
        d = self.bank / name
        (d / "std").mkdir(parents=True)
        (d / "std/std.cpp").write_text("int main(){}", "utf-8")
        (d / "spec.json").write_text(json.dumps({"title": title, "tags": tags, "difficulty": 3, **spec}), "utf-8")
        if published:
            (d / ".aho").mkdir()
            (d / ".aho/published.json").write_text(json.dumps(
                {"format": 1, "targets": {"x": {"base": published[0], "pid": published[1], "at": 1}}}), "utf-8")

    def contest(self, ids):
        folder = contest(self.data, "oj.example.com-1", 1, {"S1": [0, 0, 100]})
        (folder / "problems/tags.json").write_text(json.dumps(
            {k: {"tags": [], "final": True, "problemId": v} for k, v in ids.items()}), "utf-8")
        return folder

    def link(self, chosen=None):
        said = []
        n = algohone.link(self.data, algohone.scan(self.bank), chosen, said.append)
        return n, "\n".join(said)

    def test_scan(self):
        self.problem("组/apple", "苹果", ["贪心"])
        self.problem(".claude/demo", "示例", [])
        (self.bank / "broken").mkdir()
        (self.bank / "broken/spec.json").write_text("{", "utf-8")
        self.assertEqual([p["name"] for p in algohone.scan(self.bank)], ["broken", "组/apple"])
        with self.assertRaises(ClassroomError):
            algohone.scan(self.root / "none")

    def test_link_by_place(self):
        folder = self.contest({"A": "p1", "B": "P9"})
        self.problem("apple", "别的标题", ["贪心法", "没听过"], ("https://OJ.example.com/", "P1"))
        self.problem("pear", "无关", ["贪心"], ("https://other.example.com", "P9"))
        n, said = self.link()
        self.assertEqual(n, 1)
        self.assertIn("没听过", said)
        t = Topics(self.data).get(folder, "A")
        self.assertEqual((t["topics"], t["difficulty"], t["source"], t["ok"]), (["贪心"], 3, "算砚", True))
        self.assertTrue((folder / "given/A/std.cpp").exists())
        self.assertFalse(Topics(self.data).get(folder, "B")["ok"])

    def test_same_title_needs_teacher(self):
        folder = self.contest({})
        self.problem("apple", "A 题", ["贪心"])
        n, said = self.link()
        self.assertEqual(n, 0)
        self.assertIn("--same oj.example.com-1/A apple", said)
        n, _ = self.link({(folder.name, "A"): algohone.scan(self.bank)[0]})
        self.assertEqual((n, Topics(self.data).get(folder, "A")["topics"]), (1, ["贪心"]))

    def test_keep_what_teacher_set(self):
        folder = self.contest({"A": "P1"})
        t = Topics(self.data)
        t.set(folder, "A", ["模拟"])
        t.save()
        (folder / "given/A").mkdir(parents=True)
        (folder / "given/A/mine.cpp").write_text("//", "utf-8")
        self.problem("apple", "x", ["贪心"], ("https://oj.example.com", "P1"))
        self.link()
        self.assertEqual(Topics(self.data).get(folder, "A")["topics"], ["模拟"])
        self.assertEqual([p.name for p in (folder / "given/A").iterdir()], ["mine.cpp"])

    def test_renamed_topic(self):
        folder = self.contest({"A": "P1"})
        (self.root / "home").mkdir()
        (self.root / "home/topics.json").write_text(json.dumps([{"id": "贪心", "name": "贪心策略", "aliases": ["贪心"]}]), "utf-8")
        self.problem("apple", "x", ["贪心策略"], ("https://oj.example.com", "P1"))
        self.link()
        self.assertEqual(Topics(self.data).get(folder, "A")["topics"], ["贪心"])

    def test_pick(self):
        folder = self.contest({})
        t = Topics(self.data)
        for x in "AB":
            t.set(folder, x, ["贪心"])
        t.save()
        groups = algohone.conditions(classroom.load(self.data), "S1", level="2-4")
        self.assertEqual(groups, ["1:2-4:贪心"])
        seen = []

        def run(argv, **_):
            seen.extend(argv)
            return subprocess.CompletedProcess(argv, 0, '{"ok":true,"message":"好","problems":[]}'.encode(), b"")
        with mock.patch.object(algohone, "command", lambda: ["algohone"]):
            self.assertTrue(algohone.pick(self.bank, groups, "补弱", run=run)["ok"])
            self.assertEqual(seen[:3] + seen[-2:], ["algohone", "pick", "1:2-4:贪心", "--save", "补弱"])
            for bad in ("a & b", "--root", " "):
                with self.assertRaises(ClassroomError):
                    algohone.pick(self.bank, groups, bad, run=run)
            with self.assertRaises(ClassroomError):
                algohone.pick(self.bank, groups, run=lambda a, **_: subprocess.CompletedProcess(a, 1, b"", b"boom"))

    def test_command_line(self):
        self.contest({"A": "P1"})
        self.problem("apple", "x", ["贪心"], ("https://oj.example.com", "P1"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            algohone.main(["link", str(self.bank), "--data", str(self.data)])
        self.assertIn("对应上 1 道题，共 3 道", out.getvalue())
        with self.assertRaises(SystemExit):
            algohone.main(["pick", str(self.bank), "--data", str(self.data), "--difficulty", "x"])
