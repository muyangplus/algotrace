"""python -m algotrace api <名称> [--root data]：供其他程序调用，用法见 docs/api.md。

标准输入是一个 JSON 对象，标准输出是一行 JSON，格式与 algohone api 相同。
环境变量 ALGOTRACE_API_TOKEN 是令牌，设置后只能做它允许的事；设为空值时拒绝执行；没有设置时不限制，和教师自己运行命令一样。
"""
import argparse
import contextlib
import hashlib
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

from . import algogauge, classroom, connect, stats
from .claude_cli import ModelError
from .classroom import ClassroomError, Topics
from .engines import ENGINES, Way
from .hoj_client import HojClient, HojError, parse_url
from .hydro_export import ExportError
from .plans import merge_students as merge_students_records
from .review import (PREPARE, REVIEW, ReviewError, check_open, examine, facts, fixed_code, given, keep, keep_prep, missing, passed,
                     prepare_prompt, prepared, review, review_prompt, source, statement_of, verdict)
from .roster import KINDS, Roster, check_day
from .tokens import DAYS, PERMISSIONS, WRITE_DAYS, Codes, Refused, Tokens, writes

VERSION = 1
VARIABLE = "ALGOTRACE_API_TOKEN"
LIMIT = 1 << 20
FILE = re.compile(r"(S\d+)-(\w+)-(\d+)\.\w+")
NEED = object()     # 必填
OPERATIONS = {}


def operation(name, permission, two_steps=False, /, **fields):
    """登记一个接口。fields 是要求里的字段：(类型, 默认值)。

    two_steps 的接口收到要求后返回 (预演, 执行)，带上确认码时才执行。
    """
    def add(f):
        OPERATIONS[name] = {"permission": permission, "two_steps": two_steps, "fields": fields, "run": f}
        return f
    return add


def usage(text):
    return Refused("usage", text)


def read_request(text, fields, two_steps):
    try:
        given = json.loads(text) if text.strip() else {}
    except ValueError:
        given = None
    if not isinstance(given, dict):
        raise usage("标准输入应为一个 JSON 对象")
    fields = {**fields, **({"confirm": (str, None)} if two_steps else {})}
    extra = set(given) - set(fields)
    if extra:
        raise usage(f"无法识别的字段：{'、'.join(sorted(extra))}")
    out = {}
    for name, (kind, default) in fields.items():
        value = given.get(name)
        if value is None:
            if default is NEED:
                raise usage(f"缺少 {name}")
            out[name] = default
        elif not isinstance(value, kind) or isinstance(value, bool) and kind is not bool:
            raise usage(f"{name} 的类型不正确")
        elif kind is list and not all(isinstance(x, str) for x in value):
            raise usage(f"{name} 中只能是文字")
        else:
            out[name] = value
    return out


# ── 读比赛 ──

def chosen(root, name):
    """-> (trace, 文件夹, 场内编号 -> 全部比赛里的编号)"""
    for trace, folder in classroom.traces(root):
        if folder.name == name:
            owner, known = classroom.register(root).owner, classroom.accounts(folder)
            trace = classroom.read(folder / "trace.json", trace)        # traces 里没有每次提交
            return trace, folder, {str(s["uid"]): owner[known.get(str(s["uid"]), (folder.name, str(s["uid"])))] for s in trace["students"]}
    raise usage(f"未找到比赛 {name}")


@operation("contests", "read_results")
def contests(root, q, page):
    return {"contests": [{"id": f.name, "title": t["title"], "rule": t["rule"], "begin": t["begin"], "end": t["end"],
                          "students": len(t["students"]), "checked": t["checked"], "mismatches": len(t["mismatches"]),
                          "problems": [{"label": p["label"], "title": p["title"], "full": p["full"]} for p in t["problems"]]}
                         for t, f in classroom.traces(root)]}


@operation("results", "read_results", contest=(str, NEED))
def results(root, q, page):
    t, folder, who = chosen(root, q["contest"])
    label = {str(p["pid"]): p["label"] for p in t["problems"]}
    return {"contest": folder.name, "title": t["title"], "rule": t["rule"], "begin": t["begin"], "end": t["end"],
            "problems": [{"label": p["label"], "title": p["title"], "full": p["full"]} for p in t["problems"]],
            "students": [{"id": who[str(s["uid"])], "total": s["total"], "problems": {label[k]: v for k, v in s["problems"].items()}}
                         for s in t["students"]],
            "mismatches": [{"student": who[str(m["uid"])], "problem": label[str(m["pid"])]} for m in t["mismatches"]
                           if str(m.get("uid")) in who and str(m.get("pid")) in label]}


