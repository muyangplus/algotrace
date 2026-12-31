# 算迹 AlgoTrace

还原 Hydro 和 HOJ 比赛里每名学生每道题的得分随时间的变化。Python 3.9 以上，没有第三方依赖。

## 用法

### Hydro

需要两个文件，由比赛创建者，或有查看代码权限的账号，在赛后取得：

1. 提交导出包：`contest/<id>/code?all=true`
2. 榜单 JSON：`contest/<id>/scoreboard`，请求头带 `Accept: application/json`

```bash
python -m algotrace export.zip scoreboard.json --out trace.json --html trace.html
```

### HOJ

需要一个 JSON，由比赛信息、题目、提交列表和榜单四个接口的返回拼成，格式见 `algotrace/hoj.py`。
只用提交列表里的得分，不需要读代码；能看到比赛提交列表的账号就可以取得。

```bash
python -m algotrace hoj.json --out trace.json --html trace.html
```

### 通用

默认只写学生编号，加 `--names` 才写姓名。程序不联网，也不把压缩包解压到磁盘。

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

提交只集中在比赛的一小段时间时，横轴只画有提交的那一段。

## 测试

```bash
python -m unittest tests.test_algotrace
```

`tests/golden.json` 是用 Hydro 的计分函数对 300 组随机提交算出的结果，
由 `node tools/golden_from_hydro.mjs <Hydro 仓库>` 生成。

## 与算砚、SyncOJ 的配合

三个项目各管一段，都可以单独使用：

- [算砚 AlgoHone](https://github.com/muyangplus/algohone) 管题目：出题、验题、组卷和发布。
- [SyncOJ](https://github.com/muyangplus/syncoj) 管考场：收代码、评测、汇总成绩。
- 算迹 AlgoTrace 管学生：赛后还原得分变化，以后用来点评代码。

目前算迹只读取 Hydro 和 HOJ 的数据，和另外两个项目还没有打通。以下是计划，都还没有开始做：

- 从算砚读取题目的标程、错解和知识点，作为点评代码的依据。
- 从 SyncOJ 只读获取考场的成绩和各版本代码，画同样的时段分数图。

## 许可证

[Apache License 2.0](LICENSE)
