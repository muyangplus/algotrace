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
        raise ClassroomError(f"未找到班级或分组「{key}」")

    def check_name(self, name, but=None):
        name = " ".join(str(name or "").split())
        if not name or len(name) > 30:
            raise ClassroomError("名称应为 1 到 30 个字")
        if any(g is not but and name in (g["name"], g["id"]) for g in self.groups):
            raise ClassroomError(f"名称「{name}」已存在")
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
            raise ClassroomError(f"「{g['name']}」有成员记录，不能删除")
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
            raise ClassroomError("请选择学生")
        if not target and not source:
            raise ClassroomError("请选择要加入或离开的班级、分组")
        if target is source:
            raise ClassroomError("加入和离开的不能是同一个班级或分组")
        go, stay, skip, errors = [], [], [], []
        for s in students:
            mine = [m for m in self.members if m["student"] == s]
            now = next((m for m in mine if source and m["group"] == source["id"] and not m["to"]), None)
            there = [m for m in mine if target and m["group"] == target["id"]]
            inside = any(not m["to"] for m in there)
            if source and not now:
                errors.append(f"{s} 不在「{source['name']}」中，或已设置离开日期")
            elif source and day <= now["from"]:
                errors.append(f"{s} 于 {now['from']} 加入「{source['name']}」，生效日期应晚于该日期")
            elif target and not inside and any(m["to"] > day for m in there):
                errors.append(f"{s} 当天仍在「{target['name']}」中，请选择更晚的日期")
            elif inside and any(not m["to"] and m["from"] > day for m in there):
                errors.append(f"{s} 已安排加入「{target['name']}」，请先撤销该调整")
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
            lines.append(f"{show(plan['skip'])} 已在「{to}」中，无需调整")
        return lines

    def move(self, students, day, to=None, leave=None):
        """照 plan 改。有一个人不行就都不改。-> 这次变动"""
        plan = self.plan(students, day, to, leave)
        if plan["errors"]:
            raise ClassroomError("；".join(plan["errors"]))
        moving = plan["go"] + plan["stay"]
        if not moving:
            raise ClassroomError("没有需要调整的内容")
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
            raise ClassroomError("没有可撤销的调整")
        last = self.changes[-1]
        if change not in (None, last["id"]):
            raise ClassroomError("之后有新的调整，请先撤销较新的调整")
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
        return "暂无班级或分组。请用 group new 新建。"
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
    ap = argparse.ArgumentParser(prog="algotrace group", description="管理班级和分组，调整学生所在的班级")
    ap.add_argument("--root", default="data", help="connect 存放比赛的文件夹，默认 data")
    sub = ap.add_subparsers(dest="do")
    p = sub.add_parser("list", help="列出班级、分组及其学生")
    p.add_argument("--names", action="store_true", help="显示姓名，默认仅显示编号")
    p.add_argument("--day", metavar="日期", help="查看指定日期的成员，默认今天")
    p = sub.add_parser("new", help="新建班级或分组")
    p.add_argument("name", metavar="名称")
    p.add_argument("--kind", choices=KINDS, required=True, help="teach 授课，prep 备赛，day 日常")
    p = sub.add_parser("rename", help="重命名班级或分组")
    p.add_argument("name", metavar="名称")
    p.add_argument("new", metavar="新名称")
    p = sub.add_parser("remove", help="删除无成员记录的班级或分组")
    p.add_argument("name", metavar="名称")
    p = sub.add_parser("move", help="调整班级：加入、升组、转班或退出，先列出调整内容，确认后执行")
    p.add_argument("students", nargs="+", metavar="编号")
    p.add_argument("--to", metavar="名称", help="加入的班级或分组")
    p.add_argument("--leave", metavar="名称", help="离开的班级或分组，省略时保留原有班级")
    p.add_argument("--day", metavar="日期", help="生效日期，默认今天")
    sub.add_parser("undo", help="撤销最近一次调整")
    args = ap.parse_args(argv)
    root, today = Path(args.root), date.today().isoformat()
    try:
        roster = Roster(root)
        if args.do in (None, "list"):
            real = names(root, register(root)) if getattr(args, "names", False) else {}
            return print(report(roster, check_day(getattr(args, "day", None) or today), lambda x: f"{x} {real[x]}" if x in real else x))
        if args.do == "new":
            g = roster.add_group(args.name, args.kind)
            print(f"已新建「{g['name']}」")
        elif args.do == "rename":
            print(f"已重命名为「{roster.rename_group(args.name, args.new)['name']}」")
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
                raise ClassroomError("未作调整")
            if not plan["go"] + plan["stay"]:
                return
            if not confirmed("历史成绩和统计不变。"):
                return print("未作调整")
            roster.move(args.students, plan["day"], args.to, args.leave)
            print("已调整。如需撤销，请运行 group undo")
        else:
            if not roster.changes:
                raise ClassroomError("没有可撤销的调整")
            print("撤销：" + roster.changes[-1]["text"])
            if not confirmed(""):
                return print("未作调整")
            roster.undo()
            print("已撤销")
        roster.save()
    except ClassroomError as e:
        sys.exit(f"[错误] {e}")
