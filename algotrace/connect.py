"""python -m algotrace connect <比赛网址>：登录 HOJ，取得成绩和代码，存到本机。

账号密码在本机输入，只留在内存里；也可以用环境变量 HOJ_USER、HOJ_PASSWORD 或 HOJ_TOKEN。
每次按回车重新取一遍，只下载新的代码。
"""
import argparse
import getpass
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from . import hoj
from .anonymize import clean, extension
from .hoj_client import HojClient, HojError, parse_url
from .hydro_export import ExportError
from .timeline import build

SUBMISSION = ("submitId", "displayId", "submitTime", "status", "score", "language")
CONTEST = ("title", "type", "oiRankScoreType", "startTime", "endTime")


def dump(path, value):
    """写完再换名，中途退出不会留下半个文件。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1), "utf-8")
    os.replace(part, path)


def load(path):
    return json.loads(path.read_text("utf-8")) if path.exists() else {}


def statement(p):
    parts = [f"# {p.get('title') or ''}", f"时间限制 {p.get('timeLimit')} ms，内存限制 {p.get('memoryLimit')} MB"]
    for key, title in (("description", "题目描述"), ("input", "输入格式"), ("output", "输出格式"),
                       ("examples", "样例"), ("hint", "说明")):
        if p.get(key):
            parts.append(f"## {title}\n\n{p[key]}")
    return "\n\n".join(parts) + "\n"


def sync(client, cid, folder, page, say=print):
    """取一遍数据写进 folder。学生一律用 S1、S2……；姓名对照只写在 private/ 里。"""
    raw = client.contest(cid)
    private = folder / "private"
    people = load(private / "names.json")
    for s in raw["submissions"]:
        people.setdefault(s["uid"], {"id": f"S{len(people) + 1}"})
    names = {(raw["contest"] or {}).get("author")}
    for r in raw["rank"]:
        people.setdefault(r["uid"], {"id": f"S{len(people) + 1}"}).update(
            username=r.get("username"), realname=r.get("realname"))
        names.update(r.get(k) for k in ("username", "realname", "nickname"))
    names.update(s.get("username") for s in raw["submissions"])
    dump(private / "names.json", people)

    texts = {}
    for p in raw["problems"]:
        label = re.sub(r"\W", "_", p["displayId"])
        path = folder / "problems" / f"{label}.md"
        if not path.exists():
            dump(path, statement(client.problem(cid, p["displayId"])))
        texts[p["displayId"]] = path.read_text("utf-8")

    ranked = {r["uid"] for r in raw["rank"]}
    state = load(private / "state.json")
    count, new, held, denied, subs = {}, [], [], 0, []
    for s in raw["submissions"]:
        who = people[s["uid"]]["id"]
        key = who, s["displayId"]
        count[key] = count.get(key, 0) + 1
        sub = {"uid": who, **{k: s.get(k) for k in SUBMISSION}}
        subs.append(sub)
        if s["uid"] not in ranked:
            continue
        ext = extension(s.get("language"))
        file = f"{who}-{re.sub(chr(92) + 'W', '_', s['displayId'])}-{count[key]}.{ext or 'txt'}"
        old = state.get(str(s["submitId"]))
        if old is None:
            code = client.code(s["submitId"])
            if code is None:
                denied += 1
                continue
            text, reasons = clean(code, ext, names, texts.get(s["displayId"], ""))
            old = {"file": file, "reasons": reasons}
            dump((private / "check" if reasons else folder / "code") / file, text)
            state[str(s["submitId"])] = old
            dump(private / "state.json", state)
            (held if reasons else new).append(file)
        sub["code"] = None if old["reasons"] else "code/" + old["file"]
    data = {
        "contest": {k: raw["contest"].get(k) for k in CONTEST},
        "problems": [{k: p.get(k) for k in ("displayId", "displayTitle")} for p in raw["problems"]],
        "submissions": subs,
        "rank": [{"uid": people[r["uid"]]["id"], "submissionInfo": r.get("submissionInfo")} for r in raw["rank"]],
    }
    dump(folder / "contest.json", data)
    s, board, cells, notes = hoj.read(data)
    trace = build(s, board, False, cells, notes)
    dump(folder / "trace.json", trace)
    dump(folder / "report.html", page(trace))
    say(f"{len(trace['students'])} 人，{len(s)} 份提交，新取得 {len(new)} 份代码；"
        f"与榜单核对 {trace['checked']} 格，{len(trace['mismatches'])} 格不一致")
    if denied:
        say(f"注意：{denied} 份代码没有权限读取。HOJ 只让比赛创建者、超级管理员和团队管理员看比赛代码。")
    if held:
        say(f"注意：{len(held)} 份代码拿不准有没有身份信息，放在 private/check 里，请你看过再决定：{'、'.join(held)}")
    return {"new": new, "held": held, "denied": denied, "trace": trace}


def sign_in(client):
    token = os.environ.get("HOJ_TOKEN")
    if token:
        return client.use_token(token)
    user = os.environ.get("HOJ_USER") or input("HOJ 用户名：").strip()
    client.login(user, os.environ.get("HOJ_PASSWORD") or getpass.getpass("密码（输入时不显示）："))


def main(argv, page):
    ap = argparse.ArgumentParser(prog="algotrace connect", description="登录 HOJ，取得一场比赛的成绩和代码")
    ap.add_argument("url", help="比赛页面的网址")
    ap.add_argument("--out", default="data", help="存放的文件夹，默认 data")
    ap.add_argument("--once", action="store_true", help="只取一次就退出")
    args = ap.parse_args(argv)
    try:
        base, cid = parse_url(args.url)
        site = urlsplit(base)
        if site.scheme == "http" and site.hostname not in ("localhost", "127.0.0.1", "::1"):
            print("注意：这个网址不是 https，密码会明文经过网络。")
            if input("仍然继续请输入 y：").strip().lower() != "y":
                return
        client = HojClient(base)
        sign_in(client)
        folder = Path(args.out) / f"{re.sub(r'[^A-Za-z0-9.-]', '_', site.netloc)}-{cid}"
        print(f"已登录。数据存放在 {folder.resolve()}")
        while True:
            try:
                sync(client, cid, folder, page)
            except HojError as e:
                if args.once:
                    raise
                print(f"[错误] {e}")
            if args.once or input("按回车再取一次，输入 q 退出：").strip().lower() == "q":
                return
    except (HojError, ExportError) as e:
        sys.exit(f"[错误] {e}")
    except (KeyboardInterrupt, EOFError):
        print()
