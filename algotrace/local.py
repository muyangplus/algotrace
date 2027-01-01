"""只给本机用的网页服务：检查来源和令牌，讲评页面和平台共用。"""
import json
import secrets
from http.server import BaseHTTPRequestHandler

POLICY = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; "
          "frame-ancestors 'none'")


class LocalHandler(BaseHTTPRequestHandler):
    token = ""
    policy = POLICY
    limit = 10000       # 一次最多收多少字节

    def log_message(self, *a):
        pass

    def send(self, body, kind="application/json", status=200):
        body = body.encode() if isinstance(body, str) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.common()
        self.wfile.write(body)

    def common(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", self.policy)
        self.end_headers()

    def allowed(self, page=False):
        # 只认本机地址，防止别的网页借浏览器访问这里
        port = self.server.server_address[1]
        if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
            self.send("不允许", "text/plain", 403)
            return False
        if not page and not secrets.compare_digest((self.headers.get("X-Token") or "").encode(), self.token.encode()):
            self.send("页面已过期，请刷新", "text/plain", 403)
            return False
        return True

    def body(self):
        """读 JSON 对象；不对就直接回复，返回 None。"""
        size = self.headers.get("Content-Length") or "0"
        size = int(size) if size.isascii() and size.isdigit() else self.limit + 1
        if size > self.limit:
            return self.send("内容过长", "text/plain", 413)
        try:
            value = json.loads(self.rfile.read(size))
        except ValueError:
            value = None
        return value if isinstance(value, dict) else self.send("请求格式不正确", "text/plain", 400)
