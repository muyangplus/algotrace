"""python -m algotrace algogauge list|fetch|new <算衡网址>：用令牌从算衡 AlgoGauge（原 SyncOJ）取回考试的成绩和代码，新建场次。

取回的存成和 connect 相同的比赛文件夹，成绩跟踪和讲评可以直接使用。除了 new，都只读取，不改动算衡里的内容。
接口见算衡仓库的 docs/reference/integration-api.md。

- 令牌每次输入，或放在环境变量 ALGOGAUGE_TOKEN 里；不写进文件和日志。
- 成绩以算衡的成绩表为准；没有分数的格子是“还没有评测”，不当作 0 分。
- 同一站点内用考号认学生。考号相同、姓名不同的不当作同一个人。
"""
import argparse
import getpass
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from pathlib import Path
from urllib import error, parse, request

from . import classroom
from .algohone_service import confirmed
from .anonymize import clean
from .classroom import ClassroomError
from .connect import dump, load, logger, numbering
from .hoj_client import NoRedirect
from .hydro_export import number
from .timeline import timestamp

PAGE = 500
MAX_CODE = 1 << 20
EXTENSION = {"cc": "cpp", "cxx": "cpp", "cpp": "cpp", "c": "c", "py": "py", "java": "java", "go": "go", "js": "js", "cs": "cs"}
STATUS = {"draft": "筹备中", "running": "进行中", "frozen": "封榜", "closed": "已结束", "archived": "已归档"}


def address(text):
    """算衡管理端的网址，后面带着页面路径也可以。-> http://10.0.0.5:8000"""
    m = re.match(r"(https?://[^/?#\s@]+)(?:[/?#]|$)", text.strip(), re.I)
    if not m:
        raise ClassroomError("请填写算衡管理端的网址，例如 http://10.0.0.5:8000")
    return m[1].lower()


class NeedConfirm(ClassroomError):
    """算衡要先给人看影响再确认。summary 是影响，code 是确认码，changed 表示上次的确认已经不算数。"""

    def __init__(self, details, changed):
        super().__init__("算衡要求先确认。")
        self.summary, self.code, self.changed = details.get("summary"), details.get("confirm"), changed


