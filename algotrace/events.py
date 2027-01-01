"""目标赛事：教师自己建立的任意赛事、往届资料，以及学生离它还差多少。

data/events.json   赛事、往届题目、考纲、分数线，和每个班级、学生选的目标。没有姓名

除了名称，其他都可以不填：没有往届题目就不比较差距，没有分数线就不估计奖项。
往届题目只记录索引（年份、题号、题名、知识点、难度），不收题面和数据。
"""
import math
import re
from statistics import fmean
from pathlib import Path

from . import stats
from .classroom import ClassroomError, read, topic
from .roster import check_day

SCORING = {"points": "按得分，有部分分", "solved": "按过题数，没有部分分"}
REACH = 0.6         # 得分率达到这个数，算达到赛事的要求
ENOUGH = 4          # 至少参加几场比赛才估计得分
#: 模板只有赛制，不带题目和分数线
TEMPLATES = (
    {"name": "CSP-J 第二轮", "category": "全国", "scoring": "points", "problems": 4, "full": 100, "hours": 3.5},
    {"name": "CSP-S 第二轮", "category": "全国", "scoring": "points", "problems": 4, "full": 100, "hours": 4},
    {"name": "NOIP", "category": "全国", "scoring": "points", "problems": 4, "full": 100, "hours": 4.5},
    {"name": "ICPC 区域赛", "category": "XCPC", "scoring": "solved", "hours": 5},
    {"name": "CCPC 省赛", "category": "XCPC", "scoring": "solved", "hours": 5},
)
EMPTY = {"category": "", "scoring": "points", "date": "", "problems": None, "full": None, "hours": None, "archived": False}
ROWS = ("papers", "outline", "lines")


def number(value, name, low, high, whole=True):
    if value in (None, ""):
        return None
    try:
        x = float(value)
    except (TypeError, ValueError):
        x = math.nan
    if not low <= x <= high or whole and x != int(x):
        raise ClassroomError(f"{name}应在 {low} 到 {high} 之间")
    return int(x) if x == int(x) else x


def text(value, name, limit=30):
    value = " ".join(str(value or "").split())
    if len(value) > limit:
        raise ClassroomError(f"{name}最多 {limit} 个字")
    return value


def cells(line, least):
    """一行分成几格：从表格粘贴的按制表符分，再看逗号，格数不够就按空格分。"""
    for sign in ("\t", "[,，]"):
        found = [x.strip() for x in re.split(sign, line)]
        if len(found) >= least:
            return found
    return re.split(r"[\s,，]+", line.strip())


def paper_cells(line):
    """手写的一行里，题名和知识点（例如“区间 DP”）可以带空格：难度和通过率从后面认，知识点取认得出的最长一段。"""
    found = cells(line, 5)
    if "\t" in line or len(re.split("[,，]", line)) >= 5:
        return found
    tail = []
    while len(found) > 4 and len(tail) < 2 and re.fullmatch(r"[\d.]+%?", found[-1]):
        tail.insert(0, found.pop())
    body = found[2:]
    size = next((n for n in (3, 2) if len(body) > n and all(map(topic, split(" ".join(body[-n:]))))), 1)
    return [*found[:2], " ".join(body[:-size]), " ".join(body[-size:]), *tail] if len(body) > 1 and tail else found


def split(value):
    return [x for x in re.split(r"[、+/]", value) if x.strip()]


