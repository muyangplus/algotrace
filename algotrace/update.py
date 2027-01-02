"""python -m algotrace update：检查并安装算迹的新版本。

版本信息和安装包都可以来自官网、GitHub、npm 及其镜像，只采用 npm 签名正确的版本，安装包与签名中的摘要一致才安装，见 signature.py。
更新日志取自核对过的安装包。线路清单与算砚共用，由官网维护，只决定从哪里读取。做法参照算砚：默认每天检查，网页打开时先询问，没有打开时由 MCP 服务在后台安装。

替换和恢复程序文件在 swap.py。下载的文件、设置和检查结果都在程序文件夹的 .update/ 里。
"""
import argparse
import contextlib
import gzip
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import threading
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
from pathlib import Path
from queue import Empty, Queue
from urllib import error, request
from urllib.parse import urlsplit

from . import __version__, swap
from .busy import TASKS, users
from .classroom import ClassroomError
from .connect import dump
from .signature import PACKAGE, matches, signed

REPO = "muyangplus/algotrace"
ROOTS = {"site": "https://www.muyangplus.top/dl/", "github": "https://github.com/", "npm": "https://registry.npmjs.org/"}
NAMES = {"site": "官网", "github": "GitHub", "npm": "npm"}
DIRECT = [(i, i, n, "{url}") for i, n in NAMES.items()]
INFO = "algotrace-update.json"
PAGE = f"{ROOTS['github']}{REPO}/releases/latest"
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
    """读线路清单。-> (版本, [(编号, 来源, 名称, 地址写法)])；写错的镜像只跳过它自己。"""
    raw = json.loads(text)
    if raw["schema"] != 1 or not isinstance(raw["version"], int):
        raise ValueError("无法识别线路清单")
    found = {}
    for s in raw["sources"]:
        kind = {"github": "release", "npm": "package"}.get(s["id"])
        if not kind or s["bases"][kind] != ROOTS[s["id"]]:
            continue
        for m in s["mirrors"][:20]:
            try:
                shape = m["urls"][kind]
                if re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,79}", m["id"]) and m["id"] not in ("auto", *NAMES) and re.fullmatch(r"https://[a-z0-9.-]+\.[a-z0-9-]+/(?:[\w.~%/-]{0,200}/)?\{(?:url|path)\}", shape):
                    found.setdefault(m["id"], (m["id"], s["id"], str(m.get("name") or m["id"])[:40], shape))
            except (KeyError, TypeError):
                continue
    if not found:
        raise ValueError("线路清单没有可用的镜像")
    return raw["version"], list(found.values())


def parse_info(source, data):
    """读一条线路返回的版本信息。-> {version, integrity}；签名不正确时报错。"""
    try:
        raw = json.loads(data)
        if source == "npm":
            raw = {"version": raw["dist-tags"]["latest"], **raw["versions"][raw["dist-tags"]["latest"]]["dist"]}
        version, integrity, signatures = raw["version"], raw["integrity"], raw.get("signatures")
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ValueError("无法解析版本信息") from None
    if not isinstance(version, str) or not re.fullmatch(r"\d{1,6}\.\d{1,6}\.\d{1,6}", version) or not isinstance(integrity, str):
        raise ValueError("无法解析版本信息")
    if not signed(version, integrity, signatures):
        raise ValueError("签名不正确，已忽略")
    return {"version": version, "integrity": integrity}


def parse_notes(text):
    """更新日志 -> [{version, text}]"""
    parts = re.split(r"^## (.+)$", text.replace("\r\n", "\n"), flags=re.M)
    found = [(re.match(r"\d+\.\d+\.\d+(?![\w.])", a), b) for a, b in zip(parts[1::2], parts[2::2])]
    return [{"version": m[0], "text": b.strip()[:20000]} for m, b in found if m][:20]


