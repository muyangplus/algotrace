"""python tools/release_assets.py [文件夹]：在 npm 发布成功后，生成 GitHub Release 和官网使用的文件。

  algotrace-<版本>.tgz   安装包，直接取自 npm，逐字节相同，npm 的签名因此对它有效
  algotrace-update.json  版本、摘要和签名，供算迹检查新版本
  notes.md               该版本的更新日志，用作 Release 的说明，不上传

版本号取自当前程序。npm 发布后通常要几分钟才能查到，最多等待 20 分钟。
"""
import json
import sys
import time
from pathlib import Path
from urllib import request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from algotrace import __version__, signature, update  # noqa: E402


def make(folder, version=__version__, registry=update.ROOTS["npm"], wait=1200):
    notes = update.parse_notes((ROOT / "CHANGELOG.md").read_text("utf-8"))
    if "dev" in version or not notes or notes[0]["version"] != version:
        sys.exit(f"[错误] {version} 不是正式版本，或更新日志的第一节不是该版本。")
    end = time.monotonic() + wait
    while True:
        try:
            with request.urlopen(request.Request(registry + signature.PACKAGE, headers={"Cache-Control": "no-cache"}), timeout=30) as r:
                dist = json.load(r)["versions"][version]["dist"]
            with request.urlopen(f"{registry}{signature.PACKAGE}/-/algotrace-{version}.tgz", timeout=120) as r:
                data = r.read()
            break
        except (OSError, KeyError, ValueError) as e:
            if time.monotonic() > end:
                sys.exit(f"[错误] npm 上仍查不到或不能下载 {version}：{e!r}")
            time.sleep(15)
    info = {"version": version, "integrity": dist["integrity"], "signatures": dist.get("signatures")}
    if not signature.signed(**info):
        sys.exit("[错误] npm 的签名无法用 signature.py 内置的公钥核对。npm 可能已更换公钥，请勿发布，处理方法见 docs/releasing.md。")
    if not signature.matches(data, info["integrity"]):
        sys.exit("[错误] 下载的安装包与摘要不一致。")
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"algotrace-{version}.tgz").write_bytes(data)
    (folder / update.INFO).write_text(json.dumps(info) + "\n", "utf-8")
    (folder / "notes.md").write_text(notes[0]["text"] + "\n", "utf-8")
    return folder


if __name__ == "__main__":
    print("已生成", make(sys.argv[1] if len(sys.argv) > 1 else ROOT / "dist"))
