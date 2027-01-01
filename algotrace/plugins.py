"""python -m algotrace plugins：算迹能配合哪些程序和站点，各能做什么，装了没有。

清单是固定的，不从外面加载代码。缺少一个程序，只是少了它的功能，其他功能照常使用。
界面按 --json 的结果决定显示哪些按钮：ready 为 false 时显示 help，不显示 can 里的功能；always 里的不受影响。
"""
import argparse
import json

from . import algohone_service

# page：插件有自己的页面，可以嵌进算迹。打开的方法见 algohone_service.Service 的 origin、embeds 和 url
CATALOG = (
    {"id": "hoj", "name": "HOJ", "can": {"fetch": "登录后取得比赛"}},
    {"id": "hydro", "name": "Hydro", "can": {"import": "导入下载的比赛文件"}},
    {"id": "algohone", "name": "算砚 AlgoHone", "page": "出题、验题、造数据", "probe": algohone_service.version, "since": (0, 8, 0),
     "always": {"link": "使用题目资料"}, "can": {"pick": "按弱点组卷", "publish": "发布题目", "contest": "创建比赛"},
     "help": "安装 Node.js 20 或更高版本，再运行 " + algohone_service.INSTALL},
    {"id": "algogauge", "name": "算衡 AlgoGauge（原 SyncOJ）", "can": {"exam": "取得模拟考的成绩和代码"}, "ready": False,
     "help": "算迹还没有接上算衡"},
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
                hint = f"现在是 {version}，需要 {'.'.join(map(str, p['since']))} 或更高版本，请更新：{algohone_service.INSTALL}"
        out.append({"id": p["id"], "name": p["name"], "ready": ready, "version": version, "can": p["can"],
                    "always": p.get("always", {}), "page": p.get("page"), "help": "" if ready else hint})
    return out


def main(argv):
    ap = argparse.ArgumentParser(prog="algotrace plugins", description="查看算迹能配合哪些程序和站点")
    ap.add_argument("--json", action="store_true", help="给程序读的结果")
    args = ap.parse_args(argv)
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
