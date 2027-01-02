"""python tools/site_sign.py <文件夹>：为官网的软件下载功能生成并签名版本清单，由 push-site 流程运行。

文件夹中须有从 GitHub Release 下载的更新包和 algotrace-update.json。核对后写出 version.json 和 version.signed.json，并删除不需要推送的 algotrace-update.json。
version.json 最外层的 version、integrity 和 signature 供算迹检查新版本，其余字段供官网使用，格式与官网的软件下载插件一致。
私钥与更新包相同，从环境变量 UPDATE_SIGNING_KEY 读取。
"""
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
from algotrace import signature, update  # noqa: E402
from release_assets import sign  # noqa: E402


def make(folder, key):
    folder = Path(folder)
    info = json.loads((folder / update.INFO).read_bytes())
    version = update.parse_info(json.dumps(info))["version"]
    package = folder / f"algotrace-{version}.tgz"
    data = package.read_bytes()
    if not signature.matches(data, info["integrity"]):
        sys.exit("[错误] 更新包与签名不一致，未推送。")
    files = {package.name: {"name": package.name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}}
    plain = json.dumps({"channel": "release", "version": version, "notes": "", "files": files, "integrity": info["integrity"], "signature": info["signature"]}, indent=2)
    r, s = signature.numbers(base64.b64decode(sign(plain, key)))
    signed = {"schema": 1, "payload": base64.b64encode(plain.encode()).decode(), "signature": base64.b64encode(r.to_bytes(32, "big") + s.to_bytes(32, "big")).decode()}
    (folder / "version.json").write_bytes(plain.encode())
    (folder / "version.signed.json").write_text(json.dumps(signed), "utf-8")
    (folder / update.INFO).unlink()
    return version


if __name__ == "__main__":
    print("已签名", make(sys.argv[1], os.environ["UPDATE_SIGNING_KEY"]))
