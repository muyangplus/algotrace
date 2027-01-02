import contextlib
import io
import json
import os
import subprocess
import sys
from unittest import mock

from algotrace import api, classroom, connect, hoj_client, tokens
from algotrace.classroom import ClassroomError
from algotrace.roster import Roster
from tests.test_track import Base, contest


class Api(Base):
    def setUp(self):
        super().setUp()
        self.folder = contest(self.root, "oj-1", 1, {"S1": [100, 0, None], "S2": [50, 0, 0]},
                              {"S1": ("a", "ua", "甲某"), "S2": ("b", "ub", "乙某")}, {"A": ["贪心"]})
        trace = json.loads((self.folder / "trace.json").read_text("utf-8"))
        for s in trace["students"]:
            s["total"] = 0
            s["name"] = "甲某"       # 用 --names 导出过的也不能带出姓名
        (self.folder / "trace.json").write_text(json.dumps(trace), "utf-8")
        (self.folder / "code").mkdir()
        (self.folder / "code" / "S1-A-1.cpp").write_text("int main(){}", "utf-8")

    def call(self, name, q=None, token=None):
        return api.call(self.root, name, json.dumps(q or {}), token)

    def ok(self, name, q=None, token=None):
        answer, code = self.call(name, q, token)
        self.assertEqual((code, answer["ok"], answer["api"]), (0, True, 1), answer)
        return answer

    def bad(self, error, name, q=None, token=None):
        answer, code = self.call(name, q, token)
        self.assertEqual((answer["ok"], answer["error"], code), (False, error, 2 if error == "usage" else 1), answer)
        return answer

    def token(self, *permissions, days=1, now=None):
        store = tokens.Tokens(self.root)
        text, entry = store.issue(f"程序 {len(store.list)}", permissions, days, now)
        store.save()
        return text, entry

    def log(self):
        return (self.root / "private" / "api.log").read_text("utf-8")

    def test_read(self):
        self.assertEqual(self.ok("contests")["contests"][0]["students"], 2)
        r = self.ok("results", {"contest": "oj-1"})
        self.assertEqual(r["students"][0]["problems"]["A"]["score"], 100)
        self.assertEqual(self.ok("code", {"contest": "oj-1"})["files"][0]["student"], "S1")
        self.assertEqual(self.ok("code", {"contest": "oj-1", "file": "S1-A-1.cpp"})["code"], "int main(){}")
        self.assertEqual(self.ok("tracking", {"student": "S1"})["topics"][0]["topic"], "贪心")
        self.assertTrue(self.ok("topics")["problems"][0]["confirmed"])
        for name, q in (("contests", {}), ("results", {"contest": "oj-1"}), ("tracking", {}), ("topics", {}), ("groups", {})):
            self.assertNotIn("某", json.dumps(self.ok(name, q), ensure_ascii=False))
        self.assertEqual(self.ok("names")["students"][0], {"id": "S1", "name": "甲某", "accounts": [{"site": "oj", "user": "a"}]})
        for q in ({"contest": "../x"}, {}, {"contest": "oj-1", "x": 1}, {"contest": 1}, {"contest": "oj-1", "file": "../private/names.json"}):
            self.bad("usage", "code", q)
        self.bad("usage", "nothing")
        self.assertEqual(api.call(self.root, "info", "[1]")[1], 2)
        self.assertEqual(api.call(self.root / "none", "info", "")[1], 2)

    def test_every_operation_has_permission(self):
        self.assertEqual({o["permission"] for o in api.OPERATIONS.values()}, set(tokens.PERMISSIONS))

    def test_tokens(self):
        text, entry = self.token("read_results")
        self.assertEqual(self.ok("info", token=text)["operations"], ["info", "contests", "results"])
        self.assertEqual(self.ok("info", token=text)["token"]["permissions"], ["read_results"])
        self.ok("contests", token=text)
        self.bad("forbidden", "names", token=text)
        self.bad("token", "contests", token=text + "x")
        old, _ = self.token("read_results", now=1)
        self.bad("token-expired", "contests", token=old)
        self.ok("contests", token=self.token("read_results", days=None, now=1)[0])
        store = tokens.Tokens(self.root)
        store.revoke(entry["id"])
        store.save()
        self.bad("token", "contests", token=text)
        saved = (self.root / "private" / "tokens.json").read_text("utf-8")
        for secret in (text, old):
            self.assertNotIn(secret, saved + self.log())
        self.assertIn('"operation": "names", "result": "forbidden"', self.log())
        for args in (("", ["fetch"], 1), ("a", [], 1), ("a", ["all"], 1), ("a", ["fetch"], 0), ("程序 1", ["fetch"], 1)):
            with self.assertRaises(ClassroomError):
                store.issue(*args)

    def test_groups_two_steps(self):
        self.ok("add-group", {"name": "一班", "kind": "teach"})
        self.ok("add-group", {"name": "二班", "kind": "teach"})
        q = {"students": ["S1", "S2"], "to": "一班", "day": "2027-01-01"}
        shown = self.ok("move", q)
        self.assertEqual((shown["stage"], Roster(self.root).members), ("preview", []))
        self.assertIn("加入「一班」", shown["lines"][0])
        again = self.bad("changed", "move", {**q, "students": ["S1"], "confirm": shown["confirm"]})     # 换了内容
        self.assertEqual(again["stage"], "preview")
        done = self.ok("move", {**q, "confirm": self.ok("move", q)["confirm"]})
        self.assertEqual((done["stage"], len(Roster(self.root).members)), ("done", 2))
        self.assertIsNone(self.ok("move", q)["confirm"])        # 已经在里面
        # 用过的、别的令牌的、过期的确认码都不行
        q = {"group": "二班"}
        code, text = self.ok("remove-group", q)["confirm"], self.token("manage_students")[0]
        self.bad("changed", "remove-group", {**q, "confirm": code}, text)
        self.bad("changed", "remove-group", {**q, "confirm": code})
        with mock.patch.object(tokens.time, "time", lambda: 1):
            code = self.ok("remove-group", q)["confirm"]
        self.bad("changed", "remove-group", {**q, "confirm": code})
        self.ok("remove-group", {**q, "confirm": self.ok("remove-group", q)["confirm"]})
        self.assertEqual([g["name"] for g in self.ok("groups", {"day": "2027-01-01"})["groups"]], ["一班"])
        self.ok("undo-move", {"change": done["change"]})
        self.assertEqual(self.ok("groups")["members"], [])
        self.bad("failed", "move", {"students": ["S9"], "to": "一班"})

    def test_merge(self):
        contest(self.root, "other-1", 2, {"S1": [3, 3, 3]}, {"S1": ("z", "ua", "丙某")})
        q = {"keep": "S1", "other": "S3"}
        shown = self.ok("merge-students", q)
        self.assertEqual(len(classroom.register(self.root).list), 3)
        self.ok("merge-students", {**q, "confirm": shown["confirm"]})
        self.assertEqual(len(classroom.register(self.root).list), 2)
        self.bad("failed", "merge-students", {"keep": "S1", "other": "S2"})     # 同场参加过

    def test_topics(self):
        q = {"contest": "oj-1", "problem": "B"}
        self.assertEqual(self.ok("set-topics", {**q, "topics": ["二分"], "difficulty": 3})["source"], "教师")
        self.ok("confirm-topics", q)
        self.bad("failed", "set-topics", {**q, "topics": ["没有这个"]})
        self.bad("usage", "set-topics", {**q, "topics": [1]})
        self.bad("usage", "confirm-topics", {**q, "problem": "Z"})

    def test_review_and_fetch(self):
        done = {"text": "讲评", "ok": True, "before": {"error": "没有编译器"}, "after": None, "unique": True, "std": False}
        with mock.patch.object(api, "review", lambda *a, **k: done):
            self.assertIn("没有编译器", self.ok("review", {"contest": "oj-1", "file": "S1-A-1.cpp"})["verdict"])
        login, url = {"user": "someone", "password": "pass-word"}, "https://oj.example.com/contest/7"
        with mock.patch.object(hoj_client.HojClient, "login"), mock.patch.object(connect, "sync"):
            self.assertEqual(self.ok("fetch", {"url": url, "login": login})["contest"], "oj.example.com-7")
        with mock.patch.object(hoj_client.HojClient, "login", side_effect=hoj_client.HojError("密码不对")):
            self.bad("login", "fetch", {"url": url, "login": login})
        self.bad("usage", "fetch", {"url": url.replace("https", "http"), "login": login})
        self.bad("usage", "fetch", {"url": url, "login": {"password": "x"}})
        self.bad("usage", "fetch", {"url": "http://127.0.0.1:1", "contest": 1, "login": login})
        self.bad("failed", "fetch", {"url": "http://127.0.0.1:1", "contest": 1, "login": {"token": "x"}})
        self.assertNotIn("someone", self.log())
        self.assertNotIn("pass-word", self.log())

    def test_unexpected_error_is_answered(self):
        (self.root / "roster.json").write_text("[]", "utf-8")
        self.assertIn("程序出错", self.bad("failed", "groups")["message"])

    def test_command(self):
        def run(*argv, text="", **env):
            return subprocess.run([sys.executable, "-m", "algotrace", *argv], input=text.encode(), capture_output=True,
                                  env={**os.environ, "PYTHONIOENCODING": "cp1252", **env})
        text, _ = self.token("read_results")
        r = run("api", "contests", "--root", str(self.root), ALGOTRACE_API_TOKEN=text)
        self.assertEqual((r.returncode, len(r.stdout.decode("utf-8").splitlines())), (0, 1), r.stderr)
        self.assertEqual(json.loads(r.stdout.decode("utf-8"))["contests"][0]["id"], "oj-1")
        # 设了令牌就不能绕到别的命令；签发要在终端里
        self.assertIn("仅能使用 api", run("track", str(self.root), ALGOTRACE_API_TOKEN=text).stderr.decode("utf-8"))
        self.assertIn("在终端中", run("token", "new", "--root", str(self.root)).stderr.decode("utf-8"))

    def test_issue_in_terminal(self):
        out = io.StringIO()
        answers = iter(["备份程序", "1 7", ""])
        with mock.patch("builtins.input", lambda _: next(answers)), contextlib.redirect_stdout(out), \
                mock.patch.object(api.sys, "stdin", mock.Mock(isatty=lambda: True)):
            api.token_main(["new", "--root", str(self.root)])
            api.token_main(["list", "--root", str(self.root)])
            api.token_main(["revoke", "1", "--root", str(self.root)])
        entry = tokens.Tokens(self.root).list[0]
        self.assertEqual((entry["expires"] - entry["created"], entry["permissions"]), (7 * 86400, ["read_results", "review"]))
        text = next(x for x in out.getvalue().splitlines() if x.startswith("algotrace_"))
        self.bad("token", "contests", token=text)
