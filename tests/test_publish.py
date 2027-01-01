import json
import threading
import time
from http.server import HTTPServer
from unittest import mock

from algotrace import publish
from algotrace.algohone_service import Answer
from tests.test_algogauge import TOKEN, Fake
from tests.test_roster import Server

SITE = {"id": "school", "name": "校内", "oj": "hoj", "base": "http://oj", "user": "t", "signedIn": False, "rules": ["oi"], "places": True, "active": True}
DAY = {"start": "2099-03-01T08:30", "hours": 3, "rule": "oi"}


class Hone:
    """代替算砚的对外接口：要密码 right，先预演再凭确认码执行。"""

    def __init__(self):
        self.seen, self.plans, self.done, self.next, self.hold = [], {"contest-1": "教师的"}, [], [], None

    def __call__(self, root, name, request=None, **_):
        q = dict(request or {})
        self.seen.append((name, q))
        if name == "connections":
            return {"ok": True, "connections": [SITE]}
        if name == "contests":
            return {"ok": True, "contests": [{"id": k, "title": v} for k, v in self.plans.items()]}
        if name == "contest-save":
            self.plans[q["id"]] = q["title"]
            return {"ok": True}
        if name == "problems":
            return {"ok": True, "problems": [{"dir": d, "title": d.upper(), "difficulty": 3, "topics": ["栈"], "publications": []} for d in q["problems"]]}
        if name == "pick":
            self.fail("failed", groups=[{"problems": ["a"], "missing": 2, "skipped": {"used": 1}}])
        if (q.pop("login", None) or {}).get("password") != "right":
            self.fail("login", message="要登录")
        if name == "places":
            return {"ok": True, "places": [{"id": 7, "name": "一班"}]}
        confirm = q.pop("confirm", None)
        q.pop("accept", None)
        shown = {"items": [{"problem": "a", "change": "create", "pid": None}]} if name == "publish" else {"title": "周测", "problems": [{"pid": "P1", "problem": "a", "published": True}]}
        if self.next:
            self.fail(self.next.pop(0), confirm="c2", stage="preview", **shown)
        if not confirm:
            return {"ok": True, "stage": "preview", "confirm": "c1", "needs": [], **shown}
        if self.hold:
            self.hold.wait(5)
        self.done.append((name, q, confirm))
        return {"ok": True, "stage": "done", "message": "好了", **shown, "created": {"id": 5, "url": "http://oj/contest/5"}}

    @staticmethod
    def fail(code, **more):
        raise Answer({"ok": False, "error": code, **more})


