import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from algotrace.hydro_export import ExportError, parse_name, read_code, read_export  # noqa: E402
from algotrace.timeline import build, counted  # noqa: E402

RID = "6b13a4c0" + "0" * 16


def pack(*names):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in names:
            z.writestr(n, "代码")
    return buf.getvalue()


class Names(unittest.TestCase):
    def test_forms(self):
        s = parse_name(f"U12_P7_R{RID}_S2@33.5.cc.cc17o2")
        self.assertEqual((s.uid, s.pid, s.time, s.status, s.score, s.suffix),
                         (12, 7, int("6b13a4c0", 16), 2, 33.5, "cc.cc17o2"))
        self.assertEqual(parse_name(f"U-3_P7_R{RID}_S1@100.answer.zip").uid, -3)
        self.assertFalse(parse_name(f"U1_P7_R{RID}_S0@0.py").judged)
        self.assertFalse(parse_name(f"U1_P7_R{RID}.py").judged)
        self.assertTrue(parse_name(f"U1_P7_R{RID}_S-Infinity@0.cc").judged)
        self.assertIsNone(parse_name("readme.txt"))

    def test_bad_files(self):
        with self.assertRaises(ExportError):
            read_export(b"<html>login</html>")
        with self.assertRaises(ExportError):
            read_export(pack("a.txt"))
        self.assertEqual(read_export(pack()), ([], []))


class Rules(unittest.TestCase):
    def test_same_as_hydro(self):
        cases = json.loads((ROOT / "tests/golden.json").read_text())
        self.assertEqual(len(cases), 300)
        for c in cases:
            subs = [parse_name(n) for n in c["names"]]
            best, score = counted(c["rule"], subs)[-1]
            self.assertEqual((subs[best].rid, score / 2), (c["rid"], c["score"]), c)


class Mock(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        subprocess.run([sys.executable, ROOT / "tools/make_mock.py", cls.tmp.name], check=True)
        cls.zip = Path(cls.tmp.name, "export.zip")
        cls.board = json.loads(Path(cls.tmp.name, "scoreboard.json").read_text("utf-8"))
        cls.subs, _ = read_export(cls.zip)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_matches_board(self):
        d = build(self.subs, self.board)
        self.assertEqual(d["mismatches"], [])
        self.assertGreater(d["checked"], 20)
        first = next(s for s in d["students"] if s["uid"] == 101)
        self.assertEqual(first["total"], 100 + 70 + 100 + 40)
        self.assertEqual([s["total"] for s in first["problems"]["1003"]["submissions"]], [10, 45, 100, 100])
        self.assertIsNone(first["problems"]["1004"]["submissions"][-1]["score"])

    def test_names_only_when_asked(self):
        self.assertNotIn("学生甲", json.dumps(build(self.subs, self.board), ensure_ascii=False))
        self.assertIn("学生甲", json.dumps(build(self.subs, self.board, True), ensure_ascii=False))

    def test_missing_submission_is_reported(self):
        gone = next(s for s in self.subs if s.uid == 101 and s.score == 100)
        d = build([s for s in self.subs if s is not gone], self.board)
        self.assertEqual([(m["uid"], m["pid"]) for m in d["mismatches"]], [(101, gone.pid)])

    def test_weight(self):
        board = {**self.board, "tdoc": {**self.board["tdoc"], "score": {"1001": 50}}}
        first = next(s for s in build(self.subs, board)["students"] if s["uid"] == 101)
        self.assertEqual(first["problems"]["1001"]["score"], 50)

    def test_code(self):
        self.assertIn("模拟代码", read_code(self.zip, self.subs[0]))


if __name__ == "__main__":
    unittest.main()
