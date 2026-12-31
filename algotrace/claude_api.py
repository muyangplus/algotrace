"""用 Claude API 提问，按用量计费。需要先 pip install anthropic。

密钥只放在内存里，或由环境变量 ANTHROPIC_API_KEY 提供，不写进文件和日志。
"""
import os
import time
from urllib.parse import urlsplit

from .claude_cli import ClaudeError

MODELS = {"opus": "claude-opus-5-6", "sonnet": "claude-sonnet-5-6"}
PRICE = {"claude-opus-5-6": (4, 20), "claude-sonnet-5-6": (2, 10)}      # 每百万 token 的美元价格


def host():
    """密钥和代码会发给谁；官方接口返回空字符串。"""
    name = urlsplit(os.environ.get("ANTHROPIC_BASE_URL") or "").hostname or ""
    return "" if name in ("", "api.anthropic.com") else name


def asker(key=""):
    """-> 与 claude_cli.ask 用法相同的函数。"""
    def ask(system, prompt, on_text=lambda s: None, model="opus", effort="medium", timeout=300):
        try:
            import anthropic
        except ImportError:
            raise ClaudeError("用 API 方式需要先安装官方库：py -3 -m pip install anthropic") from None
        if not (key or os.environ.get("ANTHROPIC_API_KEY")):
            raise ClaudeError("还没有填写 API 密钥。")
        name = MODELS.get(model, model)
        extra = {} if host() else {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        begin = time.monotonic()
        try:
            with anthropic.Anthropic(api_key=key or None, timeout=timeout) as client:
                with client.beta.messages.stream(model=name, max_tokens=64000, system=system,
                                                 output_config={"effort": effort},
                                                 messages=[{"role": "user", "content": prompt}], **extra) as stream:
                    for part in stream.text_stream:
                        on_text(part)
                    m = stream.get_final_message()
        except anthropic.AuthenticationError:
            raise ClaudeError("API 密钥不对，或已经失效。") from None
        except anthropic.PermissionDeniedError:
            raise ClaudeError("这个 API 密钥没有权限使用所选的模型。") from None
        except anthropic.RateLimitError:
            raise ClaudeError("API 用得太频繁或额度不够，请稍后再试。") from None
        except anthropic.APIStatusError as e:
            raise ClaudeError(f"API 返回错误 {e.status_code}：{e.message[:200]}") from None
        except anthropic.APIConnectionError:
            raise ClaudeError("连不上 Claude API，请检查网络。") from None
        if m.stop_reason != "end_turn":
            raise ClaudeError(f"Claude 没有写完（{m.stop_reason}）。")
        price = PRICE.get(m.model)
        usd = (m.usage.input_tokens * price[0] + m.usage.output_tokens * price[1]) / 1e6 if price else None
        return ("".join(b.text for b in m.content if b.type == "text"),
                {"ms": round((time.monotonic() - begin) * 1000), "usd": usd, "tokens": m.usage.output_tokens})
    return ask
