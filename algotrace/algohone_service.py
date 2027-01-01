"""找到本机安装的算砚，并通过它的面板服务发布题目、创建比赛。

算迹不直接改 OJ 上的内容：这里只把要做的事交给算砚，由它预演、登录和写入。
用到时才启动算砚的面板服务，只在本机可访问，用完就停。密码只转给算砚，算迹不保存。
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
import threading
import time
from datetime import datetime
from pathlib import Path

from . import algohone_install
from .algohone_install import HIDE
from .classroom import ClassroomError

INSTALL = "python -m algotrace plugins install algohone"
# 算砚能创建比赛的站点和赛制
KINDS = ("hydro", "hoj", "domjudge", "qduoj", "uoj")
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


def environment(origin=None):
    """运行算砚用的环境变量。"""
    env = dict(os.environ)
    # 算砚的脚本要用 Python。Windows 上的 python 命令可能只是应用商店的占位，所以告诉它用正在运行算迹的这一个
    env.setdefault("AHO_PYTHON", sys.executable)
    if algohone_install.current():
        env["AHO_NO_UPDATE"] = "1"      # 这一份由算迹更新
    if origin:
        env["AHO_EMBED_ORIGIN"] = origin
    return env


class Service:
    """算砚的面板服务。with Service(题目文件夹) as s: s.act("publish", ...)"""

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
        response, _ = self._send("GET", found[2])
        self.cookie = (response.getheader("set-cookie") or "").split(";")[0]
        if not self.cookie:
            raise ClassroomError("连接不上算砚，可能是版本不同。请更新算砚后重试。")

    def _allows(self, origin):
        """算砚是否允许这个来源嵌入它的页面。旧版本一律不允许，这时用新窗口打开 url。"""
        response, _ = self._send("GET", "/")
        rule = re.search(r"frame-ancestors([^;]*)", response.getheader("content-security-policy") or "")
        return bool(rule) and origin in rule[1].split() and not response.getheader("x-frame-options")

    def _send(self, method, path, body=None):
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=180)
        try:
            link.request(method, path, None if body is None else json.dumps(body).encode(), {
                "Cookie": self.cookie, "Content-Type": "application/json", "Origin": f"http://127.0.0.1:{self.port}"})
            response = link.getresponse()
            return response, response.read()
        except (OSError, http.client.HTTPException) as e:
            raise ClassroomError(f"和算砚的连接断开了：{e}") from None
        finally:
            link.close()

    def _call(self, method, path, body=None):
        _, text = self._send(method, "/algohone/api/" + path, body)
        try:
            answer = json.loads(text)
            if answer["ok"]:
                return answer["value"]
            error = answer.get("error")
        except (ValueError, KeyError, TypeError):
            raise ClassroomError("看不懂算砚的回答，可能是版本不同。请更新算砚后重试。") from None
        raise ClassroomError("算砚：" + str(error.get("message") if isinstance(error, dict) else error))

    def get(self, path):
        return self._call("GET", path)

    def act(self, kind, **rest):
        """-> 算砚的结果；没有做成就报错。"""
        answer = self._call("POST", "action", {"kind": kind, **{k: v for k, v in rest.items() if v is not None}})
        if not answer.get("ok"):
            raise ClassroomError("算砚：" + str(answer.get("message") or "没有做成"))
        return answer

    def wait(self, say=print, pause=0.5):
        """等后台的发布做完。-> 最后的说明"""
        last = None
        while True:
            job = self.get("publish") or {}
            if job.get("status") != "running":
                break
            if job.get("message") != last:
                last = job.get("message")
                say(f"  {job.get('step')}/{job.get('steps')} {last}")
            time.sleep(pause)
        if job.get("status") != "ok":
            raise ClassroomError("算砚：" + str(job.get("message") or "没有做成"))
        return job["message"]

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


def connection(service, name):
    """-> 算砚里的一个站点连接，以及它是否已有登录。"""
    state = service.get("state")
    profiles = {p["id"]: p for p in state["oj"]["profiles"]}
    if name not in profiles:
        raise ClassroomError(f"算砚里没有站点连接 {name}。已有：{'、'.join(profiles) or '无'}。用 sites --add 添加")
    return profiles[name], bool((state["credentials"].get(name) or {}).get("configured"))


def sign_in(service, profile, ready):
    """算砚没有保存登录时，在这里输入密码，由算砚登录。算砚只在这次运行中记住它。"""
    if ready:
        return
    if not profile.get("user"):
        raise ClassroomError(f"站点连接 {profile['id']} 没有用户名，请在算砚的面板里登录。")
    try:
        password = getpass.getpass(f"{profile['name'] or profile['id']} 上 {profile['user']} 的密码（输入时不显示，只交给算砚登录）：")
    except EOFError:
        password = ""
    if not password:
        raise ClassroomError("没有输入密码，什么都没有发送。")
    print(service.act("oj-sign-in", id=profile["id"], password=password)["message"])


def confirmed(question):
    try:
        return input(question + " 输入 y 继续，其他取消：").strip().lower() == "y"
    except EOFError:
        return False


def sites(service, add=None, kind=None, base=None, user=None):
    if add:
        if any(p["id"] == add for p in service.get("state")["oj"]["profiles"]):
            raise ClassroomError(f"已经有站点连接 {add}，要修改请在算砚的面板里改。")
        if not kind or not base:
            raise ClassroomError("添加站点连接要写 --kind 和 --base")
        service.act("oj-save", profile={"id": add, "kind": kind, "name": add, "base": base.rstrip("/"),
                                        "user": user or "", "credentialEnv": ""})
    state = service.get("state")
    for p in state["oj"]["profiles"]:
        ready = (state["credentials"].get(p["id"]) or {}).get("configured")
        print(f"{p['id']}：{p['kind']}，{p['base']}，{p.get('user') or '没有用户名'}，{'已保存登录' if ready else '还没有登录'}")
    if not state["oj"]["profiles"]:
        print("还没有站点连接。用 --add 添加。")


def team(number):
    return {"id": number, "name": f"团队 {number}"} if number else None


def publish(service, dirs, site, pids=(), visible=False, group=None, ask=confirmed):
    """先全部预演，教师确认后再逐题发布。-> 是否发布了"""
    if pids and len(pids) != len(dirs):
        raise ClassroomError("--pid 要和题目一样多，顺序相同")
    profile, ready = connection(service, site)
    jobs = [{"dir": d, "profileId": site, "pid": pid, "hidden": not visible, "team": team(group)}
            for d, pid in zip(dirs, pids or [None] * len(dirs))]
    print(f"要发布到 {profile['name'] or site}（{profile['base']}）{f'的团队 {group}' if group else ''}：")
    for job in jobs:
        service.act("publish", **job)
        print(f"  {job['dir']}，题号{' ' + job['pid'] if job['pid'] else '由算砚决定'}，{'公开' if visible else '先隐藏'}")
    if not ask("预演通过，还没有发送任何内容。现在发布吗？"):
        print("已取消，没有发布。")
        return False
    sign_in(service, profile, ready)
    for n, job in enumerate(jobs):
        print(f"正在发布 {job['dir']}")
        try:
            service.act("publish", **job, dryRun=False)
            print("  " + service.wait())
        except ClassroomError as e:
            before = f"前面的 {n} 道已经发布，" if n else ""
            raise ClassroomError(f"{e}\n{job['dir']} 没有发布完成，{before}后面的没有开始。") from None
    return True


def contest(service, name, site, start, hours, rule, group=None, ask=confirmed):
    """把算砚里的比赛计划建成 OJ 上的比赛。-> 是否创建了"""
    plans = [c for c in service.get("state")["contests"] if name in (c["id"], c["title"])]
    if len(plans) != 1:
        raise ClassroomError(f"有 {len(plans)} 个比赛计划叫“{name}”，请改用编号" if plans else f"算砚里没有比赛计划“{name}”")
    plan = plans[0]
    try:
        when = datetime.strptime(start, "%Y-%m-%dT%H:%M")
    except ValueError:
        raise ClassroomError("开始时间请写成 2027-03-01T08:30") from None
    if when <= datetime.now():
        raise ClassroomError("开始时间已经过了。")
    profile, ready = connection(service, site)
    job = {"id": plan["id"], "profileId": site, "start": start, "durationHours": hours, "rule": rule, "team": team(group)}
    service.act("contest-publish", **job)
    print(f"要在 {profile['name'] or site}（{profile['base']}）{f'的团队 {group} ' if group else ''}创建比赛「{plan['title']}」：")
    print(f"  {when:%Y-%m-%d %H:%M} 开始，{hours:g} 小时，{rule.upper()} 赛制，{len(plan['problems'])} 道题：{'、'.join(plan['problems'])}")
    if not ask("预演通过，还没有发送任何内容。现在创建吗？"):
        print("已取消，没有创建。")
        return False
    sign_in(service, profile, ready)
    service.act("contest-publish", **job, dryRun=False)
    print(service.wait())
    return True


ACTIONS = ("sites", "publish", "contest")


def add_commands(sub):
    for name, text in (("sites", "查看或添加算砚里的站点连接"), ("publish", "请算砚把题目发布到 OJ"),
                       ("contest", "请算砚按比赛计划在 OJ 上创建比赛")):
        s = sub.add_parser(name, help=text, description=text)
        s.add_argument("problems", help="算砚存放题目的文件夹")
    s = sub.choices["sites"]
    s.add_argument("--add", metavar="名称", help="添加一个站点连接，名称自己定，例如 school")
    s.add_argument("--kind", choices=KINDS)
    s.add_argument("--base", help="站点网址")
    s.add_argument("--user", help="登录的用户名")
    s = sub.choices["publish"]
    s.add_argument("dirs", nargs="+", metavar="题目", help="题目在文件夹里的位置，例如 贪心/apple")
    s.add_argument("--pid", action="append", default=[], help="题号，有几道题就写几次；不写由算砚决定")
    s.add_argument("--visible", action="store_true", help="发布后就公开；默认先隐藏")
    s = sub.choices["contest"]
    s.add_argument("plan", help="算砚比赛计划的标题或编号")
    s.add_argument("--start", required=True, help="开始时间，例如 2027-03-01T08:30")
    s.add_argument("--hours", required=True, type=float, help="时长，单位小时")
    s.add_argument("--rule", required=True, choices=RULES, help="赛制")
    for name in ("publish", "contest"):
        sub.choices[name].add_argument("--site", required=True, help="站点连接的名称，用 sites 查看")
        sub.choices[name].add_argument("--team", type=int, metavar="编号", help="HOJ 的团队编号；不写就是全站")


def run(args):
    with Service(args.problems) as s:
        if args.action == "sites":
            return sites(s, args.add, args.kind, args.base, args.user)
        try:
            if args.action == "publish":
                return publish(s, args.dirs, args.site, args.pid, args.visible, args.team)
            return contest(s, args.plan, args.site, args.start, args.hours, args.rule, args.team)
        except KeyboardInterrupt:
            raise ClassroomError("已中断。如果已经开始发布，请到 OJ 上看一下做到了哪一步。") from None
