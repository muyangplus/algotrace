"""网页用的接口：把各模块的结果整理成页面要的样子。计算都在 stats、events 和 roster 里，这里不另算。"""
import json

from . import classroom, lessons, personal, plans, stats
from .classroom import ClassroomError, Topics
from .events import SCORING, TEMPLATES, Events, compare, estimate, examples, training
from .roster import KINDS, Roster


def register(web):
    for add in (roster_routes, track_routes, event_routes, round_routes, lesson_routes):
        add(web)


def scope(web, query):
    """一个班级或分组的比赛和学生；没有选就是全部。contests 是只计入哪些比赛，用逗号隔开。"""
    data = classroom.load(web.root)
    if personal.Me(web.root).on:        # 没结束的比赛先不计入
        data["contests"] = [c for c in data["contests"] if not c["locked"] or c["id"] == query.get("id")]
    only = set(filter(None, query.get("contests", "").split(",")))
    contests = [c for c in data["contests"] if not only or c["id"] in only]
    group = query.get("group") or None
    if not group:
        return contests, data["people"]
    roster = Roster(web.root)
    now = set(roster.at(group, web.today()))
    return roster.limit(contests, group), [x for x in data["people"] if x in now]


def head(c):
    return {"id": c["id"], "title": c["title"], "begin": c["begin"]}


def pending(contests):
    return [{**head(c), "count": n} for c in contests if not c["locked"] and (n := sum(not p["ok"] for p in c["problems"]))]


def student_of(people, who):
    if who not in people:
        raise ClassroomError("未找到该学生的成绩")
    return who


def roster_routes(web):
    root = web.root

    def chosen(v):
        """请求里的成员变动。学生必须是已有的编号。"""
        students = v.get("students")
        if not isinstance(students, list) or not all(isinstance(s, str) for s in students):
            raise ClassroomError("请选择学生")
        people = classroom.register(root)
        for s in students:
            people.find(s)
        return students, v.get("day") or web.today(), v.get("to") or None, v.get("leave") or None

    def makeup(roster, found, to):
        """补课规则打开时，说明转到一个授课班要补哪些课。"""
        store = lessons.Lessons(root)
        if not to or not store.makeup["on"] or roster.group(to)["kind"] != "teach":
            return []
        contests = classroom.load(root)["contests"]
        lack = {s: lessons.lacking(store, roster, roster.group(to)["id"], contests, s, web.today()) for s in found["go"]}
        return [f"{s} 待补课 {len(x)} 节：{'、'.join(dict.fromkeys(i['topic'] for i in x))}" for s, x in lack.items() if x]

    @web.route("GET", "/api/roster")
    def show(query):
        roster, people, today = Roster(root), classroom.register(root), web.today()
        last = roster.changes[-1] if roster.changes else None
        return {"today": today, "me": personal.brief(root, web.names), "kinds": KINDS, "students": [p["id"] for p in people.list],
                "named": web.names, "names": classroom.names(root, people) if web.names and query.get("names") == "1" else {},
                "groups": [{**g, "students": roster.at(g["id"], today)} for g in roster.groups],
                "contests": [{**head({"id": f.name, **t}), **({"locked": True} if t.get("locked") else {})} for t, f in classroom.traces(root)],
                "members": roster.history(), "undo": last and {"id": last["id"], "text": last["text"]}}

    @web.route("POST", "/api/roster/group")
    def group(v):
        roster = Roster(root)
        if v.get("remove"):
            roster.remove_group(v.get("id"))
            g = None
        else:
            g = roster.rename_group(v["id"], v.get("name")) if v.get("id") else roster.add_group(v.get("name"), v.get("kind"))
        roster.save()
        return {"group": g}

    @web.route("POST", "/api/roster/plan")
    def plan(v):
        roster = Roster(root)
        found = roster.plan(*chosen(v))
        return {**found, "lines": roster.describe(found) + makeup(roster, found, v.get("to"))}

    @web.route("POST", "/api/roster/move")
    def move(v):
        roster = Roster(root)
        change = roster.move(*chosen(v))
        roster.save()
        return {"change": change}

    @web.route("POST", "/api/roster/undo")
    def undo(v):
        roster = Roster(root)
        change = roster.undo(v.get("change"))
        roster.save()
        return {"change": change}


