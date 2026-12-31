# 算迹 AlgoTrace

算迹 AlgoTrace，给信息学教师用的比赛讲评工具：看清每名学生每道题的得分怎样变化，讲明白每份代码错在哪里、怎样改对。

- **取得比赛数据**：登录 HOJ 取得成绩、题面和代码，或读取 Hydro 导出的文件。学生用编号表示，代码先去掉身份信息。
- **时段分数图**：还原每次提交之后的得分，并与榜单核对。
- **代码讲评**：用 Claude 讲解一份学生代码的思路和错误，给出真实运行得到的反例，在学生自己的写法上改对，再在本机验证。

## 快速开始

需要 Python 3.9 或更高版本，没有必须安装的第三方依赖。以下命令在仓库根目录运行。

**1. 取得一场 HOJ 比赛**，按提示输入用户名和密码：

```bash
python -m algotrace connect https://oj.example.com/contest/1001
```

数据存进 `data/oj.example.com-1001/`，打开其中的 `report.html` 就是时段分数图。

**2. 讲评代码**，还需要 `g++` 和已登录的 [Claude Code](https://code.claude.com/docs)，也可以改用 Claude API 密钥：

```bash
python -m algotrace review data/oj.example.com-1001
```

使用 Hydro 时，见[取得比赛数据](docs/getting-data.md#hydro)。

## 文档

| 文档 | 内容 |
|---|---|
| [取得比赛数据](docs/getting-data.md) | 登录 HOJ、Hydro 导出文件、需要的权限、文件位置、怎样去掉身份信息 |
| [时段分数图](docs/timeline.md) | 怎样看图、怎样与榜单核对、支持的赛制与限制 |
| [代码讲评](docs/review.md) | 备题、讲评、标程和测试数据、调用 Claude 的两种方式、运行代码的限制 |
| [术语表](docs/glossary.md) | 界面、文档和命令输出中统一使用的名称 |
| [参与开发](docs/contributing.md) | 测试、模拟数据、文档放在哪里和怎样写 |

## 验证情况

| 功能 | 情况 |
|---|---|
| HOJ：登录、读取成绩和代码 | 已在一个真实站点上运行 |
| HOJ：时段分数图 | 已用一场真实的 OI 赛制比赛与榜单核对，得分全部一致。按最高分计分和 ACM 赛制没有实测 |
| Hydro：时段分数图 | **没有在真实站点上验证**。按源码编写，计分结果与 Hydro 自己的函数对照过 |
| 代码讲评：用 Claude Code | 已在 Windows 上用真实比赛的代码运行 |
| 代码讲评：用 Claude API 密钥 | 没有用真实密钥测试 |

## 与算砚、SyncOJ 的配合

三个项目各管一段，都可以单独使用：

| 项目 | 负责 | 做什么 |
|---|---|---|
| [算砚 AlgoHone](https://github.com/muyangplus/algohone) | 题目 | 出题、验题、组卷和发布 |
| [SyncOJ](https://github.com/muyangplus/syncoj) | 考场 | 收代码、评测和汇总成绩 |
| 算迹 AlgoTrace | 学生 | 还原得分变化，讲评代码 |

算迹不出题，也不收代码、不评测计分。目前它只读取 HOJ 和 Hydro 的数据，和另外两个项目还没有打通。以下是计划，都还没有开始做：

- 从算砚读取题目的标程、错误解法和知识点，作为讲评的依据。
- 从 SyncOJ 只读获取一场考试的成绩和各版本代码，画同样的时段分数图。

## 许可证

[Apache License 2.0](LICENSE)
