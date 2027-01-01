"""python -m algotrace plugins [install|uninstall algohone]：算迹能配合哪些程序和站点，各能做什么，装了没有。

清单是固定的，不从外面加载代码。缺少一个程序，只是少了它的功能，其他功能照常使用。
界面按 --json 的结果决定显示哪些按钮：ready 为 false 时显示 help，不显示 can 里的功能；always 里的不受影响。
装了但有的功能这个版本还没有时，ready 仍是 true，没有的功能从 can 移到 missing，help 说明怎样更新。
"""
import argparse
import json
import sys

from . import algohone_install, algohone_service
from .classroom import ClassroomError

# page：插件有自己的页面，可以嵌进算迹。打开的方法见 algohone_service.Service 的 origin、embeds 和 url
CATALOG = (
    {"id": "hoj", "name": "HOJ", "can": {"fetch": "登录后取得比赛"}},
    {"id": "hydro", "name": "Hydro", "can": {"import": "导入下载的比赛文件"}},
    {"id": "algohone", "name": "算砚 AlgoHone", "page": "出题、验题、造数据", "probe": algohone_service.version, "since": (0, 8, 0),
     "always": {"link": "使用题目资料"}, "can": {"pick": "按弱点组卷", "publish": "发布题目", "contest": "创建比赛"},
     # 这几项要看算砚实际有没有对应的接口，不按版本号猜，测试版也能认对
     "operations": algohone_service.operations, "needs": {"publish": "publish", "contest": "create-contest"},
     "install": algohone_install, "help": "可以由算迹安装：" + algohone_service.INSTALL},
    {"id": "algogauge", "name": "算衡 AlgoGauge（原 SyncOJ）", "can": {"exam": "取得模拟考的成绩和代码", "create": "新建场次"}},
)


def number(text):
    return tuple(int("".join(c for c in part if c.isdigit()) or 0) for part in text.split("-")[0].split(".")[:3])


def status(catalog=CATALOG):
    out = []
    for p in catalog:
        version, ready, hint = None, p.get("ready", True), p.get("help", "")
        if "probe" in p:
            version = p["probe"]()
            ready = version is not None and number(version) >= p["since"]
            if version and not ready:
                hint = f"当前版本为 {version}，需要 {'.'.join(map(str, p['since']))} 或更高版本，请更新：{algohone_service.INSTALL}"
        needs = p.get("needs", {}) if ready else {}
        has = p["operations"]() if needs else ()
        missing = {k: p["can"][k] for k, name in needs.items() if name not in has}
        if missing:
            hint = f"当前版本为 {version}，不支持{'、'.join(missing.values())}，需要 0.10.0 或更高版本。更新：{algohone_service.INSTALL}"
        out.append({"id": p["id"], "name": p["name"], "ready": ready, "version": version, "can": {k: v for k, v in p["can"].items() if k not in missing},
                    "missing": missing,
                    "always": p.get("always", {}), "page": p.get("page"),
                    # 能不能由算迹安装，以及算迹装的版本；是教师自己装的时为 None
                    "installable": "install" in p, "own": (p["install"].current() or {}).get("version") if "install" in p else None,
                    "help": "" if ready and not missing else hint})
    return out


def change(action):
    where = algohone_install.base()
    if action == "uninstall":
        print("已卸载算迹安装的算砚。题目、站点连接和比赛计划均已保留。" if algohone_install.uninstall()
              else "未找到由算迹安装的算砚。通过 npm 安装的，请使用 npm 卸载。")
        return
    node = "" if algohone_install.system_node() else "及其所需的 Node.js（约 40 至 60 MB）"
    print(f"将从 npm 下载算砚（约 3 MB）{node}，安装到 {where}，不改动其他系统设置。")
    if algohone_service.confirmed("是否安装？"):
        algohone_install.install()
    else:
        print("已取消。")


def main(argv):
    ap = argparse.ArgumentParser(prog="algotrace plugins", description="查看可与算迹联动的程序和站点")
    ap.add_argument("--json", action="store_true", help="输出供程序读取的结果")
    ap.add_argument("action", nargs="?", choices=("install", "uninstall"), help="install 安装或更新，uninstall 卸载")
    ap.add_argument("name", nargs="?", choices=("algohone",), help="算砚是 algohone")
    args = ap.parse_args(argv)
    if args.action:
        if not args.name:
            ap.error("请指定程序名称，例如 plugins install algohone")
        try:
            return change(args.action)
        except ClassroomError as e:
            sys.exit(f"[错误] {e}")
    found = status()
    if args.json:
        print(json.dumps(found, ensure_ascii=False, indent=1))
        return
    for p in found:
        print(f"{p['name']}{' ' + p['version'] if p['version'] else ''}：{'可用' if p['ready'] else '不可用'}")
        print("  " + "、".join(p["can"].values()))
        if p["always"] and not p["ready"]:
            print("  不受影响：" + "、".join(p["always"].values()))
        if p["help"]:
            print("  " + p["help"])
