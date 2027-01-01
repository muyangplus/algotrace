# 学生与班级

本文说明班级和分组的建立方法、学生所在班级的调整方法，以及调整对统计的影响。

可以在[网页](web.md)的「学生与班级」中操作，也可以使用以下命令，结果相同。

## 建立班级和分组

数量不限。类型有三种：`teach` 授课，`prep` 备赛，`day` 日常。

```bash
python -m algotrace group new 普及组基础课 --kind teach
python -m algotrace group new "CSP 备赛组" --kind prep
python -m algotrace group list               # 列出班级、分组及其学生
```

`group rename <名称> <新名称>` 重命名，`group remove <名称>` 删除无成员记录的班级或分组。

## 调整班级

加入、升组、转班和退出均使用 `group move`。`--to` 指定加入的班级或分组，`--leave` 指定离开的班级或分组，可以仅指定其中一项：

```bash
python -m algotrace group move S1 S2 S3 --to 普及组基础课                              # 加入
python -m algotrace group move S1 S2 --leave 普及组基础课 --to 提高组算法课 --day 2027-03-01   # 升组、转班
python -m algotrace group move S3 --leave 普及组基础课                                # 退出
```

- 仅指定 `--to` 时，学生保留在原有班级中。一名学生可以同时属于多个班级或分组。
- `--day` 为生效日期，默认今天，可以早于或晚于今天。离开当天不再计为成员。
- 先列出调整内容，输入 `y` 后执行。任一学生不满足条件时，全部不调整。
- 在网页中启用[补课规则](lessons.md#补课规则)后，加入授课班级时列出待补课的课程。该规则默认关闭。
- `group undo` 撤销最近一次调整。

学生编号来自已取得的比赛。未参加过比赛的学生暂时无法加入。

## 对统计的影响

```bash
python -m algotrace track --group 普及组基础课
```

- **全体数据**仅计入比赛开始当天属于该班级或分组的学生，因此之后的调整不影响历史统计。
- **学生的成绩、讲评和弱点**始终包含全部历史数据，不受班级影响。
- 比赛当天班级中无成员参加时，学生与该比赛的全部参加者比较。

## 数据位置

`data/roster.json` 保存班级、分组和成员记录，仅包含学生编号，不包含姓名。
