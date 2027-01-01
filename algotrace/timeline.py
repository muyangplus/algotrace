"""把提交还原成每人每题的得分变化，并与 Hydro 榜单核对。

各规则怎样取计入成绩的一份，与 Hydro 源码 model/contest.ts 各规则的 stat() 一致（提交 9a09451），
tests/golden.json 是用 Hydro 原函数算出的对照结果。
"""
import math
from collections import defaultdict
from datetime import datetime

from .hydro_export import STATUS, UNJUDGED, ExportError, number

RULES = {
    "oi": "OI：以最后一次提交为准",
    "ioi": "IOI：以最高分为准",
    "strictioi": "严格 IOI：各子任务取历史最高后相加",
    "acm": "XCPC：通过得满分，否则 0 分",
    "ledo": "乐多：以最高分为准，多次提交打折",
}
NO_ATTEMPT = {7, 31}     # 编译错误、格式错误不计提交次数（乐多）


def js_round(x):
    return math.floor(x + 0.5)


def counted(rule, subs):
    """按时间顺序的一组提交 -> 每次提交之后 (计入成绩的是第几份, 百分制得分)。"""
    out, best, best_score, tries = [], None, 0, 0
    for i, sub in enumerate(subs):
        score = sub.score or 0      # 未评测的在 Hydro 里按 0 分参与计算
        if rule == "oi":
            take = True
        elif rule == "acm":
            take = best is None or subs[best].status != 1
            score = 100 if sub.status == 1 else 0
        elif rule == "ledo":
            valid = sub.status not in NO_ATTEMPT
            tries += valid
            score = js_round(max(0.7, 0.95 ** (tries - 1)) * score) if valid else 0
            take = best is None or score > best_score
        else:                       # ioi；strictioi 导出的得分已经是累计值
            take = best is None or score > best_score
        if take:
            best, best_score = i, score
        out.append((best, best_score))
    return out


def timestamp(text):
    return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp())


def label(status):
    if status in UNJUDGED:
        return UNJUDGED[status]
    return STATUS.get(status, "未知")


def board_cells(board):
    """榜单 JSON -> {(uid, pid): (rid, 百分制得分)}。赛后补交时一格有两条，第一条是比赛中的。"""
    rows = board.get("rows") or []
    if not rows:
        return {}
    header, *body = rows
    who = next((i for i, n in enumerate(header) if n.get("type") == "user"), None)
    if who is None:
        return {}
    cells = {}
    for row in body:
        for col, node in zip(header, row):
            if col.get("type") != "problem":
                continue
            if node.get("type") == "records":
                node = node["raw"][0]
            if node.get("raw"):
                cells[int(row[who]["raw"]), int(col["raw"])] = (str(node["raw"]), node.get("score"))
    return cells


def build(subs, board, names=False, cells=None, notes=()):
    """提交 + 榜单 JSON（GET /contest/<id>/scoreboard，Accept: application/json）-> 图表用的数据。

    默认只写学生编号；names=True 才写入姓名。
    cells 是已经整理好的榜单（其他 OJ 用），提交编号可以是 None，此时只核对得分。
    """
    tdoc = board.get("tdoc") or {}
    rule = tdoc.get("rule")
    if rule not in RULES:
        raise ExportError(f"暂不支持比赛规则 {rule}。")
    pids = [int(p) for p in tdoc["pids"]]
    pdict, udict, weights = board.get("pdict") or {}, board.get("udict") or {}, tdoc.get("score") or {}
    begin, end = timestamp(tdoc["beginAt"]), timestamp(tdoc["endAt"])
    warnings = list(notes)
    if tdoc.get("duration"):
        warnings.append("该比赛为弹性时间比赛，每人开始时间不同。导出包中没有个人开始时间，横轴采用实际时刻。")
    if tdoc.get("lockAt") and not tdoc.get("unlocked"):
        warnings.append("榜单处于封榜状态，封榜后的提交与榜单不一致，请解榜后再核对。")
    if rule == "strictioi":
        warnings.append("严格 IOI 比赛导出的是截至该次提交的累计得分，不是单份代码的得分。")

    problems = [{
        "pid": pid, "label": (pdict.get(str(pid)) or {}).get("label") or (chr(65 + i) if i < 26 else str(i + 1)),
        "title": (pdict.get(str(pid)) or {}).get("title") or str(pid),
        "full": weights.get(str(pid)) or 100,
    } for i, pid in enumerate(pids)]
    full = {p["pid"]: p["full"] for p in problems}

    groups, dropped = defaultdict(list), 0
    for sub in subs:
        if sub.pid in full:
            groups[sub.uid, sub.pid].append(sub)
        else:
            dropped += 1
    if dropped:
        warnings.append(f"{dropped} 份提交的题目已不在比赛中，未计入。")
    unjudged = sum(not s.judged for g in groups.values() for s in g)
    if unjudged:
        warnings.append(f"{unjudged} 份提交无评测结果，在图中单独标出，不计为 0 分。")

    if cells is None:
        cells = board_cells(board)
    mismatches, students = [], defaultdict(dict)
    for (uid, pid), group in groups.items():
        trace = counted(rule, group)
        scale = full[pid] / 100
        students[uid][pid] = {
            "score": number(round(trace[-1][1] * scale, 4)),
            "counted": trace[-1][0],
            "submissions": [{
                "rid": s.rid, "time": s.time, "status": label(s.status), "lang": s.suffix,
                "score": number(round(s.score * scale, 4)) if s.judged else None,
                "total": number(round(t[1] * scale, 4)),
            } for s, t in zip(group, trace)],
        }
        cell = cells.get((uid, pid))
        if cells and (cell is None or cell[0] not in (None, group[trace[-1][0]].rid)):
            mismatches.append({"uid": uid, "pid": pid, "why": "计入成绩的提交与榜单不一致"})
        elif cell and rule != "acm" and (cell[1] or 0) != (group[trace[-1][0]].score or 0):
            mismatches.append({"uid": uid, "pid": pid, "why": "得分与榜单不一致"})
    mismatches += [{"uid": u, "pid": p, "why": "榜单有成绩，提交中没有"}
                   for u, p in cells if (u, p) not in groups]
    return {
        "title": tdoc.get("title") or "", "rule": rule, "ruleText": RULES[rule],
        "begin": begin, "end": end, "problems": problems,
        "students": [{
            "uid": uid,
            "name": ((udict.get(str(uid)) or {}).get("displayName")
                     or (udict.get(str(uid)) or {}).get("uname")) if names else None,
            "total": number(round(sum(p["score"] for p in by.values()), 4)),
            "problems": {str(pid): by[pid] for pid in pids if pid in by},
        } for uid, by in sorted(students.items())],
        "checked": len(cells), "mismatches": mismatches, "warnings": warnings,
    }
