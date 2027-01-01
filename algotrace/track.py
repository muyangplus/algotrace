"""python -m algotrace track [data]：把多场比赛连起来，看成绩变化和弱点。"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import claude_api, claude_cli, classroom, personal, stats
from .classroom import CLAUDE, ClassroomError, Topics
from .claude_cli import ClaudeError
from .plans import merge_students
from .roster import Roster

TREND = {1: "，在进步", -1: "，在退步", 0: ""}


def percent(x):
    return f"{round(x * 100)}%"


def points(x):
    return f"{round(x * 100):+d} 个百分点"


def pending(contests):
    return [(c, p) for c in contests for p in c["problems"] if not p["ok"] and not c["locked"]]


def guess(root, contests, ask, model, say=print):
    """让 Claude 给没有知识点的题作判断，存成待确认。只发题面。"""
    topics = Topics(root)
    for c, p in pending(contests):
        path = root / c["id"] / "problems" / f"{classroom.safe(p['label'])}.md"
        if p["topics"]:
            continue
        if not path.exists():
            say(f"{c['title']} {p['label']}：没有题面，请自己填写")
            continue
        found, level = classroom.guess(path.read_text("utf-8"), ask, model)
        if not found:
            say(f"{c['title']} {p['label']}：没有判断出来，请自己填写")
            continue
        topics.set(path.parent.parent, p["label"], found, level, CLAUDE, False)
        topics.save()
        say(f"{c['title']} {p['label']} {p['title']}：{'、'.join(found)}，难度 {level or '未定'}（待确认）")


def report(data, who=None, name=lambda x: x, group=None):
    contests, lines = data["contests"], []
    if group:
        lines.append(f"「{group}」，全体只算比赛当天的成员")
    if who:
        t = stats.track(contests, who)
        lines.append(f"{name(who)}：{len(t['contests'])} 场比赛" + (
            "，不到 4 场，还看不出变化" if t["change"] is None else f"，相对全体的变化 {points(t['change'])}{TREND[t['trend']]}"))
        lines += [f"  {r['title']}：得分率 {percent(r['rate'])}，全体 {percent(r['average'])}，第 {r['rank']} / {r['count']} 名"
                  for r in t["contests"]]
    else:
        lines.append(f"{len(contests)} 场比赛，{len(data['people'])} 名学生")
        known = stats.boards(contests)
        rows = [(x, stats.track(contests, x, known)) for x in data["people"]]
        rows.sort(key=lambda r: (r[1]["change"] is None, r[1]["change"] or 0))
        lines += [f"  {name(x)}：{len(t['contests'])} 场，" + ("场次不够" if t["change"] is None else points(t["change"]) + TREND[t["trend"]])
                  for x, t in rows]
    found = stats.weak(contests, who)
    lines.append("弱点：" + ("" if found else "没有得分率低于 40% 且考过 2 道以上的知识点"))
    for w in found:
        side = ("，全体也弱" if w["shared"] else "，主要是自己弱") if who else ""
        lines.append(f"  {w['topic']} {percent(w['rate'])}，考过 {len(w['problems'])} 道{'' if w['sure'] else '，题少，仅供参考'}{side}")
        if w["causes"]:
            lines.append("    错误原因：" + "，".join(f"{k} {n} 份" for k, n in w["causes"].items()))
    left = pending(contests)
    if left:
        lines.append(f"注意：{len(left)} 道题的知识点没有确认，没有计入弱点：" + "；".join(
            f"{c['title']} {p['label']}（{'、'.join(p['topics']) or '空'}）" for c, p in left))
    alone = [c["title"] for c in contests if not c["matched"]]
    if alone and len(contests) > 1:
        lines.append(f"注意：{'、'.join(alone)} 没有账号对照，里面的学生不能和别的比赛对应。")
    return "\n".join(lines)


def main(argv):
    ap = argparse.ArgumentParser(prog="algotrace track", description="把多场比赛连起来，看成绩变化和弱点")
    ap.add_argument("root", nargs="?", default="data", help="connect 存放比赛的文件夹，默认 data")
    ap.add_argument("--student", metavar="编号", help="只看一名学生，例如 S3")
    ap.add_argument("--group", metavar="名称", help="只看一个班级或分组，用 group 命令管理")
    ap.add_argument("--contest", action="append", metavar="文件夹名", help="只计入这场比赛，可以写几次")
    ap.add_argument("--names", action="store_true", help="显示姓名（默认只显示编号）")
    ap.add_argument("--guess", action="store_true", help="让 Claude 读题面，判断还没有知识点的题")
    ap.add_argument("--confirm", action="store_true", help="确认全部待确认的知识点")
    ap.add_argument("--set", nargs="+", metavar=("比赛/题号", "知识点"), help="填写一道题的知识点，例如 --set oj.example.com-1001/A 最短路")
    ap.add_argument("--difficulty", type=int, help="和 --set 一起用，难度 1 到 10")
    ap.add_argument("--same", nargs=2, metavar=("编号", "编号"), help="这两个编号是同一名学生，合并成前一个")
    ap.add_argument("--engine", choices=("cli", "api"), default="cli", help="--guess 怎样调用 Claude，与 review 相同")
    ap.add_argument("--model", default="opus")
    args = ap.parse_args(argv)
    root = Path(args.root)
    try:
        data = classroom.load(root, args.contest)
        if not data["contests"]:
            sys.exit(f"[错误] {root} 里没有比赛，请先用 connect 取得。")
        topics, changed, mine = Topics(root), False, personal.who(root)
        if args.same:
            people = classroom.register(root)
            people.merge(*args.same, classroom.load(root)["contests"])
            people.save()
            for x in merge_students(root, *args.same):
                x.save()
            changed = True
        if args.set:
            name, _, label = args.set[0].rpartition("/")
            c = next((c for c in data["contests"] if c["id"] == name), None)
            if not c or not args.set[1:] or label not in [p["label"] for p in c["problems"]]:
                raise ClassroomError("请写成 --set 比赛文件夹名/题号 知识点")
            topics.set(root / name, label, args.set[1:], args.difficulty)
            topics.save()
            changed = True
        if args.guess:
            guess(root, data["contests"], claude_cli.ask if args.engine == "cli" else claude_api.asker(""), args.model)
            changed = True
        if args.confirm:
            topics = Topics(root)
            for c, p in pending(classroom.load(root, args.contest)["contests"]):
                if p["topics"]:
                    topics.confirm(root / c["id"], p["label"])
            topics.save()
            changed = True
        if changed:
            data = classroom.load(root, args.contest)
        if mine:
            args.student = mine
            data["contests"] = [c for c in data["contests"] if not c["locked"]]
        if args.student and args.student not in data["people"]:
            raise ClassroomError(f"这些比赛里没有学生 {args.student}")
        if args.group:
            roster = Roster(root)
            now = roster.at(args.group, date.today().isoformat())
            data = {"contests": roster.limit(data["contests"], args.group), "people": [x for x in data["people"] if x in now]}
        people = classroom.register(root)
        real = classroom.names(root, people) if args.names else {}
        print(report(data, args.student, lambda x: f"{x} {real[x]}" if x in real else x, args.group))
        for a, b, why in classroom.same_person(root, people):
            print(f"提示：{a} 和 {b} 在不同站点上{why}。是同一个人就运行 track --same {a} {b}")
    except (ClassroomError, ClaudeError) as e:
        sys.exit(f"[错误] {e}")
