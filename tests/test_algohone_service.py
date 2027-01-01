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

# 代替算砚：panel 有同样的启动方式、令牌、Cookie 和来源检查，api 有同样的要求和回答（格式见算砚的 docs/api.md）
PANEL = r'''
import json, os, sys
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer  # HTTPServer 启动时会查主机名，有的电脑上很慢

def api(name, q):
    login, saved = q.pop("login", None), os.environ.get("SAVED")
    with open(os.environ["PANEL_LOG"], "a", encoding="utf-8") as f: f.write(json.dumps([name, q]) + "\n")
    def bad(error, message, **more): return {"ok": False, "error": error, "message": message, **more}
    token = os.environ.get("AHO_API_TOKEN")
    if token not in (None, "good"): return bad("token", "访问令牌不正确或已撤销")
    if token and name == "info": return bad("scope", "令牌只能用于别的文件夹")
    if name == "pick":
        full = q["groups"][0]["count"] == 1
        return {"ok": True, "problems": ["apple"], "groups": []} if full else bad("failed", "还差 1 道", problems=[], groups=[{"missing": 1}])
    links = [{"id": "school", "name": "学校", "oj": "hoj", "base": "https://oj.example.com", "user": "root", "signedIn": bool(saved), "rules": ["oi", "acm"], "places": True},
             {"id": "exam", "name": "机房", "oj": "syncoj", "base": "http://10.0.0.5:8000", "user": "", "signedIn": False, "rules": [], "places": True}]
    if name == "info": return {"ok": True, "operations": ["info", "publish"]}
    if name == "connections": return {"ok": True, "connections": links}
    if name == "contests": return {"ok": True, "contests": [{"id": "c1", "title": "模拟赛", "problems": ["apple"]}, {"id": "c2", "title": "同名", "problems": []}, {"id": "c3", "title": "同名", "problems": []}]}
    if login is None and saved != "good": return bad("login", "还没有登录")
    if login not in (None, {"password": "right"}, {"token": "right"}): return bad("login", "用户名或密码错误")
    if name == "places": return {"ok": True, "places": [{"id": 7, "name": "一班"}]}
    confirm, place = q.pop("confirm", None), {"id": 7, "name": "一班"} if q.get("place") else None
    if name == "create-contest":
        if confirm: return {"ok": True, "stage": "done", "message": "已创建比赛", "created": {"id": "1", "url": "x"}}
        return {"ok": True, "stage": "preview", "message": "", "confirm": "code", "title": "模拟赛", "place": place, "problems": [{"problem": "apple", "pid": "P1", "published": False}]}
    change = {"none": "blocked", "same": "same", "old": "update"}
    items = [{"problem": p, "change": change.get(p, "create"), "pid": None, "message": "原因", "changes": ["难度 2 变为 3"] if p == "old" else [], "warnings": []} for p in q["problems"]]
    shown = {"stage": "preview", "place": place, "items": items, "needs": ["running"] if q["connection"] == "exam" else []}
    if any(x["change"] == "blocked" for x in items): return bad("blocked", "不能发布", **shown, confirm=None)
    if all(x["change"] == "same" for x in items): return {"ok": True, "message": "线上与本地一致，不需要发布", **shown, "confirm": None}
    if not confirm: return {"ok": True, "message": "预演通过", **shown, "confirm": "code"}
    if confirm != "code" or q.get("accept", []) != shown["needs"]: return bad("changed", "确认码无效", **shown, confirm="code")
    done = [{**x, "pid": "P9", "status": "failed" if x["problem"] == "bad" else "same" if x["change"] == "same" else "ok"} for x in items]
    if any(x["status"] == "failed" for x in done): return bad("failed", "有题目没有发布", stage="done", items=done)
    return {"ok": True, "stage": "done", "message": "已发布到 学校", "items": done}

if sys.argv[1] == "api":
    if os.environ.get("OLD"): sys.exit(2)
    answer = {"api": 1, "message": "", **api(sys.argv[2], json.loads(sys.stdin.buffer.read() or b"{}"))}
    sys.stdout.buffer.write(json.dumps(answer, ensure_ascii=False).encode() + b"\n")
    sys.exit(0 if answer["ok"] else 1)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, code, **headers):
        self.send_response(code)
        for k, v in {"Content-Length": 0, **headers}.items(): self.send_header(k.replace("_", "-"), str(v))
        self.end_headers()
    def do_GET(self):
        if self.path == "/?token=t": return self.reply(303, Set_Cookie="aho=t; HttpOnly", Location="/")
        if self.headers["Cookie"] != "aho=t": return self.reply(401)
        if "AHO_API_TOKEN" in os.environ: return self.reply(500)
        self.reply(200, Content_Security_Policy="default-src 'self'; frame-ancestors " + os.environ.get("AHO_EMBED_ORIGIN", "'none'"))
server = TCPServer(("127.0.0.1", 0), H); port = server.server_address[1]
sys.stdout.buffer.write(f"管理面板：http://127.0.0.1:{port}/?token=t\n".encode()); sys.stdout.flush()
server.serve_forever()
'''