class Client:
    def __init__(self, base, token, timeout=30):
        self.base, self.timeout, self._token = address(base), timeout, token
        # http 是考场内网的地址，不经过代理，免得令牌被带到别处
        direct = [request.ProxyHandler({})] if self.base.startswith("http:") else []
        self._opener = request.build_opener(NoRedirect, *direct)

    def _get(self, path, **params):
        url = f"{self.base}{path}" + ("?" + parse.urlencode(params) if params else "")
        headers = {"User-Agent": "algotrace"}
        if path != "/healthz":
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            with self._opener.open(request.Request(url, headers=headers), timeout=self.timeout) as r:
                return r.read(MAX_CODE + 1) if path.endswith("/content") else r.read()
        except error.HTTPError as e:
            raise self._explain(e) from None
        except (error.URLError, HTTPException, OSError, ValueError) as e:
            raise ClassroomError(f"连不上算衡（{getattr(e, 'reason', None) or type(e).__name__}）。") from None

    def _post(self, path, body, confirm=None):
        """只发一次，不自动重试：断开时可能已经做成了。"""
        headers = {"User-Agent": "algotrace", "Authorization": f"Bearer {self._token}", "Content-Type": "application/json",
                   **({"X-Confirm": confirm} if confirm else {})}
        try:
            with self._opener.open(request.Request(self.base + path, json.dumps(body).encode(), headers), timeout=self.timeout) as r:
                return json.loads(r.read())
        except error.HTTPError as e:
            raise self._explain(e) from None
        except (error.URLError, HTTPException, OSError, ValueError) as e:
            raise ClassroomError(f"和算衡的连接断开了（{getattr(e, 'reason', None) or type(e).__name__}），"
                                 "可能已经做成。请先用 list 看一下，再决定要不要重来。") from None

    @staticmethod
    def _explain(e):
        try:
            answer = json.loads(e.read())
            code, detail = answer.get("code"), answer.get("detail")
            details = answer.get("details")
        except (ValueError, AttributeError, OSError):
            code = detail = details = None
        if code in ("confirmation_required", "confirmation_changed") and isinstance(details, dict) and details.get("confirm"):
            return NeedConfirm(details, code == "confirmation_changed")
        if code == "gone":
            return FileNotFoundError()
        text = {"access_token_invalid": "令牌不对，或已经撤销。请在算衡里重新签发。",
                "access_token_expired": "令牌已经过期。请在算衡里重新签发。",
                "access_token_scope": "这枚令牌不能用于这个场次。",
                "forbidden": "这枚令牌没有需要的权限，或算衡的版本太旧。取成绩要 read_results，新建场次要 manage_contests。",
                "unauthorized": "令牌不对。请填写算衡里签发的访问令牌。"}.get(code)
        found = ClassroomError(text or f"算衡：{detail if isinstance(detail, str) else f'HTTP {e.code}，网址可能不对，要填管理端口的网址'}")
        found.status = e.code
        return found

    def _json(self, path, **params):
        try:
            return json.loads(self._get(path, **params))
        except ValueError:
            raise ClassroomError("返回的不是算衡的数据，请检查网址，要填管理端口的网址。") from None

    def _all(self, path, **params):
        items = []
        while True:
            page = self._json(path, limit=PAGE, offset=len(items), **params)
            items += page["items"]
            if not page["items"] or len(items) >= page["total"]:
                return items

    def check(self):
        """算衡能不能用令牌。-> 版本号"""
        found = self._json("/healthz")
        if not isinstance(found, dict) or "integration_api" not in found:
            raise ClassroomError("这台算衡的版本太旧，还不能用令牌。请先更新算衡。")
        return found.get("version")

    def about(self):
        """这枚令牌的 name、permissions、contest_ids（None 是全部场次）和 expires_at。旧版本没有这个接口。"""
        try:
            return self._json("/api/v1/admin/access-tokens/self")
        except ClassroomError as e:
            if getattr(e, "status", None) in (403, 404, 405):
                raise ClassroomError("这个版本的算衡还不能用令牌新建场次，要 0.16.0 或更高版本。") from None
            raise

    def contests(self):
        """没有归档的场次。"""
        return self._all("/api/v1/admin/contests", archived="false")

    def contest(self, cid):
        for archived in ("false", "true"):
            for c in self._all("/api/v1/admin/contests", archived=archived):
                if c["id"] == cid:
                    return c
        raise ClassroomError(f"没有场次 {cid}，或这枚令牌不能用于它。用 list 查看可用的场次。")

    def scores(self, cid):
        return self._json(f"/api/v1/admin/contests/{cid}/scores")

    def versions(self, cid, player):
        return self._all(f"/api/v1/admin/contests/{cid}/judge/versions", player_id=player)

    def code(self, cid, version):
        """-> 代码原文；算衡上已经没有内容时是 None。"""
        try:
            return self._get(f"/api/v1/admin/contests/{cid}/judge/versions/{version}/content")
        except FileNotFoundError:
            return None


def summary_lines(summary):
    """算衡给出的影响范围 -> 给教师看的几行字。没见过的内容也列出来，不能漏。"""
    names = {"contests": "场次", "players": "考号", "problems": "题目", "machines": "机器", "confirm_text": "输入的名称"}
    if not isinstance(summary, dict):
        return [str(summary)]
    lines = [str(summary["title"])] if summary.get("title") else []
    for key, value in summary.items():
        if key == "title":
            continue
        if isinstance(value, dict) and set(value) == {"total", "items"}:
            more = value["total"] - len(value["items"])
            lines.append(f"{names.get(key, key)} {value['total']} 个：{'、'.join(map(str, value['items']))}{' 等' if more > 0 else ''}")
        elif key == "counts" and isinstance(value, dict):
            lines += [f"{k}：{v}" for k, v in value.items()]
        elif key == "changes" and isinstance(value, list):
            lines += [x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in value]
        else:
            lines.append(f"{names.get(key, key)}：{value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}")
    return lines


