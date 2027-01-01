"""python -m algotrace review <比赛数据文件夹>：在浏览器里讲评代码。

只在本机 127.0.0.1 上开网页，别的电脑打不开。只读取 code/、problems/、contest.json，从不读取 private/。
"""
import argparse
import json
import os
import re
import secrets
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import claude_api, claude_cli
from .claude_cli import ClaudeError
from .review import ReviewError, prepare, review, verdict

NAME = re.compile(r"(S\d+)-(\w+)-(\d+)\.(c|cpp)")


def listing(folder):
    data = json.loads((folder / "contest.json").read_text("utf-8"))
    scores = {s["code"][5:]: s.get("score") for s in data["submissions"] if s.get("code")}
    items = []
    for p in (folder / "code").glob("*"):
        m = NAME.fullmatch(p.name)
        if m:
            items.append({"name": p.name, "who": m[1], "problem": m[2], "no": int(m[3]), "score": scores.get(p.name),
                          "done": (folder / "review" / f"{p.stem}.json").exists()})
    items.sort(key=lambda x: (x["problem"], int(x["who"][1:]), x["no"]))
    used = {x["problem"] for x in items}
    problems = [{"id": re.sub(r"\W", "_", p["displayId"]), "title": p.get("displayTitle") or ""} for p in data["problems"]]
    return {"title": data["contest"].get("title") or "比赛", "note": "学生用编号表示，姓名不显示，也不发给 Claude",
            "problems": [p for p in problems if p["id"] in used], "items": items}


class Studio:
    def __init__(self, folder, engine="cli", model="opus", effort="medium"):
        self.folder, self.engine, self.model, self.effort = folder, engine, model, effort
        self.key = ""
        self.token = secrets.token_urlsafe(24)
        self.lock = threading.Lock()

    def ask(self):
        return claude_cli.ask if self.engine == "cli" else claude_api.asker(self.key)

    def get(self, name):
        if not NAME.fullmatch(name) or not (self.folder / "code" / name).is_file():
            return None
        path = self.folder / "review" / f"{Path(name).stem}.json"
        if path.exists():
            r = json.loads(path.read_text("utf-8"))
            return {**r, "verdict": verdict(r)}
        return {"code": (self.folder / "code" / name).read_text("utf-8"), "text": ""}

    def handler(studio):
        class Handler(BaseHTTPRequestHandler):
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
                self.send_header("Content-Security-Policy", "default-src 'none'; script-src 'unsafe-inline'; "
                                 "style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'")
                self.end_headers()

            def allowed(self, page=False):
                # 只认本机地址，防止别的网页借浏览器访问这里
                port = self.server.server_address[1]
                if self.headers.get("Host") not in (f"127.0.0.1:{port}", f"localhost:{port}"):
                    self.send("不允许", "text/plain", 403)
                    return False
                if not page and not secrets.compare_digest(self.headers.get("X-Token") or "", studio.token):
                    self.send("页面已经过期，请刷新", "text/plain", 403)
                    return False
                return True

            def do_GET(self):
                url = urlsplit(self.path)
                if not self.allowed(url.path == "/"):
                    return
                if url.path == "/":
                    page = Path(__file__).with_name("review.html").read_text("utf-8")
                    self.send(page.replace("/*TOKEN*/", studio.token), "text/html")
                elif url.path == "/api/list":
                    self.send(listing(studio.folder))
                elif url.path == "/api/get":
                    r = studio.get((parse_qs(url.query).get("name") or [""])[0])
                    self.send(r) if r else self.send("没有这份代码", "text/plain", 404)
                elif url.path == "/api/engine":
                    self.send({"engine": studio.engine, "key": bool(studio.key or os.environ.get("ANTHROPIC_API_KEY")),
                               "host": claude_api.host()})
                else:
                    self.send("没有这个页面", "text/plain", 404)

            def do_POST(self):
                if not self.allowed():
                    return
                size = int(self.headers.get("Content-Length") or 0)
                if size > 10000:
                    return self.send("内容太长", "text/plain", 413)
                try:
                    body = json.loads(self.rfile.read(size))
                except ValueError:
                    return self.send("格式不对", "text/plain", 400)
                if self.path == "/api/engine" and body.get("engine") in ("cli", "api"):
                    studio.engine = body["engine"]
                    studio.key = (body.get("key") or "").strip() or studio.key
                    self.send({"ok": True})
                elif self.path == "/api/review" and NAME.fullmatch(str(body.get("name"))):
                    self.stream(body["name"])
                else:
                    self.send("没有这个操作", "text/plain", 404)

            def stream(self, name):
                if not studio.lock.acquire(blocking=False):
                    return self.send("正在讲评另一份代码，请等它完成", "text/plain", 409)
                try:
                    self.send_response(200)
                    self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
                    self.common()

                    def on(kind, value):
                        if kind == "done":
                            value = {**value, "verdict": verdict(value)}
                        try:
                            self.wfile.write((json.dumps([kind, value], ensure_ascii=False) + "\n").encode())
                            self.wfile.flush()
                        except OSError:
                            pass        # 页面关了也继续做完，结果会存下来

                    print(f"讲评 {name}", flush=True)
                    try:
                        r = review(studio.folder, name, on, studio.model, studio.effort, studio.ask())
                        print("  " + "，".join(f"{k} {v} 秒" for k, v in r["seconds"].items()), flush=True)
                    except (ReviewError, ClaudeError, OSError) as e:
                        print(f"  [错误] {e}", flush=True)
                        on("error", str(e))
                finally:
                    studio.lock.release()
        return Handler


def main(argv):
    ap = argparse.ArgumentParser(prog="algotrace review", description="在浏览器里讲评一场比赛的代码")
    ap.add_argument("folder", help="connect 取得的比赛文件夹，例如 data/oj.example.com-1001")
    ap.add_argument("--engine", choices=("cli", "api"), default="cli", help="cli 用本机已登录的 Claude Code（默认），api 用 API 密钥")
    ap.add_argument("--model", default="opus")
    ap.add_argument("--effort", choices=("low", "medium", "high"), default="medium", help="想得多深，越深越慢")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--only", metavar="文件名", help="不开网页，只讲评 code/ 里的这一份")
    ap.add_argument("--prepare", action="store_true", help="不开网页，只给全部题目备题，课前运行可以省下等待")
    args = ap.parse_args(argv)
    folder = Path(args.folder)
    if not (folder / "contest.json").exists():
        sys.exit("[错误] 这个文件夹里没有比赛数据，请先用 connect 取得。")
    studio = Studio(folder, args.engine, args.model, args.effort)
    if args.engine == "api" and claude_api.host():
        print(f"注意：代码会发给 {claude_api.host()}，不是 Claude 官方接口。")
    try:
        if args.prepare:
            for p in listing(folder)["problems"]:
                print(f"{p['id']}：", end="", flush=True)
                prepare(folder, p["id"], lambda s: print(s, end="；", flush=True), args.model, studio.ask())
                print("好了")
            return
        if args.only:
            r = review(folder, args.only, lambda k, v: k == "step" and print(v, flush=True), args.model, args.effort, studio.ask())
            print(json.dumps(r["seconds"], ensure_ascii=False), "通过验证" if r["ok"] else "没有全部通过验证")
            print(f"讲评在 {folder / 'review' / (Path(args.only).stem + '.md')}")
            return
    except (ReviewError, ClaudeError) as e:
        sys.exit(f"[错误] {e}")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), studio.handler())
    server.daemon_threads = True
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"讲评页面：{url}\n关掉这个窗口就结束。", flush=True)
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
