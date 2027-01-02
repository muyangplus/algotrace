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

<p align="center"><a href="https://www.muyangplus.top/projects/algotrace/">项目主页</a></p>

算迹 AlgoTrace，信息学竞赛的全流程跟踪教学平台：从每场比赛的成绩和提交出发，讲评代码，跟踪每名学生的成绩变化，分析学生的弱点，为后续教学和训练安排提供依据。

![备赛组的首页：当前轮次的进度、每名学生与目标的差距、待办事项（模拟数据）](docs/images/home.png)

| 环节 | 内容 | 进度 |
|---|---|---|
| 取得数据 | 登录 HOJ 取得成绩、题面和代码，读取 Hydro 导出的文件，或使用令牌从算衡取得考试。学生以编号表示，代码预先去除身份信息 | 已可用 |
| 还原过程 | 用[时段分数图](docs/timeline.md)显示一场比赛中每次提交后的得分，并与榜单核对 | 已可用 |
| 讲评代码 | 用 Claude Code、Codex 等平台或 API 讲解思路和错误，给出实际运行得到的反例，在学生原有写法的基础上改正，并在本机验证 | 已可用 |
| 成绩跟踪 | 汇总学生的多场比赛，分析成绩变化 | 已可用 |
| 弱点分析 | 按知识点汇总多场比赛的得分，找出学生和全体的弱点 | 已可用 |
| 学生与班级 | 建立多个班级和分组，学生可以同时属于多个班级，调整班级时保留历史记录和统计 | 已可用 |
| 目标赛事 | 建立任意赛事，录入往届题目、考纲和分数线，分析每名学生的差距和优先训练的知识点 | 已可用 |
| 授课 | 安排班级课程，覆盖备课、讲课和课后练习，查看每名学生的掌握情况 | 已可用，安装算砚后可以直接创建练习 |
| 备赛和日常训练 | 每场比赛后讲评难题，按弱点分组补弱，并在下一场比赛中再测 | 已可用，安装算砚后可以直接发布练习、创建比赛 |
| 学生个人使用 | 学生使用个人 OJ 账号，仅取得和查看本人的成绩、代码、弱点和目标，比赛结束前不提供讲评 | 已可用，支持 HOJ |
| 题目 | 在网页中安装和使用算砚，出题、验题、造数据、选题、发布题目和创建比赛 | 已可用，算砚 0.10.0 或更高版本可嵌入页面 |

