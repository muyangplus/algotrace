"""题目页：安装算砚，启动它的面板，把它的页面嵌进算迹。出题、验题、造数据都在算砚自己的页面里做。

data/problems.json   算砚的题目文件夹在哪里，以及 publish.py 记住的设置

安装和启动要花些时间，所以放在后台做，页面隔一会儿来问一次做到哪里。面板的网址带有令牌，只交给本机的页面，不写进文件或输出。
"""
import threading
from pathlib import Path

from . import algohone_install, algohone_service, plugins
from .busy import using
from .classroom import ClassroomError, read


class Desk:
    def __init__(self, root, origin=lambda: None):
        self.path, self.origin = Path(root) / "problems.json", origin
        self.lock, self.files, self.asking = threading.Lock(), threading.Lock(), threading.Lock()
        self.service, self.known, self.closed = None, None, False
        self.job = {"kind": None, "running": False, "lines": [], "error": ""}

    def saved(self):
        return read(self.path, {})

    def keep(self, change):
        """改记住的设置。change 收到现在的，返回新的。"""
        from .connect import dump
        with self.files:
            dump(self.path, change(self.saved()))

    def folder(self):
        return self.saved().get("folder") or ""

    def choose(self, text, create=False):
        folder = Path(str(text or "").strip().strip('"'))
        if not str(text or "").strip() or not folder.is_absolute():
            raise ClassroomError("请填写完整路径，例如 D:\\题目")
        if not folder.is_dir():
            if not create or folder.exists():
                raise ClassroomError(f"未找到文件夹 {folder}")
            try:
                folder.mkdir(parents=True)
            except OSError as e:
                raise ClassroomError(f"无法新建文件夹 {folder}：{e.strerror}") from None
        if str(folder) != self.folder():
            self.stop()
        self.keep(lambda d: {**d, "folder": str(folder)})

    def about(self):
        """算砚装了没有。查一次要启动算砚，所以记住结果，装好以后再查。"""
        with self.asking:       # 几个页面同时问时只查一次
            known = self.known = self.known or next(p for p in plugins.status() if p["id"] == "algohone")
        return {k: known[k] for k in ("ready", "version", "installable", "own", "help", "can")}

    def show(self, again=False):
        if again and not self.job["running"]:
            self.known = None
        alive = self.service and self.service.process.poll() is None
        return {"plugin": self.about(), "folder": self.folder(), "job": self.job,
                "page": {"url": self.service.url, "embeds": self.service.embeds} if alive else None}

    def start(self, kind, work):
        """在后台做一件事。正在做别的时不重复开始。"""
        with self.lock:
            if self.job["running"]:
                return
            job = self.job = {"kind": kind, "running": True, "lines": [], "error": ""}

        def run():
            try:
                with using("algohone"):
                    work(lambda text: job["lines"].append(str(text).strip()))
            except ClassroomError as e:
                job["error"] = str(e)
            except Exception as e:      # 后台出错也要让页面知道
                job["error"] = f"{type(e).__name__}：{e}"
            job["running"] = False
        threading.Thread(target=run, daemon=True).start()

    def install(self):
        def work(say):
            self.stop()
            algohone_install.install(say)
            self.known = None
        self.start("install", work)

    def open(self):
        folder = self.folder()
        if not folder:
            raise ClassroomError("请先选择题目文件夹")

        def work(say):
            self.stop()
            say("正在启动算砚")
            service = algohone_service.Service(folder, origin=self.origin())
            self.service = service
            if self.closed:
                self.stop()
        self.start("open", work)

    def stop(self):
        service, self.service = self.service, None
        if service:
            service.close()

    def close(self):
        self.closed = True
        self.stop()


def routes(web):
    desk = web.desk

    @web.route("GET", "/api/problems", lock=False)
    def show(query):
        return desk.show(query.get("again") == "1")

    @web.route("POST", "/api/problems/install", lock=False)
    def install(v):
        desk.install()
        return {"ok": True}

    @web.route("POST", "/api/problems/folder", lock=False)
    def folder(v):
        desk.choose(v.get("path"), bool(v.get("create")))
        return {"ok": True}

    @web.route("POST", "/api/problems/open", lock=False)
    def start(v):
        desk.open()
        return {"ok": True}
