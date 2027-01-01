"""各家的模型 API，以及 OpenAI 兼容接口的调用：填写接口地址、密钥和模型名称即可使用。仅使用标准库。

密钥只放在内存里，或由环境变量提供，不写进文件和日志。不跟随重定向，避免密钥和代码被转给别的地址。
"""
import json
import re
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

from . import __version__
from .claude_cli import ModelError

LOCAL = ("localhost", "127.0.0.1", "::1")
# effort 表示接口接受 reasoning_effort。模型名称经常变化，不在这里列出，由使用者从接口返回的清单中选择。
PRESETS = {
    "claude": {"label": "Claude", "base": "https://api.anthropic.com", "env": "ANTHROPIC_API_KEY"},      # 接口格式不同，由 claude_api.py 调用
    "deepseek": {"label": "DeepSeek", "base": "https://api.deepseek.com", "env": "DEEPSEEK_API_KEY"},
    "qwen": {"label": "阿里云百炼（通义千问）", "base": "https://dashscope.aliyuncs.com/compatible-mode/v1", "env": "DASHSCOPE_API_KEY"},
    "kimi": {"label": "Kimi", "base": "https://api.moonshot.cn/v1", "env": "MOONSHOT_API_KEY"},
    "glm": {"label": "智谱 GLM", "base": "https://open.bigmodel.cn/api/paas/v4", "env": "ZAI_API_KEY"},
    "siliconflow": {"label": "硅基流动", "base": "https://api.siliconflow.cn/v1", "env": "SILICONFLOW_API_KEY"},
    "openai": {"label": "OpenAI", "base": "https://api.openai.com/v1", "env": "OPENAI_API_KEY", "effort": True},
    "gemini": {"label": "Google Gemini", "base": "https://generativelanguage.googleapis.com/v1beta/openai", "env": "GEMINI_API_KEY", "effort": True},
    "openrouter": {"label": "OpenRouter", "base": "https://openrouter.ai/api/v1", "env": "OPENROUTER_API_KEY"},
    "ollama": {"label": "本机 Ollama", "base": "http://127.0.0.1:11434/v1", "env": ""},
}
CUSTOM_ENV = "ALGOTRACE_MODEL_KEY"      # 自行填写的地址使用这个环境变量


def address(text):
    """核对并整理接口地址。"""
    text = str(text or "").strip().rstrip("/")
    text = re.sub(r"/chat/completions$", "", text)
    try:
        url = urlsplit(text)
        url.port
    except ValueError:
        raise ModelError("接口地址格式不正确。") from None
    if url.scheme not in ("http", "https") or not url.hostname or url.username or url.query or url.fragment or re.search(r"[^\x21-\x7e]", text):
        raise ModelError("接口地址格式不正确，例如 https://api.deepseek.com。")
    if url.scheme == "http" and url.hostname not in LOCAL:
        raise ModelError("接口地址须使用 https，否则密钥和代码以明文传输。仅本机地址可以使用 http。")
    return text


CLAUDE = PRESETS["claude"]["base"]


def preset_of(base):
    return next((p for p in PRESETS.values() if p["base"] == base), None)


def host(base):
    return urlsplit(base).hostname or ""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def send(base, path, key, body=None, timeout=120):
    headers = {"User-Agent": "algotrace/" + __version__, "Accept": "application/json"}
    if key:
        if re.search(r"[^\x21-\x7e]", key):
            raise ModelError("API 密钥中含有空格或中文，请重新填写。")
        headers["Authorization"] = "Bearer " + key
    if body is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(body, ensure_ascii=False).encode()
    handlers = [NoRedirect()] + ([urllib.request.ProxyHandler({})] if host(base) in LOCAL else [])
    try:
        return urllib.request.build_opener(*handlers).open(urllib.request.Request(base + path, body, headers), timeout=timeout)
    except urllib.error.HTTPError as e:
        with e:
            detail = reason(e.read(20000), key)
        raise Status(e.code, detail, host(base)) from None
    except (OSError, ValueError) as e:
        raise ModelError(f"无法连接 {host(base)}：{getattr(e, 'reason', e)}") from None


def reason(raw, key=""):
    """从错误回答中取出说明。有的接口会在说明里重复密钥，要去掉。"""
    text = raw.decode("utf-8", "replace")
    try:
        found = json.loads(text)
        found = found[0] if isinstance(found, list) and found else found
        error = found.get("error", found)
        text = error if isinstance(error, str) else str(error.get("message") or error)
    except (ValueError, AttributeError):
        text = re.sub(r"<[^>]+>|\s+", " ", text)
    return (text.replace(key, "***") if key else text).strip()[:300]


