"""跨比赛的计算：一名学生的变化、知识点的得分率和弱点。输入是 classroom.load 的结果，不读文件。

得分率、弱点和变化的算法沿用算砚 AlgoHone 的多场分析（src/api/multi.ts，提交 e37994a），另外：
没有提交的题算 0 分；名次也同方向变化，才说进步或退步。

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
    return [x for x in contest["scores"] if x in contest.get("members", contest["scores"])]


def rates(contest, problems=None, who=None):
    """一场比赛里，选中的题和学生的全部得分率。"""
    labels = [p["label"] for p in (contest["problems"] if problems is None else problems)]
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
    mine = rate(contest, who)
    return 1 + sum(rate(contest, x) > mine + EPS for x in everyone(contest))


def track(contests, who):
    """一名学生在每场比赛里的情况，以及变化。没参加的比赛不列出。"""
    rows = [{"id": c["id"], "title": c["title"], "begin": c["begin"], "rate": rate(c, who), "average": rate(c),
             "gap": rate(c, who) - rate(c), "rank": rank(c, who), "count": len({who, *everyone(c)})}
            for c in map(peers, contests) if who in c["scores"]]
    change, trend = None, 0
    if len(rows) >= ENDS * 2:
        first, last = rows[:ENDS], rows[-ENDS:]
        change = fmean(r["gap"] for r in last) - fmean(r["gap"] for r in first)
        # 常常满分的学生，题变难时与平均的差会自己变大，所以还要看名次。人数会变，用名次占比
        place = fmean(r["rank"] / r["count"] for r in first) - fmean(r["rank"] / r["count"] for r in last)
        if change >= CHANGE - EPS and place > EPS:
            trend = 1
        elif change <= -CHANGE + EPS and place < -EPS:
            trend = -1
    return {"contests": rows, "change": change, "trend": trend}


def by_topic(contests, who=None):
    """每个知识点的得分率，低的在前。一道题有几个知识点，就各算一次；没确认的题不计入。"""
    names = dict.fromkeys(t for c in contests for p in c["problems"] if p["ok"] for t in p["topics"])
    out = []
    for name in names:
        cells, problems, got = [], [], []
        for c in contests:
            found = [p for p in c["problems"] if p["ok"] and name in p["topics"] and rates(c, [p], who)]
            here = rates(c, found, who)
            cells.append(fmean(here) if here else None)
            got += here
            problems += [{"contest": c["id"], "label": p["label"], "title": p["title"], "difficulty": p["difficulty"],
                          "rate": fmean(rates(c, [p], who)), "average": fmean(rates(peers(c), [p]) or rates(unlimited(c), [p]))} for p in found]
        if got:
            value = fmean(got)
            out.append({"topic": name, "rate": value, "cells": cells, "problems": problems,
                        "weak": value < WEAK - EPS and len(problems) >= MIN_PROBLEMS, "sure": len(problems) >= SURE_PROBLEMS})
    return sorted(out, key=lambda x: x["rate"])


def weak(contests, who=None):
    """弱点和依据：丢的分去了哪里、讲评得到的错误原因。who 有值时，还说明是自己弱还是全体都弱。"""
    whole = {x["topic"]: x["rate"] for x in by_topic(contests)}
    if who is not None:
        # 班里没有考过这个知识点时，和所有参加的人比
        whole = {**{x["topic"]: x["rate"] for x in by_topic([unlimited(c) for c in contests])}, **whole}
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
        out.append({**entry, "everyone": whole[entry["topic"]],
                    "shared": whole[entry["topic"]] < WEAK + 0.1 - EPS,
                    "lost": {k: v / total for k, v in lost.items()}, "reviewed": done,
                    "causes": dict(sorted(causes.items(), key=lambda x: -x[1]))})
    return out
