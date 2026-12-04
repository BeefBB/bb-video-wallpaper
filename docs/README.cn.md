<img src="../assets/logo.svg" width="60px" height="60px" align="right">

# BB 视频壁纸

**[繁體中文](../README.md) | 简体中文 | [日本語](README.ja.md) | [한국어](README.ko.md) | [English](README.en.md)**

可以将视频作为壁纸播放，同时也是一款非常轻量的壁纸管理软件。\
将壁纸保存在一个文件夹中，以便随时切换。

- 轻量（约 200 MiB）
- 记录最近使用的壁纸
- 可选择各种自动暂停时机（窗口最大化、屏幕关闭、未接通电源）
- 可选择开机自动启动

### 截图

<p align="center"><img src="../assets/screenshot.cn.png" alt="截图"></p>

# 下载

### 到 Releases 下载最新版

- [bb-video-wallpaper-setup.exe](https://github.com/BeefBB/bb-video-wallpaper/releases)

# 使用

1. 右键点击系统托盘图标，选择「添加壁纸」
2. 选择视频或图片
3. 之后可通过「选择壁纸」切换壁纸

也可以通过「打开壁纸文件夹」手动放入视频或图片，再从「选择壁纸」中选择。

> 「清除记录」会清除最近使用记录并保留当前壁纸，不会删除文件。

## Q & A

- 可以用图片做壁纸吗？
  - 可以。**BB 视频壁纸**也支持图片。
- 可以播放声音吗？
  - 视频始终静音播放。
- 支持哪些格式？
  - 视频支持 `.mp4`、`.mkv`、`.webm`、`.mov`、`.avi`
  - 图片支持 `.jpg`、`.jpeg`、`.png`、`.bmp`、`.webp`
- 如何删除壁纸？
  - 无法直接从菜单删除壁纸。请选择「打开壁纸文件夹」，然后手动删除壁纸文件。
- 为什么添加壁纸后，壁纸没有切换？
  - 单屏幕时，只有导入一个文件才会自动应用。
  - 多屏幕时，只有壁纸文件夹原本没有任何受支持的视频或图片，并且只导入一个文件，才会自动应用。
  - 其他情况下，可以通过「选择壁纸」或各屏幕的菜单手动应用。
- 两台屏幕可以使用不同的壁纸吗？
  - 可以。从系统托盘中各屏幕的菜单分别选择壁纸。
  - 如果想让一台屏幕随另一台切换，可以在该屏幕的菜单中选择「跟随屏幕」，再选择要跟随的屏幕。
- 为什么视频有时会暂停？
  - 部分自动暂停选项默认开启。
  - 可以在「选项」>「自动暂停」中查看。
- 壁纸边缘被裁掉了怎么办？
  - 默认的「填满」会居中裁剪壁纸，使它铺满屏幕。
  - 可以尝试「缩放模式」中的其他选项。
- 可以一次导入多个文件吗？
  - 可以。「添加壁纸」支持一次选择多个视频或图片。
- 一次导入多个文件有大小限制吗？
  - 批量导入的默认总大小上限为 30 GiB。导入单个文件时不受总大小限制。
- 批量导入途中点击「取消导入」，已经导入的文件会怎样？
  - 已导入的文件会保留，之后仍可从菜单中选择。
- 可以关闭鼠标移到壁纸选项时弹出的预览吗？
  - 可以。在「选项」>「预览大小」中选择「禁用预览」。
- 视频黑屏或播放不流畅怎么办？
  - 在「高级」>「硬件解码 (将自动重启)」中尝试其他模式。
- 壁纸文件存在哪里？
  - 从系统托盘选择「打开壁纸文件夹」即可查看壁纸文件。
  - 所有数据文件都存放在 `%LOCALAPPDATA%\BB\BB Video Wallpaper\`。
- 卸载后，已导入的壁纸还在吗？
  - 会保留。数据文件仍存放在 `%LOCALAPPDATA%\BB\BB Video Wallpaper\`。

## 高级用法

**BB 视频壁纸**的许多默认值都可以调整。可以选择「高级」>「打开配置文件」，或直接打开 `%LOCALAPPDATA%\BB\BB Video Wallpaper\config.json`。\
参见下方的[默认值](#默认值)。

## 日志

遇到问题时，可查看 `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`。日志记录操作信息、警告和错误，已捕获的异常包含完整错误堆栈。

# 想自己编译？

## 需求

- [VLC](https://www.videolan.org/)
- [Inno Setup](https://jrsoftware.org/inno-setup)

## 初次准备

1. 克隆仓库

```
git clone https://github.com/BeefBB/bb-video-wallpaper.git
```

2. 将 `VLC\` 文件夹复制到项目中，再将其中的 `libvlc.dll` 复制一份到项目根目录

```
bb-video-wallpaper/
 ├─ icon/
 │   └─ bb-video-wallpaper.ico
 ├─ lang/
 │   └─ ...
 ├─ VLC/                            <--
 │   ├─ plugins/
 │   ├─ libvlc.dll
 │   ├─ libvlccore.dll
 │   └─ ...
 ├─ bb-video-wallpaper.py
 ├─ bb_image_display.py
 ├─ bb_video_display.py
 ├─ config.py
 ├─ media_import.py
 ├─ media_preview.py
 ├─ playback.py
 ├─ screen_follow.py
 ├─ windows_integration.py
 ├─ thumbnails.py
 ├─ libvlc.dll                      <--
 └─ requirements.txt
```

## 运行（使用 .bat）

双击 `run.bat` 直接运行。

右键点击 `create-vlc-lite.ps1`，选择「使用 PowerShell 运行」，生成 `VLC-lite\`。\
然后双击 `build.bat` 编译，供后续使用 Inno Setup 打包。

> `run.bat` 和 `build.bat` 使用 `python` 命令。\
> 如果遇到问题，可能需要将脚本中的 `python -m venv .venv` 改为 `py -m venv .venv`。

> 运行 `create-vlc-lite.ps1` 会删除已有的 `VLC-lite\`。

## 运行（手动）

```
cd bb-video-wallpaper
```

创建虚拟环境

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

直接运行

> 需要管理员权限。

```
python bb-video-wallpaper.py
```

编译

```
pyinstaller --noconfirm --onedir --noconsole --uac-admin --icon=icon/bb-video-wallpaper.ico --name="BB Video Wallpaper" --add-data "icon;icon" bb-video-wallpaper.py
```

打包后会生成在 `./dist`。然后将 `lang/`、`VLC/`、`libvlc.dll` 放在 `.exe` 旁边。\
打包后的目录结构如下。

```
Folder/
 ├─ _internal/
 │   └─ ...
 ├─ lang/                           <--
 │   └─ ...
 ├─ VLC/                            <--
 │   ├─ plugins/
 │   ├─ libvlc.dll
 │   ├─ libvlccore.dll
 │   └─ ...
 ├─ BB Video Wallpaper.exe
 └─ libvlc.dll                      <--
```

> 在 `build.bat` 中，额外多了清除 Qt 翻译文件的指令
>
> ```
> del "dist\BB Video Wallpaper\_internal\PySide6\translations\*.qm"
> ```

## 打包成安装程序

请先完成程序打包，再用 Inno Setup 打开 `installer/BB Video Wallpaper.iss` 并选择「Compile」。

## 默认值

### config.json

名称 | 项目 | 默认值
--- | --- | ---
语言 | "language" | 缺少字段时: 安装语言 > 系统语言 > 繁体中文; 字段已存在但无效时: 繁体中文
字体大小 | "fontSize" | 11 pt, 6-48
各屏幕壁纸 | "screenWallpapers" | {}
素材缩放模式 | "scalingMode" | {}, 无记录时使用 fill
素材留白颜色 | "backgroundColor" | {}, 完整显示时自动取色并保存
屏幕跟随关系 | "screenFollows" | {}
启动时恢复跟随关系前的等待 | "followRestoreDelayMs" | 3000 ms, 0-60000, 仅在有已保存的跟随关系时等待
跟随屏幕定期同步间隔 | "followSyncIntervalMs" | 60000 ms, 1000-600000
跟随屏幕同步误差容许值 | "followSyncToleranceMs" | 500 ms, 0-10000
硬件解码 | "hardwareDecoding" | any (自动), 可选 any, d3d11va, dxva2, none
在重新启动后恢复播放状态 | "restorePlaybackState" | true
各屏幕的手动播放状态 | "screenPlaybackStates" | {}, 每个屏幕可为 play、pause 或 stop
窗口最大化时自动暂停 | "autoPauseIfFullscreen" | true
启动时延后最大化检测 | "fullscreenDetectionDelayMs" | 10000 ms, 0-60000
屏幕关闭时自动暂停 | "autoPauseIfScreenOff" | true
未接通电源时自动暂停 | "autoPauseIfOnBattery" | false
自动暂停检查间隔 | "autoPauseCheckIntervalMs" | 500 ms, 100-10000
预览大小 | "previewSize" | 3 (普通), 0 禁用预览, 1-5 对应 100-500 px
首次显示预览的等待时间 | "previewDelayMs" | 1000 ms, 0-10000
离开选项后退出预览模式的延迟 | "previewResetDelayMs" | 2000 ms, 0-10000
预览动画时间 | "previewAnimationDurationMs" | 140 ms, 0-10000
最近记录显示条数 | "recentDisplayCount" | 6 条, 0-20
最近使用记录 | "recentVideo" | [], 0-20 条
多选导入总大小上限 | "maxBatchImportKiB" | 31457280 KiB (30 GiB), 正整数

语言代码必须完全匹配 `zh-TW`, `zh-CN`, `ja-JP`, `ko-KR`, `en-US`; 例如系统语言为 `en-GB` 时不会自动对应 `en-US`

### 内部常量

名称 | 项目 | 默认值
--- | --- | ---
媒体文件夹 | MEDIA_DIR | `%LOCALAPPDATA%\BB\BB Video Wallpaper\video\`
素材导入文件夹 | SINGLE_IMPORT_DIR | 媒体文件夹下的 `_imports/`
缩略图文件夹 | THUMBNAIL_DIR | `%LOCALAPPDATA%\BB\BB Video Wallpaper\thumbnails\`
壁纸模糊背景文件夹 |  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\backgrounds\`
日志文件 |  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`
VLC 壁纸播放参数 |  | 关闭音频, 不显示视频标题, 循环播放参数 `--input-repeat=65535`
默认壁纸缩放方式 |  | 图片与视频均保持比例居中裁剪填满
启动时选择壁纸的顺序 |  | 该屏幕保存的壁纸 > 最近记录第一条 > 媒体列表第一项, 前两者要求文件存在
壁纸重新挂载默认延迟 |  | 0.2 s
桌面未就绪时的重新挂载等待 |  | 2 s
壁纸重新挂载失败重试间隔 |  | 2 s
壁纸重新挂载失败重试上限 |  | 2 次, 含首次共 3 次
停止 VLC 时的唤醒间隔 |  | 0.05 s
启动时检查桌面就绪的间隔 |  | 1 s
启动时等待桌面超时 |  | 120 s
通知显示时间 |  | 3 s
日志级别 |  | INFO
单个日志文件大小上限 |  | 2 MiB
旧日志保留份数 |  | 3 份
预览图片最长边 |  | `previewSize * 100` px, 不含左右各 4 px 内边距, 屏幕空间不足时缩小
预览背景色 |  | #202020
预览内边距 |  | 4 px
预览与菜单间距 |  | 8 px, 优先放在左侧, 空间不足时改放右侧
加载图片失败时的替代图 |  | 宽 `previewSize * 100` px, 高按 16:9 四舍五入, 深灰色 (`Qt.GlobalColor.darkGray`)
缩略图宽度 |  | `previewSize * 100` px, 高度按媒体比例缩放, 各尺寸按需生成并共存
缩略图格式和质量 |  | PNG
缩略图 VLC 参数 |  | 关闭硬件解码 (`--avcodec-hw=none`), 音频, 视频标题和 OSD, 启用 `--quiet`
视频信息解析超时 |  | 5 s
视频画面捕获超时 |  | 10 s
解析与捕获等待检查间隔 |  | 0.05 s
视频缩略图捕获画面 |  | 第一个解码画面
支持的视频扩展名 | SUPPORTED_VIDEO_EXTENSIONS | .mp4, .mkv, .webm, .mov, .avi
支持的图片扩展名 | SUPPORTED_IMAGE_EXTENSIONS | .jpg, .jpeg, .png, .bmp, .webp
导入时额外预留空间 | IMPORT_RESERVE_BYTES | 200 MiB
导入读取块大小 |  | SHA-256 计算和文件复制均为 1 MiB
最大化检测边界容许值 | FULLSCREEN_MARGIN | 4 px, 按屏幕工作区域判断
最大化检测排除的窗口标题 | WINDOW_TITLE_BLACKLIST | `""`, `default ime`, `msctfime ui`, `windows 輸入體驗`, `搜尋`, `search`, `開始`, `start`, `工作檢視`, `task view`
最大化检测排除的窗口类 | SHELL_CLASSES | `Progman`, `WorkerW`, `Shell_TrayWnd`, `Shell_SecondaryTrayWnd`
桌面挂载消息单次超时 |  | 1 s
开机自动启动 |  | 无既有任务时为 false, 实际状态取决于 Windows 计划任务是否存在, 启用后在登录时触发

# VLC

`bb-video-wallpaper-setup.exe` 内含经过精简的 **VLC 3.0.24**，仅保留 **BB 视频壁纸**播放视频所需的组件。\
VLC 是开源软件，相关版权和许可证信息请参阅 `安装目录/VLC/` 中的 VLC 许可证文件。

# 许可证

**BB 视频壁纸**采用 MIT License。\
软件内含的 VLC 3.0.24 相关组件根据 VLC 所适用的许可证条款提供。
