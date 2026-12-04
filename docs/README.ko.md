<img src="../assets/logo.svg" width="60px" height="60px" align="right">

# BB 동영상 배경화면

**[繁體中文](../README.md) | [简体中文](README.cn.md) | [日本語](README.ja.md) | 한국어 | [English](README.en.md)**

동영상을 바탕 화면 배경으로 재생할 수 있는 가벼운 배경화면 관리 프로그램입니다.\
배경화면을 한 폴더에 보관하여 언제든지 간편하게 전환할 수 있습니다.

- 작은 용량 (약 200 MiB)
- 최근 사용한 배경화면 기록
- 자동 일시 중지 조건 선택 (창 최대화, 화면 꺼짐, 배터리 사용)
- Windows 시작 시 자동 실행 옵션

### 스크린샷

<p align="center"><img src="../assets/screenshot.ko.png" alt="스크린샷"></p>

# 다운로드

### Releases에서 최신 버전 다운로드

- [bb-video-wallpaper-setup.exe](https://github.com/BeefBB/bb-video-wallpaper/releases)

# 사용 방법

1. 시스템 트레이 아이콘을 마우스 오른쪽 버튼으로 클릭하고 "배경화면 추가"를 선택합니다
2. 동영상이나 이미지를 선택합니다
3. 이후에는 "배경화면 선택"에서 배경화면을 전환할 수 있습니다

"배경화면 폴더 열기"로 동영상이나 이미지를 직접 추가한 다음, "배경화면 선택"에서 선택할 수도 있습니다.

> "최근 기록 지우기"는 현재 배경화면을 유지하면서 최근 사용 기록을 지웁니다. 파일은 삭제하지 않습니다.

## Q & A

- 이미지도 배경화면으로 사용할 수 있나요?
  - 네. **BB 동영상 배경화면**은 이미지도 지원합니다.
- 소리도 재생할 수 있나요?
  - 동영상은 항상 음소거 상태로 재생됩니다.
- 어떤 형식을 지원하나요?
  - 동영상은 `.mp4`, `.mkv`, `.webm`, `.mov`, `.avi`를 지원합니다.
  - 이미지는 `.jpg`, `.jpeg`, `.png`, `.bmp`, `.webp`를 지원합니다.
- 배경화면을 어떻게 삭제하나요?
  - 메뉴에서 배경화면을 직접 삭제할 수 없습니다. "배경화면 폴더 열기"를 선택한 다음 파일을 직접 삭제하세요.
- 배경화면을 추가했는데 왜 배경화면이 바뀌지 않나요?
  - 모니터가 한 대라면 파일을 하나만 가져올 때 자동으로 적용됩니다.
  - 모니터가 여러 대라면 배경화면 폴더에 지원되는 동영상이나 이미지가 하나도 없는 상태에서 파일을 하나만 가져올 때 자동으로 적용됩니다.
  - 그 외에는 "배경화면 선택" 또는 각 모니터의 메뉴에서 직접 적용할 수 있습니다.
- 모니터 두 대에 서로 다른 배경화면을 사용할 수 있나요?
  - 네. 시스템 트레이에서 각 모니터의 메뉴를 열어 배경화면을 따로 선택할 수 있습니다.
  - 한 모니터의 배경화면을 다른 모니터와 함께 전환하려면 해당 모니터의 메뉴에서 "모니터 따라가기"를 선택한 뒤 따라갈 모니터를 고르세요.
- 동영상이 가끔 일시 중지되는 이유는 무엇인가요?
  - 일부 자동 일시 중지 옵션이 기본으로 활성화되어 있습니다.
  - "옵션" > "자동 일시 중지"에서 확인할 수 있습니다.
- 배경화면 가장자리가 잘리는 이유는 무엇인가요?
  - 기본값인 "채우기"는 배경화면을 가운데에 배치하고 화면을 가득 채우도록 가장자리를 자릅니다.
  - "크기 조정 모드"에서 다른 옵션을 사용해 보세요.
- 여러 파일을 한꺼번에 가져올 수 있나요?
  - 네. "배경화면 추가"에서 여러 동영상이나 이미지를 한 번에 선택할 수 있습니다.
- 여러 파일을 한꺼번에 가져올 때 크기 제한이 있나요?
  - 여러 파일을 가져올 때 기본 총 크기 제한은 30 GiB입니다. 파일을 하나만 가져올 때는 총 크기 제한이 적용되지 않습니다.
- 여러 파일을 가져오는 도중 "가져오기 취소"를 누르면 이미 가져온 파일은 어떻게 되나요?
  - 가져오기가 완료된 파일은 그대로 남아 나중에도 메뉴에서 선택할 수 있습니다.
- 배경화면 항목 위에 마우스를 올릴 때 나타나는 미리보기를 끌 수 있나요?
  - 네. "옵션" > "미리보기 크기"에서 "미리보기 사용 안 함"을 선택하세요.
- 동영상 화면이 검게 나오거나 재생이 끊기면 어떻게 하나요?
  - "고급" > "하드웨어 디코딩 (자동으로 다시 시작됩니다)"에서 다른 모드를 사용해 보세요.
- 배경화면 파일은 어디에 저장되나요?
  - 시스템 트레이에서 "배경화면 폴더 열기"를 선택하면 배경화면 파일을 볼 수 있습니다.
  - 모든 데이터 파일은 `%LOCALAPPDATA%\BB\BB Video Wallpaper\`에 저장됩니다.
- 프로그램을 제거한 뒤에도 가져온 배경화면이 남아 있나요?
  - 네. 데이터 파일은 `%LOCALAPPDATA%\BB\BB Video Wallpaper\`에 남습니다.

## 고급 사용 방법

**BB 동영상 배경화면**의 여러 기본값을 변경할 수 있습니다. "고급" > "설정 파일 열기"를 선택하거나 `%LOCALAPPDATA%\BB\BB Video Wallpaper\config.json`을 직접 여세요.\
아래의 [기본값](#기본값)을 참고하세요.

## 로그

문제가 발생하면 `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`를 확인하세요. 로그에는 작업 내역, 경고 및 오류가 기록되며, 처리된 예외에는 전체 스택 추적이 포함됩니다.

# 직접 빌드하려면?

## 요구 사항

- [VLC](https://www.videolan.org/)
- [Inno Setup](https://jrsoftware.org/inno-setup)

## 처음 준비하기

1. 저장소 복제

```
git clone https://github.com/BeefBB/bb-video-wallpaper.git
```

2. `VLC\` 폴더를 프로젝트에 복사하고 그 안의 `libvlc.dll`도 프로젝트 루트에 별도로 복사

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

## 실행 (.bat 사용)

`run.bat`을 두 번 클릭하여 실행합니다.

`create-vlc-lite.ps1`을 마우스 오른쪽 버튼으로 클릭하고 "PowerShell에서 실행"을 선택하여 `VLC-lite\`를 만듭니다.\
그런 다음 `build.bat`을 두 번 클릭하여 Inno Setup으로 패키징할 앱을 빌드합니다.

> `run.bat`과 `build.bat`은 `python` 명령을 사용합니다.\
> 문제가 발생하면 스크립트의 `python -m venv .venv`를 `py -m venv .venv`로 바꿔야 할 수 있습니다.

> `create-vlc-lite.ps1`을 실행하면 기존 `VLC-lite\` 폴더가 삭제됩니다.

## 실행 (수동)

```
cd bb-video-wallpaper
```

가상 환경 만들기

```
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

앱 직접 실행

> 관리자 권한이 필요합니다.

```
python bb-video-wallpaper.py
```

앱 빌드

```
pyinstaller --noconfirm --onedir --noconsole --uac-admin --icon=icon/bb-video-wallpaper.ico --name="BB Video Wallpaper" --add-data "icon;icon" bb-video-wallpaper.py
```

빌드 결과는 `./dist`에 생성됩니다. 그런 다음 `lang/`, `VLC/`, `libvlc.dll`을 `.exe` 옆에 배치하세요.\
최종 폴더 구조는 다음과 같습니다.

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

> `build.bat`에 Qt 번역 파일을 삭제하는 명령이 추가되었습니다.
>
> ```
> del "dist\BB Video Wallpaper\_internal\PySide6\translations\*.qm"
> ```

## 설치 파일 만들기

앱을 먼저 빌드한 다음 Inno Setup에서 `installer/BB Video Wallpaper.iss`를 열고 "Compile"을 선택하세요.

## 기본값

### config.json

이름 | 항목 | 기본값
--- | --- | ---
언어 | "language" | 필드가 없으면: 설치 언어 > 시스템 언어 > 중국어 번체; 필드가 있지만 유효하지 않으면: 중국어 번체
글꼴 크기 | "fontSize" | 11 pt, 6-48
모니터별 배경화면 | "screenWallpapers" | {}
미디어 크기 조정 모드 | "scalingMode" | {}, 기록이 없으면 fill 사용
미디어 여백 색상 | "backgroundColor" | {}, 맞춤 모드에서 자동으로 계산하고 저장
모니터 따라가기 관계 | "screenFollows" | {}
시작 시 모니터 따라가기 관계 복원 전 대기 시간 | "followRestoreDelayMs" | 3000 ms, 0-60000, 저장된 따라가기 관계가 있을 때만 대기
따라가는 모니터의 정기 동기화 간격 | "followSyncIntervalMs" | 60000 ms, 1000-600000
따라가는 모니터의 동기화 오차 허용값 | "followSyncToleranceMs" | 500 ms, 0-10000
하드웨어 디코딩 | "hardwareDecoding" | any (자동), 사용 가능한 값: any, d3d11va, dxva2, none
다시 시작한 후 재생 상태 복원 | "restorePlaybackState" | true
모니터별 수동 재생 상태 | "screenPlaybackStates" | {}, 모니터마다 play, pause, stop 중 하나
창 최대화 시 자동 일시 중지 | "autoPauseIfFullscreen" | true
시작 시 최대화 감지 지연 시간 | "fullscreenDetectionDelayMs" | 10000 ms, 0-60000
화면 꺼짐 시 자동 일시 중지 | "autoPauseIfScreenOff" | true
배터리 사용 시 자동 일시 중지 | "autoPauseIfOnBattery" | false
자동 일시 중지 확인 간격 | "autoPauseCheckIntervalMs" | 500 ms, 100-10000
미리보기 크기 | "previewSize" | 3 (보통), 0은 미리보기 사용 안 함, 1-5는 100-500 px에 대응
첫 미리보기 표시 전 대기 시간 | "previewDelayMs" | 1000 ms, 0-10000
항목을 벗어난 뒤 미리보기 모드를 종료하기까지의 시간 | "previewResetDelayMs" | 2000 ms, 0-10000
미리보기 애니메이션 시간 | "previewAnimationDurationMs" | 140 ms, 0-10000
최근 기록 표시 개수 | "recentDisplayCount" | 6개, 0-20
최근 사용 기록 | "recentVideo" | [], 0-20개
여러 파일 선택 시 총 크기 제한 | "maxBatchImportKiB" | 31457280 KiB (30 GiB), 양의 정수

언어 코드는 `zh-TW`, `zh-CN`, `ja-JP`, `ko-KR`, `en-US` 중 하나와 정확히 일치해야 합니다. 예를 들어 시스템 언어가 `en-GB`여도 `en-US`로 자동 매핑되지 않습니다.

### 내부 상수

이름 | 항목 | 기본값
--- | --- | ---
미디어 폴더 | MEDIA_DIR | `%LOCALAPPDATA%\BB\BB Video Wallpaper\video\`
미디어 가져오기 폴더 | SINGLE_IMPORT_DIR | 미디어 폴더 안의 `_imports/`
썸네일 폴더 | THUMBNAIL_DIR | `%LOCALAPPDATA%\BB\BB Video Wallpaper\thumbnails\`
배경화면용 흐림 이미지 폴더 |  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\backgrounds\`
로그 파일 |  | `%LOCALAPPDATA%\BB\BB Video Wallpaper\log\log.log`
VLC 배경화면 재생 옵션 |  | 오디오 비활성화, 동영상 제목 숨김, 반복 옵션 `--input-repeat=65535`
기본 배경화면 크기 조정 방식 |  | 이미지와 동영상 모두 종횡비를 유지하며 중앙을 기준으로 잘라 화면을 채움
시작 시 배경화면 선택 순서 |  | 해당 모니터에 저장된 배경화면 > 최근 기록의 첫 항목 > 미디어 목록의 첫 항목, 앞의 두 후보는 파일이 존재해야 함
배경화면 재연결 기본 지연 시간 |  | 0.2 s
바탕 화면이 준비되지 않았을 때 재연결 대기 시간 |  | 2 s
배경화면 재연결 실패 후 재시도 간격 |  | 2 s
배경화면 재연결 실패 후 최대 재시도 횟수 |  | 재시도 2회, 최초 시도를 포함해 총 3회
VLC 중지 시 깨우기 간격 |  | 0.05 s
시작 시 바탕 화면 준비 상태 확인 간격 |  | 1 s
시작 시 바탕 화면 준비 대기 시간 제한 |  | 120 s
알림 표시 시간 |  | 3 s
로그 수준 |  | INFO
로그 파일당 최대 크기 |  | 2 MiB
이전 로그 보관 개수 |  | 3개
미리보기 이미지의 가장 긴 변 |  | `previewSize * 100` px, 좌우 각각 4 px의 안쪽 여백 제외, 화면 공간이 부족하면 축소
미리보기 배경색 |  | #202020
미리보기 안쪽 여백 |  | 4 px
미리보기와 메뉴 사이 간격 |  | 8 px, 왼쪽에 우선 표시하고 공간이 부족하면 오른쪽에 표시
로딩 이미지를 불러오지 못했을 때 대체 이미지 |  | 너비 `previewSize * 100` px, 높이는 16:9 비율로 반올림, 짙은 회색 (`Qt.GlobalColor.darkGray`)
썸네일 너비 |  | `previewSize * 100` px, 높이는 미디어의 종횡비에 맞춰 조정; 필요한 크기만 생성하고 각각 캐시
썸네일 형식 및 품질 |  | PNG
썸네일용 VLC 옵션 |  | 하드웨어 디코딩 (`--avcodec-hw=none`), 오디오, 동영상 제목 및 OSD 비활성화, `--quiet` 활성화
동영상 정보 분석 제한 시간 |  | 5 s
동영상 프레임 캡처 제한 시간 |  | 10 s
분석 및 캡처 대기 중 확인 간격 |  | 0.05 s
동영상 썸네일에 사용할 프레임 |  | 처음 디코딩된 프레임
지원하는 동영상 확장자 | SUPPORTED_VIDEO_EXTENSIONS | .mp4, .mkv, .webm, .mov, .avi
지원하는 이미지 확장자 | SUPPORTED_IMAGE_EXTENSIONS | .jpg, .jpeg, .png, .bmp, .webp
가져오기 시 추가로 확보할 여유 공간 | IMPORT_RESERVE_BYTES | 200 MiB
가져오기 읽기 블록 크기 |  | SHA-256 계산과 파일 복사 모두 1 MiB
최대화 감지 경계 허용값 | FULLSCREEN_MARGIN | 4 px, 모니터 작업 영역을 기준으로 판단
최대화 감지에서 제외할 창 제목 | WINDOW_TITLE_BLACKLIST | `""`, `default ime`, `msctfime ui`, `windows 輸入體驗`, `搜尋`, `search`, `開始`, `start`, `工作檢視`, `task view`
최대화 감지에서 제외할 창 클래스 | SHELL_CLASSES | `Progman`, `WorkerW`, `Shell_TrayWnd`, `Shell_SecondaryTrayWnd`
바탕 화면 연결 메시지당 제한 시간 |  | 1 s
Windows 시작 시 자동 실행 |  | 기존 작업이 없으면 false, 실제 상태는 Windows 예약 작업의 존재 여부에 따라 결정, 활성화하면 로그온 시 실행

# VLC

`bb-video-wallpaper-setup.exe`에는 **BB 동영상 배경화면**의 동영상 재생에 필요한 구성 요소만 남긴 **VLC 3.0.24** 축소 버전이 포함되어 있습니다.\
VLC는 오픈 소스 소프트웨어입니다. 저작권 및 라이선스 정보는 `설치 폴더/VLC/`에 있는 VLC 라이선스 문서를 참조하세요.

# 라이선스

**BB 동영상 배경화면**은 MIT License로 배포됩니다.\
포함된 VLC 3.0.24 구성 요소에는 해당 VLC 라이선스 조건이 적용됩니다.
