# 算迹 AlgoTrace

还原 Hydro 和 HOJ 比赛里每名学生每道题的得分随时间的变化，并用 Claude 当堂点评学生代码。
Python 3.9 以上，没有必须安装的第三方依赖。

## 用法

### Hydro

需要两个文件，由比赛创建者，或有查看代码权限的账号，在赛后取得：

1. 提交导出包：`contest/<id>/code?all=true`
2. 榜单 JSON：`contest/<id>/scoreboard`，请求头带 `Accept: application/json`

```bash
python -m algotrace export.zip scoreboard.json --out trace.json --html trace.html
```

### 登录 HOJ

```bash
python -m algotrace connect https://oj.example.com/contest/1001
```

按提示输入用户名和密码，就会取得这场比赛的成绩、题面和代码，画好图，存进 `data/`。
比赛进行中也能用：按一次回车重新取一遍，只下载新的代码。
成绩图先出来，代码再从新到旧逐份下载；读取出错会自动重试，中断后按回车接着取。

- 读代码需要比赛创建者、超级管理员或团队管理员的账号；其他账号只能取得成绩。
- 密码和登录令牌只留在内存里，退出就没有了，不写进文件。也可以用环境变量 `HOJ_USER`、`HOJ_PASSWORD` 或 `HOJ_TOKEN` 提供。
- 只读取，不修改站点上的任何内容，也不影响浏览器里的登录。

| 位置 | 内容 |
|---|---|
| `report.html` | 时段分数图 |
| `contest.json`、`trace.json` | 成绩和提交，学生用 S1、S2 这样的编号 |
| `problems/` | 题面 |
| `code/` | 去掉身份信息的代码，文件名是“学生-题目-第几次提交” |
| `connect.log` | 运行记录和错误原因，不含密码 |
| `review/`、`prep/` | 点评结果，备题用的程序 |
| `private/` | 编号与姓名的对照，以及拿不准的代码。**不要发给别人或模型** |

去掉身份信息的办法：清空注释，隐去题面里没出现过的字符串，把标识符里的用户名换掉，行号不变。
写成拼音或缩写的变量名认不出来，除非它与用户名相同。

### 点评代码

先用 `connect` 取得比赛，再运行：

```bash
python -m algotrace review data/oj.example.com-1001
```

浏览器会打开点评页面。选好题目、学生和提交，按“开始点评”，内容会边生成边显示：
思路和主要错误先出来，然后是反例、改法和验证结果。结果存进 `review/`，下次打开直接显示。

需要 `g++`，还需要下面两种方式之一来调用 Claude，可以在页面的“设置”里切换：

