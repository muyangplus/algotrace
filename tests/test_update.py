"""自动更新：查询、下载、核对、替换、中断后恢复，以及网页重新启动。"""
import base64
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib import request

from algotrace import __version__, busy, signature, swap, update
from algotrace.classroom import ClassroomError
from algotrace.update import Updater
from algotrace.web import Web

REPO = Path(__file__).resolve().parent.parent
NEW = "99.1.0"
SECRET = 123456789
POINT = signature.times(SECRET, signature.G)
KEYS = [base64.b64encode(POINT[0].to_bytes(32, "big") + POINT[1].to_bytes(32, "big")).decode()]


def sign(text, k=987654321):
    """用测试的密钥签名，格式与 openssl 相同。"""
    part, r = signature.N, signature.times(k, signature.G)[0] % signature.N
    s = pow(k, -1, part) * (int.from_bytes(hashlib.sha256(text.encode()).digest(), "big") + r * SECRET) % part
    body = b"".join(bytes([2, len(x)]) + x for x in (n.to_bytes(n.bit_length() // 8 + 1, "big") for n in (r, s)))
    return base64.b64encode(bytes([0x30, len(body)]) + body).decode()


def dist(version, data):
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
    return {"integrity": integrity, "signature": sign(signature.message(version, integrity))}


def program(folder, version, **extra):
    """一份可以运行的算迹，不含文档和测试。"""
    shutil.copytree(REPO / "algotrace", folder / "algotrace", ignore=shutil.ignore_patterns("__pycache__"))
    (folder / "README.md").write_text("说明 " + version, "utf-8")
    p = folder / "algotrace" / "__init__.py"
    p.write_text(re.sub(r'__version__ = "[^"]+"', f'__version__ = "{version}"', p.read_text("utf-8")), "utf-8")
    (folder / "CHANGELOG.md").write_text(f"# 更新日志\n\n## {version}（2027-01-02）\n\n### 新增\n\n- {version} 的改动\n\n## 0.0.1（2026-12-01）\n\n- 旧版本\n", "utf-8")
    for name, text in extra.items():
        (folder / name).write_text(text, "utf-8")
    return folder


def pack(folder):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts:
                z.add(f, "package/" + f.relative_to(folder).as_posix())
    return out.getvalue()


class Lines:
    """模拟的官网、GitHub 和加速源，由地址的第一段区分；down 中的不能连接，old 中的仍为旧版本。"""

    def __init__(self, test, data, version=NEW):
        self.hits, self.down, self.old, self.bad = [], set(), {}, set()
        self.put(data, version)
        me = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                me.hits.append(self.path)
                name = self.path.split("/")[1]
                version, data, info = me.old.get(name, (me.version, me.data, me.info))
                if name in me.down:
                    body = None
                elif self.path.endswith(f"/algotrace-{version}.tgz"):
                    body = data[:-1] + b"x" if name in me.bad else data
                elif self.path.endswith(("/site/algotrace/release/version.json", "/algotrace-update.json")):
                    body = json.dumps({"schema": 1, "version": version, "files": [], **info}).encode()
                else:
                    body = None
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
        self.roots = {k: f"{self.url}/{k}/" for k in update.ROOTS}
        self.mirrors = [("gh-mirror", "github", "加速源一", self.url + "/gh-mirror/{path}"), ("other-mirror", "github", "加速源二", self.url + "/other-mirror/{path}")]

    def put(self, data, version=NEW):
        self.version, self.data, self.info = version, data, dist(version, data)

    def seen(self):
        return {h.split("/")[1] for h in self.hits}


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
        for p in (mock.patch.object(update, "__version__", "0.3.0"), mock.patch.object(signature, "KEYS", KEYS), mock.patch.dict(os.environ)):
            p.start()
            self.addCleanup(p.stop)
        for k in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy"):
            os.environ.pop(k, None)

    def release(self, **extra):
        new = program(self.tmp / "new", NEW, **{"新文件.md": "新", **extra})
        self.serve(pack(new))
        return new

    def serve(self, data):
        self.net = Lines(self, data)
        self.u.roots = self.net.roots
        p = mock.patch.object(Updater, "lines", lambda _: self.net.mirrors)
        p.start()
        self.addCleanup(p.stop)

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
        self.net.put(pack(newer), "99.2.0")
        self.u.check()
        self.u.install()
        self.assertNotIn("新文件.md", self.files())
        self.assertIn("我的笔记.txt", self.files())

    def test_wrong_content_is_refused(self):
        """一条线路的内容不对时换下一条；全部不对时不安装。"""
        self.release()
        before = self.files()
        self.net.bad = {"site", "github", "gh-mirror", "other-mirror"}
        self.u.check()
        self.assertIn("未能取得更新日志", self.u.state()["notes"][0]["text"])
        self.fails("内容与签名不一致", self.u.install)
        self.assertIn("内容与签名不一致", self.u.state()["error"])
        self.assertEqual(self.files(), before)
        self.net.bad.remove("other-mirror")
        self.u.install()
        self.assertEqual(self.u.installed(), NEW)

    def test_lines_for_checking(self):
        """能直接连接时不查询镜像；不能时，检查和下载都可以只用镜像或官网。"""
        self.release()
        self.net.down = {"site"}
        self.u.query()
        self.assertEqual({h.split("/")[1] for h in self.net.hits if "tgz" not in h} & {"gh-mirror", "other-mirror"}, set())
        for only in ("site", "gh-mirror", "other-mirror"):
            shutil.rmtree(self.old / ".update")
            self.net.down = {"site", "github", "gh-mirror", "other-mirror"} - {only}
            self.u.check()
            self.assertEqual((self.u.state()["latest"], self.u.state()["notes"][0]["text"]), (NEW, f"### 新增\n\n- {NEW} 的改动"), only)
        self.u.install()
        self.assertEqual(self.u.installed(), NEW)

    def test_chosen_line(self):
        self.release()
        self.u.configure(mirror="other-mirror")
        self.u.check()
        self.u.install()
        self.assertEqual((self.net.seen(), self.u.installed()), ({"other-mirror"}, NEW))
        self.net.mirrors = []
        self.fails("已失效", self.u.check)

    def test_forged_and_stale_information(self):
        """伪造的版本不采用；镜像仍为旧版本时，取各条线路中最新的，也不退回。"""
        self.release()
        self.net.down = {"github"}
        good, data = self.net.info, self.net.data
        forged = {**dist("99.9.0", data), "signature": good["signature"]}
        self.net.old = {"site": ("99.9.0", data, forged), "gh-mirror": ("0.3.0", data, dist("0.3.0", data))}
        self.u.check()
        self.assertEqual(self.u.state()["latest"], NEW)
        self.net.down.add("other-mirror")
        self.u.check()
        self.assertEqual(self.u.state()["latest"], NEW)
        self.net.down.add("gh-mirror")
        self.fails("签名不正确", self.u.check)

    def test_built_in_keys(self):
        """内置的公钥完整，是曲线上的点。"""
        keys = json.loads(subprocess.run([sys.executable, "-c", "import json; from algotrace.signature import KEYS; print(json.dumps(KEYS))"], cwd=REPO, check=True, capture_output=True).stdout)
        self.assertTrue(keys)
        for key in keys:
            raw = base64.b64decode(key, validate=True)
            x, y = int.from_bytes(raw[-64:-32], "big"), int.from_bytes(raw[-32:], "big")
            self.assertEqual((len(raw), (y * y - x ** 3 + 3 * x) % signature.P), (104, 0x5ac635d8aa3a93e7b3ebbd55769886bc651d06b0cc53b0f63bce3c3e27d2604b))

    def test_signature(self):
        i = self.release() and self.net.info["integrity"]
        good = self.net.info["signature"]
        self.assertTrue(signature.signed(NEW, i, good))
        self.assertFalse(signature.signed("99.1.1", i, good))
        for bad in ("", "x", "AAAA", good[:-8], base64.b64encode(b"\x30\x06\x02\x01\x00\x02\x01\x00").decode(), None, [good]):
            self.assertFalse(signature.signed(NEW, i, bad), bad)
        with mock.patch.object(signature, "KEYS", []):
            self.assertFalse(signature.signed(NEW, i, good))
        self.assertFalse(signature.matches(b"", None))

    def test_ways(self):
        speeds = {"ghfast.top": 100, "ghproxy.net": 300, "github.com": 70}
        with mock.patch.object(Updater, "speed", lambda _, u: speeds.get(u.split("/")[2], 0)):
            names = [n for n, _ in self.u.ways("1.2.3")]
            self.assertEqual(names[:3], ["ghproxy.net", "ghfast.top", "GitHub"])
            self.assertEqual(set(names[3:]), {"官网", "gh-proxy.com"})
            speeds["github.com"] = 250
            self.assertEqual(self.u.ways("1.2.3")[0][0], "GitHub")
        address = {x[0]: (self.u.address(x), self.u.address(x, "1.2.3")) for x in self.u.every()}
        self.assertEqual(address["ghfast.top"][1], "https://ghfast.top/https://github.com/muyangplus/algotrace/releases/download/v1.2.3/algotrace-1.2.3.tgz")
        self.assertEqual(address["site"][1], "https://www.muyangplus.top/dl/algotrace/release/algotrace-1.2.3.tgz")
        self.assertEqual(address["site"][0], "https://www.muyangplus.top/dl/algotrace/release/version.json")
        for bad in ("http://a.com/{url}", "https://a.com/x", "https://u@a.com/{url}", "https://a.com:1/{url}"):
            text = json.loads(update.BUILT_IN.read_text("utf-8"))
            next(s for s in text["sources"] if s["id"] == "github")["mirrors"][0]["urls"]["release"] = bad
            self.assertEqual(len(update.parse_lines(json.dumps(text))[1]), 2, bad)

    def test_broken_version_is_not_installed(self):
        new = program(self.tmp / "new", NEW)
        (new / "algotrace" / "web.py").write_text("import 没有这个模块\n", "utf-8")
        self.serve(pack(new))
        before = self.files()
        self.u.check()
        self.fails("无法在本机运行", self.u.install)
        self.assertEqual(self.files(), before)

    def test_strange_paths(self):
        for name in ("package/../x", "package/data/x", "package/Data./x", "other/x", "package/a\\..\\x", "package/C:x", "package/.git/hooks/x"):
            out = io.BytesIO()
            with tarfile.open(fileobj=out, mode="w:gz") as z:
                z.addfile(tarfile.TarInfo(name))
            self.fails("异常的文件路径", self.u.unpack, out.getvalue())
        out, link = io.BytesIO(), tarfile.TarInfo("package/x")
        link.type, link.linkname = tarfile.SYMTYPE, "/etc/passwd"
        with tarfile.open(fileobj=out, mode="w:gz") as z:
            z.addfile(link)
        self.fails("异常的文件路径", self.u.unpack, out.getvalue())
        self.fails("无法打开安装包", self.u.unpack, b"x" * 100)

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
        self.net.put(data)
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
        self.assertEqual(self.net.hits, [])
        self.u.configure(check=True)
        self.u.automatic()
        self.assertEqual((self.u.installed(), self.u.state()["latest"]), ("0.3.0", NEW))
        time.sleep(.3)      # 其余线路的查询可能稍后才到
        hits = len(self.net.hits)
        with busy.using("web", self.old):
            self.u.automatic(True)
        self.u.configure(auto=False)
        self.assertFalse(self.u.state()["ask"])
        self.u.automatic(True)
        self.assertEqual((self.u.installed(), len(self.net.hits)), ("0.3.0", hits))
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
        self.u.configure(proxy=" http://127.0.0.1:9 ", mirror="gh-mirror")
        self.assertEqual((self.u.settings()["proxy"], self.u.settings()["mirror"]), ("http://127.0.0.1:9", "gh-mirror"))
        self.fails("无法查询新版本", self.u.check)
        self.assertEqual(self.u.state()["latest"], NEW)     # 保留上次的结果
        self.u.configure(proxy="")
        self.fails("请重新确认", self.u.install, "99.0.0")
        self.net.info = {"message": "x"}
        self.fails("无法解析", self.u.check)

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
        self.serve(b"")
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
        driver.write_text(f"import sys\nsys.path.insert(0, {str(self.old)!r})\nfrom algotrace import signature, update, web\nsignature.KEYS = {KEYS!r}\nupdate.ROOTS, update.LINES = {self.u.roots!r}, 'http://127.0.0.1:9/'\nweb.main([{str(self.old / 'data')!r}, '--no-open'])\n", "utf-8")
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
    def test_release_files(self):
        """发版流程生成的文件能被当前程序核对和解开。"""
        openssl = shutil.which("openssl")
        if not (REPO / ".git").exists() or not shutil.which("git") or not openssl:
            self.skipTest("需要 git 仓库和 openssl")
        sys.path.insert(0, str(REPO / "tools"))
        self.addCleanup(sys.path.remove, str(REPO / "tools"))
        import release_assets
        version = next(n["version"] for n in update.parse_notes((REPO / "CHANGELOG.md").read_text("utf-8")))
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            subprocess.run([openssl, "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(d / "key")], check=True, capture_output=True)
            public = subprocess.run([openssl, "ec", "-in", str(d / "key"), "-pubout", "-outform", "DER"], check=True, capture_output=True).stdout
            key = (d / "key").read_text()
            with mock.patch.object(signature, "KEYS", KEYS), self.assertRaises(SystemExit):
                release_assets.make(d / "out", key, version)
            self.assertFalse((d / "out").exists())
            with mock.patch.object(signature, "KEYS", [*KEYS, base64.b64encode(public).decode()]):
                release_assets.make(d / "out", key, version)
                info, data = update.parse_info((d / "out" / update.INFO).read_bytes()), (d / "out" / f"algotrace-{version}.tgz").read_bytes()
            self.assertTrue(info["version"] == version and signature.matches(data, info["integrity"]))
            notes = (d / "out" / "notes.md").read_text("utf-8")
            self.assertTrue(notes.strip())
            self.assertFalse([x for x in re.findall(r"\]\(([^)]+)\)", notes) if not x.startswith(("https:", "#"))])      # Release 页面上打不开相对链接
            names = Updater(d).unpack(data)
            self.assertTrue({"algotrace/start.py", "algotrace/skills/algotrace/SKILL.md", "docs/installation.md", "CHANGELOG.md", "dsh/host.js", "package.json"} <= set(names), names)
            self.assertFalse([n for n in names if n.startswith(("tests/", "web/", "docs/images/"))])
            self.assertNotIn(b"\r\n", (d / ".update" / "new" / "algotrace" / "start.py").read_bytes())
            self.assertRaises(SystemExit, release_assets.make, d / "out", key, "9.9.9")


if __name__ == "__main__":
    unittest.main()
