"""找到本机安装的算砚，请它发布题目、创建比赛，以及打开它的页面。

算迹不直接改 OJ 上的内容：这里只把要做的事交给算砚的对外接口（algohone api，见算砚仓库的 docs/api.md），
由它预演、登录和写入。密码只转给算砚，算迹不保存。
"""
import getpass
import http.client
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from datetime import datetime
from pathlib import Path

from . import algohone_install
from .algohone_install import HIDE
from .classroom import ClassroomError

INSTALL = "python -m algotrace plugins install algohone"
TOKEN = "AHO_API_TOKEN"      # 教师在算砚里签发的访问令牌，可以不设
RULES = ("oi", "ioi", "acm")


def home():
    return Path(os.environ.get("AHO_HOME") or Path.home() / ".algohone")


def command():
    """启动算砚的命令。优先用算迹装的那一份，其次是算砚装在数据文件夹里的，最后是 npm 装的。

    Windows 上 npm 装的是 .cmd，经过它启动就没法可靠地停下，所以改为直接用 node 运行。
    """
    own = algohone_install.current()
    if own:
        return own["command"]
    node, exe = shutil.which("node"), shutil.which("algohone")
    places = [home() / "app" / "lib" / "cli.js"]
    if exe and os.name == "nt":
        places.append(Path(exe).parent / "node_modules" / "@muyangplus" / "algohone" / "lib" / "cli.js")
    for cli in places:
        if node and cli.exists():
            return [node, str(cli)]
    if exe:
        return [exe]
    raise ClassroomError(f"没有找到算砚。请先安装：{INSTALL}")


def environment(origin=None, token=False):
    """运行算砚用的环境变量。算砚的访问令牌只限制对外接口，只交给它，不交给算砚的页面和其他命令。"""
    env = dict(os.environ)
    if not token:
        env.pop(TOKEN, None)
    # 算砚的脚本要用 Python。Windows 上的 python 命令可能只是应用商店的占位，所以告诉它用正在运行算迹的这一个
    env.setdefault("AHO_PYTHON", sys.executable)
    if algohone_install.current():
        env["AHO_NO_UPDATE"] = "1"      # 这一份由算迹更新
    if origin:
        env["AHO_EMBED_ORIGIN"] = origin
    return env


class Service:
    """算砚的页面，只在本机可访问，用完就停。with Service(题目文件夹, origin=…) as s: 把 s.url 嵌进网页或在新窗口打开"""

    def __init__(self, root, argv=None, wait=60, origin=None):
        """origin：要嵌入算砚页面的网页来源，例如 http://127.0.0.1:8123；不嵌入就不写。"""
        if not Path(root).is_dir():
            raise ClassroomError(f"没有文件夹 {root}")
        argv = [*(argv or command()), "panel", "--root", str(Path(root).resolve()), "--port", "0", "--no-open"]
        try:
            self.process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT, creationflags=HIDE,
                                            env=environment(origin))
        except OSError as e:
            raise ClassroomError(f"算砚没有正常运行：{e}") from None
        # 一直读到结束，免得算砚输出太多时停住
        lines = queue.Queue()
        threading.Thread(target=self._read, args=(self.process.stdout, lines), daemon=True).start()
        try:
            self._open(lines, time.monotonic() + wait)
            self.embeds = bool(origin) and self._allows(origin)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _read(pipe, lines):
        with pipe:
            for line in pipe:
                lines.put(line.decode("utf-8", "replace"))
        lines.put(None)

    def _open(self, lines, deadline):
        said = []
        while True:
            try:
                line = lines.get(timeout=max(0, deadline - time.monotonic()))
            except queue.Empty:
                raise ClassroomError("算砚太久没有启动好，请重试。") from None
            if line is None:
                raise ClassroomError("算砚没有启动：" + ("".join(said).strip()[-300:] or "没有说明原因"))
            found = re.search(r"http://127\.0\.0\.1:(\d+)(/\S*)", line)
            if found:
                break
            said.append(line)
        # url 带有令牌，只给本机的浏览器打开，不要写进文件或日志
        self.url, self.port, self.cookie = found[0], int(found[1]), ""
        response, _ = self._send(found[2])
        self.cookie = (response.getheader("set-cookie") or "").split(";")[0]
        if not self.cookie:
            raise ClassroomError("连接不上算砚，可能是版本不同。请更新算砚后重试。")

    def _allows(self, origin):
        """算砚是否允许这个来源嵌入它的页面。旧版本一律不允许，这时用新窗口打开 url。"""
        response, _ = self._send("/")
        rule = re.search(r"frame-ancestors([^;]*)", response.getheader("content-security-policy") or "")
        return bool(rule) and origin in rule[1].split() and not response.getheader("x-frame-options")

    def _send(self, path):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        try:
            link.request("GET", path, headers={"Cookie": self.cookie})
            response = link.getresponse()
            return response, response.read()
        except (OSError, http.client.HTTPException) as e:
            raise ClassroomError(f"和算砚的连接断开了：{e}") from None
        finally:
            link.close()

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def version():
    """-> 算砚的版本号；没有安装时是 None。"""
    try:
        r = subprocess.run([*command(), "--version"], capture_output=True, timeout=15, creationflags=HIDE)
    except (ClassroomError, OSError, subprocess.TimeoutExpired):
        return None
    found = re.search(r"\d+\.\d+\.\d+\S*", r.stdout.decode("utf-8", "replace"))
    return found[0] if r.returncode == 0 and found else None