class Updater:
    def __init__(self, root=swap.ROOT, restart=None):
        self.root, self.restart, self.roots, self.lines_url = Path(root), restart, ROOTS, LINES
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
        names = ["auto", *(m[0] for m in self.every())]
        if "mirror" in change and now["mirror"] not in names:
            raise ClassroomError("没有该线路，可选：" + "、".join(names))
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

    @staticmethod
    def manual(kind):
        """不能由算迹安装时，说明更新的方法。"""
        if kind == "branch":
            return "程序由 Git 取得，且不在 main 分支，请使用 Git 更新。"
        if kind == "plugin":
            return "程序由 DeepSeek Harness 安装，请使用原来的安装命令重新安装插件。"
        return ""

    def state(self):
        saved, now, kind, settings = self.saved(), self.installed(), self.kind(), self.settings()
        info = saved.get("latest") or {}
        newer = order(info.get("version")) > order(now)
        manual = self.manual(kind) if newer else ""
        out = {"running": __version__, "installed": now, "restart": now != __version__, "restartable": bool(self.restart), "git": kind == "git",
               "latest": info.get("version"), "checked": saved.get("checked"), "error": saved.get("error"), "last": saved.get("last"),
               "available": newer, "installable": newer and not manual, "manual": manual, "active": self.active, "say": self.say,
               "notes": [n for n in info.get("notes", []) if order(n["version"]) > order(now)] if newer else [],
               "tasks": [TASKS[k] for k in TASKS if k in users(self.root)], "settings": settings,
               "mirrors": [{"id": i, "source": s, "name": n} for i, s, n, _ in self.every()]}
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
        """本机现有的镜像清单，不联网。刚取得的优先，否则用较新的一份。"""
        kept, found = self.saved().get("lines") or {}, []
        for text in (kept.get("text"), BUILT_IN.read_text("utf-8")):
            with contextlib.suppress(ValueError, KeyError, TypeError, StopIteration, AttributeError):
                found.append(parse_lines(text))
        fresh = 0 <= time.time() - kept.get("at", 0) < 6 * HOUR
        return (found[0] if fresh else max(found, key=lambda x: x[0]))[1] if found else []

    def every(self):
        return DIRECT + self.lines()

    def chosen(self):
        """设置中选择的线路，自动时为全部。"""
        mirror = self.settings()["mirror"]
        lines = [x for x in self.every() if mirror in ("auto", x[0])]
        if not lines:
            raise ClassroomError("所选的线路已失效，请在更新设置中重新选择。")
        return lines

    def address(self, line, version=None):
        """版本信息的地址；指定版本时为安装包的地址。"""
        _, source, _, shape = line
        file = f"algotrace-{version}.tgz" if version else INFO
        path = {"site": f"algotrace/{file}", "github": f"{REPO}/releases/{f'download/v{version}' if version else 'latest/download'}/{file}",
                "npm": f"{PACKAGE}/-/{file}" if version else PACKAGE}[source]
        return shape.replace("{url}", self.roots[source] + path).replace("{path}", path)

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
        return len(got) / max(time.monotonic() - began, .001) if got.startswith(b"\x1f\x8b") else 0

    def ways(self, version):
        """-> [(名称, 安装包的地址)]，快的在前。相差不到两成时按清单的先后，不通的留在最后。"""
        ways = [(x[2], self.address(x, version)) for x in self.chosen()]
        if len(ways) > 1:
            with ThreadPoolExecutor(len(ways)) as pool:
                left = list(zip(ways, pool.map(lambda w: self.speed(w[1]), ways)))
            ways = []
            while left:
                top = max(v for _, v in left)
                ways.append(left.pop(next(i for i, (_, v) in enumerate(left) if v >= top * .8))[0])
        return ways

    def download(self, info):
        """-> 与签名中的摘要一致的安装包。已经下载过时直接使用。"""
        kept = self.here / "package.tgz"
        with contextlib.suppress(OSError):
            data = kept.read_bytes()
            if matches(data, info["integrity"]):
                return data
        if self.settings()["mirror"] == "auto":
            self.refresh_lines()
        why = []
        for name, url in self.ways(info["version"]):
            self.tell(f"正在从 {name} 下载")
            try:
                data, began = io.BytesIO(), time.monotonic()
                with self.open(url, 20) as r:
                    size = int(r.headers.get("Content-Length") or 0)
                    while True:
                        part = r.read1(1 << 16)
                        if not part:
                            break
                        data.write(part)
                        if data.tell() > LIMIT:
                            raise OSError("返回的内容过长")
                        if time.monotonic() - began > 600:
                            raise OSError("下载时间过长")
                        if size:
                            self.say = f"正在从 {name} 下载，{min(data.tell() * 100 // size, 100)}%"
                data = data.getvalue()
                if not matches(data, info["integrity"]):
                    raise OSError("内容与签名不一致，已丢弃")
                with contextlib.suppress(OSError):      # 存不下时，安装前重新下载
                    kept.write_bytes(data)
                return data
            except (OSError, HTTPException, ValueError) as e:
                why.append(f"{name}：{reason(e)}")
        raise ClassroomError("下载失败。\n" + "\n".join(why))

    # ── 检查 ──
    def ask(self, lines, enough=()):
        """同时查询各条线路，enough 中的任意一条成功后不再等待。-> ([(编号, 版本信息)], [失败的原因])"""
        answers, found, why, end = Queue(), [], {x[0]: f"{x[2]}：连接超时" for x in lines}, time.monotonic() + 15

        def one(line):
            try:
                answers.put((line, parse_info(line[1], self.read(self.address(line), 8 << 20, 8, {"Accept": "application/vnd.npm.install-v1+json"} if line[1] == "npm" else ())), None))
            except Exception as e:
                answers.put((line, None, e))
        for x in lines:
            threading.Thread(target=one, args=(x,), daemon=True).start()
        for _ in lines:
            try:
                line, info, e = answers.get(timeout=max(end - time.monotonic(), .01))
            except Empty:
                break
            if info:
                found.append((line[0], info))
                del why[line[0]]
                if line[0] in enough:
                    break
            else:
                why[line[0]] = f"{line[2]}：{reason(e)}"
        return found, list(why.values())

    def query(self):
        """自动时先直接查询，GitHub 和 npm 都不通才查询镜像。镜像的内容可能较旧，取其中最新的版本。"""
        official = ("github", "npm")
        if self.settings()["mirror"] == "auto":
            found, why = self.ask(DIRECT, official)
            if not any(i in official for i, _ in found):
                self.refresh_lines()
                more = self.ask(self.lines())
                found, why = found + more[0], why + more[1]
        else:
            found, why = self.ask(self.chosen())
        if not found:
            raise ClassroomError("无法查询新版本，请检查网络，或在更新设置中更换线路、填写代理。\n" + "\n".join(why))
        best, old = max((x for _, x in found), key=lambda x: order(x["version"])), self.saved().get("latest") or {}
        if old.get("integrity") and order(old["version"]) > order(best["version"]) and not any(i in official for i, _ in found):
            best = {k: old[k] for k in ("version", "integrity")}
        now, notes = self.installed(), []
        if order(best["version"]) > order(now):
            try:
                with tarfile.open(fileobj=io.BytesIO(self.download(best)), mode="r:gz") as z:
                    notes = [n for n in parse_notes(z.extractfile("package/CHANGELOG.md").read().decode("utf-8")) if order(n["version"]) > order(now)]
            except (ClassroomError, tarfile.TarError, OSError, EOFError, KeyError, AttributeError, ValueError):
                pass        # 仍然提示有新版本，安装时会重新下载并说明原因
            notes = notes or [{"version": best["version"], "text": f"未能取得更新日志，请在发布页查看：{PAGE}"}]
        self.save(checked=int(time.time()), error=None, latest={**best, "notes": notes})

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
            if not (self.saved().get("latest") or {}).get("integrity"):
                self.query()
            info, old, kind = self.saved()["latest"], self.installed(), self.kind()
            new = info["version"]
            if order(new) <= order(old):
                return
            if expect and expect != new:
                raise ClassroomError(f"已有更新的版本 {new}，请重新确认。")
            if self.manual(kind):
                raise ClassroomError(self.manual(kind))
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

    def unpack(self, data):
        """-> 安装包里的文件，已放在 .update/new"""
        new, top, names = self.here / "new", "package/", []
        shutil.rmtree(new, ignore_errors=True)
        try:
            with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as z:
                total = 0
                for x in z:
                    if x.isdir():
                        continue
                    total += x.size
                    if total > 4 * LIMIT:
                        raise ClassroomError("安装包的内容过大，已中止更新。")
                    name, parts = x.name[len(top):], x.name[len(top):].split("/")
                    if not x.isreg() or not x.name.startswith(top) or parts[0].lower().rstrip(". ") in KEEP_OUT or any(p in ("", ".", "..") or re.search(r'[\\:*?"<>|]', p) for p in parts):
                        raise ClassroomError("安装包中含有异常的文件路径，已中止更新。")
                    (new / name).parent.mkdir(parents=True, exist_ok=True)
                    (new / name).write_bytes(z.extractfile(x).read())
                    names.append(name)
        except (tarfile.TarError, EOFError, zlib.error, gzip.BadGzipFile):
            raise ClassroomError("无法打开安装包，已中止更新。") from None
        return names

    def replace(self, info):
        names = self.unpack(self.download(info))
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
        with contextlib.suppress(OSError):
            (self.here / "package.tgz").unlink()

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
    ap.add_argument("--mirror", help="检查和下载的线路：auto、site（官网）、github、npm，或镜像的编号")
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