class Publish(Server):
    def setUp(self):
        super().setUp()
        self.hone = Hone()
        for p in (mock.patch.object(publish.algohone_service, "call", self.hone),
                  mock.patch("algotrace.plugins.status", lambda: [{"id": "algohone", "ready": True, "version": "0.10.0", "installable": True, "own": None, "help": "", "can": {}}])):
            p.start()
            self.addCleanup(p.stop)
        self.web.desk.choose(str(self.root))

    def post(self, path, **v):
        return self.call("POST", "/api/" + path, v)

    def wait(self, key):
        for _ in range(300):
            j = self.call("GET", f"/api/works/job?id={key}")[1]
            if not j["running"]:
                return j
            time.sleep(.01)
        self.fail("没有做完")

    def run_job(self, path, **v):
        status, found = self.post(path, **v)
        self.assertEqual(status, 200, found)
        j = self.wait(found["job"])
        return j["result"] if not j["error"] else j["error"]

    def test_pick(self):
        v = self.run_job("works/pick", groups=[{"topic": "栈", "count": 3, "min": 1, "max": None}])
        self.assertEqual(self.hone.seen[0], ("pick", {"groups": [{"count": 3, "tags": ["栈"], "min": 1}]}))
        self.assertEqual((v[0]["missing"], v[0]["problems"][0]["title"]), (2, "A"))
        for bad in ([], "x", [{"count": 1}]):
            self.assertEqual(self.post("works/pick", groups=bad)[0], 400)

    def test_login_then_confirm(self):
        self.assertEqual(self.run_job("works/publish", site="school", problems=["a"])["state"], "login")
        v = self.run_job("works/publish", site="school", place="7", problems=["a"], password="right")
        self.assertEqual((v["state"], v["items"][0]["label"], self.hone.done), ("preview", "新建", []))
        self.assertEqual(self.run_job("works/confirm", code=v["code"])["state"], "done")
        self.assertEqual(self.hone.done, [("publish", {"connection": "school", "place": 7, "problems": ["a"]}, "c1")])
        self.assertEqual(self.post("works/confirm", code=v["code"])[0], 400)       # 只能用一次
        for bad in (None, "", 1, "x"):
            self.assertEqual(self.post("works/confirm", code=bad)[0], 400)
        everything = self.web.desk.path.read_text("utf-8") + json.dumps(self.web.works.jobs, ensure_ascii=False)
        self.assertNotIn("right", everything)
        self.assertEqual(self.run_job("works/places", site="school", password="right")["places"][0]["name"], "一班")

    def test_changed_is_shown_again(self):
        v = self.run_job("works/publish", site="school", problems=["a"], password="right")
        self.hone.next = ["changed"]
        again = self.run_job("works/confirm", code=v["code"])
        self.assertEqual((again["state"], again["changed"], self.hone.done), ("preview", True, []))
        self.assertEqual(self.run_job("works/confirm", code=again["code"])["state"], "done")
        self.assertEqual(self.hone.done[0][2], "c2")

    def test_contest(self):
        v = self.run_job("works/publish", site="school", problems=["a"], plan={"title": "周测", "id": "contest-1"}, password="right")
        self.assertEqual((v["plan"], self.hone.plans["contest-1"]), ("contest-2", "教师的"))      # 不改教师自己的比赛计划
        v = self.run_job("works/publish", site="school", problems=["b"], plan={"title": "周测二", "id": "contest-2"}, password="right")
        self.assertEqual((v["plan"], self.hone.plans["contest-2"]), ("contest-2", "周测二"))
        for bad in ({"start": "2001-01-01T08:00"}, {"start": ""}, {"hours": 0}, {"hours": "x"}):
            self.assertEqual(self.post("works/contest", site="school", plan="contest-2", **{**DAY, **bad})[0], 400)
        v = self.run_job("works/contest", site="school", plan="contest-2", key="g1/c/retest", password="right", **DAY)
        self.assertEqual(self.call("GET", "/api/works")[1]["made"], {})
        self.run_job("works/confirm", code=v["code"])
        self.assertEqual(self.call("GET", "/api/works")[1]["made"]["g1/c/retest"]["url"], "http://oj/contest/5")
        self.assertEqual(self.web.desk.folder(), str(self.root))        # 别的设置还在
        self.post("works/forget", key="g1/c/retest")
        self.assertEqual(self.call("GET", "/api/works")[1]["made"], {})

    def test_one_at_a_time_and_pages_stay_open(self):
        codes = []
        v = self.run_job("works/publish", site="school", problems=["a"], password="right")
        self.hone.hold = threading.Event()
        job = self.post("works/confirm", code=v["code"])[1]["job"]
        codes.append(self.run_job("works/publish", site="school", problems=["a"], password="right")["code"])
        self.assertEqual(self.call("GET", "/api/roster")[0], 200)       # 发布时别的页面照常能用
        self.assertEqual(self.post("works/confirm", code=codes[0])[0], 400)
        self.hone.hold.set()
        self.assertEqual(self.wait(job)["result"]["state"], "done")
        self.assertEqual(self.run_job("works/confirm", code=codes[0])["state"], "done")       # 没执行的那次，确认码还能用

    def test_gauge(self):
        Fake.gone, Fake.seen, Fake.integration, Fake.made, Fake.permissions, Fake.asks = set(), [], True, [], ["manage_contests"], []
        server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        url = f"http://127.0.0.1:{server.server_port}"
        self.assertIn("还没有连接", self.run_job("gauge/exams"))
        self.assertIn("令牌不对", self.run_job("gauge/connect", url=url, token="bad"))
        self.assertIsNone(self.run_job("gauge/connect", url=url, token=TOKEN, name="school"))
        self.assertTrue(self.call("GET", "/api/works")[1]["gauge"]["connected"])
        self.assertNotIn(TOKEN, self.web.desk.path.read_text("utf-8"))
        self.assertEqual([x["folder"] for x in self.run_job("gauge/exams")], [None, None])
        self.assertEqual(self.run_job("gauge/fetch", id=1)["contest"], "school-1")
        self.assertEqual(self.run_job("gauge/exams")[0]["folder"], "school-1")
        self.assertTrue((self.root / "school-1" / "report.html").exists())
        v = self.run_job("gauge/new", name="模拟考 1", key="k", **DAY)
        self.assertEqual((v["warnings"], Fake.made), (["算衡里已经有同名的场次"], []))
        Fake.asks = [("code", "confirmation_required")]
        v = self.run_job("works/confirm", code=v["code"])
        self.assertEqual((v["state"], v["changed"], v["warnings"], Fake.made), ("preview", True, ["影响：1"], []))
        self.assertEqual(self.run_job("works/confirm", code=v["code"])["state"], "done")
        self.assertEqual((Fake.made[0][1], self.call("GET", "/api/works")[1]["made"]["k"]["exam"]), ("code", 9))
        self.post("gauge/leave")
        self.assertFalse(self.call("GET", "/api/works")[1]["gauge"]["connected"])