def operations():
    """-> 这个版本的算砚有哪些对外接口；没有安装，或版本太旧没有对外接口时是空的。

    问的是程序，不是令牌能做什么，所以不带令牌：令牌只能用于签发时的题目文件夹，在空文件夹里会被拒绝。
    """
    with tempfile.TemporaryDirectory() as empty:
        try:
            return tuple(call(empty, "info", wait=15, token=False)["operations"])
        except (ClassroomError, KeyError, TypeError):
            return ()


def confirmed(question):
    try:
        return input(question + " 输入 y 继续，其他取消：").strip().lower() == "y"
    except EOFError:
        return False


class Answer(ClassroomError):
    """算砚说没有做成。code 见算砚的 docs/api.md，answer 是完整的回答。"""

    def __init__(self, answer):
        super().__init__("算砚：" + str(answer.get("message") or "没有说明原因"))
        self.code, self.answer = answer.get("error"), answer


def call(root, name, request=None, wait=None, token=True):
    """调用算砚的对外接口。-> 回答；没有做成就抛出 Answer。

    发布可能要几分钟，批量验题可能要几十分钟，中途停掉会只做一半，所以 wait 默认不限时。
    设了环境变量 AHO_API_TOKEN 时，只能做那枚令牌允许的事。token=False 时不带令牌。
    """
    if not Path(root).is_dir():
        raise ClassroomError(f"没有文件夹 {root}")
    argv = [*command(), "api", name, "--root", str(Path(root).resolve())]
    try:
        # 密码在标准输入里传过去，不放进命令参数
        r = subprocess.run(argv, input=json.dumps(request or {}).encode(), capture_output=True, timeout=wait,
                           creationflags=HIDE, env=environment(token=token))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ClassroomError(f"算砚没有正常运行：{type(e).__name__}") from None
    if r.returncode == 2 and not r.stdout.strip():
        raise ClassroomError(f"算砚的版本太旧，没有这个功能。请更新：{INSTALL}")
    try:
        answer = json.loads(r.stdout.decode("utf-8", "replace"))
        done = answer["ok"]
    except (ValueError, KeyError, TypeError):
        raise ClassroomError("看不懂算砚的回答：" + (r.stderr.decode("utf-8", "replace").strip()[-300:] or "没有说明原因")) from None
    if not done:
        raise Answer(answer)
    return answer


def connection(root, name):
    """-> 算砚里的一个站点连接"""
    found = call(root, "connections")["connections"]
    for c in found:
        if c["id"] == name:
            return c
    raise ClassroomError(f"算砚里没有站点连接 {name}。已有：{'、'.join(c['id'] for c in found) or '无'}。"
                         "用 python -m algotrace algohone open <题目文件夹> 打开算砚，在「OJ」页添加")


def sign_in(link):
    """算砚没有保存登录时，在这里输入。只在这一次运行里交给算砚，算迹不保存。"""
    token = link["oj"] == "syncoj"
    what = "算衡的访问令牌" if token else f"{link['name']} 上 {link['user'] or '这个连接'} 的密码"
    try:
        text = getpass.getpass(f"{what}（输入时不显示，只交给算砚登录）：")
    except EOFError:
        text = ""
    if not text:
        raise ClassroomError("没有输入，什么都没有发送。")
    return {"token" if token else "password": text}


