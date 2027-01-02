"""学生个人使用：用自己的 OJ 账号，只取和只看自己的。

data/private/me.json   谁在用（me 是自己用，teacher 是教师）、自己在各站点的账号、每场比赛之后标为做完的事

一个文件夹只给一个人用。别人的姓名、账号和成绩不保存，全体的数字只有每道题的平均、人数和自己的名次。
密码默认只在内存里，关掉算迹就没有了；选择记住时加密保存，见 vault.py。登录令牌不保存。
"""
import shutil
import threading
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from . import classroom, connect, stats
from .busy import using
from .classroom import ClassroomError, read
from .events import Events, training, weakness
from .hoj_client import HojClient, HojError, parse_site, parse_url
from .hydro_export import ExportError

GROUP = "me"        # 自己的目标赛事记在这个名下，班级编号都是 g 开头，不会相同
LOCAL = ("localhost", "127.0.0.1", "::1")
FILES = ("topics.json", "events.json", "plans.json", "lessons.json", "roster.json")


class Me:
    def __init__(self, root):
        self.root = Path(root)
        self.path = self.root / "private" / "me.json"
        data = read(self.path, {})
        self.mode = data.get("mode")
        self.accounts = data.get("accounts", [])    # {"base", "uid", "username", "last"}
        self.done = data.get("done", {})            # 比赛 -> [题号，或 "练 知识点"]

    @property
    def on(self):
        return self.mode == "me"

    def save(self):
        connect.dump(self.path, {"mode": self.mode, "accounts": self.accounts, "done": self.done})

    def choose(self, mode):
        if mode not in ("me", "teacher"):
            raise ClassroomError("请选择使用方式")
        if mode != self.mode and occupied(self.root):
            raise ClassroomError("该文件夹中已有比赛，不能更改使用方式。请先删除全部数据，或指定另一个文件夹：python -m algotrace web <文件夹>")
        self.mode = mode

    def use(self, base, uid, username):
        """记下自己的账号。同一个站点换了账号，多半是换了人，不能混在一起。"""
        old = next((a for a in self.accounts if a["base"] == base), None)
        if old and old["uid"] != str(uid):
            raise HojError(f"该文件夹中保存的是「{old['username']}」的数据。更换账号前请先删除全部数据，或指定另一个文件夹。", final=True)
        if not old:
            old = {"base": base, "uid": str(uid), "last": None}
            self.accounts.append(old)
        old["username"] = username or old.get("username")
        return old


def occupied(root):
    return bool(classroom.traces(Path(root))) or bool(read(Path(root) / "roster.json", {}).get("groups"))


def brief(root, names=True):
    me = Me(root)
    return {"mode": me.mode or ("teacher" if occupied(root) else None), "id": who(root),
            "accounts": [{**a, "username": a.get("username") if names else None, "site": urlsplit(a["base"]).netloc} for a in me.accounts]}


def who(root):
    """自己的学生编号；不是个人使用，或者还没有取过比赛时是 None。"""
    if not Me(root).on:
        return None
    people = classroom.register(Path(root)).list
    return people[0]["id"] if people else None


def clear(root):
    """删掉自己的全部数据。只删算迹写的，文件夹里别的东西不动。"""
    root = Path(root)
    for names in list(root.glob("*/private/names.json")):       # 取到一半的也有自己的账号
        shutil.rmtree(names.parent.parent)
    for name in (*FILES, "private/people.json", "private/me.json", "private/secrets.json"):
        if (root / name).exists():
            (root / name).unlink()


def submissions(folder):
    """每道题的每次提交，画得分过程用。"""
    trace = read(folder / "trace.json", {})
    mine = trace["students"][0]["problems"] if trace.get("students") else {}
    return {"begin": trace["begin"], "end": trace["end"], "problems": [
        {"label": p["label"], "title": p["title"], "full": p["full"], "average": trace["overall"]["average"].get(p["label"]),
         "score": mine.get(str(p["pid"]), {}).get("score"), "counted": mine.get(str(p["pid"]), {}).get("counted"),
         "list": [{k: s[k] for k in ("time", "score", "status")} for s in mine.get(str(p["pid"]), {}).get("submissions", [])]}
        for p in trace["problems"]]}


def coded(folder, label):
    return any((folder / "code").glob(f"S*-{classroom.safe(label)}-*.c*"))


