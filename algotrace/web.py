"""平台的本机服务：各模块把自己的接口登记进来，页面只通过接口取数据。

页面还没有写，所以没有启动命令。加接口：

    @web.route("GET", "/api/某功能")
    def 某功能(query): ...      # GET 收到地址里的参数，POST 收到 JSON 对象；返回能转成 JSON 的值

学生姓名只在 names=1 时返回，只在本机显示。
"""
import secrets
import threading
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from . import classroom
from .classroom import ClassroomError
from .local import LocalHandler
from .roster import KINDS, Roster


class Web:
    def __init__(self, root, today=lambda: date.today().isoformat()):
        self.root, self.today = Path(root), today
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()        # 读文件、改、写回要连着做完
        self.routes = {}
        roster_routes(self)

    def route(self, method, path):
        def add(f):
            if (method, path) in self.routes:
                raise ValueError(f"{method} {path} 已经有了")
            self.routes[method, path] = f
            return f
        return add

    def handler(web):
        class Handler(LocalHandler):
            token = web.token

            def answer(self, method, value):
                f = web.routes.get((method, urlsplit(self.path).path))
                if not f:
                    return self.send("没有这个接口", "text/plain", 404)
                try:
                    with web.lock:
                        result = f(value)
                except ClassroomError as e:
                    return self.send({"error": str(e)}, status=400)
                self.send(result)

            def do_GET(self):
                if self.allowed():
                    self.answer("GET", dict(parse_qsl(urlsplit(self.path).query)))

            def do_POST(self):
                if self.allowed():
                    value = self.body()
                    if value is not None:
                        self.answer("POST", value)
        return Handler

    def server(self, port=0):
        server = ThreadingHTTPServer(("127.0.0.1", port), self.handler())
        server.daemon_threads = True
        return server


def roster_routes(web):
    root = web.root

    def chosen(v):
        """请求里的成员变动。学生必须是已有的编号。"""
        students = v.get("students")
        if not isinstance(students, list) or not all(isinstance(s, str) for s in students):
            raise ClassroomError("没有选学生")
        people = classroom.register(root)
        for s in students:
            people.find(s)
        return students, v.get("day") or web.today(), v.get("to") or None, v.get("leave") or None

    @web.route("GET", "/api/roster")
    def show(query):
        roster, people, today = Roster(root), classroom.register(root), web.today()
        last = roster.changes[-1] if roster.changes else None
        return {"today": today, "kinds": KINDS, "students": [p["id"] for p in people.list],
                "names": classroom.names(root, people) if query.get("names") == "1" else {},
                "groups": [{**g, "students": roster.at(g["id"], today)} for g in roster.groups],
                "members": roster.history(), "undo": last and {"id": last["id"], "text": last["text"]}}

    @web.route("POST", "/api/roster/group")
    def group(v):
        roster = Roster(root)
        if v.get("remove"):
            roster.remove_group(v.get("id"))
            g = None
        else:
            g = roster.rename_group(v["id"], v.get("name")) if v.get("id") else roster.add_group(v.get("name"), v.get("kind"))
        roster.save()
        return {"group": g}

    @web.route("POST", "/api/roster/plan")
    def plan(v):
        roster = Roster(root)
        found = roster.plan(*chosen(v))
        return {**found, "lines": roster.describe(found)}

    @web.route("POST", "/api/roster/move")
    def move(v):
        roster = Roster(root)
        change = roster.move(*chosen(v))
        roster.save()
        return {"change": change}

    @web.route("POST", "/api/roster/undo")
    def undo(v):
        roster = Roster(root)
        change = roster.undo(v.get("change"))
        roster.save()
        return {"change": change}
