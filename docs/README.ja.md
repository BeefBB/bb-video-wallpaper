<img src="../assets/logo.svg" width="60px" height="60px" align="right">

# BB 動画壁紙

**[繁體中文](../README.md) | [简体中文](README.cn.md) | 日本語 | [한국어](README.ko.md) | [English](README.en.md)**

壁紙として動画を再生できる、軽量な壁紙管理ソフトウェアです。\
壁紙を1つのフォルダに保存し、いつでも簡単に切り替えることができます。

- 軽量（約200 MiB）
- 最近使った壁紙を記録
- 各種の自動一時停止条件を選択可能（ウィンドウの最大化、画面オフ、バッテリー駆動時）
- Windows 起動時の自動起動に対応

### スクリーンショット

<p align="center"><img src="../assets/screenshot.ja.png" alt="スクリーンショット"></p>

# ダウンロード

### Releases から最新版をダウンロード

- [bb-video-wallpaper-setup.exe](https://github.com/BeefBB/bb-video-wallpaper/releases)

# 使い方

1. システムトレイのアイコンを右クリックし、「壁紙を追加」を選択
2. 動画または画像を選択
3. 以降は「壁紙を選択」から壁紙を切り替えられます

「壁紙フォルダーを開く」から動画や画像を手動で入れ、「壁紙を選択」から選ぶこともできます。

> 「履歴をクリア」は現在の壁紙を残して最近の使用履歴を消去します。ファイルは削除されません。

## Q & A

- 画像も壁紙にできますか？
  - はい。**BB 動画壁紙**は画像にも対応しています。
- 音声は再生できますか？
  - 動画は常にミュートで再生されます。
- 対応している形式は何ですか？
  - 動画は `.mp4`、`.mkv`、`.webm`、`.mov`、`.avi` に対応しています。
  - 画像は `.jpg`、`.jpeg`、`.png`、`.bmp`、`.webp` に対応しています。
- 壁紙を削除するにはどうすればよいですか？
  - メニューから直接壁紙を削除することはできません。「壁紙フォルダーを開く」を選び、壁紙ファイルを手動で削除してください。
- 壁紙を追加しても壁紙が切り替わらないのはなぜですか？
  - モニターが 1 台の場合は、ファイルを 1 つだけインポートしたときに自動で適用されます。
  - モニターが複数ある場合は、壁紙フォルダーに対応する動画や画像が一つもない状態で、ファイルを 1 つだけインポートしたときに自動で適用されます。
  - それ以外の場合は、「壁紙を選択」または各モニターのメニューから手動で適用できます。
- 2 台のモニターに別々の壁紙を設定できますか？
  - はい。システムトレイの各モニターのメニューから、それぞれの壁紙を選択できます。
  - 一方の壁紙をもう一方に合わせて切り替えるには、そのモニターのメニューで「モニターに追従」を選び、追従先のモニターを選択します。
- 動画がときどき一時停止するのはなぜですか？
  - 一部の自動一時停止オプションは、初期設定で有効になっています。
  - 「オプション」>「自動一時停止」で確認できます。
- 壁紙の端が切れるのはなぜですか？
  - 既定の「画面を埋める」では、壁紙を中央に配置し、画面全体を覆うように端を切り取ります。
  - 「拡大縮小モード」のほかの設定をお試しください。
- 複数のファイルを一度にインポートできますか？
  - はい。「壁紙を追加」で複数の動画や画像を選択できます。
- 複数のファイルをインポートする場合、サイズの上限はありますか？
  - 複数ファイルをまとめてインポートする場合、合計サイズの既定の上限は 30 GiB です。ファイルを 1 つだけインポートする場合、合計サイズの制限はありません。
- 複数のファイルをインポート中に「インポートをキャンセル」を選ぶと、インポート済みのファイルはどうなりますか？
  - インポートが完了したファイルはそのまま残り、引き続きメニューから選択できます。
- 壁紙の項目にマウスを合わせたときに表示されるプレビューを無効にできますか？
  - はい。「オプション」>「プレビューサイズ」で「プレビューを無効化」を選択してください。
- 動画の画面が真っ黒になったり、再生が途切れたりする場合はどうすればいいですか？
  - 「詳細設定」>「ハードウェアデコード (自動で再起動します)」で別のモードをお試しください。
- 壁紙のファイルはどこに保存されますか？
  - システムトレイから「壁紙フォルダーを開く」を選ぶと、壁紙のファイルを確認できます。
  - すべてのデータファイルは `%LOCALAPPDATA%\BB\BB Video Wallpaper\` に保存されます。
- アンインストール後も、インポートした壁紙は残りますか？
  - はい。データファイルは `%LOCALAPPDATA%\BB\BB Video Wallpaper\` に残ります。

## 詳細な使い方

**BB 動画壁紙**のデフォルト値の多くは変更できます。「詳細設定」>「設定ファイルを開く」を選ぶか、`%LOCALAPPDATA%\BB\BB Video Wallpaper\config.json` を直接開きます。\
下記の[デフォルト値](#デフォルト値)を参照してください。

## ログ

問題が発生した場合は、`%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log` を確認してください。ログには操作情報、警告、エラーが記録され、捕捉された例外には完全なスタックトレースが含まれます。

# 自分でビルドする場合

## 必要なもの

- [VLC](https://www.videolan.org/)
- [Inno Setup](https://jrsoftware.org/inno-setup)

## 初回の準備

1. リポジトリをクローンする

```
git clone https://github.com/BeefBB/bb-video-wallpaper.git
```

2. `VLC\` フォルダーをプロジェクトにコピーし、その中の `libvlc.dll` もプロジェクトのルートにコピーする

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

## 実行（.bat を使用）

`run.bat` をダブルクリックすると起動します。

`create-vlc-lite.ps1` を右クリックし、「PowerShell で実行」を選択して `VLC-lite\` を作成します。\
次に、`build.bat` をダブルクリックし、Inno Setup でパッケージ化するアプリをビルドします。

> `run.bat` と `build.bat` は `python` コマンドを使用します。\
> 問題が発生した場合は、スクリプト内の `python -m venv .venv` を `py -m venv .venv` に変更すると解決することがあります。

> `create-vlc-lite.ps1` を実行すると、既存の `VLC-lite\` フォルダーは削除されます。

## 実行（手動）

```
cd bb-video-wallpaper
```

仮想環境を作成する

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

アプリを直接実行する

> 管理者権限が必要です。

```
python bb-video-wallpaper.py
```

アプリをビルドする

```
pyinstaller --noconfirm --onedir --noconsole --uac-admin --icon=icon/bb-video-wallpaper.ico --name="BB Video Wallpaper" --add-data "icon;icon" bb-video-wallpaper.py
```

ビルド後のファイルは `./dist` に生成されます。その後、`lang/`、`VLC/`、`libvlc.dll` を `.exe` と同じ場所に配置してください。\
以下のような構成になります。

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

> `build.bat` に、Qt の翻訳ファイルを削除するコマンドが追加されました。
>
> ```
> del "dist\BB Video Wallpaper\_internal\PySide6\translations\*.qm"
> ```

## インストーラーの作成

アプリをビルドしてから、Inno Setup で `installer/BB Video Wallpaper.iss` を開き、「Compile」を選択します。

## デフォルト値

### config.json

名前 | 項目 | デフォルト値
--- | --- | ---
言語 | "language" | フィールドがない場合: インストール時の言語 > システム言語 > 繁体字中国語; フィールドが存在しても無効な場合: 繁体字中国語
フォントサイズ | "fontSize" | 11 pt, 6-48
各モニターの壁紙 | "screenWallpapers" | {}
素材の拡大縮小モード | "scalingMode" | {}, 記録がない場合は fill
素材の余白の色 | "backgroundColor" | {}, 全体を表示するときに自動で計算して保存
モニターの追従関係 | "screenFollows" | {}
起動時に追従関係を復元するまでの待機時間 | "followRestoreDelayMs" | 3000 ms, 0-60000, 保存済みの追従関係がある場合のみ待機
追従モニターの定期同期間隔 | "followSyncIntervalMs" | 60000 ms, 1000-600000
追従モニターの同期誤差許容値 | "followSyncToleranceMs" | 500 ms, 0-10000
ハードウェアデコード | "hardwareDecoding" | any (自動), 選択肢: any, d3d11va, dxva2, none
再起動後に再生状態を復元 | "restorePlaybackState" | true
各モニターの手動再生状態 | "screenPlaybackStates" | {}, 各モニターに play、pause、stop のいずれか
ウィンドウ最大化時に自動一時停止 | "autoPauseIfFullscreen" | true
起動時の最大化検出開始までの待機時間 | "fullscreenDetectionDelayMs" | 10000 ms, 0-60000
画面オフ時に自動一時停止 | "autoPauseIfScreenOff" | true
バッテリー駆動時に自動一時停止 | "autoPauseIfOnBattery" | false
自動一時停止の確認間隔 | "autoPauseCheckIntervalMs" | 500 ms, 100-10000
プレビューサイズ | "previewSize" | 3 (標準), 0 はプレビューを無効化, 1-5 は 100-500 px に対応
初回プレビュー表示までの待機時間 | "previewDelayMs" | 1000 ms, 0-10000
項目から離れた後にプレビューモードを終了するまでの時間 | "previewResetDelayMs" | 2000 ms, 0-10000
プレビューアニメーションの時間 | "previewAnimationDurationMs" | 140 ms, 0-10000
最近の使用履歴の表示件数 | "recentDisplayCount" | 6 件, 0-20
最近の使用履歴 | "recentVideo" | [], 0-20 件
複数選択時の合計サイズ上限 | "maxBatchImportKiB" | 31457280 KiB (30 GiB), 正の整数

言語コードは `zh-TW`, `zh-CN`, `ja-JP`, `ko-KR`, `en-US` のいずれかと完全に一致する必要があります。例えば、システム言語が `en-GB` の場合、`en-US` には自動的に対応付けられません。

### 内部定数

名前 | 項目 | デフォルト値
--- | --- | ---
メディアフォルダー | MEDIA_DIR | `%LOCALAPPDATA%\BB\BB Video Wallpaper\video\`
素材のインポート先フォルダー | SINGLE_IMPORT_DIR | メディアフォルダー内の `_imports/`
サムネイルフォルダー | THUMBNAIL_DIR | `%LOCALAPPDATA%\BB\BB Video Wallpaper\thumbnails\`
壁紙用ぼかし背景フォルダー |  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\backgrounds\`
ログファイル |  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`
VLC の壁紙再生オプション |  | 音声無効, 動画タイトル非表示, リピート設定 `--input-repeat=65535`
壁紙の既定の拡大縮小方式 |  | 画像・動画ともに縦横比を維持し、中央でトリミングして画面を埋める
起動時の壁紙選択順序 |  | そのモニターに保存された壁紙 > 最近の使用履歴の先頭 > メディア一覧の先頭; 保存された壁紙と履歴の候補は、ファイルが存在する場合のみ使用
壁紙の再アタッチのデフォルト遅延 |  | 0.2 s
デスクトップが未準備の場合の再アタッチ待機時間 |  | 2 s
壁紙の再アタッチ失敗時の再試行間隔 |  | 2 s
壁紙の再アタッチ失敗時の再試行上限 |  | 再試行 2 回, 初回を含めて計 3 回
VLC 停止時のウェイクアップ間隔 |  | 0.05 s
起動時のデスクトップ準備確認間隔 |  | 1 s
起動時のデスクトップ準備待ちタイムアウト |  | 120 s
通知の表示時間 |  | 3 s
ログレベル |  | INFO
ログファイルごとの最大サイズ |  | 2 MiB
古いログの保持数 |  | 3 ファイル
プレビュー画像の最長辺 |  | `previewSize * 100` px, 左右それぞれ 4 px の内側余白を除く; 画面の空き領域が足りない場合は縮小
プレビュー背景色 |  | #202020
プレビューの内側余白 |  | 4 px
プレビューとメニューの間隔 |  | 8 px, 左側を優先し、空き領域が足りない場合は右側に表示
読み込み中表示用の画像を読み込めない場合の代替画像 |  | 幅 `previewSize * 100` px, 高さは 16:9 で丸める, ダークグレー (`Qt.GlobalColor.darkGray`)
サムネイルの幅 |  | `previewSize * 100` px, 高さはメディアの縦横比に応じて調整; 必要なサイズのみ生成して個別にキャッシュ
サムネイルの形式と品質 |  | PNG
サムネイル用 VLC オプション |  | ハードウェアデコード (`--avcodec-hw=none`), 音声, 動画タイトル, OSD を無効化し、`--quiet` を有効化
動画情報の解析タイムアウト |  | 5 s
動画フレームの取得タイムアウト |  | 10 s
解析・取得待機中の確認間隔 |  | 0.05 s
動画サムネイルに使用するフレーム |  | 最初にデコードされたフレーム
対応する動画の拡張子 | SUPPORTED_VIDEO_EXTENSIONS | .mp4, .mkv, .webm, .mov, .avi
対応する画像の拡張子 | SUPPORTED_IMAGE_EXTENSIONS | .jpg, .jpeg, .png, .bmp, .webp
インポート時に追加で確保する空き容量 | IMPORT_RESERVE_BYTES | 200 MiB
インポート時の読み取りブロックサイズ |  | SHA-256 計算・ファイルコピーともに 1 MiB
最大化検出時の境界許容値 | FULLSCREEN_MARGIN | 4 px, モニターの作業領域を基準に判定
最大化検出から除外するウィンドウタイトル | WINDOW_TITLE_BLACKLIST | `""`, `default ime`, `msctfime ui`, `windows 輸入體驗`, `搜尋`, `search`, `開始`, `start`, `工作檢視`, `task view`
最大化検出から除外するウィンドウクラス | SHELL_CLASSES | `Progman`, `WorkerW`, `Shell_TrayWnd`, `Shell_SecondaryTrayWnd`
デスクトップへのアタッチメッセージごとのタイムアウト |  | 1 s
Windows 起動時の自動起動 |  | 既存タスクがなければ false; 実際の状態は Windows のスケジュール済みタスクの有無による; 有効時はログオン時に実行

# VLC

`bb-video-wallpaper-setup.exe` には、**BB 動画壁紙**での動画再生に必要なコンポーネントのみを残した、削減版の **VLC 3.0.24** が含まれています。\
VLC はオープンソースソフトウェアです。関連する著作権およびライセンス情報については、`インストール先/VLC/` にある VLC のライセンス文書をご確認ください。

# ライセンス

**BB 動画壁紙**は MIT License を採用しています。\
ソフトウェアに含まれる VLC 3.0.24 の関連コンポーネントは、VLC に適用されるライセンス条件に従って提供されます。
