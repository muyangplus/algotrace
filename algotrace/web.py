"""python -m algotrace web [data]：算迹的网页。只在本机 127.0.0.1 上打开，别的电脑打不开。

页面在 pages/ 里，只通过接口取数据。各模块把自己的接口登记进来，现有的在 routes.py：

    @web.route("GET", "/api/某功能")
    def 某功能(query): ...      # GET 收到地址里的参数，POST 收到 JSON 对象；返回能转成 JSON 的值

学生姓名只在 names=1 时返回，只在本机显示。
"""
import argparse
import contextlib
import os
import secrets
import signal
import sys
import threading
import traceback
import webbrowser
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from . import classroom, personal, plans, problems, publish, review, routes
from .classroom import ClassroomError
from .local import POLICY
from .engines import Way
from .studio import ReviewHandler, Studio

REVIEW_POLICY = POLICY.replace("frame-ancestors 'none'", "frame-ancestors 'self'")
PAGES = Path(__file__).with_name("pages")
FILES = {"/": ("app.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/works.js": ("works.js", "text/javascript"), "/me.js": ("me.js", "text/javascript"), "/app.css": ("app.css", "text/css")}


class Web:
    def __init__(self, root, today=lambda: date.today().isoformat()):
        self.root, self.today = Path(root), today
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()        # 读文件、改、写回要连着做完
        self.routes, self.free = {}, set()
        self.way = Way(path=self.root / "private" / "engine.json")
        self.port = None
        self.desk = problems.Desk(self.root, lambda: f"http://127.0.0.1:{self.port}")
        routes.register(self)
        problems.routes(self)
        self.works = publish.Works(self)
        publish.routes(self)
        personal.routes(self)

    def route(self, method, path, lock=True):
        """登记一个接口。lock=False 的不占用 web.lock，用在要等别的程序的接口上，免得其他页面跟着等；它读写数据文件时自己加锁。"""
        def add(f):
            if (method, path) in self.routes:
                raise ValueError(f"{method} {path} 已经有了")
            self.routes[method, path] = f
            if not lock:
                self.free.add((method, path))
            return f
        return add

    def studio(self, contest):
        """一场比赛的代码讲评；没有代码，或者还没到能讲评的时候，返回 None。"""
        with self.lock:
            if contest not in {f.name for _, f in classroom.traces(self.root)} or not plans.files(self.root, contest) or review.locked(self.root / contest):
                return None
            owner, folder = classroom.register(self.root).owner, self.root / contest
            people = {local: owner[a] for local, a in classroom.accounts(folder).items() if a in owner}
            for local in {s.name.split("-")[0] for s in (folder / "code").glob("S*")} - set(people):
                people[local] = owner.get((contest, local), local)
            return Studio(folder, self.way, self.token, people,
                          "仅包含本人的代码，姓名不发送给模型" if personal.Me(self.root).on else None)

    def handler(web):
        class Handler(ReviewHandler):
            token = web.token
            limit = 200000
            policy = ("default-src 'none'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; "
                      "frame-src 'self' http://127.0.0.1:*; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")

            def answer(self, method, value):
                key = method, urlsplit(self.path).path
                f = web.routes.get(key)
                if not f:
                    return self.send("未找到该接口", "text/plain", 404)
                try:
                    with contextlib.nullcontext() if key in web.free else web.lock:
                        result = f(value)
                except ClassroomError as e:
                    return self.send({"error": str(e)}, status=400)
                except Exception as e:      # 没料到的错也要回答，否则页面会以为算迹关掉了
                    traceback.print_exc()
                    return self.send({"error": f"程序出错：{type(e).__name__} {e}"}, status=500)
                self.send(result)

            def review(self):
                """-> (讲评, 里面的路径, 前缀)；地址是 /review/<比赛>/…"""
                _, _, contest, rest = urlsplit(self.path).path.split("/", 3)
                studio = web.studio(unquote(contest))
                if studio:
                    return studio, "/" + rest, f"/review/{contest}"
                self.send("该比赛无可讲评的代码", "text/plain", 404)

            def do_GET(self):
                url = urlsplit(self.path)
                if url.path.startswith("/review/") and url.path.count("/") > 2:
                    page = url.path.count("/") == 3 and url.path.endswith("/")
                    found = self.allowed(page) and self.review()
                    if found:
                        if page:
                            self.policy = REVIEW_POLICY
                        self.review_get(*found[:2], url.query, found[2])
                    return
                file = FILES.get(urlsplit(self.path).path)
                if file:
                    if self.allowed(True):
                        self.send((PAGES / file[0]).read_text("utf-8").replace("/*TOKEN*/", web.token if file[0] == "app.html" else ""), file[1])
                elif self.allowed():
                    self.answer("GET", dict(parse_qsl(urlsplit(self.path).query)))

            def do_POST(self):
                if self.allowed():
                    value = self.body()
                    if value is None:
                        return
                    path = urlsplit(self.path).path
                    if path.startswith("/review/") and path.count("/") > 2:
                        found = self.review()
                        if found:
                            self.review_post(*found[:2], value)
                    else:
                        self.answer("POST", value)
        return Handler

    def server(self, port=0):
        server = ThreadingHTTPServer(("127.0.0.1", port), self.handler())
        server.daemon_threads = True
        self.port = server.server_address[1]
        return server


def on_close(stop):
    """关掉命令行窗口时也收尾，不留下还在运行的算砚。"""
    if os.name == "nt":
        import ctypes
        kind = ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
        on_close.keep = kind(lambda event: stop() or 0)      # 要一直留着，系统会回来调用
        ctypes.windll.kernel32.SetConsoleCtrlHandler(on_close.keep, True)
    else:
        for name in (signal.SIGHUP, signal.SIGTERM):
            signal.signal(name, lambda *_: sys.exit())


def main(argv):
    ap = argparse.ArgumentParser(prog="algotrace web", description="在浏览器中使用算迹，仅限本机访问")
    ap.add_argument("root", nargs="?", default="data", help="connect 存放比赛的文件夹，默认 data")
    ap.add_argument("--port", type=int, default=0, help="网页的端口，默认自动选择")
    ap.add_argument("--no-open", action="store_true", help="不自动打开浏览器")
    args = ap.parse_args(argv)
    web = Web(args.root)
    server = web.server(args.port)
    on_close(web.desk.close)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"算迹：{url}\n关闭此窗口即可结束。", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        web.desk.close()
