"""用本机已登录的其他 Agent 平台提问：Codex、Gemini CLI、Cursor、GitHub Copilot、OpenCode。Claude Code 见 claude_cli.py。

只调用使用者自己安装并登录的命令，不读取也不保存登录信息。题面和代码从标准输入交给它，不出现在命令行参数里。
在空文件夹里运行，并关闭它的工具：只能看到我们给的文字。各平台的关闭方法不同，有的仍可能读文件，
所以一旦发现它开始使用工具，就立即停止这次讲评。
"""
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .claude_cli import ModelError

MODEL = re.compile(r"[\w.:/@\[\]-]{0,100}")
DENY = '[[rule]]\ntoolName = "*"\ndecision = "deny"\npriority = 999\n'


def codex(exe, model, effort, folder):
    off = ("features.shell_tool=false", "features.unified_exec=false", "features.view_image=false", "web_search=disabled",
           f"model_reasoning_effort={effort}")
    return [exe, "exec", "--json", "--sandbox", "read-only", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config", "--ignore-rules",
            *(x for o in off for x in ("-c", o)), *(["--model", model] if model else []), "-"], {}


def gemini(exe, model, effort, folder):
    (folder / "deny.toml").write_text(DENY, "utf-8")
    return [exe, "--output-format", "stream-json", "--approval-mode", "default", "--skip-trust", "--policy", str(folder / "deny.toml"),
            "--extensions", "none", "--allowed-mcp-server-names", "none", *(["--model", model] if model else [])], {}


def cursor(exe, model, effort, folder):
    return [exe, "-p", "--output-format", "stream-json", "--stream-partial-output", "--mode", "ask", "--trust", "--sandbox", "enabled",
            *(["--model", model] if model else [])], {}


def copilot(exe, model, effort, folder):
    return [exe, "--output-format=json", "--no-ask-user", "--no-auto-update", "--no-custom-instructions", "--disable-builtin-mcps",
            *(f"--deny-tool={x}" for x in ("shell", "write", "read", "url", "memory")), *([f"--model={model}"] if model else [])], {}


def opencode(exe, model, effort, folder):
    config = {"permission": {"*": "deny"}, "share": "disabled", "autoupdate": False}
    return [exe, "run", "--format", "json", *(["--model", model] if model else [])], {"OPENCODE_CONFIG_CONTENT": json.dumps(config)}


# ── 各平台的输出 -> (种类, 内容)：text 是一段文字，all 是到目前为止最完整的一份正文，tool 是开始使用工具，error 是出错，tokens 是输出量 ──

def read_codex(m):
    item, kind = m.get("item") or {}, m.get("type")
    if kind in ("item.started", "item.completed") and item.get("type") in (
            "command_execution", "file_change", "mcp_tool_call", "tool_call", "function_call_output", "web_search", "collab_tool_call", "sub_agent_activity"):
        yield "tool", item.get("command") or item.get("tool") or item["type"]
    elif kind == "item.completed" and item.get("type") == "agent_message":
        yield "text", item.get("text") or ""
        yield "all", item.get("text") or ""
    elif kind == "turn.failed":
        yield "error", (m.get("error") or {}).get("message")
    elif kind == "turn.completed":
        yield "tokens", (m.get("usage") or {}).get("output_tokens")


def read_gemini(m):
    kind = m.get("type")
    if kind == "message" and m.get("role") == "assistant":
        yield "text", m.get("content") or ""
    elif kind == "tool_use":
        yield "tool", m.get("tool_name")
    elif kind == "error" and m.get("severity") == "error":
        yield "error", m.get("message")
    elif kind == "result":
        if m.get("status") == "error":
            yield "error", (m.get("error") or {}).get("message")
        yield "tokens", (m.get("stats") or {}).get("output_tokens")


def read_cursor(m):
    kind = m.get("type")
    if kind == "assistant" and "timestamp_ms" in m and "model_call_id" not in m:     # 其余的是重复的整段
        yield "text", "".join(x.get("text") or "" for x in (m.get("message") or {}).get("content") or [] if x.get("type") == "text")
    elif kind == "tool_call":
        yield "tool", next(iter(m.get("tool_call") or {}), "")
    elif kind == "result":
        yield ("error" if m.get("is_error") else "all"), m.get("result") or ""


def read_copilot(m):
    kind, data = m.get("type"), m.get("data") or {}
    if kind == "assistant.message_delta":
        yield "text", data.get("deltaContent") or ""
    elif kind == "assistant.message" and data.get("content"):
        yield "all", data["content"]
    elif kind == "tool.execution_start":
        yield "tool", data.get("toolName")
    elif kind == "session.error":
        yield "error", data.get("message")


