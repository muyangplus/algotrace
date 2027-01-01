"""给其他程序用的令牌：限定能用哪些接口，到期失效，可以撤销。规则与算砚、算衡相同。

只保存令牌的哈希值，放在 data/private/tokens.json。令牌只对这个数据文件夹有效。
它防止误操作、留下记录，不能防同一台电脑上的恶意程序：那样的程序本来就能直接读这些文件。
"""
import hashlib
import json
import secrets
import time
from pathlib import Path

from .classroom import ClassroomError, read

PERMISSIONS = {
    "read_results": "读取比赛、成绩和时段分数图的数据",
    "read_code": "读取去除身份信息后的代码和讲评",
    "read_tracking": "读取成绩变化、弱点、知识点和班级",
    "read_names": "读取学生的姓名和账号",
    "manage_students": "建立班级，调整成员，合并学生编号",
    "manage_topics": "填写和确认题目的知识点、难度",
    "review": "讲评代码，运行和验证代码，保存讲评；由算迹调用模型时消耗使用者的额度",
    "fetch": "从 OJ 或算衡取得比赛",
}
DAYS, WRITE_DAYS = 30, 7


class Refused(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def writes(permissions):
    return any(not p.startswith("read_") for p in permissions)


class Tokens:
    def __init__(self, root):
        self.path = Path(root) / "private" / "tokens.json"
        data = read(self.path, {})
        self.list, self.last = data.get("tokens", []), data.get("last", 0)

    def save(self):
        from .connect import dump
        dump(self.path, {"last": self.last, "tokens": self.list})

    def issue(self, name, permissions, days, now=None):
        """-> (令牌, 记录)。令牌只在这时能看到。days 为 None 时不过期。只能由教师本人操作，不要做成接口。"""
        name = " ".join(str(name or "").split())
        if not name or len(name) > 30:
            raise ClassroomError("名称应为 1 到 30 个字")
        if any(t["name"] == name and not t["revoked"] for t in self.list):
            raise ClassroomError(f"令牌名称「{name}」已存在")
        if not permissions or set(permissions) - set(PERMISSIONS):
            raise ClassroomError("请至少选一项权限" if not permissions else "未找到该权限")
        if days is not None and not 1 <= days <= 3650:
            raise ClassroomError("有效期应在 1 到 3650 天之间")
        now, text = int(now or time.time()), "algotrace_" + secrets.token_urlsafe(32)
        self.last += 1
        entry = {"id": self.last, "name": name, "hash": digest(text), "permissions": [p for p in PERMISSIONS if p in permissions],
                 "created": now, "expires": None if days is None else now + days * 86400, "revoked": None}
        self.list.append(entry)
        return text, entry

    def revoke(self, tid):
        """立即失效，记录保留。"""
        entry = next((t for t in self.list if t["id"] == tid), None)
        if not entry:
            raise ClassroomError(f"未找到令牌 {tid}")
        entry["revoked"] = entry["revoked"] or int(time.time())
        return entry

    def check(self, text, now=None):
        entry = next((t for t in self.list if secrets.compare_digest(t["hash"], digest(text))), None)
        if not entry or entry["revoked"]:
            raise Refused("token", "令牌无效、已撤销，或不适用于该数据文件夹。")
        if entry["expires"] and entry["expires"] <= (now or time.time()):
            raise Refused("token-expired", "令牌已过期，请重新签发。")
        return entry


class Codes:
    """确认码：一小时内有效，只能用一次，只对同一枚令牌、同一个要求和同样的预演有效。"""

    def __init__(self, root):
        self.folder = Path(root) / "private" / "confirm"

    def new(self, mark):
        from .connect import dump
        for old in self.folder.glob("*.json"):
            if old.stat().st_mtime < time.time() - 3600:
                old.unlink(missing_ok=True)
        text = secrets.token_urlsafe(16)
        dump(self.folder / f"{digest(text)}.json", {"mark": mark, "until": time.time() + 3600})
        return text

    def use(self, text, mark):
        path = self.folder / f"{digest(str(text))}.json"
        try:
            found = json.loads(path.read_text("utf-8"))
            path.unlink()       # 两个程序同时用时，只有一个能删成功
        except (OSError, ValueError):
            return False
        return found["mark"] == mark and time.time() < found["until"]