def signed(root, name, request, link):
    """调用要登录的接口，需要时在这里输入密码。-> (回答, 带上登录的要求)"""
    if not link["signedIn"]:
        request = {**request, "login": sign_in(link)}
    try:
        return call(root, name, request), request
    except Answer as e:
        if e.code != "login" or "login" in request:
            raise
    request = {**request, "login": sign_in(link)}       # 保存的登录已经失效
    return call(root, name, request), request


def spot(text):
    """位置的编号：HOJ 的团队和算衡的场次是数字，Hydro 的域是文字。"""
    return int(text) if text and re.fullmatch(r"\d+", text) else text


def sites(root, where=None):
    """列出站点连接；where 有值时，列出它里面可以发布到的位置。"""
    if where:
        link = connection(root, where)
        found = signed(root, "places", {"connection": where}, link)[0]["places"]
        for x in found:
            print(f"{x['id']}：{x['name']}")
        if not found:
            print("这个站点没有可以选择的位置，发布时不用写 --place。")
        return
    found = call(root, "connections")["connections"]
    for c in found:
        print(f"{c['id']}：{c['oj']}，{c['base']}，{c['user'] or '没有用户名'}，{'已保存登录' if c['signedIn'] else '还没有登录'}")
    if not found:
        print("还没有站点连接。用 algohone open 打开算砚，在「OJ」页添加。")


CHANGE = {"create": "新建", "update": "更新", "same": "和线上一致，不用发布", "blocked": "不能发布"}
NEEDS = {"overwrite": "会覆盖场次里同名的题目", "running": "场次正在进行"}


def describe(shown):
    """发布的预演 -> 给教师看的几行字"""
    lines = []
    for x in shown["items"]:
        lines.append(f"  {x['problem']}：{CHANGE.get(x['change'], x['change'])}"
                     + (f"，题号 {x['pid']}" if x["pid"] else "，题号由 OJ 决定" if x["change"] == "create" else "")
                     + (f"（{x['message']}）" if x["change"] == "blocked" else ""))
        changes = x.get("changes", [])
        lines += [f"    {t}" for t in (*changes[:8], *([f"还有 {len(changes) - 8} 处改动"] if len(changes) > 8 else []), *x.get("warnings", []))]
    return lines + [f"  注意：{NEEDS.get(n, n)}" for n in shown.get("needs", [])] + [f"  {n}" for n in shown.get("notes", [])]


def title(link, shown):
    place = (shown.get("place") or {}).get("name") or (shown.get("place") or {}).get("id")
    return f"{link['name']}（{link['base']}）{f'的「{place}」' if place else ''}"


def publish(root, dirs, site, place=None, ask=confirmed):
    """先全部预演，教师确认后再发布。-> 是否发布了"""
    link = connection(root, site)
    request = {"connection": site, "problems": list(dirs), **({"place": spot(place)} if place else {})}
    try:
        shown, request = signed(root, "publish", request, link)
    except Answer as e:
        if e.code == "blocked" and e.answer.get("items"):
            print("\n".join(describe(e.answer)))
            raise ClassroomError("有题目不能发布，什么都没有发送。") from None
        raise
    print(f"要发布到 {title(link, shown)}：")
    print("\n".join(describe(shown)))
    if not shown["confirm"]:
        print(shown["message"])
        return False
    if not ask("预演通过，还没有改动 OJ。新建的题目会先隐藏。现在发布吗？"):
        print("已取消，没有发布。")
        return False
    try:
        done = call(root, "publish", {**request, "confirm": shown["confirm"], **({"accept": shown["needs"]} if shown.get("needs") else {})})
    except Answer as e:
        if e.answer.get("stage") == "done":
            print("\n".join(f"  {x['problem']}：{'没有执行' if x['status'] == 'not-run' else x['message']}" for x in e.answer.get("items", [])))
            raise ClassroomError("没有全部发布成功，已经发布的不会撤回。处理后再运行一次，只会发布剩下的。") from None
        raise
    for x in done["items"]:
        print(f"  {x['problem']}：{'不用发布' if x['status'] == 'same' else '已发布'}{'，题号 ' + str(x['pid']) if x['pid'] else ''}")
    print(done["message"])
    return True


