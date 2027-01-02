# 对外接口

本文说明其他程序读取算迹数据、调用算迹功能的方法，以及使用令牌限定权限的方法。仅直接使用算迹时无需阅读。

## 签发令牌

```bash
python -m algotrace token new         # 签发，按提示填写名称、权限和有效期
python -m algotrace token list        # 列出已签发的令牌
python -m algotrace token revoke 1    # 撤销，立即生效
```

- 令牌仅显示一次，算迹仅保存令牌的哈希值。令牌丢失时，请撤销后重新签发。
- 有效期默认 30 天，包含可改动数据的权限时默认 7 天，也可以设置为不过期。
- 每枚令牌仅对一个数据文件夹有效，默认为 `data`，可以用 `--root` 指定。
- 签发和撤销须由使用者在终端中操作，不提供对应的接口。

| 权限 | 允许的操作 |
|---|---|
| `read_results` | 读取比赛、成绩和时段分数图的数据 |
| `read_code` | 读取去除身份信息后的代码和讲评 |
| `read_tracking` | 读取成绩变化、弱点、知识点和班级 |
| `read_names` | 读取学生的姓名和账号。其他权限仅能读取学生编号 |
| `manage_students` | 建立班级，调整成员，合并学生编号 |
| `manage_topics` | 填写和确认题目的知识点、难度 |
| `review` | 讲评代码，运行和验证代码，保存讲评。由算迹调用模型时，消耗使用者的额度 |
| `fetch` | 从 OJ 或算衡取得比赛 |

令牌用于防止误操作并保留记录，无法防范本机上的恶意程序，此类程序可以直接读取数据文件。

## 调用方式

```bash
echo '{"contest": "oj.example.com-1001"}' | python -m algotrace api results --root data
```

- 在 Windows PowerShell 5.1 中，请先运行 `$OutputEncoding = New-Object System.Text.UTF8Encoding $false`，否则传入的中文会变为问号，且算迹无法检测。
- 令牌存放在环境变量 `ALGOTRACE_API_TOKEN` 中。设置后，`api` 和 [`mcp`](agents.md) 仅能执行令牌允许的操作，其他命令不可用。未设置时不作限制；已设置但内容为空时，视为无效令牌，拒绝执行。不需要令牌时，请删除该环境变量。
- 请求为一个 JSON 对象，写入标准输入，编码为 UTF-8。无参数时可以留空。包含无法识别的字段时不执行。
- 响应为标准输出中的一行 JSON，均包含 `api`、`ok` 和 `message`，失败时还包含 `error`。进度写入标准错误。
- 后续版本仅增加接口和字段，不改名、不删除。必须作不兼容改动时，`api` 加 1，当前为 `1`。`message`、`lines` 和 `verdict` 供人阅读，请勿用程序解析。

| `error` | 含义 | 退出码 |
|---|---|---|
| `usage` | 请求不正确，或未找到比赛、代码 | 2 |
| `token` | 令牌无效、已撤销，或不适用于该数据文件夹 | 1 |
| `token-expired` | 令牌已过期 | 1 |
| `forbidden` | 令牌无该权限 | 1 |
| `changed` | 确认码无效，或内容在预演之后有变化。未执行，响应中包含新的预演 | 1 |
| `login` | 登录 OJ 失败 | 1 |
| `failed` | 执行失败，原因见 `message` | 1 |

## 接口

`info` 不需要权限，返回可用的接口 `operations`，以及令牌的名称 `name`、权限 `permissions` 和到期时间 `expires_at`。`expires_at` 为 UTC 时间，如 `2027-01-31T08:00:00Z`，不过期时为 `null`；`expires` 为同一时间的 Unix 秒数，为兼容而保留。未使用令牌时，`token` 为 `null`。标有 * 的字段为必填项。

| 接口 | 权限 | 字段 | 作用 |
|---|---|---|---|
| `contests` | `read_results` | | 列出比赛 |
| `results` | `read_results` | `contest`* | 比赛的得分和每次提交后的得分。`score` 为空表示未评测 |
| `code` | `read_code` | `contest`*、`file` | 省略 `file` 时列出代码，指定时返回代码和讲评 |
| `tracking` | `read_tracking` | `student`、`group`、`contests` | [成绩变化和弱点](tracking.md) |
| `topics` | `read_tracking` | | 各题的知识点，以及全部知识点名称 |
| `groups` | `read_tracking` | `day` | 班级、分组和指定日期的成员，默认今天 |
| `names` | `read_names` | | 学生的姓名和账号，以及可能属于同一名学生的编号 |
| `add-group` | `manage_students` | `name`*、`kind`* | 新建班级或分组，`kind` 是 `teach`、`prep` 或 `day` |
| `rename-group` | `manage_students` | `group`*、`name`* | 重命名 |
| `remove-group` | `manage_students` | `group`* | 删除无成员记录的班级或分组，需要确认 |
| `move` | `manage_students` | `students`*、`to`、`leave`、`day` | [调整班级](groups.md#调整班级)，需要确认 |
| `undo-move` | `manage_students` | `change`* | 撤销最近一次调整，`change` 由 `move` 返回 |
| `merge-students` | `manage_students` | `keep`*、`other`* | 将 `other` 合并到 `keep`，不可撤销，需要确认 |
| `set-topics` | `manage_topics` | `contest`*、`problem`*、`topics`*、`difficulty` | 填写知识点和难度 |
| `confirm-topics` | `manage_topics` | `contest`*、`problem`* | 确认待确认的知识点 |
| `problem` | `read_code` | `contest`*、`problem`* | 题面 |
| `review` | `review` | `contest`*、`file`*、`engine`、`model` | [讲评](review.md)一份代码，可能需要数分钟。不填 `engine` 时使用讲评页面中选择的方式 |
| `start-review` | `review` | `contest`*、`file`* | 由调用方的模型讲评时，取得材料和格式。`prepared` 为 `false` 时，返回备题要求 |
| `prepare` | `review` | `contest`*、`problem`*、`unique`*、`brute`*、`gen`* | 核对并保存暴力解法和生成器，未通过时 `reason` 为原因 |
| `examine` | `review` | `contest`*、`problem`*、`code`* | 检查一份代码，不保存 |
| `save-review` | `review` | `contest`*、`file`*、`text`*、`by`、`keep` | 验证并保存讲评。未通过验证时不保存，`keep` 为 `true` 时保存并注明 |
| `fetch` | `fetch` | `url`*、`login`*、`contest`、`site` | [取得比赛](getting-data.md)，见下文 |

`fetch` 的 `login` 是 `{"user": "…", "password": "…"}` 或 `{"token": "…"}`，仅用于本次请求，不保存。HOJ 的 `url` 为比赛页面的网址，必须使用 https；算衡的 `url` 为管理端的网址，`contest` 为场次编号，仅支持令牌。

## 预演和确认

`remove-group`、`move` 和 `merge-students` 分两步：

1. 第一次调用仅预演。`stage` 为 `preview`，`lines` 说明改动内容，`confirm` 为确认码。无法执行或无需改动时，`confirm` 为空。
2. 向使用者展示并取得同意后，在相同的请求中加入 `confirm` 再次调用。执行后 `stage` 为 `done`。

确认码一小时内有效，仅能使用一次，且仅对同一令牌和相同内容有效。调用方必须由使用者本人确认，不得自动传回确认码。

## 调用记录

每次调用均在 `data/private/api.log` 中记录一行，包括时间、令牌名称、接口、比赛或学生编号和结果，被拒绝的调用同样记录。不记录令牌、密码、代码和姓名。

## 验证情况

已有自动测试，尚无其他程序实际接入。
