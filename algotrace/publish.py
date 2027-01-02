"""网页里的组卷、发布题目、创建比赛，以及连接算衡、新建场次、取回成绩。

要写到 OJ 或算衡的，都先预演：把会做什么交给页面显示，教师点了确认才执行。
预演时的要求记在这里，页面只拿到确认码，所以执行的一定是教师看到的那一份；确认码只能用一次，情况有变化就重新预演。
密码和令牌只在内存里，不写进文件、日志和回答。算衡的令牌选择记住时加密保存，见 vault.py。

data/problems.json   发布到哪里（site、place）、算衡的网址和名称（gauge）、建好了哪些比赛（made）。没有密码和令牌
"""
import os
import re
import secrets
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib import parse

from . import algogauge, algohone_service
from .busy import using
from .algohone_service import CHANGE, NEEDS, Answer, spot
from .classroom import ClassroomError

KEEP = 20       # 记住最近几件后台的事
PLAN = "contest-save"


def facts(x):
    return {"dir": x["dir"], "title": x.get("title") or x["dir"], "difficulty": x.get("difficulty"), "topics": x.get("topics") or [],
            "published": [{k: p.get(k) for k in ("connection", "place", "pid", "outdated")} for p in x.get("publications") or []]}


class Works:
    def __init__(self, web):
        self.root, self.desk, self.vault = Path(web.root), web.desk, web.vault
        web.forget.append(self.forget)
        self.lock, self.writing = threading.Lock(), threading.Lock()
        self.jobs, self.waiting, self.plans = {}, {}, set()
        self.client, self.allowed = None, []

    # ── 后台的事 ──
    def start(self, work, writes=False):
        """放到后台做，页面用编号来问。writes 是会改动 OJ 或算衡的，以及取回成绩，一次只做一件。-> 编号"""
        if writes and not self.writing.acquire(blocking=False):
            raise ClassroomError("上一项操作尚未完成，请稍候。")
        key, job = secrets.token_hex(8), {"running": True, "lines": [], "error": "", "result": None}
        with self.lock:
            self.jobs[key] = job
            for old in [k for k, j in self.jobs.items() if not j["running"]][:-KEEP]:
                del self.jobs[old]

        def run():
            try:
                with using("works"):
                    job["result"] = work(lambda text: job["lines"].append(str(text).strip()))
            except ClassroomError as e:
                job["error"] = str(e)
            except (KeyError, TypeError) as e:
                job["error"] = f"无法解析返回的数据，可能是版本不兼容（{type(e).__name__} {e}）"
            except Exception as e:      # 没料到的错误也要让页面知道
                job["error"] = f"{type(e).__name__}：{e}"
            finally:
                if writes:
                    self.writing.release()
                job["running"] = False
        threading.Thread(target=run, daemon=True).start()
        return key

    def job(self, key):
        found = self.jobs.get(key)
        if not found:
            raise ClassroomError("未找到该操作，算迹可能已重新启动。如已开始发布，请在 OJ 上核对结果。")
        return found

    # ── 记住的设置 ──
    def made(self, key, value):
        """记下建好的比赛，页面上显示“等开考”。value 是 None 时去掉。"""
        self.desk.keep(lambda d: {**d, "made": {**{k: v for k, v in (d.get("made") or {}).items() if k != key}, **({key: value} if value else {})}})

    # ── 算砚 ──
    def folder(self):
        found = self.desk.folder()
        if not found:
            raise ClassroomError("请先在「题目」页选择题目文件夹")
        return found

    def hone(self, name, request=None):
        return algohone_service.call(self.folder(), name, request or {})

    def pick(self, groups):
        """-> 每组条件选中的题和还差几道。选不够也把选中的列出来。"""
        try:
            answer = self.hone("pick", {"groups": groups})
        except Answer as e:
            if "groups" not in e.answer:
                raise
            answer = e.answer
        names = list(dict.fromkeys(n for g in answer["groups"] for n in g["problems"]))
        known = {x["dir"]: facts(x) for x in self.hone("problems", {"problems": names})["problems"]} if names else {}
        return [{"problems": [known[n] for n in g["problems"] if n in known], "missing": g["missing"], "skipped": g.get("skipped") or {}}
                for g in answer["groups"]]

    def sites(self):
        return [{k: c.get(k) for k in ("id", "name", "oj", "base", "user", "signedIn", "rules", "places", "active")} for c in self.hone("connections")["connections"]]

    def ask(self, name, request, key="", writes=None):
        """请算砚预演，或在 writes 有确认码时执行。-> 给页面显示的结果，state 说明走到哪一步"""
        login = {"state": "login", "token": False, "message": ""}
        try:
            answer = self.hone(name, {**request, **(writes or {})})
        except Answer as e:
            answer = e.answer
            if e.code == "login":
                oj = next((c["oj"] for c in self.hone("connections")["connections"] if c["id"] == request["connection"]), "")
                return {**login, "token": oj == "syncoj", "message": str(answer.get("message") or "") if "login" in request else ""}
            if e.code == "blocked" and answer.get("items"):
                return self.view("blocked", name, answer)
            if e.code == "failed" and answer.get("stage") == "done":
                return self.view("partial", name, answer)
            if e.code not in ("changed", "needs-accept") or not answer.get("confirm"):
                raise
            return self.hold(name, request, key, answer, True)
        if writes:
            return self.view("done", name, answer)
        return self.hold(name, request, key, answer) if answer.get("confirm") else self.view("nothing", name, answer)

    def hold(self, name, request, key, answer, changed=False):
        """记下预演时的要求，等教师确认。"""
        code = self.remember({"name": name, "request": request, "key": key, "confirm": answer["confirm"], "needs": answer.get("needs") or [],
                              "folder": self.folder(), "title": answer.get("title")})
        return {**self.view("preview", name, answer), "code": code, "changed": changed}

    def remember(self, what):
        code = secrets.token_urlsafe(18)
        with self.lock:
            self.waiting = {code: what}     # 只等最近一次预演的确认，里面可能有密码，不多留
        return code

    def take(self, code):
        with self.lock:
            found = self.waiting.pop(code, None) if isinstance(code, str) else None
        if not found:
            raise ClassroomError("该次预演已失效，请重新预演。")
        return found

    @staticmethod
    def view(state, name, answer):
        out = {"state": state, "message": str(answer.get("message") or ""), "place": (answer.get("place") or {}).get("name") or (answer.get("place") or {}).get("id")}
        if name == "publish":
            out["items"] = [{**{k: x.get(k) for k in ("problem", "change", "pid", "message", "status")}, "label": CHANGE.get(x.get("change"), x.get("change")),
                             "notes": [*(x.get("changes") or []), *(x.get("warnings") or [])]} for x in answer.get("items") or []]
            out["warnings"] = [NEEDS.get(n, n) for n in answer.get("needs") or []] + list(answer.get("notes") or [])
        else:
            out.update(title=answer.get("title"), problems=answer.get("problems") or [], created=answer.get("created"))
        return out

    def plan(self, title, problems, old=None):
        """把选好的题存成算砚的比赛计划。只会修改这次打开后自己建的，不碰教师的。-> 编号"""
        title = " ".join(str(title or "").split())
        if not title or not isinstance(problems, list) or not problems:
            raise ClassroomError("请填写名称，并至少选一道题")
        if old not in self.plans:
            taken, n = {c["id"] for c in self.hone("contests")["contests"]}, 1
            while f"contest-{n}" in taken:
                n += 1
            old = f"contest-{n}"
        self.hone(PLAN, {"id": old, "title": title, "problems": problems})
        self.plans.add(old)
        return old

    def confirm(self, code):
        """教师点了确认。-> 编号"""
        if self.writing.locked():
            raise ClassroomError("上一项操作尚未完成，请稍候。")
        what = self.take(code)
        if what["name"] == "gauge":
            return self.start(lambda say: self.create(what), True)
        if what["folder"] != self.desk.folder():
            raise ClassroomError("题目文件夹已更换，请重新预演。")
        writes = {"confirm": what["confirm"], **({"accept": what["needs"]} if what["needs"] else {})}

        def work(say):
            say("正在发布，请勿关闭算迹" if what["name"] == "publish" else "正在创建比赛，请勿关闭算迹")
            done = self.ask(what["name"], what["request"], what["key"], writes)
            if done["state"] == "done" and what["name"] == "create-contest" and what["key"]:
                q = what["request"]
                self.made(what["key"], {"title": what["title"], "start": q["start"], "hours": q["hours"], "rule": q["rule"], "site": q["connection"],
                                        "url": (done["created"] or {}).get("url")})
            return done
        return self.start(work, True)

    # ── 算衡 ──
    def gauge(self):
        g = self.desk.saved().get("gauge") or {}
        return {"url": g.get("url") or "", "name": g.get("name") or "", "connected": bool(self.client), "create": "manage_contests" in self.allowed,
                "token": bool(os.environ.get("ALGOGAUGE_TOKEN")), "saved": bool(g.get("url")) and self.vault.has("gauge", g["url"]), "plain": (g.get("url") or "").startswith("http:")
                and parse.urlsplit(g["url"]).hostname not in ("localhost", "127.0.0.1", "::1")}

    def forget(self, kind, slot):
        if kind == "gauge" and self.client and self.client.base == slot:
            self.client, self.allowed = None, []

    def connect(self, url, token, name, remember=False):
        base, name = algogauge.address(str(url or "")), str(name or "").strip()
        algogauge.place(self.root, base, 0, name or None)       # 名称不合规矩就在这里说
        token = str(token or "").strip()
        if remember:
            self.vault.ready()
        if not token:
            token = self.vault.get("gauge", base) or ""
        if not token and (self.desk.saved().get("gauge") or {}).get("url") in (None, base):      # 环境变量里的令牌只给记住的那台
            token = os.environ.get("ALGOGAUGE_TOKEN", "")
        if not re.fullmatch(r"[\x21-\x7e]+", token):
            raise ClassroomError("请填写令牌。令牌不能包含空格和中文。")
        client = algogauge.Client(base, token)
        client.check()
        try:
            allowed = client.about().get("permissions") or []
        except ClassroomError as e:
            if getattr(e, "status", None) == 401:
                raise
            client.contests()       # 旧版本说不出令牌能做什么，能列出场次就能用
            allowed = []
        self.desk.keep(lambda d: {**d, "gauge": {"url": base, "name": name}})
        self.vault.put("gauge", base, token) if remember else self.vault.remove("gauge", base)
        self.client, self.allowed = client, allowed

    def linked(self):
        if not self.client:
            raise ClassroomError("未连接算衡，请先在「设置」中填写令牌。")
        return self.client

    def exams(self):
        client, name = self.linked(), self.gauge()["name"]
        def had(cid):
            folder = algogauge.place(self.root, client.base, cid, name or None)
            return folder.name if (folder / "trace.json").exists() else None
        return [{"id": c["id"], "name": c["name"], "status": algogauge.STATUS.get(c["status"], c["status"]), "over": c["status"] in ("closed", "archived"),
                 "begin": algogauge.timestamp(c["starts_at"]) if c.get("starts_at") else None,
                 "folder": had(c["id"])}
                for c in client.contests()]

    def exam(self, name, start, hours, key=""):
        """新建场次的预演：先列出会建什么，不改动算衡。"""
        client, plan = self.linked(), algogauge.contest_plan(name, start, hours)
        if "manage_contests" not in self.allowed:
            raise ClassroomError("该令牌无新建场次的权限。请在算衡中签发具有 manage_contests 权限的令牌，并在「设置」中重新连接。")
        same = any(c["name"] == plan["name"] for c in client.contests())
        return self.draft({"name": "gauge", "client": client, "plan": plan, "start": start, "hours": hours, "key": key, "confirm": None},
                          ["算衡中已有同名场次"] if same else [])

    def draft(self, what, warnings, changed=False):
        return {"state": "preview", "title": what["plan"]["name"], "place": what["client"].base, "problems": [], "message": "新建的场次处于筹备状态，名单和考试机请在算衡中设置。",
                "warnings": warnings, "changed": changed, "code": self.remember(what)}

    def create(self, what):
        if what["client"] is not self.client:
            raise ClassroomError("算衡已重新连接，请重新预演。")
        try:
            made = algogauge.create_contest(what["client"], what["plan"], what["confirm"])
        except algogauge.NeedConfirm as e:
            return self.draft({**what, "confirm": e.code}, algogauge.summary_lines(e.summary), True)
        if what["key"]:
            self.made(what["key"], {"title": what["plan"]["name"], "start": what["start"], "hours": what["hours"], "rule": "", "site": "",
                                    "url": what["client"].base, "exam": made["id"]})
        return {"state": "done", "message": f"已新建场次 {made['id']}。", "created": {"id": made["id"], "url": what["client"].base}}

    def fetch(self, cid, say):
        from .__main__ import html
        client = self.linked()
        folder = algogauge.place(self.root, client.base, cid, self.gauge()["name"] or None)

        def tell(text):
            say(text)
            folder.mkdir(parents=True, exist_ok=True)
            with (folder / "connect.log").open("a", encoding="utf-8") as f:
                f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}\n")
        found = algogauge.sync(client, cid, folder, html, self.root, tell)
        return {"contest": folder.name, "title": found["trace"]["title"], "held": len(found["held"])}


