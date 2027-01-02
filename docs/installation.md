# 安装与更新

本文说明算迹的安装和更新方法、数据位置，以及备份和卸载方法。

## 安装

需要 [Python](https://www.python.org/downloads/) 3.9 或更高版本。算迹没有必须安装的第三方依赖。取得程序有两种方式。

**下载发布版**：在[发布页](https://github.com/muyangplus/algotrace/releases/latest)下载 Source code (zip)，解压后在该文件夹中运行：

```bash
python -m algotrace --version
```

**使用 Git**：需要 [Git](https://git-scm.com/downloads)。此方式取得最新的 `main`，可能包含尚未发布的改动。

```bash
git clone https://github.com/muyangplus/algotrace.git
cd algotrace
python -m algotrace --version
```

Windows 上没有 `python` 命令时，请将命令中的 `python` 替换为 `py -3`。

部分功能需要其他程序，可以在使用前安装：

| 功能 | 需要 |
|---|---|
| [代码讲评](review.md) | `g++`，以及任意一种[讲评方式](review.md#讲评方式) |
| [与算砚联动](algohone.md) | 算砚，可以[由算迹安装](algohone.md#安装算砚) |

## 更新

算迹不自动更新，也不联网检查新版本。更新前请关闭正在运行的算迹，并阅读[更新日志](../CHANGELOG.md)，各版本的“升级须知”列出注意事项。

**下载发布版**：下载新版本的压缩包并解压到新文件夹，再将旧文件夹中的 `data/` 复制到新文件夹。数据默认保存在程序文件夹的 `data/` 中，不复制则新版本中没有原有数据。

**使用 Git**：在 `algotrace` 文件夹中运行以下命令。更新不会改动 `data/` 中的数据。

```bash
git pull
python -m algotrace --version
```

`git pull` 提示存在本地改动时，说明程序文件已被修改。请先用 `git stash` 暂存改动，更新后用 `git stash pop` 恢复。

算砚需要单独更新，见[安装算砚](algohone.md#安装算砚)。

## 数据位置

| 位置 | 内容 |
|---|---|
| 程序文件夹中的 `data/` | 比赛、代码、讲评、班级、目标赛事和[令牌](api.md)记录，其中包含学生姓名。使用 `--out` 指定其他位置时，数据保存在指定的文件夹中 |
| 用户文件夹中的 `.algotrace/` | 由算迹安装的算砚；[加密保存密码](credentials.md)使用的密钥文件 `secret.key`。均未使用时不存在。设置环境变量 `ALGOTRACE_HOME` 时，使用该变量指定的位置 |

`data/` 已被 git 忽略，不会提交。

## 备份

关闭算迹后，将 `data/` 完整复制到其他位置。恢复时复制回原位置。备份中包含学生姓名和代码，请勿存放在公开位置。已保存的密码和密钥在其他电脑上的使用方法见[加密方式](credentials.md#加密方式)。

## 卸载

请先备份需要保留的数据。由算迹安装算砚的，先运行 `python -m algotrace plugins uninstall algohone`，再删除程序文件夹和用户文件夹中的 `.algotrace/`。
