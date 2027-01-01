<p align="center"><img src="docs/images/icon.svg" alt="算迹图标" width="72"></p>

<h1 align="center">算迹 AlgoTrace</h1>

<p align="center">
  <a href="https://github.com/muyangplus/algotrace/releases"><img src="https://img.shields.io/github/v/release/muyangplus/algotrace" alt="Release"></a>
  <a href="https://github.com/muyangplus/algotrace/actions/workflows/ci.yml"><img src="https://github.com/muyangplus/algotrace/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/muyangplus/algotrace" alt="License"></a>
  <a href="docs/installation.md"><img src="https://img.shields.io/badge/python-%3E%3D3.9-blue" alt="Python"></a>
  <a href="https://github.com/muyangplus/algotrace/commits/main"><img src="https://img.shields.io/github/last-commit/muyangplus/algotrace/main" alt="Last Commit"></a>
  <a href="https://github.com/muyangplus/algotrace/stargazers"><img src="https://img.shields.io/github/stars/muyangplus/algotrace" alt="GitHub Stars"></a>
</p>

算迹 AlgoTrace，信息学竞赛的全流程跟踪教学平台：从每场比赛的成绩和提交出发，讲评代码，跟踪每名学生的成绩变化，分析他的弱点，帮助教师决定下一步教什么、练什么。

![备赛组的首页：这一轮走到哪一步、每名学生离目标还差多少、接下来做什么（模拟数据）](docs/images/home.png)

| 环节 | 做什么 | 进度 |
|---|---|---|
| 取得数据 | 登录 HOJ 取得成绩、题面和代码，读取 Hydro 导出的文件，或用令牌从算衡取得考试。学生用编号表示，代码先去掉身份信息 | 可以使用 |
| 还原过程 | 用[时段分数图](docs/timeline.md)显示一场比赛里每次提交之后的得分，并与榜单核对 | 可以使用 |
| 讲评代码 | 用 Claude 讲解思路和错误，给出真实运行得到的反例，在学生自己的写法上改对，再在本机验证 | 可以使用 |
| 成绩跟踪 | 把一名学生的多场比赛连起来，看成绩怎样变化 | 可以使用 |
| 弱点分析 | 按知识点汇总多场比赛的得分，找出学生和全体的弱点 | 可以使用 |
| 学生与班级 | 建立多个班级和分组，学生可以同时在几个里，调整班级时保留以前的记录和统计 | 可以使用 |
| 目标赛事 | 自己建立任意赛事，录入往届题目、考纲和分数线，看每名学生还差多少、先练什么 | 可以使用 |
| 授课 | 安排一个班的每节课，从备课、讲课到课后练习，看每名学生掌握了没有 | 可以使用，装了算砚可以直接创建练习 |
| 备赛和日常训练 | 每场比赛之后讲评难题、按弱点分组补练，下一场再看补上没有 | 可以使用，装了算砚可以直接发布练习、创建比赛 |
| 学生个人使用 | 学生用自己的 OJ 账号，只取和只看自己的成绩、代码、弱点和目标，比赛没结束时不讲评 | 可以使用，支持 HOJ |
| 题目 | 在网页里安装和打开算砚，出题、验题、造数据，选题、发布题目和创建比赛 | 可以使用，算砚 0.10.0 或更高版本直接嵌在页面里 |

