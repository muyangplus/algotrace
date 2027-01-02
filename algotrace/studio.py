"""python -m algotrace review <比赛数据文件夹>：在浏览器里讲评代码。

只在本机 127.0.0.1 上开网页，别的电脑打不开。只读取 code/、problems/、contest.json，从不读取 private/。
"""
import argparse
import getpass
import json
import re
import secrets
import sys
import webbrowser
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from .busy import using
from .claude_cli import ModelError
from .engines import EFFORTS, ENGINES, Way
from .local import LocalHandler
from .providers import PRESETS
from .review import ReviewError, check_open, prepare, review, verdict
from .vault import Vault, VaultError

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
    return {"title": data["contest"].get("title") or "比赛", "note": "学生以编号表示，姓名不显示，也不发送给模型",
            "problems": [p for p in problems if p["id"] in used], "items": items}


class Studio:
    def __init__(self, folder, way=None, token=None, people=None, note=None):
        """people 是场内编号 -> 全部比赛里的编号，平台里显示后者。"""
        self.folder, self.way, self.people = folder, way or Way(), people or {}
        self.note = note
        self.token = token or secrets.token_urlsafe(24)

    def list(self):
        found = listing(self.folder)
        found["note"], found["solo"] = self.note or found["note"], bool(self.note)
        for x in found["items"]:
            x["who"] = self.people.get(x["who"], x["who"])
        found["items"].sort(key=lambda x: (x["problem"], int(x["who"][1:]), x["no"]))
        return found

    def get(self, name):
        if not NAME.fullmatch(name) or not (self.folder / "code" / name).is_file():
            return None
        path = self.folder / "review" / f"{Path(name).stem}.json"
        if path.exists():
            r = json.loads(path.read_text("utf-8"))
            return {**r, "verdict": verdict(r)}
        return {"code": (self.folder / "code" / name).read_text("utf-8"), "text": ""}

    def handler(studio):
        class Handler(ReviewHandler):
            token = studio.token

            def do_GET(self):
                url = urlsplit(self.path)
                if not self.page(url.path, page="review") and self.allowed():
                    self.review_get(studio, url.path, url.query)

            def do_POST(self):
                if self.allowed():
                    body = self.body()
                    if body is not None:
                        self.review_post(studio, self.path, body)
        return Handler


class ReviewHandler(LocalHandler):
    """讲评的接口。单独打开时在根地址，平台里在 /review/<比赛>/ 下面。"""

    def review_get(self, studio, path, query):
        if path == "/api/list":
            self.send(studio.list())
        elif path == "/api/get":
            r = studio.get((parse_qs(query).get("name") or [""])[0])
            self.send(r) if r else self.send("未找到该代码", "text/plain", 404)
        elif path == "/api/engine":
            self.send(studio.way.show())
        else:
            self.send("未找到该页面", "text/plain", 404)

    def review_post(self, studio, path, body):
        if path in ("/api/engine", "/api/models"):
            try:
                self.send({"models": studio.way.list(body)} if path == "/api/models" else studio.way.change(body) or studio.way.show())
            except ModelError as e:
                self.send(str(e), "text/plain", 400)
        elif path == "/api/review" and NAME.fullmatch(str(body.get("name"))):
            self.stream(studio, body["name"])
        else:
            self.send("未找到该操作", "text/plain", 404)

    def stream(self, studio, name):
        if not studio.way.lock.acquire(blocking=False):
            return self.send("正在讲评另一份代码，请等待完成", "text/plain", 409)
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
                with using("review"):
                    r = review(studio.folder, name, on, studio.way.model, studio.way.effort, studio.way.ask(), studio.way.label())
                print("  " + "，".join(f"{k} {v} 秒" for k, v in r["seconds"].items()), flush=True)
            except (ReviewError, ModelError, OSError) as e:
                print(f"  [错误] {e}", flush=True)
                on("error", str(e))
        finally:
            studio.way.lock.release()


def main(argv):
    ap = argparse.ArgumentParser(prog="algotrace review", description="在浏览器中讲评比赛代码")
    ap.add_argument("folder", help="connect 取得的比赛文件夹，例如 data/oj.example.com-1001")
    ap.add_argument("--engine", choices=tuple(ENGINES), help="讲评使用的平台或接口，默认为上次选择的，首次为 cli（Claude Code）")
    ap.add_argument("--model", help="模型名称，默认为该平台的默认模型；使用 Claude 以外的 API 时必须填写")
    ap.add_argument("--provider", choices=tuple(PRESETS), help="API 的服务商，与 --engine api 同时使用，默认为上次选择的，首次为 claude")
    ap.add_argument("--base-url", help="自定义的 OpenAI 兼容接口地址，与 --engine api 同时使用")
    ap.add_argument("--effort", choices=EFFORTS, help="思考深度，越深耗时越长")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--only", metavar="文件名", help="不打开网页，仅讲评 code/ 中的指定代码")
    ap.add_argument("--prepare", action="store_true", help="不打开网页，仅为全部题目备题；课前运行可减少等待时间")
    args = ap.parse_args(argv)
    folder = Path(args.folder)
    if not (folder / "contest.json").exists():
        sys.exit("[错误] 该文件夹中没有比赛数据，请先用 connect 取得。")
    try:
        check_open(folder)
    except ReviewError as e:
        sys.exit(f"[错误] {e}")
    try:
        root = folder.resolve().parent
        vault = Vault(root)
        way = Way(args.engine, args.model, args.effort, args.base_url or args.provider and PRESETS[args.provider]["base"], root / "private" / "engine.json", vault)
        if way.engine == "api" and way.saved(way.base) and vault.show()["locked"]:
            vault.unlock(getpass.getpass("主密码（输入时不显示）："))
    except (ModelError, VaultError) as e:
        sys.exit(f"[错误] {e}")
    studio = Studio(folder, way)
    print(f"讲评方式：{way.label()}。题面和去除身份信息后的代码的接收方：{way.to()}。")
    try:
        if args.prepare:
            for p in listing(folder)["problems"]:
                print(f"{p['id']}：", end="", flush=True)
                prepare(folder, p["id"], lambda s: print(s, end="；", flush=True), way.model, way.ask())
                print("备题完成")
            return
        if args.only:
            r = review(folder, args.only, lambda k, v: k == "step" and print(v, flush=True), way.model, way.effort, way.ask(), way.label())
            print(json.dumps(r["seconds"], ensure_ascii=False), "通过验证" if r["ok"] else "未全部通过验证")
            print(f"讲评已保存到 {folder / 'review' / (Path(args.only).stem + '.md')}")
            return
    except (ReviewError, ModelError) as e:
        sys.exit(f"[错误] {e}")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), studio.handler())
    server.daemon_threads = True
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"讲评页面：{url}\n关闭此窗口即可结束。", flush=True)
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
