"""python -m algotrace <导出包.zip> <榜单.json> --out trace.json [--html trace.html] [--names]"""
import argparse
import json
import sys
from pathlib import Path

from .hydro_export import ExportError, read_export
from .timeline import build


def html(data, note=""):
    template = Path(__file__).with_name("report.html").read_text("utf-8")
    text = json.dumps({**data, "note": note}, ensure_ascii=False, separators=(",", ":"))
    return template.replace("/*DATA*/null", text.replace("<", "\\u003c"))


def main():
    ap = argparse.ArgumentParser(prog="algotrace", description="还原 Hydro 比赛每题得分随时间的变化")
    ap.add_argument("export", help="contest/<id>/code?all=true 下载的 zip")
    ap.add_argument("board", help="contest/<id>/scoreboard 的 JSON")
    ap.add_argument("--out", required=True)
    ap.add_argument("--html", help="同时写出图表网页")
    ap.add_argument("--names", action="store_true", help="写入学生姓名（默认只写编号）")
    ap.add_argument("--note", default="", help="显示在图表顶部的说明")
    args = ap.parse_args()
    try:
        subs, unknown = read_export(args.export)
        data = build(subs, json.loads(Path(args.board).read_text("utf-8")), args.names)
    except ExportError as e:
        sys.exit(f"[错误] {e}")
    if unknown:
        data["warnings"].append(f"{len(unknown)} 个文件名不认识，已跳过。")
    Path(args.out).write_text(json.dumps(data, ensure_ascii=False, indent=1), "utf-8")
    if args.html:
        Path(args.html).write_text(html(data, args.note), "utf-8")
    print(f"{len(data['students'])} 人，{len(subs)} 份提交；与榜单核对 {data['checked']} 格，"
          f"{len(data['mismatches'])} 格不一致")
    for w in data["warnings"]:
        print("注意：" + w)


if __name__ == "__main__":
    main()