- **本机已登录的 [Claude Code](https://code.claude.com/docs)（默认）**：用你自己的套餐额度。
- **Claude API 密钥**：加 `--engine api`，按用量计费，要先 `pip install anthropic`。
  密钥在页面里填写，只留在内存里；也可以用环境变量 `ANTHROPIC_API_KEY` 提供。

发给 Claude 的只有题面、`code/` 里去掉身份信息的代码、本机运行结果，以及你提供的标答。

**课前备题**：每道题第一次点评时，要先写对照用的暴力程序和随机数据，会多等一会儿。
课前运行 `python -m algotrace review <文件夹> --prepare`，上课就不用等。

**标答和原始数据**（可选）：放进比赛文件夹的 `given/<题号>/`，标答是 `.cpp`，数据是成对的 `.in` 和 `.out`（或 `.ans`）。

反例来自真实运行：把学生代码和暴力程序在小数据上逐组对照，取最小的一组。
改好的代码也会重新测一遍，没有全部通过时页面会提醒。都不会提交到 OJ。
有多种正确输出的题目不能自动对照，页面会说明。现在只支持 C 和 C++。

**在本机运行代码的限制**：限制时间、内存和输出大小，不给它环境变量里的密钥；在 Windows 上还不允许它再启动别的程序。
代码里有启动程序、联网、读写文件或内嵌汇编的用法时，不运行，只讲解。
这**不是**完整的隔离：联网和读写文件只靠检查代码来挡，挡不住存心绕过的写法。不要用它运行来历不明的代码。

### 成绩跟踪和弱点分析

用 `connect` 取得几场比赛后，把它们连起来看：

```bash
python -m algotrace track                 # 全体学生：谁在进步、谁在退步，哪些知识点弱
python -m algotrace track --student S3    # 一名学生：每场比赛的得分率和名次，他的弱点和错误原因
```

现在只有命令行，网页还没有做。默认显示编号，加 `--names` 显示姓名（只在本机显示）。

- **同一名学生**：同一站点按账号对应，不管每场里排在第几。不同站点上用户名或姓名相同的会提示，由你用 `--same S1 S4` 确认。
- **变化**：最近两场与全体平均的差，减去最初两场的差，至少参加 4 场才算。达到 10 个百分点，并且名次也同方向变化，才说进步或退步。
- **弱点**：得分率低于 40%，并且至少考过 2 道题的知识点。没有提交的题算 0 分，没参加的比赛不计入。
- **知识点**：比赛结束后，HOJ 上的题目标签会自动用上。没有标签的，用 `--guess` 让 Claude 读题面判断，核对后用 `--confirm` 确认，或用 `--set` 自己填；没有确认的不计入弱点。名称与算砚 AlgoHone 相同。
- **错误原因**：来自讲评过的代码，新讲评的才有。

学生编号与账号的对应存在 `data/private/people.json`，**不要发给别人或模型**；知识点存在 `data/topics.json`。

### 与算砚联动

本机装有[算砚 AlgoHone](https://github.com/muyangplus/algohone) 时，可以直接用它的题目资料，并按弱点组卷：

```bash
python -m algotrace algohone link D:\题目                        # 把知识点、难度和标程用到比赛的题目上
python -m algotrace algohone pick D:\题目 --student S3           # 按一名学生的弱点选题，只看结果
python -m algotrace algohone pick D:\题目 --save "贪心补弱"      # 按全体学生的弱点选题，存成算砚的比赛计划
```

- **对应题目**：算砚记录的发布位置与比赛的站点和题号相同，才自动对应。只有标题相同的会提示，由你用 `--same 比赛/题号 题目` 确认。
- **知识点**：你确认过的不会被覆盖。标程放进 `given/<题号>/`，已经有标程时不动；放入新标程后，下次讲评会重新备题。
- **选题**：只选题面、标程和数据齐全的题，默认不选其他比赛计划用过的。可以用 `--topics`、`--count` 和 `--difficulty 3-5` 调整。
- 不修改题目文件夹里的文件；比赛计划由算砚自己保存。

### HOJ 数据文件

也可以不登录，直接提供一个 JSON，由比赛信息、题目、提交列表和榜单四个接口的返回拼成，格式见 `algotrace/hoj.py`。
只用提交列表里的得分，不需要读代码；能看到比赛提交列表的账号就可以取得。

```bash
python -m algotrace hoj.json --out trace.json --html trace.html
```

### 通用

默认只写学生编号，加 `--names` 才写姓名。除了 `connect`、`review` 和 `track --guess`，程序都不联网，也不把压缩包解压到磁盘。

没有真实数据时，用 `python tools/make_mock.py <文件夹>` 生成一场模拟比赛。

## 已知限制

Hydro 部分是读源码（提交 9a09451）得出的，还没有用真实站点验证：

- 提交时间取自提交编号，只精确到秒。
- 重测会覆盖原来的得分，导出里看不到重测前的分数。
- 没有代码的提交不在导出包里；它若计入成绩，与榜单核对时会报出来。
- 严格 IOI 比赛导出的是累计得分，不是单份代码的得分。
- 弹性时间比赛的导出里没有个人开始时间，横轴用实际时刻。
- 还不支持作业。

HOJ 部分已用一场真实的 OI 赛制比赛核对过榜单，按最高分计分和 ACM 赛制还没有实测：

- ACM 赛制还不能与榜单核对。
- 比赛创建者和管理员不在榜单上，他们的提交不画。
- 登录和读代码已在一个真实站点上运行过。

提交只集中在比赛的一小段时间时，横轴只画有提交的那一段。

## 测试

```bash
python -m unittest tests.test_algotrace tests.test_connect tests.test_review tests.test_track tests.test_algohone
```

`tests/golden.json` 是用 Hydro 的计分函数对 300 组随机提交算出的结果，
由 `node tools/golden_from_hydro.mjs <Hydro 仓库>` 生成。

## 与算砚、SyncOJ 的配合

三个项目各管一段，都可以单独使用：

- [算砚 AlgoHone](https://github.com/muyangplus/algohone) 管题目：出题、验题、组卷和发布。
- [SyncOJ](https://github.com/muyangplus/syncoj) 管考场：收代码、评测、汇总成绩。
- 算迹 AlgoTrace 管学生：还原得分变化，点评代码。

算迹可以读取算砚的知识点、难度和标程，并按弱点请它选题，见[与算砚联动](#与算砚联动)。以下是计划，还没有开始做：

- 从算砚读取错误解法，作为点评代码的依据。
- 从 SyncOJ 只读获取考场的成绩和各版本代码，画同样的时段分数图。

## 许可证

[Apache License 2.0](LICENSE)
