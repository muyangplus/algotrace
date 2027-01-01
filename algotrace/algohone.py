"""python -m algotrace algohone：读取算砚 AlgoHone 的题目资料，并按弱点请算砚组卷。

link 找出比赛里的题是算砚的哪道题，把知识点、难度和标程用到算迹：
  发布位置（站点和题号）相同，才自动对应；只有标题相同的，列出来由教师确认。
pick 把弱点写成选题条件，交给本机安装的算砚选题，并存成比赛计划。

sites、publish、contest 请算砚发布题目、创建比赛，见 algohone_service.py。

算迹只读取算砚的题目文件夹，不修改里面的任何文件。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from . import algohone_service, classroom, stats
from .algohone_service import HIDE, command, environment, home
from .classroom import ClassroomError, Topics, fold, safe

SOURCE = "算砚"
DEPTH = 6
LEVEL = re.compile(r"\d+(-\d*)?|-\d+")


def record(path):
    """读一个 JSON 对象；没有或写坏了都当作空的，不让一道题影响其他题。"""
    try:
        value = json.loads(path.read_text("utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def scan(root):
    """算砚题目文件夹里的全部题目。与算砚一样：有 spec.json 的是题目，不看隐藏文件夹。"""
    if not root.is_dir():
        raise ClassroomError(f"未找到文件夹 {root}")

    def walk(folder, depth):
        try:
            inside = sorted(folder.iterdir())
        except OSError:
            return
        for d in (p for p in inside if p.is_dir() and not p.name.startswith(".") and p.name != "node_modules"):
            if (d / "spec.json").exists():
                yield d
            elif depth < DEPTH:
                yield from walk(d, depth + 1)

    found = []
    for d in walk(root, 1):
        spec, targets = record(d / "spec.json"), record(d / ".aho" / "published.json").get("targets")
        level = spec.get("difficulty")
        found.append({
            "dir": d, "name": d.relative_to(root).as_posix(), "title": str(spec.get("title") or ""),
            "tags": [t for t in spec.get("tags") or [] if isinstance(t, str)],
            "difficulty": round(level) if type(level) in (int, float) and 1 <= level <= 10 else None,
            "published": {place(t["base"], t["pid"]) for t in (targets.values() if isinstance(targets, dict) else [])
                          if isinstance(t, dict) and isinstance(t.get("base"), str) and t.get("pid")}})
    return found


def host(base):
    """与 connect 的比赛文件夹名用同样的写法，例如 oj.example.com_8080。"""
    return re.sub(r"[^a-z0-9.-]", "_", urlsplit(base).netloc.lower())


def place(base, pid):
    return host(base), str(pid).strip().upper()


def renamed():
    """教师在算砚里改过名的内置知识点：新名称和别名 -> 算迹认识的名称。"""
    try:
        edits = json.loads((home() / "topics.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    out = {}
    for e in edits if isinstance(edits, list) else []:
        known = classroom.topic(str(e.get("id") or "")) if isinstance(e, dict) else None
        if known:
            out.update({fold(str(n)): known for n in (e.get("name") or "", *(e.get("aliases") or [])) if n})
    return out


def link(root, problems, chosen=None, say=print):
    """chosen：(比赛文件夹名, 题号) -> 题目，教师确认过的对应。-> 对应上的题数"""
    topics, other, count = Topics(root), renamed(), 0
    for c in classroom.load(root)["contests"]:
        folder = root / c["id"]
        ids = classroom.read(folder / "problems" / "tags.json", {})
        for p in c["problems"]:
            where = f"{c['id']}/{p['label']}"
            mine = (chosen or {}).get((c["id"], p["label"]))
            if not mine:
                pid = (ids.get(safe(p["label"])) or {}).get("problemId")
                exact = [x for x in problems if pid and (classroom.site(folder).lower(), str(pid).strip().upper()) in x["published"]]
                if len(exact) != 1:
                    near = exact or [x for x in problems if x["title"] and fold(x["title"]) == fold(p["title"])]
                    for x in near:
                        why = "发布位置相同，但存在多道" if exact else "标题相同"
                        say(f"提示：{where}「{p['title']}」和算砚的 {x['name']} {why}。确认为同一道题时，请添加 --same {where} {x['name']}")
                    continue
                mine = exact[0]
            count += 1
            known = list(dict.fromkeys(t for t in (classroom.topic(t) or other.get(fold(t)) for t in mine["tags"]) if t))
            lost = [t for t in mine["tags"] if not (classroom.topic(t) or other.get(fold(t)))]
            done = []
            old = topics.get(folder, p["label"])
            if old["ok"] and old["source"] in (classroom.TEACHER, classroom.CLAUDE):
                done.append("保留教师已确认的知识点")
            elif known:
                topics.set(folder, p["label"], known, mine["difficulty"], SOURCE)
                done.append("知识点 " + "、".join(known))
            if lost:
                done.append(f"算迹无法识别 {'、'.join(lost)}，未计入")
            # 教师自己放的标程优先，不覆盖
            std, given = mine["dir"] / "std" / "std.cpp", folder / "given" / safe(p["label"])
            if std.is_file() and not any(given.glob("*.cpp")):
                given.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(std, given / "std.cpp")
                done.append("已取得标程")
            say(f"{where}「{p['title']}」对应 {mine['name']}：{'；'.join(done) or '无可用资料'}")
    topics.save()
    return count


def conditions(data, who=None, limit=3, count=1, level=""):
    """最弱的几个知识点 -> 算砚的选题条件，例如 1:3-5:贪心。"""
    return [f"{count}:{level}:{w['topic']}" for w in stats.weak(data["contests"], who)[:limit]]


def group(text):
    """选题条件 1:3-5:贪心 -> 算砚对外接口的写法"""
    count, level, topic = text.split(":", 2)
    low, dash, high = level.partition("-")
    return {"count": int(count), "tags": [topic], **({"min": int(low)} if low else {}),
            **({"max": int(high or low)} if high or low and not dash else {})}


def pick(problems_root, groups, title=None, repeat=False, run=subprocess.run):
    """让算砚选题。-> 算砚返回的 {"ok", "message", "problems", "groups"}"""
    if algohone_service.TOKEN in os.environ:        # pick 命令不受令牌限制，改用受限制、有记录的对外接口
        try:
            return algohone_service.call(problems_root, "pick", {"groups": [group(g) for g in groups], "repeat": repeat,
                                                                 **({"save": title} if title else {})})
        except algohone_service.Answer as e:
            if "groups" in e.answer:                # 没有选够
                return e.answer
            raise
    # Windows 的 .cmd 会经过 cmd.exe，这些字符在那里有特殊含义
    if title is not None and (not title.strip() or title.startswith("-") or re.search(r'[\x00-\x1f"&|<>^%!]', title)):
        raise ClassroomError('比赛标题不能为空，不能以 - 开头，且不能包含 " & | < > ^ % !')
    argv = [*command(), "pick", *groups, "--root", str(problems_root.resolve()), "--json"]
    argv += (["--save", title] if title else []) + (["--repeat"] if repeat else [])
    try:
        r = run(argv, capture_output=True, timeout=120, env=environment(), creationflags=HIDE)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ClassroomError(f"算砚运行失败：{e}") from None
    try:
        answer = json.loads(r.stdout.decode("utf-8", "replace"))
        answer["ok"], answer["message"]
    except (ValueError, KeyError, TypeError):
        raise ClassroomError("算砚未返回结果：" + (r.stderr.decode("utf-8", "replace").strip()[-300:] or "未说明原因")) from None
    return answer


def main(argv):
    ap = argparse.ArgumentParser(prog="algotrace algohone", description="读取算砚的题目资料，通过算砚组卷、发布题目和创建比赛")
    sub = ap.add_subparsers(dest="action", required=True)
    for name, text in (("link", "将算砚中的知识点、难度和标程应用到比赛题目"), ("pick", "按弱点从算砚的题目中选题")):
        s = sub.add_parser(name, help=text, description=text)
        s.add_argument("problems", help="算砚存放题目的文件夹")
        s.add_argument("--data", default="data", help="connect 存放比赛的文件夹，默认 data")
    sub.choices["link"].add_argument("--same", nargs=2, action="append", default=[], metavar=("比赛/题号", "题目"),
                                     help="确认该题与算砚中的题目相同，可重复使用")
    s = sub.choices["pick"]
    s.add_argument("--student", metavar="编号", help="按一名学生的弱点，例如 S3；默认按全体学生")
    s.add_argument("--topics", type=int, default=3, help="选取得分率最低的知识点数量，默认 3")
    s.add_argument("--count", type=int, default=1, help="每个知识点的题目数量，默认 1")
    s.add_argument("--difficulty", default="", help="难度范围，例如 3-5")
    s.add_argument("--repeat", action="store_true", help="允许选择已用于其他比赛计划的题目")
    s.add_argument("--save", metavar="标题", help="题目数量满足后，在算砚中保存为比赛计划；省略时仅显示结果")
    algohone_service.add_commands(sub)
    args = ap.parse_args(argv)
    if args.action in algohone_service.ACTIONS:
        try:
            return algohone_service.run(args)
        except ClassroomError as e:
            sys.exit(f"[错误] {e}")
    root, where = Path(args.data), Path(args.problems)
    try:
        data, problems = classroom.load(root), scan(where)
        if not data["contests"]:
            raise ClassroomError(f"{root} 中没有比赛，请先用 connect 取得。")
        if not problems:
            raise ClassroomError(f"{where} 中没有算砚的题目。")
        if args.action == "link":
            labels = {(c["id"], p["label"]) for c in data["contests"] for p in c["problems"]}
            names, chosen = {x["name"]: x for x in problems}, {}
            for target, name in args.same:
                contest, _, label = target.rpartition("/")
                if (contest, label) not in labels or name not in names:
                    raise ClassroomError(f"未找到 {target if (contest, label) not in labels else name}")
                chosen[contest, label] = names[name]
            print(f"已对应 {link(root, problems, chosen)} 道题，共 {len(labels)} 道")
            return
        if args.student and args.student not in data["people"]:
            raise ClassroomError(f"这些比赛中没有学生 {args.student}")
        if args.topics < 1 or args.count < 1 or args.difficulty and not LEVEL.fullmatch(args.difficulty):
            raise ClassroomError("知识点数和题数至少为 1；难度格式为 3、3-5、4- 或 -5")
        groups = conditions(data, args.student, args.topics, args.count, args.difficulty)
        if not groups:
            print("无得分率低于 40% 且至少考查 2 道题的知识点，无需按弱点组卷。")
            return
        answer = pick(where, groups, args.save, args.repeat)
        print(answer["message"])
        if not answer["ok"]:
            sys.exit("题目数量不足，未保存比赛计划。" if args.save else 1)
    except ClassroomError as e:
        sys.exit(f"[错误] {e}")
