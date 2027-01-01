"""从任何文件夹启动算迹：python <算迹文件夹>/algotrace/start.py mcp …。Agent 平台的配置中使用，因为它们的工作文件夹不是算迹所在的文件夹。"""
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path[0] = str(Path(__file__).resolve().parent.parent)     # 原来是本文件夹，其中的模块名会遮住标准库
    from algotrace.__main__ import main
    main()
