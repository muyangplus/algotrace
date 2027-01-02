"""自动更新：查询、下载、核对、替换、中断后恢复，以及网页重新启动。"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib import request

from algotrace import __version__, busy, swap, update
from algotrace.classroom import ClassroomError
from algotrace.update import Updater
from algotrace.web import Web

REPO = Path(__file__).resolve().parent.parent
NEW = "99.1.0"


def program(folder, version, **extra):
    """一份可以运行的算迹，不含文档和测试。"""
    shutil.copytree(REPO / "algotrace", folder / "algotrace", ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "README.md").write_text("说明 " + version, "utf-8")
    p = folder / "algotrace" / "__init__.py"
    p.write_text(re.sub(r'__version__ = "[^"]+"', f'__version__ = "{version}"', p.read_text("utf-8")), "utf-8")
    for name, text in extra.items():
        (folder / name).write_text(text, "utf-8")
    return folder


def pack(folder, version=NEW):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.write(f, f"algotrace-{version}/{f.relative_to(folder).as_posix()}")
    return out.getvalue()


class GitHub:
    """模拟的 GitHub 接口、下载地址和镜像。"""

    def __init__(self, test, data, version=NEW):
        self.data, self.served, self.hits = data, {}, []
        gh = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                gh.hits.append(self.path)
                name = self.path.split("/")[1]
                body = json.dumps(gh.releases).encode() if name == "api" else gh.served.get(name, gh.data if name == "file" else None)
                self.send_response(404 if body is None else 200)
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                with contextlib.suppress(OSError):
                    self.wfile.write(body or b"")
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        test.addCleanup(server.server_close)
        test.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"
        self.releases = [self.release(version, data), self.release("0.0.1"), {**self.release("100.0.0"), "prerelease": True}, {**self.release("1.0.0"), "tag_name": "nightly"}]

    def release(self, version, data=None):
        return {"tag_name": "v" + version, "draft": False, "prerelease": False, "body": f"### 新增\n\n- {version} 的改动", "assets": [] if data is None else [
            {"name": f"algotrace-{version}.zip", "digest": "sha256:" + hashlib.sha256(data).hexdigest(), "size": len(data), "browser_download_url": self.url + "/file"}]}


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(**({"ignore_cleanup_errors": True} if sys.version_info >= (3, 10) else {}))
        self.addCleanup(d.cleanup)
        self.tmp = Path(d.name).resolve()
        self.old = program(self.tmp / "old", "0.3.0", **{"我的笔记.txt": "不要动"})
        (self.old / "data" / "private").mkdir(parents=True)
        (self.old / "data" / "roster.json").write_text("学生", "utf-8")
        self.u = Updater(self.old)
        self.u.lines_url = "http://127.0.0.1:9/"
        for p in (mock.patch.object(update, "__version__", "0.3.0"), mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        for k in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy"):
            os.environ.pop(k, None)

    def release(self, **extra):
        new = program(self.tmp / "new", NEW, **{"新文件.md": "新", **extra})
        self.gh = GitHub(self, pack(new))
        self.u.api = self.gh.url + "/api"
        return new

    def files(self):
        return {f.relative_to(self.old).as_posix(): f.read_bytes() for f in self.old.rglob("*")
                if f.is_file() and "__pycache__" not in f.parts and ".update" not in f.parts}

    def fails(self, text, f, *args):
        with self.assertRaises(ClassroomError) as e:
            f(*args)
        self.assertIn(text, str(e.exception))


class Zip(Base):
    def test_updates_and_keeps_everything_else(self):
        self.release()
        self.assertFalse(self.u.state()["available"])
        self.u.check()
        s = self.u.state()
        self.assertEqual((s["latest"], s["installable"], s["ask"], s["restart"], [n["version"] for n in s["notes"]]), (NEW, True, True, False, [NEW]))
        self.u.install(NEW)
        s = self.u.state()
        self.assertEqual((s["installed"], s["restart"], s["available"], s["last"]["from"], s["last"]["to"]), (NEW, True, False, "0.3.0", NEW))
        now = self.files()
        self.assertEqual((now["README.md"].decode(), now["新文件.md"].decode(), now["我的笔记.txt"].decode(), now["data/roster.json"].decode()), ("说明 " + NEW, "新", "不要动", "学生"))
        self.assertFalse((self.old / ".update" / "pending.json").exists())
        # 下一版不再有的文件会删除，使用者自己的文件仍然不动
        newer = program(self.tmp / "newer", "99.2.0")
        data = pack(newer, "99.2.0")
        self.gh.data, self.gh.releases = data, [self.gh.release("99.2.0", data)]
        self.u.check()
        self.u.install()
        self.assertNotIn("新文件.md", self.files())
        self.assertIn("我的笔记.txt", self.files())

    def test_wrong_content_is_refused(self):
        self.release()
        before = self.files()
        self.u.check()
        self.gh.data = self.gh.data[:-1] + b"x"
        self.fails("校验值不一致", self.u.install)
        self.assertIn("校验值不一致", self.u.state()["error"])
        self.assertEqual(self.files(), before)

    def test_mirrors(self):
        """从镜像下载时，仍按 GitHub 提供的 SHA-256 核对；内容不对时换下一条线路。"""
        self.release()
        self.u.check()
        ways = [("坏镜像", self.gh.url + "/bad"), ("好镜像", self.gh.url + "/file")]
        self.gh.served["bad"] = b"PK" + b"x" * 1000
        with mock.patch.object(Updater, "ways", lambda *a: ways):
            self.u.install()
        self.assertEqual(self.u.installed(), NEW)

    def test_ways(self):
        url, speeds = "https://github.com/a/b.zip", {"https://github.com/a/b.zip": 70, "https://ghfast.top/https://github.com/a/b.zip": 100, "https://ghproxy.net/https://github.com/a/b.zip": 300}
        with mock.patch.object(Updater, "speed", lambda _, u: speeds.get(u, 0)):
            names = [n for n, _ in self.u.ways(url, "auto")]
            self.assertEqual(names, ["ghproxy.net", "ghfast.top", "GitHub", "gh-proxy.com"])
            speeds[url] = 250
            self.assertEqual(self.u.ways(url, "auto")[0][0], "GitHub")
        self.assertEqual(self.u.ways(url, "ghfast.top"), [("ghfast.top", "https://ghfast.top/" + url)])
        self.assertEqual(self.u.ways(url, "direct"), [("GitHub", url)])
        with self.assertRaises(ClassroomError):
            self.u.ways(url, "gone")
        for bad in ("http://a.com/{url}", "https://a.com/x", "https://u@a.com/{url}", "https://a.com:1/{url}"):
            text = json.loads(update.BUILT_IN.read_text("utf-8"))
            text["sources"][0]["mirrors"][0]["urls"]["release"] = bad
            self.assertEqual(len(update.parse_lines(json.dumps(text))[1]), 2, bad)

    def test_broken_version_is_not_installed(self):
        new = program(self.tmp / "new", NEW)
        (new / "algotrace" / "web.py").write_text("import 没有这个模块\n", "utf-8")
        self.gh = GitHub(self, pack(new))
        self.u.api, before = self.gh.url + "/api", self.files()
        self.u.check()
        self.fails("无法在本机运行", self.u.install)
        self.assertEqual(self.files(), before)

    def test_strange_paths(self):
        for name in (f"algotrace-{NEW}/../x", f"algotrace-{NEW}/data/x", f"algotrace-{NEW}/Data./x", "other/x", f"algotrace-{NEW}/a\\..\\x", f"algotrace-{NEW}/C:x", f"algotrace-{NEW}/.git/hooks/x"):
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w") as z:
                z.writestr("x", b"")
                z.infolist()[0].filename = name
            self.fails("异常的文件路径", self.u.unpack, out.getvalue(), NEW)

    def test_failure_halfway_restores(self):
        self.release()
        self.u.check()
        before, real, count = self.files(), swap.put, [0]

        def put(source, to):
            count[0] += 1
            if count[0] == 5:
                raise PermissionError(13, "文件正在使用", str(to))
            real(source, to)
        for f in sorted((self.tmp / "new" / "algotrace").glob("*.py"))[:8]:       # 多改几个文件
            f.write_text(f.read_text("utf-8") + "\n# 新\n", "utf-8")
        data = pack(self.tmp / "new")
        self.gh.data, self.gh.releases = data, [self.gh.release(NEW, data)]
        self.u.check()
        with mock.patch.object(swap, "put", put):
            self.fails("仍为原有版本", self.u.install)
        self.assertGreater(count[0], 5)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.u.installed(), "0.3.0")

    def test_killed_halfway_recovers_at_next_start(self):
        """替换到任何一步时断电，下次启动都恢复为原有版本。"""
        new = self.release()
        for f in sorted((new / "algotrace").glob("*.py"))[:3]:
            f.write_text(f.read_text("utf-8") + "\n# 新\n", "utf-8")
        before, real = self.files(), swap.put
        names = [f.relative_to(new).as_posix() for f in new.rglob("*") if f.is_file()]
        for stop in (1, 3, 99):
            shutil.copytree(new, self.old / ".update" / "new", dirs_exist_ok=True)
            count = [0]

            def put(source, to):
                count[0] += 1
                if count[0] == stop:
                    raise KeyboardInterrupt
                real(source, to)
            with mock.patch.object(swap, "put", put), contextlib.suppress(KeyboardInterrupt):
                swap.swap(self.old, names)
            if stop > 1:
                self.assertNotEqual(self.files(), before)
            r = subprocess.run([sys.executable, str(self.old / "algotrace" / "start.py"), "--version"], capture_output=True, env={**os.environ, "PYTHONUTF8": "1"})
            self.assertIn("已恢复到原有版本", r.stderr.decode(), stop)
            self.assertEqual(self.files(), before, stop)
        r = subprocess.run([sys.executable, str(self.old / "algotrace" / "start.py"), "--version"], capture_output=True, env={**os.environ, "PYTHONUTF8": "1"})
        self.assertEqual((r.stdout.decode().strip(), r.stderr), ("算迹 0.3.0", b""))

    def test_tasks_block_updates(self):
        self.release()
        self.u.check()
        with busy.using("review", self.old):
            self.assertEqual(self.u.state()["tasks"], ["讲评代码"])
            self.fails("正在进行：讲评代码", self.u.install)
        self.assertEqual(self.u.state()["tasks"], [])
        held = swap.hold(self.old / ".update" / "lock")
        self.fails("正在检查或安装", self.u.install)
        held.close()
        (self.old / ".update" / "running" / "review.1.abc").write_text("")     # 意外结束的程序留下的
        self.u.install()

    def test_background(self):
        """网页打开时只检查；没有打开时，MCP 服务在后台安装。关闭后不联网。"""
        self.release()
        self.u.configure(check=False)
        self.u.automatic(True)
        self.assertEqual(self.gh.hits, [])
        self.u.configure(check=True)
        self.u.automatic()
        self.assertEqual((self.u.installed(), self.gh.hits), ("0.3.0", ["/api"]))
        with busy.using("web", self.old):
            self.u.automatic(True)
        self.u.configure(auto=False)
        self.assertFalse(self.u.state()["ask"])
        self.u.automatic(True)
        self.assertEqual((self.u.installed(), self.gh.hits), ("0.3.0", ["/api"]))
        self.u.configure(auto=True)
        self.u.automatic(True)
        self.assertEqual(self.u.installed(), NEW)

    def test_later_settings_and_errors(self):
        self.release()
        self.u.check()
        self.u.postpone()
        self.assertFalse(self.u.state()["ask"])
        with mock.patch.object(time, "time", lambda t=time.time(): t + 2 * 86400):
            self.assertTrue(self.u.state()["ask"])
        for bad in ({"mirror": "x"}, {"proxy": "127.0.0.1"}, {"proxy": "socks5://127.0.0.1:1"}, {"check": "on"}, {"other": 1}):
            with self.assertRaises(ClassroomError):
                self.u.configure(**bad)
        self.u.configure(proxy=" http://127.0.0.1:9 ", mirror="ghfast.top")
        self.assertEqual((self.u.settings()["proxy"], self.u.settings()["mirror"]), ("http://127.0.0.1:9", "ghfast.top"))
        self.fails("无法从 GitHub 查询", self.u.check)
        self.assertEqual(self.u.state()["latest"], NEW)     # 保留上次的结果
        self.u.configure(proxy="")
        self.fails("请重新确认", self.u.install, "99.0.0")
        self.gh.releases = {"message": "x"}
        self.fails("无法解析", self.u.check)

    def test_no_package(self):
        self.release()
        self.gh.releases[0]["assets"] = []
        self.u.check()
        s = self.u.state()
        self.assertEqual((s["available"], s["installable"], s["ask"]), (True, False, False))
        self.assertIn("releases/latest", s["manual"])
        self.fails("未提供更新包", self.u.install)

    def test_order(self):
        L = ["0.2.1", "0.3.0.dev0", "0.3.0", "0.3.1", "0.10.0"]
        self.assertEqual(sorted(reversed(L), key=update.order), L)
        self.assertGreater(update.order(__version__), update.order("0.2.1"))


@unittest.skipUnless(shutil.which("git"), "需要 git")
class Git(Base):
    def git(self, folder, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.autocrlf=false", *args], cwd=folder, check=True, capture_output=True).stdout.decode().strip()

    def setUp(self):
        super().setUp()
        origin = self.tmp / "origin"
        shutil.copytree(self.old, origin, ignore=shutil.ignore_patterns("data", ".update", "__pycache__"))
        (origin / ".gitignore").write_text("/data/\n/.update/\n__pycache__/\n")
        self.git(origin, "init", "-b", "main")
        self.git(origin, "add", ".")
        self.git(origin, "commit", "-m", "1")
        shutil.rmtree(self.old)
        self.git(self.tmp, "clone", str(origin), str(self.old))
        (self.old / "data").mkdir()
        (self.old / "data" / "roster.json").write_text("学生", "utf-8")
        program_ = origin / "algotrace" / "__init__.py"
        program_.write_text(program_.read_text("utf-8").replace('"0.3.0"', f'"{NEW}"'), "utf-8")
        self.git(origin, "commit", "-am", "2")
        self.git(origin, "tag", "v" + NEW)
        self.gh = GitHub(self, b"")
        self.gh.releases[0]["assets"] = []
        self.u.api = self.gh.url + "/api"
        self.u.check()

    def test_fast_forward(self):
        self.assertTrue(self.u.state()["installable"])
        self.u.automatic(True)
        self.assertEqual(self.u.installed(), "0.3.0")       # 后台不改动克隆的程序
        self.u.install()
        self.assertEqual((self.u.installed(), self.git(self.old, "status", "--porcelain"), self.git(self.old, "branch", "--show-current")), (NEW, "", "main"))
        self.assertTrue((self.old / "data" / "roster.json").exists())

    def test_local_changes_are_kept(self):
        readme = self.old / "README.md"
        readme.write_text("我的改动", "utf-8")
        self.fails("未提交的改动", self.u.install)
        self.assertEqual((readme.read_text("utf-8"), self.u.installed()), ("我的改动", "0.3.0"))
        self.git(self.old, "commit", "-am", "3")
        head = self.git(self.old, "rev-parse", "HEAD")
        self.fails("自行合并", self.u.install)
        self.assertEqual(self.git(self.old, "rev-parse", "HEAD"), head)
        self.git(self.old, "checkout", "-b", "mine")
        self.assertFalse(self.u.state()["ask"])
        self.fails("不在 main 分支", self.u.install)


class Page(Base):
    def test_routes(self):
        self.release()
        web = Web(self.old / "data", updater=self.u)
        post, get = web.routes["POST", "/api/update"], web.routes["GET", "/api/update"]
        self.assertTrue(post({"do": "check"})["ask"])
        self.assertFalse(post({"do": "later"})["ask"])
        self.assertFalse(post({"do": "settings", "settings": {"auto": False}})["settings"]["auto"])
        self.fails("重新启动打开算迹的程序", post, {"do": "restart"})
        self.fails("没有该操作", post, {"do": "x"})
        self.assertEqual(post({"do": "install", "version": NEW})["installed"], NEW)
        self.assertTrue(get({})["restart"])
        self.u.restart = called = mock.Mock()
        post({"do": "restart"})
        called.assert_called_once_with()

    def test_real_restart(self):
        """从命令行打开网页，更新并重新启动：网址不变，运行的是新版本。"""
        self.release()
        driver = self.tmp / "run.py"
        driver.write_text(f"import sys\nsys.path.insert(0, {str(self.old)!r})\nfrom algotrace import update, web\nupdate.API, update.LINES = {self.u.api!r}, 'http://127.0.0.1:9/'\nweb.main([{str(self.old / 'data')!r}, '--no-open'])\n", "utf-8")
        p = subprocess.Popen([sys.executable, str(driver)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**os.environ, "PYTHONUTF8": "1", update.OFF: "1"})
        self.addCleanup(p.stdout.close)
        url = re.search(r"http://\S+", p.stdout.readline().decode())[0]
        opener = request.build_opener(request.ProxyHandler({}))

        def ask(body=None):
            token = re.search(r'name="token" content="([^"]+)', opener.open(url, timeout=10).read().decode())[1]
            r = request.Request(url + "api/update", json.dumps(body).encode() if body else None, {"X-Token": token})
            return json.loads(opener.open(r, timeout=60).read())
        try:
            self.assertEqual(ask()["running"], "0.3.0")
            ask({"do": "check"})
            self.assertTrue(ask({"do": "install", "version": NEW})["restart"])
            ask({"do": "restart"})
            for _ in range(100):
                time.sleep(.2)
                with contextlib.suppress(OSError):
                    now = ask()
                    if now["running"] == NEW:
                        break
            self.assertEqual((now["running"], now["restart"]), (NEW, False))
        finally:
            if os.name == "nt":
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
            p.kill()
            p.wait()


class Package(unittest.TestCase):
    def test_release_package(self):
        """发布用的更新包能被当前程序解开。"""
        if not (REPO / ".git").exists() or not shutil.which("git"):
            self.skipTest("需要 git 仓库")
        sys.path.insert(0, str(REPO / "tools"))
        self.addCleanup(sys.path.remove, str(REPO / "tools"))
        import make_package
        with tempfile.TemporaryDirectory() as d:
            path = make_package.make(d, version=NEW)
            names = Updater(Path(d)).unpack(path.read_bytes(), NEW)
            self.assertIn("algotrace/start.py", names)
            self.assertIn("docs/installation.md", names)


if __name__ == "__main__":
    unittest.main()
