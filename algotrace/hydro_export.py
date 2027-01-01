"""解析 Hydro 的比赛提交导出包（GET /contest/<id>/code?all=true）。

文件名格式取自 Hydro 源码 packages/hydrooj/src/handler/contest.ts 的 ContestCodeHandler
（提交 9a09451）：

    U<uid>_P<pid>_R<rid>[_S<status>@<score>].<语言或上传时的文件名>

- 不带 all 时每题只有计入成绩的一份，画不出变化，必须用 all=true。
- 包里没有提交时间；rid 是 MongoDB ObjectId，前 4 字节就是创建时间（精确到秒）。
- 包里没有比赛标题、题名、规则、用户名，这些来自榜单 JSON，见 timeline.py。
- 没有代码的提交会被 Hydro 直接跳过，不会出现在包里。
"""
import io
import re
import zipfile
from dataclasses import dataclass

STATUS = {
    1: "AC", 2: "WA", 3: "TLE", 4: "MLE", 5: "OLE", 6: "RE", 7: "CE", 8: "SE",
    9: "IGN", 10: "ETC", 11: "HK", 30: "IGN", 31: "FE", 32: "HS", 33: "HU",
    101: "PA", 102: "PE",       # Hydro 没有，HOJ 用
}
#: 等待、评测中、编译中、已取走：此时文件名里的 0 分不是真正的得分
UNJUDGED = {0: "等待评测", 20: "评测中", 21: "编译中", 22: "已取走"}

# 组队参赛时 uid 是队伍的虚拟编号，可能为负；严格 IOI 首次提交就编译错误时 status 是 -Infinity
NAME = re.compile(
    r"U(?P<uid>-?\d+)_P(?P<pid>\d+)_R(?P<rid>[0-9a-f]{24})"
    r"(?:_S(?P<status>-?\d+|-Infinity)@(?P<score>-?\d+(?:\.\d+)?(?:e-?\d+)?))?"
    r"\.(?P<suffix>.+)", re.S)

MAX_FILE = 1 << 20          # 单份代码只读前 1 MiB
MAX_TOTAL = 512 << 20       # 解压后总量上限，防压缩炸弹


class ExportError(Exception):
    """导出包不能用；消息直接给用户看。"""


@dataclass(frozen=True)
class Submission:
    uid: int
    pid: int
    rid: str
    time: int                # Unix 秒
    status: "int | None"     # None：文件名里没有可用的状态
    score: "float | None"    # 百分制，未乘题目分值；None：没有得分
    suffix: str              # 语言（如 cc.cc17o2）或上传时的文件名
    entry: str               # 包内文件名，按需读代码

    @property
    def judged(self):
        return self.score is not None and self.status not in UNJUDGED


def number(value):
    value = float(value)
    return int(value) if value == int(value) else value


def parse_name(name):
    """文件名 -> Submission；不是 Hydro 的命名时返回 None。"""
    m = NAME.fullmatch(name)
    if not m:
        return None
    status = m["status"]
    return Submission(
        uid=int(m["uid"]), pid=int(m["pid"]), rid=m["rid"], time=int(m["rid"][:8], 16),
        status=None if status in (None, "-Infinity") else int(status),
        score=None if m["score"] is None else number(m["score"]),
        suffix=m["suffix"], entry=name)


def read_export(source):
    """读导出包 -> (按时间排好的提交, 不认识的文件名)。source 是路径或 bytes；不往磁盘解压。"""
    try:
        with zipfile.ZipFile(io.BytesIO(source) if isinstance(source, bytes) else source) as z:
            infos = [i for i in z.infolist() if not i.is_dir()]
    except zipfile.BadZipFile:
        raise ExportError("该文件不是 zip 文件。无权限或登录失效时，Hydro 返回的是网页，请核对下载的内容。") from None
    if sum(i.file_size for i in infos) > MAX_TOTAL:
        raise ExportError("导出包解压后超过 512 MB，未读取。")
    subs, unknown = {}, []
    for info in infos:
        sub = parse_name(info.filename)
        if sub is None:
            unknown.append(info.filename)
        else:
            subs[sub.rid] = sub
    if infos and not subs:
        raise ExportError("导出包中没有符合 Hydro 命名规则的文件，可能不是比赛提交导出包。")
    # 同一秒内的先后包里没有；用完整 rid 排，只保证每次结果一致
    return sorted(subs.values(), key=lambda s: (s.time, s.rid)), unknown


def read_code(path, sub):
    """读一份代码。"""
    with zipfile.ZipFile(path) as z, z.open(sub.entry) as f:
        return f.read(MAX_FILE).decode("utf-8", "replace")