def files(folder, who):
    found = []
    for path in (folder / "code").glob("*"):
        m = FILE.fullmatch(path.name)
        if m:
            found.append({"file": path.name, "student": who.get(m[1]), "problem": m[2], "no": int(m[3]),
                          "reviewed": (folder / "review" / f"{path.stem}.json").exists()})
    return sorted(found, key=lambda x: (x["problem"], x["file"].split("-")[0], x["no"]))


def one_file(folder, name):
    path = folder / "code" / name
    if not FILE.fullmatch(name) or not path.is_file():
        raise usage(f"未找到代码 {name}")
    return path


@operation("code", "read_code", contest=(str, NEED), file=(str, None))
def code(root, q, page):
    _, folder, who = chosen(root, q["contest"])
    if q["file"] is None:
        return {"files": files(folder, who)}
    path = one_file(folder, q["file"])
    check_open(folder)
    entry = next(x for x in files(folder, who) if x["file"] == path.name)
    done = classroom.read(folder / "review" / f"{path.stem}.json", None)
    return {**entry, "code": path.read_text("utf-8"), "review": done and {"text": done.get("text", ""), "verdict": verdict(done)}}


# ── 跟踪 ──

@operation("tracking", "read_tracking", student=(str, None), group=(str, None), contests=(list, None))
def tracking(root, q, page):
    data = classroom.load(root, q["contests"])
    unknown = set(q["contests"] or []) - {c["id"] for c in data["contests"]}
    if unknown:
        raise usage(f"未找到比赛 {'、'.join(sorted(unknown))}，或该比赛暂无成绩")
    found, people = data["contests"], data["people"]
    if q["group"]:
        roster = Roster(root)
        found, now = roster.limit(found, q["group"]), roster.at(q["group"], date.today().isoformat())
        people = [x for x in people if x in now]
    if q["student"] and q["student"] not in data["people"]:
        raise usage(f"这些比赛中没有学生 {q['student']}")
    who, known = q["student"], stats.boards(found)
    return {"students": [{"id": x, **stats.track(found, x, known)} for x in ([who] if who else people)],
            "topics": stats.by_topic(found, who), "weak": stats.weak(found, who)}


@operation("topics", "read_tracking")
def topics(root, q, page):
    return {"names": [{"name": k, "group": v} for k, v in classroom.GROUP.items()],
            "problems": [{"contest": c["id"], "problem": p["label"], "title": p["title"], "topics": p["topics"],
                          "difficulty": p["difficulty"], "source": p["source"], "confirmed": p["ok"]}
                         for c in classroom.load(root)["contests"] for p in c["problems"]]}


@operation("groups", "read_tracking", day=(str, None))
def groups(root, q, page):
    roster, day = Roster(root), check_day(q["day"] or date.today().isoformat())
    return {"day": day, "groups": [{**g, "students": roster.at(g["id"], day)} for g in roster.groups], "members": roster.history(),
            "undo": roster.changes[-1]["id"] if roster.changes else None}


@operation("names", "read_names")
def names(root, q, page):
    people = classroom.register(root)
    real = classroom.names(root, people)
    return {"students": [{"id": p["id"], "name": real.get(p["id"]), "accounts": [{"site": s, "user": u} for s, u in p["accounts"]]}
                         for p in people.list],
            "maybeSame": [{"students": [a, b], "why": why} for a, b, why in classroom.same_person(root, people)]}


# ── 学生与班级 ──

@operation("add-group", "manage_students", name=(str, NEED), kind=(str, NEED))
def add_group(root, q, page):
    roster = Roster(root)
    g = roster.add_group(q["name"], q["kind"])
    roster.save()
    return {"group": g, "kinds": KINDS}


@operation("rename-group", "manage_students", group=(str, NEED), name=(str, NEED))
def rename_group(root, q, page):
    roster = Roster(root)
    g = roster.rename_group(q["group"], q["name"])
    roster.save()
    return {"group": g}