def track_routes(web):
    def rows(contests, people):
        known = stats.boards(contests)
        return [{"id": x, **stats.track(contests, x, known), "total": stats.total(contests, x)} for x in people]

    @web.route("GET", "/api/track")
    def track(query):
        contests, people = scope(web, query)
        return {"contests": [{**head(c), "average": stats.rate(c)} for c in contests], "students": rows(contests, people),
                "average": stats.total(contests), "pending": pending(contests)}

    @web.route("GET", "/api/student")
    def student(query):
        contests, _ = scope(web, query)
        everyone = {x for c in contests for x in c["scores"]}
        who, roster = query.get("id"), Roster(web.root)
        classroom.register(web.root).find(who)
        scores = {c["id"]: {"got": sum(v or 0 for v in c["scores"][who].values()), "count": len(c["problems"]),
                            "inside": c.get("members") is None or who in c["members"]} for c in contests if who in c["scores"]}
        weak = stats.weak(contests, who) if who in everyone else []
        for w in weak:
            for p in w["problems"]:
                note = next((c["reviews"].get((who, p["label"])) for c in contests if c["id"] == p["contest"]), None)
                p["review"] = note and {"cause": note["cause"], "summary": note["summary"]}
        return {"id": who, "contests": [head(c) for c in contests], "averages": [stats.rate(stats.peers(c)) for c in contests], "track": stats.track(contests, who),
                "scores": scores, "weak": weak, "members": roster.history(who)}

    @web.route("GET", "/api/weak")
    def weak(query):
        contests, people = scope(web, query)
        each = {x: {t["topic"]: t["rate"] for t in stats.by_topic(contests, x)} for x in people}
        topics = [{**t, "group": classroom.GROUP[t["topic"]], "count": len(t["problems"]), "problems": None,
                   "low": sum(1 for x in people if each[x].get(t["topic"], 1) < stats.WEAK - stats.EPS)} for t in stats.by_topic(contests)]
        return {"contests": [head(c) for c in contests], "topics": topics, "pending": pending(contests)}

    @web.route("GET", "/api/topic")
    def topic(query):
        contests, people = scope(web, query)
        name = query.get("name")
        entry = next((t for t in stats.by_topic(contests) if t["topic"] == name), None)
        if not entry:
            raise ClassroomError("所选比赛未考查该知识点，或该知识点未确认")
        index = {c["id"]: c for c in contests}
        cells = {x: [index[p["contest"]]["scores"].get(x, {}).get(p["label"], False) for p in entry["problems"]] for x in people}
        each = {x: plans.topic_rate(contests, name, [x]) for x in people}
        return {**entry, "group": classroom.GROUP[name], "titles": {c["id"]: c["title"] for c in contests},
                "detail": next((w for w in stats.weak(contests) if w["topic"] == name), None),
                # 没参加是 false，参加了没有提交是 null
                "students": sorted(({"id": x, "cells": cells[x], "rate": each[x]} for x in people if each[x] is not None), key=lambda x: x["rate"]),
                "pending": pending(contests)}

    @web.route("GET", "/api/contest")
    def contest(query):
        contests, _ = scope(web, query)
        c = next((c for c in contests if c["id"] == query.get("id")), None)
        if not c:
            raise ClassroomError("未找到该比赛")
        people = stats.everyone(c)
        return {**head(c), "rule": c["rule"], "locked": c["locked"], "end": c["end"], "overall": {k: v for k, v in c.get("overall", {}).items() if k != "average"}, "problems": [{**p, "average": stats.mean(stats.rates(c, [p]))} for p in c["problems"]],
                "average": stats.rate(c), "mismatches": c["mismatches"],
                # 没有提交是 null，交了还没评测是 false
                "students": sorted(({"id": x, "cells": [c["scores"][x].get(p["label"], False) for p in c["problems"]], "rate": stats.rate(c, x), "rank": stats.rank(c, x)} for x in people),
                                   key=lambda x: x["rank"]),
                "names": list(classroom.GROUP), "code": plans.files(web.root, c["id"])}

    @web.route("GET", "/api/timeline")
    def timeline(query):
        folder = next((f for t, f in classroom.traces(web.root) if f.name == query.get("id") and not t.get("locked")), None)
        if not folder:
            raise ClassroomError("未找到该比赛，或比赛尚未结束")
        trace = json.loads((folder / "trace.json").read_text("utf-8"))
        owner, known = classroom.register(web.root).owner, classroom.accounts(folder)
        # 学生换成全部比赛里的编号，文件里即使有姓名也不返回
        return {**trace, "students": [{"id": owner[known.get(str(s["uid"]), (folder.name, str(s["uid"])))], **{k: v for k, v in s.items() if k not in ("uid", "name")}} for s in trace["students"]]}

    @web.route("POST", "/api/contest/topics")
    def topics(v):
        folder = web.root / str(v.get("contest"))
        if folder.name not in {c.name for _, c in classroom.traces(web.root)} or folder.parent != web.root:
            raise ClassroomError("未找到该比赛")
        trace = next(t for t, f in classroom.traces(web.root) if f.name == folder.name)
        if trace.get("locked"):
            raise ClassroomError("比赛结束后方可填写知识点")
        labels = [p["label"] for p in trace["problems"]]
        known = Topics(web.root)
        if v.get("all"):
            for x in labels:
                if known.get(folder, x)["topics"]:
                    known.confirm(folder, x)
        elif v.get("label") not in labels:
            raise ClassroomError("未找到该题目")
        elif not isinstance(v.get("topics"), list) or not v["topics"]:
            raise ClassroomError("请填写知识点")
        else:
            level = v.get("difficulty")
            known.set(folder, v["label"], [str(t) for t in v["topics"]], int(level) if str(level or "").isdigit() else None)
        known.save()
        return {"ok": True}


