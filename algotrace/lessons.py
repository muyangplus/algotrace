"""授课：一个班的每节课，以及学生掌握了没有。

data/lessons.json   每个班的课程，和补课规则。只有学生编号，没有姓名

一节课讲一个知识点，分五步：备课、讲课、课堂讲评、课后练习、掌握情况。课堂练习和课后练习就是 OJ 上的比赛，
取得成绩之后关联到这节课。掌握没有，看上课以后的全部成绩：关联的练习，和比赛里考到这个知识点的题。
"""
import re
from datetime import date, timedelta
from pathlib import Path

from . import stats
from .classroom import ClassroomError, read, topic
from .events import number
from .roster import check_day, day_of

MASTER = 0.6    # 得分率达到这个数算掌握
MOST = 200      # 一个班最多几节课
MAKEUP = {"on": False, "line": 60, "other": True}
LINKS = ("class", "home")
MARKS = ("prepared", "taught", "reviewed", "assigned")


class Lessons:
    def __init__(self, root):
        self.path = Path(root) / "lessons.json"
        data = read(self.path, {})
        self.groups = data.get("groups", {})        # 班级编号 -> [一节课]，按日期排
        self.makeup = {**MAKEUP, **data.get("makeup", {})}
        self.last = data.get("last", 0)

    def save(self):
        from .connect import dump
        dump(self.path, {"last": self.last, "makeup": self.makeup, "groups": self.groups})

    def of(self, group):
        return self.groups.get(group, [])

    def get(self, group, lid):
        for x in self.of(group):
            if x["id"] == lid:
                return x
        raise ClassroomError("未找到该课程")

    def order(self, group):
        self.groups[group].sort(key=lambda x: (x["day"], int(x["id"][1:])))

    def add(self, group, text, first, every=7):
        """一行一节课。行首可以写日期；没有写的，从 first 起每隔 every 天一节。有一行不对就都不加。"""
        every, rows = number(every, "间隔的天数", 1, 90) or 7, []
        day = date.fromisoformat(check_day(first))
        for raw in filter(str.strip, str(text or "").splitlines()):
            m = re.match(r"\s*(\d{4}-\S+)\s+(.+)", raw)
            if m:
                day = date.fromisoformat(check_day(m[1]))
            rows.append((day.isoformat(), self.topic((m[2] if m else raw).strip())))
            day += timedelta(days=every)
        if not rows:
            raise ClassroomError("请填写每节课的知识点，每行一节")
        if len(self.of(group)) + len(rows) > MOST:
            raise ClassroomError(f"一个班最多 {MOST} 节课")
        for when, name in rows:
            self.last += 1
            self.groups.setdefault(group, []).append({
                "id": f"l{self.last}", "day": when, "topic": name, "examples": None, **{k: False for k in MARKS}, **{k: [] for k in LINKS}})
        self.order(group)
        return len(rows)

    @staticmethod
    def topic(name):
        found = topic(name)
        if not found:
            raise ClassroomError(f"无法识别的知识点：{name}")
        return found

    def change(self, group, lid, fields):
        x, new = self.get(group, lid), {}
        for k, v in fields.items():
            if k == "day":
                new[k] = check_day(v)
            elif k == "topic":
                new[k] = self.topic(str(v or ""))
                if new[k] != x[k]:
                    new["examples"] = None
            elif k in MARKS:
                new[k] = bool(v)
            elif k in LINKS or k == "examples":
                if not isinstance(v, list) or not all(isinstance(i, str) for i in v):
                    raise ClassroomError("请求格式不正确")
                new[k] = list(dict.fromkeys(v))
        x.update(new)
        self.order(group)

    def remove(self, group, lid):
        self.groups[group].remove(self.get(group, lid))

    def set_makeup(self, on, line, other):
        line = number(line, "得分率", 1, 100)
        if line is None:
            raise ClassroomError("请填写得分率")
        self.makeup = {"on": bool(on), "line": line, "other": bool(other)}


def stage(x):
    """走到第几步：0 备课，1 讲课，2 课堂讲评，3 课后练习，4 看掌握情况，5 都做完了。"""
    for i, k in enumerate(MARKS):
        if not x[k]:
            return i
    return 5 if x["home"] else 4


