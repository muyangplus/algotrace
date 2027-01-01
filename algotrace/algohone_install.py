"""把算砚装进算迹自己的文件夹，不用管理员权限，不改全局的 Node.js、npm 和 PATH。

  ~/.algotrace/algohone/<版本>/   算砚的程序，取自 npm，按 npm 给出的 sha512 核对
  ~/.algotrace/node/<版本>/       电脑上没有 Node.js 20 以上时才下载的官方 node 程序
  ~/.algotrace/algohone.json      正在用哪一份

先在临时文件夹里下载、核对并试运行，都成功才换上，所以断网或中断不影响原来的版本。
题目、站点连接和比赛计划由算砚自己保存在别处，安装、更新和卸载都不碰它们。
"""
import base64
import hashlib
import io
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile
from http.client import HTTPException
from pathlib import Path, PurePosixPath
from urllib import request

from .classroom import ClassroomError

HIDE = 0x08000000 if os.name == "nt" else 0
PACKAGE = "@muyangplus/algohone"
# 依次尝试，后一个是国内镜像
REGISTRIES = ("https://registry.npmjs.org", "https://registry.npmmirror.com")
NODE_SITES = ("https://nodejs.org/dist", "https://registry.npmmirror.com/-/binary/node")
NODE_LEAST = 20
# 版本和校验值写在这里，从镜像下载也能核对。来自 https://nodejs.org/dist/v26.15.1/SHASUMS256.txt
NODE = "v26.15.1"
NODE_FILES = {
    ("win", "x64"): ("zip", "d2547f11d5f9b9d227c73ae32ce7c47ea9acfdf1fe77421268909c5e0c37de1e"),
    ("win", "arm64"): ("zip", "41319cc1ed09ff2ec785fcc23343867d03e9479c5ebed3546a7fa50fb220729a"),
    ("darwin", "x64"): ("tar.gz", "e03baed9ebdf74d98987bff133984d3546458ace517fe6669c6e995ff0c61a32"),
    ("darwin", "arm64"): ("tar.gz", "61736b6519adcc3142aba5a7cffe0763cd750f96b58a27ea4c95f109d9fe6515"),
    ("linux", "x64"): ("tar.gz", "1866b4e5a0116e006cdffd40c32980429760613406df18fa5e8900efd0a662cd"),
    ("linux", "arm64"): ("tar.gz", "445cbe20f8dd106dabd470c81bcb0f7758684dac81dc2b68dffcb8af6de927b5"),
}
LIMIT = 200 * 1024 * 1024


def base():
    return Path(os.environ.get("ALGOTRACE_HOME") or Path.home() / ".algotrace")


def current():
    """-> {"version", "command"}；没有由算迹安装，或文件不全时是 None。"""
    try:
        saved = json.loads((base() / "algohone.json").read_text("utf-8"))
        version, node = str(saved["version"]), saved["node"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    cli = base() / "algohone" / version / "lib" / "cli.js"
    node = str(base() / "node" / node / node_name()) if node else shutil.which("node")
    return {"version": version, "command": [node, str(cli)]} if node and cli.is_file() and Path(node).is_file() else None


def node_name():
    return "node.exe" if os.name == "nt" else "node"


def run(argv):
    try:
        r = subprocess.run(argv, capture_output=True, timeout=30, creationflags=HIDE)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout.decode("utf-8", "replace").strip() if r.returncode == 0 else ""


def system_node():
    """电脑上已有的 Node.js 是否够新。"""
    exe = shutil.which("node")
    found = re.match(r"v(\d+)\.", run([exe, "--version"])) if exe else None
    return bool(found) and int(found[1]) >= NODE_LEAST


def fetch(urls, say=None):
    """依次尝试几个地址，都不行时再试一轮（网络偶尔会断）。-> (内容, 用上的地址)"""
    why = {}
    for i, url in enumerate([*urls, *urls]):
        if i == len(urls):
            time.sleep(1)
        try:
            with request.urlopen(request.Request(url, headers={"User-Agent": "algotrace"}), timeout=20) as r:
                total, got, shown, data = int(r.headers.get("content-length") or 0), 0, 0, io.BytesIO()
                while True:
                    part = r.read(1 << 16)
                    if not part:
                        break
                    data.write(part)
                    got += len(part)
                    if got > LIMIT:
                        raise OSError("文件太大")
                    if say and total and got * 4 // total > shown:
                        shown = got * 4 // total
                        say(f"  已下载 {shown * 25}%，共 {total / 1048576:.0f} MB")
                if total and got != total:
                    raise OSError("下载不完整")
            return data.getvalue(), url
        except (OSError, HTTPException, ValueError) as e:
            why[url.split("/")[2]] = getattr(e, "reason", None) or e
    raise ClassroomError("下载失败，请检查网络后重试。已安装的内容未改动。\n"
                         + "\n".join(f"{k}：{v}" for k, v in why.items()))


def latest():
    """-> 最新正式版的 {"version", "integrity", "urls", "mirror"}"""
    data, url = fetch([f"{r}/{PACKAGE.replace('/', '%2f')}/latest" for r in REGISTRIES])
    try:
        info = json.loads(data)
        version, integrity = info["version"], info["dist"]["integrity"]
        if not re.fullmatch(r"\d+\.\d+\.\d+[-.\w]*", version) or not integrity.startswith("sha512-"):
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ClassroomError("无法解析 npm 返回的版本信息，请稍后再试。") from None
    name = PACKAGE.split("/")[1]
    return {"version": version, "integrity": integrity, "mirror": not url.startswith(REGISTRIES[0]),
            "urls": [f"{r}/{PACKAGE}/-/{name}-{version}.tgz" for r in REGISTRIES]}


def unpack(data, folder):
    """解开 npm 的安装包。只写普通文件，并且只写在 folder 里。"""
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
        for m in tar:
            parts = PurePosixPath(m.name).parts[1:]
            if not m.isfile() or not parts:
                continue
            if m.name.startswith("/") or any(p == ".." or "\\" in p or ":" in p for p in parts):
                raise ClassroomError("安装包中含有异常的文件路径，已中止安装。")
            to = folder.joinpath(*parts)
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_bytes(tar.extractfile(m).read())


def node_kind():
    system = {"Windows": "win", "Darwin": "darwin", "Linux": "linux"}.get(platform.system())
    machine = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower())
    return system, machine


