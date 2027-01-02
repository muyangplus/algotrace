"""由其他平台和接口讲评、MCP 服务、安装到各平台。平台命令和模型接口都是模拟的。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from algotrace import agents, api, install, mcp, providers, review as R
from algotrace.claude_cli import ModelError
from algotrace.engines import Way
from algotrace.tokens import Tokens
from tests.test_review import BRUTE, FIXED, GEN, KEEP_GOING, STUDENT, answer, contest

ROOT = Path(__file__).resolve().parent.parent


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(**KEEP_GOING)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name).resolve()


class FakeApi(BaseHTTPRequestHandler):
    """模拟的 OpenAI 兼容接口。reply 是 (状态, 类型, 内容) 的清单，按顺序使用。"""
    reply, seen = [], []

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.do_POST()

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        self.seen.append((self.path, self.headers.get("Authorization"), json.loads(self.rfile.read(size)) if size else None))
        status, kind, body = self.reply.pop(0)
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if status == 302:
            self.send_header("Location", "/elsewhere")
        self.end_headers()
        self.wfile.write(body.encode())


def stream(*parts, end="stop"):
    rows = [{"choices": [{"delta": {"reasoning_content": "想"}}]}, *({"choices": [{"delta": {"content": p}}]} for p in parts)]
    if end:
        rows.append({"choices": [{"delta": {}, "finish_reason": end}], "usage": {"completion_tokens": 7}})
    return 200, "text/event-stream", ": keep\n\n" + "".join(f"data: {json.dumps(r)}\n\n" for r in rows) + "data: [DONE]\n\n"


class Compatible(unittest.TestCase):
    def setUp(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), FakeApi)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        FakeApi.reply, FakeApi.seen = [], []
        self.base = f"http://127.0.0.1:{server.server_address[1]}/v1"

    def ask(self, *reply, key="sk-secret", **kw):
        FakeApi.reply[:] = reply
        got = []
        return (*providers.asker(self.base, key)("系统", "代码", got.append, **{"model": "m", **kw}), got)

    def test_stream(self):
        text, usage, got = self.ask(stream("你", "好"))
        self.assertEqual((text, got, usage["tokens"]), ("你好", ["你", "好"], 7))
        path, key, body = FakeApi.seen[0]
        self.assertEqual((path, key, body["model"], body["stream"]), ("/v1/chat/completions", "Bearer sk-secret", "m", True))
        self.assertEqual([m["content"] for m in body["messages"]], ["系统", "代码"])
        self.assertNotIn("reasoning_effort", body)

    def test_whole_answer_and_thinking(self):
        whole = json.dumps({"choices": [{"message": {"content": "好"}, "finish_reason": "stop"}]})
        self.assertEqual(self.ask((200, "application/json", whole))[0], "好")
        self.assertEqual(self.ask(stream("<th", "ink>猜", "</thi", "nk>\n\n答", "案"))[::2], ("答案", ["答", "案"]))
        self.assertEqual(self.ask(stream("<", "b"))[0], "<b")

    def test_errors(self):
        echo = json.dumps({"error": {"message": "bad key sk-secret"}})
        with self.assertRaisesRegex(ModelError, "密钥不正确") as e:
            self.ask((401, "application/json", echo))
        self.assertNotIn("sk-secret", str(e.exception))
        for reply, why in ((stream("半", end="length"), "长度上限"), (stream("半", end=None), "提前结束"), (stream(), "未返回内容"),
                           ((404, "text/html", "<p>no</p>"), "未找到接口"), ((200, "text/event-stream", 'data: {"error":{"message":"忙"}}\n\n'), "忙")):
            with self.assertRaisesRegex(ModelError, why):
                self.ask(reply)
        with self.assertRaisesRegex(ModelError, "模型名称"):
            self.ask(model="")
        FakeApi.seen.clear()
        with self.assertRaisesRegex(ModelError, "重定向"):      # 不把密钥和代码转给别的地址
            self.ask((302, "text/plain", ""))
        self.assertEqual(len(FakeApi.seen), 1)

    def test_effort_is_dropped_when_refused(self):
        preset = {"label": "x", "base": self.base, "env": "", "effort": True}
        with mock.patch.dict(providers.PRESETS, {"x": preset}):
            self.ask((400, "application/json", '{"error":{"message":"reasoning_effort is not supported"}}'), stream("好"))
        self.assertEqual(["reasoning_effort" in s[2] for s in FakeApi.seen], [True, False])

    def test_models(self):
        FakeApi.reply[:] = [(200, "application/json", '{"data":[{"id":"models/b"},{"id":"a"}]}'), (200, "text/html", "<html>")]
        self.assertEqual(providers.models(self.base, "k"), ["a", "b"])
        with self.assertRaisesRegex(ModelError, "手动填写"):
            providers.models(self.base, "k")

    def test_address(self):
        self.assertEqual(providers.address(" https://a.example/v1/chat/completions/ "), "https://a.example/v1")
        for bad in ("", "a.example", "http://a.example/v1", "https://u:p@a.example", "https://a.example?key=1", "ftp://a", "https://a.example:x"):
            with self.assertRaises(ModelError, msg=bad):
                providers.address(bad)


class Choice(Temp):
    def test_saved_without_key(self):
        path = self.dir / "private" / "engine.json"
        way = Way(path=path)
        self.assertEqual((way.engine, way.model), ("cli", "opus"))
        way.change({"engine": "api", "base": "https://a.example/v1", "model": "m1", "key": "sk-secret"})
        self.assertNotIn("sk-secret", path.read_text("utf-8") + json.dumps(way.show()))
        self.assertEqual((way.key(), way.to()), ("sk-secret", "a.example"))
        way.change({"engine": "api", "base": "https://b.example/v1"})
        self.assertEqual(way.key(), "")     # 换了地址，不把原来的密钥发过去
        again = Way(path=path)
        self.assertEqual((again.engine, again.base, again.model, again.key()), ("api", "https://b.example/v1", "", ""))
        with mock.patch.dict(os.environ, {"DEEPSEEK_API_KEY": "k1", "ALGOTRACE_MODEL_KEY": "k2"}):
            self.assertEqual(again.key(), "k2")
            again.change({"base": providers.PRESETS["deepseek"]["base"]})
            self.assertEqual((again.key(), again.to()), ("k1", "DeepSeek（api.deepseek.com）"))
            again.change({"base": "https://a.example/v1"})
            self.assertEqual(again.model, "m1")     # 模型按地址保存
        again.change({"base": providers.CLAUDE, "key": "k3"})
        with mock.patch.dict(os.environ), mock.patch("algotrace.claude_api.asker", lambda key: key):
            os.environ.pop("ANTHROPIC_BASE_URL", None)
            self.assertEqual((again.ask(), again.model, again.to()), ("k3", "opus", "Anthropic"))
        for bad in ({"engine": "x"}, {"effort": "max"}, {"model": "--yolo"}, {"model": "a b"}, {"base": "http://a.example", "engine": "api"}):
            with self.assertRaises(ModelError, msg=bad):
                again.change(bad)


SCRIPT = """import json, os, sys, time
d = os.path.dirname(os.path.abspath(__file__))
open(os.path.join(d, "in"), "wb").write(sys.stdin.buffer.read())
json.dump([sys.argv[1:], dict(os.environ), os.listdir(".")], open(os.path.join(d, "args"), "w"))
for line in open(os.path.join(d, "out"), encoding="utf-8"):
    sys.stdout.buffer.write(line.encode()); sys.stdout.flush()
    if "tool" in line.lower(): time.sleep(60)