def contest(root, name, site, start, hours, rule, place=None, ask=confirmed):
    """把算砚里的比赛计划建成 OJ 上的比赛。-> 是否创建了"""
    try:
        when = datetime.strptime(start, "%Y-%m-%dT%H:%M")
    except ValueError:
        raise ClassroomError("开始时间请写成 2027-03-01T08:30") from None
    if when <= datetime.now():
        raise ClassroomError("开始时间已经过了。")
    plans = [c for c in call(root, "contests")["contests"] if name in (c["id"], c["title"])]
    if len(plans) != 1:
        raise ClassroomError(f"有 {len(plans)} 个比赛计划叫“{name}”，请改用编号" if plans else f"算砚里没有比赛计划“{name}”")
    link = connection(root, site)
    if rule not in link["rules"]:
        raise ClassroomError(f"这个站点可以创建的赛制：{'、'.join(link['rules'])}" if link["rules"] else "这个站点不能由算砚创建比赛。")
    shown, request = signed(root, "create-contest", {
        "connection": site, "contest": plans[0]["id"], "start": start, "hours": hours, "rule": rule,
        **({"place": spot(place)} if place else {})}, link)
    print(f"要在 {title(link, shown)} 创建比赛「{shown['title']}」：")
    print(f"  {when:%Y-%m-%d %H:%M} 开始，{hours:g} 小时，{rule.upper()} 赛制，{len(shown['problems'])} 道题：")
    for p in shown["problems"]:
        print(f"  {p['pid']} {p['problem']}{'' if p['published'] else '（没有发布记录，请确认它已经在 OJ 上）'}")
    if not ask("预演通过，还没有改动 OJ。现在创建吗？"):
        print("已取消，没有创建。")
        return False
    done = call(root, "create-contest", {**request, "confirm": shown["confirm"]})
    print(done["message"])
    return True


def show(root):
    """在浏览器里打开算砚，直到教师按 Ctrl+C。"""
    with Service(root) as s:
        webbrowser.open(s.url)
        print("已在浏览器里打开算砚。用完后在这里按 Ctrl+C 关闭。", flush=True)
        try:
            while s.process.poll() is None:
                time.sleep(0.5)
        except KeyboardInterrupt:
            print("已关闭。")


ACTIONS = ("open", "sites", "publish", "contest")


def add_commands(sub):
    for name, text in (("open", "在浏览器里打开算砚"), ("sites", "查看算砚里的站点连接"), ("publish", "请算砚把题目发布到 OJ"),
                       ("contest", "请算砚按比赛计划在 OJ 上创建比赛")):
        s = sub.add_parser(name, help=text, description=text)
        s.add_argument("problems", help="算砚存放题目的文件夹")
    sub.choices["sites"].add_argument("--places", metavar="名称", help="列出这个站点连接里可以发布到的位置，例如 HOJ 的团队")
    sub.choices["publish"].add_argument("dirs", nargs="+", metavar="题目", help="题目在文件夹里的位置，例如 贪心/apple")
    s = sub.choices["contest"]
    s.add_argument("plan", help="算砚比赛计划的标题或编号")
    s.add_argument("--start", required=True, help="开始时间，例如 2027-03-01T08:30")
    s.add_argument("--hours", required=True, type=float, help="时长，单位小时")
    s.add_argument("--rule", required=True, choices=RULES, help="赛制")
    for name in ("publish", "contest"):
        sub.choices[name].add_argument("--site", required=True, help="站点连接的名称，用 sites 查看")
        sub.choices[name].add_argument("--place", metavar="编号", help="HOJ 的团队、Hydro 的域，用 sites --places 查看；不写就是全站")


def run(args):
    if args.action == "open":
        return show(args.problems)
    if args.action == "sites":
        return sites(args.problems, args.places)
    try:
        if args.action == "publish":
            return publish(args.problems, args.dirs, args.site, args.place)
        return contest(args.problems, args.plan, args.site, args.start, args.hours, args.rule, args.place)
    except KeyboardInterrupt:
        raise ClassroomError("已中断。如果已经开始发布，请到 OJ 上看一下做到了哪一步。") from None
