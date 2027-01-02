"""加密保存密码和密钥。"""
import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from pathlib import Path
from unittest import mock

from algotrace import connect, gcm, providers, vault
from algotrace.claude_cli import ModelError
from algotrace.engines import Way
from algotrace.vault import LOCKED, LOST, Vault, VaultError
from algotrace.web import Web
from tests.test_algogauge import TOKEN
from tests.test_algogauge import Fake as Gauge
from tests.test_personal import Fake as Oj

SITE, PASSWORD = "https://oj.example.com", "密码-pass-word"


class Cipher(unittest.TestCase):
    def test_known_answers(self):
        """NIST 的 AES-256-GCM 样例，说明各系统的加密库结果相同。"""
        h = bytes.fromhex
        self.assertTrue(gcm.READY)
        out, tag = gcm.run(bytes(32), bytes(12), bytes(16), b"")
        self.assertEqual((out.hex(), tag.hex()), ("cea7403d4d606b6e074ec5d3baf39d18", "d0d1c8a799996bf0265b98b5d48ab919"))
        out, tag = gcm.run(
            h("feffe9928665731c6d6a8f9467308308" * 2), h("cafebabefacedbaddecaf888"),
            h("d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a721c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b39"),
            h("feedfacedeadbeeffeedfacedeadbeefabaddad2"))
        self.assertEqual(out.hex(), "522dc1f099567d07f47f37a32a84427d643a8cdcbfe5c0c97598a2bd2555d1aa8cb08e48590dbb3da7b08b1056828838c5f61e6393ba7a0abcc9f662")
        self.assertEqual(tag.hex(), "76fc6ece0f4e1768cddf8853bb2d551b")

    def test_tampering(self):
        key = os.urandom(32)
        for data in (b"", b"x", os.urandom(1000)):
            blob = gcm.seal(key, data, b"a")
            self.assertEqual(gcm.unseal(key, blob, b"a"), data)
            self.assertNotEqual(gcm.seal(key, data, b"a"), blob)
            for wrong in ((os.urandom(32), blob, b"a"), (key, blob, b"b"), (key, blob[:-1] + bytes([blob[-1] ^ 1]), b"a"),
                          (key, bytes([blob[0] ^ 1]) + blob[1:], b"a"), (key, blob[:20], b"a")):
                with self.assertRaises(gcm.Broken):
                    gcm.unseal(*wrong)


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root, self.home = Path(d.name) / "data", Path(d.name) / "home"
        self.root.mkdir()
        for p in (mock.patch.dict(os.environ, {"ALGOTRACE_HOME": str(self.home)}), mock.patch.dict(vault.COST, n=2 ** 10)):
            p.start()
            self.addCleanup(p.stop)
        for name in ("HOJ_USER", "HOJ_PASSWORD", "HOJ_TOKEN", "ALGOGAUGE_TOKEN", "DEEPSEEK_API_KEY"):
            os.environ.pop(name, None)
        self.vault = Vault(self.root)

    def serve(self, fake):
        server = HTTPServer(("127.0.0.1", 0), fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return f"http://127.0.0.1:{server.server_port}"


class Saving(Base):
    def test_key_file(self):
        self.assertIsNone(self.vault.get("oj", SITE))
        self.assertFalse(self.home.exists())        # 不保存就不写任何东西
        self.vault.put("oj", SITE, {"username": "t", "password": PASSWORD})
        self.vault.put("api", "https://a.example", "key-one")
        self.vault.put("api", "https://a.example", "key-two")
        text = self.vault.path.read_text("utf-8")
        for word in (PASSWORD, "key-one", "key-two", json.dumps(PASSWORD)):
            self.assertNotIn(word, text)
        again = Vault(self.root)
        self.assertEqual((again.get("oj", SITE)["password"], again.get("api", "https://a.example")), (PASSWORD, "key-two"))
        self.assertEqual([x["slot"] for x in again.show()["list"]], [SITE, "https://a.example"])
        if os.name != "nt":
            self.assertEqual((self.home / "secret.key").stat().st_mode & 0o777, 0o600)
        # 换了地址的密文不能用，防止密码发往别处
        data = json.loads(text)
        data["list"][0]["slot"] = "https://evil.example"
        self.vault.path.write_text(json.dumps(data), "utf-8")
        with self.assertRaises(VaultError):
            again.get("oj", "https://evil.example")

    def test_copied_folder(self):
        self.vault.put("api", SITE, "k")
        for other in (None, "00" * 32, "坏"):
            (self.home / "secret.key").unlink(missing_ok=True)
            if other:
                (self.home / "secret.key").write_text(other, "utf-8")
            self.assertEqual(self.vault.show()["error"], LOST)
            for f in (lambda: self.vault.get("api", SITE), lambda: self.vault.put("api", SITE, "x"), lambda: self.vault.protect("long-enough")):
                with self.assertRaisesRegex(VaultError, "无法读取"):
                    f()
        self.vault.clear()
        self.vault.put("api", SITE, "new")
        self.assertEqual(self.vault.get("api", SITE), "new")

    def test_master(self):
        self.vault.put("api", SITE, "k")
        with self.assertRaisesRegex(VaultError, "至少"):
            self.vault.protect("short")
        self.vault.protect("first-master")
        (self.home / "secret.key").unlink()     # 不再依赖密钥文件
        other = Vault(self.root)
        self.assertTrue(other.show()["locked"])
        for f in (lambda: other.get("api", SITE), other.ready):
            with self.assertRaises(VaultError) as e:
                f()
            self.assertEqual(str(e.exception), LOCKED)
        with self.assertRaisesRegex(VaultError, "不正确"):
            other.unlock("wrong-master")
        other.unlock("first-master")
        self.assertEqual(other.get("api", SITE), "k")
        with self.assertRaisesRegex(VaultError, "不正确"):
            other.protect("second-master", "wrong-master")
        other.protect("second-master", "first-master")
        self.assertTrue(self.vault.show()["locked"])        # 另一个程序改过主密码，原来的不能再用
        other.protect("", "second-master")
        self.assertEqual(Vault(self.root).get("api", SITE), "k")
        self.assertNotIn("first-master", other.path.read_text("utf-8"))

    def test_remove(self):
        self.vault.put("api", SITE, "k")
        self.vault.protect("first-master")
        other = Vault(self.root)
        other.remove("api", SITE)       # 忘记主密码也能删除
        self.assertEqual((other.show()["list"], other.show()["master"]), ([], True))
        other.clear()
        self.assertFalse(other.path.exists())
        self.vault.path.write_text("{坏", "utf-8")
        self.assertEqual(self.vault.show()["error"], LOST)
        self.vault.clear()
        self.assertEqual(self.vault.show()["error"], "")

    def test_not_available(self):
        with mock.patch.object(gcm, "READY", False):
            self.assertFalse(self.vault.show()["ready"])
            with self.assertRaisesRegex(VaultError, "加密库"):
                self.vault.ready()
        with mock.patch.dict(os.environ, {"ALGOTRACE_HOME": str(self.root / "x")}), self.assertRaisesRegex(VaultError, "数据文件夹"):
            self.vault.ready()


class Keys(Base):
    def test_remember(self):
        way, base = Way(path=self.root / "private" / "engine.json", vault=self.vault), providers.PRESETS["deepseek"]["base"]
        way.change({"engine": "api", "base": base, "key": "key-one", "model": "m"})
        self.assertFalse(self.vault.path.exists())      # 没有选择就不保存
        way.change({"remember": True})
        self.assertNotIn("key-one", json.dumps(way.show()) + way.path.read_text("utf-8"))
        again = Way(path=way.path, vault=Vault(self.root))
        self.assertEqual((again.key(), again.show()["saved"], again.show()["key"]), ("key-one", [base], True))
        self.assertEqual(Way(path=way.path).key(), "")      # 对外接口和 MCP 不提供
        again.change({"base": "https://other.example", "remember": True})
        self.assertEqual(again.key(), "")       # 换了地址，不把原来的密钥发过去
        again.change({"base": base, "remember": False})
        self.assertEqual((again.key(), again.saved(base)), ("key-one", False))       # 本次仍可使用
        again.change({"key": "key-two", "remember": True})
        self.vault.protect("first-master")
        locked = Way(path=way.path, vault=Vault(self.root))
        with self.assertRaisesRegex(ModelError, "主密码"):
            locked.ask()
        with self.assertRaisesRegex(ModelError, "主密码"):
            locked.change({"key": "k3", "remember": True})
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "env"}):
            self.assertEqual(locked.key(), "env")


