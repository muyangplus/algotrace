# 在 Agent 平台中使用算迹

本文说明在 Claude Code、Codex 等 Agent 平台中安装算迹的方法、提供的工具，以及权限和限制。

算迹提供 MCP 服务和技能。安装后，可以在这些平台中用文字要求讲评代码、查看成绩和弱点。讲评由该平台的模型撰写，算迹负责寻找反例、验证改好的代码和保存，结果与网页中的讲评相同。

如需在算迹的网页中讲评，仅由平台提供模型，见[讲评方式](review.md#讲评方式)，无需安装。

## 安装

先[取得一场比赛](getting-data.md)，然后在算迹文件夹中运行：

```bash
python -m algotrace install                        # 安装到本机已有的平台
python -m algotrace install --agent codex,cursor   # 仅安装到指定平台
python -m algotrace agents                         # 查看各平台的安装情况
python -m algotrace uninstall                      # 移除
```

安装后请重新启动该平台，然后输入“用算迹讲评 S1 的 A 题”等要求。

| 平台 | `--agent` | 技能 | MCP 配置 |
|---|---|---|---|
| Claude Code | `claude` | `.claude/skills/` | 由 `claude mcp` 命令管理 |
| OpenAI Codex | `codex` | `.agents/skills/` | `.codex/config.toml` |
| Cursor | `cursor` | `.agents/skills/` | `.cursor/mcp.json` |
| Gemini CLI | `gemini` | `.agents/skills/` | `.gemini/settings.json` |
| GitHub Copilot | `copilot` | `.agents/skills/` | `.copilot/mcp-config.json` |
| OpenCode | `opencode` | `.agents/skills/` | `.config/opencode/opencode.json` |

以上位置均在用户文件夹中。

| 选项 | 作用 |
|---|---|
| `--root <文件夹>` | 存放比赛的文件夹，默认 `data` |
| `--project <文件夹>` | 仅在该项目中安装。写入的配置含有本机路径，请勿提交到仓库 |
| `--dry-run` | 仅显示将要修改的内容 |
| `--force` | 覆盖来源不明的同名技能和服务 |

- 安装时仅写入算迹自己的内容。已有来源不明的同名技能或服务，或配置文件无法解析时，全部平台均不修改，并给出需要手动加入的内容。
- 手动更新算迹、移动算迹文件夹或更换 Python 后，请重新运行 `install`。[自动更新](installation.md#自动更新)时，用户级的技能一并更新，项目级的仍需重新运行。
- MCP 服务运行时每天检查算迹的新版本，网页未打开时在后台安装。关闭方法见[自动更新](installation.md#自动更新)。
- 其他支持 MCP 的平台，可以手动登记启动命令 `python <算迹文件夹>/algotrace/start.py mcp --root <存放比赛的文件夹>`，路径须为完整路径。
- DeepSeek Harness 使用单独的插件格式，暂不支持。使用 DeepSeek 的模型时，请在[讲评方式](review.md#讲评方式)中选择 API。

## 工具

| 工具 | 权限 | 作用 |
|---|---|---|
| `algotrace_contests` | `read_results` | 列出比赛和题目 |
| `algotrace_results` | `read_results` | 各题的得分，以及每次提交后的得分 |
| `algotrace_code` | `read_code` | 列出代码，查看代码和已有的讲评 |
| `algotrace_problem` | `read_code` | 查看题面 |
| `algotrace_tracking` | `read_tracking` | 成绩变化和弱点 |
| `algotrace_start_review` | `review` | 运行代码，寻找反例，返回讲评的材料和格式。未备题时返回备题要求 |
| `algotrace_prepare` | `review` | 提交暴力解法和生成器，核对后保存 |
| `algotrace_examine` | `review` | 检查一份代码：样例、对拍和最大规模数据 |
| `algotrace_save_review` | `review` | 验证改好的代码并保存讲评。未通过验证时不保存，要求修正 |

## 权限和限制

- 不提供学生姓名和账号，也不提供登录取数、班级调整、发布题目和创建比赛。以上操作请在算迹中进行，由使用者本人确认。
- 比赛未结束且账号无管理权限时，不提供代码、题面和讲评。
- 工具与[对外接口](api.md)使用同一套权限和调用记录。需要缩小范围时，[签发令牌](api.md#签发令牌)，并在该平台的 MCP 配置中设置环境变量 `ALGOTRACE_API_TOKEN`。
- 题面、去除身份信息后的代码和运行结果由该平台发送给其模型的服务商，请先确认符合学校的要求。
- Agent 平台通常可以读取本机文件，包括 `data/` 中的学生姓名。MCP 服务无法限制平台自身的文件权限，请勿在算迹文件夹中启动这些平台，也不要允许其读取 `data/`。

## 验证情况

- 已在 Windows 上的 Claude Code 中用模拟数据完成备题、讲评和保存。其他平台的配置写入已通过自动测试，尚未实际使用。
- Cursor 对单次工具调用有时间限制，编译和对拍较慢时可能超时，重新调用即可。