def event_routes(web):
    root = web.root

    def goal(events, group, student):
        return {"group": events.goals.get(group, []), "chosen": events.chosen(group, student), "own": events.own(group, student)}

    @web.route("GET", "/api/events")
    def show(query):
        events, roster = Events(root), Roster(root)
        name = {personal.GROUP: "我", **{g["id"]: g["name"] for g in roster.groups}}
        used = {}
        for key, chosen in events.goals.items():
            group, _, student = key.partition("/")
            for eid in chosen:
                u = used.setdefault(eid, {"groups": [], "students": set()})
                if student:
                    u["students"].add(student)
                elif group in name:
                    u["groups"].append(name[group])
        return {"today": web.today(), "scoring": SCORING, "templates": TEMPLATES, "goals": {k: v for k, v in events.goals.items() if "/" not in k},
                "events": [{**{k: v for k, v in e.items() if k not in ("papers", "outline", "lines")},
                            "count": {k: len(e[k]) for k in ("papers", "outline", "lines")},
                            "groups": used.get(e["id"], {}).get("groups", []), "students": len(used.get(e["id"], {}).get("students", ()))}
                           for e in events.list]}

    @web.route("GET", "/api/event")
    def event(query):
        events = Events(root)
        e = events.get(query.get("id"))
        contests, people = scope(web, query)
        who = student_of(people, query["student"]) if query.get("student") else personal.who(root)
        return {"event": e, "people": people, "compare": compare(e, contests, who), "estimate": estimate(e, contests, who),
                "training": training(e, contests, who)}

    @web.route("POST", "/api/event/save")
    def save(v):
        events = Events(root)
        e = events.put(v.get("fields") or {}, v.get("id"), v.get("copy"))
        events.save()
        return {"id": e["id"]}

    @web.route("POST", "/api/event/state")
    def state(v):
        events = Events(root)
        if v.get("remove"):
            events.remove(v.get("id"))
        else:
            events.archive(v.get("id"), v.get("archived"))
        events.save()
        return {"ok": True}

    @web.route("POST", "/api/event/paste")
    def paste(v):
        events = Events(root)
        result = events.paste(v.get("id"), v.get("kind"), v.get("text"))
        events.save()
        return result

    @web.route("POST", "/api/event/drop")
    def drop(v):
        events = Events(root)
        events.drop(v.get("id"), v.get("kind"), v.get("index"))
        events.save()
        return {"ok": True}

    def place(v):
        if personal.Me(root).on:        # 自己用时没有班级，目标记在自己名下
            return personal.GROUP, None
        group = Roster(root).group(v.get("group"))["id"]
        who = v.get("student") or None
        if who:
            classroom.register(root).find(who)
        return group, who

    @web.route("GET", "/api/goals")
    def goals(query):
        """一个班级或分组里每名学生离主要目标多远；给出 student 就列出他的每个目标。"""
        events, (group, who) = Events(root), place(query)
        who = who or personal.who(root)
        contests, people = scope(web, query)

        def one(student, eid):
            e, want = events.get(eid), events.wanted(group, student, eid)
            far = estimate(e, contests, student)
            return {"event": eid, "name": e["name"], "want": want, "estimate": far, "training": training(e, contests, student, 2),
                    "gap": None if far["missing"] else far["bars"][want] - far["value"]}
        if who:
            return {**goal(events, group, who), "goals": [one(who, eid) for eid in events.chosen(group, who)]}
        return {"chosen": events.goals.get(group, []), "students": [
            {"id": x, "own": events.own(group, x), **one(x, events.chosen(group, x)[0])} for x in people if events.chosen(group, x)]}

    @web.route("POST", "/api/goals")
    def choose(v):
        events, (group, who) = Events(root), place(v)
        if v.get("award") and (who or personal.who(root)):
            events.want(group, who or personal.who(root), v.get("event"), v["award"])
        else:
            events.choose(group, v.get("events"), who)
        events.save()
        return {"ok": True}


