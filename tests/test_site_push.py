"""推送到官网：清单的内容和签名，以及上传的步骤。"""
import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from algotrace import signature, update

TOOLS = Path(__file__).resolve().parent.parent / "tools"


@unittest.skipUnless(shutil.which("openssl"), "需要 openssl")
class SitePush(unittest.TestCase):
    def test_sign_and_push(self):
        sys.path.insert(0, str(TOOLS))
        self.addCleanup(sys.path.remove, str(TOOLS))
        import release_assets
        import site_sign
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        d = Path(d.name)
        subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout", "-out", str(d / "key")], check=True, capture_output=True)
        public = base64.b64encode(subprocess.run(["openssl", "ec", "-in", str(d / "key"), "-pubout", "-outform", "DER"], check=True, capture_output=True).stdout).decode()
        key, out, data = (d / "key").read_text(), d / "site", os.urandom(3 << 19)
        integrity = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
        info = {"version": "1.2.3", "integrity": integrity, "signature": release_assets.sign(signature.message("1.2.3", integrity), key)}
        out.mkdir()
        (out / "algotrace-1.2.3.tgz").write_bytes(data + b"x")
        (out / update.INFO).write_text(json.dumps(info))
        with mock.patch.object(signature, "KEYS", [public]):
            self.assertRaises(SystemExit, site_sign.make, out, key)      # 更新包被改动
            (out / "algotrace-1.2.3.tgz").write_bytes(data)
            self.assertEqual(site_sign.make(out, key), "1.2.3")
            self.assertEqual(update.parse_info((out / "version.json").read_bytes()), {"version": "1.2.3", "integrity": integrity})
        signed = json.loads((out / "version.signed.json").read_bytes())
        self.assertEqual(base64.b64decode(signed["payload"]), (out / "version.json").read_bytes())
        self.assertEqual(len(base64.b64decode(signed["signature"])), 64)

        got, steps = bytearray(), []

        class Site(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                url, body = urlsplit(self.path), self.rfile.read(int(self.headers["Content-Length"]))
                steps.append((url.path, self.headers["Authorization"]))
                if url.path.endswith("/part"):
                    self.server.at = int(parse_qs(url.query)["at"][0])
                    got[self.server.at:] = body
                    answer = {"have": len(got)}
                elif url.path.endswith("/done"):
                    answer = {"version": "1.2.3"}
                else:
                    files = json.loads(base64.b64decode(json.loads(json.loads(body)["signed"])["payload"]))["files"].values()
                    answer = {"id": 7, "version": "1.2.3", "now": "", "files": [{**f, "have": 0} for f in files]}
                answer = json.dumps(answer).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)
        server = HTTPServer(("127.0.0.1", 0), Site)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        r = subprocess.run([sys.executable, str(TOOLS / "site_push.py"), "--to", f"http://127.0.0.1:{server.server_port}/api", "--channel", "release", str(out)],
                           env={**os.environ, "DOWNLOADS_TOKEN": "t", "PYTHONUTF8": "1", "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}, capture_output=True)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        self.assertEqual(bytes(got), data)
        self.assertEqual(([p for p, _ in steps], {a for _, a in steps}), (["/api/downloads/push", "/api/downloads/push/part", "/api/downloads/push/part", "/api/downloads/push/7/done"], {"Bearer t"}))


if __name__ == "__main__":
    unittest.main()
