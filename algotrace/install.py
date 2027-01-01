"""python -m algotrace install|uninstall|agents：把算迹的 MCP 服务和技能装到各 Agent 平台。

平台和配置位置与算砚相同。只更新或删除自己写入的内容；来源不明的同名技能或服务不改动；配置文件无法解析时不修改，给出需要手动加入的内容。
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from . import __version__

NAME, MARKER = "algotrace", ".algotrace-install.json"
SKILL = Path(__file__).with_name("skills") / NAME
SHARED = ".agents/skills"
TIMEOUT = 300       # Codex 默认 60 秒就放弃，编译和对拍可能更久
# 平台 -> 名称、命令、技能位置、用户级配置、项目级配置
AGENTS = {
    "claude": ("Claude Code", ("claude",), ".claude/skills", (".claude.json", "claude"), (".mcp.json", "servers")),
    "codex": ("OpenAI Codex", ("codex",), SHARED, (".codex/config.toml", "toml"), (".codex/config.toml", "toml")),
    "cursor": ("Cursor", ("cursor-agent", "cursor"), SHARED, (".cursor/mcp.json", "servers"), (".cursor/mcp.json", "servers")),
    "gemini": ("Gemini CLI", ("gemini",), SHARED, (".gemini/settings.json", "servers"), (".gemini/settings.json", "servers")),
    "copilot": ("GitHub Copilot", ("copilot",), SHARED, (".copilot/mcp-config.json", "copilot"), (".mcp.json", "servers")),
    "opencode": ("OpenCode", ("opencode",), SHARED, (".config/opencode/opencode.json", "opencode"), ("opencode.json", "opencode")),
}
SECTION = re.compile(rf"\n*# >>> {NAME}\n.*?# <<< {NAME}\n?", re.S)


class InstallError(Exception):
    pass


def launch(root):
    return [sys.executable, str(Path(__file__).with_name("start.py").resolve()), "mcp", "--root", str(Path(root).resolve())]


def entry(kind, command):
    if kind == "opencode":
        return {"type": "local", "command": command, "enabled": True}
    return {**({"type": "local"} if kind == "copilot" else {}), "command": command[0], "args": command[1:],
            **({"tools": ["*"]} if kind == "copilot" else {})}


def toml(command):
    quote = lambda x: json.dumps(x, ensure_ascii=False)  # noqa: E731  这些值在 JSON 和 TOML 中写法相同
    return (f"# >>> {NAME}\n[mcp_servers.{NAME}]\ncommand = {quote(command[0])}\nargs = {quote(command[1:])}\n"
            f"tool_timeout_sec = {TIMEOUT}\n# <<< {NAME}\n")


def ours(found):
    """一条服务记录是否由算迹写入。"""
    if not isinstance(found, dict):
        return False
    parts = found.get("command")
    parts = parts if isinstance(parts, list) else [parts, *(found.get("args") or [])]
    return any(isinstance(x, str) and re.search(r"algotrace[\\/]start\.py$", x) for x in parts)


def write(path, text):
    """写完再换名，不会留下半个文件；是链接时改它指向的文件，并保留原来的权限。"""
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".algotrace-part")
    try:
        part.write_bytes(text.encode())
        if path.exists():
            shutil.copymode(path, part)
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


class Config:
    """一个平台的 MCP 配置中算迹的那一条。"""

    def __init__(self, base, file, kind):
        self.path, self.kind = base / file, kind
        if kind == "opencode" and not self.path.exists() and self.path.with_suffix(".jsonc").exists():
            self.path = self.path.with_suffix(".jsonc")
        self.key = "mcp" if kind == "opencode" else "mcpServers"
        self.text = self.path.read_text("utf-8-sig") if self.path.exists() else ""
        self.data = None

    def load(self):
        try:
            self.data = json.loads(self.text) if self.text.strip() else {}
        except ValueError:
            self.data = None
        if not isinstance(self.data, dict) or not isinstance(self.data.get(self.key, {}), dict):
            raise InstallError(f"无法解析 {self.path}，未作修改")
        return self.data.get(self.key, {})

    def state(self):
        """-> none 没有，ours 由算迹写入，other 是来源不明的同名服务"""
        if self.kind == "toml":
            rest = SECTION.sub("\n", self.text)
            if re.search(rf"""^\s*\[\s*mcp_servers\s*\.\s*["']?{NAME}["']?\s*[\].]""", rest, re.M):
                return "other"
            return "ours" if rest != self.text else "none"
        found = self.load()
        return "none" if NAME not in found else "ours" if ours(found[NAME]) else "other"

    def put(self, command):
        if self.kind == "claude":
            if self.state() != "none":
                claude("mcp", "remove", "--scope", "user", NAME)
            return claude("mcp", "add", "--scope", "user", NAME, "--", *command)
        if self.kind == "toml":
            rest = SECTION.sub("\n", self.text).rstrip()
            return write(self.path, (rest + "\n\n" if rest else "") + toml(command))
        self.save({**self.load(), NAME: entry(self.kind, command)})

    def drop(self):
        if self.kind == "claude":
            return claude("mcp", "remove", "--scope", "user", NAME)
        if self.kind == "toml":
            rest = SECTION.sub("\n", self.text).strip()
            return write(self.path, rest + "\n" if rest else "")
        self.save({k: v for k, v in self.load().items() if k != NAME})

    def save(self, servers):
        data = {**self.data, self.key: servers}
        if not servers:
            del data[self.key]
        m = re.search(r'^([ \t]+)"', self.text, re.M)
        write(self.path, json.dumps(data, ensure_ascii=False, indent=m[1] if m else 2) + "\n")

    def manual(self, command):
        if self.kind == "toml":
            return toml(command)
        return json.dumps({self.key: {NAME: entry(self.kind, command)}}, ensure_ascii=False, indent=2)


def claude(*args):
    """用户级配置与 Claude Code 的运行状态在同一个文件里，由它自己的命令修改才安全。"""
    exe = shutil.which("claude")
    shown = "claude " + " ".join(f'"{a}"' if re.search(r"\s", a) else a for a in args)
    if not exe:
        raise InstallError(f"未找到 claude 命令。请在可以运行 Claude Code 的终端中运行：{shown}")
    try:
        p = subprocess.run([exe, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise InstallError(f"无法运行 claude 命令：{e}") from None
    if p.returncode:
        raise InstallError(f"claude 命令运行失败：{p.stdout.decode('utf-8', 'replace').strip()[:300]}")


def skill_state(path):
    if not path.exists() and not path.is_symlink():
        return "none"
    return "ours" if (path / MARKER).is_file() else "other"


def put_skill(path):
    """先完整写到旁边，再替换。"""
    part, old = path.with_name(f".{NAME}.part"), path.with_name(f".{NAME}.old")
    for x in (part, old):
        shutil.rmtree(x, ignore_errors=True)
    part.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SKILL, part, ignore=shutil.ignore_patterns("__pycache__"))
    (part / MARKER).write_text(json.dumps({"version": __version__}), "utf-8")
    if path.exists():
        os.replace(path, old)
    try:
        os.replace(part, path)
    except OSError:
        if old.exists():
            os.replace(old, path)
        raise
    shutil.rmtree(old, ignore_errors=True)


def places(agent, home, project):
    label, _, skills, user, local = AGENTS[agent]
    base = project or home
    return label, base / skills / NAME, Config(base, *(local if project else user))


def install(agents, root, home, project=None, dry=False, force=False, say=print):
    """先检查全部平台，有一处不能写就都不写。"""
    command, plan, bad = launch(root), [], []
    for agent in agents:
        label, skill, config = places(agent, home, project)
        try:
            if config.state() == "other" and not force:
                bad.append(f"{label}：{config.path} 中已有来源不明的同名服务，未作修改。确认可以覆盖时，加上 --force。")
        except InstallError as e:
            bad.append(f"{label}：{e}。请手动加入：\n{config.manual(command)}")
        if skill_state(skill) == "other" and not force:
            bad.append(f"{label}：{skill} 已存在，且不是由算迹安装，未作修改。确认可以覆盖时，加上 --force。")
        if config.kind == "claude" and not shutil.which("claude"):
            bad.append(f"{label}：未找到 claude 命令。")
        plan.append((label, skill, agent))
    if bad:
        raise InstallError("未安装。\n" + "\n".join(bad))
    for label, skill, agent in plan:
        config = places(agent, home, project)[2]        # 两个平台可能共用一个文件，写之前重新读
        say(f"{label}：{'将写入' if dry else '写入'}技能 {skill}，MCP 配置 {config.path}")
        if not dry:
            put_skill(skill)
            config.put(command)
    if not dry:
        say("安装完成。请重新启动以上平台，然后输入“用算迹讲评……”。")


def uninstall(agents, home, project=None, dry=False, say=print):
    kept = set()
    for other in set(AGENTS) - set(agents):     # 共用的技能，还有平台在用就留下
        try:
            _, skill, config = places(other, home, project)
            if config.state() == "ours":
                kept.add(skill)
        except InstallError:
            pass
    for agent in agents:
        label, skill, config = places(agent, home, project)
        try:
            state = config.state()
        except InstallError as e:
            say(f"{label}：{e}")
            continue
        found = []
        if state == "ours":
            found.append(f"MCP 配置 {config.path}")
        if skill_state(skill) == "ours" and skill not in kept:
            found.append(f"技能 {skill}")
        say(f"{label}：" + (f"{'将移除' if dry else '移除'}" + "，".join(found) if found else "未安装"))
        if not dry:
            if state == "ours":
                config.drop()
            if len(found) > (state == "ours"):
                shutil.rmtree(skill)


def status(home, project=None):
    out = []
    for agent in AGENTS:
        label, skill, config = places(agent, home, project)
        try:
            state = config.state()
        except InstallError:
            state = "bad"
        mcp = {"none": "未安装", "ours": "已安装", "other": "有来源不明的同名服务", "bad": "配置文件无法解析"}[state]
        out.append((agent, label, any(shutil.which(c) for c in AGENTS[agent][1]), mcp, skill_state(skill) == "ours"))
    return out


def main(do, argv):
    ap = argparse.ArgumentParser(prog="algotrace " + do, description="在 Agent 平台中安装或移除算迹的 MCP 服务和技能，用法见 docs/agents.md")
    ap.add_argument("--project", help="仅在该项目文件夹中安装，默认对当前用户安装")
    if do != "agents":
        ap.add_argument("--agent", help=f"平台，用逗号分隔：{','.join(AGENTS)}。" + ("默认为本机已有的平台" if do == "install" else "默认为全部平台"))
        ap.add_argument("--dry-run", action="store_true", help="仅显示将要修改的内容")
    if do == "install":
        ap.add_argument("--root", default="data", help="存放比赛的文件夹，默认 data")
        ap.add_argument("--force", action="store_true", help="覆盖来源不明的同名技能和服务")
    args = ap.parse_args(argv)
    home, project = Path.home(), Path(args.project).resolve() if args.project else None
    try:
        if project and not project.is_dir():
            raise InstallError(f"未找到文件夹 {project}")
        if do == "agents":
            for agent, label, here, mcp, skill in status(home, project):
                print(f"{agent}（{label}）：{'本机已安装该平台' if here else '未检测到该平台'}，MCP 服务{mcp}，技能{'已安装' if skill else '未安装'}")
            return
        picked = [x.strip() for x in args.agent.split(",")] if args.agent else (
            [a for a, _, here, _, _ in status(home, project) if here] if do == "install" else list(AGENTS))
        if set(picked) - set(AGENTS):
            raise InstallError(f"不支持的平台：{'、'.join(sorted(set(picked) - set(AGENTS)))}。可选：{'、'.join(AGENTS)}")
        if not picked:
            raise InstallError(f"未检测到支持的平台。请用 --agent 指定：{'、'.join(AGENTS)}")
        if do == "install":
            if not Path(args.root).is_dir():
                raise InstallError(f"未找到文件夹 {args.root}，请先取得一场比赛，或用 --root 指定。")
            install(picked, args.root, home, project, args.dry_run, args.force)
        else:
            uninstall(picked, home, project, args.dry_run)
    except (InstallError, OSError) as e:
        sys.exit(f"[错误] {e}")
