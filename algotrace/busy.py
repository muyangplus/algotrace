"""登记正在使用程序的事，包括其他进程中的，以便更新时避开。"""
import contextlib
import os
import secrets

from . import swap

# 做这些事的时候不更新，免得做到一半换成新版本的文件
TASKS = {"review": "讲评代码", "prepare": "备题", "connect": "取得比赛", "gauge": "使用算衡", "works": "选题、发布或取得成绩", "algohone": "安装或启动算砚", "call": "处理其他程序的请求"}


@contextlib.contextmanager
def using(kind, root=swap.ROOT):
    """登记正在做的事。文件一直占用着，程序意外结束后不会留下误报。程序文件夹不能写入时不登记，这时也无法更新。"""
    path, held = swap.area(root) / "running" / f"{kind}.{os.getpid()}.{secrets.token_hex(3)}", None
    with contextlib.suppress(OSError):
        held = swap.hold(path)
    try:
        yield
    finally:
        if held:
            held.close()
            with contextlib.suppress(OSError):
                path.unlink()


def users(root=swap.ROOT):
    """-> 正在做的事的种类，包括别的程序里的"""
    found = set()
    for path in (swap.area(root) / "running").glob("*.*.*"):
        with contextlib.suppress(OSError):
            held = swap.hold(path)
            if held:
                held.close()
                path.unlink()
            else:
                found.add(path.name.split(".")[0])
    return found
