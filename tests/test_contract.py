"""算迹、算砚、算衡共用约定中与算迹有关的样例。contract/cases.json 由三个程序共用，修改前须先修改约定。"""
import io
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

from algotrace import api, mcp, review, sandbox, tokens
from tests.test_track import Base

DATA = json.loads(Path(__file__).with_name("contract").joinpath("cases.json").read_text("utf-8"))
END = {True: {"ok": 0, "exit1": 1, "crash": 0xC0000005, "not_started": 0xC0000135},      # Windows
       False: {"ok": 0, "exit1": 1, "crash": -6, "not_started": 127}}


def skipped(case, windows):
    """算迹不会遇到的情况：直接限制可用内存，峰值不会超过限制；只运行 C 和 C++；Windows 上另按峰值推断；Linux 上启动失败时抛出异常。"""
    return (case["peak_mb"] > DATA["verdict"]["limit_mb"] or case.get("language", "cpp") != "cpp"
            or windows and case["name"] == "崩溃，峰值达到限制的 95%，没有分配失败的证据"
            or not windows and case["end"] == "not_started")


class Token(Base):
    def test_access(self):
        data, errors = DATA["access"], {c["case"]: c for c in DATA["errors"]["cases"]}
        for case in data["tokens"]:
            env = {k: v for k, v in os.environ.items() if k != api.VARIABLE}
            if case["token"] is not None:
                env[api.VARIABLE] = case["token"]
            expect = errors.get(case["expect"], {"local": None, "exit": 0})
            with self.subTest(case["name"]):
                r = subprocess.run([sys.executable, "-m", "algotrace", "api", "info", "--root", str(self.root)],
                                   input=b"", capture_output=True, env=env)
                self.assertEqual((json.loads(r.stdout).get("error"), r.returncode), (expect["local"], expect["exit"]))
                line = b'{"jsonrpc": "2.0", "id": 1, "method": "tools/list"}\n'
                r = subprocess.run([sys.executable, "-m", "algotrace", "mcp", "--root", str(self.root)],
                                   input=line, capture_output=True, env=env)
                self.assertEqual("error" in json.loads(r.stdout), expect["local"] is not None)

    def test_empty_variable_blocks_other_commands(self):
        r = subprocess.run([sys.executable, "-m", "algotrace", "token", "list", "--root", str(self.root)],
                           capture_output=True, env={**os.environ, api.VARIABLE: ""})
        self.assertEqual(r.returncode, 1)
        self.assertIn("仅能使用 api", r.stderr.decode("utf-8"))

    def test_own_information(self):
        store = tokens.Tokens(self.root)
        dated, entry = store.issue("有期限", ["read_results"], 1, time.time())
        forever, _ = store.issue("不过期", ["read_results"], None)
        store.save()
        found = api.call(self.root, "info", "", dated)[0]["token"]
        self.assertLessEqual(set(DATA["access"]["self_fields"]), set(found))
        self.assertEqual(found["expires"], entry["expires"])
        self.assertEqual(found["expires_at"], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(entry["expires"])))
        found = api.call(self.root, "info", "", forever)[0]["token"]
        self.assertEqual((found["expires"], found["expires_at"]), (None, None))
        self.assertIsNone(api.call(self.root, "info", "")[0]["token"])
        self.assertIsNone(mcp.Server(self.root).permissions())


class Verdict(unittest.TestCase):
    def judge(self, case, windows, seconds, mb):
        class Process:
            stdout = io.BytesIO(b"x" * (sandbox.OUTPUT + 1 if case["output_exceeded"] else 1))
            stderr = io.BytesIO(case.get("stderr", "").encode())
            returncode = END[windows][case["end"]]

            def wait(self, limit=None):
                if limit and (case["killed"] or case["time_ms"] > seconds * 1000) and not case["output_exceeded"]:
                    raise subprocess.TimeoutExpired("prog", limit)

            def kill(self):
                pass
        with mock.patch.multiple(sandbox, WINDOWS=windows, _start=lambda *a: (Process(), None),
                                 _finish=lambda job, mb: windows and case["peak_mb"] >= mb * sandbox.NEAR):
            return sandbox.run(["prog"], seconds=seconds, mb=mb).status

    def test_order(self):
        data = DATA["verdict"]
        self.assertEqual(sandbox.OUTPUT, data["output_limit_mb"] << 20)
        for case in data["cases"]:
            for system in ("Windows", "Linux"):
                if not skipped(case, system == "Windows"):
                    with self.subTest(case["name"], system=system):
                        self.assertEqual(self.judge(case, system == "Windows", data["limit_ms"] / 1000, data["limit_mb"]), case["expect"])

    def test_windows_codes(self):
        with mock.patch.object(sandbox, "WINDOWS", True):
            for code, near, expect in ((3, True, "MLE"), (3, False, "RE"), (0xC0000017, False, "MLE"), (0xC000012D, False, "MLE"),
                                       (0xC0000142, True, "SE"), (-1073741515, False, "SE"), (1, True, "RE")):
                self.assertEqual(sandbox._verdict(code, near), expect, hex(code))

    @unittest.skipIf(sandbox.WINDOWS, "Windows 上按退出码判断，见 test_order")
    def test_missing_program(self):
        with self.assertRaises(OSError):
            sandbox.run(["/no/such/program"])

    def test_not_started_is_not_the_students_error(self):
        with mock.patch.object(sandbox, "run", return_value=sandbox.Result("SE", "", 1)), \
                self.assertRaisesRegex(review.ReviewError, "系统未能启动程序"):
            review.run(["prog"])


if __name__ == "__main__":
    unittest.main()
