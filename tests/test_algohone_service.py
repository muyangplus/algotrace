import contextlib
import io
import json
import os
import subprocess
import sys
from unittest import mock

from algotrace import algohone, algohone_service, plugins
from algotrace.classroom import ClassroomError
from tests.test_track import Base

# 代替算砚的面板服务：同样的启动方式、令牌、Cookie、来源检查和回答格式
PANEL = r'''
import json, os, sys
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer  # HTTPServer 启动时会查主机名，有的电脑上很慢
state = {"oj": {"profiles": []}, "credentials": {}, "contests": [{"id": "c1", "title": "模拟赛", "problems": ["apple"]}]}
job = None
log = open(os.environ["PANEL_LOG"], "a", encoding="utf-8")
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, value, **headers):
        text = json.dumps(value).encode()
        self.send_response(code)
        for k, v in {"Content-Length": len(text), **headers}.items(): self.send_header(k.replace("_", "-"), str(v))
        self.end_headers(); self.wfile.write(text)
    def do_GET(self):
        global job
        if self.path == "/?token=t": return self.reply(303, "", Set_Cookie="aho=t; HttpOnly", Location="/")
        if self.headers["Cookie"] != "aho=t": return self.reply(401, {"ok": False, "error": {"message": "没有令牌"}})
        if self.path == "/":
            return self.reply(200, "", Content_Security_Policy="default-src 'self'; frame-ancestors " + os.environ.get("AHO_EMBED_ORIGIN", "'none'"))
        now = job
        if job and job["status"] == "running": job = {**job, "status": "failed" if job["problem"] == "bad" else "ok", "message": "做完了"}
        self.reply(200, {"ok": True, "value": state if self.path.endswith("/state") else now})
    def do_POST(self):
        global job
        a = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        assert self.headers["Origin"] == f"http://127.0.0.1:{port}"
        log.write(json.dumps({k: v for k, v in a.items() if k != "password"}) + "\n"); log.flush()
        done = {"ok": True, "message": "好"}
        if a["kind"] == "oj-save": state["oj"]["profiles"].append(a["profile"])
        elif a["kind"] == "oj-sign-in" and a["password"] != "right": done = {"ok": False, "message": "用户名或密码错误"}
        elif a.get("dir") == "none": return self.reply(400, {"ok": False, "error": {"message": "没有这道题"}})
        elif a.get("dryRun") is False: job = {"problem": a.get("dir"), "status": "running", "step": 1, "steps": 2, "message": "上传"}
        self.reply(200, {"ok": True, "value": done})
server = TCPServer(("127.0.0.1", 0), H); port = server.server_address[1]
sys.stdout.buffer.write(f"管理面板：http://127.0.0.1:{port}/?token=t\n".encode()); sys.stdout.flush()
server.serve_forever()
'''


class Service(Base):
    def setUp(self):
        super().setUp()
        (self.root / "panel.py").write_text(PANEL, "utf-8")
        self.log = self.root / "log"
        for patch in (mock.patch.object(algohone_service, "command", lambda: [sys.executable, str(self.root / "panel.py")]),
                      mock.patch.dict(os.environ, {"PANEL_LOG": str(self.log)})):
            patch.start()
            self.addCleanup(patch.stop)
        self.service = algohone_service.Service(self.root)
        self.addCleanup(self.service.close)
        self.quiet(algohone_service.sites, self.service, "school", "hoj", "https://oj.example.com/", "root")
        self.log.write_text("", "utf-8")

    def quiet(self, call, *args, **more):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            call(*args, **more)
        return out.getvalue()

    def sent(self):
        return self.log.read_text("utf-8")

    def publish(self, *dirs, password="right", **more):
        with mock.patch("getpass.getpass", lambda _: password):
            return self.quiet(algohone_service.publish, self.service, dirs, "school", **{"ask": lambda _: True, **more})

    def test_nothing_sent_without_consent(self):
        self.assertIn("已取消", self.publish("apple", ask=lambda _: False))
        self.assertNotIn("dryRun", self.sent())
        self.assertNotIn("sign-in", self.sent())
        # 有一道题预演不通过，就全部不发布
        with self.assertRaises(ClassroomError):
            self.publish("apple", "none")
        with self.assertRaises(ClassroomError):
            self.publish("apple", password="wrong")
        self.assertNotIn("dryRun", self.sent())

    def test_publish(self):
        said = self.publish("apple", "pear", pids=["P1", "P2"])
        self.assertIn("做完了", said)
        self.assertEqual(self.sent().count('"dryRun": false'), 2)
        self.assertEqual(self.sent().count('"hidden": true'), 4)
        with self.assertRaisesRegex(ClassroomError, "前面的 1 道已经发布"):
            self.publish("apple", "bad", "pear")
        with self.assertRaises(ClassroomError):
            self.publish("apple", "pear", pids=["P1"])

    def test_contest(self):
        with mock.patch("getpass.getpass", lambda _: "right"):
            said = self.quiet(algohone_service.contest, self.service, "模拟赛", "school", "2099-03-01T08:30", 3.5, "oi", ask=lambda _: True)
        self.assertIn("3.5 小时，OI 赛制，1 道题", said)
        self.assertIn('"id": "c1"', self.sent())
        for name, start in (("没有", "2099-03-01T08:30"), ("c1", "2020-03-01T08:30"), ("c1", "明天")):
            with self.assertRaises(ClassroomError):
                algohone_service.contest(self.service, name, "school", start, 3, "oi", ask=lambda _: True)

    def test_sites(self):
        self.assertIn("school：hoj，https://oj.example.com，root，还没有登录", self.quiet(algohone_service.sites, self.service))
        for more in (("school", "hoj", "https://x"), ("new", None, None)):
            with self.assertRaises(ClassroomError):
                algohone_service.sites(self.service, *more)

    def test_embed(self):
        self.assertFalse(self.service.embeds)
        with algohone_service.Service(self.root, origin="http://127.0.0.1:8123") as s:
            self.assertTrue(s.embeds)
            self.assertIn("token=", s.url)
            self.assertFalse(s._allows("http://127.0.0.1:81"))
        self.assertIsNotNone(s.process.poll())

    def test_start_fails(self):
        with self.assertRaisesRegex(ClassroomError, "boom"):
            algohone_service.Service(self.root, [sys.executable, "-c", "print('boom')"])
        with self.assertRaises(SystemExit):
            algohone.main(["sites", str(self.root / "none")])

    def test_plugins(self):
        def one(version):
            entry = {**next(p for p in plugins.CATALOG if p["id"] == "algohone"), "probe": lambda: version}
            return plugins.status([entry])[0]
        self.assertTrue(one("0.8.0")["ready"])
        self.assertTrue(one("0.10.0-beta.1")["ready"])
        self.assertIn("plugins install algohone", one(None)["help"])
        self.assertIn("现在是 0.7.9", one("0.7.9")["help"])
        self.assertFalse(plugins.status([p for p in plugins.CATALOG if p["id"] == "algogauge"])[0]["ready"])

    def test_output_through_pipe(self):
        """Windows 的管道默认不是 UTF-8，中文也要能写出来。"""
        r = subprocess.run([sys.executable, "-m", "algotrace", "plugins", "--json"], capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "cp1252", "AHO_HOME": str(self.root), "ALGOTRACE_HOME": str(self.root), "PATH": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.decode("utf-8"))[2]["name"], "算砚 AlgoHone")
