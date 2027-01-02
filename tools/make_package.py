"""python tools/make_package.py [文件夹]：生成发布用的更新包 algotrace-<版本>.zip，随 GitHub Release 一起上传。

内容为当前提交中的全部文件。算迹从 GitHub 查询它的 SHA-256，下载后核对，所以上传后不得替换。
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def make(folder, commit="HEAD", version=None):
    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout
    if not version:
        version = re.search(r'^__version__ = "([^"]+)"', git("show", f"{commit}:algotrace/__init__.py").decode(), re.M)[1]
    path = Path(folder).resolve() / f"algotrace-{version}.zip"
    path.parent.mkdir(parents=True, exist_ok=True)
    git("archive", "--format=zip", f"--prefix=algotrace-{version}/", f"--output={path}", commit)
    return path


if __name__ == "__main__":
    made = make(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist")
    print(made)
    if ".dev" in made.name:
        sys.exit("[错误] 当前为开发版本，不能用于发布。请先修改版本号并提交。")
