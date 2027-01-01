"""学生与班级：班级和分组，以及谁在什么时候在里面。

data/roster.json   班级、分组和成员记录，只有学生编号，没有姓名

一名学生可以同时在几个班或组里。每条成员记录有加入日期和离开日期，离开当天已经不算在内。
加入、升组、转班、退出都是“调整班级”：离开一个、加入另一个，或只做一样，不改以前的记录，所以按当天的成员算出来的班级统计不会变。
别的模块只用这里的函数查询，不直接读 roster.json。
"""
import argparse
import sys
from datetime import date, datetime
from pathlib import Path

from .classroom import ClassroomError, names, read, register

KINDS = {"teach": "授课", "prep": "备赛", "day": "日常"}


def day_of(seconds):
    """时间戳换成本机时区的日期。"""
    return datetime.fromtimestamp(seconds).date().isoformat()


def check_day(text):
    try:
        return date.fromisoformat(text).isoformat()
    except (TypeError, ValueError):
        raise ClassroomError("日期请写成 2027-01-03 这样") from None


def order(students):
    return sorted(students, key=lambda x: int(x[1:]))


def show(students):
    return "、".join(students)


class Roster:
    def __init__(self, root):
        self.path = Path(root) / "roster.json"
        data = read(self.path, {})
        self.groups = data.get("groups", [])
        self.members = data.get("members", [])      # {"student", "group", "from", "to"}，to 为空表示还在
        self.changes = data.get("changes", [])      # 成员变动，用来撤销
        self.last = data.get("last", 0)             # 用过的最大编号，删掉的编号不再使用

    def save(self):
        from .connect import dump
        dump(self.path, {"last": self.last, "groups": self.groups, "members": self.members, "changes": self.changes})

    def new_id(self, letter):
        self.last += 1
        return f"{letter}{self.last}"

    # ── 班级和分组 ──

    def group(self, key):
        """按编号或名称找。"""
        for g in self.groups:
            if key in (g["id"], g["name"]):
                return g
        raise ClassroomError(f"没有班级或分组「{key}」")

    def check_name(self, name, but=None):
        name = " ".join(str(name or "").split())
        if not name or len(name) > 30:
            raise ClassroomError("名称要有 1 到 30 个字")
        if any(g is not but and name in (g["name"], g["id"]) for g in self.groups):
            raise ClassroomError(f"已经有「{name}」了")
        return name

    def add_group(self, name, kind):
        if kind not in KINDS:
            raise ClassroomError("类型只能是 " + "、".join(KINDS))
        g = {"id": "", "name": self.check_name(name), "kind": kind}
        g["id"] = self.new_id("g")
        self.groups.append(g)
        return g

    def rename_group(self, key, name):
        g = self.group(key)
        g["name"] = self.check_name(name, g)
        return g

    def remove_group(self, key):
        """只能删从来没有过成员的；有过成员的要留着，以前的统计还要用。"""
        g = self.group(key)
        if any(m["group"] == g["id"] for m in self.members):
            raise ClassroomError(f"「{g['name']}」有过成员，不能删除")
        self.groups.remove(g)

    # ── 查询 ──

    def at(self, key, day):
        """那一天在这个班或组里的学生。"""
        gid = self.group(key)["id"]
        return order({m["student"] for m in self.members if m["group"] == gid and m["from"] <= day and (not m["to"] or day < m["to"])})

    def groups_of(self, student, day):
        return [g for g in self.groups if student in self.at(g["id"], day)]

    def history(self, student=None, key=None):
        """成员记录，最近加入的在前。"""
        gid = self.group(key)["id"] if key else None
        found = [m for m in self.members if student in (None, m["student"]) and gid in (None, m["group"])]
        return sorted(found, key=lambda m: m["from"], reverse=True)

    def limit(self, contests, key):
        """给 stats 用：每场比赛标上当天在这个班或组里的学生，全体的数字就只算他们。"""
        return [{**c, "members": set(self.at(key, day_of(c["begin"])))} for c in contests]

    # ── 成员变动 ──

    def plan(self, students, day, to=None, leave=None):
        """列出会怎样改，不改动。to 是去哪里，leave 是离开哪里，可以只写一个。

        -> {"go": [要改的], "stay": [早就在 to 里、只用离开 leave 的], "skip": [已经在 to 里、不用改的], "errors": [说明]}
        """
        day, students = check_day(day), order(set(students))
        target, source = self.group(to) if to else None, self.group(leave) if leave else None
        if not students:
            raise ClassroomError("没有选学生")
        if not target and not source:
            raise ClassroomError("请选择去哪里，或者离开哪里")
        if target is source:
            raise ClassroomError("去的和离开的是同一个")
        go, stay, skip, errors = [], [], [], []
        for s in students:
            mine = [m for m in self.members if m["student"] == s]
            now = next((m for m in mine if source and m["group"] == source["id"] and not m["to"]), None)
            there = [m for m in mine if target and m["group"] == target["id"]]
            inside = any(not m["to"] for m in there)
            if source and not now:
                errors.append(f"{s} 不在「{source['name']}」里，或者已经定好离开的日期")
            elif source and day <= now["from"]:
                errors.append(f"{s} {now['from']} 才加入「{source['name']}」，日期要更晚")
            elif target and not inside and any(m["to"] > day for m in there):
                errors.append(f"{s} 那天还在「{target['name']}」里，日期要更晚")
            elif inside and any(not m["to"] and m["from"] > day for m in there):
                errors.append(f"{s} 已经定好以后加入「{target['name']}」，请先撤销那一次")
            elif inside and not source:
                skip.append(s)
            else:
                (stay if inside else go).append(s)
        return {"day": day, "to": target and target["id"], "leave": source and source["id"], "go": go, "stay": stay, "skip": skip, "errors": errors}

    def describe(self, plan):
        to, leave = plan["to"] and self.group(plan["to"])["name"], plan["leave"] and self.group(plan["leave"])["name"]
        lines = list(plan["errors"])
        if plan["go"]:
            lines.append(f"{show(plan['go'])} 从 {plan['day']} 起" + "，".join(
                x for x in (to and f"加入「{to}」", leave and f"离开「{leave}」") if x))
        if plan["stay"]:
            lines.append(f"{show(plan['stay'])} 从 {plan['day']} 起离开「{leave}」，继续留在「{to}」")
        if plan["skip"]:
            lines.append(f"{show(plan['skip'])} 已经在「{to}」里，不用改")
        return lines

    def move(self, students, day, to=None, leave=None):
        """照 plan 改。有一个人不行就都不改。-> 这次变动"""
        plan = self.plan(students, day, to, leave)
        if plan["errors"]:
            raise ClassroomError("；".join(plan["errors"]))
        moving = plan["go"] + plan["stay"]
        if not moving:
            raise ClassroomError("没有要改的")
        added, ended = [], []
        for s in moving:
            for m in self.members:
                if plan["leave"] and m["student"] == s and m["group"] == plan["leave"] and not m["to"]:
                    m["to"] = plan["day"]
                    ended.append(m["id"])
            if plan["to"] and s in plan["go"]:
                self.members.append({"id": self.new_id("m"), "student": s, "group": plan["to"], "from": plan["day"], "to": None})
                added.append(self.members[-1]["id"])
        change = {"id": self.new_id("c"), "text": "；".join(self.describe({**plan, "skip": []})), "added": added, "ended": ended}
        self.changes.append(change)
        return change

    def undo(self, change=None):
        """撤销最近一次变动。change 是界面上看到的那一次，中间有过别的改动就不撤销。"""
        if not self.changes:
            raise ClassroomError("没有可以撤销的变动")
        last = self.changes[-1]
        if change not in (None, last["id"]):
            raise ClassroomError("后面又有新的变动，要先撤销新的")
        self.members = [m for m in self.members if m["id"] not in last["added"]]
        for m in self.members:
            if m["id"] in last["ended"]:
                m["to"] = None
        self.changes.pop()
        return last

    def merge(self, keep, other):
        """两个编号是同一名学生：other 的记录并给 keep，同一个班里重叠的合成一段。以前的变动不能再撤销。"""
        if not any(m["student"] == other for m in self.members):
            return False
        for m in self.members:
            if m["student"] == other:
                m["student"] = keep
        out = []
        for m in sorted(self.members, key=lambda m: m["from"]):
            same = next((x for x in out if x["student"] == m["student"] == keep and x["group"] == m["group"]
                         and (not x["to"] or m["from"] <= x["to"])), None)
            if same:
                same["to"] = max(same["to"], m["to"]) if same["to"] and m["to"] else None
            else:
                out.append(m)
        self.members, self.changes = out, []
        return True