@operation("remove-group", "manage_students", True, group=(str, NEED))
def remove_group(root, q, page):
    roster = Roster(root)
    g = dict(roster.group(q["group"]))
    roster.remove_group(g["id"])
    return {"lines": [f"删除「{g['name']}」"], "group": g}, lambda: roster.save() or {}


@operation("move", "manage_students", True, students=(list, NEED), day=(str, None), to=(str, None), leave=(str, None))
def move(root, q, page):
    roster, people = Roster(root), classroom.register(root)
    for s in q["students"]:
        people.find(s)
    plan = roster.plan(q["students"], q["day"] or date.today().isoformat(), q["to"], q["leave"])
    shown = {"lines": roster.describe(plan), "plan": plan}
    if plan["errors"] or not plan["go"] + plan["stay"]:
        return shown, None

    def run():
        change = roster.move(q["students"], plan["day"], q["to"], q["leave"])
        roster.save()
        return {"change": change["id"]}
    return shown, run


@operation("undo-move", "manage_students", change=(str, NEED))
def undo_move(root, q, page):
    roster = Roster(root)
    change = roster.undo(q["change"])
    roster.save()
    return {"change": change["id"], "text": change["text"]}


@operation("merge-students", "manage_students", True, keep=(str, NEED), other=(str, NEED))
def merge_students(root, q, page):
    people = classroom.register(root)
    people.merge(q["keep"], q["other"], classroom.load(root)["contests"])
    changed = merge_students_records(root, q["keep"], q["other"])

    def run():
        people.save()
        for x in changed:
            x.save()
        return {}
    return {"lines": [f"{q['other']} 的全部比赛、成员记录、目标和训练记录将并入 {q['keep']}，编号 {q['other']} 不再使用"]}, run


# ── 知识点 ──

def one_problem(root, q):
    trace, folder, _ = chosen(root, q["contest"])
    if q["problem"] not in [p["label"] for p in trace["problems"]]:
        raise usage(f"该比赛中没有题目 {q['problem']}")
    return Topics(root), folder


@operation("set-topics", "manage_topics", contest=(str, NEED), problem=(str, NEED), topics=(list, NEED), difficulty=(int, None))
def set_topics(root, q, page):
    store, folder = one_problem(root, q)
    if not q["topics"]:
        raise usage("topics 不能为空")
    store.set(folder, q["problem"], q["topics"], q["difficulty"])
    store.save()
    return store.get(folder, q["problem"])


@operation("confirm-topics", "manage_topics", contest=(str, NEED), problem=(str, NEED))
def confirm_topics(root, q, page):
    store, folder = one_problem(root, q)
    store.confirm(folder, q["problem"])
    store.save()
    return store.get(folder, q["problem"])


# ── 讲评、取得比赛 ──

@operation("review", "review", contest=(str, NEED), file=(str, NEED), engine=(str, None), model=(str, None))
def review_code(root, q, page):
    """接口地址只用使用者自己保存的，不能由调用方指定，否则密钥和代码会被发到别处。"""
    _, folder, _ = chosen(root, q["contest"])
    one_file(folder, q["file"])
    if q["engine"] not in (None, *ENGINES):
        raise usage(f"engine 只能是 {'、'.join(ENGINES)}")
    way = Way(q["engine"], q["model"], path=root / "private" / "engine.json")
    done = review(folder, q["file"], lambda kind, value: kind == "step" and print(value, flush=True),
                  way.model, way.effort, way.ask(), way.label())
    return {"text": done["text"], "verdict": verdict(done), "verified": done["ok"], "by": way.label()}


# 以下四个接口由调用方自己的模型讲评，算迹只负责备题核对、对拍、验证和保存，见 docs/agents.md

def task(root, q):
    _, folder, _ = chosen(root, q["contest"])
    check_open(folder)
    label = q["problem"] if "problem" in q else source(folder, one_file(folder, q["file"]).name)[0]
    label = classroom.safe(label)
    return folder, label, prepared(folder, label)


@operation("problem", "read_code", contest=(str, NEED), problem=(str, NEED))
def problem(root, q, page):
    folder, label, prep = task(root, q)
    return {"problem": label, "statement": statement_of(folder, label), "prepared": bool(prep)}


