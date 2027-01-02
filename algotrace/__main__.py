"""python -m algotrace <导出包.zip> <榜单.json> --out trace.json [--html trace.html] [--names]
   python -m algotrace <HOJ 数据.json> --out trace.json ...
   python -m algotrace connect <HOJ 比赛网址>
   python -m algotrace review <比赛数据文件夹>
   python -m algotrace track [存放比赛的文件夹]
   python -m algotrace web [存放比赛的文件夹]
   python -m algotrace group list|new|rename|remove|move|undo
   python -m algotrace algohone link|pick|sites|publish|contest <算砚的题目文件夹>
   python -m algotrace algogauge list|fetch|new <算衡网址>
   python -m algotrace plugins
   python -m algotrace api <名称>          给其他程序调用，要求和回答都是 JSON
   python -m algotrace token new|list|revoke
   python -m algotrace install|uninstall|agents   在 Claude Code、Codex 等 Agent 平台中安装算迹
   python -m algotrace mcp                 MCP 服务，由 Agent 平台启动
   python -m algotrace update [--check]    检查并安装算迹的新版本
   python -m algotrace --version
"""
import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__, algogauge, algohone, api, connect, hoj, install, mcp, plugins, roster, studio, track, update, web
from .busy import using
from .hydro_export import ExportError, read_export
from .local import PAGES
from .timeline import build


def html(data, note=""):
    """时段分数图，一个文件，离线也能打开。"""
    text = json.dumps({**data, "note": note}, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    program = (PAGES / "report.js").read_text("utf-8").replace("</script", "<\\/script")
    return ('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>时段分数图</title>'
            '<style>:root{color-scheme:light dark}html,body,#root{height:100%;margin:0}</style></head><body><div id="root"></div>'
            f'<script type="application/json" id="data">{text}</script><script>{program}</script></body></html>')


def main():
    # Windows 上输出交给管道或别的程序时，默认编码可能写不出中文
    for out in (sys.stdout, sys.stderr):
        if not out.isatty() and hasattr(out, "reconfigure"):
            out.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--version"]:
        return print("算迹 " + __version__)
    if sys.argv[1:2] == ["api"]:
        with using("call"):
            return api.main(sys.argv[2:], html)
    if sys.argv[1:2] == ["mcp"]:
        return mcp.main(sys.argv[2:])
    if api.VARIABLE in os.environ:
        sys.exit(f"[错误] 设置了 {api.VARIABLE}，仅能使用 api 和 mcp 命令。使用其他命令前，请先删除该环境变量。")
    if sys.argv[1:2] in (["install"], ["uninstall"], ["agents"]):
        return install.main(sys.argv[1], sys.argv[2:])
    if sys.argv[1:2] == ["token"]:
        return api.token_main(sys.argv[2:])
    if sys.argv[1:2] == ["connect"]:
        with using("connect"):
            return connect.main(sys.argv[2:], html)
    if sys.argv[1:2] == ["review"]:
        with using("prepare" if "--prepare" in sys.argv else "review"):
            return studio.main(sys.argv[2:])
    if sys.argv[1:2] == ["track"]:
        return track.main(sys.argv[2:])
    if sys.argv[1:2] == ["algohone"]:
        with using("works"):
            return algohone.main(sys.argv[2:])
    if sys.argv[1:2] == ["group"]:
        return roster.main(sys.argv[2:])
    if sys.argv[1:2] == ["algogauge"]:
        with using("gauge"):
            return algogauge.main(sys.argv[2:], html)
    if sys.argv[1:2] == ["web"]:
        return web.main(sys.argv[2:])
    if sys.argv[1:2] == ["update"]:
        return update.main(sys.argv[2:])
    if sys.argv[1:2] == ["plugins"]:
        return plugins.main(sys.argv[2:])
    ap = argparse.ArgumentParser(prog="algotrace", description="还原 Hydro 或 HOJ 比赛每题得分随时间的变化")
    ap.add_argument("export", help="contest/<id>/code?all=true 下载的 zip；或 HOJ 的 JSON，格式见 hoj.py")
    ap.add_argument("board", nargs="?", help="Hydro 必填："
                    "contest/<id>/scoreboard 的 JSON")
    ap.add_argument("--out", required=True)
    ap.add_argument("--html", help="同时写出图表网页")
    ap.add_argument("--names", action="store_true", help="写入学生姓名，默认仅写入编号")
    ap.add_argument("--note", default="", help="显示在图表顶部的说明")
    args = ap.parse_args()
    try:
        if args.board:
            subs, unknown = read_export(args.export)
            data = build(subs, json.loads(Path(args.board).read_text("utf-8")), args.names)
        elif args.export.endswith(".json"):
            subs, board, cells, notes = hoj.read(json.loads(Path(args.export).read_text("utf-8")))
            data, unknown = build(subs, board, args.names, cells, notes), []
        else:
            sys.exit("[错误] Hydro 数据需要同时提供榜单 JSON。")
    except ExportError as e:
        sys.exit(f"[错误] {e}")
    except OSError as e:
        sys.exit(f"[错误] 无法读取 {e.filename}：{e.strerror}")
    except ValueError:
        sys.exit("[错误] 榜单或比赛数据不是 JSON。无权限或登录失效时，站点返回的是网页，请核对下载的内容。")
    if unknown:
        data["warnings"].append(f"{len(unknown)} 个文件的名称无法识别，已跳过。")
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    if args.html:
        Path(args.html).write_text(html(data, args.note), "utf-8")
    print(f"{len(data['students'])} 人，{len(subs)} 份提交；与榜单核对 {data['checked']} 格，"
          f"{len(data['mismatches'])} 格不一致")
    for w in data["warnings"]:
        print("注意：" + w)


if __name__ == "__main__":
    main()