各项功能在真实站点上的验证情况见[下文](#验证情况)，后续安排见[计划](#计划)。

## 界面

截图中的学生、比赛、成绩和题目均为模拟数据。

| | |
|---|---|
| ![时段分数图（模拟数据）](docs/images/timeline.png)<br>[时段分数图](docs/timeline.md)：每次提交后的得分 | ![代码讲评（模拟数据）](docs/images/review.png)<br>[代码讲评](docs/review.md)：思路、错误、反例和改法 |
| ![成绩跟踪（模拟数据）](docs/images/student.png)<br>[成绩跟踪](docs/tracking.md)：一名学生的多场比赛 | ![弱点分析（模拟数据）](docs/images/weakness.png)<br>[弱点分析](docs/tracking.md)：各知识点的得分率 |
| ![目标赛事（模拟数据）](docs/images/event.png)<br>[目标赛事](docs/events.md)：与往届题目的差距 | ![授课（模拟数据）](docs/images/lesson.png)<br>[授课](docs/lessons.md)：上课前后的掌握情况 |
| ![发布练习（模拟数据）](docs/images/publish.png)<br>[备赛和日常训练](docs/rounds.md)：按弱点分组，发布前先预演 | ![网页中的算砚（模拟数据）](docs/images/problems.png)<br>[题目](docs/algohone.md)：在网页中使用算砚 |

## 快速开始

需要 Python 3.9 或更高版本，没有必须安装的第三方依赖。

首先取得程序：在[发布页](https://github.com/muyangplus/algotrace/releases/latest)下载 Source code (zip) 并解压。以下命令均在解压后的文件夹中运行。

也可以使用 Git 取得最新的 `main`，其中可能包含尚未发布的改动：

```bash
git clone https://github.com/muyangplus/algotrace.git
cd algotrace
```

更新和备份见[安装与更新](docs/installation.md)。

**1. 取得 HOJ 比赛**，按提示输入用户名和密码：

```bash
python -m algotrace connect https://oj.example.com/contest/1001
```

数据保存在 `data/oj.example.com-1001/` 中，其中的 `report.html` 为时段分数图。

**2. 讲评代码**，需要 `g++` 和已登录的 [Claude Code](https://code.claude.com/docs)，也可以使用[其他平台或 API 密钥](docs/review.md#讲评方式)：

```bash
python -m algotrace review data/oj.example.com-1001
```

**3. 查看成绩变化和弱点**，取得多场比赛后打开网页：

```bash
python -m algotrace web
```

学生个人使用时，直接运行第 3 步，点击「选择个人使用」，见[学生个人使用](docs/personal.md)。

使用 Hydro 时，见[取得比赛数据](docs/getting-data.md#hydro)。

## 文档

| 文档 | 内容 |
|---|---|
| [安装与更新](docs/installation.md) | 安装、自动更新、数据位置、备份和卸载 |
| [取得比赛数据](docs/getting-data.md) | 登录 HOJ、Hydro 导出文件、使用令牌从算衡取得、所需权限、文件位置、去除身份信息的方法 |
| [保存密码和密钥](docs/credentials.md) | 加密保存 OJ 密码、算衡令牌和 API 密钥，主密码，能够防范和无法防范的情况 |
| [时段分数图](docs/timeline.md) | 查看方法、与榜单核对、支持的赛制和限制 |
| [代码讲评](docs/review.md) | 备题、讲评、标程和测试数据、讲评方式、运行代码的限制 |
| [在 Agent 平台中使用](docs/agents.md) | 安装到 Claude Code、Codex、Cursor 等平台，MCP 工具，权限 |
| [成绩跟踪和弱点分析](docs/tracking.md) | 成绩变化和弱点的计算方法，填写知识点，对应不同站点的账号 |
| [学生与班级](docs/groups.md) | 建立班级和分组，调整学生所在的班级，对统计的影响 |
| [网页](docs/web.md) | 在浏览器中使用算迹，各页面的功能 |
| [在其他程序中使用网页](docs/embedding.md) | 安装 DeepSeek Harness 插件，将网页嵌入其他网页 |
| [学生个人使用](docs/personal.md) | 学生使用个人账号查看本人的成绩、弱点和目标，保存的内容 |
| [授课](docs/lessons.md) | 安排课程、选择例题、课堂练习和课后练习、掌握情况、补课规则 |
| [训练轮次](docs/rounds.md) | 备赛和日常训练的轮次：讲评、补弱、再测 |
| [目标赛事](docs/events.md) | 建立赛事、录入往届资料，差距、训练单和奖项参考的计算方法 |
| [与算砚联动](docs/algohone.md) | 安装算砚，使用算砚的知识点、难度和标程，按弱点组卷，发布题目，创建比赛 |
| [对外接口](docs/api.md) | 签发令牌、限定权限，供其他程序读取数据和调用功能 |
| [术语表](docs/glossary.md) | 界面、文档和命令输出中统一使用的名称 |
| [参与开发](docs/contributing.md) | 测试、模拟数据、提交改动、文档结构和文字规范 |
| [发版流程](docs/releasing.md) | 版本号规则、更新日志的写法、发版步骤 |
| [更新日志](CHANGELOG.md) | 各版本的新增功能、变化和升级须知 |

## 验证情况

| 功能 | 情况 |
|---|---|
| HOJ：登录、读取成绩和代码 | 已在一个真实站点上运行 |
| HOJ：时段分数图 | 已用一场真实的 OI 赛制比赛与榜单核对，得分全部一致。按最高分计分和 ACM 赛制尚未实测 |
| Hydro：时段分数图 | **尚未在真实站点上验证**。依据源码编写，计分结果已与 Hydro 的计分函数核对 |
| 代码讲评：用 Claude Code | 已在 Windows 上用真实比赛的代码运行 |
| 代码讲评：用其他 Agent 平台 | 仅用模拟命令测试 |
| 代码讲评：用 API | 仅用模拟服务测试，尚未使用真实密钥 |
| 加密保存密码和密钥 | 自动测试在 Windows 和 Linux 上通过，macOS 尚未测试。**尚未使用真实的账号和密钥验证** |
| MCP 服务和安装 | 已在 Claude Code 中用模拟数据运行，其他平台尚未实际使用 |
| 成绩跟踪、弱点分析 | 已有自动测试。**尚未使用多场真实比赛验证** |
| 学生与班级 | 已有自动测试。**尚未使用真实班级验证** |
| 目标赛事 | 已有自动测试。**尚未使用真实的赛事结果验证** |
| 授课 | 已有自动测试。**尚未使用真实班级验证** |
| 备赛和日常训练 | 已有自动测试。**尚未使用多场真实比赛验证** |
| 学生个人使用 | 已有自动测试，已使用模拟的 HOJ 在电脑和手机尺寸的窗口中完成全部流程。**尚未使用真实的学生账号验证** |
| 网页 | 已使用模拟数据在 Chromium 的电脑和手机尺寸的窗口中运行，其他浏览器尚未测试 |
| 自动更新 | 已有自动测试，已在 Windows 上使用命令行从 GitHub 和加速源查询、下载真实的 0.3.0，并使用自动选择的线路完成安装，已在 Linux 的 Chromium 中使用模拟的新版本完成更新和重新启动。**官网线路和后台自动安装尚未实际验证**，加速源 ghfast.top 在测试时无法连接 |
| DeepSeek Harness 插件 | 已在 Linux 上使用 DeepSeek Harness 0.4.0-rc.2 和算砚 0.11.0 运行。尚未在 Windows 上测试，尚未测试从 GitHub 安装 |
| 嵌入其他网页 | 已在 Linux 的 Chromium 中使用模拟网页测试 |
| 与算砚联动：安装算砚 | 已在 Windows 11 和 Linux 上安装、重装和卸载算砚 0.9.0，覆盖已安装和未安装 Node.js 的情况；在 Linux 上从 0.9.0 升级到 0.10.0，并安装 0.11.1 |
| 与算砚联动：网页中使用算砚 | 已在 Linux 的 Chromium 中使用算砚 0.10.0 和 0.11.1，在 Windows 11 的 Chrome 中使用其发布前的版本。0.9.0 在新窗口打开 |
| 与算砚联动：题目资料、组卷 | 已使用算砚 0.9.0 及其示例题运行。**尚未使用真实题库验证** |
| 与算砚联动：发布题目、创建比赛 | 已使用算砚 0.10.0 及其签发的访问令牌，在模拟的 HOJ 上完成全部流程。**尚未在真实站点上验证** |
| 网页中选题、发布、创建比赛 | 已使用算砚 0.10.0 在模拟的 HOJ 上完成全部流程。**尚未在真实站点上验证** |
| 网页中连接算衡、新建场次、取得成绩 | 仅使用模拟的算衡运行。尚未测试将题目发布到场次 |
| 与算衡联动：新建场次 | 已使用算衡 0.16.0 正式版及其签发的令牌在本机运行。**尚未在真实考场使用** |
| 与算衡联动：成绩和代码 | 已使用算衡 0.16.0 正式版和模拟数据在本机运行。**尚未使用真实考试验证** |
| 对外接口和令牌 | 自动测试在 Windows 11 和 Linux 上通过，尚无其他程序实际接入 |

## 与算砚、算衡的配合

算迹是整个教学流程的总入口，算砚和算衡（原 SyncOJ）是其中的题目和考场两个环节。三个程序相互独立，均可单独使用，也可以联动；未安装其中一个时，仅相应功能不可用：

| 项目 | 负责 | 功能 |
|---|---|---|
| [算砚 AlgoHone](https://github.com/muyangplus/algohone) | 题目 | 出题、验题、组卷、发布题目和创建比赛 |
| [算衡 AlgoGauge](https://github.com/muyangplus/algogauge) | 考场 | 收代码、评测和汇总成绩 |
| 算迹 AlgoTrace | 学生，以及总入口 | 还原得分变化、讲评代码、成绩跟踪和弱点分析 |

算迹不提供出题、收代码和评测功能，对 OJ 仅读取，不写入。目前算迹可以读取算砚的题目资料，并通过算砚按弱点组卷、发布题目和创建比赛，见[与算砚联动](docs/algohone.md)；也可以使用令牌在[算衡](docs/getting-data.md#算衡)新建场次、取得考试的成绩和代码。

## 计划

以下功能尚未开始开发：

- **教师在网页中取得 OJ 比赛**：登录 HOJ、导入 Hydro 比赛，无需使用命令行。
- **学生个人使用**：赛后补题，使用 Hydro 账号登录，打开教师提供的讲评和赛事。
- **组队比赛**：按三人队伍估计与目标赛事的差距。
- **算砚的错误解法**：读取题目的错误解法，作为讲评的依据。

## 反馈

遇到问题或有建议时，请[新建 issue](https://github.com/muyangplus/algotrace/issues/new/choose)。issue 公开可见，请勿包含学生信息、密码和站点地址。提交改动的方法见[参与开发](docs/contributing.md)。

## 许可证

[Apache License 2.0](LICENSE)