@operation("start-review", "review", contest=(str, NEED), file=(str, NEED))
def start_review(root, q, page):
    folder, label, prep = task(root, q)
    code = source(folder, q["file"])[1]
    if not prep:
        return {"prepared": False, "problem": label, "instructions": PREPARE, "task": prepare_prompt(folder, label)}
    found = first_look(folder, q["file"], label, prep)
    return {"prepared": True, "problem": label, "instructions": REVIEW, "task": review_prompt(folder, label, code, facts(found, prep["unique"]))}


def first_look(folder, name, label, prep):
    """原代码的检查结果。保存下来，讲评中的反例才能与保存时的一致。"""
    code = source(folder, name)[1]
    mark = hashlib.sha256((prep["key"] + prep["brute"] + prep["gen"] + code).encode()).hexdigest()
    path = folder / "prep" / "first" / f"{Path(name).stem}.json"
    old = classroom.read(path, {})
    if old.get("mark") != mark:
        found = examine(code, statement_of(folder, label), prep, given(folder, label)[1], folder / "prep" / "bin")
        old = {"mark": mark, "found": found}
        connect.dump(path, old)
    return old["found"]


@operation("prepare", "review", contest=(str, NEED), problem=(str, NEED), unique=(bool, NEED), brute=(str, NEED), gen=(str, NEED))
def prepare_problem(root, q, page):
    folder, label, _ = task(root, q)
    done, error = keep_prep(folder, label, q["unique"], q["brute"], q["gen"])
    return {"prepared": bool(done), "problem": label, "reason": error}


def ready(prep):
    if not prep:
        raise ReviewError("该题尚未备题，或题面、标程有变化。请先调用 start-review，按要求提交暴力解法和生成器。")
    return prep


@operation("examine", "review", contest=(str, NEED), problem=(str, NEED), code=(str, NEED))
def examine_code(root, q, page):
    folder, label, prep = task(root, q)
    found = examine(q["code"], statement_of(folder, label), ready(prep), given(folder, label)[1], folder / "prep" / "bin")
    return {"passed": passed(found, None), "facts": facts(found, prep["unique"])}


@operation("save-review", "review", contest=(str, NEED), file=(str, NEED), text=(str, NEED), by=(str, ""), keep=(bool, False))
def save_review(root, q, page):
    """改好的代码未通过验证时不保存，keep 为 true 时照样保存，并注明未通过。"""
    folder, label, prep = task(root, q)
    if missing(q["text"]):
        raise usage(f"讲评缺少小节：{'、'.join(missing(q['text']))}。标题须与要求完全一致。")
    fix = fixed_code(q["text"])
    if not fix:
        raise usage("「改好的代码」中没有代码块")
    begin = time.monotonic()
    before = first_look(folder, q["file"], label, ready(prep))
    after = examine(fix, statement_of(folder, label), prep, given(folder, label)[1], folder / "prep" / "bin")
    good = passed(after, before)
    if not good and not q["keep"]:
        return {"saved": False, "verified": False, "facts": facts(after, prep["unique"])}
    by = " ".join(q["by"].split())[:60]
    done = keep(folder, q["file"], prep, before, after, q["text"], {"seconds": {"验证": round(time.monotonic() - begin, 1)}, "usd": None, "by": by})
    return {"saved": True, "verified": done["ok"], "verdict": verdict(done)}


@operation("fetch", "fetch", url=(str, NEED), login=(dict, NEED), contest=(int, None), site=(str, None))
def fetch(root, q, page):
    """写了 contest 是算衡，url 是管理端的网址；没写是 HOJ，url 是比赛页面的网址。"""
    login = q["login"]
    if not all(isinstance(x, str) and x for x in login.values()) or set(login) not in ({"token"}, {"user", "password"}):
        raise usage("login 应包含 token，或 user 和 password")
    if q["contest"] is not None:
        if "token" not in login or not re.fullmatch(r"[\x21-\x7e]+", login["token"]):
            raise usage("算衡仅支持令牌，令牌不能包含空格和中文")
        base = algogauge.address(q["url"])
        folder = algogauge.place(root, base, q["contest"], q["site"])
        client = algogauge.Client(base, login["token"])
        client.check()
        done = algogauge.sync(client, q["contest"], folder, page, root, connect.logger(folder / "connect.log"))
        return {"contest": folder.name, "new": done["new"], "held": done["held"], "lost": done["lost"], "warnings": done["trace"]["warnings"]}
    if q["site"]:
        raise usage("site 只用于算衡")
    base, cid = parse_url(q["url"])
    if base.lower().startswith("http:") and urlsplit(base).hostname not in ("localhost", "127.0.0.1", "::1"):
        raise usage("该网址未使用 https，密码将以明文传输。请改用 https，或手动运行 connect 并确认后取得。")
    client = HojClient(base)
    try:
        client.use_token(login["token"]) if "token" in login else client.login(login["user"], login["password"])
    except HojError as e:
        raise Refused("login", f"登录失败：{e}") from None
    folder = connect.place(root, base, cid)
    connect.sync(client, cid, folder, page, connect.logger(folder / "connect.log"), root)
    return {"contest": folder.name}