各项功能在真实站点上的验证情况见[下文](#验证情况)，后续安排见[计划](#计划)。

## 界面

截图里的学生、比赛、成绩和题目都是编的。

| | |
|---|---|
| ![时段分数图（模拟数据）](docs/images/timeline.png)<br>[时段分数图](docs/timeline.md)：每次提交之后的得分 | ![代码讲评（模拟数据）](docs/images/review.png)<br>[代码讲评](docs/review.md)：思路、错误、反例和改法 |
| ![成绩跟踪（模拟数据）](docs/images/student.png)<br>[成绩跟踪](docs/tracking.md)：一名学生的多场比赛 | ![弱点分析（模拟数据）](docs/images/weakness.png)<br>[弱点分析](docs/tracking.md)：每个知识点的得分率 |
| ![目标赛事（模拟数据）](docs/images/event.png)<br>[目标赛事](docs/events.md)：往届题目要求的知识点够不够 | ![授课（模拟数据）](docs/images/lesson.png)<br>[授课](docs/lessons.md)：上课前后的掌握情况 |
| ![发布练习（模拟数据）](docs/images/publish.png)<br>[备赛和日常训练](docs/rounds.md)：按弱点分组，发布前先预演 | ![网页里的算砚（模拟数据）](docs/images/problems.png)<br>[题目](docs/algohone.md)：在网页里使用算砚 |

## 快速开始

需要 Python 3.9 或更高版本，没有必须安装的第三方依赖。先取得程序，以下命令都在 `algotrace` 文件夹里运行：

```bash
git clone https://github.com/muyangplus/algotrace.git
cd algotrace
```

更新和备份见[安装与更新](docs/installation.md)。

**1. 取得一场 HOJ 比赛**，按提示输入用户名和密码：

```bash
python -m algotrace connect https://oj.example.com/contest/1001
```

数据存进 `data/oj.example.com-1001/`，打开其中的 `report.html` 就是时段分数图。

**2. 讲评代码**，还需要 `g++` 和已登录的 [Claude Code](https://code.claude.com/docs)，也可以改用 Claude API 密钥：

```bash
python -m algotrace review data/oj.example.com-1001
```

**3. 看成绩变化和弱点**，取得几场比赛之后打开网页：

```bash
python -m algotrace web
```

学生自己用时，直接运行第 3 步，选“我自己用”，见[学生个人使用](docs/personal.md)。

使用 Hydro 时，见[取得比赛数据](docs/getting-data.md#hydro)。

## 文档

| 文档 | 内容 |
|---|---|
| [安装与更新](docs/installation.md) | 取得程序、更新、数据在哪里、备份和卸载 |
| [取得比赛数据](docs/getting-data.md) | 登录 HOJ、Hydro 导出文件、用令牌从算衡取得、需要的权限、文件位置、怎样去掉身份信息 |
| [时段分数图](docs/timeline.md) | 怎样看图、怎样与榜单核对、支持的赛制与限制 |
| [代码讲评](docs/review.md) | 备题、讲评、标程和测试数据、调用 Claude 的两种方式、运行代码的限制 |
| [成绩跟踪和弱点分析](docs/tracking.md) | 成绩变化和弱点怎样计算，填写知识点，对应不同站点的账号 |
| [学生与班级](docs/groups.md) | 建立班级和分组，调整学生在哪个班里，怎样影响统计 |
| [网页](docs/web.md) | 在浏览器里使用算迹，各个页面能做什么 |
| [学生个人使用](docs/personal.md) | 学生用自己的账号，只看自己的成绩、弱点和目标，保存了什么 |
| [授课](docs/lessons.md) | 安排课程、选例题、课堂练习和课后练习、掌握情况、补课规则 |
| [一轮一轮地训练](docs/rounds.md) | 备赛和日常的每一轮：讲评、补弱、再测 |
| [目标赛事](docs/events.md) | 建立赛事、录入往届资料，差距、训练单和奖项参考怎样计算 |
| [与算砚联动](docs/algohone.md) | 安装算砚，使用它的知识点、难度和标程，请它按弱点组卷、发布题目和创建比赛 |
| [给其他程序调用](docs/api.md) | 签发令牌、限定权限，其他程序怎样读取数据和调用功能 |
| [术语表](docs/glossary.md) | 界面、文档和命令输出中统一使用的名称 |
| [参与开发](docs/contributing.md) | 测试、模拟数据、提交改动、文档放在哪里和怎样写 |
| [发版流程](docs/releasing.md) | 版本号规则，怎样写更新日志，怎样发布一个版本 |
| [更新日志](CHANGELOG.md) | 每个版本多了什么、变了什么、升级要注意什么 |

## 验证情况

| 功能 | 情况 |
|---|---|
| HOJ：登录、读取成绩和代码 | 已在一个真实站点上运行 |
| HOJ：时段分数图 | 已用一场真实的 OI 赛制比赛与榜单核对，得分全部一致。按最高分计分和 ACM 赛制没有实测 |
| Hydro：时段分数图 | **没有在真实站点上验证**。按源码编写，计分结果与 Hydro 自己的函数对照过 |
| 代码讲评：用 Claude Code | 已在 Windows 上用真实比赛的代码运行 |
| 代码讲评：用 Claude API 密钥 | 没有用真实密钥测试 |
| 成绩跟踪、弱点分析 | 已有自动测试。**没有用多场真实比赛验证** |
| 学生与班级 | 已有自动测试。没有用真实班级验证 |
| 目标赛事 | 已有自动测试。**没有用真实的赛事结果验证** |
| 授课 | 已有自动测试。**没有用真实班级验证** |
| 备赛和日常训练 | 已有自动测试。**没有用多场真实比赛验证** |
| 学生个人使用 | 已有自动测试，用模拟的 HOJ 在电脑和手机大小的窗口里走完整个流程。**没有用真实的学生账号验证** |
| 网页 | 已用模拟数据在电脑和手机大小的窗口里运行 |
| 与算砚联动：一键安装 | 已在 Windows 11 和 Linux 上安装、重装和卸载算砚 0.9.0，有没有 Node.js 都试过；在 Linux 上从 0.9.0 升级到 0.10.0 |
| 与算砚联动：网页里使用算砚 | 已用算砚 0.10.0 在 Linux 的 Chromium 中使用，在 Windows 11 的 Chrome 中用过它发布前的版本。0.9.0 在新窗口打开 |
| 与算砚联动：题目资料、组卷 | 已用算砚 0.9.0 和它的示例题运行。**没有用真实题库验证** |
| 与算砚联动：发布题目、创建比赛 | 已用算砚 0.10.0 和它签发的访问令牌，在模拟的 HOJ 上完整运行。**没有在真实站点上验证** |
| 网页里选题、发布、创建比赛 | 已用算砚 0.10.0 在模拟的 HOJ 上走完整个流程。**没有在真实站点上验证** |
| 网页里连接算衡、新建场次、取回成绩 | 只用模拟的算衡运行过。把题目发布进场次没有试过 |
| 与算衡联动：新建场次 | 已用算衡 0.16.0 正式版和它签发的令牌在本机运行。**没有在真实考场使用** |
| 与算衡联动：成绩和代码 | 已用算衡 0.16.0 正式版在本机运行，数据是编的。**没有用真实考试验证** |
| 给其他程序用的接口和令牌 | 自动测试在 Windows 11 和 Linux 上通过，还没有别的程序实际接入 |

## 与算砚、算衡的配合

算迹是整个教学流程的总入口，算砚和算衡（原 SyncOJ）是其中的题目和考场两个环节。三个程序各自独立，都可以单独使用；装齐后可以配合，缺少一个只是少了它的功能：

| 项目 | 负责 | 做什么 |
|---|---|---|
| [算砚 AlgoHone](https://github.com/muyangplus/algohone) | 题目 | 出题、验题、组卷、发布题目和创建比赛 |
| [算衡 AlgoGauge](https://github.com/muyangplus/algogauge) | 考场 | 收代码、评测和汇总成绩 |
| 算迹 AlgoTrace | 学生，以及总入口 | 还原得分变化、讲评代码、成绩跟踪和弱点分析 |

算迹不出题，也不收代码、不评测计分。它对 OJ 只读取，不写入。目前它可以读取算砚的题目资料，请算砚按弱点组卷、发布题目和创建比赛，见[与算砚联动](docs/algohone.md)；可以用令牌在[算衡](docs/getting-data.md#算衡)新建场次、取得考试的成绩和代码。

## 计划

以下都还没有开始做：

- **教师在网页里取得 OJ 比赛**：登录 HOJ、导入 Hydro 的比赛，不再需要命令行。
- **学生个人使用**：赛后补题，用 Hydro 账号登录，打开教师发来的讲评和赛事。
- **组队比赛**：按三人队伍估计离目标赛事多远。
- **算砚的错误解法**：读取题目的错误解法，作为讲评的依据。

## 反馈

遇到问题或有建议时，请[新建 issue](https://github.com/muyangplus/algotrace/issues/new/choose)。issue 是公开的，不要写出学生信息、密码和站点地址。怎样提交改动见[参与开发](docs/contributing.md)。

## 许可证

[Apache License 2.0](LICENSE)
