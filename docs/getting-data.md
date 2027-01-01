# 取得比赛数据

本文说明怎样从 HOJ 和 Hydro 取得一场比赛，需要什么权限，数据存在哪里，以及怎样去掉身份信息。

| 来源 | 方式 | 时段分数图 | 代码讲评 |
|---|---|---|---|
| HOJ | [登录后自动取得](#登录-hoj) | 可以 | 可以 |
| HOJ | [自己准备 JSON](#hoj-数据文件) | 可以 | 不可以 |
| Hydro | [两个导出文件](#hydro) | 可以 | 还不支持 |

算迹只读取，不修改站点上的任何内容。

## 登录 HOJ

```bash
python -m algotrace connect https://oj.example.com/contest/1001
```

1. 按提示输入用户名和密码。
2. 先生成时段分数图，再从新到旧逐份取得代码。读取出错会自动重试。
3. 完成后按回车再取一次，只下载新的代码；输入 `q` 退出。比赛进行中也可以使用。

| 选项 | 作用 |
|---|---|
| `--out <文件夹>` | 存放位置，默认 `data` |
| `--once` | 只取一次就退出 |

**权限**：读取代码需要比赛创建者、超级管理员或团队管理员的账号。其他账号只能取得成绩。

**密码**：密码和登录令牌只留在内存里，不写进文件，退出后就没有了。也可以用环境变量 `HOJ_USER`、`HOJ_PASSWORD` 或 `HOJ_TOKEN` 提供。登录不影响浏览器里已有的登录。

### 文件位置

一场比赛一个文件夹，例如 `data/oj.example.com-1001/`：

| 位置 | 内容 |
|---|---|
| `report.html` | 时段分数图 |
| `contest.json`、`trace.json` | 成绩和提交，学生用编号表示 |
| `problems/` | 题面和题目标签 |
| `code/` | 去掉身份信息的代码，文件名是“学生-题目-第几次提交” |
| `prep/`、`review/` | 备题结果、讲评结果，见[代码讲评](review.md) |
| `given/` | 你放进去的标程和测试数据，见[代码讲评](review.md#标程和测试数据) |
| `connect.log` | 运行记录和错误原因，不含密码 |
| `private/` | 编号与姓名的对照，以及不能确定是否含有身份信息的代码。**不要发给别人或模型** |

同一站点的各场比赛使用相同的学生编号。跨比赛的文件见[成绩跟踪和弱点分析](tracking.md#数据保存在哪里)。

### 怎样去掉身份信息

存进 `code/` 之前，清空注释，隐去题面里没有出现过的字符串，替换标识符里的用户名。行号不变。

写成拼音或缩写的变量名认不出来，除非它与用户名相同。

## Hydro

需要两个文件，由比赛创建者，或有查看代码权限的账号，在赛后取得：

1. 提交导出包：`contest/<id>/code?all=true`
2. 榜单 JSON：`contest/<id>/scoreboard`，请求头带 `Accept: application/json`

```bash
python -m algotrace export.zip scoreboard.json --out trace.json --html trace.html
```

| 选项 | 作用 |
|---|---|
| `--out <文件>` | 必填，写出还原后的数据 |
| `--html <文件>` | 同时写出时段分数图 |
| `--names` | 写入学生姓名，默认只写编号 |
| `--note <文字>` | 显示在图顶部的说明 |

这条命令不联网，也不把压缩包解压到磁盘。Hydro 部分还没有在真实站点上验证，限制见[时段分数图](timeline.md#hydro)。

## HOJ 数据文件

不想登录时，可以自己准备一个 JSON，由比赛信息、题目、提交列表和榜单四个接口的返回拼成，格式见 [`algotrace/hoj.py`](../algotrace/hoj.py) 开头的说明。
能看到比赛提交列表的账号就可以取得，不需要读取代码的权限。选项与 Hydro 相同。

```bash
python -m algotrace hoj.json --out trace.json --html trace.html
```