def now(rows, today):
    """现在该管第几节课：最近上过的一节还没做完就是它，否则是下一节。没有课时是 None。"""
    past = [i for i, x in enumerate(rows) if x["day"] <= today]
    if not past:
        return 0 if rows else None
    last = past[-1]
    return last if stage(rows[last]) < 4 or last == len(rows) - 1 else last + 1


def over(rows, today):
    """已经上过的课：日期已经过了，或者标过讲完。"""
    return [x for x in rows if x["day"] < today or x["taught"]]


def rates(x, contests, who, after=True):
    """一名学生在这个知识点上的每道题。after：上课以后，包括关联的练习；否则是上课以前。"""
    linked, out = {*x["class"], *x["home"]}, []
    for c in contests:
        mine = c["id"] in linked
        if mine and not after or not mine and (day_of(c["begin"]) >= x["day"]) != after:
            continue
        out += stats.rates(c, [p for p in c["problems"] if mine or p["ok"] and x["topic"] in p["topics"]], who)
    return out


def master(x, contests, who):
    return stats.mean(rates(x, contests, who))


def passed(rate):
    return rate is not None and rate >= MASTER - stats.EPS


def missed(x, contests, students):
    """学过但没有掌握的。没有成绩的不算。"""
    return [s for s in students if (r := master(x, contests, s)) is not None and not passed(r)]


def streak(rows, contests, who):
    """从最近一节往前，连续几节没掌握。没有成绩的课跳过。"""
    count = 0
    for x in reversed(rows):
        r = master(x, contests, who)
        if r is None:
            continue
        if passed(r):
            break
        count += 1
    return count


def practice(x, contests, students):
    """课堂练习的结果，得分低的在前。"""
    own = [c for c in contests if c["id"] in x["class"]]
    problems = [{"contest": c["id"], "label": p["label"], "title": p["title"]} for c in own for p in c["problems"]]
    rows = []
    for s in students:
        cells = [c["scores"][s].get(p["label"], False) if s in c["scores"] else False for c in own for p in c["problems"]]
        got = [v or 0 for v in cells if v is not False]
        if got:
            rows.append({"id": s, "cells": cells, "rate": stats.mean(got)})
    return {"problems": problems, "students": sorted(rows, key=lambda r: r["rate"])}


def choices(x, contests, events, students):
    """可以当例题的题：考过的，和往届题目。难度低的在前；没有选过时，先选前三道。"""
    found = []
    for c in contests:
        for p in c["problems"]:
            if p["ok"] and x["topic"] in p["topics"] and c["id"] not in x["class"] + x["home"]:
                notes = [{"student": s, "cause": n["cause"], "summary": n["summary"]} for (s, label), n in c["reviews"].items()
                         if label == p["label"] and s in students]
                found.append({"id": f"{c['id']}/{p['label']}", "title": f"{p['label']} {p['title']}", "from": c["title"], "difficulty": p["difficulty"],
                              "contest": c["id"], "label": p["label"], "notes": notes, "rate": stats.mean([v for s in students for v in stats.rates(c, [p], s)])})
    for e in events.list:
        found += [{"id": f"{e['id']}/{p['year']}/{p['label']}", "title": f"{p['label']} {p['title']}", "from": f"{e['name']} {p['year']}",
                   "difficulty": p["difficulty"], "contest": None, "label": p["label"], "notes": [], "rate": None} for p in e["papers"] if x["topic"] in p["topics"]]
    found.sort(key=lambda p: p["difficulty"] or 5)
    chosen = [p["id"] for p in found[:3]] if x["examples"] is None else x["examples"]
    return [{**p, "chosen": p["id"] in chosen} for p in found]


def lacking(store, roster, group, contests, who, today):
    """要补的课：加入以前讲过、自己又没有达到的。补课规则没有打开时总是空的。"""
    if not store.makeup["on"]:
        return []
    out = []
    for x in over(store.of(group), today):
        if who in roster.at(group, x["day"]):
            continue
        got = rates(x, contests, who) + (rates(x, contests, who, False) if store.makeup["other"] else [])
        r = stats.mean(got)
        if r is None or r < store.makeup["line"] / 100 - stats.EPS:
            out.append({"id": x["id"], "day": x["day"], "topic": x["topic"], "rate": r})
    return out
