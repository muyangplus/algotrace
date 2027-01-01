"""跨比赛的计算：一名学生的变化、知识点的得分率和弱点。输入是 classroom.load 的结果，不读文件。

得分率、弱点和变化的算法沿用算砚 AlgoHone 的多场分析（src/api/multi.ts，提交 e37994a），另外：
没有提交的题算 0 分；名次也同方向变化，才说进步或退步。

个人使用时只有自己的成绩，比赛里带有 overall：人数、每道题的平均得分率和自己的名次，全体的数字从它来。

看一个班或组时，先用 Roster.limit 给每场比赛标上当天的成员 members：全体的数字只算他们，
学生自己的数字仍是全部历史。没有标的，全体就是参加比赛的所有人。
"""
from statistics import fmean

WEAK = 0.4          # 得分率低于这个数是弱点
MIN_PROBLEMS = 2    # 至少考过几道题才下结论
SURE_PROBLEMS = 3   # 少于几道题时提醒“题少”
ENDS = 2            # 变化比较最初和最近的几场
CHANGE = 0.1        # 与全体平均的差至少变化这么多，才算进步或退步
EPS = 1e-9


def everyone(contest):
    """算全体的数字时计入的学生。"""
    members = contest.get("members")
    return list(contest["scores"]) if members is None else [x for x in contest["scores"] if x in members]


def rates(contest, problems=None, who=None):
    """一场比赛里，选中的题和学生的全部得分率。"""
    labels = [p["label"] for p in (contest["problems"] if problems is None else problems)]
    if who is None and "overall" in contest:
        return [contest["overall"]["average"][x] for x in labels if x in contest["overall"]["average"]]
    people = everyone(contest) if who is None else [who] if who in contest["scores"] else []
    rows = [contest["scores"][x] for x in people]
    return [row[label] or 0 for row in rows for label in labels if label in row]


def rate(contest, who=None):
    got = rates(contest, who=who)
    return fmean(got) if got else None


def unlimited(contest):
    """不管班级，所有参加的人。"""
    return {k: v for k, v in contest.items() if k != "members"}


def mean(values):
    return fmean(values) if values else None


def total(contests, who=None):
    """几场比赛合起来的得分率，每道题一样重。"""
    return mean([v for c in contests for v in rates(c, who=who)])


def peers(contest):
    """学生和谁比：当天的成员；那天班里没有人参加，就和所有参加的人比。"""
    return contest if everyone(contest) else unlimited(contest)


def rank(contest, who):
    return standing(contest, table(contest), who)[0]


def standing(contest, rates, who):
    """-> (名次, 人数)。rates 是 table 的结果。"""
    if "overall" in contest:
        return contest["overall"]["rank"], contest["overall"]["count"]
    return place(rates, rate(contest, who)), len({who, *rates})


def table(contest):
    """每名学生的得分率，用来排名次。"""
    return {x: rate(contest, x) for x in everyone(contest)}


def place(rates, mine):
    return 1 + sum(r > mine + EPS for r in rates.values())


def boards(contests):
    """每场比赛：(比赛, 全体平均, 每人得分率)。看很多名学生时先算一次，交给 track。"""
    return [(c, rate(c), table(c)) for c in map(peers, contests)]


def track(contests, who, known=None):
    """一名学生在每场比赛里的情况，以及变化。没参加的比赛不列出。known 是 boards 的结果。"""
    rows = []
    for c, average, rates in boards(c for c in contests if who in c["scores"]) if known is None else known:
        if who in c["scores"]:
            mine, (at, count) = rate(c, who), standing(c, rates, who)
            rows.append({"id": c["id"], "title": c["title"], "begin": c["begin"], "rate": mine, "average": average,
                         "gap": mine - average, "rank": at, "count": count})
    change, trend = None, 0
    if len(rows) >= ENDS * 2:
        first, last = rows[:ENDS], rows[-ENDS:]
        change = fmean(r["gap"] for r in last) - fmean(r["gap"] for r in first)
        # 常常满分的学生，题变难时与平均的差会自己变大，所以还要看名次。人数会变，用名次占比
        up = fmean(r["rank"] / r["count"] for r in first) - fmean(r["rank"] / r["count"] for r in last)
        if change >= CHANGE - EPS and up > EPS:
            trend = 1
        elif change <= -CHANGE + EPS and up < -EPS:
            trend = -1
    return {"contests": rows, "change": change, "trend": trend}


def by_topic(contests, who=None):
    """每个知识点的得分率，低的在前。一道题有几个知识点，就各算一次；没确认的题不计入。"""
    table = {}      # 知识点 -> (每场的得分率, 题目, 全部得分率)
    for i, c in enumerate(contests):
        here = {}
        for p in c["problems"]:
            got = rates(c, [p], who) if p["ok"] else []
            for t in dict.fromkeys(p["topics"]) if p["ok"] else ():
                table.setdefault(t, ([None] * len(contests), [], []))
            if not got:
                continue
            mine = fmean(got)
            shown = {"contest": c["id"], "label": p["label"], "title": p["title"], "difficulty": p["difficulty"], "rate": mine,
                     "average": mine if who is None else fmean(rates(peers(c), [p]) or rates(unlimited(c), [p]))}
            for t in dict.fromkeys(p["topics"]):
                table[t][1].append(dict(shown))
                here.setdefault(t, []).extend(got)
        for t, got in here.items():
            table[t][0][i] = fmean(got)
            table[t][2].extend(got)
    out = []
    for name, (cells, problems, got) in table.items():
        if got:
            value = fmean(got)
            out.append({"topic": name, "rate": value, "cells": cells, "problems": problems,
                        "weak": value < WEAK - EPS and len(problems) >= MIN_PROBLEMS, "sure": len(problems) >= SURE_PROBLEMS})
    return sorted(out, key=lambda x: x["rate"])


def whole(contests):
    """全体在每个知识点上的得分率。班里没有考过的，按所有参加的人算。看很多名学生时先算一次，交给 weak。"""
    groups = [contests] if all("members" not in c for c in contests) else [[unlimited(c) for c in contests], contests]
    return {x["topic"]: x["rate"] for group in groups for x in by_topic(group)}


def weak(contests, who=None, everybody=None):
    """弱点和依据：丢的分去了哪里、讲评得到的错误原因。who 有值时，还说明是自己弱还是全体都弱。everybody 是 whole 的结果。"""
    everybody = everybody or whole(contests)
    index, out = {c["id"]: c for c in contests}, []
    for entry in by_topic(contests, who):
        if not entry["weak"]:
            continue
        lost, causes, done = {"没有提交": 0.0, "0 分": 0.0, "部分分": 0.0}, {}, 0
        for p in entry["problems"]:
            c = index[p["contest"]]
            for x in everyone(c) if who is None else [who]:
                if p["label"] not in c["scores"][x]:
                    continue
                v = c["scores"][x][p["label"]]
                lost["没有提交" if v is None else "0 分" if v <= EPS else "部分分"] += 1 - (v or 0)
                note = c["reviews"].get((x, p["label"]))
                if note:
                    done += 1
                    if note["cause"]:
                        causes[note["cause"]] = causes.get(note["cause"], 0) + 1
        total = sum(lost.values())
        out.append({**entry, "everyone": everybody[entry["topic"]],
                    "shared": everybody[entry["topic"]] < WEAK + 0.1 - EPS,
                    "lost": {k: v / total for k, v in lost.items()}, "reviewed": done,
                    "causes": dict(sorted(causes.items(), key=lambda x: -x[1]))})
    return out