sys.exit(int(open(os.path.join(d, "exit")).read()))
"""
OUTPUT = {
    "codex": [{"type": "turn.started"}, {"type": "item.completed", "item": {"id": "1", "type": "agent_message", "text": "你好"}},
              {"type": "turn.completed", "usage": {"output_tokens": 3}}],
    "gemini": [{"type": "init"}, {"type": "message", "role": "user", "content": "问"}, {"type": "message", "role": "assistant", "content": "你", "delta": True},
               {"type": "message", "role": "assistant", "content": "好", "delta": True}, {"type": "result", "status": "success", "stats": {"output_tokens": 3}}],
    "cursor": [{"type": "assistant", "timestamp_ms": 1, "message": {"content": [{"type": "text", "text": "你"}]}},
               {"type": "assistant", "timestamp_ms": 2, "message": {"content": [{"type": "text", "text": "好"}]}},
               {"type": "assistant", "message": {"content": [{"type": "text", "text": "你好"}]}}, {"type": "result", "is_error": False, "result": "你好"}],
    "copilot": [{"type": "assistant.message_delta", "data": {"deltaContent": "你"}}, {"type": "assistant.message_delta", "data": {"deltaContent": "好"}},
                {"type": "assistant.message", "data": {"content": "你好"}}, {"type": "result", "exitCode": 0}],
    "opencode": [{"type": "text", "part": {"text": "你好"}}, {"type": "step_finish", "part": {"reason": "stop", "tokens": {"output": 3}}}],
}
TOOL = {
    "codex": {"type": "item.started", "item": {"id": "2", "type": "command_execution", "command": "cat tool"}},
    "gemini": {"type": "tool_use", "tool_name": "read_file"}, "cursor": {"type": "tool_call", "tool_call": {"readToolCall": {}}},
    "copilot": {"type": "tool.execution_start", "data": {"toolName": "bash"}}, "opencode": {"type": "tool_use", "part": {"tool": "bash"}},
}


class Platforms(Temp):
    def fake(self, name, rows, code=0):
        for f, text in (("fake.py", SCRIPT), ("out", "不是 JSON\n" + "".join(json.dumps(r) + "\n" for r in rows)), ("exit", str(code))):
            (self.dir / f).write_text(text, "utf-8")
        command = agents.AGENTS[name]["commands"][0]
        if os.name == "nt":
            (self.dir / (command + ".cmd")).write_text(f'@"{sys.executable}" "%~dp0fake.py" %*\n')
        else:
            exe = self.dir / command
            exe.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{self.dir}/fake.py" "$@"\n')
            exe.chmod(0o755)
        return mock.patch.dict(os.environ, {"PATH": str(self.dir) + os.pathsep + os.environ["PATH"], "ALGOTRACE_MODEL_KEY": "sk-secret"})

    def test_each(self):
        for name in agents.AGENTS:
            with self.subTest(name), self.fake(name, OUTPUT[name]):
                got = []
                text, usage = agents.asker(name)("系统", '代码 "%PATH%" & calc', got.append, model="a/b-1")
                self.assertEqual((text, "".join(got)), ("你好", "你好"))
                args, env, files = json.loads((self.dir / "args").read_text())
                self.assertIn('代码 "%PATH%" & calc', (self.dir / "in").read_text("utf-8"))
                self.assertNotIn("代码", "".join(args))
                self.assertIn("a/b-1", " ".join(args))
                self.assertEqual(files, [])
                self.assertNotIn("sk-secret", env.values())

    def test_tool_use_is_stopped(self):
        for name in agents.AGENTS:
            with self.subTest(name), self.fake(name, [TOOL[name], *OUTPUT[name]]):
                begin = time.monotonic()
                with self.assertRaisesRegex(ModelError, "试图使用工具"):
                    agents.asker(name)("", "")
                self.assertLess(time.monotonic() - begin, 20)

    def test_failures(self):
        with self.fake("codex", [{"type": "turn.failed", "error": {"message": "额度不足"}}], 1), self.assertRaisesRegex(ModelError, "额度不足"):
            agents.asker("codex")("", "")
        with self.fake("opencode", []), self.assertRaisesRegex(ModelError, "未完成讲评"):
            agents.asker("opencode")("", "")
        with mock.patch.object(agents.shutil, "which", lambda n: None), self.assertRaisesRegex(ModelError, "未找到 gemini 命令"):
            agents.asker("gemini")("", "")


def data(root):
    """一个存放比赛的文件夹，里面有一场比赛。"""
    folder = root / "oj-1"
    folder.mkdir()
    contest(folder)
    (folder / "private" / "names.json").unlink()
    (folder / "trace.json").write_text(json.dumps({
        "title": "周赛", "rule": "ioi", "begin": "2026-01-01T00:00:00", "end": "2026-01-01T03:00:00", "checked": 1, "mismatches": [],
        "problems": [{"pid": 1, "label": "B", "title": "数子段", "full": 100}],
        "students": [{"uid": "S1", "total": 40, "problems": {"1": {"score": 40, "submissions": []}}}]}), "utf-8")
    return folder


class Mcp(Temp):
    def setUp(self):
        super().setUp()
        self.folder = data(self.dir)
        self.server = mcp.Server(self.dir)
        self.rpc("initialize", protocolVersion="2025-06-18", clientInfo={"name": "codex"})

    def rpc(self, method, **params):
        return self.server.handle(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))

    def tool(self, name, bad=False, **given):
        r = self.rpc("tools/call", name="algotrace_" + name, arguments=given)["result"]
        self.assertEqual(r["isError"], bad, r)
        return r["content"][0]["text"]

    def test_protocol(self):
        r = self.rpc("initialize", protocolVersion="2099-01-01")["result"]
        self.assertEqual((r["protocolVersion"], r["serverInfo"]["name"]), (mcp.VERSIONS[0], "algotrace"))
        self.assertEqual(self.rpc("ping")["result"], {})
        self.assertEqual(self.rpc("server/discover")["error"]["code"], -32601)
        self.assertIsNone(self.server.handle('{"jsonrpc":"2.0","method":"notifications/initialized"}'))
        self.assertEqual(self.server.handle("{")["error"]["code"], -32700)
        self.assertEqual(self.server.handle("[]")["error"]["code"], -32600)
        for name, (o, _, _, fields, need) in mcp.TOOLS.items():      # 工具的参数与接口一致
            self.assertEqual(set(fields) | ({"by"} if name == "save_review" else set()), set(api.OPERATIONS[o]["fields"]), name)
            self.assertEqual(set(need), {k for k, (_, d) in api.OPERATIONS[o]["fields"].items() if d is api.NEED}, name)

    def test_never_gives_names_or_writes_out(self):
        offered = {o for o, *_ in mcp.TOOLS.values()}
        self.assertFalse(offered & {"names", "fetch", "review"})
        self.assertFalse([o for o in offered if api.OPERATIONS[o]["two_steps"] or api.OPERATIONS[o]["permission"].startswith("manage")])
        self.tool("names", bad=True)
        self.tool("save_review", bad=True, contest="oj-1", file="S1-B-1.cpp", text="x", by="别人")

    def test_token(self):
        store = Tokens(self.dir)
        self.server.token = store.issue("只读", ["read_code"], 1)[0]
        store.save()
        self.assertEqual([t["name"] for t in self.rpc("tools/list")["result"]["tools"]], ["algotrace_code", "algotrace_problem"])
        self.assertIn("没有 review 权限", self.tool("start_review", bad=True, contest="oj-1", file="S1-B-1.cpp").replace("无", "没有"))
        self.server.token = "x"
        self.assertIn("error", self.rpc("tools/list"))

    def test_running_contest(self):
        t = json.loads((self.folder / "trace.json").read_text("utf-8"))
        (self.folder / "trace.json").write_text(json.dumps({**t, "locked": True}), "utf-8")
        for name, given in (("code", {"file": "S1-B-1.cpp"}), ("problem", {"problem": "B"}), ("start_review", {"file": "S1-B-1.cpp"}),
                            ("prepare", {"problem": "B", "unique": True, "brute": "", "gen": ""}), ("examine", {"problem": "B", "code": ""}),
                            ("save_review", {"file": "S1-B-1.cpp", "text": ""})):
            self.assertIn("未结束", self.tool(name, bad=True, contest="oj-1", **given), name)

    @unittest.skipUnless(shutil.which("g++"), "需要 g++")
    def test_review(self):
        who, file = {"contest": "oj-1", "problem": "B"}, {"contest": "oj-1", "file": "S1-B-1.cpp"}
        self.assertIn("尚未备题", self.tool("examine", bad=True, **who, code=FIXED))
        self.assertIn("<brute>", self.tool("start_review", **file))
        wrong = self.tool("prepare", **who, unique=True, brute=BRUTE.replace("s<=k", "s<k-99"), gen=GEN)
        self.assertIn('"prepared": false', wrong)
        self.assertIn("样例输入", wrong)
        self.assertIn('"prepared": true', self.tool("prepare", **who, unique=True, brute=BRUTE, gen=GEN))
        text = self.tool("start_review", **file)
        self.assertIn("## 一句话", text)
        self.assertIn("最小的反例", text)
        self.assertIn('"passed": false', self.tool("examine", **who, code=STUDENT))
        self.assertIn("缺少小节", self.tool("save_review", bad=True, **file, text="## 一句话\n错"))
        self.assertIn('"saved": false', self.tool("save_review", **file, text=answer(STUDENT)))
        self.assertFalse((self.folder / "review").exists())
        self.assertIn('"verified": true', self.tool("save_review", **file, text=answer(FIXED)))
        saved = json.loads((self.folder / "review" / "S1-B-1.json").read_text("utf-8"))
        self.assertIn(saved["before"]["case"]["input"].strip(), text)        # 讲评用的反例与保存的是同一组
        self.assertIn("codex", R.verdict(saved))
        self.assertIn('"verified": false', self.tool("save_review", **file, text=answer(STUDENT), keep=True))
        self.assertIn("未全部通过", self.tool("code", **file))

    def test_process(self):
        """从别的文件夹启动，标准输出只有协议内容。"""
        lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}}, {"jsonrpc": "2.0", "method": "notifications/initialized"},
                 {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "algotrace_contests"}}]
        command = install.launch(self.dir)
        with tempfile.TemporaryDirectory() as other:
            r = subprocess.run(command, input="".join(json.dumps(x) + "\n" for x in lines).encode(), capture_output=True, cwd=other, timeout=60, env={**os.environ, "ALGOTRACE_NO_UPDATE": "1"})
        out = [json.loads(x) for x in r.stdout.decode("utf-8").splitlines()]
        self.assertEqual([x["id"] for x in out], [1, 2], r.stderr)
        self.assertIn("周赛", out[1]["result"]["content"][0]["text"])


class Install(Temp):
    def setUp(self):
        super().setUp()
        self.home, self.said = self.dir / "home", []
        self.home.mkdir()
        self.others = [a for a in install.AGENTS if a != "claude"]

    def put(self, agents, **kw):
        install.install(agents, self.dir, self.home, say=self.said.append, **kw)

    def files(self):
        return {str(p.relative_to(self.home)): p.read_bytes() for p in self.home.rglob("*") if p.is_file()}

    def test_round_trip(self):
        (self.home / ".cursor").mkdir()
        (self.home / ".codex").mkdir()
        mine = '{\n\t"mcpServers": {\n\t\t"别的": {\n\t\t\t"command": "x"\n\t\t}\n\t}\n}\n'
        (self.home / ".cursor/mcp.json").write_bytes(mine.encode())
        (self.home / ".codex/config.toml").write_bytes(b'model = "m"\n')
        before = self.files()
        self.put(self.others, dry=True)
        self.assertEqual(self.files(), before)
        self.put(self.others)
        first = self.files()
        self.put(self.others)       # 再装一次就是更新，不会重复
        self.assertEqual(self.files(), first)
        command = install.launch(self.dir)
        cursor = json.loads(first[os.path.join(".cursor", "mcp.json")])["mcpServers"]
        self.assertEqual((set(cursor), [cursor["algotrace"]["command"], *cursor["algotrace"]["args"]]), ({"别的", "algotrace"}, command))
        opencode = json.loads((self.home / ".config/opencode/opencode.json").read_text("utf-8"))
        self.assertEqual(opencode["mcp"]["algotrace"]["command"], command)
        text = first[os.path.join(".codex", "config.toml")].decode()
        self.assertTrue(text.startswith('model = "m"\n'))
        if sys.version_info >= (3, 11):
            import tomllib
            self.assertEqual(tomllib.loads(text)["mcp_servers"]["algotrace"]["args"], command[1:])
        self.assertTrue((self.home / ".agents/skills/algotrace/SKILL.md").exists())
        install.uninstall(["codex"], self.home, say=self.said.append)
        self.assertTrue((self.home / ".agents/skills/algotrace/SKILL.md").exists())     # 其他平台还在用
        install.uninstall(self.others, self.home, say=self.said.append)
        after = self.files()
        self.assertEqual({k: after[k] for k in before}, before)
        self.assertFalse([k for k in after if "skills" in k])

    def test_leaves_others_alone(self):
        (self.home / ".cursor").mkdir()
        for text, why in (('{"mcpServers":{"algotrace":{"command":"mine"}}}', "来源不明"), ("{ // 注释\n}", "手动加入")):
            (self.home / ".cursor/mcp.json").write_text(text, "utf-8")
            before = self.files()
            with self.assertRaisesRegex(install.InstallError, why):
                self.put(["codex", "cursor"])       # 有一处不能写，就都不写
            self.assertEqual(self.files(), before)
            install.uninstall(["cursor"], self.home, say=self.said.append)
            self.assertEqual(self.files(), before)

    def test_claude_uses_its_own_command(self):
        calls = []
        with mock.patch.object(install, "claude", lambda *a: calls.append(a)), mock.patch.object(install.shutil, "which", lambda n: n):
            self.put(["claude"])
        self.assertEqual(calls, [("mcp", "add", "--scope", "user", "algotrace", "--", *install.launch(self.dir))])
        self.assertTrue((self.home / ".claude/skills/algotrace/SKILL.md").exists())
        self.assertFalse((self.home / ".claude.json").exists())
        with mock.patch.object(install.shutil, "which", lambda n: None), self.assertRaisesRegex(install.InstallError, "未找到 claude"):
            self.put(["claude"])


if __name__ == "__main__":
    unittest.main()
