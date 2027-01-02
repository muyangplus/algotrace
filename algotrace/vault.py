"""加密保存使用者选择记住的 OJ 密码、算衡令牌和 API 密钥。默认不保存。

种类有三种：oj 是 OJ 的用户名和密码，gauge 是算衡的令牌，api 是模型接口的密钥。

data/private/secrets.json   密文，使用 AES-256-GCM。地址和保存时间不加密
~/.algotrace/secret.key     本机的密钥文件，由程序生成。与数据文件夹分开，复制或备份数据时不会一起带走

设置主密码后，改用由主密码计算的密钥，不再使用密钥文件；主密码不保存，每次启动后输入一次。
密码只交给登录和调用接口的代码，不写进日志和命令参数，页面、对外接口和 MCP 都读不到。
"""
import base64
import hashlib
import json
import os
import threading
import time
from pathlib import Path

from . import gcm
from .algohone_install import base as home
from .classroom import ClassroomError, read
from .connect import dump

COST = {"n": 2 ** 17, "r": 8, "p": 1}
SHORTEST = 8
LOCKED = "已保存的密码和密钥由主密码保护，请先输入主密码。网页在「设置」中输入，命令行请重新运行命令。"
LOST = "无法读取已保存的密码和密钥：本机的密钥文件缺失或不匹配，可能是数据来自另一台电脑。请在网页的「设置」中全部清除，然后重新保存。"


class VaultError(ClassroomError):
    """消息直接给使用者看，不含密码。"""


def label(kind, slot):
    """一起校验，防止把密文换到别的地址下面，使密码发往别处。"""
    return f"algotrace/1/{kind}/{slot}".encode()


def seal(key, kind, slot, value):
    return base64.b64encode(gcm.seal(key, json.dumps(value, ensure_ascii=False).encode(), label(kind, slot))).decode()


def unseal(key, kind, slot, text):
    try:
        return json.loads(gcm.unseal(key, base64.b64decode(text), label(kind, slot)))
    except (gcm.Broken, ValueError, TypeError):
        raise VaultError(LOST) from None


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, **COST, maxmem=2 ** 28, dklen=32)


