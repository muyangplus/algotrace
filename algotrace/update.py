"""python -m algotrace update：检查并安装算迹的新版本。

版本、更新日志和安装包的 SHA-256 只向 GitHub 的接口直接查询；安装包可以从镜像下载，与 SHA-256 一致才安装。
线路清单与算砚共用，由官网维护，只决定从哪里下载。做法参照算砚：默认每天检查，网页打开时先询问，没有打开时由 MCP 服务在后台安装。

替换和恢复程序文件在 swap.py。下载的文件、设置和检查结果都在程序文件夹的 .update/ 里。
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path
from urllib import error, request
from urllib.parse import urlsplit

from . import __version__, swap
from .busy import TASKS, users
from .classroom import ClassroomError
from .connect import dump

REPO = "muyangplus/algotrace"
GITHUB = "https://github.com/"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=20"
PAGE = f"{GITHUB}{REPO}/releases/latest"
LINES = "https://www.muyangplus.top/dl/lines.json"
BUILT_IN = Path(__file__).with_name("lines.json")
OFF = "ALGOTRACE_NO_UPDATE"
HIDE = 0x08000000 if os.name == "nt" else 0
DAY, HOUR = 86400, 3600
LIMIT = 100 * 1024 * 1024
DEFAULTS = {"check": True, "auto": True, "mirror": "auto", "proxy": ""}
KEEP_OUT = {"data", ".update", ".git"}


def order(version):
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(\.dev\d+)?", version or "")
    return (int(m[1]), int(m[2]), int(m[3]), not m[4]) if m else (0, 0, 0, False)


# ── 下载 ──
class Safe(request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        if req.full_url.startswith("https:") and not url.startswith("https:"):
            raise error.HTTPError(req.full_url, code, "跳转到了不安全的地址", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, url)


def reason(e):
    if isinstance(e, error.HTTPError):
        return {403: "请求被拒绝，可能过于频繁", 404: "未找到文件", 429: "请求过于频繁"}.get(e.code, f"服务器返回 {e.code}")
    text = str(getattr(e, "reason", None) or e) or type(e).__name__
    return "连接超时" if "timed out" in text else "证书校验失败" if "CERTIFICATE" in text.upper() else "无法解析域名" if "getaddrinfo" in text or "Name or service" in text else text


def parse_lines(text):
    """读线路清单。-> (版本, [(编号, 名称, 地址写法)], 测速参数)；写错的镜像只跳过它自己。"""
    raw = json.loads(text)
    if raw["schema"] != 1 or not isinstance(raw["version"], int):
        raise ValueError("无法识别线路清单")
    source = next(s for s in raw["sources"] if s["id"] == "github" and s["bases"]["release"] == GITHUB)
    found = {}
    for m in source["mirrors"][:20]:
        try:
            shape = m["urls"]["release"]
            if re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,79}", m["id"]) and m["id"] not in ("auto", "direct") and re.fullmatch(r"https://[a-z0-9.-]+\.[a-z0-9-]+/(?:[\w.~%/-]{0,200}/)?\{(?:url|path)\}", shape):
                found.setdefault(m["id"], (m["id"], str(m.get("name") or m["id"])[:40], shape))
        except (KeyError, TypeError):
            continue
    return raw["version"], list(found.values())


class Updater:
    def __init__(self, root=swap.ROOT, restart=None):
        self.root, self.restart, self.api, self.lines_url = Path(root), restart, API, LINES
        self.here = swap.area(self.root)
        self.file, self.writing, self.active, self.say = self.here / "state.json", threading.Lock(), None, ""

    # ── 保存的内容 ──
    def saved(self):
        try:
            value = json.loads(self.file.read_text("utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def save(self, **change):
        with self.writing:
            try:
                dump(self.file, {k: v for k, v in {**self.saved(), **change}.items() if v is not None})
            except OSError as e:
                raise ClassroomError(f"无法写入程序文件夹 {self.root}：{e.strerror}") from None

    def settings(self):
        kept = self.saved().get("settings")
        kept = kept if isinstance(kept, dict) else {}
        return {k: kept[k] if isinstance(kept.get(k), type(v)) else v for k, v in DEFAULTS.items()}

    def configure(self, **change):
        now = self.settings()
        for k, v in change.items():
            if k not in DEFAULTS or not isinstance(v, type(DEFAULTS[k])):
                raise ClassroomError("更新设置的格式不正确")
        now.update(change)
        now["proxy"] = now["proxy"].strip()
        if now["proxy"]:
            try:
                url = urlsplit(now["proxy"])
                good = url.scheme in ("http", "https") and url.hostname and url.port
            except ValueError:
                good = False
            if not good:
                raise ClassroomError("代理地址应为 http://<地址>:<端口>，例如 http://127.0.0.1:7890")
        names = ["auto", "direct", *(m[0] for m in self.lines())]
        if "mirror" in change and now["mirror"] not in names:
            raise ClassroomError("没有该下载线路，可选：" + "、".join(names))
        self.save(settings=now)

    # ── 现在的情况 ──
    def installed(self):
        try:
            m = re.search(r'^__version__ = "([^"]+)"', (self.root / "algotrace" / "__init__.py").read_text("utf-8"), re.M)
            return m[1] if m else __version__
        except OSError:
            return __version__      # 正在替换的一瞬间

    def kind(self):
        """zip 是下载解压的；git 是克隆的；branch 是克隆后不在 main 分支；plugin 是由其他程序安装的。"""
        if (self.root / ".git").exists():
            try:
                return "git" if (self.root / ".git" / "HEAD").read_text("utf-8").strip() == "ref: refs/heads/main" else "branch"
            except OSError:
                return "branch"
        return "plugin" if "node_modules" in self.root.parts else "zip"

    def manual(self, kind, info):
        """不能由算迹安装时，说明更新的方法。"""
        if kind == "branch":
            return "程序由 Git 取得，且不在 main 分支，请使用 Git 更新。"
        if kind == "plugin":
            return "程序由 DeepSeek Harness 安装，请使用原来的安装命令重新安装插件。"
        return "" if kind == "git" or info.get("sha256") else f"该版本未提供更新包，请从发布页下载：{PAGE}"

    def state(self):
        saved, now, kind, settings = self.saved(), self.installed(), self.kind(), self.settings()
        info = saved.get("latest") or {}
        newer = order(info.get("version")) > order(now)
        manual = self.manual(kind, info) if newer else ""
        out = {"running": __version__, "installed": now, "restart": now != __version__, "restartable": bool(self.restart), "git": kind == "git",
               "latest": info.get("version"), "checked": saved.get("checked"), "error": saved.get("error"), "last": saved.get("last"),
               "available": newer, "installable": newer and not manual, "manual": manual, "active": self.active, "say": self.say,
               "notes": [n for n in info.get("notes", []) if order(n["version"]) > order(now)] if newer else [],
               "tasks": [TASKS[k] for k in TASKS if k in users(self.root)], "settings": settings,
               "mirrors": [{"id": i, "name": n} for i, n, _ in self.lines()]}
        later = saved.get("later") or {}
        wants = out["restart"] or settings["check"] and settings["auto"] and out["installable"]
        return {**out, "ask": bool(wants and not (later.get("subject") == self.subject(out) and later.get("until", 0) > time.time()))}

    @staticmethod
    def subject(state):
        return f"restart {state['installed']}" if state["restart"] else f"install {state['latest']}"

    def postpone(self):
        """选择稍后：同一个版本一天内不再主动询问。"""
        self.save(later={"subject": self.subject(self.state()), "until": time.time() + DAY})

    # ── 网络 ──
    def open(self, url, timeout, headers=()):
        proxy = self.settings()["proxy"]
        opener = request.build_opener(Safe, *([request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else []))
        return opener.open(request.Request(url, headers={"User-Agent": "algotrace", **dict(headers)}), timeout=timeout)

    def read(self, url, limit, timeout=20, headers=()):
        with self.open(url, timeout, headers) as r:
            data = r.read(limit + 1)
        if len(data) > limit:
            raise OSError("返回的内容过长")
        return data

    def lines(self):
        """本机现有的线路清单，不联网。刚取得的优先，否则用较新的一份。"""
        kept, found = self.saved().get("lines") or {}, []
        for text in (kept.get("text"), BUILT_IN.read_text("utf-8")):
            with contextlib.suppress(ValueError, KeyError, TypeError, StopIteration, AttributeError):
                found.append(parse_lines(text))
        fresh = 0 <= time.time() - kept.get("at", 0) < 6 * HOUR
        return (found[0] if fresh else max(found, key=lambda x: x[0]))[1] if found else []

    def refresh_lines(self):
        if 0 <= time.time() - (self.saved().get("lines") or {}).get("at", 0) < 6 * HOUR:
            return
        with contextlib.suppress(OSError, HTTPException, ValueError, KeyError, TypeError, StopIteration, AttributeError):       # 取不到时用已有的
            text = self.read(self.lines_url, 65536, 3).decode()
            parse_lines(text)
            self.save(lines={"at": time.time(), "text": text})

    def speed(self, url):
        """下载开头的 256 KB，-> 每秒字节数；不通，或返回的不是压缩包时为 0。"""
        began, got = time.monotonic(), b""
        try:
            with self.open(url, 5, {"Range": "bytes=0-262143"}) as r:
                while len(got) < 262144 and time.monotonic() - began < 5:
                    part = r.read1(65536)
                    if not part:
                        break
                    got += part
        except (OSError, HTTPException, ValueError):
            pass
        return len(got) / max(time.monotonic() - began, .001) if got.startswith(b"PK") else 0

    def ways(self, url, mirror):
        """-> [(名称, 地址)]，快的在前。相差不到两成时按清单的先后，不通的留在最后。"""
        ways = [("direct", "GitHub", url)]
        if url.startswith(GITHUB):
            ways += [(i, n, shape.replace("{url}", url).replace("{path}", url[len(GITHUB):])) for i, n, shape in self.lines()]
        if mirror != "auto":
            ways = [w for w in ways if w[0] == mirror]
            if not ways:
                raise ClassroomError("所选的下载线路已失效，请在更新设置中重新选择。")
        if len(ways) > 1:
            with ThreadPoolExecutor(4) as pool:
                left = [[w, v] for w, v in zip(ways, pool.map(lambda w: self.speed(w[2]), ways))]
            ways = []
            while left:
                top = max(v for _, v in left)
                ways.append(left.pop(next(i for i, (_, v) in enumerate(left) if v >= top * .8))[0])
        return [(name, url) for _, name, url in ways]

    def download(self, info):
        """-> 与 SHA-256 一致的安装包"""
        mirror = self.settings()["mirror"]
        if mirror != "direct":
            self.refresh_lines()
        why = []
        for name, url in self.ways(info["url"], mirror):
            self.tell(f"正在从 {name} 下载")
            try:
                data, began = io.BytesIO(), time.monotonic()
                with self.open(url, 20) as r:
                    while True:
                        part = r.read1(1 << 16)
                        if not part:
                            break
                        data.write(part)
                        if data.tell() > info["size"]:
                            break
                        if time.monotonic() - began > 600:
                            raise OSError("下载时间过长")
                        self.say = f"正在从 {name} 下载，{data.tell() * 100 // info['size']}%"
                data = data.getvalue()
                if hashlib.sha256(data).hexdigest() != info["sha256"]:
                    raise OSError("内容与 GitHub 提供的校验值不一致，已丢弃")
                return data
            except (OSError, HTTPException, ValueError) as e:
                why.append(f"{name}：{reason(e)}")
        raise ClassroomError("下载失败。\n" + "\n".join(why))

    # ── 检查 ──
    def query(self):
        try:
            releases = json.loads(self.read(self.api, 4 << 20, headers={"Accept": "application/vnd.github+json"}))
            found = []
            for r in releases:
                m = re.fullmatch(r"v(\d+\.\d+\.\d+)", r["tag_name"])
                if not m or r["draft"] or r["prerelease"]:
                    continue
                item = {"version": m[1], "text": r["body"] or ""}
                for a in r["assets"]:
                    digest = re.fullmatch(r"sha256:([0-9a-f]{64})", a.get("digest") or "")
                    if a["name"] == f"algotrace-{m[1]}.zip" and digest and 0 < a["size"] <= LIMIT:
                        item.update(sha256=digest[1], size=a["size"], url=a["browser_download_url"])
                found.append(item)
            found.sort(key=lambda x: order(x["version"]), reverse=True)
            best = found[0]
        except (OSError, HTTPException) as e:
            raise ClassroomError(f"无法从 GitHub 查询新版本：{reason(e)}。请检查网络，或在更新设置中填写代理。") from None
        except (ValueError, KeyError, TypeError, IndexError):
            raise ClassroomError("无法解析 GitHub 返回的版本信息，请稍后重试。") from None
        self.save(checked=int(time.time()), error=None, latest={**{k: v for k, v in best.items() if k != "text"},
                                                                "notes": [{"version": x["version"], "text": x["text"][:20000]} for x in found]})

    @contextlib.contextmanager
    def exclusive(self, what):
        """同一时间只有一个程序检查或安装。出错时记下原因。"""
        try:
            lock = swap.hold(self.here / "lock")
        except OSError as e:
            raise ClassroomError(f"无法写入程序文件夹 {self.root}：{e.strerror}") from None
        if not lock:
            raise ClassroomError("正在检查或安装更新，请稍候。")
        self.active = what
        try:
            yield
        except ClassroomError as e:
            self.save(checked=int(time.time()), error=str(e))
            raise
        finally:
            self.active, self.say = None, ""
            lock.close()

    def check(self):
        with self.exclusive("check"):
            self.query()

    # ── 安装 ──
    def tell(self, text):
        self.say = text
        self.out(text)

    out = staticmethod(lambda text: None)

    def install(self, expect=None):
        """安装最近一次查到的版本。expect 是使用者确认的版本，不同时不安装。"""
        tasks = [TASKS[k] for k in TASKS if k in users(self.root)]
        if tasks:
            raise ClassroomError(f"正在进行：{'、'.join(tasks)}。请在完成后更新。")
        with self.exclusive("install"):
            if not self.saved().get("latest"):
                self.query()
            info, old, kind = self.saved()["latest"], self.installed(), self.kind()
            new = info["version"]
            if order(new) <= order(old):
                return
            if expect and expect != new:
                raise ClassroomError(f"已有更新的版本 {new}，请重新确认。")
            if self.manual(kind, info):
                raise ClassroomError(self.manual(kind, info))
            try:
                self.pull(new) if kind == "git" else self.replace(info)
            except OSError as e:
                raise ClassroomError(f"更新失败，仍为原有版本：{e.strerror or e}{'（' + str(e.filename) + '）' if e.filename else ''}") from None
            self.save(error=None, last={"from": old, "to": new, "at": int(time.time())})
            self.skills()

    def skills(self):
        """安装在各 Agent 平台用户级位置的技能是复制过去的，一并换成新的。MCP 配置指向程序文件夹，不用改。"""
        if self.root != swap.ROOT:
            return
        from . import install
        for path in {install.places(a, Path.home(), None)[1] for a in install.AGENTS}:
            with contextlib.suppress(OSError):      # 换不了时保留原来的，可以重新运行 install
                if install.skill_state(path) == "ours":
                    install.put_skill(path)

    def trial(self, root, version):
        """在另一个进程里启动一次，确认能运行，并且版本正确。"""
        try:
            r = subprocess.run([sys.executable, "-B", str(root / "algotrace" / "start.py"), "--version"], capture_output=True, timeout=60, cwd=str(root),
                               stdin=subprocess.DEVNULL, creationflags=HIDE, env={**os.environ, "PYTHONUTF8": "1", swap.UPDATING: "1"})
            return r.returncode == 0 and r.stdout.decode("utf-8", "replace").strip() == "算迹 " + version
        except (OSError, subprocess.TimeoutExpired):
            return False

    def unpack(self, data, version):
        """-> 安装包里的文件，已放在 .update/new"""
        new, top, names = self.here / "new", f"algotrace-{version}/", []
        shutil.rmtree(new, ignore_errors=True)
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(x.file_size for x in z.infolist()) > 4 * LIMIT:
                    raise ClassroomError("安装包的内容过大，已中止更新。")
                for x in z.infolist():
                    if x.is_dir():
                        continue
                    name, parts = x.filename[len(top):], x.filename[len(top):].split("/")
                    if not x.filename.startswith(top) or parts[0].lower().rstrip(". ") in KEEP_OUT or any(p in ("", ".", "..") or re.search(r'[\\:*?"<>|]', p) for p in parts):
                        raise ClassroomError("安装包中含有异常的文件路径，已中止更新。")
                    (new / name).parent.mkdir(parents=True, exist_ok=True)
                    (new / name).write_bytes(z.read(x))
                    names.append(name)
        except (zipfile.BadZipFile, EOFError):
            raise ClassroomError("无法打开安装包，已中止更新。") from None
        return names

    def replace(self, info):
        names = self.unpack(self.download(info), info["version"])
        self.tell("正在检查新版本能否运行")
        if not self.trial(self.here / "new", info["version"]):
            raise ClassroomError("新版本无法在本机运行，已保留原有版本。可能需要更高版本的 Python，请查看更新日志。")
        self.tell("正在替换程序文件")
        ours = self.saved().get("files") or []
        try:
            swap.swap(self.root, names, [n for n in ours if n not in names])
            if not self.trial(self.root, info["version"]):
                raise OSError("替换后无法运行")
        except BaseException:
            if (self.here / "pending.json").exists():
                try:
                    swap.undo(self.root)
                except OSError as e:
                    raise ClassroomError(f"更新失败，且未能完全恢复原有版本：{e}。请关闭其他正在使用算迹的程序后重新启动算迹，启动时将继续恢复。data 文件夹未改动。") from None
            raise
        swap.done(self.root)
        self.save(files=names)

    def git(self, *args, must=True):
        proxy = self.settings()["proxy"]
        try:
            r = subprocess.run(["git", *(["-c", "http.proxy=" + proxy] if proxy else []), *args], capture_output=True, timeout=300, cwd=str(self.root), stdin=subprocess.DEVNULL,
                               creationflags=HIDE, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        except FileNotFoundError:
            raise ClassroomError("程序由 Git 取得，但未找到 git 命令，请自行更新。") from None
        except subprocess.TimeoutExpired:
            raise ClassroomError("git 运行超时，请检查网络后重试。") from None
        text = (r.stdout if r.returncode == 0 else r.stderr).decode("utf-8", "replace").strip()
        if r.returncode and must:
            raise ClassroomError("git 运行失败：" + text[-300:])
        return text if r.returncode == 0 else None

    def pull(self, version):
        """克隆的程序：只快进到发布版本的标签，不合并，不覆盖未提交的改动。"""
        if self.git("status", "--porcelain", "--untracked-files=no"):
            raise ClassroomError("程序文件有未提交的改动，未更新。请先提交，或使用 git stash 暂存。")
        before, tag = self.git("rev-parse", "HEAD"), f"refs/tags/v{version}"
        self.tell("正在使用 Git 取得新版本")
        self.git("fetch", "--no-tags", "origin", f"{tag}:{tag}")
        if self.git("merge", "--ff-only", tag, must=False) is None:
            raise ClassroomError("本地的提交与发布版本不一致，或有同名文件，未更新。请使用 Git 自行合并。")
        if not self.trial(self.root, version):
            self.git("reset", "--keep", before)
            raise ClassroomError("新版本无法在本机运行，已恢复原有版本。可能需要更高版本的 Python，请查看更新日志。")

    # ── 后台 ──
    def start(self, silent=False):
        """每天检查一次，失败后 4 小时再试。silent 时，没有网页打开就直接安装，供 MCP 服务使用；网页只检查，由页面询问。"""
        if os.environ.get(OFF) or os.environ.get("CI"):
            return

        def run():
            time.sleep(1)
            while True:
                with contextlib.suppress(Exception):        # 失败的原因已经记下，不影响正在做的事
                    self.automatic(silent)
                time.sleep(HOUR)
        threading.Thread(target=run, daemon=True).start()

    def automatic(self, silent=False):
        settings, saved = self.settings(), self.saved()
        kind = self.kind()
        if not settings["check"] or kind not in ("zip", "git"):
            return
        age = time.time() - saved.get("checked", 0)
        if not 0 <= age < (4 * HOUR if saved.get("error") else DAY):
            self.check()
        elif saved.get("error"):
            return
        if silent and settings["auto"] and kind == "zip" and self.state()["installable"] and not users(self.root):
            self.install()


# ── 网页的接口 ──
def routes(web):
    u = web.updater

    @web.route("GET", "/api/update", lock=False)
    def show(_):
        return u.state()

    @web.route("POST", "/api/update", lock=False)
    def act(v):
        do = v.get("do")
        if do == "check":
            u.check()
        elif do == "install":
            u.install(v.get("version"))
        elif do == "later":
            u.postpone()
        elif do == "settings" and isinstance(v.get("settings"), dict):
            u.configure(**v["settings"])
        elif do == "restart":
            if not u.restart:
                raise ClassroomError("请重新启动打开算迹的程序。")
            if u.state()["tasks"]:
                raise ClassroomError("仍有操作正在进行，请在完成后重新启动。")
            u.restart()
        else:
            raise ClassroomError("没有该操作")
        return u.state()


# ── 命令行 ──
def main(argv):
    ap = argparse.ArgumentParser(prog="algotrace update", description="检查并安装算迹的新版本，不改动 data 文件夹")
    ap.add_argument("--check", action="store_true", help="仅检查，不安装")
    ap.add_argument("--yes", action="store_true", help="不询问，直接安装")
    switch = {"choices": ("on", "off")}
    ap.add_argument("--daily", **switch, help="是否每天检查更新，默认 on")
    ap.add_argument("--auto", **switch, help="是否自动安装：网页打开时先询问，未打开时由 MCP 服务在后台安装，默认 on")
    ap.add_argument("--mirror", help="下载线路：auto、direct，或镜像的编号")
    ap.add_argument("--proxy", help='代理地址，例如 http://127.0.0.1:7890；使用 "" 清除')
    args = ap.parse_args(argv)
    u = Updater()
    u.out = print
    change = {k: v for k, v in {"check": args.daily and args.daily == "on", "auto": args.auto and args.auto == "on", "mirror": args.mirror, "proxy": args.proxy}.items() if v is not None}
    try:
        if change:
            u.configure(**change)
            print("已保存更新设置")
            if not args.check and not args.yes:
                return
        u.check()
        s = u.state()
        print(f"当前版本 {s['installed']}，最新版本 {s['latest']}")
        if not s["available"]:
            return print("已是最新版本")
        for n in s["notes"]:
            print(f"\n── {n['version']} ──\n{n['text'].strip()}")
        print()
        if s["manual"]:
            return print(s["manual"])
        if args.check:
            return print("安装新版本：python -m algotrace update")
        if not args.yes:
            from .algohone_service import confirmed
            if not confirmed(f"是否更新到 {s['latest']}？"):
                return print("已取消。")
        u.install(s["latest"])
        print(f"已更新到 {s['latest']}。正在运行的算迹需要重新启动。")
    except ClassroomError as e:
        sys.exit(f"[错误] {e}")
