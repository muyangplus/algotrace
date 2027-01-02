"""算迹 AlgoTrace：信息学竞赛的全流程跟踪教学平台。"""
import os as _os

from . import swap as _swap

if _swap.UPDATING not in _os.environ and (_swap.area(_swap.ROOT) / "pending.json").exists():
    import sys as _sys
    try:
        if _swap.recover():
            print("[提示] 上次更新未完成，已恢复到原有版本。", file=_sys.stderr)
    except (OSError, ValueError, KeyError) as e:
        print(f"[警告] 上次更新未完成，无法自动恢复：{e}。请关闭其他正在使用算迹的程序后重新运行，或重新下载算迹。data 文件夹未改动。", file=_sys.stderr)

__version__ = "0.3.0.dev0"      # 规则见 docs/releasing.md