class Pages(Base):
    def setUp(self):
        super().setUp()
        self.open()

    def open(self):
        """打开网页；再次调用相当于重新启动。"""
        self.web = Web(self.root, lambda: "2027-01-01")
        server = self.web.server()
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]

    def call(self, path, body=None, status=200):
        c = HTTPConnection("127.0.0.1", self.port)
        c.request("GET" if body is None else "POST", path, None if body is None else json.dumps(body), {"X-Token": self.web.token})
        r = c.getresponse()
        text = r.read().decode()
        c.close()
        self.assertEqual(r.status, status, text)
        self.assertNotIn("right-pass", text)
        self.assertNotIn(TOKEN, text)
        return json.loads(text)

    def job(self, path, **body):
        key = self.call(path, body)["job"]
        while (j := self.call("/api/works/job?id=" + key))["running"]:
            pass
        return j["error"] or j["result"]

    def test_personal(self):
        base = self.serve(Oj)
        login = {"url": base, "username": "user_me", "password": "right-pass"}
        contests = f"/api/me/contests?base={base}"
        self.call("/api/me/mode", {"mode": "me"})
        self.call("/api/me/login", login)
        self.open()
        self.assertIn("请先登录", self.call(contests, status=400)["error"])
        self.call("/api/me/login", {**login, "password": "wrong", "remember": "on"}, 400)
        self.assertEqual(self.call("/api/vault")["list"], [])       # 登录成功才保存
        self.call("/api/me/login", {**login, "remember": "on"})
        self.open()
        self.assertEqual(self.call("/api/me/home")["signed"], [base])
        self.assertEqual(self.call(contests)["page"], 1)
        # 主密码
        self.call("/api/vault/master", {"password": "first-master"})
        self.open()
        self.assertEqual(self.call("/api/me/home")["signed"], [])
        self.assertIn("主密码", self.call(contests, status=400)["error"])
        self.call("/api/vault/unlock", {"password": "wrong"}, 400)
        self.call("/api/vault/unlock", {"password": "first-master"})
        self.assertEqual(self.call(contests)["page"], 1)
        # 删除后，内存中的登录也失效
        self.assertEqual(self.call("/api/vault/remove", {"kind": "oj", "slot": base})["list"], [])
        self.call(contests, status=400)
        # 保存的密码已更换：只试一次，改为重新输入
        self.web.vault.put("oj", base, {"username": "user_me", "password": "old"})
        self.assertIn("登录失败", self.call(contests, status=400)["error"])
        self.assertEqual(self.call(contests, status=400)["error"], "请先登录")
        self.assertEqual(self.call("/api/me/home")["signed"], [])
        self.call("/api/me/login", login)       # 取消勾选后登录，删除原来保存的
        self.assertEqual(self.call("/api/vault")["list"], [])
        self.call("/api/me/login", {**login, "remember": "on"})
        self.call("/api/me/clear", {"sure": True})
        self.assertFalse(self.web.vault.path.exists())

    def test_gauge(self):
        Gauge.gone, Gauge.seen, Gauge.integration, Gauge.made, Gauge.permissions, Gauge.asks = set(), [], True, [], [], []
        url = self.serve(Gauge)
        self.assertIsNone(self.job("/api/gauge/connect", url=url, token=TOKEN, remember="on"))
        self.open()
        self.assertTrue(self.call("/api/works")["gauge"]["saved"])
        self.assertIsNone(self.job("/api/gauge/connect", url=url, token="", remember="on"))
        self.assertIn("请填写令牌", self.job("/api/gauge/connect", url=url.replace("127.0.0.1", "localhost"), token=""))
        self.call("/api/vault/remove", {"all": True})
        gauge = self.call("/api/works")["gauge"]
        self.assertEqual((gauge["saved"], gauge["connected"]), (False, False))


