# 学生与班级

本文说明怎样建立班级和分组，怎样调整学生在哪个班里，以及这些变动怎样影响统计。

可以在[网页](web.md)的“学生与班级”里做，也可以用下面的命令，结果相同。

## 建立班级和分组

数量不限。类型有三种：`teach` 授课，`prep` 备赛，`day` 日常。

```bash
python -m algotrace group new 普及组基础课 --kind teach
python -m algotrace group new "CSP 备赛组" --kind prep
python -m algotrace group list               # 列出班级、分组和里面的学生
```

`group rename <名称> <新名称>` 改名，`group remove <名称>` 删除从来没有过成员的班级或分组。

## 调整班级

加入、升组、转班和退出都用 `group move`。`--to` 是去哪里，`--leave` 是离开哪里，可以只写一个：

```bash
python -m algotrace group move S1 S2 S3 --to 普及组基础课                              # 加入
python -m algotrace group move S1 S2 --leave 普及组基础课 --to 提高组算法课 --day 2027-03-01   # 升组、转班
python -m algotrace group move S3 --leave 普及组基础课                                # 退出
```

- 只写 `--to` 时，学生同时留在原来的班里。一名学生可以同时在几个班或组里。
- `--day` 是从哪天起，默认今天，也可以写以前或以后的日期。离开当天已经不算在内。
- 先列出改动，输入 `y` 后才改。有一名学生不能这样改，就全部不改。
- 在网页里打开[补课规则](lessons.md#补课规则)后，加入授课班时会列出要补的课。默认不用。
- 改错了运行 `group undo`，撤销最近一次变动。

学生编号来自取得的比赛。没有参加过比赛的学生还不能加入。

## 怎样影响统计

```bash
python -m algotrace track --group 普及组基础课
```

- **全体的数字**只计入比赛开始当天在这个班或组里的学生，所以以后调整班级不会改变以前的统计。
- **学生自己的成绩、讲评和弱点**始终是全部历史，不受班级影响。
- 比赛当天班里还没有人参加时，学生与参加这场比赛的所有人比较。

## 数据保存在哪里

`data/roster.json` 保存班级、分组和成员记录，里面只有学生编号，没有姓名。