class Events:
    def __init__(self, root):
        self.path = Path(root) / "events.json"
        data = read(self.path, {})
        self.list = data.get("events", [])
        self.goals = data.get("goals", {})      # 班级编号 -> [赛事编号]；班级编号/学生编号 -> 学生自己的目标
        self.awards = data.get("awards", {})    # 班级编号/学生编号 -> {赛事编号: 奖项}
        self.last = data.get("last", 0)

    def save(self):
        from .connect import dump
        dump(self.path, {"last": self.last, "events": self.list, "goals": self.goals, "awards": self.awards})

    def get(self, eid):
        for e in self.list:
            if e["id"] == eid:
                return e
        raise ClassroomError("未找到该赛事")

    def put(self, fields, eid=None, copy=None):
        """新建或修改。copy 是照哪个赛事复制，往届资料一起带过来。"""
        old = self.get(eid) if eid else None
        source = old or (self.get(copy) if copy else {})
        e = {**EMPTY, **{k: [] for k in ROWS}, **{k: ([dict(r) for r in v] if k in ROWS else v) for k, v in source.items()}}
        if "name" in fields or not old:
            e["name"] = text(fields.get("name"), "名称")
            if not e["name"]:
                raise ClassroomError("请填写名称")
            if any(x is not old and x["name"] == e["name"] for x in self.list):
                raise ClassroomError(f"名称「{e['name']}」已存在")
        if "category" in fields:
            e["category"] = text(fields["category"], "分类", 12)
        if "scoring" in fields:
            if fields["scoring"] not in SCORING:
                raise ClassroomError("请选择计分方式")
            e["scoring"] = fields["scoring"]
        if "date" in fields:
            e["date"] = check_day(fields["date"]) if fields["date"] else ""
        for key, name, low, high, whole in (("problems", "题数", 1, 50, True), ("full", "每题满分", 1, 10000, True), ("hours", "时长", 0.5, 240, False)):
            if key in fields:
                e[key] = number(fields[key], name, low, high, whole)
        if old:
            old.update(e)
            return old
        self.last += 1
        e.update(id=f"e{self.last}", archived=False)
        self.list.append(e)
        return e

    def archive(self, eid, on=True):
        self.get(eid)["archived"] = bool(on)

    def remove(self, eid):
        e = self.get(eid)
        if any(eid in v for v in self.goals.values()):
            raise ClassroomError(f"仍有班级或学生以「{e['name']}」为目标，不能删除；可以改为归档")
        self.list.remove(e)

    # ── 往届资料 ──

    def paste(self, eid, kind, content):
        """一行一条。同一年同一题号（或同一知识点、同一条分数线）再录一次是更新。-> {"added", "updated", "bad": [(行, 原因)]}"""
        e, out = self.get(eid), {"added": 0, "updated": 0, "bad": []}
        shape, parse, key = {
            "papers": (paper_cells, self.paper, ("year", "label")),
            "outline": (lambda x: cells(x, 2) if "\t" in x else re.split(r"[\s,，]+(?=\S+$)", x.strip()), self.need, ("topic",)),
            "lines": (lambda x: cells(x, 4), self.line, ("year", "region", "award"))}.get(kind) or self.unknown()
        for raw in str(content or "").splitlines():
            if not raw.strip():
                continue
            try:
                row = parse(shape(raw))
            except ClassroomError as problem:
                out["bad"].append([raw.strip(), str(problem)])
                continue
            at = next((i for i, x in enumerate(e[kind]) if all(x[k] == row[k] for k in key)), None)
            if at is None:
                e[kind].append(row)
                out["added"] += 1
            else:
                e[kind][at] = row
                out["updated"] += 1
        return out

    @staticmethod
    def unknown():
        raise ClassroomError("未找到该类资料")

    @staticmethod
    def topics(value):
        names = split(value)
        found = [topic(x) for x in names]
        if None in found or not found:
            raise ClassroomError(f"无法识别的知识点：{names[found.index(None)] if found else '空'}")
        return list(dict.fromkeys(found))

    def paper(self, c):
        if len(c) < 5:
            raise ClassroomError("应包含年份或赛站、题号、题名、知识点、难度")
        rate = number(c[5].rstrip("%"), "通过率", 0, 100, False) if len(c) > 5 else None
        level = number(c[4], "难度", 1, 10)
        if not c[0] or not c[1] or level is None:
            raise ClassroomError("年份、题号和难度不能为空")
        return {"year": c[0], "label": c[1], "title": c[2], "topics": self.topics(c[3]), "difficulty": level, "passed": rate}

    def need(self, c):
        if len(c) < 2:
            raise ClassroomError("应包含知识点和难度")
        level = number(c[1], "难度", 1, 10)
        if level is None:
            raise ClassroomError("难度不能为空")
        found = self.topics(c[0])
        if len(found) > 1:
            raise ClassroomError("每行仅填写一个知识点")
        return {"topic": found[0], "difficulty": level}

    @staticmethod
    def line(c):
        if len(c) < 4 or not all(c[:4]):
            raise ClassroomError("应包含年份或赛站、地区、奖项、分数")
        return {"year": c[0], "region": c[1], "award": c[2], "value": number(c[3], "分数", 0, 100000, False)}

    def drop(self, eid, kind, index):
        rows = self.get(eid)[kind] if kind in ROWS else self.unknown()
        if not isinstance(index, int) or not 0 <= index < len(rows):
            raise ClassroomError("未找到该记录")
        rows.pop(index)

    # ── 目标 ──

    def choose(self, group, events, student=None):
        """选目标，第一个是主要目标。student 的目标为空时，跟着班级走。"""
        key = f"{group}/{student}" if student else group
        if not isinstance(events, list):
            raise ClassroomError("请选择赛事")
        events = list(dict.fromkeys(events))
        for eid in events:
            self.get(eid)
        if events:
            self.goals[key] = events
        else:
            self.goals.pop(key, None)

    def chosen(self, group, student=None):
        return self.goals.get(f"{group}/{student}") or self.goals.get(group, [])

    def own(self, group, student):
        return f"{group}/{student}" in self.goals

    def want(self, group, student, eid, award):
        if award not in {x["award"] for x in self.get(eid)["lines"]}:
            raise ClassroomError("该赛事无此奖项")
        self.awards.setdefault(f"{group}/{student}", {})[eid] = award

    def wanted(self, group, student, eid):
        """学生想拿的奖项；没有选时是分数线最高的。"""
        bars = levels(self.get(eid))
        mine = self.awards.get(f"{group}/{student}", {}).get(eid)
        return mine if mine in bars else next(iter(bars), None)

    def merge(self, keep, other):
        """两个编号是同一名学生：目标并给 keep，keep 自己选过的不动。"""
        found = False
        for table in (self.goals, self.awards):
            for key in [k for k in table if k.endswith(f"/{other}")]:
                table.setdefault(key[:-len(other)] + keep, table[key])
                del table[key]
                found = True
        return found