class CommandLine(Base):
    def run_connect(self, *args, typed=(), status=0):
        out, typed = io.StringIO(), list(typed)
        ask = mock.Mock(side_effect=lambda _: typed.pop(0))
        with contextlib.redirect_stdout(out), mock.patch("builtins.input", ask), mock.patch("getpass.getpass", ask), \
                mock.patch.object(connect, "sync"):
            try:
                connect.main([self.base + "/contest/1", "--once", "--out", str(self.root), *args], None)
                code = 0
            except SystemExit as e:
                code = e.code
        self.assertEqual((code, typed), (status, []), out.getvalue())
        return out.getvalue()

    def test_connect(self):
        self.base = self.serve(Oj)
        self.run_connect(typed=["user_me", "right-pass"])
        self.assertFalse(self.vault.path.exists())
        self.assertIn("已加密保存", self.run_connect("--remember", typed=["user_me", "right-pass"]))
        self.assertIn("使用已保存", self.run_connect())
        self.vault.protect("first-master")
        self.run_connect(typed=["first-master"])
        self.assertIn("主密码不正确", self.run_connect(typed=["wrong", "user_me", "right-pass"]))
        self.assertIn("已删除", self.run_connect("--forget"))
        self.run_connect(typed=["user_me", "right-pass"])
        for log in self.root.rglob("*.log"):
            self.assertNotIn("right-pass", log.read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
