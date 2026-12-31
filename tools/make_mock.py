"""生成一场模拟比赛：Hydro 格式的导出包和榜单 JSON。人名、代码、成绩全部虚构。

python tools/make_mock.py <输出文件夹>
"""
import json
import random
import sys
import zipfile
from pathlib import Path

BEGIN = 1796457600          # 2026-12-05 16:00 北京时间
MIN = 60
PIDS = [1001, 1002, 1003, 1004]
TITLES = ["排队买票", "树上染色", "区间询问", "最短航线"]
NAMES = ["学生甲", "学生乙", "学生丙", "学生丁", "学生戊", "学生己", "学生庚", "学生辛"]
# 每份提交：(开赛后分钟, 状态, 得分)；第一位手写，用来把各种情况都显示出来
FIRST = {
    1001: [(14, 7, 0), (16, 2, 60), (31, 1, 100)],
    1002: [(52, 2, 30), (71, 3, 50), (88, 2, 20), (103, 3, 70)],
    1003: [(128, 6, 10), (146, 2, 45), (177, 1, 100), (190, 2, 85)],
    1004: [(203, 2, 20), (224, 3, 40), (238, 0, 0)],
}


def others(rng):
    plan, t = {}, rng.randint(8, 25)
    for pid in PIDS:
        score, subs = 0, []
        for _ in range(rng.randint(1, 5)):
            t += rng.randint(5, 22)
            if t > 238:
                break
            score = max(0, min(100, score + rng.choice([-20, 10, 20, 30, 40, 60])))
            subs.append((t, 1 if score == 100 else rng.choice([2, 2, 3, 6]), score))
            if score == 100:
                break
        if subs:
            plan[pid] = subs
    return plan


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rng, seq, udict = random.Random(7), 0, {}
    header = [{"type": "rank", "value": "#"}, {"type": "user", "value": "User"}, {"type": "total_score", "value": "Total"}]
    header += [{"type": "problem", "value": chr(65 + i), "raw": p} for i, p in enumerate(PIDS)]
    rows = []
    with zipfile.ZipFile(out / "export.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for k, name in enumerate(NAMES):
            uid = 101 + k
            udict[str(uid)] = {"_id": uid, "uname": f"student{k + 1}", "displayName": name}
            row = [{"type": "rank", "value": "0"}, {"type": "user", "value": name, "raw": uid}, {"type": "total_score", "value": "0"}]
            plan = FIRST if k == 0 else others(rng)
            for pid in PIDS:
                best = None
                for minute, status, score in plan.get(pid, []):
                    seq += 1
                    rid = f"{BEGIN + minute * MIN + rng.randint(0, 59):08x}{'a1b2c3d4e5'}{seq:06x}"
                    z.writestr(f"U{uid}_P{pid}_R{rid}_S{status}@{score}.cc.cc17o2", "// 模拟代码\nint main() {}\n")
                    if best is None or score > best[1]:
                        best = (rid, score)
                row.append({"type": "record", "raw": best and best[0], "score": best and best[1]})
            rows.append(row)
    board = {
        "tdoc": {"title": "模拟赛（虚构数据）", "rule": "ioi", "pids": PIDS,
                 "beginAt": "2026-12-05T08:00:00.000Z", "endAt": "2026-12-05T12:00:00.000Z"},
        "pdict": {str(p): {"title": t} for p, t in zip(PIDS, TITLES)}, "udict": udict, "rows": [header, *rows],
    }
    (out / "scoreboard.json").write_text(json.dumps(board, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
