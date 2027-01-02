# 发版流程

本文说明版本号规则、更新日志的写法和发版步骤。合并 PR 不等于发版，发版由仓库所有者决定。

已发布的版本见 [Releases](https://github.com/muyangplus/algotrace/releases)。

## 版本号

版本号写在 `algotrace/__init__.py`，格式是 `主版本.次版本.修订号`。根目录的 `package.json` 供 DeepSeek Harness 安装插件使用，版本号须同步修改，测试会核对。

| 改动 | 版本号变化 | 示例 |
|---|---|---|
| 仅修复问题 | 修订号加 1 | 0.1.0 → 0.1.1 |
| 增加功能，或 1.0.0 之前有不兼容的改动 | 次版本加 1 | 0.1.1 → 0.2.0 |
| 1.0.0 以后有不兼容的改动 | 主版本加 1 | 1.4.0 → 2.0.0 |

不兼容的改动包括：命令或选项改名、数据文件需要转换、[对外接口](api.md)的含义改变。此类改动均须写入“升级须知”。

`main` 上未发布的版本带有 `.dev0`，例如 `0.3.0.dev0`，在 `package.json` 中写为 `0.3.0-dev.0`。

## 更新日志

[`CHANGELOG.md`](../CHANGELOG.md) 每个版本一节，供使用者查阅。

- 合并改动时同步写入顶部的“未发布”，不留到发版时补写。
- 按“使用前须知”“升级须知”“新增”“变化”“修复”分组，无内容的分组省略。
- 仅记录使用者可感知的变化，不记录内部整理。未经实测的内容须注明。

## 发布一个版本

1. 确认 `main` 的 CI 全部通过。
2. 核对文档与实际一致：首页的[进度](../README.md)、[验证情况](../README.md#验证情况)和[计划](../README.md#计划)，`docs/` 中各文档的用法和版本要求，更新日志无遗漏。
3. 更新线路有变化时，将 `algotrace/lines.json` 更新为官网的清单 `https://www.muyangplus.top/dl/lines.json`，仅保留 `github` 来源。
4. 界面有变化时，用模拟数据重新截取 `docs/images/` 中的图片。图片不得包含真实的学生、比赛和站点。
5. 提交 PR：删除两处版本号中的 `.dev0` 和 `-dev.0`，将更新日志的“未发布”改为 `## <版本号>（<日期>）`，连同第 2 至 4 步的改动一起提交。
6. 合并后，在 GitHub 的 Actions → release → Run workflow 中选择 `main` 运行。流程依次运行测试、打包、签名、核对签名、创建标签 `v<版本号>` 和 GitHub Release，并上传更新包 `algotrace-<版本号>.tgz` 和版本信息 `algotrace-update.json`。**缺少这两个文件时，无法通过 GitHub 和加速源更新**，上传后不得替换。签名使用的私钥须事先存入仓库，见[签名密钥](#签名密钥)。
7. 确认官网已更新。release 流程在发布后自动将更新包推送到 `https://www.muyangplus.top/dl/algotrace/release/`，见[推送到官网](#推送到官网)。未成功时不影响已发布的版本，可以运行 Actions → push-site 补推。
8. 核对发布结果：在上一版本中运行 `python -m algotrace update`，确认可以更新到新版本，并使用 `--mirror` 分别检查官网和一个加速源；打开网页；确认首页的徽标和图片正常显示。
9. 核对 GitHub 仓库主页的简介、网址和主题标签。定位、支持的 OJ 或主要功能有变化时，同时更新。
10. 提交另一个 PR：将版本号改为下一个版本并添加 `.dev0`，在更新日志中添加新的“未发布”。

已发布的版本存在问题时，不改动已有标签，修复后发布新的修订版本。

更新窗口显示更新包中 `CHANGELOG.md` 的对应章节，其中的标题、列表、加粗和代码保留格式，链接仅显示文字。

## 推送到官网

官网的文件由网站的软件下载功能管理。推送流程从 GitHub Release 下载更新包并核对签名，生成 `version.json`，再使用与更新包相同的私钥签名后上传。未设置凭据时跳过，使用者仍可以通过 GitHub 和加速源更新。

首次使用前，由仓库所有者设置：

1. 在网站后台的软件下载中添加软件 `algotrace` 和渠道 `release`，公钥填写：

   ```text
   -----BEGIN PUBLIC KEY-----
   MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEYJc2pVtFZw44MQTTfU8Q86BwUYXY
   /2de3iGUOpKw/31wHGaSbIbfG01/JmtMuNw16AK/h4BDdz+lTtuKo4UqNw==
   -----END PUBLIC KEY-----
   ```

2. 在后台为该软件创建推送凭据。
3. 在仓库的环境 `release` 中添加两个 secret：`DOWNLOADS_URL` 为后台接口的网址，`DOWNLOADS_TOKEN` 为推送凭据。两者均不得写入代码、Issue 和 PR。

`tools/site_push.py` 来自官网的软件下载插件，须在该插件中修改后再同步。更换签名密钥时，后台的公钥须同时更换。

## 签名密钥

更新包由 release 流程使用私钥签名，算迹使用 `algotrace/signature.py` 中的公钥核对。**私钥由仓库所有者生成和保管，不得写入仓库、Issue、聊天记录或共享文件夹。** 公钥可以公开。

### 首次设置

以下命令在所有者的电脑上使用 PowerShell 运行，需要已登录的 [GitHub CLI](https://cli.github.com/)。

1. 在仓库的 Settings → Environments 中创建环境 `release`，在 Deployment branches 中仅允许 `main`。
2. 生成密钥。提示输入 passphrase 时，直接按两次回车，流程无法使用带密码的私钥：

   ```powershell
   ssh-keygen -t ecdsa -b 256 -m PEM -C algotrace-release -f "$HOME\algotrace-release-key"
   ```

3. 将私钥存入环境 `release`。存入后，任何人都无法在 GitHub 上查看其内容：

   ```powershell
   cmd /c "gh secret set UPDATE_SIGNING_KEY --env release --repo muyangplus/algotrace < %USERPROFILE%\algotrace-release-key"
   ```

4. 显示公钥，将 `ecdsa-sha2-nistp256` 之后的一段写入 `KEYS`：

   ```powershell
   Get-Content "$HOME\algotrace-release-key.pub"
   ```

5. 将私钥文件 `algotrace-release-key` 移动到 U 盘等离线位置备份，并从电脑中删除。

### 风险

| 情况 | 影响和处理 |
|---|---|
| GitHub 账号被盗，或他人取得仓库的写入权限 | 可以运行流程，发布签名正确的恶意版本。算迹无法识别，所以账号必须启用两步验证，并谨慎授予权限 |
| 加速源或官网被篡改 | 签名不正确，算迹不采用 |
| 私钥泄露 | 取得私钥的人可以伪造更新。立即生成新密钥并替换公钥，发布新版本，并通知使用者尽快更新 |
| 私钥丢失 | GitHub 中仍有一份时不影响发版。两处均丢失时，使用者须[手动更新](installation.md#手动更新)一次 |

### 更换密钥

1. 按首次设置的第 2 步生成新密钥，将新公钥加入 `KEYS`，保留旧公钥，仍使用旧私钥发布一个版本。
2. 多数使用者更新后，将新私钥存入环境 `release`，并删除旧公钥。未经过第 1 步版本的使用者须手动更新一次。