def examples(events, topic, low, high, limit=3):
    """往届题目里考这个知识点、难度合适的题，给教师选题时参考。"""
    found = [{"event": e["name"], "year": p["year"], "label": p["label"], "title": p["title"], "difficulty": p["difficulty"]}
             for e in events.list for p in e["papers"] if topic in p["topics"] and (low is None or low <= p["difficulty"] <= high)]
    return sorted(found, key=lambda x: x["difficulty"])[:limit]


def levels(event):
    """奖项 -> 各年平均的分数线，高的在前。"""
    bars = {}
    for x in event["lines"]:
        bars.setdefault(x["award"], []).append(x["value"])
    return dict(sorted(((k, fmean(v)) for k, v in bars.items()), key=lambda x: -x[1]))


def worth(event, value):
    """一道题得了几成；按过题数算的赛事，满分才算过。"""
    return float(value >= 1 - stats.EPS) if event["scoring"] == "solved" else value


def done(contests):
    """做过的题：(比赛, 题)，只算确认过知识点的。"""
    return [(c, p) for c in contests for p in c["problems"] if p["ok"]]


def result(event, found, who):
    got = [worth(event, v) for c, p in found for v in stats.rates(c, [p], who)]
    return fmean(got) if got else None


def compare(event, contests, who=None):
    """每个知识点够不够。who 为空是全体。

    state：ok 达到，gap 有差距，low 没练到这个难度，no 没练过。只用难度不低于赛事难度减 1 的题，没有填难度的题也算。
    """
    table, out = {}, []
    for p in event["papers"]:
        for t in p["topics"]:
            table.setdefault(t, []).append(p)
    need = {x["topic"]: x["difficulty"] for x in event["outline"]}
    every = done(contests)
    for name in [*table, *(t for t in need if t not in table)]:
        past = table.get(name, [])
        level = round(fmean(p["difficulty"] for p in past)) if past else need[name]
        mine = [(c, p) for c, p in every if name in p["topics"] and stats.rates(c, [p], who)]
        near = [(c, p) for c, p in mine if p["difficulty"] is None or p["difficulty"] >= level - 1]
        rate = result(event, near, who)
        steady = [d for d in {p["difficulty"] for _, p in mine if p["difficulty"]}
                  if result(event, [(c, p) for c, p in mine if p["difficulty"] == d], who) >= REACH - stats.EPS]
        state = ("low" if mine else "no") if rate is None else "ok" if rate >= REACH - stats.EPS else "gap"
        out.append({"topic": name, "level": level, "past": len(past), "rate": rate, "state": state, "steady": max(steady, default=0),
                    "outside": bool(need) and name not in need})
    return sorted(out, key=lambda x: (x["state"] == "ok", -x["past"], x["rate"] or 0))


