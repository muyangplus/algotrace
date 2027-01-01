"""选择由谁讲评：本机的 Agent 平台、Claude API，或 OpenAI 兼容接口。

选择保存在 data/private/engine.json，不含密钥。密钥只在内存中，按接口地址分别保存，更换地址后不会把原来的密钥发给新地址。
"""
import os
import shutil
import threading
from pathlib import Path
from urllib.parse import urlsplit

from . import agents, claude_api, claude_cli, providers
from .claude_cli import ModelError

EFFORTS = ("low", "medium", "high")
ENGINES = {"cli": "Claude Code", **{k: a["label"] for k, a in agents.AGENTS.items()}, "api": "Claude API", "openai": "OpenAI 兼容接口"}


class Way:
    """由谁讲评。几场比赛共用一份设置，同一时间只讲评一份代码。"""

    def __init__(self, engine=None, model=None, effort=None, base=None, path=None):
        """path 是保存选择的文件；给出的参数优先于保存的选择。"""
        from .classroom import read
        self.path, self.keys, self.lock = path and Path(path), {}, threading.Lock()
        saved = read(self.path, {}) if self.path else {}
        self.engine = engine or (saved.get("engine") if saved.get("engine") in ENGINES else "cli")
        self.models = {k: v for k, v in (saved.get("models") or {}).items() if k in ENGINES and isinstance(v, str)}
        self.effort = effort or (saved.get("effort") if saved.get("effort") in EFFORTS else "medium")
        self.base = providers.address(base or saved.get("base") or providers.PRESETS["deepseek"]["base"])
        if model:
            self.models[self.engine] = model

    @property
    def model(self):
        return self.models.get(self.engine) or ("opus" if self.engine in ("cli", "api") else "")

    def slot(self):
        return "claude" if self.engine == "api" else self.base

    def variable(self):
        if self.engine == "api":
            return "ANTHROPIC_API_KEY"
        preset = providers.preset_of(self.base)
        return preset["env"] if preset else providers.CUSTOM_ENV

    def key(self):
        return self.keys.get(self.slot()) or os.environ.get(self.variable() or "-") or ""

    def to(self):
        """题面和代码会发送给谁。"""
        if self.engine == "cli":
            return "Anthropic"
        if self.engine == "api":
            return claude_api.host() or "Anthropic"
        if self.engine == "openai":
            preset, host = providers.preset_of(self.base), providers.host(self.base)
            return "本机的模型服务" if host in providers.LOCAL else f"{preset['label']}（{host}）" if preset else host
        return agents.AGENTS[self.engine]["to"]

    def label(self):
        name = ENGINES[self.engine]
        if self.engine == "openai":
            name = (providers.preset_of(self.base) or {}).get("label") or providers.host(self.base)
        return f"{name}（{self.model}）" if self.model else name

    def ask(self):
        if self.engine == "cli":
            return claude_cli.ask
        if self.engine == "api":
            return claude_api.asker(self.key())
        if self.engine == "openai":
            return providers.asker(self.base, self.key())
        return agents.asker(self.engine)

    def change(self, v):
        """页面提交的设置。全部核对后才生效。"""
        engine, effort = v.get("engine", self.engine), v.get("effort", self.effort)
        model, key = v.get("model"), v.get("key") or ""
        if engine not in ENGINES or effort not in EFFORTS or not isinstance(key, str) or not isinstance(model, (str, type(None))):
            raise ModelError("设置内容不正确。")
        base = providers.address(v["base"]) if engine == "openai" and v.get("base") else self.base
        if model is not None:
            model = model.strip()
            if not agents.MODEL.fullmatch(model) or model.startswith("-"):
                raise ModelError("模型名称中有不支持的字符。")
        self.engine, self.effort, self.base = engine, effort, base
        if model is not None:
            self.models[engine] = model
        if key.strip() and engine in ("api", "openai"):
            self.keys[self.slot()] = key.strip()
        if self.path:
            from .connect import dump
            dump(self.path, {"engine": self.engine, "models": self.models, "effort": self.effort, "base": self.base})

    def list(self, v):
        """接口提供的模型清单。页面还没保存时，用填写中的地址和密钥。"""
        base = providers.address(v.get("base") or self.base)
        preset = providers.preset_of(base)
        key = str(v.get("key") or "").strip() or self.keys.get(base) or os.environ.get((preset["env"] if preset else providers.CUSTOM_ENV) or "-") or ""
        return providers.models(base, key)

    def show(self):
        """给页面的设置，不含密钥。"""
        have = lambda base, env: bool(self.keys.get(base) or os.environ.get(env or "-"))  # noqa: E731
        return {"engine": self.engine, "model": self.model, "effort": self.effort, "base": self.base, "to": self.to(), "label": self.label(),
                "key": have("claude", "ANTHROPIC_API_KEY"), "host": claude_api.host(), "custom": have(self.base, self.variable() if self.engine != "api" else ""),
                "models": self.models,
                "agents": [{"id": "cli", "label": ENGINES["cli"], "ready": bool(shutil.which("claude")), "to": "Anthropic"}]
                + [{"id": k, "label": a["label"], "ready": bool(agents.find(k)), "to": a["to"]} for k, a in agents.AGENTS.items()],
                "presets": [{"id": k, "label": p["label"], "base": p["base"], "env": p["env"], "local": urlsplit(p["base"]).hostname in providers.LOCAL,
                             "key": have(p["base"], p["env"])} for k, p in providers.PRESETS.items()]}
