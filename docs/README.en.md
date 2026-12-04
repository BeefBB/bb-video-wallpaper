<img src="../assets/logo.svg" width="60px" height="60px" align="right">

# BB Video Wallpaper

**[繁體中文](../README.md) | [简体中文](README.cn.md) | [日本語](README.ja.md) | [한국어](README.ko.md) | English**

Play videos as your desktop wallpaper while keeping it lightweight and simple to manage.\
Store your wallpapers in a single folder, making it easy to switch between them at any time.

- Lightweight (~200 MiB)
- Keep a history of recently used wallpapers
- Various automatic pause options (when a window is maximized, the screen is turned off, or the PC is running on battery)
- Optional launch on system startup

### Screenshot

<p align="center"><img src="../assets/screenshot.en.png" alt="Screenshot"></p>

# Download

### Download the latest version from Releases

- [bb-video-wallpaper-setup.exe](https://github.com/BeefBB/bb-video-wallpaper/releases)

# Usage

1. Right-click the system tray icon and choose "Add Wallpaper"
2. Select a video or image
3. Use "Select Wallpaper" to switch wallpapers afterward

You can also use "Open Wallpaper Folder" to add videos or images manually, then choose one from "Select Wallpaper".

> "Clear History" clears recent history while keeping the current wallpaper. It does not delete any files.

## Q & A

- Can I use images?
  - Yes. **BB Video Wallpaper** supports images too.
- Can it play audio?
  - Playback is always muted.
- Which formats are supported?
  - Video: `.mp4`, `.mkv`, `.webm`, `.mov`, `.avi`
  - Images: `.jpg`, `.jpeg`, `.png`, `.bmp`, `.webp`
- How do I delete a wallpaper?
  - You can't delete wallpapers directly from the menu. Choose "Open Wallpaper Folder" and delete the file manually.
- Why didn't my wallpaper change after I added a wallpaper?
  - With one monitor, a wallpaper is applied automatically only when you import a single file.
  - With multiple monitors, a wallpaper is applied automatically only when you import a single file and the wallpaper folder previously contained no supported videos or images.
  - In other cases, apply it manually from "Select Wallpaper" or the menu for each monitor.
- Can I use different wallpapers on two monitors?
  - Yes. Choose a wallpaper for each monitor from its menu in the system tray.
  - To make one monitor switch wallpapers along with another, choose "Follow Monitor" in its menu, then select the monitor to follow.
- Why does the video sometimes pause?
  - Some automatic pause options are enabled by default.
  - Check "Options" > "Auto Pause".
- Why are the edges of my wallpaper cropped?
  - The default "Fill" mode centers and crops the wallpaper so it covers the screen.
  - Try the other options under "Scaling Mode".
- Can I import several files at once?
  - Yes. "Add Wallpaper" lets you select multiple videos or images.
- Is there a size limit when importing multiple files?
  - The default total size limit for a batch import is 30 GiB. There is no total size limit when importing a single file.
- What happens to files already imported if I click "Cancel Import" during a batch import?
  - Files that finished importing are kept and remain available in the menu.
- Can I turn off the preview that appears when I hover over a wallpaper?
  - Yes. Go to "Options" > "Preview Size" and choose "Disable Preview".
- What if the video shows a black screen or stutters?
  - Try another mode under "Advanced" > "Hardware Decoding (Will Restart Automatically)".
- Where are the wallpaper files stored?
  - Choose "Open Wallpaper Folder" from the system tray to see the wallpaper files.
  - All data files are stored in `%LOCALAPPDATA%\BB\BB Video Wallpaper\`.
- Are imported wallpapers kept after uninstalling?
  - Yes. The data files remain in `%LOCALAPPDATA%\BB\BB Video Wallpaper\`.

## Advanced Usage

You can change many of the defaults in **BB Video Wallpaper**. Choose "Advanced" > "Open Configuration File" or open `%LOCALAPPDATA%\BB\BB Video Wallpaper\config.json`.\
See [Default Values](#default-values) below.

## Logs

If you encounter a problem, check `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`. Logs record operations, warnings, and errors. Caught exceptions include full stack traces.

# Want to Build It Yourself?

## Requirements

- [VLC](https://www.videolan.org/)
- [Inno Setup](https://jrsoftware.org/inno-setup)

## Initial Setup

1. Clone the repository

```
git clone https://github.com/BeefBB/bb-video-wallpaper.git
```

2. Copy the `VLC\` folder into the project and place a copy of its `libvlc.dll` at the project root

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

## Run with Batch Files

Double-click `run.bat` to launch the app.

Right-click `create-vlc-lite.ps1` and select "Run with PowerShell" to create `VLC-lite\`.\
Then double-click `build.bat` to build the app for packaging with Inno Setup.

> `run.bat` and `build.bat` use the `python` command.\
> If you run into problems, you may need to replace `python -m venv .venv` with `py -m venv .venv` in the scripts.

> Running `create-vlc-lite.ps1` deletes any existing `VLC-lite\` folder.

## Run Manually

```
cd bb-video-wallpaper
```

Create a virtual environment

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

Run the app directly

> Administrator privileges are required.

```
python bb-video-wallpaper.py
```

Build the app

```
pyinstaller --noconfirm --onedir --noconsole --uac-admin --icon=icon/bb-video-wallpaper.ico --name="BB Video Wallpaper" --add-data "icon;icon" bb-video-wallpaper.py
```

After building, the output will be in `./dist`. Then place `lang/`, `VLC/`, and `libvlc.dll` next to the `.exe`.\
The final folder structure should look like this.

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

> In `build.bat`, an extra command was added to remove the Qt translation files.
>
> ```
> del "dist\BB Video Wallpaper\_internal\PySide6\translations\*.qm"
> ```

## Create the Installer

Build the app first, then open `installer/BB Video Wallpaper.iss` in Inno Setup and select "Compile".

## Default Values

### config.json

Name | Item | Default
--- | --- | ---
Language | "language" | If the field is missing: installer language > system language > Traditional Chinese; if present but invalid: Traditional Chinese
Font size | "fontSize" | 11 pt, 6-48
Wallpaper for each monitor | "screenWallpapers" | {}
Media scaling modes | "scalingMode" | {}, uses fill when no setting exists
Media background colors | "backgroundColor" | {}, automatically calculated and saved in Fit mode
Monitor follow relationships | "screenFollows" | {}
Delay before restoring monitor follow relationships on startup | "followRestoreDelayMs" | 3000 ms, 0-60000, only when saved follow relationships exist
Periodic synchronization interval for following monitors | "followSyncIntervalMs" | 60000 ms, 1000-600000
Playback synchronization tolerance for following monitors | "followSyncToleranceMs" | 500 ms, 0-10000
Hardware decoding | "hardwareDecoding" | any (automatic), options: any, d3d11va, dxva2, none
Restore playback state after restart | "restorePlaybackState" | true
Manual playback state for each monitor | "screenPlaybackStates" | {}, one of play, pause, or stop per monitor
Automatically pause when a window is maximized | "autoPauseIfFullscreen" | true
Delay before detecting maximized windows on startup | "fullscreenDetectionDelayMs" | 10000 ms, 0-60000
Automatically pause when the screen is off | "autoPauseIfScreenOff" | true
Automatically pause when on battery | "autoPauseIfOnBattery" | false
Automatic pause check interval | "autoPauseCheckIntervalMs" | 500 ms, 100-10000
Preview size | "previewSize" | 3 (Normal), 0 disables previews, 1-5 maps to 100-500 px
Delay before showing the first preview | "previewDelayMs" | 1000 ms, 0-10000
Delay before leaving preview mode after moving away | "previewResetDelayMs" | 2000 ms, 0-10000
Preview animation duration | "previewAnimationDurationMs" | 140 ms, 0-10000
Number of recent entries to display | "recentDisplayCount" | 6 entries, 0-20
Recently used media | "recentVideo" | [], 0-20 entries
Total size limit for multiple selections | "maxBatchImportKiB" | 31457280 KiB (30 GiB), positive integer

Language codes must exactly match `zh-TW`, `zh-CN`, `ja-JP`, `ko-KR`, or `en-US`; for example, the system language `en-GB` is not automatically mapped to `en-US`.

### Internal constants

Name | Item | Default
--- | --- | ---
Media folder | MEDIA_DIR | `%LOCALAPPDATA%\BB\BB Video Wallpaper\video\`
Media import folder | SINGLE_IMPORT_DIR | `_imports/` inside the media folder
Thumbnail folder | THUMBNAIL_DIR | `%LOCALAPPDATA%\BB\BB Video Wallpaper\thumbnails\`
Blurred wallpaper background folder |  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\backgrounds\`
Log file |  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`
VLC wallpaper playback options |  | Audio disabled, video title hidden, repeat option `--input-repeat=65535`
Default wallpaper scaling mode |  | Images and videos preserve their aspect ratio and fill the screen with centered cropping
Wallpaper selection order on startup |  | Saved wallpaper for the monitor > first recent entry > first media list entry; the file must exist for either of the first two choices
Default wallpaper reattachment delay |  | 0.2 s
Reattachment wait when the desktop is not ready |  | 2 s
Retry interval after wallpaper reattachment fails |  | 2 s
Wallpaper reattachment retry limit |  | 2 retries, 3 attempts in total including the initial attempt
Wake interval when stopping VLC |  | 0.05 s
Desktop readiness check interval on startup |  | 1 s
Desktop readiness timeout on startup |  | 120 s
Notification display duration |  | 3 s
Log level |  | INFO
Maximum size per log file |  | 2 MiB
Number of rotated logs to keep |  | 3 files
Longest preview image edge |  | `previewSize * 100` px, excluding 4 px of padding on each side; shrinks when screen space is insufficient
Preview background color |  | #202020
Preview padding |  | 4 px
Gap between the preview and menu |  | 8 px, preferably on the left; moves to the right if there is not enough space
Fallback when the loading image cannot be loaded |  | Width `previewSize * 100` px, height rounded to 16:9, dark gray (`Qt.GlobalColor.darkGray`)
Thumbnail width |  | `previewSize * 100` px, height follows the media aspect ratio; sizes are generated on demand and cached separately
Thumbnail format and quality |  | PNG
VLC thumbnail options |  | Hardware decoding (`--avcodec-hw=none`), audio, video titles, and OSD disabled; `--quiet` enabled
Video metadata parsing timeout |  | 5 s
Video frame capture timeout |  | 10 s
Polling interval while parsing or capturing |  | 0.05 s
Frame used for video thumbnails |  | First decoded frame
Supported video file extensions | SUPPORTED_VIDEO_EXTENSIONS | .mp4, .mkv, .webm, .mov, .avi
Supported image file extensions | SUPPORTED_IMAGE_EXTENSIONS | .jpg, .jpeg, .png, .bmp, .webp
Additional disk space reserved for imports | IMPORT_RESERVE_BYTES | 200 MiB
Import read chunk size |  | 1 MiB for both SHA-256 calculation and file copying
Maximized window detection edge tolerance | FULLSCREEN_MARGIN | 4 px, based on the monitor work area
Window titles excluded from maximized window detection | WINDOW_TITLE_BLACKLIST | `""`, `default ime`, `msctfime ui`, `windows 輸入體驗`, `搜尋`, `search`, `開始`, `start`, `工作檢視`, `task view`
Window classes excluded from maximized window detection | SHELL_CLASSES | `Progman`, `WorkerW`, `Shell_TrayWnd`, `Shell_SecondaryTrayWnd`
Timeout per desktop attachment message |  | 1 s
Launch on system startup |  | false when no existing task is present; the actual state depends on whether the Windows scheduled task exists; when enabled, it runs at logon

# VLC

`bb-video-wallpaper-setup.exe` includes a reduced version of **VLC 3.0.24**, containing only the components required by **BB Video Wallpaper** for video playback.\
VLC is open-source software. For copyright and license information, please refer to the VLC license documents located in `Installation Directory/VLC/`.

# License

**BB Video Wallpaper** is licensed under the MIT License.\
The included VLC 3.0.24 components are provided under the applicable VLC license terms.