def contest_plan(name, start, hours):
    """-> 新建场次的内容。start 是这台电脑的时间，例如 2027-03-01T08:30。"""
    name = " ".join(str(name or "").split())
    if not name or len(name) > 200:
        raise ClassroomError("场次名称要有 1 到 200 个字")
    try:
        begin = datetime.strptime(str(start), "%Y-%m-%dT%H:%M")
    except ValueError:
        raise ClassroomError("开始时间请写成 2027-03-01T08:30") from None
    if begin <= datetime.now():
        raise ClassroomError("开始时间已经过了。")
    if not 0 < hours <= 240:
        raise ClassroomError("时长应大于 0，最多 240 小时")
    begin = begin.astimezone(timezone.utc)
    utc = [t.strftime("%Y-%m-%dT%H:%M:%SZ") for t in (begin, begin + timedelta(hours=hours))]
    # 名称和时间都相同时标识也相同，算衡会拒绝，不会重复建
    slug = f"exam-{begin:%Y%m%d}-{hashlib.sha256(f'{name} {utc}'.encode()).hexdigest()[:8]}"
    return {"name": name, "slug": slug, "status": "draft", "starts_at": utc[0], "ends_at": utc[1]}


def create_contest(client, plan, confirm=None):
    """照 contest_plan 新建场次。-> 算衡里的场次。算衡要求确认时抛出 NeedConfirm，给教师看过再带上确认码调用。"""
    try:
        return client._post("/api/v1/admin/contests", plan, confirm)
    except NeedConfirm:
        raise
    except ClassroomError as e:
        if getattr(e, "status", None) == 409:
            raise ClassroomError("算衡里已经有同名、同时间的场次了，没有再建。") from None
        raise


def new(client, name, start, hours, ask):
    plan = contest_plan(name, start, hours)
    if "manage_contests" not in client.about()["permissions"]:
        raise ClassroomError("这枚令牌没有新建场次的权限，请在算衡里签发带 manage_contests 的令牌。")
    print(f"要在算衡（{client.base}）新建场次「{plan['name']}」：{start.replace('T', ' ')} 开始，{hours:g} 小时，筹备中。")
    if any(c["name"] == plan["name"] for c in client.contests()):
        print("注意：算衡里已经有同名的场次。")
    if not ask("现在新建吗？"):
        print("已取消，没有新建。")
        return None
    code = None
    while True:
        try:
            made = create_contest(client, plan, code)
            break
        except NeedConfirm as e:
            print("情况有变化，请重新看一遍：" if e.changed else "算衡要求确认：")
            print("\n".join("  " + x for x in summary_lines(e.summary)))
            if not ask("仍然继续吗？"):
                print("已取消，没有新建。")
                return None
            code = e.code
    print(f"已新建场次 {made['id']}。名单、题目和考试机请在算衡里设置，也可以用算砚把题目发布进去。")
    print(f"考完后取回成绩：python -m algotrace algogauge fetch {client.base} {made['id']}")
    return made


def decode(raw):
    for name in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(name)
        except UnicodeDecodeError:
            pass
    return None


def keys(root, folder, rows):
    """选手 -> 站点内的账号。平时就是考号；同一站点别的场次里同考号的人姓名不同时，加上场次以免混成一个人。"""
    mine, others = load(folder / "private" / "names.json"), {}
    for path in root.glob("*/private/names.json"):
        if path.parent.parent != folder and classroom.site(path.parent.parent) == classroom.site(folder):
            for uid, p in load(path).items():
                if p.get("realname"):
                    others.setdefault(uid, set()).add(p["realname"])
    out, clash = {}, []
    for r in rows:
        no, name = str(r["player_no"]), (r.get("player_name") or "").strip()
        own = f"{no}@{folder.name.rsplit('-', 1)[1]}"
        if own in mine or no not in mine and name and others.get(no) and name not in others[no]:
            clash.append(no)
            no = own
        out[r["player_id"]] = no
    return out, clash