def report(roster, day, name=lambda x: x):
    if not roster.groups:
        return "还没有班级或分组。用 group new 新建一个。"
    lines = []
    for g in roster.groups:
        now = roster.at(g["id"], day)
        lines.append(f"{g['name']}（{KINDS[g['kind']]}）：{len(now)} 人")
        if now:
            lines.append("  " + "、".join(map(name, now)))
        for m in roster.history(key=g["id"]):
            for when, what in ((m["from"], "加入"), (m["to"], "离开")):
                if when and when > day:
                    lines.append(f"  {name(m['student'])} {when} {what}")
    return "\n".join(lines)


def main(argv):
    from .algohone_service import confirmed
    ap = argparse.ArgumentParser(prog="algotrace group", description="管理班级和分组，调整学生在哪个班里")
    ap.add_argument("--root", default="data", help="connect 存放比赛的文件夹，默认 data")
    sub = ap.add_subparsers(dest="do")
    p = sub.add_parser("list", help="列出班级、分组和里面的学生")
    p.add_argument("--names", action="store_true", help="显示姓名（默认只显示编号）")
    p.add_argument("--day", metavar="日期", help="看那一天的成员，默认今天")
    p = sub.add_parser("new", help="新建班级或分组")
    p.add_argument("name", metavar="名称")
    p.add_argument("--kind", choices=KINDS, required=True, help="teach 授课，prep 备赛，day 日常")
    p = sub.add_parser("rename", help="改名称")
    p.add_argument("name", metavar="名称")
    p.add_argument("new", metavar="新名称")
    p = sub.add_parser("remove", help="删除从来没有过成员的班级或分组")
    p.add_argument("name", metavar="名称")
    p = sub.add_parser("move", help="调整班级：加入、升组、转班或退出，先列出改动，确认后才改")
    p.add_argument("students", nargs="+", metavar="编号")
    p.add_argument("--to", metavar="名称", help="加入哪里")
    p.add_argument("--leave", metavar="名称", help="离开哪里。不写就同时留在原来的班里")
    p.add_argument("--day", metavar="日期", help="从哪天起，默认今天")
    sub.add_parser("undo", help="撤销最近一次成员变动")
    args = ap.parse_args(argv)
    root, today = Path(args.root), date.today().isoformat()
    try:
        roster = Roster(root)
        if args.do in (None, "list"):
            real = names(root, register(root)) if getattr(args, "names", False) else {}
            return print(report(roster, check_day(getattr(args, "day", None) or today), lambda x: f"{x} {real[x]}" if x in real else x))
        if args.do == "new":
            g = roster.add_group(args.name, args.kind)
            print(f"新建了「{g['name']}」")
        elif args.do == "rename":
            print(f"改名为「{roster.rename_group(args.name, args.new)['name']}」")
        elif args.do == "remove":
            roster.remove_group(args.name)
            print("已删除")
        elif args.do == "move":
            people = register(root)
            for s in args.students:
                people.find(s)
            plan = roster.plan(args.students, args.day or today, args.to, args.leave)
            print("\n".join(roster.describe(plan)))
            if plan["errors"]:
                raise ClassroomError("没有改动")
            if not plan["go"] + plan["stay"]:
                return
            if not confirmed("以前的成绩和统计不变。"):
                return print("没有改动")
            roster.move(args.students, plan["day"], args.to, args.leave)
            print("改好了。改错了可以运行 group undo 撤销")
        else:
            if not roster.changes:
                raise ClassroomError("没有可以撤销的变动")
            print("撤销：" + roster.changes[-1]["text"])
            if not confirmed(""):
                return print("没有改动")
            roster.undo()
            print("已撤销")
        roster.save()
    except ClassroomError as e:
        sys.exit(f"[错误] {e}")
