# 发版流程

本文说明版本号规则、更新日志的写法和发版步骤。合并 PR 不等于发版，发版由仓库所有者决定。

已发布的版本见 [Releases](https://github.com/muyangplus/algotrace/releases)。

## 版本号

版本号写在 `algotrace/__init__.py`，格式是 `主版本.次版本.修订号`。根目录的 `package.json` 用于发布到 npm 和安装 DeepSeek Harness 插件，版本号须同步修改，测试会核对。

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
3. 更新线路有变化时，将 `algotrace/lines.json` 更新为官网的清单 `https://www.muyangplus.top/dl/lines.json`。
4. 界面有变化时，用模拟数据重新截取 `docs/images/` 中的图片。图片不得包含真实的学生、比赛和站点。
5. 提交 PR：删除两处版本号中的 `.dev0` 和 `-dev.0`，将更新日志的“未发布”改为 `## <版本号>（<日期>）`，连同第 2 至 4 步的改动一起提交。
6. 合并后，在 GitHub 的 Actions → release → Run workflow 中选择 `main` 运行。流程依次运行测试、发布到 npm、核对 npm 的签名、创建标签 `v<版本号>` 和 GitHub Release，并上传更新包 `algotrace-<版本号>.tgz` 和版本信息 `algotrace-update.json`。**缺少这两个文件时，无法通过 GitHub 和加速源更新**，上传后不得替换。中途失败时可以重新运行，已发布到 npm 的版本自动跳过。**首个发布到 npm 的版本须先完成[首次发布](#首次发布到-npm)。**
7. 将 Release 中的两个文件放到官网的 `https://www.muyangplus.top/dl/algotrace/`，文件名不变，先放更新包，再替换 `algotrace-update.json`。未放置时，官网线路自动跳过或仍为旧版本，不影响其他线路。
8. 核对发布结果：在上一版本中运行 `python -m algotrace update`，确认可以更新到新版本，并使用 `--mirror` 分别检查官网、一个加速源和一个镜像源；打开网页；确认首页的徽标和图片正常显示。
9. 核对 GitHub 仓库主页的简介、网址和主题标签。定位、支持的 OJ 或主要功能有变化时，同时更新。
10. 提交另一个 PR：将版本号改为下一个版本并添加 `.dev0`，在更新日志中添加新的“未发布”。

已发布的版本存在问题时，不改动已有标签，修复后发布新的修订版本。

更新窗口显示更新包中 `CHANGELOG.md` 的对应章节，其中的标题、列表、加粗和代码保留格式，链接仅显示文字。

## 首次发布到 npm

npm 的自动发布授权须在软件包存在后才能设置，因此首个版本由仓库所有者在本机发布。需要 Node.js 和 npm 账号 `muyangplus`。

1. 在第 5 步的 PR 合并后，重新克隆仓库，并切换到该提交，确认没有改动。
2. 在该文件夹中运行：

   ```bash
   npm login
   npm publish
   ```

   运行 `npm publish` 前，可以使用 `npm publish --dry-run` 核对版本号和文件清单。
3. 运行第 6 步的 release 流程。它检测到 npm 已有该版本，跳过发布，仅核对签名并创建 Release。

发布后，npm 上的版本一般无法删除，同一版本号不能再次使用。

此后的版本由 release 流程发布。在下一次发版前，打开 npmjs.com 上该软件包的 Settings → Trusted Publisher，选择 GitHub Actions，填写 `muyangplus`、`algotrace` 和 `release.yml`。授权须在设置后 2 天内完成一次发布，否则失效，因此不要提前设置。仓库中不保存 npm 的令牌。

## npm 更换公钥

算迹内置的公钥位于 `algotrace/signature.py`。npm 更换公钥后，release 流程会在核对签名时停止，此时 npm 上已有该版本，但使用者无法自动更新到它。处理方法：从 `https://registry.npmjs.org/-/npm/v1/keys` 取得新公钥并加入 `KEYS`，发布新的修订版本，并在“升级须知”中说明需要[手动更新](installation.md#手动更新)一次。npm 提前公布新公钥时，应尽早加入并发版，使用者即可正常更新。
