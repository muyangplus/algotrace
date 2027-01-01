# 参与开发

本文说明怎样测试、怎样生成模拟数据，以及文档放在哪里、怎样写。

## 测试

```bash
python -m unittest discover -s tests
```

大约要一分钟，多数时间用在运行讲评的代码上。只跑一个文件用 `python -m unittest tests.test_track`。

`tests/golden.json` 是用 Hydro 的计分函数对 300 组随机提交算出的结果，由下面的命令生成：

```bash
node tools/golden_from_hydro.mjs <Hydro 仓库>
```

## 网页的接口

- 接口默认一个一个地运行，读文件、改、写回不会互相覆盖。要等别的程序的接口，登记时写 `lock=False`，免得其他页面跟着等；它读写数据文件时自己加锁。
- 一次请求要看很多名学生时，先用 `stats.boards` 和 `stats.whole` 算好全体的数字，再逐个看学生。
- `classroom.traces` 的结果保存在内存里共用，不能修改，文件改动后会自动重新读。里面没有每次提交，要用时读 `trace.json`。

## 模拟数据

没有真实比赛时，生成一场 Hydro 格式的模拟比赛，人名、代码和成绩都是虚构的：

```bash
python tools/make_mock.py <文件夹>
```

真实的学生姓名、代码和成绩，以及站点地址、密码和令牌，都不要提交到仓库，也不要写进 issue 和 PR。`data/` 已被 git 忽略。

## 提交 bug 和改动

- bug 和建议提交到仓库的 issue，按模板填写。安全问题在仓库的 Security 页私下报告。
- 改动从 `main` 新建分支，提 PR 到 `main`，说明怎样验证过、哪些没有验证。CI 在 Linux 和 Windows 上运行全部测试。
- 使用者能察觉的改动，同时写进[更新日志](../CHANGELOG.md)的“未发布”，写法见[发版流程](releasing.md#更新日志)。
- 贡献的内容按 [Apache License 2.0](../LICENSE) 授权。

## 文档

每项内容只在一个地方详细说明，其他地方用链接指过去。

| 位置 | 内容 |
|---|---|
| `README.md` | 定位、各环节的进度、快速开始、文档入口、验证情况、与另外两个项目的分工、计划 |
| `CHANGELOG.md` | 每个版本的改动和升级须知 |
| `docs/installation.md` | 安装、更新、备份、卸载 |
| `docs/releasing.md` | 版本号、更新日志的写法、发版步骤 |
| `docs/getting-data.md` | 数据来源、权限、文件位置、身份信息 |
| `docs/timeline.md` | 看图、核对、赛制与限制 |
| `docs/review.md` | 备题、讲评、Claude、运行限制 |
| `docs/tracking.md` | 成绩变化、弱点、知识点、账号对应 |
| `docs/groups.md` | 班级、分组、成员变动 |
| `docs/web.md` | 怎样打开网页，各个页面能做什么 |
| `docs/personal.md` | 学生用自己的账号使用，比赛没结束时的限制 |
| `docs/lessons.md` | 授课的课程安排、掌握情况、补课规则 |
| `docs/rounds.md` | 备赛和日常的每一轮：讲评、补弱、再测 |
| `docs/events.md` | 目标赛事、往届资料、差距和奖项参考的计算 |
| `docs/algohone.md` | 安装算砚、题目资料、组卷、发布题目、创建比赛 |
| `docs/api.md` | 令牌、权限、给其他程序用的接口 |
| `docs/glossary.md` | 名称 |

- 界面、文档和命令输出使用[术语表](glossary.md)中的名称。要用新名称时，先加进术语表。
- `docs/` 中的使用说明只写已经能用的功能，计划只写在首页的[计划](../README.md#计划)中。没有实测的写明没有实测。
- 一项计划做完后，写进更新日志，更新首页的进度表，从计划中删去，并补上使用说明。
- 在真实站点上验证过新的功能后，更新首页的[验证情况](../README.md#验证情况)。
- 截图放在 `docs/images/`，只用模拟数据拍，图片说明里写“模拟数据”。页面改动较大时重新拍。
- 界面上的文字使用「」，引用原话使用“”。命令、路径和字段名使用反引号。
- 新增文档时，在 [`docs/README.md`](README.md) 和仓库首页登记。