def cell_trace(cell, versions, full):
    """一名学生一道题：算衡的成绩和各个版本 -> 时段分数图用的数据，以及是否与成绩表一致（没法核对时是 None）。"""
    def scaled(judge):
        if not judge or judge.get("status") != "done" or judge.get("score") is None:
            return None
        return number(round(judge["score"] * full / (judge.get("max_score") or full), 4))

    last, subs = 0, []
    for v in versions:
        judge = v.get("judge")
        got = scaled(judge)
        last = last if got is None else got
        subs.append({"rid": str(v["id"]), "time": timestamp(v["received_at"]), "score": got, "total": last,
                     "status": "未评测" if got is None else judge.get("outcome") or "已评测",
                     "lang": Path(v["rel_path"]).suffix.lstrip(".").lower()})
    used = next((i for i, v in enumerate(versions) if v.get("in_matrix")), None)
    score = cell.get("score")
    if score is not None:
        score = number(round(score * full / (cell.get("max_score") or full), 4))
    same = None
    if used is not None and score is not None and subs[used]["score"] is not None and cell.get("parse_status") != "manual":
        same = subs[used]["score"] == score
    return {"score": score, "counted": used, "submissions": subs}, same


def sync(client, cid, folder, page, root, say=print):
    """取回一场考试，写进 folder。学生一律用编号；姓名对照只写在 private/ 里。"""
    info, table = client.contest(cid), client.scores(cid)
    private, rows, got = folder / "private", table["rows"], {}
    # 先取完再编号：取的时候教师可能正在网页里合并学生，编号要用最新的
    for n, r in enumerate(rows, 1):
        if any(x.get("submitted") for x in r["cells"]):
            got[r["player_id"]] = client.versions(cid, r["player_id"])
        if n % 20 == 0:
            say(f"已读取 {n}/{len(rows)} 名学生")
    people = load(private / "names.json")
    add, every = numbering(people, root, classroom.site(folder))
    account, clash = keys(root, folder, rows)
    if clash:
        say(f"注意：{len(clash)} 个考号在别的场次里是另一个姓名，按不同的学生处理。确实是同一人时用 track --same 合并。")

    columns = [c["ident"] for c in table["columns"]]
    fulls = {c: max([x["max_score"] for r in rows for x in r["cells"] if x["problem"] == c and x.get("max_score")], default=100)
             for c in columns}
    pids = {c: i + 1 for i, c in enumerate(columns)}
    students, mismatches, subs, wanted, names = [], [], [], [], set()
    checked = waiting = stray = 0
    for r in rows:
        cells = {x["problem"]: x for x in r["cells"]}
        # 没交代码也没有成绩的，当作没有参加
        if not any(x.get("submitted") or x.get("score") is not None for x in cells.values()):
            continue
        person = add(account[r["player_id"]])
        person.update(username=r["player_no"], realname=r.get("player_name"))
        names.update((r["player_no"], r.get("player_name")))
        who, by = person["id"], {}
        versions = got.get(r["player_id"], [])
        stray += sum(v.get("problem") not in pids for v in versions)
        for c in columns:
            mine, cell = [v for v in versions if v.get("problem") == c], cells.get(c) or {}
            if not mine and cell.get("score") is None and not cell.get("submitted"):
                continue
            by[str(pids[c])], same = cell_trace(cell, mine, fulls[c])
            waiting += cell.get("score") is None
            checked += same is not None
            if same is False:
                mismatches.append({"uid": who, "pid": pids[c], "why": "得分与成绩表不同"})
            for k, (v, s) in enumerate(zip(mine, by[str(pids[c])]["submissions"]), 1):
                score = by[str(pids[c])]["score"] if v.get("in_matrix") else s["score"]
                sub = {"uid": who, "submitId": v["id"], "displayId": c, "submitTime": v["received_at"],
                       "status": s["status"], "score": score, "language": s["lang"]}
                subs.append(sub)
                # 算衡每次保存都留一版，只取评测过的和最后的
                if v.get("in_matrix") or v.get("current") or s["score"] is not None:
                    wanted.append((v, sub, f"{who}-{classroom.safe(c)}-{k}.{EXTENSION.get(s['lang'], 'txt')}"))
        students.append({"uid": who, "name": None, "problems": by,
                         "total": number(round(sum(p["score"] or 0 for p in by.values()), 4))})
    if not students:
        raise ClassroomError("这个场次还没有成绩，也没有收到代码。")
    dump(private / "names.json", people)
    every.save()

    times = [s["time"] for x in students for p in x["problems"].values() for s in p["submissions"]]
    begin = timestamp(info["starts_at"]) if info.get("starts_at") else min(times, default=int(time.time()))
    end = timestamp(info["ends_at"]) if info.get("ends_at") else max([begin + 60, *times])
    warnings = []
    if info["status"] in ("draft", "running", "frozen"):
        warnings.append("考试还没有结束，这里只是取数据那一刻的情况。")
    if waiting:
        warnings.append(f"{waiting} 份代码还没有分数，没有计入成绩跟踪。在算衡里评测后请再取一次。")
    if stray:
        warnings.append(f"{stray} 个版本归不到任何题目，没有画出。")
    trace = {
        "title": info["name"], "rule": "exam", "ruleText": "考试：以算衡的成绩表为准", "begin": begin, "end": end,
        "problems": [{"pid": pids[c["ident"]], "label": c["ident"], "title": c.get("title") or c["ident"],
                      "full": fulls[c["ident"]]} for c in table["columns"]],
        "students": sorted(students, key=lambda s: int(s["uid"][1:])),
        "checked": checked, "mismatches": mismatches, "warnings": warnings}
    state = load(private / "state.json")

    def save():
        for v, sub, _ in wanted:
            old = state.get(str(v["id"]))
            if old:
                sub["code"] = None if old["reasons"] else "code/" + old["file"]
        dump(folder / "contest.json", {
            "contest": {"title": info["name"], "startTime": info.get("starts_at"), "endTime": info.get("ends_at")},
            "problems": [{"displayId": p["label"], "displayTitle": p["title"]} for p in trace["problems"]],
            "submissions": subs})

    dump(folder / "trace.json", trace)
    dump(folder / "report.html", page(trace))
    save()
    say(f"成绩图已生成：{len(students)} 人，{len(subs)} 个版本；与成绩表核对 {checked} 格，{len(mismatches)} 格不一致")
    for w in warnings:
        say("注意：" + w)

    new, held, lost = [], [], 0
    todo = [w for w in wanted if str(w[0]["id"]) not in state]
    try:
        for i, (v, sub, file) in enumerate(todo, 1):
            if i % 20 == 1:
                say(f"取代码 {i}/{len(todo)}")
            raw = client.code(cid, v["id"])
            if raw is None or len(raw) > MAX_CODE or hashlib.sha256(raw).hexdigest() != v["sha256"]:
                lost += 1
                continue
            text = decode(raw)
            path = folder / "problems" / f"{classroom.safe(sub['displayId'])}.md"
            statement = path.read_text("utf-8") if path.exists() else ""
            if text is None:
                text, reasons = raw.decode("utf-8", "replace"), ["认不出文字编码"]
            else:
                text, reasons = clean(text, Path(file).suffix[1:], names, statement)
            dump((private / "check" if reasons else folder / "code") / file, text)
            state[str(v["id"])] = {"file": file, "reasons": reasons}
            (held if reasons else new).append(file)
    finally:        # 中途断开时，已经取得的下次不再取
        dump(private / "state.json", state)
        save()
    say(f"新取得 {len(new)} 份代码")
    if held:
        say(f"注意：{len(held)} 份代码拿不准有没有身份信息，放在 private/check 里，请你看过再决定：{'、'.join(held)}")
    if lost:
        say(f"注意：{lost} 份代码取不到或内容不完整，没有保存。")
    missing = [p["label"] for p in trace["problems"] if not (folder / "problems" / f"{classroom.safe(p['label'])}.md").exists()]
    if missing:
        say(f"讲评需要题面。请把 {'、'.join(missing)} 的题面存成 {folder / 'problems'} 里的 题号.md")
    return {"new": new, "held": held, "lost": lost, "trace": trace}


