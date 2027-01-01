# 安装与更新

本文说明怎样取得算迹、怎样更新、数据保存在哪里，以及怎样备份和卸载。

## 安装

需要 [Python](https://www.python.org/downloads/) 3.9 或更高版本，以及 [Git](https://git-scm.com/downloads)。算迹没有必须安装的第三方依赖。

```bash
git clone https://github.com/muyangplus/algotrace.git
cd algotrace
python -m algotrace --version
```

不用 Git 时，在[发布页](https://github.com/muyangplus/algotrace/releases/latest)下载 Source code (zip)，解压后在那个文件夹里运行同样的 `python` 命令。

`git clone` 取得的是最新的 `main`，可能含有还没有发布的改动。只想用发布的版本，就用上面的压缩包。

Windows 上没有 `python` 命令时，把命令里的 `python` 换成 `py -3`。

有些功能还需要别的程序，用到时再装：

| 功能 | 需要 |
|---|---|
| [代码讲评](review.md) | `g++`，以及已登录的 Claude Code 或 Claude API 密钥 |
| [与算砚联动](algohone.md) | 算砚，可以[由算迹安装](algohone.md#安装算砚) |

## 更新

算迹不会自己更新，也不会联网检查新版本。更新前先关掉正在运行的算迹，再在 `algotrace` 文件夹里运行：

```bash
git pull
python -m algotrace --version
```

更新前看一下[更新日志](../CHANGELOG.md)，每个版本的“升级须知”写明要注意什么。更新不会改动 `data/` 里的数据。

用压缩包安装的，下载新版本的压缩包，解压到新的文件夹，再把旧文件夹里的 `data/` 复制过去。

`git pull` 提示本地有改动时，说明你改过程序文件。先用 `git stash` 收起自己的改动，更新后再用 `git stash pop` 放回来。

算砚单独更新，见[安装算砚](algohone.md#安装算砚)。

## 数据在哪里

| 位置 | 内容 |
|---|---|
| `data/`，在 `algotrace` 文件夹里 | 比赛、代码、讲评、班级、目标赛事和[给其他程序的令牌](api.md)记录，其中有学生姓名。用 `--out` 换过位置的，在你指定的文件夹 |
| 用户文件夹里的 `.algotrace/` | 由算迹安装的算砚。没有安装过就没有这个文件夹。设置了 `ALGOTRACE_HOME` 的，在那个位置 |

`data/` 不会被 git 提交。

## 备份

关掉算迹，把 `data/` 整个复制到别处。恢复时复制回原来的位置。备份里有学生姓名和代码，不要放在公开的地方。

## 卸载

先备份需要的数据。由算迹安装过算砚的，先运行 `python -m algotrace plugins uninstall algohone`。然后删除 `algotrace` 文件夹和用户文件夹里的 `.algotrace/`。
