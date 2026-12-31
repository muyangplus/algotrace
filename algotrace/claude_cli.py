"""用本机已登录的 Claude Code 提问。

只调用用户自己装好的 claude 命令，不读取也不保存登录信息。
关掉全部工具和个人配置：它只能看到我们给的文字，不能读文件、不能执行命令。
"""
import json
import os
import shutil
import subprocess
import tempfile
import threading


class ClaudeError(Exception):
    pass


def ask(system, prompt, on_text=lambda s: None, model="opus", effort="medium", timeout=300):
    """-> (全文, 用量)。文字一边生成一边交给 on_text。"""
    exe = shutil.which("claude")
    if not exe:
        raise ClaudeError("没有找到 claude 命令。请先安装 Claude Code 并登录。")
    # 有 API 密钥时 Claude Code 会改用密钥计费，这里明确只用已登录的账号
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    argv = [exe, "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
            "--model", model, "--effort", effort, "--tools", "", "--safe-mode", "--strict-mcp-config",
            "--no-session-persistence", "--system-prompt", system]
    with tempfile.TemporaryDirectory() as empty, tempfile.TemporaryFile() as err:
        p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=err, cwd=empty, env=env,
                             creationflags=0x08000000 if os.name == "nt" else 0)
        timer = threading.Timer(timeout, p.kill)
        timer.start()
        parts, last = [], None
        try:
            p.stdin.write(prompt.encode())
            p.stdin.close()
            for line in p.stdout:
                try:
                    m = json.loads(line)
                except ValueError:
                    continue
                if m.get("type") == "stream_event":
                    delta = m["event"].get("delta") or {}
                    if delta.get("type") == "text_delta":
                        parts.append(delta["text"])
                        on_text(delta["text"])
                elif m.get("type") == "result":
                    last = m
            p.wait()
        finally:
            timer.cancel()
            if p.poll() is None:
                p.kill()
            p.stdout.close()
        if last is None:
            err.seek(0)
            raise ClaudeError("Claude 没有返回结果：" + (err.read().decode("utf-8", "replace").strip()[-300:] or "超时或中途退出"))
    if last.get("is_error"):
        raise ClaudeError("Claude 返回错误：" + str(last.get("result"))[:300])
    return "".join(parts) or last.get("result") or "", {"ms": last.get("duration_ms"), "usd": last.get("total_cost_usd"),
                                                        "tokens": (last.get("usage") or {}).get("output_tokens")}