def plan(root):
    """最近一场结束的比赛之后要做什么：先看没拿满分的题，再练最弱的知识点，下一场再测。"""
    me, mine = Me(root), who(root)
    contests = [c for c in classroom.load(root)["contests"] if not c["locked"] and mine in c["scores"]]
    if not contests:
        return None
    c, before = contests[-1], contests[-2] if len(contests) > 1 else None
    done, row = me.done.get(c["id"], []), c["scores"][mine]
    look = []
    for p in c["problems"]:
        value = row.get(p["label"])
        if p["label"] in row and (value or 0) < 1 - stats.EPS and coded(root / c["id"], p["label"]):
            read_ = (mine, p["label"]) in c["reviews"]
            look.append({"label": p["label"], "title": p["title"], "topics": p["topics"], "rate": value or 0,
                         "average": c["overall"]["average"].get(p["label"]), "reviewed": read_, "done": read_ or p["label"] in done})
    look.sort(key=lambda x: -x["rate"])     # 差得少的先看，容易补上
    events = Events(root)
    goal = events.chosen(GROUP)
    every = stats.whole(contests)
    found = training(events.get(goal[0]), contests, mine, 2, every) if goal else weakness(contests, mine, 2, every)
    return {"no": len(contests), "id": c["id"], "title": c["title"], "begin": c["begin"], "rate": stats.rate(c, mine), "average": stats.rate(c),
            "look": look, "train": [{**x, "done": f"练 {x['topic']}" in done} for x in found],
            "trained": [x[2:] for x in me.done.get(before["id"], []) if x.startswith("练 ")] if before else [],
            "unconfirmed": sum(not p["ok"] for p in c["problems"])}


class Fetch:
    """在后台一场一场地取。同一时间只做一件。"""

    def __init__(self, web):
        self.web, self.clients, self.refused = web, {}, set()      # refused 是保存的密码登录失败的站点，不再自动重试，免得账号被锁
        self.entry = threading.Lock()
        web.forget.append(self.forget)
        self.job = {"running": False, "done": 0, "total": 0, "say": "", "errors": []}
        self.lock = threading.Lock()

    def client(self, base):
        """已登录的站点。没有登录但保存过密码时，用它登录。"""
        with self.entry:
            if base not in self.clients:
                saved = None if base in self.refused else self.web.vault.get("oj", base)
                if not saved:
                    raise ClassroomError("请先登录")
                client = HojClient(base)
                try:
                    client.login(saved["username"], saved["password"])
                except HojError as e:
                    if e.refused:
                        self.refused.add(base)
                    raise ClassroomError(f"使用已保存的密码登录失败：{e}") from None
                self.signed(client)
            return self.clients[base]

    def signed(self, client):
        self.clients[client.base] = client
        self.refused.discard(client.base)

    def ready(self):
        """不用再输入密码的站点。"""
        found = self.web.vault.show()
        saved = [] if found["locked"] or found["error"] else [x["slot"] for x in found["list"] if x["kind"] == "oj"]
        return list(dict.fromkeys([*self.clients, *(b for b in saved if b not in self.refused)]))

    def forget(self, kind, slot):
        if kind == "oj":
            self.clients.pop(slot, None)

    def start(self, base, ids):
        client = self.client(base)
        with self.lock:
            if self.job["running"]:
                raise ClassroomError("正在取得比赛，请等待完成")
            self.job = {"running": True, "done": 0, "total": len(ids), "say": "", "errors": []}
        threading.Thread(target=self.run, args=(client, ids, self.job), daemon=True).start()

    def run(self, client, ids, job):
        with using("connect"):
            self.fetch(client, ids, job)

    def fetch(self, client, ids, job):
        from .__main__ import html
        root = self.web.root
        try:
            for cid in ids:
                folder = connect.place(root, client.base, cid)

                def say(text):
                    job["say"] = text
                    if folder.exists():
                        connect.logger(folder / "connect.log", False)(text)
                try:
                    connect.sync(client, cid, folder, html, say, root)
                except (HojError, ExportError, ClassroomError, OSError) as e:
                    job["errors"].append(f"比赛 {cid}：{e}")
                job["done"] += 1
            with self.web.lock:
                me = Me(root)
                for a in me.accounts:
                    if a["base"] == client.base:
                        a["last"] = datetime.now().isoformat(timespec="minutes")
                me.save()
        except Exception as e:      # 没料到的错也要告诉页面，不能一直显示正在取回
            job["errors"].append(f"程序出错：{type(e).__name__} {e}")
            raise
        finally:
            job["running"] = False


