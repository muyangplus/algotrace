"""python -m algotrace connect <比赛网址>：登录 HOJ，取得成绩和代码，存到本机。

账号密码在本机输入，默认只留在内存里，--remember 加密保存，见 vault.py；也可以用环境变量 HOJ_USER、HOJ_PASSWORD 或 HOJ_TOKEN。
每次按回车重新取一遍，只下载新的代码。
"""
import argparse
import getpass
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

from . import classroom, hoj, personal
from .anonymize import clean, extension
from .hoj_client import HojClient, HojError, parse_url
from .hydro_export import ExportError
from .timeline import build

SUBMISSION = ("submitId", "displayId", "submitTime", "status", "score", "language")
CONTEST = ("title", "type", "oiRankScoreType", "startTime", "endTime")


def dump(path, value):
    """写完再换名，中途退出不会留下半个文件。Windows 上别的程序正在读这个文件时换不了，等一下再试。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    part.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1), "utf-8")
    for wait in (.05, .1, .2, .4, .8):
        try:
            return os.replace(part, path)
        except PermissionError:
            time.sleep(wait)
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


def numbering(people, root, site):
    """给新学生编号：在别的比赛里有编号的沿用，所以同一站点的各场比赛编号相同。"""
    every = classroom.register(root) if root else None

    def add(uid):
        if uid not in people:
            used = {p["id"] for p in people.values()}
            want = every.id((site, str(uid))) if every else None
            n = len(people) + 1
            while want is None or want in used:
                want, n = f"S{n}", n + 1
            people[uid] = {"id": want}
        return people[uid]
    return add, every


def only_mine(client, raw):
    """个人使用：榜单只留自己那一行，其余的算成平均和名次就丢掉。-> 全体的情况"""
    if not raw["submissions"]:
        raise HojError("当前账号在该比赛中没有提交记录。", final=True)
    uid = raw["submissions"][0]["uid"]
    if not any(r["uid"] == uid for r in raw["rank"]):
        raise HojError("榜单中没有当前账号的成绩。比赛的创建者和管理员不列入榜单。", final=True)
    found = hoj.overall(raw, uid)
    raw["rank"] = [r for r in raw["rank"] if r["uid"] == uid]
    return found


def sync(client, cid, folder, page, say=print, root=None):
    """取一遍数据写进 folder。学生一律用 S1、S2……；姓名对照只写在 private/ 里。

    root 是存放多场比赛的文件夹，给出时编号与其他比赛一致。root 设为“我自己用”时，只取和保存自己的。
    比赛没结束、账号又不能管理这场比赛时，不取代码、题面和标签，结束后再取一次才有。
    """
    me = personal.Me(root) if root else None
    mine = bool(me and me.on)
    raw = client.contest(cid, mine)
    everyone = None
    if mine:
        everyone = only_mine(client, raw)
        me.use(client.base, raw["submissions"][0]["uid"], raw["rank"][0].get("username"))
        me.save()
    ended = hoj.ended(raw["contest"])
    locked = not ended and not client.manages(raw["contest"])
    private = folder / "private"
    people = load(private / "names.json")
    add, every = numbering(people, root, classroom.site(folder))
    if mine:
        every.same((classroom.site(folder), str(raw["submissions"][0]["uid"])))
    for s in raw["submissions"]:
        add(s["uid"])
    names = {(raw["contest"] or {}).get("author")}
    for r in raw["rank"]:
        add(r["uid"]).update(
            username=r.get("username"), realname=r.get("realname"))
        names.update(r.get(k) for k in ("username", "realname", "nickname"))
    names.update(s.get("username") for s in raw["submissions"])
    dump(private / "names.json", people)
    if every:
        every.save()

    # 结束后再取一次标签。有的版本比赛里只在结束前给标签，结束后是空的，就到公开题库里找，还没有就留着以前取到的
    texts, tags = {}, load(folder / "problems" / "tags.json")
    for p in raw["problems"] if not locked else ():
        label = re.sub(r"\W", "_", p["displayId"])
        path = folder / "problems" / f"{label}.md"
        old = tags.get(label)
        if not path.exists() or not old or "problemId" not in old or ended and not old["final"]:
            detail = client.problem(cid, p["displayId"])
            if not path.exists():
                dump(path, statement(detail))
            found = detail.get("tags") or ended and detail.get("problemId") and client.public_tags(detail["problemId"]) or (old or {}).get("tags")
            tags[label] = {"tags": found or [], "final": ended, "problemId": detail.get("problemId")}
            dump(folder / "problems" / "tags.json", tags)
        texts[p["displayId"]] = path.read_text("utf-8")

    ranked = {r["uid"] for r in raw["rank"]}
    state = load(private / "state.json")
    count, wanted, subs = {}, [], []
    for s in raw["submissions"]:
        who = people[s["uid"]]["id"]
        key = who, s["displayId"]
        count[key] = count.get(key, 0) + 1
        sub = {"uid": who, **{k: s.get(k) for k in SUBMISSION}}
        subs.append(sub)
        if s["uid"] in ranked and not locked:
            label = re.sub(r"\W", "_", s["displayId"])
            wanted.append((sub, f"{who}-{label}-{count[key]}.{extension(s.get('language')) or 'txt'}"))

    def save():
        for sub, _ in wanted:
            old = state.get(str(sub["submitId"]))
            if old:
                sub["code"] = None if old["reasons"] else "code/" + old["file"]
        dump(folder / "contest.json", data)

    data = {
        "contest": {k: raw["contest"].get(k) for k in CONTEST},
        "problems": [{k: p.get(k) for k in ("displayId", "displayTitle")} for p in raw["problems"]],
        "submissions": subs,
        "rank": [{"uid": people[r["uid"]]["id"], "submissionInfo": r.get("submissionInfo")} for r in raw["rank"]],
    }
    # 成绩和图先写出来，代码慢慢取
    s, board, cells, notes = hoj.read(data)
    trace = {**build(s, board, False, cells, notes), "locked": locked, **({"overall": everyone} if mine else {})}
    dump(folder / "trace.json", trace)
    dump(folder / "report.html", page(trace))
    save()
    say(f"成绩图已生成：{len(trace['students'])} 人，{len(s)} 份提交；"
        f"与榜单核对 {trace['checked']} 格，{len(trace['mismatches'])} 格不一致")

    new, held, denied, failed = [], [], 0, []
    todo = [w for w in reversed(wanted) if str(w[0]["submitId"]) not in state]      # 新的先取
    for i, (sub, file) in enumerate(todo, 1):
        say(f"正在取得代码 {i}/{len(todo)}：{file}")
        try:
            code = client.code(sub["submitId"])
        except HojError as e:
            failed.append(file)
            say(f"[错误] {file}：{e}")
            if e.final or len(failed) >= 3:
                say("已暂停取得代码，按回车继续。")
                break
            continue
        if code is None:
            denied += 1
            continue
        text, reasons = clean(code, extension(sub["language"]), names, texts.get(sub["displayId"], ""))
        dump((private / "check" if reasons else folder / "code") / file, text)
        state[str(sub["submitId"])] = {"file": file, "reasons": reasons}
        dump(private / "state.json", state)
        (held if reasons else new).append(file)
    save()
    if locked:
        say("比赛未结束，且当前账号无管理权限，因此未取得代码、题面和标签。请在比赛结束后重新取得。")
        return {"new": new, "held": held, "denied": denied, "failed": failed, "trace": trace}
    say(f"新取得 {len(new)} 份代码" + (f"，{len(failed)} 份取得失败" if failed else ""))
    if denied:
        say(f"注意：{denied} 份代码被站点限制查看。" if mine else f"注意：{denied} 份代码无读取权限。HOJ 仅允许比赛创建者、超级管理员和团队管理员查看比赛代码。")
    if held:
        say(f"注意：{len(held)} 份代码可能含有身份信息，已存放在 private/check 中，请人工核对：{'、'.join(held)}")
    return {"new": new, "held": held, "denied": denied, "failed": failed, "trace": trace}


def logger(path, show=True):
    """返回一个 print：同时记到日志文件，出问题时好查。消息里没有密码、令牌和姓名。"""
    def say(text):
        if show:
            print(text, flush=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
    return say


def place(root, base, cid):
    """一场比赛的文件夹：站点-比赛编号。"""
    return Path(root) / f"{re.sub(r'[^A-Za-z0-9.-]', '_', urlsplit(base).netloc)}-{cid}"


def open_vault(vault):
    """设了主密码时，在这里输入。"""
    if vault.show()["locked"]:
        vault.unlock(getpass.getpass("主密码（输入时不显示）："))


def remembered(vault, base):
    """保存过的账号。读不出时说明原因，改为手动输入。"""
    if os.environ.get("HOJ_USER") or os.environ.get("HOJ_PASSWORD") or not vault.has("oj", base):
        return None
    try:
        open_vault(vault)
        return vault.get("oj", base)
    except classroom.ClassroomError as e:
        print(f"注意：{e}")
        return None


def sign_in(client, vault=None, saved=None):
    """saved 是保存过的账号，没有时在这里输入。vault 不为空时，登录成功后保存。"""
    token = os.environ.get("HOJ_TOKEN")
    if token:
        return client.use_token(token)
    if saved:
        return client.login(saved["username"], saved["password"])
    user = os.environ.get("HOJ_USER") or input("HOJ 用户名：").strip()
    password = os.environ.get("HOJ_PASSWORD") or getpass.getpass("密码（输入时不显示）：")
    client.login(user, password)
    if vault:
        vault.put("oj", client.base, {"username": user, "password": password})
        print("已加密保存用户名和密码，下次无需输入。使用 --forget 可以删除。")


def main(argv, page):
    ap = argparse.ArgumentParser(prog="algotrace connect", description="登录 HOJ，取得比赛的成绩和代码")
    ap.add_argument("url", help="比赛页面的网址")
    ap.add_argument("--out", default="data", help="数据文件夹，默认 data")
    ap.add_argument("--once", action="store_true", help="取得一次后退出")
    ap.add_argument("--remember", action="store_true", help="登录后在本机加密保存用户名和密码，下次无需输入。公用电脑请勿使用")
    ap.add_argument("--forget", action="store_true", help="删除该站点已保存的用户名和密码，然后退出")
    args = ap.parse_args(argv)
    if args.remember and (args.forget or os.environ.get("HOJ_TOKEN")):
        ap.error("--remember 不能与 --forget 或环境变量 HOJ_TOKEN 同时使用")
    from .vault import Vault
    try:
        base, cid = parse_url(args.url)
        vault = Vault(args.out)
        if args.forget:
            had = vault.has("oj", base)
            vault.remove("oj", base)
            print("已删除保存的用户名和密码。" if had else "该站点没有保存的用户名和密码。")
            return
        if args.remember:
            open_vault(vault)
            vault.ready()
        site = urlsplit(base)
        if site.scheme == "http" and site.hostname not in ("localhost", "127.0.0.1", "::1"):
            print("注意：该网址未使用 https，密码将以明文传输。")
            if input("输入 y 继续：").strip().lower() != "y":
                return
        client = HojClient(base)
        folder = place(args.out, base, cid)
        say = logger(folder / "connect.log")
        saved = None if args.remember or os.environ.get("HOJ_TOKEN") else remembered(vault, base)
        for left in (2, 1, 0):
            try:
                if saved:
                    print("使用已保存的用户名和密码登录。")
                sign_in(client, vault if args.remember else None, saved)
                break
            except HojError as e:
                say(f"[错误] 登录：{e}")
                saved = None
                if args.once or not left or os.environ.get("HOJ_TOKEN") or os.environ.get("HOJ_PASSWORD"):
                    sys.exit(1)
                print("请重新输入。")
        say(f"已登录。数据存放在 {folder.resolve()}")
        while True:
            try:
                sync(client, cid, folder, page, say, Path(args.out))
            except HojError as e:
                say(f"[错误] {e}")
                if args.once:
                    sys.exit(1)
            if args.once or input("按回车重新取得，输入 q 退出：").strip().lower() == "q":
                return
    except (HojError, ExportError, classroom.ClassroomError) as e:
        sys.exit(f"[错误] {e}")
    except (KeyboardInterrupt, EOFError):
        print()