def read_opencode(m):
    kind, part = m.get("type"), m.get("part") or {}
    if kind == "text":
        yield "text", part.get("text") or ""
    elif kind == "tool_use":
        yield "tool", part.get("tool")
    elif kind == "error":
        error = m.get("error") or m.get("message")
        yield "error", error if isinstance(error, str) else ((error or {}).get("data") or error or {}).get("message")
    elif kind == "step_finish":
        yield "tokens", (part.get("tokens") or {}).get("output")


AGENTS = {
    "codex": {"label": "OpenAI Codex", "commands": ("codex",), "to": "OpenAI", "argv": codex, "read": read_codex},
    "gemini": {"label": "Gemini CLI", "commands": ("gemini",), "to": "Google", "argv": gemini, "read": read_gemini},
    "cursor": {"label": "Cursor", "commands": ("cursor-agent",), "to": "Cursor，以及所选模型的服务商", "argv": cursor, "read": read_cursor},
    "copilot": {"label": "GitHub Copilot", "commands": ("copilot",), "to": "GitHub，以及所选模型的服务商", "argv": copilot, "read": read_copilot},
    "opencode": {"label": "OpenCode", "commands": ("opencode",), "to": "OpenCode 中所选模型的服务商", "argv": opencode, "read": read_opencode},
}


def find(name):
    return next((p for c in AGENTS[name]["commands"] if (p := shutil.which(c))), None)


def stop(p):
    """连同它启动的程序一起结束。Windows 上命令常是 .cmd，只结束它不会结束真正的程序。"""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, creationflags=0x08000000)
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except OSError:
        pass
    p.kill()


def asker(name):
    """-> 与 claude_cli.ask 用法相同的函数。"""
    spec = AGENTS[name]
    label = spec["label"]

    def ask(system, prompt, on_text=lambda s: None, model="", effort="medium", timeout=900):
        exe = find(name)
        if not exe:
            raise ModelError(f"未找到 {spec['commands'][0]} 命令。请先安装 {label} 并登录。")
        if not MODEL.fullmatch(model) or model.startswith("-"):
            raise ModelError("模型名称中有不支持的字符。")
        begin = time.monotonic()
        with tempfile.TemporaryDirectory() as empty, tempfile.TemporaryDirectory() as aside, tempfile.TemporaryFile() as err:
            argv, extra = spec["argv"](exe, model, effort, Path(aside))
            # 算迹自己的令牌和密钥不交给它
            env = {k: v for k, v in os.environ.items() if not k.startswith("ALGOTRACE_")}
            p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, cwd=empty, env={**env, **extra},
                                 **({"creationflags": 0x08000000} if os.name == "nt" else {"start_new_session": True}))
            timer = threading.Timer(timeout, stop, (p,))
            timer.start()
            parts, whole, error, tool, tokens = [], None, None, None, None
            try:
                try:
                    p.stdin.write(f"{system}\n\n仅根据以下文字回答，不使用任何工具，不读取文件，不运行命令。\n\n{prompt}".encode())
                    p.stdin.close()
                except OSError:
                    pass        # 它提前退出了，原因在后面的输出里
                for line in p.stdout:
                    try:
                        m = json.loads(line)
                    except ValueError:
                        continue
                    for kind, value in spec["read"](m) if isinstance(m, dict) else ():
                        if kind == "tool":
                            tool = str(value or "未知工具")[:80]
                            stop(p)
                        elif kind == "text" and value:
                            parts.append(value)
                            on_text(value)
                        elif kind == "all" and value:
                            whole = value
                        elif kind == "error":
                            error = str(value or "未说明原因")
                        elif kind == "tokens" and value:
                            tokens = (tokens or 0) + value
                    if tool:
                        break
                p.wait()
            finally:
                timer.cancel()
                if p.poll() is None:
                    stop(p)
                    p.wait()
                p.stdout.close()
            if tool:
                raise ModelError(f"{label} 试图使用工具（{tool}），已停止讲评。讲评只允许它阅读给出的文字；学生代码中可能含有写给模型的指令，请检查该代码。")
            text = whole or "".join(parts)
            if error or p.returncode or not text.strip():
                err.seek(0)
                detail = error or err.read().decode("utf-8", "replace").strip()[-300:] or "超时或中途退出"
                raise ModelError(f"{label} 未完成讲评：{detail[:300]}")
        return text, {"ms": round((time.monotonic() - begin) * 1000), "usd": None, "tokens": tokens}
    return ask