def routes(web):
    root, fetch = web.root, Fetch(web)

    def own():
        me = Me(root)
        if not me.on:
            raise ClassroomError("当前不是个人使用")
        return me

    def text(v, name):
        if not isinstance(v.get(name), str) or not v[name].strip():
            raise ClassroomError("请填写全部内容")
        return v[name]

    def asked(f, *args):
        """问站点，出错时把原因告诉页面。"""
        try:
            return f(*args)
        except HojError as e:
            raise ClassroomError(str(e)) from None

    @web.route("POST", "/api/me/mode")
    def mode(v):
        me = Me(root)
        me.choose(v.get("mode"))
        me.save()
        return {"ok": True}

    @web.route("POST", "/api/me/login", lock=False)
    def login(v):
        own()
        base = asked(parse_site, text(v, "url"))
        if urlsplit(base).scheme == "http" and urlsplit(base).hostname not in LOCAL and not v.get("plain"):
            return {"plain": True}
        client, name, password = HojClient(base), text(v, "username").strip(), text(v, "password")
        if v.get("remember"):
            web.vault.ready()
        asked(client.login, name, password)
        with web.lock:
            me = own()
            if client.uid:
                asked(me.use, base, client.uid, client.username)
                me.save()
        if v.get("remember"):
            web.vault.put("oj", base, {"username": name, "password": password})
        else:
            web.vault.remove("oj", base)
        fetch.signed(client)
        return {"base": base}

    @web.route("GET", "/api/me/contests", lock=False)
    def contests(query):
        """站点上的比赛，标出自己交过的和已经取回的。"""
        own()
        client = fetch.client(query.get("base"))
        page = int(query["page"]) if str(query.get("page", "")).isdigit() else 1
        found, total = asked(client.contests, max(1, page), query.get("keyword", ""))
        have = {f.name: bool(t.get("locked")) for t, f in classroom.traces(root)}
        out, asking = [], True
        for c in found:
            joined = None
            if asking and c.get("status") != -1:
                try:
                    joined = client.joined(c["id"])
                except HojError:        # 站点忙，不再逐场问，让学生自己勾
                    asking = False
            name = connect.place(root, client.base, c["id"]).name
            out.append({"id": c["id"], "title": c.get("title"), "begin": c.get("startTime"), "status": c.get("status"),
                        "have": name in have, "wait": have.get(name, False),
                        "joined": name in have or joined})
        return {"contests": out, "total": total, "page": page, "more": page * 20 < total}

    @web.route("POST", "/api/me/fetch", lock=False)
    def start(v):
        own()
        base, ids = v.get("base"), v.get("ids") or []
        if not isinstance(ids, list) or not all(isinstance(x, int) for x in ids) or len(ids) > 100:
            raise ClassroomError("请选择比赛")
        for line in str(v.get("urls") or "").split():
            at, cid = asked(parse_url, line)
            if at != base:
                raise ClassroomError(f"{line} 不是 {urlsplit(base or '').netloc} 的比赛")
            ids.append(cid)
        if not ids:
            raise ClassroomError("请选择比赛")
        fetch.start(base, list(dict.fromkeys(ids)))
        return {"ok": True}

    @web.route("GET", "/api/me/job", lock=False)
    def job(query):
        return fetch.job

    @web.route("GET", "/api/me/home")
    def home(query):
        own()
        running = [{"id": f.name, "title": t["title"], "end": t["end"]} for t, f in classroom.traces(root) if t.get("locked")]
        return {"plan": plan(root), "running": running, "signed": fetch.ready()}

    @web.route("GET", "/api/me/contest")
    def contest(query):
        own()
        folder = next((f for _, f in classroom.traces(root) if f.name == query.get("id")), None)
        if not folder:
            raise ClassroomError("未找到该比赛")
        found = plan(root)
        return {**submissions(folder), "coded": [p["label"] for p in read(folder / "trace.json", {})["problems"] if coded(folder, p["label"])],
                "look": found["look"] if found and found["id"] == folder.name else []}

    @web.route("GET", "/api/me/topics")
    def topics(query):
        own()
        mine = who(root)
        from .routes import head, pending, scope
        found, _ = scope(web, query)
        every = stats.whole(found)
        return {"contests": [head(c) for c in found], "pending": pending(found), "topics": [
            {**t, "group": classroom.GROUP[t["topic"]], "everyone": every[t["topic"]], "count": len(t["problems"])} for t in stats.by_topic(found, mine)]}

    @web.route("POST", "/api/me/done")
    def done(v):
        me = own()
        if v.get("contest") not in {f.name for _, f in classroom.traces(root)}:
            raise ClassroomError("未找到该比赛")
        found, what = me.done.setdefault(v["contest"], []), text(v, "what")
        if v.get("on") and what not in found:
            found.append(what)
        elif not v.get("on") and what in found:
            found.remove(what)
        me.save()
        return {"ok": True}

    @web.route("POST", "/api/me/clear")
    def wipe(v):
        own()
        if fetch.job["running"]:
            raise ClassroomError("正在取得比赛，请等待完成")
        if v.get("sure") is not True:
            raise ClassroomError("请先确认删除")
        clear(root)
        web.vault.clear()
        fetch.clients.clear()
        return {"ok": True}
