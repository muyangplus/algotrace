# 在其他程序中使用网页

本文说明在 DeepSeek Harness 中安装算迹插件的方法，以及在其他网页中嵌入算迹的方法和消息格式。两者与[独立网页](web.md)使用同一套页面。

## DeepSeek Harness 插件

需要 DeepSeek Harness 0.2.3 或更高版本，以及 [Python](https://www.python.org/downloads/) 3.9 或更高版本。

1. 安装插件。`<文件夹>` 为算迹程序文件夹的完整路径：

   ```bash
   dsh plugin --profile web add link:<文件夹>
   ```

2. 在该 profile 的 `cordis.patch.yml` 中填写存放比赛的文件夹：

   ```yaml
   - id: algotrace
     name: '@muyangplus/algotrace'
     config:
       data: D:\algotrace\data
   ```

3. 重新启动 DeepSeek Harness，在侧边栏中选择「算迹」。首次打开时启动算迹，关闭 DeepSeek Harness 时一并结束。

| 配置 | 含义 | 默认值 |
|---|---|---|
| `data` | 存放比赛的文件夹，使用完整路径 | 无，必须填写 |
| `python` | Python 程序的完整路径 | 自动查找 |
| `names` | 设为 `true` 时，可以显示学生姓名 | `false` |
| `remote` | 设为 `true` 时，允许从其他计算机使用 | `false` |

- 接口需要登录 DeepSeek Harness 后才能访问。DeepSeek Harness 可以从其他计算机访问时，插件默认停用，以免他人读取学生数据。
- **同一页面中的其他插件可以读取算迹的数据**，包括成绩和代码。因此默认不提供学生姓名，请仅安装可信的插件。
- 同时安装算砚插件时，出题、验题和造数据在侧边栏的「算砚」中进行。未安装时，可以在「题目」页面安装算砚，并在新窗口中使用。
- 取得 HOJ 和 Hydro 的比赛仍需使用[命令行](getting-data.md)。

### 更新

使用 `link:` 安装时，插件直接使用算迹的程序文件夹，更新方式与[网页](installation.md#自动更新)相同：在面板中确认后安装，然后重新启动 DeepSeek Harness，插件和页面才会使用新版本。算迹无法重新启动 DeepSeek Harness。

由 DeepSeek Harness 复制安装的（程序位于 `node_modules` 中），算迹不检查也不安装更新，请使用原来的安装命令重新安装。

插件已在 Linux 的 Chromium 中使用 DeepSeek Harness 0.4.0-rc.2 和算砚 0.11.0 运行。尚未在 Windows 上测试，也尚未测试从 GitHub 安装。

## 嵌入其他网页

默认不允许任何网页嵌入算迹。启动算迹的程序可以通过环境变量指定一个本机网页：

```bash
ALGOTRACE_EMBED_ORIGIN=http://127.0.0.1:8080 python -m algotrace web <文件夹> --no-open --stop-with-input
```

仅接受 `http://127.0.0.1:<端口>`，其他写法视为未设置。指定的网页可以显示算迹的页面，请仅指定可信的程序。

嵌入其他网页时不主动询问更新，仍可以在「设置」中更新。使用 `--stop-with-input` 启动的，更新后由启动算迹的程序重新启动。

启动后，从输出中读取网址，例如 `http://127.0.0.1:53211/`，并用于 `<iframe>`。`--stop-with-input` 使算迹在标准输入关闭时结束，启动它的程序意外退出时也不会留下运行中的算迹。

### 地址

| 地址 | 页面 |
|---|---|
| `#all/home` | 全部学生的首页 |
| `#<班级编号>/students` | 某个班级或分组的成绩跟踪，其他页面类似 |
| `#all/home&bare` | 不显示算迹的导航栏，切换页面后保持不变 |

### 消息

双方使用 `postMessage`。算迹发出的消息包含 `api: 1`，仅发送给指定的网页，也仅接收来自该网页的消息。

| `type` | 方向 | 字段 |
|---|---|---|
| `algotrace:ready` | 算迹发出 | 无。算迹可以接收配色，收到后请发送 `algotrace:theme` |
| `algotrace:location` | 算迹发出 | `link` 为当前页面，可以接在网址的 `#` 之后；`title` 为页面名称，不包含学生姓名 |
| `algotrace:theme` | 算迹接收 | `scheme` 为 `light`、`dark` 或 `auto`；`colors` 为配色，可以省略 |

`colors` 的名称为 `page`、`background`、`text`、`textSecondary`、`border`、`borderStrong`、`accent`、`accentFill`、`danger`、`warning` 和 `success`，值为 CSS 颜色，不支持 `var()`。未提供或无效的颜色使用算迹的配色。每条消息完全取代前一条。

算迹被嵌入时，导航栏自动收起为图标，可以点击上方的按钮展开。「题目」页面在新窗口中打开算砚。

嵌入已在 Linux 的 Chromium 中使用模拟网页测试。
