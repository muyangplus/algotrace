# 算迹 AlgoTrace

还原 Hydro 比赛里每名学生每道题的得分随时间的变化。Python 3.9 以上，没有第三方依赖。

## 用法

需要两个文件，由比赛创建者，或有查看代码权限的账号，在赛后取得：

1. 提交导出包：`contest/<id>/code?all=true`
2. 榜单 JSON：`contest/<id>/scoreboard`，请求头带 `Accept: application/json`

```bash
python -m algotrace export.zip scoreboard.json --out trace.json --html trace.html
```

默认只写学生编号，加 `--names` 才写姓名。程序不联网，也不把压缩包解压到磁盘。

没有真实数据时，用 `python tools/make_mock.py <文件夹>` 生成一场模拟比赛。

## 已知限制

以下都是读 Hydro 源码（提交 9a09451）得出的，还没有用真实站点验证。

- 提交时间取自提交编号，只精确到秒。
- 重测会覆盖原来的得分，导出里看不到重测前的分数。
- 没有代码的提交不在导出包里；它若计入成绩，与榜单核对时会报出来。
- 严格 IOI 比赛导出的是累计得分，不是单份代码的得分。
- 弹性时间比赛的导出里没有个人开始时间，横轴用实际时刻。
- 还不支持作业。

## 测试

```bash
python -m unittest tests.test_algotrace
```

`tests/golden.json` 是用 Hydro 的计分函数对 300 组随机提交算出的结果，
由 `node tools/golden_from_hydro.mjs <Hydro 仓库>` 生成。

## 来源

- 图的画法和颜色参照 SyncOJ 的 `ScoreTimelineChart.vue` 与 `styles.css`（Apache-2.0）。
- 榜单的读法参照 AlgoHone `skills/algohone/hydro-bridge/fetch_results.py`（提交 b0d3bb7，Apache-2.0）。