def round_routes(web):
    root = web.root

    def place(v):
        """-> (班级, 比赛, 现在的学生, 每名学生的目标赛事)"""
        group = Roster(root).group(v.get("group"))
        contests, people = scope(web, {"group": group["id"]})
        events = Events(root)

        def aim(who):
            chosen = events.chosen(group["id"], who) if group["kind"] == "prep" else []
            return events.get(chosen[0]) if chosen else None
        return group, contests, people, aim

    def look(v, which):
        group, contests, people, aim = place(v)
        found = plans.look(root, group["id"], contests, people, aim, which)
        if which and not found:
            raise ClassroomError(f"「{group['name']}」无成员参加该比赛")
        return group, contests, found

    def known(found):
        if not found:
            raise ClassroomError("暂无成员参加过比赛")
        return found["contest"]["id"]

    @web.route("GET", "/api/round")
    def show(query):
        group, contests, found = look(query, query.get("id"))
        if found:
            events = Events(root)
            for f in found["fixes"]:
                f["examples"] = examples(events, f["topic"], f["from"], f["to"])
        return {"round": found}

    @web.route("GET", "/api/plan")
    def plan(query):
        """从现在到目标赛事的比赛日，还有几轮，要补哪些知识点。"""
        events, group = Events(root), Roster(root).group(query.get("group"))
        contests, _ = scope(web, {"group": group["id"]})
        chosen = events.chosen(group["id"])
        e = events.get(chosen[0]) if chosen else None
        return {"event": e and {k: e[k] for k in ("id", "name", "date")}, "years": len({p["year"] for p in e["papers"]}) if e else 0,
                "topics": training(e, contests, None, 99) if e else []}

    @web.route("GET", "/api/today")
    def today(query):
        """每个班级和分组走到哪一步。"""
        return {"lessons": {g["id"]: brief(web, g) for g in Roster(root).groups if g["kind"] == "teach"}, "rounds": {g["id"]: look({"group": g["id"]}, None)[2] for g in Roster(root).groups if g["kind"] != "teach"}}

    @web.route("POST", "/api/round/reviewed")
    def reviewed(v):
        group, contests, found = look(v, v.get("contest"))
        store, at = plans.Plans(root), known(found)
        plans.label_of(next(c for c in contests if c["id"] == at), v.get("label"))
        store.reviewed(group["id"], at, v["label"], bool(v.get("on")))
        store.save()
        return {"ok": True}

    @web.route("POST", "/api/round/assign")
    def assign(v):
        group, _, found = look(v, v.get("contest"))
        store, topic, at = plans.Plans(root), v.get("topic"), known(found)
        if v.get("undo"):
            store.unassign(group["id"], at, topic)
        else:
            chosen = [f for f in found["fixes"] if not f["assigned"] and topic in (None, f["topic"])]
            if not chosen:
                raise ClassroomError("没有待布置的练习")
            store.assign(group["id"], at, chosen, web.today())
        store.save()
        return {"ok": True}

    @web.route("POST", "/api/round/every")
    def every(v):
        group = Roster(root).group(v.get("group"))
        store = plans.Plans(root)
        store.set_every(group["id"], v.get("days"))
        store.save()
        return {"ok": True}


