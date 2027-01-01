"""一轮一轮的训练：训练 → 比赛 → 讲评 → 补弱 → 再测。备赛组和日常训练都按这个走。

data/plans.json   每个班级或分组隔几天一轮，哪些题标为讲评过，每场比赛之后布置了什么。只有学生编号，没有姓名

一场比赛就是一轮；这一轮的再测，就是下一场比赛。布置时记下当时的知识点和学生，以后成绩变了也不改，
所以再测只看当时补过的学生。没有布置过的，不假装布置过。
"""
from datetime import date, timedelta
from pathlib import Path

from . import stats
from .classroom import ClassroomError, read
from .events import Events, number, training, weakness
from .roster import Roster, day_of, order

HARD = 0.6      # 全体平均低于这个数的题，至少讲评一份
EACH = 2        # 每名学生一轮补几个知识点
EVERY = 14      # 默认隔几天一轮


class Plans:
    def __init__(self, root):
        self.path = Path(root) / "plans.json"
        self.data = read(self.path, {})         # 班级编号 -> {"every", "rounds": {比赛: {"reviewed": [题号], "fixes": [...]}}}

    def save(self):
        from .connect import dump
        dump(self.path, self.data)

    def of(self, group):
        return self.data.setdefault(group, {"every": EVERY, "rounds": {}})

    def every(self, group):
        return self.data.get(group, {}).get("every", EVERY)

    def set_every(self, group, days):
        days = number(days, "每轮的天数", 1, 90)
        if days is None:
            raise ClassroomError("请填写每轮的天数")
        self.of(group)["every"] = days

    def round(self, group, contest):
        """只读；没有记录时是空的。"""
        return {"reviewed": [], "fixes": [], **self.data.get(group, {}).get("rounds", {}).get(contest, {})}

    def change(self, group, contest):
        return self.of(group)["rounds"].setdefault(contest, {"reviewed": [], "fixes": []})

    def reviewed(self, group, contest, label, on=True):
        rows = self.change(group, contest)["reviewed"]
        if on and label not in rows:
            rows.append(label)
        elif not on and label in rows:
            rows.remove(label)

    def assign(self, group, contest, fixes, day):
        """记下布置了什么。同一个知识点再布置一次是更新。"""
        rows = self.change(group, contest)["fixes"]
        for f in fixes:
            rows[:] = [x for x in rows if x["topic"] != f["topic"]]
            rows.append({**{k: f[k] for k in ("topic", "from", "to", "students")}, "day": day})

    def unassign(self, group, contest, topic):
        rows = self.change(group, contest)["fixes"]
        rows[:] = [x for x in rows if x["topic"] != topic]

    def merge(self, keep, other):
        found = False
        for g in self.data.values():
            for f in (f for r in g["rounds"].values() for f in r["fixes"]):
                if other in f["students"]:
                    f["students"] = order({keep if x == other else x for x in f["students"]})
                    found = True
        return found


def merge_students(root, keep, other):
    """两个编号是同一名学生时，班级、目标和训练记录一起并过去。-> 改动过、要保存的几个"""
    return [x for x in (Roster(root), Events(root), Plans(root)) if x.merge(keep, other)]


def taken(contests):
    """当天有成员参加的比赛。contests 先用 Roster.limit 标过成员。"""
    return [c for c in contests if stats.everyone(c)]


def hard(contest, marked=()):
    """难题，以及讲评过没有：写过讲评，或者教师标过。"""
    done = {label for _, label in contest["reviews"]} | set(marked)
    return [{"label": p["label"], "title": p["title"], "average": a, "reviewed": p["label"] in done}
            for p in contest["problems"] if (a := stats.mean(stats.rates(contest, [p]))) is not None and a < HARD - stats.EPS]


def todo(event, contests, who, limit=EACH, everybody=None):
    """一名学生先补什么：有目标赛事就按丢分多少，没有就按弱点。"""
    return training(event, contests, who, limit, everybody) if event else weakness(contests, who, limit, everybody)


def suggest(contests, students, aim):
    """每名学生取最该补的几个知识点，同一知识点的人编成一组，人多的在前。aim(学生) 是他的目标赛事或 None。"""
    groups, everybody = {}, stats.whole(contests)
    for who in students:
        for x in todo(aim(who), contests, who, everybody=everybody):
            g = groups.setdefault(x["topic"], {"topic": x["topic"], "from": None, "to": None, "students": []})
            g["students"].append(who)
            low = x["from"] or x["to"]
            g["from"] = min(filter(None, (g["from"], low)), default=None)
            g["to"] = max(filter(None, (g["to"], x["to"])), default=None)
    return sorted(groups.values(), key=lambda g: -len(g["students"]))


def topic_rate(contests, topic, students):
    got = [v for c in contests for p in c["problems"] if p["ok"] and topic in p["topics"] for s in students for v in stats.rates(c, [p], s)]
    return stats.mean(got)


def retest(fixes, before, after):
    """补过的知识点在下一场考得怎样。只算当时补过的学生；没考到是 None。"""
    return [{"topic": f["topic"], "students": f["students"], "before": topic_rate(before, f["topic"], f["students"]),
             "after": topic_rate([after], f["topic"], f["students"]),
             "each": {s: topic_rate([after], f["topic"], [s]) for s in f["students"]}} for f in fixes]


def look(root, group, contests, students, aim, which=None):
    """一轮的全部情况；which 是比赛编号，默认最近一场。没有比赛时返回 None。"""
    plans, own = Plans(root), taken(contests)
    at = next((i for i, c in enumerate(own) if c["id"] == which), None) if which else len(own) - 1
    if not own or at is None:
        return None
    c, last = own[at], at == len(own) - 1
    saved = plans.round(group, c["id"])
    marked = {f["topic"] for f in saved["fixes"]}
    # 只有最近一轮还能布置；以前的只列出当时布置过的
    fresh = [f for f in suggest(own, students, aim) if f["topic"] not in marked] if last else []
    fixes = [{**f, "assigned": True} for f in saved["fixes"]] + [{**f, "assigned": False} for f in fresh]
    tough, waiting = hard(c, saved["reviewed"]), sum(not p["ok"] for p in c["problems"])
    follow = None if last else own[at + 1]
    before = plans.round(group, own[at - 1]["id"])["fixes"] if at else []
    name = lambda x: x and {"id": x["id"], "title": x["title"], "begin": x["begin"]}
    stage = (2 if waiting or any(not p["reviewed"] for p in tough) else 3 if any(not f["assigned"] for f in fixes) else 4) if last else 5
    return {"contest": name(c), "no": at + 1, "count": len(own), "last": last, "stage": stage, "every": plans.every(group),
            "unconfirmed": waiting, "hard": tough, "marked": saved["reviewed"], "fixes": fixes, "next": name(follow),
            "next_day": (date.fromisoformat(day_of(c["begin"])) + timedelta(days=plans.every(group))).isoformat() if last else None,
            "previous": name(own[at - 1]) if at else None, "trained": retest(before, own[:at], c) if before else [],
            "retest": retest(saved["fixes"], own[:at + 1], follow) if follow else []}


def label_of(contest, label):
    if label not in {p["label"] for p in contest["problems"]}:
        raise ClassroomError("未找到该题目")
    return label


def files(root, contest):
    """能不能在网页里讲评这场比赛的代码。"""
    folder = Path(root) / contest
    return (folder / "contest.json").exists() and any((folder / "code").glob("S*.c*"))