class Service(Base):
    def setUp(self):
        super().setUp()
        (self.root / "panel.py").write_text(PANEL, "utf-8")
        self.log = self.root / "log"
        self.log.write_text("", "utf-8")
        for patch in (mock.patch.object(algohone_service, "command", lambda: [sys.executable, str(self.root / "panel.py")]),
                      mock.patch.dict(os.environ, {"PANEL_LOG": str(self.log)})):
            patch.start()
            self.addCleanup(patch.stop)

    def quiet(self, call, *args, password="right", **more):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch("getpass.getpass", lambda _: password):
            call(*args, **more)
        return out.getvalue()

    def sent(self, name):
        return [q for n, q in map(json.loads, self.log.read_text("utf-8").splitlines()) if n == name]

    def publish(self, *dirs, site="school", **more):
        return self.quiet(algohone_service.publish, self.root, dirs, site, **{"ask": lambda _: True, **more})

    def test_nothing_sent_without_consent(self):
        self.assertIn("已取消", self.publish("apple", ask=lambda _: False))
        with self.assertRaisesRegex(ClassroomError, "未执行任何操作"):     # 有一道题不能发布，就全部不发布
            self.publish("apple", "none")
        for password, why in (("wrong", "密码错误"), ("", "未输入内容")):
            with self.assertRaisesRegex(ClassroomError, why):
                self.publish("apple", password=password)
        self.assertIn("不需要发布", self.publish("same"))
        self.assertFalse([q for q in self.sent("publish") if "confirm" in q])
        self.assertNotIn("right", self.log.read_text("utf-8"))

    def test_publish(self):
        said = self.publish("apple", "old", "same", place="7")
        for text in ("「一班」", "apple：新建，题号由 OJ 决定", "难度 2 变为 3", "same：无需发布", "apple：已发布，题号 P9"):
            self.assertIn(text, said)
        self.assertEqual(self.sent("publish")[-1], {"connection": "school", "problems": ["apple", "old", "same"], "place": 7, "confirm": "code"})
        with self.assertRaisesRegex(ClassroomError, "部分题目发布失败"):
            self.publish("apple", "bad")
        with self.assertRaisesRegex(ClassroomError, "现有连接：school、exam"):
            self.publish("apple", site="other")
        self.assertIn("场次正在进行", self.publish("apple", site="exam", place="7"))      # 算衡要写明同意

    def test_saved_login(self):
        ask = mock.Mock(return_value="right")
        for saved, times in (("good", 0), ("expired", 1)):      # 保存的登录失效时再问一次
            with mock.patch.dict(os.environ, {"SAVED": saved}), mock.patch("getpass.getpass", ask), contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(algohone_service.publish(self.root, ["apple"], "school", ask=lambda _: True))
            self.assertEqual(ask.call_count, times)

    def test_contest(self):
        def contest(name="模拟赛", site="school", start="2099-03-01T08:30", rule="oi", ok=True):
            return self.quiet(algohone_service.contest, self.root, name, site, start, 3.5, rule, ask=lambda _: ok)
        self.assertIn("已取消", contest(ok=False))
        said = contest()
        self.assertIn("3.5 小时，OI 赛制，1 道题", said)
        self.assertIn("P1 apple（无发布记录", said)
        self.assertEqual([q.get("confirm") for q in self.sent("create-contest")], [None, None, "code"])
        self.assertEqual(self.sent("create-contest")[0]["contest"], "c1")
        for more in ({"name": "没有"}, {"name": "同名"}, {"start": "2020-03-01T08:30"}, {"start": "明天"}, {"rule": "ioi"}, {"site": "exam"}):
            with self.subTest(more), self.assertRaises(ClassroomError):
                contest(**more)

    def test_sites(self):
        self.assertIn("school：hoj，https://oj.example.com，root，未登录", self.quiet(algohone_service.sites, self.root))
        self.assertIn("7：一班", self.quiet(algohone_service.sites, self.root, "school"))

    def test_bad_answers(self):
        self.assertEqual(algohone_service.operations(), ("info", "publish"))
        with mock.patch.dict(os.environ, {"OLD": "1"}), self.assertRaisesRegex(ClassroomError, "版本过低"):
            self.assertEqual(algohone_service.operations(), ())
            algohone_service.call(self.root, "info")
        with mock.patch.object(algohone_service, "command", lambda: [sys.executable, "-c", "print('x')"]), \
                self.assertRaisesRegex(ClassroomError, "无法解析"):
            algohone_service.call(self.root, "info")

    def test_token(self):
        with mock.patch.dict(os.environ, {"AHO_API_TOKEN": "good"}):
            self.assertIn("school", self.quiet(algohone_service.sites, self.root))
            # 问程序有哪些接口时不带令牌，免得把“令牌不能用在这里”当成版本过低
            self.assertEqual(algohone_service.operations(), ("info", "publish"))
            with algohone_service.Service(self.root, origin="http://127.0.0.1:8123") as s:
                self.assertTrue(s.embeds)
            self.assertTrue(algohone.pick(self.root, ["1:3-5:贪心", "1::堆"], "补 & 弱")["ok"])
            self.assertEqual(self.sent("pick"), [{"groups": [{"count": 1, "tags": ["贪心"], "min": 3, "max": 5}, {"count": 1, "tags": ["堆"]}],
                                                  "repeat": False, "save": "补 & 弱"}])
            self.assertEqual(algohone.pick(self.root, ["2:4:贪心"])["message"], "还差 1 道")
        self.assertEqual([algohone.group(f"1:{x}:a") for x in ("3", "4-", "-5")],
                         [{"count": 1, "tags": ["a"], **x} for x in ({"min": 3, "max": 3}, {"min": 4}, {"max": 5})])
        for wrong in ("old", ""):       # 空的令牌也算不对，不能当成没有设置
            with mock.patch.dict(os.environ, {"AHO_API_TOKEN": wrong}), self.assertRaisesRegex(ClassroomError, "访问令牌不正确"):
                self.quiet(algohone_service.sites, self.root)

    def test_embed(self):
        with algohone_service.Service(self.root) as s:
            self.assertFalse(s.embeds)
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
        def one(version, has=("info", "publish", "create-contest")):
            entry = {**next(p for p in plugins.CATALOG if p["id"] == "algohone"), "probe": lambda: version, "operations": lambda: has}
            return plugins.status([entry])[0]
        self.assertTrue(one("0.10.0")["ready"])
        self.assertTrue(one("0.10.0-beta.1")["ready"])
        self.assertIn("plugins install algohone", one(None)["help"])
        self.assertIn("当前版本为 0.7.9", one("0.7.9")["help"])
        # 测试版的版本号比正式版小，按实际有的接口判断
        self.assertEqual((one("0.10.0-beta.20270102")["missing"], one("0.10.0-beta.20270102")["help"]), ({}, ""))
        old = one("0.9.0", ())
        self.assertEqual((old["ready"], list(old["can"]), list(old["missing"])), (True, ["pick"], ["publish", "contest"]))
        self.assertIn("不支持发布题目、创建比赛", old["help"])
        self.assertTrue(plugins.status([p for p in plugins.CATALOG if p["id"] == "algogauge"])[0]["ready"])

    def test_output_through_pipe(self):
        """Windows 的管道默认不是 UTF-8，中文也要能写出来。"""
        r = subprocess.run([sys.executable, "-m", "algotrace", "plugins", "--json"], capture_output=True,
                           env={**os.environ, "PYTHONIOENCODING": "cp1252", "AHO_HOME": str(self.root), "ALGOTRACE_HOME": str(self.root), "PATH": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout.decode("utf-8"))[2]["name"], "算砚 AlgoHone")
