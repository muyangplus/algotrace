import base64
import contextlib
import hashlib
import io
import json
import os
import tarfile
import zipfile
from pathlib import Path
from unittest import mock

from algotrace import algohone_install as setup
from algotrace import algohone_service, plugins
from algotrace.classroom import ClassroomError
from tests.test_track import Base


def package(version, extra=()):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, text in (("package/lib/cli.js", version), *extra):
            m = tarfile.TarInfo(name)
            m.size = len(text)
            tar.addfile(m, io.BytesIO(text.encode()))
    return out.getvalue()


class Install(Base):
    def setUp(self):
        super().setUp()
        self.place, self.web, self.node = self.root / "at", {}, True
        name = setup.node_name()
        (self.root / "bin").mkdir()
        (self.root / "bin" / name).write_text("", "utf-8")

        def fetch(urls, say=None):
            for url in urls:
                if url in self.web:
                    return self.web[url], url
            raise ClassroomError("下载不了")

        def run(argv):      # 假的 node：打印 cli.js 里写的版本
            return "v26.0.0" if len(argv) == 2 else Path(argv[1]).read_text("utf-8")
        for patch in (mock.patch.dict(os.environ, {"ALGOTRACE_HOME": str(self.place), "AHO_HOME": str(self.root / "none")}),
                      mock.patch.object(setup, "fetch", fetch), mock.patch.object(setup, "run", run),
                      mock.patch.object(setup, "system_node", lambda: self.node),
                      mock.patch.object(setup.shutil, "which", lambda x: str(self.root / "bin" / name) if x == "node" and self.node else None)):
            patch.start()
            self.addCleanup(patch.stop)

    def release(self, version, registry=0, data=None, integrity=None):
        r = setup.REGISTRIES[registry]
        data = data or package(version)
        self.web = {f"{r}/@muyangplus%2falgohone/latest": json.dumps({"version": version, "dist": {
            "integrity": integrity or "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()}}).encode(),
            f"{r}/@muyangplus/algohone/-/algohone-{version}.tgz": data}

    def quiet(self, call, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            call(*args)
        return out.getvalue()

    def test_install_update_uninstall(self):
        self.release("0.8.0")
        self.quiet(setup.install)
        self.assertEqual(algohone_service.command(), setup.current()["command"])
        self.assertEqual(algohone_service.environment()["AHO_NO_UPDATE"], "1")
        self.assertIn("已经是最新", self.quiet(setup.install))
        self.release("0.9.0", registry=1)
        self.assertIn("使用国内镜像", self.quiet(setup.install))
        self.assertEqual([p.name for p in (self.place / "algohone").iterdir()], ["0.9.0"])
        self.assertTrue(setup.uninstall())
        self.assertEqual(list(self.place.iterdir()), [])
        self.assertFalse(setup.uninstall())
        self.assertNotIn("AHO_NO_UPDATE", algohone_service.environment())

    def test_failure_keeps_old(self):
        self.release("0.8.0")
        self.quiet(setup.install)
        bad = package("0.9.0", [("package/../../evil", "x")])
        for prepare in (lambda: self.web.clear(), lambda: self.release("0.9.0", integrity="sha512-AAAA"),
                        lambda: self.release("0.9.0", data=bad), lambda: self.release("0.9.0", data=package("0.1.0")),
                        lambda: self.release("../x")):
            prepare()
            with self.assertRaises(ClassroomError):
                self.quiet(setup.install)
            self.assertEqual(setup.current()["version"], "0.8.0")
            self.assertEqual(sorted(p.name for p in self.place.iterdir()), ["algohone", "algohone.json"])

    def test_brings_node(self):
        self.node = False
        self.release("0.8.0")
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            z.writestr(f"node-{setup.NODE}-win-x64/node.exe", "program")
            z.writestr(f"node-{setup.NODE}-win-x64/LICENSE", "text")
        self.web[f"{setup.NODE_SITES[1]}/{setup.NODE}/node-{setup.NODE}-win-x64.zip"] = out.getvalue()
        run = setup.run     # 还没下载的 node 要像真的一样没有回答
        with mock.patch.object(setup, "node_kind", lambda: ("win", "x64")), \
                mock.patch.object(setup, "run", lambda argv: run(argv) if Path(argv[0]).exists() else ""):
            with self.assertRaisesRegex(ClassroomError, "校验值"):
                self.quiet(setup.install)
            self.assertIsNone(setup.current())
            with mock.patch.dict(setup.NODE_FILES, {("win", "x64"): ("zip", hashlib.sha256(out.getvalue()).hexdigest())}):
                self.quiet(setup.install)
        self.assertEqual(Path(setup.current()["command"][0]).read_text("utf-8"), "program")
        with mock.patch.object(setup, "node_kind", lambda: ("win", "x86")), self.assertRaisesRegex(ClassroomError, "nodejs.org"):
            setup.get_node(self.root / "n", lambda _: None)

    def test_command(self):
        self.release("0.8.0")
        with mock.patch("builtins.input", lambda _: "n"):
            self.assertIn("已取消", self.quiet(plugins.main, ["install", "algohone"]))
        self.assertIsNone(setup.current())
        with mock.patch("builtins.input", lambda _: "y"):
            self.quiet(plugins.main, ["install", "algohone"])
        entry = next(p for p in plugins.CATALOG if p["id"] == "algohone")
        found = plugins.status([{**entry, "probe": lambda: "0.10.0"}])[0]
        self.assertEqual((found["installable"], found["own"], found["ready"]), (True, "0.8.0", True))
        self.assertIn("均已保留", self.quiet(plugins.main, ["uninstall", "algohone"]))


class Fetch(Base):
    def test_next_address_and_offline(self):
        class Answer(io.BytesIO):
            headers = {"content-length": "2"}

        def opened(req, timeout):
            if "bad" in req.full_url:
                raise OSError("断网")
            return Answer(b"ok" if "good" in req.full_url else b"o")
        with mock.patch.object(setup.request, "urlopen", opened), mock.patch.object(setup.time, "sleep"):
            self.assertEqual(setup.fetch(["https://bad/x", "https://good/x"]), (b"ok", "https://good/x"))
            with self.assertRaisesRegex(ClassroomError, "(?s)未改动.*bad：断网.*half：下载不完整"):
                setup.fetch(["https://bad/x", "https://half/x"])
            answers = iter([OSError("断网"), OSError("断网"), Answer(b"ok")])      # 都断过一次，第二轮成功
            with mock.patch.object(setup.request, "urlopen", side_effect=answers):
                self.assertEqual(setup.fetch(["https://a/x", "https://b/x"]), (b"ok", "https://a/x"))
