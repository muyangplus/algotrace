"""把 HOJ（Hcode Online Judge）的比赛数据整理成与 Hydro 相同的样子。

输入是一个 JSON，四项都是接口返回的原样记录（字段见 HOJ 源码，提交 57d8b52）：

    contest      GET  /api/get-contest-info?cid=<id>
    problems     GET  /api/get-contest-problem?cid=<id>
    submissions  GET  /api/contest-submissions?contestID=<id>&currentPage=<页>&limit=<条>（各页合并）
    rank         POST /api/get-contest-rank（各页合并）

只用到得分，不需要代码。编译错误在 HOJ 里没有得分，但按最近一次计分时会算 0 分；
比赛创建者和超级管理员的提交不进榜单，这里也不画。
"""
import time

from .hydro_export import ExportError, Submission, number
from .timeline import timestamp

#: HOJ 状态 -> 本项目沿用的 Hydro 状态；其余（排队、评测中等）都算没有结果
STATUS = {0: 1, -1: 2, 1: 3, 2: 4, 3: 6, -2: 7, 4: 8, -4: 9, 8: 101, -3: 102}
COMPILE_ERROR = 7


def colon(text):
    """'…+0000' -> '…+00:00'，旧版 Python 只认后一种。"""
    return text[:-2] + ":" + text[-2:] if text[-5] in "+-" else text


def moment(text):
    return timestamp(colon(text))


def read(data, now=None):
    """-> (提交, 比赛信息, 榜单各格, 说明)，正好交给 timeline.build。"""
    contest = data["contest"]
    if contest.get("type") == 0:
        rule = "acm"
    else:
        rule = {"Recent": "oi", "Highest": "ioi"}.get(contest.get("oiRankScoreType"))
    if rule is None:
        raise ExportError(f"不认识的 HOJ 计分方式 {contest.get('oiRankScoreType')}。")
    problems = {p["displayId"]: i + 1 for i, p in enumerate(data["problems"])}
    # ACM 榜单的格式不同，还没有接核对
    ranked = {r["uid"] for r in data["rank"]}
    cells = {(r["uid"], problems[d]): (None, score) for r in data["rank"] if rule != "acm"
             for d, score in (r.get("submissionInfo") or {}).items() if d in problems}
    subs, hidden, gone = [], set(), 0
    for s in data["submissions"]:
        if s["uid"] not in ranked:
            hidden.add(s["uid"])
            continue
        if s["displayId"] not in problems:
            gone += 1
            continue
        status, score = STATUS.get(s["status"], 0), s.get("score")
        if score is None and status == COMPILE_ERROR:
            score = 0
        subs.append(Submission(
            uid=s["uid"], pid=problems[s["displayId"]], rid=str(s["submitId"]), time=moment(s["submitTime"]),
            status=status, score=None if score is None else number(score),
            suffix=s.get("language") or "", entry=""))
    subs.sort(key=lambda s: (s.time, int(s.rid)))
    notes = []
    if gone:
        notes.append(f"{gone} 份提交的题目已不在比赛中，没有计入。")
    if hidden:
        notes.append(f"{len(hidden)} 个账号有提交但不在榜单上（比赛创建者或管理员），没有画出。")
    if moment(contest["endTime"]) > (time.time() if now is None else now):
        notes.append("比赛还没有结束，这里只是取数据那一刻的情况。")
    board = {
        "tdoc": {"title": contest.get("title"), "rule": rule, "pids": list(problems.values()),
                 "beginAt": colon(contest["startTime"]), "endAt": colon(contest["endTime"])},
        "pdict": {str(i): {"title": p["displayTitle"], "label": p["displayId"]}
                  for p, i in zip(data["problems"], problems.values())},
        "udict": {r["uid"]: {"displayName": r.get("realname") or r.get("username")} for r in data["rank"]},
    }
    return subs, board, cells, notes


def ended(contest, now=None):
    """比赛结束没有。以站点给出的状态为准，改自己电脑的时钟没有用；旧版站点没有状态时才比较时间。"""
    if contest.get("status") is not None:
        return contest["status"] == 1
    return moment(contest["endTime"]) <= (time.time() if now is None else now)


def overall(data, uid):
    """整张榜单 -> 人数、每道题的平均得分率、uid 的名次。结果里没有别人的账号、姓名和成绩。"""
    labels = [p["displayId"] for p in data["problems"]]

    def rate(value):
        if isinstance(value, dict):     # ACM 赛制
            return float(value.get("isAC") is True)
        return (value or 0) / 100
    rows = {r["uid"]: [rate((r.get("submissionInfo") or {}).get(x)) for x in labels] for r in data["rank"]}
    totals = {k: sum(v) for k, v in rows.items()}
    return {"count": len(rows), "rank": 1 + sum(v > totals[uid] + 1e-9 for v in totals.values()),
            "average": {x: sum(v[i] for v in rows.values()) / len(rows) for i, x in enumerate(labels)}}