# ── 调用 ──

def record(root, entry, name, q, result):
    """每次调用记一行，拒绝的也记。不记令牌、密码、代码和姓名，所以只记认得出的编号。"""
    q = q or {}
    target = {k: q[k] for k in ("contest", "problem", "file") if isinstance(q.get(k), (str, int)) and len(str(q[k])) <= 100} if result == "ok" else {}
    ids = [x for k in ("student", "keep", "other", "students") for x in (q.get(k) if isinstance(q.get(k), list) else [q.get(k)])
           if isinstance(x, str) and re.fullmatch(r"S\d{1,9}", x)]
    if ids:
        target["students"] = ids
    path = root / "private" / "api.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    line = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "token": entry and f"{entry['id']} {entry['name']}", "operation": name, **target, "result": result}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")


def about(root, entry):
    allowed = [n for n, o in OPERATIONS.items() if not entry or o["permission"] in entry["permissions"]]
    return {"program": "algotrace", "root": str(root.resolve()), "operations": ["info", *allowed],
            "token": entry and {"name": entry["name"], "permissions": entry["permissions"], "expires": entry["expires"],
                                "expires_at": entry["expires"] and time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(entry["expires"]))}}


def perform(root, name, text, entry, page, seen):
    if name != "info" and name not in OPERATIONS:
        raise usage(f"未找到接口 {name}")
    o = OPERATIONS.get(name, {"permission": None, "two_steps": False, "fields": {}})
    if entry and o["permission"] and o["permission"] not in entry["permissions"]:
        raise Refused("forbidden", f"该令牌无 {o['permission']} 权限")
    q = read_request(text, o["fields"], o["two_steps"])
    seen.update(q)
    if name == "info":
        return about(root, entry)
    if not o["two_steps"]:
        return o["run"](root, q, page)
    code = q.pop("confirm")
    preview, run = o["run"](root, q, page)
    mark = hashlib.sha256(json.dumps([entry and entry["id"], name, q, preview], sort_keys=True).encode()).hexdigest()
    codes = Codes(root)
    if code is not None and codes.use(code, mark) and run:
        return {**preview, **run(), "stage": "done"}
    shown = {**preview, "stage": "preview", "confirm": codes.new(mark) if run else None}
    if code is not None:
        raise Changed(shown)
    return shown


class Changed(Refused):
    def __init__(self, shown):
        super().__init__("changed", "确认码无效，或内容在预演之后有变化。未执行，以下为新的预演。")
        self.shown = shown


def call(root, name, text, token=None, page=lambda trace: ""):
    """-> (回答, 退出码)"""
    root, entry, seen = Path(root), None, {}
    try:
        if not root.is_dir():
            raise usage(f"未找到文件夹 {root}")
        if token is not None:
            entry = Tokens(root).check(token)
        answer = {"api": VERSION, "ok": True, "message": "", **perform(root, name, text, entry, page, seen)}
    except Refused as e:
        answer = {"api": VERSION, "ok": False, "error": e.code, "message": str(e), **getattr(e, "shown", {})}
    except (ClassroomError, ReviewError, ModelError, HojError, ExportError, OSError) as e:
        answer = {"api": VERSION, "ok": False, "error": "failed", "message": str(e)}
    except Exception as e:      # 出了没想到的错，也要回答一行 JSON
        answer = {"api": VERSION, "ok": False, "error": "failed", "message": f"程序出错：{type(e).__name__} {e}"}
    if root.is_dir():
        try:
            record(root, entry, name if name in OPERATIONS or name == "info" else "?", seen, "ok" if answer["ok"] else answer["error"])
        except OSError as e:
            print(f"无法写入调用记录：{e}", file=sys.stderr)
    return answer, 0 if answer["ok"] else 2 if answer["error"] == "usage" else 1