def guess(event, paper, contests, who=None):
    """估计一道往届题能得几成：先看同知识点、难度相近的题，没有就只看难度相近的题，范围放宽。-> (几成, 误差, 依据)"""
    near = [(c, p) for c, p in done(contests) if p["difficulty"] and abs(p["difficulty"] - paper["difficulty"]) <= 1 and stats.rates(c, [p], who)]
    alike = [(c, p) for c, p in near if set(p["topics"]) & set(paper["topics"])]
    for found, spread, how in ((alike, .5, "同类题"), (near, .7, "只按难度")):
        if found:
            return result(event, found, who), min(.5, spread / math.sqrt(len(found) + 1)), how
    return .5, .5, "没有依据"


def estimate(event, contests, who=None):
    """每年估计得多少分、能到哪条线。数据不足时 missing 说明还缺什么，不给估计。"""
    full = 1 if event["scoring"] == "solved" else event["full"] or 100
    years = {}
    for p in event["papers"]:
        years.setdefault(p["year"], []).append(guess(event, p, contests, who))
    rows = []
    for year, found in years.items():
        middle, spread = sum(x[0] for x in found) * full, math.sqrt(sum(x[1] ** 2 for x in found)) * full
        rows.append({"year": year, "value": middle, "low": max(0, middle - spread), "high": min(len(found) * full, middle + spread), "max": len(found) * full})
    every = [x for found in years.values() for x in found]
    alike = sum(x[2] == "同类题" for x in every) / len(every) if every else 0
    count = sum(1 for c in contests if (who in c["scores"] if who else stats.everyone(c)))
    missing = [note for bad, note in (
        (len(years) < 2, "至少录入两年（场）往届题目"),
        (len({x["year"] for x in event["lines"]}) < 2, "至少录入两年（场）分数线"),
        (count < ENOUGH, f"至少参加 {ENOUGH} 场比赛"),
        (every and alike < .3, f"同类题的成绩不足，目前仅覆盖 {round(alike * 100)}% 的往届题目")) if bad]
    return {"missing": missing, "years": rows, "bars": levels(event), "alike": alike,
            "value": fmean(x["value"] for x in rows) if rows else None, "low": fmean(x["low"] for x in rows) if rows else None,
            "high": fmean(x["high"] for x in rows) if rows else None, "max": max((x["max"] for x in rows), default=0),
            "sure": "较高" if alike >= .7 and count >= 6 else "中等" if alike >= .5 else "较低"}


def weakness(contests, who=None, limit=5, everybody=None):
    """没有往届题目可比时，按弱点安排，得分率低的在前。everybody 见 stats.weak。"""
    return [{"topic": w["topic"], "from": None, "to": max((p["difficulty"] or 0 for p in w["problems"]), default=0) or None,
             "lost": None, "rate": w["rate"]} for w in stats.weak(contests, who, everybody)][:limit]


def training(event, contests, who=None, limit=5, everybody=None):
    """先补什么：按往届题估计每年丢多少分，丢得多的在前；没有往届题目时，按弱点。难度从现在稳的往上一级开始。"""
    if not event["papers"]:
        return weakness(contests, who, limit, everybody)
    full = 1 if event["scoring"] == "solved" else event["full"] or 100
    years, lost = len({p["year"] for p in event["papers"]}), {}
    for p in event["papers"]:
        part = (1 - guess(event, p, contests, who)[0]) * full / len(p["topics"]) / years
        for t in p["topics"]:
            lost[t] = lost.get(t, 0) + part
    out = [{"topic": x["topic"], "from": min(x["level"], max(1, x["steady"] + 1)), "to": x["level"], "lost": lost[x["topic"]], "rate": x["rate"]}
           for x in compare(event, contests, who) if x["state"] != "ok" and x["past"]]
    return sorted(out, key=lambda x: -x["lost"])[:limit]