def text(v, name):
    found = v.get(name)
    if found is not None and not isinstance(found, str):
        raise ClassroomError("请求格式不正确")
    return (found or "").strip()


def hours_of(v):
    try:
        found = float(v.get("hours"))
    except (TypeError, ValueError):
        raise ClassroomError("请填写时长") from None
    if not 0 < found <= 240:
        raise ClassroomError("时长应大于 0，最多 240 小时")
    return found


def start_of(v):
    try:
        if datetime.strptime(text(v, "start"), "%Y-%m-%dT%H:%M") <= datetime.now():
            raise ClassroomError("开始时间不能早于当前时间。")
    except ValueError:
        raise ClassroomError("请填写开始时间") from None
    return text(v, "start")


def groups_of(v):
    out = []
    for g in v.get("groups") if isinstance(v.get("groups"), list) else []:
        try:
            one = {"count": int(g["count"]), "tags": [str(g["topic"])]}
            one.update({k: int(g[k]) for k in ("min", "max") if g.get(k)})
        except (KeyError, TypeError, ValueError):
            raise ClassroomError("选题条件不正确") from None
        out.append(one)
    if not out:
        raise ClassroomError("请填写选题条件")
    return out


def login_of(v):
    """页面上输入的密码或令牌，只用于这一次。"""
    found = {k: v[k] for k in ("password", "token") if isinstance(v.get(k), str) and v[k]}
    return {"login": found} if found else {}


