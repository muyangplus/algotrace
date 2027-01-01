"""去掉代码里可能写有身份信息的地方，行号保持不变。

注释全部清空；字符串只保留格式符、标点和题面里出现过的词；标识符里的用户名换成 NAME。
拿不准的给出理由，由调用方单独存放，不交给模型。
认不出写成拼音或缩写的变量名，除非它与用户名、昵称相同。
"""
import re

C_LIKE = {"c", "cpp", "java", "cs", "go", "js"}
#: HOJ 语言名（小写）里的关键字 -> 扩展名，按顺序匹配
LANGUAGES = [("c++", "cpp"), ("g++", "cpp"), ("java", "java"), ("python", "py"), ("pypy", "py"),
             ("c#", "cs"), ("golang", "go"), ("go", "go"), ("node", "js"), ("c", "c")]

#: 用户名碰巧是这些词或它们的一部分时不替换，否则代码就不能编译了
WORDS = set("""main int long short char bool void auto float double signed unsigned const static struct class public private return
if else for while do switch case break continue default using namespace std include define template typename operator new delete this
true false import from def in not and or is pass print input range string vector queue stack pair sort push size begin first second
scanf printf getline memset iostream""".split())

C_TOKEN = re.compile(r'''/\*.*?(?:\*/|\Z)|//(?:\\\n|[^\n])*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])\'''', re.S)
PY_TOKEN = re.compile(r'''#[^\n]*|"""(?:\\.|[^\\])*?"""|\'\'\'(?:\\.|[^\\])*?\'\'\'|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*\'''', re.S)
SAFE_STRING = re.compile(r"(?:%[-+ 0-9.*]*(?:hh|h|ll|l|L|I64)?[a-zA-Z%]|\\[ntr0\\\"']|\{\}|[^\w\\]|(?<!\d)\d{1,3}(?!\d))*", re.A)
SAFE_NUMBER = re.compile(r"10+[79]?|(\d)\1+|998244353|2147483647|2147483648|4294967295|9223372036854775807|1145141919810")


def extension(language):
    name = (language or "").lower()
    if name.startswith("javascript"):
        return "js"
    return next((ext for key, ext in LANGUAGES if name.startswith(key)), None)


def clean(code, ext, names=(), statement=""):
    """-> (清理后的代码, 拿不准的理由)。"""
    reasons = []
    if ext not in C_LIKE and ext != "py":
        return code, ["无法识别的语言"]
    code = code.replace("\r\n", "\n")
    if ext == "cpp" and re.search(r'\b(?:u8|[uUL])?R"', code):
        reasons.append("有原始字符串")
    known = set(re.findall(r"[A-Za-z]+", statement))

    def token(m):
        text = m[0]
        if text.startswith(("//", "/*", "#")):
            return "\n" * text.count("\n") or " "
        body = text[3:-3] if text[:3] in ('"""', "'''") else text[1:-1]
        if text.isascii() and "\n" not in text:
            # 先去掉格式符和转义，剩下的词都在题面里出现过才保留
            rest = re.sub(r"%[-+ 0-9.*]*(?:hh|h|ll|l|L|I64)?[a-zA-Z%]|\\.", " ", body)
            if SAFE_STRING.fullmatch(body) or (len(body) == 1) or (
                    set(re.findall(r"[A-Za-z]+", rest)) <= known and not re.search(r"\d{4}|_", rest)):
                return text
        return text[0] + "<HIDDEN>" + text[0] + "\n" * text.count("\n")

    if ext == "py":
        code = PY_TOKEN.sub(token, code)
    else:
        code = C_TOKEN.sub(token, code)
    for name in sorted({str(n).strip() for n in names if n}, key=len, reverse=True):
        if len(name) < 2:
            continue
        if name.isdigit() and len(name) < 8:
            # 考号常常和数组大小相同，单独的数字不动，只换标识符里的，例如 s1005
            code = re.sub(rf"(?<=[A-Za-z_]){name}(?!\d)", "NAME", code)
        elif len(name) >= 4 or not name.isascii():
            find = re.compile(re.escape(name), re.I)
            code = re.sub(rf"\w*{find.pattern}\w*", lambda m: m[0] if m[0].lower() in WORDS else find.sub("NAME", m[0]), code, flags=re.I)
        elif re.search(rf"\b{re.escape(name)}\b", code, re.I):
            reasons.append("有与短用户名相同的标识符")
    if not code.isascii():
        reasons.append("注释和字符串之外有非英文字符")
    if any(not SAFE_NUMBER.fullmatch(n) for n in re.findall(r"(?<![\w.])\d{8,}(?=\D|$)", code)):
        reasons.append("有较长的数字，可能是学号或电话")
    return code, sorted(set(reasons))