class Vault:
    """每次都重新读文件，命令行和网页可以同时使用。主密码算出的密钥只留在内存中。"""

    def __init__(self, root):
        self.root, self.path = Path(root), Path(root) / "private" / "secrets.json"
        self.master, self.lock = None, threading.RLock()

    def data(self):
        found = read(self.path, {})
        return {"salt": found.get("salt"), "check": found.get("check"), "list": found.get("list") or []}

    def write(self, data):
        if data["list"] or data["salt"]:
            dump(self.path, {k: v for k, v in data.items() if v})
        elif self.path.exists():
            self.path.unlink()

    # ── 密钥 ──
    def file(self, make):
        path = home() / "secret.key"
        if self.root.resolve() in path.resolve().parents:
            raise VaultError("密钥文件不能位于数据文件夹中。请更换数据文件夹，或设置主密码。")

        def load():
            try:
                key = bytes.fromhex(path.read_text("ascii").strip())
            except (OSError, ValueError):
                key = b""
            return key if len(key) == 32 else None
        if make and not load():
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_name(f"{path.name}.{os.getpid()}.part")
            with open(os.open(part, os.O_CREAT | os.O_TRUNC | os.O_WRONLY, 0o600), "w", encoding="ascii") as f:
                f.write(os.urandom(32).hex())
            os.replace(part, path)
        key = load()
        if not key:
            raise VaultError(LOST)
        return key

    def key(self, data, make=False):
        """现在能用的密钥。不能用时说明原因。"""
        if not gcm.READY:
            raise VaultError("当前的 Python 中未找到可用的加密库，不能保存密码和密钥。")
        if data["salt"] and not self.master:
            raise VaultError(LOCKED)
        key = self.master if data["salt"] else self.file(make and not data["list"])
        if data["check"]:
            try:
                unseal(key, "check", "", data["check"])
            except VaultError:
                if data["salt"]:        # 另一个程序刚改过主密码
                    self.master = None
                    raise VaultError(LOCKED) from None
                raise
        return key

    # ── 保存和读取 ──
    def ready(self):
        """能不能保存。先问一次，免得登录之后才发现存不了。"""
        with self.lock:
            self.key(self.data(), True)

    def has(self, kind, slot):
        """是否保存过，不管现在能不能读出。"""
        return any((x["kind"], x["slot"]) == (kind, slot) for x in self.show()["list"])

    def get(self, kind, slot):
        """-> 保存的内容，没有保存时是 None。有但读不出时说明原因。"""
        with self.lock:
            data = self.data()
            found = next((x for x in data["list"] if x["kind"] == kind and x["slot"] == slot), None)
            return found and unseal(self.key(data), kind, slot, found["data"])

    def put(self, kind, slot, value):
        with self.lock:
            data = self.data()
            key = self.key(data, True)
            data["check"] = data["check"] or seal(key, "check", "", "")
            data["list"] = [x for x in data["list"] if (x["kind"], x["slot"]) != (kind, slot)]
            data["list"].append({"kind": kind, "slot": slot, "at": time.strftime("%Y-%m-%dT%H:%M"), "data": seal(key, kind, slot, value)})
            self.write(data)

    def remove(self, kind, slot):
        with self.lock:
            data = self.data()
            left = [x for x in data["list"] if (x["kind"], x["slot"]) != (kind, slot)]
            if len(left) < len(data["list"]):
                self.write({**data, "list": left})

    def clear(self):
        """删除全部内容和主密码。忘记主密码时也能用。"""
        with self.lock:
            self.master = None
            if self.path.exists():
                self.path.unlink()

    # ── 主密码 ──
    def unlock(self, password):
        with self.lock:
            data = self.data()
            if data["salt"]:
                key = derive(str(password or ""), base64.b64decode(data["salt"]))
                try:
                    unseal(key, "check", "", data["check"])
                except VaultError:
                    raise VaultError("主密码不正确") from None
                self.master = key

    def protect(self, new, old=""):
        """设置、更换或取消主密码，new 为空时取消。已保存的内容随之重新加密。"""
        new = str(new or "")
        if new and len(new) < SHORTEST:
            raise VaultError(f"主密码至少 {SHORTEST} 个字符")
        if new and not hasattr(hashlib, "scrypt"):
            raise VaultError("当前的 Python 不支持主密码")
        with self.lock:
            data = self.data()
            if data["salt"]:
                self.unlock(old)
            key = self.key(data, True)
            values = [(x, unseal(key, x["kind"], x["slot"], x["data"])) for x in data["list"]]
            salt = os.urandom(16) if new else None
            key = derive(new, salt) if new else self.file(True)
            self.write({"salt": salt and base64.b64encode(salt).decode(), "check": seal(key, "check", "", ""),
                        "list": [{**x, "data": seal(key, x["kind"], x["slot"], value)} for x, value in values]})
            self.master = key if new else None

    # ── 给页面 ──
    def show(self):
        """保存了哪些地址，不含密码和用户名。"""
        with self.lock:
            try:
                data, why = self.data(), ""
            except ClassroomError:
                return {"ready": gcm.READY, "master": False, "locked": False, "error": LOST, "list": []}
            locked = bool(data["salt"]) and not self.master
            try:
                if data["check"] and not locked:
                    self.key(data)
            except VaultError as e:
                why, locked = str(e), bool(data["salt"]) and not self.master
            return {"ready": gcm.READY, "master": bool(data["salt"]), "locked": locked, "error": "" if locked else why,
                    "list": [{k: x[k] for k in ("kind", "slot", "at")} for x in data["list"]]}


def routes(web):
    """forget 里登记的函数在删除后调用，把内存中的也去掉。"""
    vault = web.vault

    @web.route("GET", "/api/vault", lock=False)
    def show(query):
        return vault.show()

    @web.route("POST", "/api/vault/unlock", lock=False)
    def unlock(v):
        vault.unlock(v.get("password"))
        return vault.show()

    @web.route("POST", "/api/vault/master", lock=False)
    def master(v):
        vault.protect(v.get("password"), v.get("old"))
        return vault.show()

    @web.route("POST", "/api/vault/remove", lock=False)
    def remove(v):
        """不指明地址时删除全部。"""
        gone = [(x["kind"], x["slot"]) for x in vault.show()["list"]]
        if v.get("all") is True:
            vault.clear()
        else:
            gone = [x for x in gone if x == (v.get("kind"), v.get("slot"))]
            for x in gone:
                vault.remove(*x)
        for x in gone:
            for forget in web.forget:
                forget(*x)
        return vault.show()
