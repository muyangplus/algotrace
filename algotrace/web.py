"""python -m algotrace web [data]：算迹的网页。只在本机 127.0.0.1 上打开，别的电脑打不开。

页面在 pages/ 里，只通过接口取数据。各模块把自己的接口登记进来，现有的在 routes.py：

    @web.route("GET", "/api/某功能")
    def 某功能(query): ...      # GET 收到地址里的参数，POST 收到 JSON 对象；返回能转成 JSON 的值

学生姓名只在 names=1 时返回，只在本机显示；用 --no-names 启动时不返回。
"""
import argparse
import contextlib
import os
import re
import secrets
import signal
import subprocess
import sys
import threading
import traceback
import webbrowser
from datetime import date
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

from . import classroom, personal, plans, problems, publish, review, routes, swap, update, vault
from .busy import using
from .classroom import ClassroomError
from .engines import Way
from .studio import ReviewHandler, Studio

EMBED = "ALGOTRACE_EMBED_ORIGIN"


def embedder(value):
    """允许嵌入算迹的网页，由启动算迹的程序用环境变量给出。

    只接受本机的 http://127.0.0.1:<端口>，防止别的网站嵌入后诱导点击。不合格时按没有设置处理，仍然禁止嵌入。
    """
    m = re.fullmatch(r"http://127\.0\.0\.1:([1-9][0-9]{0,4})", value or "")
    return value if m and int(m[1]) < 65536 else ""


class Web:
    def __init__(self, root, today=lambda: date.today().isoformat(), names=True, embed="", updater=None):
        self.updater = updater or update.Updater()
        self.root, self.today, self.names, self.embed = Path(root), today, names, embedder(embed)
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()        # 读文件、改、写回要连着做完
        self.routes, self.free = {}, set()
        self.vault = vault.Vault(self.root)
        self.way = Way(path=self.root / "private" / "engine.json", vault=self.vault)
        self.forget = [self.way.forget]     # 删除保存的密码后，内存中的也去掉
        self.port = None
        self.desk = problems.Desk(self.root, lambda: f"http://127.0.0.1:{self.port}")
        routes.register(self)
        problems.routes(self)
        self.works = publish.Works(self)
        publish.routes(self)
        personal.routes(self)
        vault.routes(self)
        update.routes(self)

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
            policy = ("default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; connect-src 'self'; img-src data:; "
                      f"frame-src http://127.0.0.1:*; frame-ancestors {web.embed or chr(39) + 'none' + chr(39)}; base-uri 'none'; form-action 'none'")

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
                """-> (讲评, 里面的路径)；地址是 /review/<比赛>/api/…"""
                _, _, contest, rest = urlsplit(self.path).path.split("/", 3)
                studio = web.studio(unquote(contest))
                if studio:
                    return studio, "/" + rest
                self.send("该比赛无可讲评的代码", "text/plain", 404)

            def do_GET(self):
                url = urlsplit(self.path)
                if self.page(url.path, **{"algotrace-embed": web.embed}):
                    return
                if not self.allowed():
                    return
                if url.path.startswith("/review/") and url.path.count("/") > 2:
                    found = self.review()
                    if found:
                        self.review_get(*found, url.query)
                else:
                    self.answer("GET", dict(parse_qsl(url.query)))

            def do_POST(self):
                if self.allowed():
                    value = self.body()
                    if value is None:
                        return
                    path = urlsplit(self.path).path
                    if path.startswith("/review/") and path.count("/") > 2:
                        found = self.review()
                        if found:
                            self.review_post(*found, value)
                    else:
                        self.answer("POST", value)
        return Handler

    def server(self, port=0):
        server = ThreadingHTTPServer(("127.0.0.1", port), self.handler())
        server.daemon_threads = True
        self.port = server.server_address[1]
        return server


def claim(root):
    """占用数据文件夹。两个算迹同时写同一批文件会互相覆盖，所以后打开的不能启动。返回的文件要一直开着，程序结束时系统自动解除。"""
    return swap.hold(Path(root) / "private" / "web.lock")


def reopen(args, port):
    """更新后用新版本重新打开，网址不变。Windows 不能原地换成新程序，由当前进程等待新进程结束，命令行窗口因此保持打开。"""
    command = [sys.executable, str(Path(__file__).with_name("start.py")), "web", str(Path(args.root).resolve()), "--port", str(port), "--no-open", *(["--no-names"] if args.no_names else [])]
    print("正在重新启动算迹", flush=True)
    if os.name != "nt":
        os.execv(sys.executable, command)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    sys.exit(subprocess.call(command))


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
    ap.add_argument("--no-names", action="store_true", help="页面上不提供学生姓名，仅显示编号")
    ap.add_argument("--stop-with-input", action="store_true", help="标准输入关闭时结束，供启动算迹的程序使用")
    args = ap.parse_args(argv)
    held = claim(args.root)
    if not held:
        sys.exit("[错误] 该数据文件夹已在另一个算迹网页或 DeepSeek Harness 插件中打开。请使用已打开的页面，或先将其关闭。")
    embed = os.environ.get(EMBED)
    if embed and not embedder(embed):
        print(f"[警告] {EMBED} 应为 http://127.0.0.1:<端口>，已忽略，算迹不能嵌入其他网页。", file=sys.stderr)
    again = threading.Event()

    def restart():
        again.set()
        threading.Timer(.3, server.shutdown).start()        # 先让页面收到回答
    # 由其他程序启动时，那个程序记着原来的令牌，不能自行重新启动
    updater = update.Updater(restart=None if args.stop_with_input else restart)
    web = Web(args.root, names=not args.no_names, embed=embed, updater=updater)
    server = web.server(args.port)
    on_close(web.desk.close)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"算迹：{url}\n关闭此窗口即可结束。", flush=True)
    if not args.no_open:
        webbrowser.open(url)
    if args.stop_with_input:
        # 启动算迹的程序无论怎样结束，输入都会关闭
        threading.Thread(target=lambda: (sys.stdin.buffer.read(), server.shutdown()), daemon=True).start()
    updater.start()
    try:
        with using("web"):
            server.serve_forever()
    except KeyboardInterrupt:
        again.clear()
    finally:
        web.desk.close()
        held.close()
        server.server_close()
    if again.is_set():
        reopen(args, url.rstrip("/").rsplit(":", 1)[1])