def main(argv, page):
    ap = argparse.ArgumentParser(prog="algotrace api", description="供其他程序调用，用法见 docs/api.md")
    ap.add_argument("name", help="接口名称，info 列出全部")
    ap.add_argument("--root", default="data", help="数据文件夹，默认 data")
    args = ap.parse_args(argv)
    raw = b"" if sys.stdin.isatty() else sys.stdin.buffer.read(LIMIT + 1)
    try:
        text = raw.decode("utf-8-sig") if len(raw) <= LIMIT else "内容过长"
    except UnicodeDecodeError:
        text = "编码不正确"
    with contextlib.redirect_stdout(sys.stderr):        # 进度写到标准错误
        answer, code = call(args.root, args.name, text, os.environ.get(VARIABLE), page)
    print(json.dumps(answer, ensure_ascii=False))
    sys.exit(code)


# ── 签发令牌 ──

def ask_new(store):
    name = input("令牌名称，注明使用方：")
    for i, (key, text) in enumerate(PERMISSIONS.items(), 1):
        print(f"  {i}. {key}：{text}" + ("（可读取真实姓名，仅在必要时选择）" if key == "read_names" else ""))
    picked = re.findall(r"\d+", input("请输入所需权限的序号，以空格分隔："))
    keys = list(PERMISSIONS)
    if not picked or not all(1 <= int(x) <= len(keys) for x in picked):
        raise ClassroomError("未选择权限，或序号不正确")
    permissions = [keys[int(x) - 1] for x in picked]
    usual = WRITE_DAYS if writes(permissions) else DAYS
    days = input(f"有效天数，默认 {usual} 天，0 表示不过期：").strip() or str(usual)
    if not days.isdigit():
        raise ClassroomError("天数应为数字")
    return store.issue(name, permissions, int(days) or None)


def token_main(argv):
    ap = argparse.ArgumentParser(prog="algotrace token", description="管理供其他程序使用的令牌")
    ap.add_argument("do", choices=("new", "list", "revoke"), help="new 签发，list 列出，revoke 撤销")
    ap.add_argument("id", nargs="?", type=int, help="要撤销的令牌编号")
    ap.add_argument("--root", default="data", help="数据文件夹，默认 data")
    args = ap.parse_args(argv)
    root = Path(args.root)
    day = lambda t: time.strftime("%Y-%m-%d", time.localtime(t))  # noqa: E731
    try:
        if not root.is_dir():
            raise ClassroomError(f"未找到文件夹 {root}，请先取得一场比赛。")
        store = Tokens(root)
        if args.do == "list":
            for t in store.list:
                state = f"{day(t['revoked'])} 已撤销" if t["revoked"] else "不过期" if not t["expires"] else (
                    f"{day(t['expires'])} " + ("已过期" if t["expires"] <= time.time() else "到期"))
                print(f"{t['id']}. {t['name']}，{state}：{'、'.join(t['permissions'])}")
            if not store.list:
                print("暂无已签发的令牌。")
            return
        if not sys.stdin.isatty():
            raise ClassroomError("签发和撤销令牌须由使用者在终端中操作。")
        if args.do == "revoke":
            if args.id is None:
                raise ClassroomError("请指定令牌编号，可用 token list 查看")
            entry = store.revoke(args.id)
            store.save()
            print(f"已撤销「{entry['name']}」，立即生效。")
            return
        text, entry = ask_new(store)
        store.save()
        print(f"\n{text}\n\n令牌仅显示一次，请立即复制。使用方应将其存放在环境变量 {VARIABLE} 中。")
        print("有效期：" + (f"到 {day(entry['expires'])}" if entry["expires"] else "不过期") + f"。撤销：token revoke {entry['id']}")
    except ClassroomError as e:
        sys.exit(f"[错误] {e}")
    except (KeyboardInterrupt, EOFError):
        print("\n已取消。")