def brief(web, group):
    """一个班的课程：每节课走到哪一步，几个人掌握了。"""
    roster, store, today = Roster(web.root), lessons.Lessons(web.root), web.today()
    rows, contests = store.of(group["id"]), classroom.load(web.root)["contests"]
    at, done = lessons.now(rows, today), lessons.over(rows, today)
    out = []
    for i, x in enumerate(rows):
        students = roster.at(group["id"], x["day"])
        each = {s: lessons.master(x, contests, s) for s in students} if x in done else {}
        out.append({"id": x["id"], "no": i + 1, "day": x["day"], "topic": x["topic"], "stage": lessons.stage(x), "over": x in done,
                    "students": len(students), "known": sum(r is not None for r in each.values()), "ok": sum(map(lessons.passed, each.values())), "each": each})
    return {"now": at, "lessons": out}


def lesson_routes(web):
    root = web.root

    def place(v):
        group = Roster(root).group(v.get("group"))
        if group["kind"] != "teach":
            raise ClassroomError(f"「{group['name']}」不是授课班级")
        return group

    @web.route("GET", "/api/lessons")
    def show(query):
        group, roster, store = place(query), Roster(root), lessons.Lessons(root)
        found, contests, events = brief(web, group), classroom.load(root)["contests"], Events(root)
        students = roster.at(group["id"], web.today())
        done = lessons.over(store.of(group["id"]), web.today())
        chosen = events.chosen(group["id"])
        e = events.get(chosen[0]) if chosen else None
        need = list(dict.fromkeys(t for p in e["papers"] for t in p["topics"])) if e else []
        planned = {x["topic"] for x in store.of(group["id"])}
        return {**found, "students": [{"id": s, "each": {x["id"]: lessons.master(x, contests, s) for x in done}, "streak": lessons.streak(done, contests, s),
                                       "lacking": lessons.lacking(store, roster, group["id"], contests, s, web.today())} for s in students],
                "makeup": store.makeup, "event": e and {"id": e["id"], "name": e["name"], "need": len(need), "left": [t for t in need if t not in planned]}}

    @web.route("GET", "/api/lesson")
    def one(query):
        group, roster, store = place(query), Roster(root), lessons.Lessons(root)
        x, rows = store.get(group["id"], query.get("id")), store.of(group["id"])
        contests, at = classroom.load(root)["contests"], rows.index(x)
        students = roster.at(group["id"], x["day"])
        before, after = rows[at - 1] if at else None, rows[at + 1] if at + 1 < len(rows) else None
        name = lambda y: y and {"id": y["id"], "no": rows.index(y) + 1, "topic": y["topic"], "day": y["day"]}
        every = [{"id": s, "before": stats.mean(lessons.rates(x, contests, s, False)), "after": lessons.master(x, contests, s),
                  "count": len(lessons.rates(x, contests, s))} for s in students]
        return {**x, "no": at + 1, "count": len(rows), "stage": lessons.stage(x), "current": at == lessons.now(rows, web.today()), "students": every,
                "previous": before and {**name(before), "known": sum(lessons.master(before, contests, s) is not None for s in students),
                                        "missed": lessons.missed(before, contests, students)},
                "next": name(after), "examples": lessons.choices(x, contests, Events(root), students), "practice": lessons.practice(x, contests, students),
                "contests": [head(c) for c in reversed(contests)], "names": list(classroom.GROUP)}

    @web.route("POST", "/api/lesson/add")
    def add(v):
        group, store = place(v), lessons.Lessons(root)
        count = store.add(group["id"], v.get("text"), v.get("first") or web.today(), v.get("every"))
        store.save()
        return {"count": count}

    @web.route("POST", "/api/lesson/save")
    def save(v):
        group, store = place(v), lessons.Lessons(root)
        fields = v.get("fields")
        if not isinstance(fields, dict):
            raise ClassroomError("请求格式不正确")
        ids = {f.name for _, f in classroom.traces(root)}
        for k in lessons.LINKS:
            if isinstance(fields.get(k), list) and not set(map(str, fields[k])) <= ids:
                raise ClassroomError("未找到该比赛")
        store.change(group["id"], v.get("id"), fields)
        store.save()
        return {"ok": True}

    @web.route("POST", "/api/lesson/remove")
    def remove(v):
        group, store = place(v), lessons.Lessons(root)
        store.remove(group["id"], v.get("id"))
        store.save()
        return {"ok": True}

    @web.route("GET", "/api/settings")
    def settings(query):
        return {"makeup": lessons.Lessons(root).makeup}

    @web.route("POST", "/api/settings")
    def change(v):
        store = lessons.Lessons(root)
        store.set_makeup(v.get("on"), v.get("line"), v.get("other"))
        store.save()
        return {"ok": True}