class Status(ModelError):
    def __init__(self, code, detail, where):
        self.code, self.detail = code, detail
        known = {401: "API 密钥不正确或已失效。", 402: "账户余额不足。", 403: "该密钥无权使用所选模型。",
                 404: "未找到接口或模型，请核对接口地址和模型名称。", 429: "调用过于频繁或额度不足，请稍后重试。"}
        text = known.get(code) or ("接口返回了重定向，请填写最终地址。" if 300 <= code < 400 else f"接口返回错误 {code}。")
        super().__init__(f"{where}：{text}" + (f"（{detail}）" if detail else ""))


def models(base, key=""):
    """该密钥可以使用的模型名称。有的接口不提供清单，此时由使用者填写。"""
    with send(base, "/models", key, timeout=20) as r:
        try:
            found = json.loads(r.read(5_000_000))
            names = {str(x["id"]) for x in (found if isinstance(found, list) else found["data"])}
        except (ValueError, KeyError, TypeError):
            raise ModelError(f"{host(base)} 未返回模型清单，请手动填写模型名称。") from None
    return sorted(x[7:] if x.startswith("models/") else x for x in names)


class Thinking:
    """有的模型把思考过程写在正文开头的 <think> 标签里，去掉后再显示。"""

    def __init__(self):
        self.held, self.state = "", "start"

    def feed(self, part):
        if self.state == "text":
            return part
        self.held += part
        if self.state == "start":
            head = self.held.lstrip()
            if head.startswith("<think>"):
                self.state = "think"
            elif "<think>".startswith(head):
                return ""
            else:
                self.state = "text"
                return self.held
        if "</think>" not in self.held:
            return ""
        self.state = "text"
        return self.held.split("</think>", 1)[1].lstrip()

    def rest(self):
        return self.held if self.state == "start" else ""


def asker(base, key=""):
    """-> 与 claude_cli.ask 用法相同的函数。"""
    preset = preset_of(base) or {}

    def ask(system, prompt, on_text=lambda s: None, model="", effort="medium", timeout=900):
        if not model:
            raise ModelError("请先填写模型名称。")
        if not key and host(base) not in LOCAL:
            raise ModelError(f"尚未填写 {preset.get('label') or host(base)} 的 API 密钥。")
        body = {"model": model, "stream": True,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
        if preset.get("effort"):
            body["reasoning_effort"] = effort
        begin = time.monotonic()
        try:
            r = send(base, "/chat/completions", key, body)
        except Status as e:
            if e.code != 400 or "reasoning" not in e.detail or not body.pop("reasoning_effort", None):
                raise
            r = send(base, "/chat/completions", key, body)      # 所选模型不支持思考深度
        parts, think, end, tokens = [], Thinking(), None, None

        def add(text):
            if text:
                parts.append(text)
                on_text(text)

        with r:
            try:
                for m in chunks(r):
                    if m.get("error"):
                        raise ModelError(f"{host(base)} 返回错误：{reason(json.dumps(m).encode(), key)}")
                    tokens = (m.get("usage") or {}).get("completion_tokens") or tokens
                    for c in (m.get("choices") or [])[:1]:
                        add(think.feed((c.get("delta") or c.get("message") or {}).get("content") or ""))
                        end = c.get("finish_reason") or end
                    if time.monotonic() - begin > timeout:
                        raise ModelError("模型用时过长，已停止。")
            except OSError as e:
                raise ModelError(f"与 {host(base)} 的连接中断：{e}") from None
        add(think.rest())
        if end != "stop":
            why = {"length": "达到输出长度上限", "content_filter": "被内容审核拦截", "sensitive": "被内容审核拦截", None: "连接提前结束"}.get(end, end)
            raise ModelError(f"模型未完成输出：{why}。")
        if not "".join(parts).strip():
            raise ModelError("模型未返回内容。")
        return "".join(parts), {"ms": round((time.monotonic() - begin) * 1000), "usd": None, "tokens": tokens}
    return ask


def chunks(r):
    """逐个读出流式回答。不支持流式的接口会一次返回整个 JSON。"""
    if "json" in (r.headers.get("Content-Type") or ""):
        try:
            found = json.loads(r.read(20_000_000))
        except ValueError:
            raise ModelError("接口返回的内容不是 JSON。") from None
        yield found if isinstance(found, dict) else {}
        return
    for line in r:
        line = line.strip()
        if line.startswith(b"data:") and line[5:].strip() != b"[DONE]":
            try:
                found = json.loads(line[5:])
            except ValueError:
                continue
            if isinstance(found, dict):
                yield found
