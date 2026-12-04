<img src="./assets/logo.svg" width="60px" height="60px" align="right">

# BB 影片桌布

**繁體中文 | [简体中文](docs/README.cn.md) | [日本語](docs/README.ja.md) | [한국어](docs/README.ko.md) | [English](docs/README.en.md)**

能在桌布播放影片, 同時也是一個極輕量的桌布管理軟體\
將桌布保存在一個資料夾中, 以便隨時切換

- 輕量 (~200 MiB)
- 記錄最近使用的桌布
- 可選各種自動暫停時機 (視窗最大化, 螢幕關閉, 沒插電)
- 可選開機自動啟動

### 截圖

<p align="center"><img src="./assets/screenshot.png" alt="截圖"></p>

# 下載

### 到 Releases 下載最新版

- [bb-video-wallpaper-setup.exe](https://github.com/BeefBB/bb-video-wallpaper/releases)

# 使用

1. 在系統匣圖示上按右鍵, 選擇 "新增桌布"
2. 選取影片或圖片
3. 之後可從 "選擇桌布" 切換桌布

也可以透過 "開啟桌布資料夾" 手動放入影片或圖片, 再從 "選擇桌布" 選取

> "清除紀錄" 會清除最近使用紀錄並保留目前桌布, 不會刪除檔案

## Q & A

- 可以放圖片嗎?
  - 可以 (對, 雖然名字是 **BB 影片桌布** 但它也能放圖片).
- 可以播放聲音嗎?
  - 不行. 設計以靜音方式播放
- 支援哪些格式?
  - 影片支援 `.mp4`, `.mkv`, `.webm`, `.mov`, `.avi`
  - 圖片支援 `.jpg`, `.jpeg`, `.png`, `.bmp`, `.webp`
- 怎麼刪除桌布?
  - 無法直接從選單刪除桌布, 需要點選 "開啟桌布資料夾" 後, 手動刪除
- 為什麼新增桌布後, 桌布沒有換?
  - 單螢幕 且 只有匯入一個檔案時, 才會自動套用
  - 多螢幕 且 桌布資料夾原本沒有任何支援的影片或圖片 且 只匯入一個檔案時, 才會自動套用
  - 其餘情況可從 "選擇桌布" 或各螢幕的選單手動套用
- 兩台螢幕可以用不同桌布嗎?
  - 可以. 從系統匣的各螢幕選單分別選取桌布
  - 想讓其中一台隨另一台切換, 可在該螢幕的選單裡選 "跟隨螢幕", 再選擇想跟隨的目標螢幕
- 為什麼影片有時候暫停了?
  - 某些自動暫停選項是預設開啟的
  - 到 "選項" > "自動暫停" 查看
- 桌布邊緣被裁掉了?
  - 預設的 "填滿" 會置中裁切, 讓桌布鋪滿螢幕
  - 試試 "縮放模式" 的不同選項
- 可以一次匯入多個檔案嗎?
  - 可以. "新增桌布" 可以一次選取多個影片或圖片
- 一次匯入多個檔案有大小限制嗎?
  - 有. 多選匯入的預設總大小上限為 30 GiB, 但是單選匯入則沒有總大小上限
- 多選匯入到一半按 "取消匯入", 已經匯入的檔案會怎樣?
  - 已完成匯入的檔案會保留, 之後仍可從選單選取
- 可以關掉滑鼠移到桌布選項時跳出的預覽嗎?
  - 可以. 到 "選項" > "預覽大小" 選擇 "禁用預覽"
- 影片黑畫面或播放不順?
  - 到 "進階" > "硬體解碼 (將自動重啟)" 試試其他模式
- 桌布檔案存在哪裡?
  - 從系統匣選 "開啟桌布資料夾" 就能看到桌布檔案
  - 所有資料檔案都在 `%LOCALAPPDATA%\BB\BB Video Wallpaper\`
- 解除安裝後, 已匯入的桌布還在嗎?
  - 會保留. 資料檔案仍存放在 `%LOCALAPPDATA%\BB\BB Video Wallpaper\`

## 進階使用

**BB 影片桌布** 裡有許多預設值是可以調整的, 可以從 "進階" > "開啟設定檔" 或是前往 `%LOCALAPPDATA%\BB\BB Video Wallpaper\config.json`\
見下方 [預設值](#預設值)

## 日誌

遇到問題時, 可查看 `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`, 日誌記錄操作資訊, 警告與錯誤, 已捕捉的例外包含完整錯誤堆疊

# 想自己編譯?

## 需求

- [VLC](https://www.videolan.org/)
- [Inno Setup](https://jrsoftware.org/inno-setup)

## 初次準備

1. 拉取

```
git clone https://github.com/BeefBB/bb-video-wallpaper.git
```

2. 複製 `VLC\` 與內部的 `libvlc.dll` , 然後放在適當位置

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

## 執行 (使用.bat)

雙擊 `run.bat` 直接執行

右鍵 `create-vlc-lite.ps1` , 點選 `用 PowerShell 執行` , 製作出 `VLC-lite\`,\
然後雙擊 `build.bat` 編譯, 供後續 Inno Setup 打包使用

> `run.bat` 和 `build.bat` 裡使用 `python` 指令.\
> 遇到問題時, 可能需要將裡面 `python -m venv .venv` 改成 `py -m venv .venv`

> 注意, 執行 `create-vlc-lite.ps1` 會刪除既有 `VLC-lite\`

## 執行 (手動)

```
cd bb-video-wallpaper
```

建立虛擬環境

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

直接執行

> 需要管理員權限

```
python bb-video-wallpaper.py
```

編譯

```
pyinstaller --noconfirm --onedir --noconsole --uac-admin --icon=icon/bb-video-wallpaper.ico --name="BB Video Wallpaper" --add-data "icon;icon" bb-video-wallpaper.py
```

打包後會在 `./dist`, 然後將 `lang/`, `VLC/`, `libvlc.dll` 放在 .exe 旁邊\
像是這樣:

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

> 在 `build.bat` 中，額外多了清除 Qt 翻譯檔的指令
>
> ```
> del "dist\BB Video Wallpaper\_internal\PySide6\translations\*.qm"
> ```

## 打包成安裝檔

請先完成程式打包, 再用 Inno Setup 開啟 `installer/BB Video Wallpaper.iss` 並選擇 Compile

## 預設值

### config.json

名稱                     | 項目                         | 預設值
---                      | ---                          | ---
語言                     | "language"                   | 缺少欄位時: 安裝語言 > 系統語言 > 繁體中文; 已有欄位但無效時: 繁體中文
文字大小                 | "fontSize"                   | 11 pt, 6-48
各螢幕桌布               | "screenWallpapers"           | {}
素材縮放模式             | "scalingMode"                | {}, 無紀錄時使用 fill
素材留白顏色             | "backgroundColor"            | {}, 完整顯示時自動取色並保存
螢幕跟隨關係             | "screenFollows"              | {}
啟動時還原跟隨關係前等待 | "followRestoreDelayMs"       | 3000 ms, 0-60000, 有已保存的跟隨關係時才等待
跟隨螢幕定期同步間隔     | "followSyncIntervalMs"       | 60000 ms, 1000-600000
跟隨螢幕同步誤差容許值   | "followSyncToleranceMs"      | 500 ms, 0-10000
硬體解碼                 | "hardwareDecoding"           | any (自動), 可選 any, d3d11va, dxva2, none
在重新啟動後恢復播放狀態 | "restorePlaybackState"       | true
各螢幕手動播放狀態       | "screenPlaybackStates"       | {}, 各螢幕可為 play, pause 或 stop
視窗最大化時自動暫停     | "autoPauseIfFullscreen"      | true
啟動時延後最大化偵測     | "fullscreenDetectionDelayMs" | 10000 ms, 0-60000
螢幕關閉時自動暫停       | "autoPauseIfScreenOff"       | true
沒插電時自動暫停         | "autoPauseIfOnBattery"       | false
自動暫停檢查間隔         | "autoPauseCheckIntervalMs"   | 500 ms, 100-10000
預覽大小                 | "previewSize"                | 3 (普通), 0 禁用預覽, 1-5 對應 100-500 px
首次顯示預覽的等待時間   | "previewDelayMs"             | 1000 ms, 0-10000
離開選項後退出預覽模式   | "previewResetDelayMs"        | 2000 ms, 0-10000
預覽動畫時間             | "previewAnimationDurationMs" | 140 ms, 0-10000
最近紀錄顯示筆數         | "recentDisplayCount"         | 6 筆, 0-20
最近使用紀錄             | "recentVideo"                | [], 0-20
多選匯入總大小上限       | "maxBatchImportKiB"          | 31457280 KiB (30 GiB), 正整數

語言代碼須完全符合 `zh-TW`, `zh-CN`, `ja-JP`, `ko-KR`, `en-US`; 例如系統語言為 `en-GB` 時不會自動對應 `en-US`

### 內部常數

名稱                     | 項目                       | 預設值
---                      | ---                        | ---
媒體資料夾               | MEDIA_DIR                  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\video\`
素材匯入資料夾           | SINGLE_IMPORT_DIR          | 媒體資料夾下的 `_imports/`
縮圖資料夾               | THUMBNAIL_DIR              | `%LOCALAPPDATA%\BB\BB Video Wallpaper\thumbnails\`
桌布模糊背景資料夾       |                            | `%LOCALAPPDATA%\BB\BB Video Wallpaper\backgrounds\`
日誌檔案                 |                            | `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`
VLC 桌布播放參數         |                            | 關閉音訊, 不顯示影片標題, 重播參數 `--input-repeat=65535`
預設桌布縮放方式         |                            | 圖片與影片皆等比例置中裁切填滿
啟動時選擇桌布的順序     |                            | 該螢幕保存的桌布 > 最近紀錄第一筆 > 媒體清單第一筆, 前兩者須檔案存在
桌布重掛預設延遲         |                            | 0.2 s
桌面未就緒時的重掛等待   |                            | 2 s
桌布重掛失敗重試間隔     |                            | 2 s
桌布重掛失敗重試上限     |                            | 2 次, 含首次共 3 次
停止 VLC 時的喚醒間隔    |                            | 0.05 s
啟動時檢查桌面就緒的間隔 |                            | 1 s
啟動時等待桌面逾時       |                            | 120 s
通知顯示時間             |                            | 3 s
日誌等級                 |                            | INFO
日誌單檔大小上限         |                            | 2 MiB
舊日誌保留份數           |                            | 3 份
預覽圖片最長邊           |                            | `previewSize * 100` px, 不含左右各 4 px 內距, 螢幕空間不足時縮小
預覽背景色               |                            | #202020
預覽內距                 |                            | 4 px
預覽與選單間距           |                            | 8 px, 優先放左側, 空間不足時改放右側
載入圖片失敗時的替代圖   |                            | 寬 `previewSize * 100` px, 高依 16:9 四捨五入, 深灰色 (`Qt.GlobalColor.darkGray`)
縮圖 寬度                |                            | `previewSize * 100` px, 高度依媒體比例, 各尺寸按需產生並共存
縮圖 格式, 品質          |                            | PNG
縮圖 VLC 參數            |                            | 關閉硬體解碼 (`--avcodec-hw=none`), 音訊, 影片標題與 OSD, 啟用 `--quiet`
影片資訊解析逾時         |                            | 5 s
影片畫面擷取逾時         |                            | 10 s
解析與擷取等待檢查間隔   |                            | 0.05 s
影片縮圖擷取畫面         |                            | 第一個解碼畫面
支援影片副檔名           | SUPPORTED_VIDEO_EXTENSIONS | .mp4, .mkv, .webm, .mov, .avi
支援圖片副檔名           | SUPPORTED_IMAGE_EXTENSIONS | .jpg, .jpeg, .png, .bmp, .webp
匯入時額外預留空間       | IMPORT_RESERVE_BYTES       | 200 MiB
匯入讀取區塊大小         |                            | SHA-256 計算與檔案複製皆為 1 MiB
最大化偵測邊界容許值     | FULLSCREEN_MARGIN          | 4 px, 以螢幕工作區域判定
最大化偵測排除視窗標題   | WINDOW_TITLE_BLACKLIST     | `""`, `default ime`, `msctfime ui`, `windows 輸入體驗`, `搜尋`, `search`, `開始`, `start`, `工作檢視`, `task view`
最大化偵測排除視窗類別   | SHELL_CLASSES              | `Progman`, `WorkerW`, `Shell_TrayWnd`, `Shell_SecondaryTrayWnd`
桌面掛載訊息單次逾時     |                            | 1 s
開機自動啟動             |                            | 無既有排程時為 false, 實際狀態依 Windows 工作排程是否存在, 啟用後於登入時觸發

# VLC

`bb-video-wallpaper-setup.exe` 內含經刪減的 **VLC 3.0.24**, 僅保留 **BB 影片桌布** 播放影片所需的元件\
VLC 為開源軟體, 相關著作權與授權資訊請參閱 `安裝目錄/VLC/` 中的 VLC 授權文件

# 授權

**BB 影片桌布** 採用 MIT License\
軟體內含的 VLC 3.0.24 相關元件依 VLC 所適用的授權條款提供
