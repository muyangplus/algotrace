# 安装与更新

本文说明算迹的安装和更新方法、数据位置，以及备份和卸载方法。

## 安装

需要 [Python](https://www.python.org/downloads/) 3.9 或更高版本。算迹没有必须安装的第三方依赖。取得程序有两种方式。

**下载发布版**：在[发布页](https://github.com/muyangplus/algotrace/releases/latest)下载 `algotrace-<版本>.zip`（0.2.1 及更早的版本为 Source code (zip)），解压后在该文件夹中运行：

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

算迹默认每天从 GitHub 检查一次新版本。检查在网页或 [MCP 服务](agents.md)运行时进行，仅读取公开的发布信息，不发送任何数据。

**0.2.1 及更早的版本没有更新功能，需要先[手动更新](#手动更新)一次。**

### 自动更新

| 情况 | 更新方式 |
|---|---|
| 网页已打开 | 显示更新日志并询问。点击「更新并重新启动」后安装，网页自动重新启动并刷新，网址不变 |
| 网页未打开，Agent 平台中的 MCP 服务正在运行 | 在后台安装，新的会话使用新版本 |
| 两者均未运行 | 不检查。可以使用命令行更新 |
| DeepSeek Harness 中的算迹 | 同样先询问，安装后需要重新启动 DeepSeek Harness，见[插件的更新](embedding.md#更新) |
| 使用 Git 取得，位于 `main` 分支 | 先询问，再快进到该版本的标签，不在后台安装。存在未提交的改动或自己的提交时不更新 |
| 使用 Git 取得，位于其他分支 | 不询问，请自行更新 |

- 选择「稍后」后，同一版本一天内不再询问，仍可以在「设置」的「版本与更新」中更新。
- 讲评、取得比赛、发布题目等操作进行时不更新，请在完成后更新。
- 更新仅替换程序文件，不改动 `data/`，也不改动自行存放在程序文件夹中的其他文件。自行修改过的程序文件将被替换。
- 替换前先在本机试运行新版本。替换失败或中断时，恢复为原有版本；中断后在下次启动时恢复。
- 安装在 Agent 平台用户级位置的技能同时更新。项目级的技能请重新运行 `install`。

也可以使用命令行：

```bash
python -m algotrace update --check      # 仅检查
python -m algotrace update              # 显示更新日志，确认后安装
python -m algotrace update --auto off   # 不询问，也不在后台安装，仅标记新版本
python -m algotrace update --daily off  # 不再每天检查
```

设置环境变量 `ALGOTRACE_NO_UPDATE=1` 后，网页和 MCP 服务不自动检查。

### 下载线路和校验

版本信息、更新日志和安装包的 SHA-256 直接从 GitHub 的接口（`api.github.com`）读取，不经过镜像。安装包从 GitHub 或镜像下载，自动选择最快的线路，失败时更换下一条；内容与 SHA-256 一致才会安装，镜像无法篡改。

无法连接 GitHub 的接口时不能检查更新，请在「版本与更新」的「下载线路和代理」中填写 HTTP 代理，或使用 `--proxy http://127.0.0.1:7890`。未填写时，使用系统的代理设置。`--mirror` 指定下载线路，可选 `auto`、`direct` 和镜像的编号。

镜像清单与算砚共用，由作者在官网维护，下载时读取，最多每 6 小时一次，取不到时使用程序内置的清单。镜像由第三方运营，可能限速或失效。

### 手动更新

更新前请关闭正在运行的算迹，并阅读[更新日志](../CHANGELOG.md)，各版本的“升级须知”列出注意事项。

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
| 程序文件夹中的 `.update/` | 更新设置、检查结果，以及上一版本的程序文件。删除后恢复默认设置，更新进行时请勿删除 |
| 用户文件夹中的 `.algotrace/` | 由算迹安装的算砚；[加密保存密码](credentials.md)使用的密钥文件 `secret.key`。均未使用时不存在。设置环境变量 `ALGOTRACE_HOME` 时，使用该变量指定的位置 |

`data/` 和 `.update/` 已被 git 忽略，不会提交。

## 备份

关闭算迹后，将 `data/` 完整复制到其他位置。恢复时复制回原位置。备份中包含学生姓名和代码，请勿存放在公开位置。已保存的密码和密钥在其他电脑上的使用方法见[加密方式](credentials.md#加密方式)。

## 卸载

请先备份需要保留的数据。由算迹安装算砚的，先运行 `python -m algotrace plugins uninstall algohone`，再删除程序文件夹和用户文件夹中的 `.algotrace/`。
