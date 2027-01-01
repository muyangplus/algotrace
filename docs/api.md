# 给其他程序调用

本文说明其他程序怎样读取算迹的数据、调用算迹的功能，以及怎样用令牌限定它能做什么。自己使用算迹时不需要阅读。

## 签发令牌

```bash
python -m algotrace token new         # 签发，按提示填写名称、权限和有效期
python -m algotrace token list        # 列出签发过的令牌
python -m algotrace token revoke 1    # 撤销，立即生效
```

- 令牌只显示一次，算迹只保存它的哈希值。丢了就撤销后重新签发。
- 有效期默认 30 天，含有能改动数据的权限时默认 7 天，也可以选不过期。
- 一枚令牌只对一个数据文件夹有效，默认是 `data`，用 `--root` 指定别的。
- 签发和撤销只能由你在终端里操作，没有对应的接口。

| 权限 | 能做什么 |
|---|---|
| `read_results` | 读比赛、成绩和时段分数图的数据 |
| `read_code` | 读去掉身份信息的代码和讲评 |
| `read_tracking` | 读成绩变化、弱点、知识点和班级 |
| `read_names` | 读学生的姓名和账号。其他权限只能看到学生编号 |
| `manage_students` | 建立班级，调整成员，合并学生编号 |
| `manage_topics` | 填写和确认题目的知识点、难度 |
| `review` | 让 Claude 讲评代码，会使用你的 Claude 额度 |
| `fetch` | 从 OJ 或算衡取得比赛 |

令牌能防止误操作，并留下记录，但不能防这台电脑上的恶意程序：那样的程序本来就能直接读取这些文件。

## 调用方式

```bash
echo '{"contest": "oj.example.com-1001"}' | python -m algotrace api results --root data
```

- 在 Windows PowerShell 5.1 里，先运行 `$OutputEncoding = New-Object System.Text.UTF8Encoding $false`，否则传进去的中文会变成问号，算迹看不出来。
- 令牌放在环境变量 `ALGOTRACE_API_TOKEN` 里。设置以后，`api` 只能做令牌允许的事，其他命令都不能使用。没有设置时不限制，和你自己运行命令一样。
- 要求是一个 JSON 对象，写入标准输入，编码为 UTF-8。没有参数时可以留空。有不认识的字段时不执行。
- 回答是标准输出里的一行 JSON，都有 `api`、`ok` 和 `message`，没有成功时还有 `error`。进度写在标准错误里。
- 以后只增加接口和字段，不改名、不删除。不得不改时 `api` 加一，现在是 `1`。`message`、`lines` 和 `verdict` 只给人看，不要用程序解析。

| `error` | 含义 | 退出码 |
|---|---|---|
| `usage` | 要求写错，或没有这场比赛、这份代码 | 2 |
| `token` | 令牌不对、已经撤销，或不是这个数据文件夹的 | 1 |
| `token-expired` | 令牌过期 | 1 |
| `forbidden` | 令牌没有这项权限 | 1 |
| `changed` | 确认码无效，或内容在预演之后有变化。没有执行，回答里是新的预演 | 1 |
| `login` | 登录 OJ 失败 | 1 |
| `failed` | 执行失败，原因见 `message` | 1 |

## 接口

`info` 不需要权限，返回可以使用的接口 `operations`，以及这枚令牌的名称、权限和到期时间。带 * 的字段必填。

| 接口 | 权限 | 字段 | 作用 |
|---|---|---|---|
| `contests` | `read_results` | | 列出比赛 |
| `results` | `read_results` | `contest`* | 一场比赛的得分和每次提交之后的得分。`score` 为空表示还没有评测 |
| `code` | `read_code` | `contest`*、`file` | 不写 `file` 时列出代码，写了返回代码和讲评 |
| `tracking` | `read_tracking` | `student`、`group`、`contests` | [成绩变化和弱点](tracking.md) |
| `topics` | `read_tracking` | | 各题的知识点，以及全部知识点名称 |
| `groups` | `read_tracking` | `day` | 班级、分组和那一天的成员，默认今天 |
| `names` | `read_names` | | 学生的姓名和账号，以及可能是同一个人的编号 |
| `add-group` | `manage_students` | `name`*、`kind`* | 新建班级或分组，`kind` 是 `teach`、`prep` 或 `day` |
| `rename-group` | `manage_students` | `group`*、`name`* | 改名 |
| `remove-group` | `manage_students` | `group`* | 删除没有过成员的班级或分组，要确认 |
| `move` | `manage_students` | `students`*、`to`、`leave`、`day` | [调整班级](groups.md#调整班级)，要确认 |
| `undo-move` | `manage_students` | `change`* | 撤销最近一次调整，`change` 由 `move` 返回 |
| `merge-students` | `manage_students` | `keep`*、`other`* | 把 `other` 合并进 `keep`，不能撤销，要确认 |
| `set-topics` | `manage_topics` | `contest`*、`problem`*、`topics`*、`difficulty` | 填写知识点和难度 |
| `confirm-topics` | `manage_topics` | `contest`*、`problem`* | 确认待确认的知识点 |
| `review` | `review` | `contest`*、`file`*、`engine` | [讲评](review.md)一份代码，可能要几分钟 |
| `fetch` | `fetch` | `url`*、`login`*、`contest`、`site` | [取得比赛](getting-data.md)，见下文 |

`fetch` 的 `login` 是 `{"user": "…", "password": "…"}` 或 `{"token": "…"}`，只用于这一次，不保存。HOJ 的 `url` 写比赛页面的网址，必须是 https；算衡的 `url` 写管理端的网址，`contest` 写场次编号，只能用令牌。

## 先预演再确认

`remove-group`、`move` 和 `merge-students` 分两步：

1. 第一次调用只预演。`stage` 是 `preview`，`lines` 说明会改什么，`confirm` 是确认码。不能执行或不用改时，`confirm` 为空。
2. 给使用者看过并得到同意后，用同样的要求加上 `confirm` 再调用一次。执行后 `stage` 是 `done`。

确认码一小时内有效，只能用一次，只对同一枚令牌和同样的内容有效。调用的程序必须让使用者亲自确认，不能自动传回。

## 调用记录

每次调用都在 `data/private/api.log` 里记一行：时间、令牌的名称、接口、比赛或学生编号和结果，被拒绝的也记。不记令牌、密码、代码和姓名。

## 验证情况

只有自动测试，还没有别的程序实际接入。
