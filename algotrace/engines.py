"""选择由谁讲评：本机的 Agent 平台，或 API。API 中 Claude 使用自己的接口格式，其余使用 OpenAI 兼容接口，按地址自动区分。

选择保存在 data/private/engine.json，不含密钥。密钥默认只在内存中，选择记住时加密保存，见 vault.py。
密钥按接口地址分开，更换地址后不会把原来的密钥发给新地址。
"""
import os
import shutil
import threading
from pathlib import Path
from urllib.parse import urlsplit

from . import agents, claude_api, claude_cli, providers
from .claude_cli import ModelError

EFFORTS = ("low", "medium", "high")
ENGINES = {"cli": "Claude Code", **{k: a["label"] for k, a in agents.AGENTS.items()}, "api": "API"}


class Way:
    """由谁讲评。几场比赛共用一份设置，同一时间只讲评一份代码。"""

    def __init__(self, engine=None, model=None, effort=None, base=None, path=None, vault=None):
        """path 是保存选择的文件；给出的参数优先于保存的选择。vault 是保存密钥的地方，对外接口和 MCP 不提供。"""
        from .classroom import read
        self.path, self.keys, self.lock, self.vault = path and Path(path), {}, threading.Lock(), vault
        saved = read(self.path, {}) if self.path else {}
        self.engine = engine or (saved.get("engine") if saved.get("engine") in ENGINES else "cli")
        self.models = {k: v for k, v in (saved.get("models") or {}).items() if isinstance(v, str)}
        self.effort = effort or (saved.get("effort") if saved.get("effort") in EFFORTS else "medium")
        self.base = providers.address(base or saved.get("base") or providers.CLAUDE)
        if model:
            self.models[self.slot()] = model

    @property
    def model(self):
        return self.models.get(self.slot()) or ("opus" if self.slot() in ("cli", providers.CLAUDE) else "")

    def slot(self):
        """模型和密钥按平台或接口地址分别保存。"""
        return self.base if self.engine == "api" else self.engine

    def variable(self):
        preset = providers.preset_of(self.base)
        return preset["env"] if preset else providers.CUSTOM_ENV

    def key(self):
        return self.key_of(self.base, self.variable())

    def key_of(self, base, env):
        """先用本次填写的，再用保存的，最后用环境变量。保存的读不出时说明原因。"""
        from .classroom import ClassroomError
        if base not in self.keys and self.saved(base):
            try:
                return self.vault.get("api", base) or ""
            except ClassroomError as e:
                if not os.environ.get(env or "-"):
                    raise ModelError(str(e)) from None
        return self.keys.get(base) or os.environ.get(env or "-") or ""

    def saved(self, base):
        return bool(self.vault and self.vault.has("api", base))

    def remember(self, base, key, on):
        """按页面上的选择保存或删除密钥。取消选择后，本次仍可使用。"""
        from .classroom import ClassroomError
        try:
            if on and key:
                self.vault.put("api", base, key)
            elif not on and self.saved(base):
                if not key and not self.vault.show()["locked"]:
                    self.keys[base] = self.vault.get("api", base)
                self.vault.remove("api", base)
        except ClassroomError as e:
            raise ModelError(str(e)) from None

    def forget(self, kind, slot):
        if kind == "api":
            self.keys.pop(slot, None)

    def to(self):
        """题面和代码会发送给谁。"""
        if self.engine == "cli":
            return "Anthropic"
        if self.engine == "api":
            if self.base == providers.CLAUDE:
                return claude_api.host() or "Anthropic"
            preset, host = providers.preset_of(self.base), providers.host(self.base)
            return "本机的模型服务" if host in providers.LOCAL else f"{preset['label']}（{host}）" if preset else host
        return agents.AGENTS[self.engine]["to"]

    def label(self):
        name = ENGINES[self.engine]
        if self.engine == "api":
            name = (providers.preset_of(self.base) or {}).get("label") or providers.host(self.base)
        return f"{name}（{self.model}）" if self.model else name

    def ask(self):
        if self.engine == "cli":
            return claude_cli.ask
        if self.engine == "api":
            if self.base == providers.CLAUDE:
                return claude_api.asker(self.key())
            return providers.asker(self.base, self.key())
        return agents.asker(self.engine)

    def change(self, v):
        """页面提交的设置。全部核对后才生效。"""
        engine, effort = v.get("engine", self.engine), v.get("effort", self.effort)
        model, key = v.get("model"), v.get("key") or ""
        if engine not in ENGINES or effort not in EFFORTS or not isinstance(key, str) or not isinstance(model, (str, type(None))):
            raise ModelError("设置内容不正确。")
        base = providers.address(v["base"]) if engine == "api" and v.get("base") else self.base
        if model is not None:
            model = model.strip()
            if not agents.MODEL.fullmatch(model) or model.startswith("-"):
                raise ModelError("模型名称中有不支持的字符。")
        if engine == "api" and self.vault and "remember" in v:
            self.remember(base, key.strip() or self.keys.get(base), v["remember"] is True)
        self.engine, self.effort, self.base = engine, effort, base
        if model is not None:
            self.models[self.slot()] = model
        if key.strip() and engine == "api":
            self.keys[self.base] = key.strip()
        if self.path:
            from .connect import dump
            dump(self.path, {"engine": self.engine, "models": self.models, "effort": self.effort, "base": self.base})

    def list(self, v):
        """接口提供的模型清单。页面还没保存时，用填写中的地址和密钥。"""
        base = providers.address(v.get("base") or self.base)
        preset = providers.preset_of(base)
        key = str(v.get("key") or "").strip() or self.key_of(base, preset["env"] if preset else providers.CUSTOM_ENV)
        return claude_api.models(key) if base == providers.CLAUDE else providers.models(base, key)

    def show(self):
        """给页面的设置，不含密钥。"""
        state = self.vault.show() if self.vault else {"ready": False, "locked": False, "list": []}
        saved = [x["slot"] for x in state["list"] if x["kind"] == "api"]
        have = lambda base, env: bool(self.keys.get(base) or base in saved or os.environ.get(env or "-"))  # noqa: E731
        return {"engine": self.engine, "model": self.model, "effort": self.effort, "base": self.base, "to": self.to(), "label": self.label(),
                "host": claude_api.host(), "key": have(self.base, self.variable()),
                "models": self.models, "saved": saved, "vault": {k: state[k] for k in ("ready", "locked")},
                "agents": [{"id": "cli", "label": ENGINES["cli"], "ready": bool(shutil.which("claude")), "to": "Anthropic"}]
                + [{"id": k, "label": a["label"], "ready": bool(agents.find(k)), "to": a["to"]} for k, a in agents.AGENTS.items()],
                "presets": [{"id": k, "label": p["label"], "base": p["base"], "env": p["env"], "local": urlsplit(p["base"]).hostname in providers.LOCAL,
                             "key": have(p["base"], p["env"])} for k, p in providers.PRESETS.items()]}