def routes(web):
    works = web.works

    def later(path, writes=False):
        """登记一个放到后台做的接口。"""
        def add(f):
            @web.route("POST", path, lock=False)
            def begin(v):
                work = f(v)
                return {"job": works.start(work, writes)}
            return f
        return add

    def target(v):
        site, where = text(v, "site"), text(v, "place")
        if not site:
            raise ClassroomError("请选择发布位置")
        if not v.get("once"):
            web.desk.keep(lambda d: {**d, "site": site, "place": where})
        return {"connection": site, **({"place": spot(where)} if where else {}), **login_of(v)}

    @web.route("GET", "/api/works", lock=False)
    def show(query):
        saved, plugin = web.desk.saved(), web.desk.about()
        return {"folder": web.desk.folder(), "version": plugin["version"], "ready": plugin["ready"], "can": plugin["can"],
                "site": saved.get("site") or "", "place": saved.get("place") or "", "made": saved.get("made") or {}, "gauge": works.gauge()}

    @web.route("GET", "/api/works/job", lock=False)
    def job(query):
        return works.job(query.get("id"))

    @later("/api/works/pick")
    def pick(v):
        groups = groups_of(v)
        return lambda say: works.pick(groups)

    @later("/api/works/sites")
    def sites(v):
        return lambda say: works.sites()

    @later("/api/works/places")
    def places(v):
        request = {"connection": text(v, "site"), **login_of(v)}

        def work(say):
            try:
                return {"state": "done", "places": works.hone("places", request)["places"]}
            except Answer as e:
                if e.code != "login":
                    raise
                oj = next((c["oj"] for c in works.sites() if c["id"] == request["connection"]), "")
                return {"state": "login", "token": oj == "syncoj", "message": str(e) if "login" in request else ""}
        return work

    @later("/api/works/publish")
    def publish(v):
        """预演发布。写 plan 时先把选好的题存成比赛计划。"""
        request, plan, problems = target(v), v.get("plan"), v.get("problems")
        if not isinstance(problems, list) or not problems or not all(isinstance(p, str) for p in problems):
            raise ClassroomError("请选择题目")

        def work(say):
            if not plan:
                return works.ask("publish", {**request, "problems": problems})
            say("正在将所选题目保存为算砚的比赛计划")
            saved = works.plan(plan.get("title"), problems, plan.get("id"))
            return {**works.ask("publish", {**request, "contest": saved}), "plan": saved}
        return work

    @later("/api/works/contest")
    def contest(v):
        """预演创建比赛。"""
        request = {**target(v), "contest": text(v, "plan"), "start": start_of(v), "hours": hours_of(v), "rule": text(v, "rule")}
        return lambda say: works.ask("create-contest", request, text(v, "key"))

    @web.route("POST", "/api/works/confirm", lock=False)
    def confirm(v):
        return {"job": works.confirm(v.get("code"))}

    @web.route("POST", "/api/works/forget", lock=False)
    def forget(v):
        works.made(text(v, "key"), None)
        return {"ok": True}

    @later("/api/gauge/connect")
    def connect(v):
        return lambda say: works.connect(v.get("url"), v.get("token"), v.get("name"), bool(v.get("remember")))

    @web.route("POST", "/api/gauge/leave", lock=False)
    def leave(v):
        works.client, works.allowed = None, []
        return {"ok": True}

    @later("/api/gauge/exams")
    def exams(v):
        return lambda say: works.exams()

    @later("/api/gauge/new")
    def new(v):
        start, hours = start_of(v), hours_of(v)
        return lambda say: works.exam(text(v, "name"), start, hours, text(v, "key"))

    @later("/api/gauge/fetch", True)
    def fetch(v):
        if type(v.get("id")) is not int:
            raise ClassroomError("请选择场次")
        return lambda say: works.fetch(v["id"], say)
