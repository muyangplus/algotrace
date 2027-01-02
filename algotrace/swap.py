"""替换程序文件，失败时换回原来的。更新中断后，下一次启动也由这里恢复，所以只用标准库，不引用算迹的其他模块。

  .update/new/          已核对的新版本
  .update/old/          上一版本的程序文件
  .update/pending.json  正在替换哪些文件；替换完才删除，启动时还在，说明上次中断了
  .update/lock          检查、安装和恢复时占用

只碰新版本里有的文件，以及上次更新写入、新版本不再有的文件。数据文件夹和使用者自己放进来的文件不动。
"""
import filecmp
import json
import os
import shutil
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UPDATING = "ALGOTRACE_UPDATING"     # 更新时试运行新版本，不触发恢复
LAST = ("algotrace/swap.py", "algotrace/__init__.py")       # 最后才换，中断时还能由它们恢复


def area(root):
    return Path(root) / ".update"


def hold(path):
    """占用一个文件，已被占用时返回 None。返回的文件要一直开着，程序结束时系统自动解除。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def patient(do, *args):
    """Windows 上安全软件或编辑器可能正开着文件，等一下再试。"""
    for wait in (.05, .1, .2, .4, .8, 1.6):
        try:
            return do(*args)
        except PermissionError:
            time.sleep(wait)
    return do(*args)


def put(source, to):
    """先完整写到旁边，再换名。"""
    to.parent.mkdir(parents=True, exist_ok=True)
    part = to.with_name(to.name + ".update-part")
    try:
        shutil.copyfile(source, part)
        if to.exists():
            shutil.copymode(to, part)
        patient(os.replace, part, to)
    finally:
        part.unlink(missing_ok=True)


def same(a, b):
    return b.is_file() and filecmp.cmp(a, b, shallow=False)


def swap(root, names, gone=()):
    """把 .update/new 里的 names 换上去，删除 gone。调用的人占用 lock，成功后调用 done，不行就调用 undo。"""
    root, here = Path(root), area(root)
    new, old = here / "new", here / "old"
    names = sorted((n for n in names if not same(new / n, root / n)), key=lambda n: (LAST.index(n) + 1 if n in LAST else 0, n))
    gone = [n for n in gone if (root / n).is_file()]
    shutil.rmtree(old, ignore_errors=True)
    had = [n for n in [*names, *gone] if (root / n).exists()]
    for n in had:
        (old / n).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / n, old / n)
    plan = here / "pending.json"
    with open(plan.with_name("pending.part"), "w", encoding="utf-8") as f:
        json.dump({"had": had, "added": [n for n in names if n not in had]}, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(plan.with_name("pending.part"), plan)
    for n in names:
        put(new / n, root / n)
    for n in gone:
        patient(os.unlink, root / n)


def done(root):
    patient((area(root) / "pending.json").unlink)
    shutil.rmtree(area(root) / "new", ignore_errors=True)


def undo(root):
    """换回原来的文件。可以重复做，做到一半中断也没有关系。"""
    root, here = Path(root), area(root)
    plan = json.loads((here / "pending.json").read_text("utf-8"))
    for n in sorted(plan["had"], key=lambda n: n in LAST):
        if not same(here / "old" / n, root / n):
            put(here / "old" / n, root / n)
    for n in plan["added"]:
        if (root / n).exists():
            patient(os.unlink, root / n)
    done(root)


def recover(root=ROOT, wait=60):
    """启动时调用：上次更新中断了就恢复；别的程序正在更新时等它做完。-> 是否恢复过"""
    plan = area(root) / "pending.json"
    for _ in range(wait * 10):
        if not plan.exists():
            return False
        lock = hold(area(root) / "lock")
        if lock:
            try:
                if not plan.exists():
                    return False
                undo(root)
                return True
            finally:
                lock.close()
        time.sleep(.1)
    return False
