"""python tools/release_assets.py [文件夹]：生成 GitHub Release 和官网使用的文件，由发版流程运行。

  algotrace-<版本>.tgz   更新包，内容取自当前提交，不含测试、网页源码和文档图片
  algotrace-update.json  版本、摘要和签名，供算迹检查新版本
  notes.md               该版本的更新日志，用作 Release 的说明，不上传。其中的相对链接改为该版本在 GitHub 上的地址

私钥从环境变量 UPDATE_SIGNING_KEY 读取。需要 git 和 openssl。
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from algotrace import __version__, signature, update  # noqa: E402

FILES = ["algotrace", "dsh", "docs", ":(exclude)docs/images", "CHANGELOG.md", "README.md", "LICENSE", "package.json"]


def sign(text, key):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "key"      # 该文件夹只有当前用户可以读取
        path.write_bytes(key.replace("\r\n", "\n").strip().encode() + b"\n")
        r = subprocess.run(["openssl", "dgst", "-sha256", "-sign", str(path)], input=text.encode(), capture_output=True)
    if r.returncode:
        sys.exit("[错误] openssl 无法使用该私钥签名，请检查 UPDATE_SIGNING_KEY。")
    return base64.b64encode(r.stdout).decode()


def make(folder, key, version=__version__):
    notes = update.parse_notes((ROOT / "CHANGELOG.md").read_text("utf-8"))
    if "dev" in version or not notes or notes[0]["version"] != version:
        sys.exit(f"[错误] {version} 不是正式版本，或更新日志的第一节不是该版本。")
    data = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=tar.gz", "--prefix=package/", "HEAD", *FILES],
                          cwd=ROOT, check=True, capture_output=True).stdout
    integrity = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
    info = {"version": version, "integrity": integrity, "signature": sign(signature.message(version, integrity), key)}
    if not signature.signed(version, integrity, info["signature"]):
        sys.exit("[错误] 私钥与 algotrace/signature.py 中的公钥不对应，使用者将无法更新，已停止。")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"algotrace-{version}.tgz").write_bytes(data)
    (folder / update.INFO).write_text(json.dumps(info) + "\n", "utf-8")
    text = re.sub(r"\]\((?!https?:|#)", f"](https://github.com/{update.REPO}/blob/v{version}/", notes[0]["text"])
    (folder / "notes.md").write_text(text + "\n", "utf-8")
    return folder


if __name__ == "__main__":
    if not os.environ.get("UPDATE_SIGNING_KEY"):
        sys.exit("[错误] 未提供私钥，请设置 UPDATE_SIGNING_KEY。")
    print("已生成", make(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist", os.environ["UPDATE_SIGNING_KEY"]))