def place(root, base, cid, name=None):
    """一场考试的文件夹：站点-场次编号。name 是教师给这台算衡起的名称。"""
    if name and not re.fullmatch(r"[A-Za-z0-9._]+", name):
        raise ClassroomError("站点名称只能用英文字母、数字、点和下划线")
    return Path(root) / f"{name or re.sub(r'[^A-Za-z0-9.]', '_', parse.urlsplit(base).netloc)}-{cid}"


def token():
    try:
        found = os.environ.get("ALGOGAUGE_TOKEN") or getpass.getpass("算衡的访问令牌（输入时不显示，不会保存）：").strip()
    except EOFError:
        found = ""
    if not found or not re.fullmatch(r"[\x21-\x7e]+", found):
        raise ClassroomError("没有输入令牌，或令牌里有空格和中文。")
    return found


def main(argv, page):
    ap = argparse.ArgumentParser(prog="algotrace algogauge", description="用令牌从算衡取回考试的成绩和代码，新建场次")
    sub = ap.add_subparsers(dest="action", required=True)
    for name, text in (("list", "列出令牌可以使用的场次"), ("fetch", "取回一场考试的成绩和代码"),
                       ("new", "在算衡里新建一个场次")):
        s = sub.add_parser(name, help=text, description=text)
        s.add_argument("url", help="算衡管理端的网址，例如 http://10.0.0.5:8000")
    s = sub.choices["fetch"]
    s.add_argument("contest", type=int, help="场次编号，用 list 查看")
    s.add_argument("--out", default="data", help="存放的文件夹，默认 data")
    s.add_argument("--site", help="给这台算衡起一个固定的名称，例如 school。网址会变时使用，同名的各场才能对应到同一名学生")
    s = sub.choices["new"]
    s.add_argument("name", help="场次名称")
    s.add_argument("--start", required=True, help="开始时间，例如 2027-03-01T08:30")
    s.add_argument("--hours", required=True, type=float, help="时长，单位小时")
    args = ap.parse_args(argv)
    try:
        base = address(args.url)
        if base.startswith("http:") and parse.urlsplit(base).hostname not in ("localhost", "127.0.0.1", "::1"):
            print("注意：这个网址不是 https，令牌会明文经过网络。请只在考场内网或其他可信的网络里使用。")
        folder = place(args.out, base, args.contest, args.site) if args.action == "fetch" else None
        client = Client(base, token())
        client.check()
        if args.action == "list":
            found = client.contests()
            for c in found:
                print(f"{c['id']}：{c['name']}，{STATUS.get(c['status'], c['status'])}"
                      + (f"，{time.strftime('%Y-%m-%d %H:%M', time.localtime(timestamp(c['starts_at'])))} 开始" if c.get("starts_at") else ""))
            if not found:
                print("这枚令牌没有可以使用的场次。")
            return
        if args.action == "new":
            new(client, args.name, args.start, args.hours, confirmed)
            return
        say = logger(folder / "connect.log")
        say(f"数据存放在 {folder.resolve()}")
        sync(client, args.contest, folder, page, Path(args.out), say)
    except ClassroomError as e:
        sys.exit(f"[错误] {e}")
    except (KeyError, TypeError) as e:
        sys.exit(f"[错误] 看不懂算衡的回答，可能是版本不同（{type(e).__name__} {e}）")
    except KeyboardInterrupt:
        print("\n已中断。再运行一次会接着取。")
