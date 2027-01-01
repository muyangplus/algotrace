# 与算砚联动

本文说明怎样使用[算砚 AlgoHone](https://github.com/muyangplus/algohone) 里已有的题目资料，以及怎样请算砚按弱点组卷、发布题目和创建比赛。

先用 [`connect`](getting-data.md#登录-hoj) 取得比赛。以下示例假设算砚的题目放在 `D:\题目`。算迹不修改这个文件夹里的文件。

## 安装算砚

没有安装算砚时，只是少了组卷、发布题目和创建比赛，其他功能照常使用。查看装了没有、各能做什么：

```bash
python -m algotrace plugins
```

由算迹安装，以后更新也用这条命令：

```bash
python -m algotrace plugins install algohone
```

- 装在你的用户文件夹的 `.algotrace` 里，不需要管理员权限，不改动电脑上已有的 Node.js、npm 和 PATH。想换位置时设置环境变量 `ALGOTRACE_HOME`。
- 电脑上没有 Node.js 20 或更高版本时，会一起下载官方的 Node.js，只给算砚用。
- 从 npm 官方下载，连不上时改用国内镜像 npmmirror。下载后先核对校验值并试运行，成功了才换上；断网或中断时，原来的版本不受影响。
- 只装正式版，不会自己更新。

卸载用 `python -m algotrace plugins uninstall algohone`，只删除程序，题目、站点连接和比赛计划都会保留。

自己用 `npm install -g @muyangplus/algohone` 装过 0.10.0 或更高版本的，可以直接使用。

## 使用题目资料

```bash
python -m algotrace algohone link D:\题目
```

它找出比赛里的题是算砚的哪道题，把知识点、难度和标程用到算迹。这一步只读题目文件夹，不需要安装算砚。

- **自动对应**：算砚记录的发布位置，与比赛的站点和题号都相同。
- **由你确认**：只有标题相同的题会列出来，核对后用 `--same 比赛文件夹名/题号 题目` 确认。
- **知识点**：你确认过的不会被覆盖。算迹还不认识你在算砚里自己添加的知识点，会列出来，不计入。
- **标程**：放进比赛文件夹的 `given/<题号>/`，已经有标程时不动。放入新标程后，下次讲评会重新[备题](review.md)。

以前取得的比赛没有保存题目在站点上的题号，重新运行一次 `connect` 就会补上。

## 按弱点组卷

这一步由算砚选题。这一步和后面两步要先[安装算砚](#安装算砚)。

```bash
python -m algotrace algohone pick D:\题目 --student S3         # 按一名学生的弱点，只看结果
python -m algotrace algohone pick D:\题目 --save "贪心补弱"    # 按全体学生的弱点，存成算砚的比赛计划
```

默认取最弱的 3 个知识点，每个选 1 道，可以用 `--topics`、`--count` 和 `--difficulty 3-5` 调整。[弱点](tracking.md)的算法与成绩跟踪相同。

- 只选题面、标程和数据齐全的题。题目不够时会说明差几道，不保存比赛计划。
- 默认不选其他比赛计划用过的题，加 `--repeat` 允许。

## 发布题目

算迹对 OJ 只读取，不写入。发布题目和创建比赛都交给算砚做，用的是算砚里的站点连接，与在算砚的面板里操作相同。

先打开算砚，在它的「OJ」页添加站点连接，已经加过的可以直接用：

```bash
python -m algotrace algohone open D:\题目                     # 在浏览器里打开算砚
python -m algotrace algohone sites D:\题目                    # 查看已有的连接
python -m algotrace algohone sites D:\题目 --places school    # 查看可以发布到哪些团队或域
```

再发布，题目写它在文件夹里的位置：

```bash
python -m algotrace algohone publish D:\题目 贪心/apple 贪心/pear --site school
```

1. 算砚没有保存登录时输入密码。密码只交给算砚登录，算迹不保存。
2. 先全部预演，并和 OJ 上的题目核对。有一道题不能发布，就都不发布。
3. 列出站点、每道题是新建还是更新、会改动什么，输入 `y` 才继续。

新建的题目会先隐藏，公开要到 OJ 上设置。发布到 HOJ 的团队或 Hydro 的域用 `--place 编号`。中途失败时，已经发布的不会撤回，再运行一次只发布剩下的。

## 创建比赛

比赛的题目来自算砚的比赛计划，可以用上面的 `pick --save` 得到，也可以在算砚里组卷。题目要先发布到同一个站点。

```bash
python -m algotrace algohone contest D:\题目 贪心补弱 --site school --start 2027-03-01T08:30 --hours 3.5 --rule oi
```

同样先预演，列出时间、赛制和题目，输入 `y` 才创建。开始时间按你电脑的时区。

| 站点 | 赛制 | 创建比赛需要的权限 |
|---|---|---|
| Hydro | `oi`、`ioi`、`acm` | 域中的“创建比赛”权限 |
| HOJ | `oi`、`acm` | 全站比赛要超级管理员、管理员或题目管理员；团队比赛要团队管理员 |

QDUOJ、UOJ 和 DOMjudge 也由算砚支持，算迹没有测试过。算衡（原 SyncOJ）的场次要在它的后台创建；把题目发布进场次用 `--place 场次编号`，登录时输入算衡的访问令牌，算迹没有测试过。