def get_node(folder, say):
    """下载官方的 Node.js，只留下 node 这一个程序和许可证。"""
    kind = node_kind()
    if kind not in NODE_FILES:
        raise ClassroomError(f"没有适用于本机的 Node.js 安装包，请先从 https://nodejs.org 安装 Node.js {NODE_LEAST} 或更高版本。")
    suffix, digest = NODE_FILES[kind]
    name = f"node-{NODE}-{kind[0]}-{kind[1]}"
    say(f"下载 Node.js {NODE}")
    data, _ = fetch([f"{s}/{NODE}/{name}.{suffix}" for s in NODE_SITES], say)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ClassroomError("下载的 Node.js 与官方校验值不一致，已中止安装。请更换网络后重试。")
    inside = f"{name}/node.exe" if kind[0] == "win" else f"{name}/bin/node"
    folder.mkdir(parents=True)
    if suffix == "zip":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            program, text = z.read(inside), z.read(f"{name}/LICENSE")
    else:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            program, text = tar.extractfile(inside).read(), tar.extractfile(f"{name}/LICENSE").read()
    (folder / "LICENSE").write_bytes(text)
    (folder / node_name()).write_bytes(program)
    (folder / node_name()).chmod(0o755)


def place(made, to):
    """把准备好的文件夹换上去。"""
    to.parent.mkdir(parents=True, exist_ok=True)
    if to.exists():
        shutil.rmtree(to, ignore_errors=True)
    try:
        os.replace(made, to)
    except OSError:
        raise ClassroomError(f"无法写入 {to}。请关闭正在使用的算砚页面后重试。") from None


def install(say=print):
    """安装，或更新到最新的正式版。-> 版本号"""
    have = current()
    say("查询算砚的最新版本")
    new = latest()
    if have and have["version"] == new["version"] and run([*have["command"], "--version"]) == new["version"]:
        say(f"已经是最新版本 {new['version']}")
        return new["version"]
    base().mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".new-", dir=base(), **({"ignore_cleanup_errors": True} if sys.version_info >= (3, 10) else {})) as tmp:
        tmp = Path(tmp)
        own = not system_node()
        node = base() / "node" / NODE / node_name()
        if own and not run([str(node), "--version"]):
            get_node(tmp / "node", say)
            node = tmp / "node" / node_name()
            if not run([str(node), "--version"]):
                raise ClassroomError("下载的 Node.js 无法在本机运行，已中止安装。可能被安全软件拦截，或操作系统版本过低。")
        say(f"下载算砚 {new['version']}" + ("，使用国内镜像" if new["mirror"] else ""))
        data, _ = fetch(new["urls"], say)
        if base64.b64encode(hashlib.sha512(data).digest()).decode() != new["integrity"][len("sha512-"):]:
            raise ClassroomError("下载的算砚与 npm 提供的校验值不一致，已中止安装。请稍后重试。")
        try:
            unpack(data, tmp / "app")
        except (tarfile.TarError, EOFError):
            raise ClassroomError("无法打开算砚的安装包，已中止安装。请稍后重试。") from None
        say("试运行")
        if run([str(node) if own else shutil.which("node"), str(tmp / "app" / "lib" / "cli.js"), "--version"]) != new["version"]:
            raise ClassroomError("安装的算砚无法运行，已保留原有版本。")
        if (tmp / "node").exists():
            place(tmp / "node", base() / "node" / NODE)
        place(tmp / "app", base() / "algohone" / new["version"])
        (tmp / "algohone.json").write_text(json.dumps({"version": new["version"], "node": NODE if own else None}), "utf-8")
        os.replace(tmp / "algohone.json", base() / "algohone.json")
    # 旧版本可能还开着，删不掉就留到下次更新
    for kind, keep in (("algohone", new["version"]), ("node", NODE if own else None)):
        for old in (base() / kind).glob("*"):
            if old.name != keep:
                shutil.rmtree(old, ignore_errors=True)
    say(f"算砚 {new['version']} 安装完成")
    return new["version"]


def uninstall():
    """只删除算迹装的程序。-> 是否有东西可删"""
    found = [p for p in (base() / "algohone", base() / "node", base() / "algohone.json") if p.exists()]
    if not found:
        return False
    # 先整个改名：Windows 上正在使用时改不了名，这样不会只删掉一半
    gone = []
    try:
        for p in found:
            away = p.with_name(f".old-{os.getpid()}-{p.name}")
            os.replace(p, away)
            gone.append((p, away))
    except OSError:
        for p, away in gone:
            os.replace(away, p)
        raise ClassroomError("算砚正在使用，无法卸载。请关闭算砚页面后重试。") from None
    for _, away in gone:
        shutil.rmtree(away, ignore_errors=True) if away.is_dir() else away.unlink()
    return True
