import ctypes
from collections.abc import Sequence
import sys
import os
from ctypes import wintypes
from pathlib import Path
from stat import S_ISREG
import time
import subprocess
import logging
from logging.handlers import RotatingFileHandler
from typing import cast

from win32con import WM_DESTROY

from PySide6.QtWidgets import QApplication, QWidget, QSystemTrayIcon, QMenu, QFileDialog, QMessageBox, QProxyStyle
from PySide6.QtCore import QByteArray, Qt, QTimer, QThread, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QFont, QImage, QImageReader, QPainter, QPixmap, QScreen, QCursor

import bb_image_display
import bb_video_display
from config import ConfigStore, SUPPORTED_LANGUAGES, get_scaling_mode
from media_import import MediaImportCancelled, check_import_cancelled, import_media
from media_preview import MediaPreviewController, MediaPreviewMenu
from playback import AutoPauseReason, PlaybackState, big_ben, update_auto_pause
from screen_groups import AutoPauseHandler, ScreenGroupController, ScreenGroups
from thumbnails import (
    SUPPORTED_VIDEO_EXTENSIONS,
    SUPPORTED_IMAGE_EXTENSIONS,
    SUPPORTED_MEDIA_EXTENSIONS,
    ImageCacheClearThread,
    ThumbnailRequest,
    ThumbnailThread,
    cleanup_orphaned_thumbnails,
    get_ray_mode,
)
from windows_integration import (
    check_desktop_ready,
    create_task,
    delete_task,
    get_display_state,
    get_monitor_id,
    get_monitor_positions,
    is_already_running,
    is_any_fullscreen,
    is_on_battery,
    register_power_notification,
    register_taskbar_created_notification,
    run_as_admin,
    screen_pixel_size,
    set_windows_as_wallpaper,
    task_exists,
    unregister_power_notification,
)


logger = logging.getLogger(__name__)

# 啟動時等待桌面逾時
DESKTOP_READY_TIMEOUT_SECONDS = 120


# 由啟動流程設定的路徑
FILE: Path
ROOT_DIR: Path
ICON_PATH: Path
LOADING_IMAGE_PATH: Path
APPDATA_DIR: Path
MEDIA_DIR: Path
SINGLE_IMPORT_DIR: Path
THUMBNAIL_DIR: Path
CONFIG_PATH: Path
LOG_DIR: Path

# 共用物件
config_store: ConfigStore
LANG: dict[str, str] = {}

_vlc_dll_directory: os._AddedDllDirectory | None = None


def initialize_paths() -> None:
    """
    初始化路徑
    """

    global FILE, ROOT_DIR, ICON_PATH, LOADING_IMAGE_PATH
    global APPDATA_DIR, MEDIA_DIR, SINGLE_IMPORT_DIR, THUMBNAIL_DIR, CONFIG_PATH, LOG_DIR

    if getattr(sys, "frozen", False):

        FILE = Path(sys.executable).resolve()
        ROOT_DIR = FILE.parent
        icon_dir = ROOT_DIR / "_internal" / "icon"

    else:

        FILE = Path(__file__).resolve()
        ROOT_DIR = FILE.parent
        icon_dir = ROOT_DIR / "icon"

    ICON_PATH = icon_dir / "bb-video-wallpaper.ico"
    LOADING_IMAGE_PATH = icon_dir / "loading300.jpg"

    APPDATA_DIR = Path(os.environ["LOCALAPPDATA"]) / "BB" / "BB Video Wallpaper"
    MEDIA_DIR = APPDATA_DIR / "video"
    SINGLE_IMPORT_DIR = MEDIA_DIR / "_imports"
    THUMBNAIL_DIR = APPDATA_DIR / "thumbnails"
    CONFIG_PATH = APPDATA_DIR / "config.json"
    LOG_DIR = APPDATA_DIR / "log"

    APPDATA_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(exist_ok=True)
    LOG_DIR.mkdir(exist_ok=True)


def read_version() -> str:
    """
    讀取程式版本號, 讀取失敗時回傳空字串
    """

    try:
        with Path(__file__).with_name("version.txt").open(encoding="utf-8") as version_file:
            return version_file.readline().strip()

    except (OSError, UnicodeDecodeError):
        return ""


def initialize_logging() -> None:
    """
    初始化日誌
    """

    handler = RotatingFileHandler(
        LOG_DIR / "log.log",
        maxBytes=2 * 1024 * 1024,  # 每份最多約 2 MiB
        backupCount=3,             # 額外保留 3 份舊日誌
        encoding="utf-8"
    )

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[handler]
    )


def cleanup_temp_files(directory: Path) -> None:
    """
    清除目錄及子目錄內的暫存檔
    """

    for root, subdirectories, filenames in os.walk(directory):

        folder = Path(root)

        try:
            # 略過連結目錄, 避免清理其指向的其他位置
            if folder.resolve() != folder.absolute():
                subdirectories.clear()
                continue

        except (OSError, RuntimeError):
            subdirectories.clear()
            logger.warning("檢查暫存檔目錄失敗 - %s", folder, exc_info=True)
            continue

        for name in filenames:
            if not name.lower().endswith(".bbtmp"):
                continue

            path = folder / name
            try:
                path.unlink(missing_ok=True)
            except OSError:
                logger.warning("清除暫存檔失敗 - %s", path, exc_info=True)


def initialize_vlc() -> bool:
    """
    設定 VLC DLL 搜尋位置並載入原生函式庫
    """

    global _vlc_dll_directory

    vlc_dir = next(
        (path for path in (ROOT_DIR / "VLC-lite", ROOT_DIR / "VLC") if path.is_dir()),
        None
    )

    if vlc_dir is None:
        logger.error("找不到 VLC-lite/ 或 VLC/")
        return False

    _vlc_dll_directory = os.add_dll_directory(str(vlc_dir))
    os.environ["PYTHON_VLC_LIB_PATH"] = str(vlc_dir / "libvlc.dll")
    os.environ["PYTHON_VLC_MODULE_PATH"] = str(vlc_dir)

    try:
        ctypes.CDLL(str(vlc_dir / "libvlccore.dll"))
        ctypes.CDLL(str(vlc_dir / "libvlc.dll"))

    except OSError:
        logger.exception("VLC 載入失敗")
        return False

    return True


def tr(key: str) -> str:
    """
    文字id -> 顯示文字
    """

    return LANG.get(key, key)


def show_already_running_toast() -> None:
    """
    跳出 Windows 系統右下角通知並退出
    """

    app = QApplication(sys.argv)

    tray = QSystemTrayIcon(QIcon(str(ICON_PATH)))
    tray.show()

    # 標題, 內容, 圖示類型, 顯示毫秒數
    tray.showMessage(
        tr("app_name"),
        tr("already_running_message"),
        QSystemTrayIcon.MessageIcon.Information,
        3000
    )

    # 延遲後退出
    QTimer.singleShot(3000, app.quit)
    app.exec()


def get_media() -> list[Path]:
    """
    從 MEDIA_DIR 取得媒體
    """

    media = (
        p for p in MEDIA_DIR.rglob("*")
        if p.suffix.lower() in SUPPORTED_MEDIA_EXTENSIONS and p.is_file()
    )

    return sorted(media, key=lambda p: p.relative_to(MEDIA_DIR).as_posix().casefold())


def shorten_media_name(name: str) -> str:
    """
    縮短媒體名稱
    """

    if len(name) <= 40:
        return name

    return f"{name[:20]} ... {name[-12:]}"


class MediaImportThread(QThread):
    """
    匯入媒體的背景執行緒
    """

    progress = Signal(object, int, int, bool)

    def __init__(self, sources: list[Path]) -> None:

        super().__init__()


        self.sources = sources
        self.destination: Path | None = None
        self.destinations: list[Path] = []
        self.imported_count = 0
        self.reused_count = 0
        self.errors: list[str] = []
        self.error = ""
        self.cancelled = False


    def run(self) -> None:
        """
        預檢檔案與批次大小後逐檔匯入, 回報整批進度並記錄各檔結果
        """

        try:

            sizes: list[int | None] = []

            for source in self.sources:

                check_import_cancelled(self.isInterruptionRequested)

                try:

                    source_stat = source.stat()
                    if not S_ISREG(source_stat.st_mode) or source.suffix.lower() not in SUPPORTED_MEDIA_EXTENSIONS:
                        raise ValueError(source.name)
                    sizes.append(source_stat.st_size)

                except Exception as error:

                    sizes.append(None)
                    logger.exception("新增媒體預檢失敗 - %s", source)

                    reason = str(error) or type(error).__name__
                    if len(self.sources) == 1:
                        self.error = reason
                    else:
                        self.errors.append(f"{source.name}: {reason}")

            total_size = sum(size for size in sizes if size is not None)

            check_import_cancelled(self.isInterruptionRequested)

            if len(self.sources) > 1:
                max_batch_import_bytes = config_store.load(repair=False)["maxBatchImportKiB"] * 1024
                if total_size > max_batch_import_bytes:
                    gibibyte = 1024 * 1024 * 1024
                    raise ValueError(tr("media_import_limit_exceeded").format(
                        # 向上取至小數點後兩位, 避免超限時仍顯示與上限相同的大小
                        size=(total_size * 100 + gibibyte - 1) // gibibyte / 100,
                        limit=max_batch_import_bytes / gibibyte
                    ))

            completed_size = 0

            for index, (source, size) in enumerate(zip(self.sources, sizes), 1):

                check_import_cancelled(self.isInterruptionRequested)

                if size is None:
                    continue

                self.progress.emit(self, min(99, completed_size * 100 // max(1, total_size)), index, True)

                copying = False
                source_size = size

                def report_progress(percent: int) -> None:
                    """
                    將單檔複製百分比換算為整批進度
                    """

                    nonlocal copying
                    copying = True

                    overall = min(99, (completed_size * 100 + source_size * percent) // max(1, total_size))
                    self.progress.emit(self, overall, index, False)

                try:

                    destination = import_media(
                        source,
                        SINGLE_IMPORT_DIR,
                        translate=tr,
                        progress=report_progress,
                        cancelled=self.isInterruptionRequested,
                        expected_size=size
                    )
                    self.destinations.append(destination)

                    if copying:
                        self.imported_count += 1
                    else:
                        self.reused_count += 1

                    if len(self.sources) == 1:
                        self.destination = destination

                except MediaImportCancelled:
                    raise

                except Exception as error:

                    logger.exception("新增媒體失敗 - %s", source)

                    reason = str(error) or type(error).__name__
                    if len(self.sources) == 1:
                        self.error = reason
                    else:
                        self.errors.append(f"{source.name}: {reason}")

                completed_size += size
                percent = min(99, completed_size * 100 // max(1, total_size))
                self.progress.emit(self, percent, index, False)

            check_import_cancelled(self.isInterruptionRequested)

            self.progress.emit(self, 100, len(self.sources), False)

        except MediaImportCancelled:
            self.cancelled = True
            logger.info("已取消新增媒體, 已完成 %s/%s", len(self.destinations), len(self.sources))

        except Exception as e:
            logger.exception("新增媒體預檢失敗 - %s", self.sources)
            self.error = str(e) or type(e).__name__

        finally:
            self.cancelled = self.cancelled or self.isInterruptionRequested()


class DesktopEventWindow(QWidget):
    """
    獨立的隱藏頂層視窗, 用以接收通知, 避免隨 Explorer 的桌布容器一起失效
    """

    taskbar_created = Signal()

    def __init__(self) -> None:

        super().__init__()

        self.taskbar_created_message = 0
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowDoesNotAcceptFocus)

        try:
            # 建立原生 HWND 但不顯示, 頂層視窗才能接收 TaskbarCreated 廣播
            self.taskbar_created_message = register_taskbar_created_notification(int(self.winId()))

        except Exception:
            self.destroy()
            raise


    def nativeEvent(self, eventType: QByteArray | bytes | bytearray | memoryview, message: int) -> tuple[bool, int]:

        if self.taskbar_created_message and eventType == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))

            if msg.message == self.taskbar_created_message:
                self.taskbar_created.emit()
                return True, 0

        return cast(tuple[bool, int], super().nativeEvent(eventType, message))


class Wallpaper(QWidget):
    """
    桌布視窗
    """

    # 影片開始播放訊號
    playback_started = Signal()
    # 桌布媒體變更訊號
    media_changed = Signal()
    # 重掛完成訊號
    reattach_finished = Signal()


    def __init__(self, config: dict, target_screen: QScreen) -> None:
        """
        初始化指定螢幕的桌布, 失敗時釋放已建立的資源
        """

        super().__init__()

        # 正在退出
        self.is_exiting = False
        self.applied_background: ThumbnailRequest | None = None
        # 監聽螢幕亮滅的事件
        self.power_notify = None
        # 不掛在桌布視窗或 Explorer 之下的獨立頂層 HWND
        self.desktop_events = None

        try:
            self._initialize(config, target_screen)

        except Exception:
            self.shutdown()
            self.deleteLater()
            raise


    def _initialize(self, config: dict, target_screen: QScreen) -> None:
        """
        建立桌布資源
        """

        # 目標螢幕(這個桌布將掛載到的螢幕), 重掛時保留同一個目標
        self.target_screen = target_screen
        self.target_screen.geometryChanged.connect(self.on_screen_changed)

        # 正在重建
        self.is_recreating = False
        # 重掛失敗重試次數
        self.reattach_retry_count = 0

        # 重掛用計時器
        self.reattach_timer = QTimer(self)
        self.reattach_timer.setSingleShot(True)
        self.reattach_timer.timeout.connect(lambda: self.try_attach(recreate=True))

        # 目前播放的媒體檔案
        self.current_media: Path | None = None

        # 播放狀態: "play", "pause", "stop"
        self.play_state = "stop"
        # 播放意圖與自動暫停狀態
        self.playback_state = PlaybackState()
        # 縮放模式: "fill", "fit", "stretch"
        self.scaling_mode = "fill"
        # 自訂自動暫停檢查函式, 回傳 True 表示已處理, False 表示交給內建檢查
        self.auto_pause_handler: AutoPauseHandler | None = None

        # 全螢幕檢測就緒
        self.fullscreen_detection_ready = False

        # 螢幕亮滅
        self.screen_off = False

        # 自動暫停設定
        self.auto_pause_if_fullscreen = config["autoPauseIfFullscreen"]
        self.auto_pause_if_screen_off = config["autoPauseIfScreenOff"]
        self.auto_pause_if_on_battery = config["autoPauseIfOnBattery"]

        # 建立視窗
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        # 不接受滑鼠事件
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        # 設成螢幕大小
        self.setGeometry(self.target_screen.geometry())

        # 此螢幕ID(視窗定位後再取得(避免讀到預設位置的螢幕))
        self.screen_id = get_monitor_id(int(self.winId()))

        # 影片顯示物件
        self.instance_video = bb_video_display.Instance(hardware_decoding=config["hardwareDecoding"])
        self.instance_video.setParent(self)
        self.instance_video.playback_started.connect(self.playback_started)
        # 圖片顯示物件
        self.instance_image = bb_image_display.Instance()

        # 啟用全螢幕檢測用計時器
        self.fullscreen_detection_timer = QTimer(self)
        self.fullscreen_detection_timer.setSingleShot(True)
        self.fullscreen_detection_timer.timeout.connect(self.enable_fullscreen_detection)
        self.fullscreen_detection_timer.start(config["fullscreenDetectionDelayMs"])

        # 自動暫停計時器
        self.check_auto_pause_timer = QTimer(self)
        self.check_auto_pause_timer.timeout.connect(lambda: self.check_auto_pause(from_timer=True))
        self.check_auto_pause_timer.start(config["autoPauseCheckIntervalMs"])

        try:
            self.desktop_events = DesktopEventWindow()
            self.desktop_events.taskbar_created.connect(self.on_taskbar_created, Qt.ConnectionType.QueuedConnection)
        except Exception:
            logger.exception("建立工作列重建通知視窗失敗")


    def nativeEvent(self, eventType: QByteArray | bytes | bytearray | memoryview, message: int) -> tuple[bool, int]:
        """
        收到螢幕電源通知時更新自動暫停狀態, 視窗銷毀時安排重掛
        """

        if eventType == b"windows_generic_MSG":

            # 解析 MSG 結構
            msg = wintypes.MSG.from_address(int(message))

            display_state = get_display_state(msg)

            if display_state is not None:
                self.screen_off = display_state == 0
                self.check_auto_pause()
                return True, 0

            # 監聽 切換虛擬桌面/用戶 時的 WM_DESTROY 訊息
            if msg.message == WM_DESTROY:

                self.schedule_reattach()
                return True, 0

        return cast(tuple[bool, int], super().nativeEvent(eventType, message))


    def is_image(self) -> bool:
        """
        目前播放的媒體是否為圖片
        """

        return bool(
            self.current_media and
            self.current_media.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS
        )


    def apply_playback_state(self, state: PlaybackState | None = None, *, force: bool = False) -> None:
        """
        統一套用手動與自動暫停要求的播放狀態
        """

        if self.is_exiting:
            return

        if state is not None:
            self.playback_state = state

        if self.is_image():
            # 圖片沒有暫停狀態, 清除影片的暫停意圖與原因
            requested = "stop" if self.playback_state.requested_state == "stop" else "play"
            self.playback_state = PlaybackState(requested)

        target = self.playback_state.effective_state

        if not force and target == self.play_state:
            return

        if target == "stop":
            self._stop_media_output()
            return

        if not self.current_media:
            return

        if self.is_image():
            self.instance_image.show()

        elif target == "pause":
            self.instance_video.pause()

        else:
            self.instance_video.play()

        self.play_state = target


    def _stop_media_output(self) -> None:
        """
        停止目前輸出
        """

        if self.is_image():
            self.instance_image.hide()

        else:
            self.instance_video.stop()

        self.play_state = "stop"


    def clear_media(self) -> None:
        """
        加入未選擇桌布的群組時, 移除先前的素材與背景
        """

        self.apply_playback_state(PlaybackState(), force=True)
        self.instance_image.close()
        self.instance_video.close()
        self.current_media = None
        self.set_background_image(None)
        self.media_changed.emit()


    def get_playback_time(self) -> int | None:
        """
        取得播放進度
        """

        if (
            self.is_exiting or self.is_recreating or self.is_image() or not self.current_media or
            self.play_state == "stop"
        ):
            return None

        return self.instance_video.get_time()


    def get_playback_length(self) -> int:
        """
        取得影片長度
        """

        return self.instance_video.get_length()


    def is_seekable(self) -> bool:

        return self.instance_video.is_seekable()


    def seek_time(self, position: int) -> bool:
        """
        設定影片進度
        """

        if position < 0 or self.get_playback_time() is None:
            return False

        return self.instance_video.set_time(position)


    def rewind_video(self) -> None:
        """
        播放前歸零, 載入中也要覆蓋重掛時保留的舊進度
        """

        if self.is_image() or self.play_state == "stop":
            return

        if not self.instance_video.set_time(0):
            # 無法定位時只停止這個輸出, 讓接下來的播放從頭開始
            self._stop_media_output()


    def on_taskbar_created(self) -> None:
        """
        工作列重建後啟動, "全新的"重掛嘗試
        """

        if self.is_exiting:
            return

        self.reattach_retry_count = 0
        self.schedule_reattach()
        logger.info("收到 TaskbarCreated, 安排重新掛載桌布")


    def schedule_reattach(self, delay_ms: int = 200) -> None:
        """
        安排一次重掛嘗試, 已有排程時保留原本的執行時間
        """

        if self.is_exiting or self.is_recreating or self.reattach_timer.isActive():
            return

        self.reattach_timer.start(delay_ms)


    def _recreate_window(self) -> None:
        """
        銷毀失效的 HWND, 重新向 Windows 申請新的 HWND
        """

        self._detach_outputs()
        if self.is_exiting:
            return

        self.hide()
        self.destroy(True, True)
        self.create()

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.Tool |
            Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setGeometry(self.target_screen.geometry())

        # 重新掛載前套用目前螢幕方向的縮放設定
        self.apply_scaling()


    def try_attach(self, *, recreate: bool = False) -> bool:
        """
        首次掛載沿用已定位的視窗, 重掛時重建視窗並恢復輸出
        """

        if self.is_exiting or self.is_recreating:
            return False

        self.reattach_timer.stop()
        self.is_recreating = True
        retry = False

        try:

            # 桌面尚未就緒時只等待, 保留掛載失敗的重試次數
            if not check_desktop_ready():
                retry = True
                logger.debug("桌面尚未就緒, 2 秒後再嘗試掛載")
                return False

            if recreate:
                logger.info("重新掛載桌布 - 開始")
                self._recreate_window()
                if self.is_exiting:
                    return False

            self.attach_to_desktop()

            if recreate:
                self.show()
                if self.current_media:
                    self.apply_playback_state(force=True)
                logger.info("重新掛載桌布 - 完成")

            self.reattach_retry_count = 0
            return True

        except Exception:

            logger.exception("掛載桌布時發生錯誤 - %s", self.screen_id)
            if self.is_exiting:
                return False

            if self.reattach_retry_count < 2:
                self.reattach_retry_count += 1
                retry = True
                logger.warning("安排重試掛載桌布(第 %s 次) - %s", self.reattach_retry_count, self.screen_id)

            else:
                logger.error("重新掛載桌布失敗 - %s", self.screen_id)

            return False

        finally:
            self.is_recreating = False
            if retry:
                self.schedule_reattach(2000)
            if recreate:
                self.reattach_finished.emit()


    def on_screen_changed(self, geometry) -> None:
        """
        螢幕解析度變更後啟動, 重掛嘗試
        """

        if self.is_exiting or self.is_recreating:
            return

        self.schedule_reattach()
        logger.info("螢幕解析度變更 - %s, 安排重新掛載桌布", geometry)


    def set_play_media(self, path: Path, config: dict, *, state: PlaybackState | None = None) -> None:
        """
        停止目前輸出並設定媒體, 未指定狀態時沿用目前的播放要求
        """

        if self.is_exiting:
            return

        is_image = path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS

        self._stop_media_output()
        logger.debug("設定播放的媒體檔案 - 停止輸出")

        if is_image:
            self.instance_image.set_media(path)

        else:
            self.instance_video.set_media(path)
            self.instance_image.close()

        self.current_media = path
        if self.applied_background is not None:
            self.set_background_image(None)
        self.apply_scaling(config)
        logger.info("設定播放的媒體檔案 - %s", path)

        self.apply_playback_state(state)
        self.media_changed.emit()


    def get_orientation(self) -> str:
        """
        取得螢幕方向(橫向landscape/直向portrait)
        """

        geometry = self.target_screen.geometry()
        return "landscape" if geometry.width() >= geometry.height() else "portrait"


    def apply_scaling(self, config: dict | None = None) -> None:
        """
        套用目前素材與螢幕方向的顯示選項
        """

        if self.is_exiting or self.current_media is None:
            return

        if config is None:
            config = config_store.load()

        media_path = self.current_media.relative_to(MEDIA_DIR).as_posix()
        self.scaling_mode = get_scaling_mode(config, media_path, self.get_orientation())
        background = config["backgroundColor"].get(media_path)
        if self.applied_background is not None and self.applied_background != self.get_background_request(config):
            self.set_background_image(None)
        color = "#000000" if background in (None, "blur", "ray1", "ray2") else background
        self.instance_image.set_scaling(self.scaling_mode, color)
        self.instance_video.set_scaling(self.scaling_mode, color)


    def get_background_request(self, config: dict) -> ThumbnailRequest | None:
        """
        取得目前素材及螢幕需要的取色縮圖或背景圖片
        """

        path = self.current_media
        if self.is_exiting or path is None:
            return None
        media_path = path.relative_to(MEDIA_DIR).as_posix()
        if get_scaling_mode(config, media_path, self.get_orientation()) != "fit":
            return None

        background = config["backgroundColor"].get(media_path)
        if background is None:
            return ThumbnailRequest(path, "thumbnail_orig", preview_size=3)
        if background == "blur":
            return ThumbnailRequest(path, "background_blur")

        ray_mode = get_ray_mode(path, background)
        if ray_mode is not None:
            screen_size = screen_pixel_size(self.target_screen)
            if screen_size is not None:
                return ThumbnailRequest(path, "background_ray", screen_size=screen_size.toTuple(), ray_mode=ray_mode)

        return None


    def set_background_image(self, image: QImage | None, request: ThumbnailRequest | None = None) -> None:

        kind = request.kind if request is not None else None
        self.instance_image.set_background_image(image, includes_foreground=kind == "background_ray")
        self.instance_video.set_background_image(image if kind == "background_blur" else None)
        self.applied_background = request


    def _detach_outputs(self) -> None:
        """
        解除輸出時保留播放意圖與進度, 等待期間繼續處理 Qt 事件
        """

        self.instance_video.set_hwnd(0, process_events=True)
        if self.is_exiting:
            return

        self.unregister_power_notification()
        self.instance_image.set_hwnd(0)


    def attach_to_desktop(self) -> None:
        """
        將 Qt 視窗移到 Windows 桌布層
        """

        if self.is_exiting:
            return

        hwnd = int(self.winId())

        set_windows_as_wallpaper(hwnd)

        try:
            # 重新設定圖片與影片輸出的目標 HWND
            self.instance_video.set_hwnd(hwnd)
            self.instance_image.set_hwnd(hwnd)

            self.power_notify = register_power_notification(hwnd)
            if not self.power_notify:
                logger.error("螢幕電源通知註冊失敗")

        except Exception:
            # 綁定到一半失敗時, 避免後續播放使用未完成掛載的視窗
            self._detach_outputs()
            raise


    def enable_fullscreen_detection(self) -> None:
        """
        啟動全螢幕視窗偵測
        """

        if self.is_exiting:
            return

        self.fullscreen_detection_ready = True
        logger.debug("啟動全螢幕視窗偵測 - 就緒")


    def check_auto_pause(self, *, from_timer: bool = False) -> None:
        """
        檢查是否需要自動暫停
        """

        if self.is_exiting or self.is_recreating:
            return

        if self.auto_pause_handler is not None and self.auto_pause_handler(self, from_timer=from_timer):
            return

        if update_auto_pause((self,)):
            logger.info("自動暫停 - %s", self.play_state)


    def get_auto_pause_reason(self) -> AutoPauseReason | None:
        """
        依序檢查 螢幕關閉, 電池供電, 視窗覆蓋螢幕工作區, 回傳第一個符合的自動暫停原因
        """

        if self.auto_pause_if_screen_off and self.screen_off:
            return "screen_off"
        if self.auto_pause_if_on_battery and is_on_battery():
            return "battery"
        if self.auto_pause_if_fullscreen and self.fullscreen_detection_ready and is_any_fullscreen(int(self.winId())):
            return "fullscreen"

        return None


    def unregister_power_notification(self) -> None:
        """
        取消註冊 Windows 螢幕電源通知
        """

        handle = self.power_notify
        self.power_notify = None

        if handle:
            unregister_power_notification(handle)


    def shutdown(self) -> None:
        """
        釋放此桌布的資源
        """

        if self.is_exiting:
            return

        self.is_exiting = True
        self.current_media = None
        self.play_state = "stop"
        self.playback_state = PlaybackState()
        self.auto_pause_handler = None
        self.fullscreen_detection_ready = False

        desktop_events = self.desktop_events
        self.desktop_events = None

        steps = [
            ("停止重掛計時器", "reattach_timer", lambda: self.reattach_timer.stop()),
            ("停止自動暫停計時器", "check_auto_pause_timer", lambda: self.check_auto_pause_timer.stop()),
            ("停止全螢幕偵測等待", "fullscreen_detection_timer", lambda: self.fullscreen_detection_timer.stop()),
            ("解除螢幕訊號", "target_screen", lambda: self.target_screen.geometryChanged.disconnect(self.on_screen_changed)),
            ("解除影片訊號", "instance_video", lambda: self.instance_video.playback_started.disconnect(self.playback_started)),
        ]

        if self.applied_background is not None:
            steps.append(("清除背景圖片", None, lambda: self.set_background_image(None)))
        if desktop_events is not None:
            steps.extend([
                ("解除桌面通知訊號", None, lambda: desktop_events.taskbar_created.disconnect(self.on_taskbar_created)),
                ("關閉桌面通知視窗", None, desktop_events.close),
                ("釋放桌面通知視窗", None, desktop_events.deleteLater),
            ])

        steps.extend([
            ("取消電源通知", None, self.unregister_power_notification),
            ("關閉影片輸出", "instance_video", lambda: self.instance_video.close(process_events=True)),
            ("關閉圖片輸出", "instance_image", lambda: self.instance_image.close()),
            ("解除圖片目標視窗", "instance_image", lambda: self.instance_image.set_hwnd(0)),
            ("釋放圖片物件", "instance_image", lambda: self.instance_image.deleteLater()),
            ("隱藏桌布視窗", None, self.hide),
            ("釋放桌布視窗", None, lambda: self.destroy(True, True)),
        ])

        for description, resource, cleanup in steps:

            # 只清理已建立的資源
            if resource is not None and getattr(self, resource, None) is None:
                continue

            try:
                cleanup()

            except Exception:
                logger.exception("釋放桌布資源失敗 - %s", description)


class BackgroundColorMenuStyle(QProxyStyle):

    def __init__(self, menu: QMenu) -> None:

        super().__init__(menu.style().name())
        self.swatch_size = round(menu.font().pointSizeF() * 16 / 11)
        self.setParent(menu)


    def pixelMetric(self, metric, option=None, widget=None) -> int:

        if metric == self.PixelMetric.PM_SmallIconSize:
            return self.swatch_size

        return super().pixelMetric(metric, option, widget)


class Tray:

    def __init__(self, app: QApplication) -> None:
        """
        建立系統匣選單與背景工作, 連接螢幕增減通知並安排桌布初始化
        """

        self.app = app
        self.app.aboutToQuit.connect(self.shutdown)

        # 螢幕 ID -> Wallpaper
        self.wallpapers: dict[str, Wallpaper] = {}
        # 螢幕 ID -> MediaPreviewMenu
        self.screen_menus: dict[str, MediaPreviewMenu] = {}
        self.screen_labels: dict[str, tuple[int, str]] = {}

        self.is_exiting = False
        self.restart_requested = False
        self.reset_requested = False

        # 系統匣圖示
        self.tray = QSystemTrayIcon()
        self.tray.setIcon(QIcon(str(ICON_PATH)))
        self.tray.setToolTip(tr("app_name"))

        # 匯入媒體的背景執行緒
        self.import_thread: MediaImportThread | None = None
        # 單檔匯入開始時可自動套用的螢幕, 包含同組離線成員
        self.import_targets: set[str] = set()

        # 處理縮圖生成的背景執行緒
        self.thumbnail_thread = ThumbnailThread(MEDIA_DIR, THUMBNAIL_DIR)
        self.thumbnail_thread.image_ready.connect(self.apply_background, Qt.ConnectionType.QueuedConnection)
        self.background_requests: set[ThumbnailRequest] = set()

        # 清除圖片快取的背景執行緒
        self.image_cache_clear_thread = ImageCacheClearThread(THUMBNAIL_DIR)

        # 設定檔
        config = config_store.load()
        # 語言代碼, 字型大小, 縮圖預覽大小, 每頁與最近記錄顯示筆數, 首次顯示預覽的等待時間
        # 離開選項後退出預覽模式的時間, 預覽動畫時間, 硬體解碼, 螢幕群組設定
        self.current_language_code = config["language"]
        self.font_size = config["fontSize"]
        self.preview_size = config["previewSize"]
        self.media_page_size = config["mediaPageSize"]
        self.recent_display_count = config["recentDisplayCount"]
        self.preview_delay_ms = config["previewDelayMs"]
        self.preview_reset_delay_ms = config["previewResetDelayMs"]
        self.preview_animation_duration_ms = config["previewAnimationDurationMs"]
        self.hardware_decoding = config["hardwareDecoding"]
        self.groups = ScreenGroups(config["screenGroups"])
        self.group_controller = ScreenGroupController(
            self.wallpapers, config_store, self.groups,
            sync_tolerance_ms=config["playbackSyncToleranceMs"],
            trim_enabled=config["trimSmallLengthDifferences"],
            trim_threshold_ms=config["lengthTrimThresholdMs"],
        )

        self.menu = menu = QMenu()

        self.playback_actions = self.add_playback_actions(menu)
        self.play_all_from_start_action = menu.addAction(tr("all_play_from_start"))
        self.play_all_from_start_action.triggered.connect(
            lambda: self.group_controller.command("play", from_start=True)
        )
        exit_action = QAction(tr("exit"), menu)

        menu.aboutToShow.connect(self.refresh_playback_actions)
        menu.aboutToShow.connect(self.refresh_screen_titles)
        menu.aboutToShow.connect(
            # 選單顯示後取得焦點(避免首次開啟時點外部無法關閉)
            lambda: menu.activateWindow() if menu.isVisible() else None,
            Qt.ConnectionType.QueuedConnection
        )

        self.media_menu = self.create_media_menu(tr("select_video"), menu)
        self.media_menu.aboutToShow.connect(self.refresh_media_menu)

        self.add_media_action = QAction(tr("add_media"), menu)
        self.add_media_action.triggered.connect(self.add_media)

        self.cancel_import_action = QAction(tr("cancel_media_import"), menu)
        self.cancel_import_action.triggered.connect(self.cancel_import)
        self.cancel_import_action.setVisible(False)

        open_media_action = QAction(tr("open_video_folder"), menu)
        open_media_action.triggered.connect(self.open_media_folder)

        startup_action = QAction(tr("startup"), menu)
        startup_action.setCheckable(True)

        exit_action.triggered.connect(self.exit)

        startup_action.triggered.connect(self.toggle_startup)

        # 主選單
        # ################
        menu.addSeparator()

        menu.addMenu(self.media_menu)
        menu.addAction(self.add_media_action)
        menu.addAction(self.cancel_import_action)
        menu.addAction(open_media_action)

        menu.addSeparator()

        self.options_menu = menu.addMenu(tr("options"))

        menu.addSeparator()

        self.advanced_menu = menu.addMenu(tr("advanced"))

        menu.addSeparator()

        menu.addAction(exit_action)
        # ################

        # "選項"選單
        # ################
        font_size_menu = self.options_menu.addMenu(tr("font_size"))
        font_size_group = QActionGroup(font_size_menu)
        self.font_size_actions: dict[int, QAction] = {}

        for size, text_key in (
            (24, "size_largest"), (19, "size_large"),
            (15, "size_normal"), (11, "size_small"), (9, "size_smallest"),
        ):
            action = QAction(tr(text_key), font_size_menu)
            action.setCheckable(True)
            action.setChecked(size == self.font_size)
            font_size_group.addAction(action)

            action.triggered.connect(lambda checked, value=size: self.set_font_size(value))

            font_size_menu.addAction(action)
            self.font_size_actions[size] = action

        preview_size_menu = self.options_menu.addMenu(tr("preview_size"))
        preview_size_group = QActionGroup(preview_size_menu)
        self.preview_size_actions: dict[int, QAction] = {}

        for size, text_key in (
            (5, "size_largest"), (4, "size_large"),
            (3, "size_normal"), (2, "size_small"), (1, "size_smallest"),
            (0, "preview_disabled"),
        ):
            action = QAction(tr(text_key), preview_size_menu)
            action.setCheckable(True)
            action.setChecked(size == self.preview_size)
            preview_size_group.addAction(action)

            action.triggered.connect(lambda checked, value=size: self.set_preview_size(value))

            preview_size_menu.addAction(action)
            self.preview_size_actions[size] = action

        media_page_size_menu = self.options_menu.addMenu(tr("media_page_size"))
        media_page_size_menu.aboutToShow.connect(self.update_media_page_size)
        media_page_size_group = QActionGroup(media_page_size_menu)
        self.media_page_size_actions: dict[int, QAction] = {}

        for size in (150, 110, 75, 50, 30, 15):
            action = media_page_size_menu.addAction(str(size))
            action.setCheckable(True)
            action.setChecked(size == self.media_page_size)
            media_page_size_group.addAction(action)
            action.triggered.connect(lambda checked, value=size: self.update_media_page_size(value))
            self.media_page_size_actions[size] = action

        recent_display_menu = self.options_menu.addMenu(tr("recent_display_count"))
        recent_display_menu.aboutToShow.connect(self.update_recent_display_count)
        recent_display_group = QActionGroup(recent_display_menu)
        self.recent_display_actions: dict[int, QAction] = {}

        for count in (15, 12, 9, 6, 3, 0):
            action = QAction(str(count) if count else tr("recent_display_hidden"), recent_display_menu)
            action.setCheckable(True)
            action.setChecked(count == self.recent_display_count)
            recent_display_group.addAction(action)

            action.triggered.connect(lambda checked, value=count: self.update_recent_display_count(value))

            recent_display_menu.addAction(action)
            self.recent_display_actions[count] = action

        self.options_menu.addSeparator()

        auto_pause_menu = self.options_menu.addMenu(tr("auto_pause"))
        for text_key, config_key, attribute in (
            ("auto_pause_fullscreen", "autoPauseIfFullscreen", "auto_pause_if_fullscreen"),
            ("auto_pause_screen_off", "autoPauseIfScreenOff", "auto_pause_if_screen_off"),
            ("auto_pause_battery", "autoPauseIfOnBattery", "auto_pause_if_on_battery"),
        ):
            action = QAction(tr(text_key), auto_pause_menu)
            action.setCheckable(True)
            action.setChecked(config[config_key])

            # triggered 前已切換勾選, 保存失敗時還原
            action.triggered.connect(
                lambda checked, key=config_key, attr=attribute, item=action: item.setChecked(
                    checked if self.set_playback_option(key, checked, attr) else not checked
                )
            )

            auto_pause_menu.addAction(action)

        self.options_menu.addSeparator()

        self.trim_action = self.options_menu.addAction(tr("trim_small_length_differences"))
        self.trim_action.setCheckable(True)
        self.trim_action.setChecked(config["trimSmallLengthDifferences"])
        self.trim_action.triggered.connect(
            lambda checked: self.trim_action.setChecked(
                checked if self.set_playback_option("trimSmallLengthDifferences", checked) else not checked
            )
        )

        self.options_menu.addSeparator()

        self.options_language_menu = self.options_menu.addMenu(tr("language"))
        self.options_language_menu.aboutToShow.connect(self.refresh_language_menu)

        self.options_menu.addSeparator()

        self.options_menu.addAction(startup_action)
        self.options_menu.aboutToShow.connect(lambda: startup_action.setChecked(task_exists()))

        self.restore_playback_action = self.options_menu.addAction(tr("restore_playback_state"))
        self.restore_playback_action.setCheckable(True)
        self.restore_playback_action.setChecked(config["restorePlaybackState"])
        self.restore_playback_action.triggered.connect(
            lambda checked: self.restore_playback_action.setChecked(
                checked if self.set_playback_option("restorePlaybackState", checked) else not checked
            )
        )
        # ################

        # "進階"選單
        # ################
        open_config_action = QAction(tr("open_config_file"), self.advanced_menu)
        open_config_action.triggered.connect(self.open_config_file)
        self.advanced_menu.addAction(open_config_action)

        open_log_action = QAction(tr("open_log_folder"), self.advanced_menu)
        open_log_action.triggered.connect(self.open_log_folder)
        self.advanced_menu.addAction(open_log_action)

        self.clear_image_cache_action = QAction(tr("clear_image_cache"), self.advanced_menu)
        self.clear_image_cache_action.setEnabled(False)
        self.clear_image_cache_action.triggered.connect(self.clear_image_cache)
        self.advanced_menu.addAction(self.clear_image_cache_action)
        self.advanced_menu.aboutToShow.connect(self.refresh_clear_image_cache_action)

        hardware_decoding_menu = self.advanced_menu.addMenu(tr("hardware_decoding"))
        hardware_decoding_group = QActionGroup(hardware_decoding_menu)
        self.hardware_decoding_actions: dict[str, QAction] = {}

        for mode, text_key in (
            ("any", "hardware_decoding_auto"), ("d3d11va", "hardware_decoding_d3d11"),
            ("dxva2", "hardware_decoding_dxva2"), ("none", "hardware_decoding_disabled"),
        ):
            action = QAction(tr(text_key), hardware_decoding_menu)
            action.setCheckable(True)
            action.setChecked(mode == self.hardware_decoding)
            hardware_decoding_group.addAction(action)
            action.triggered.connect(lambda checked, value=mode: self.set_hardware_decoding(value))
            hardware_decoding_menu.addAction(action)
            self.hardware_decoding_actions[mode] = action

        reset_menu = self.advanced_menu.addMenu(tr("reset_defaults"))
        reset_action = QAction(tr("confirm_reset_defaults"), reset_menu)
        reset_action.triggered.connect(self.reset_defaults)
        reset_menu.addAction(reset_action)

        version = read_version()
        if version:
            self.advanced_menu.addSeparator()
            version_action = self.advanced_menu.addAction(f"v{version}")
            version_action.setEnabled(False)
        # ################

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: menu.popup(QCursor.pos())
            if reason == QSystemTrayIcon.ActivationReason.Trigger
            else None
        )

        self.playback_sync_timer = QTimer(menu)
        self.playback_sync_timer.timeout.connect(self.group_controller.synchronize)
        self.playback_sync_timer.start(config["playbackSyncIntervalMs"])

        self.app.screenAdded.connect(self.add_screen)
        self.app.screenRemoved.connect(self.remove_screen)

        startup_ms = big_ben()
        for screen in self.app.screens():
            self.add_screen(screen, startup_ms=startup_ms)

        self.group_controller.synchronize()
        self.request_backgrounds()
        self.rebuild_screen_menus()
        self.tray.show()


    def add_screen(self, screen: QScreen, *, startup_ms: int | None = None) -> None:
        """
        為新螢幕建立桌布
        """

        if self.is_exiting or any(w.target_screen is screen for w in self.wallpapers.values()):
            return

        try:
            config = config_store.load(for_update=True)
            wallpaper = Wallpaper(config, target_screen=screen)

        except Exception:
            logger.exception("建立螢幕桌布失敗 - %s", screen.name())
            return

        if self.is_exiting or screen not in self.app.screens() or wallpaper.screen_id in self.wallpapers:
            wallpaper.shutdown()
            wallpaper.deleteLater()
            return

        attached = wallpaper.try_attach()

        # 等待重掛時仍加入群組, 由顯示模組保留最新的播放要求
        self.wallpapers[wallpaper.screen_id] = wallpaper
        wallpaper.auto_pause_handler = self.group_controller.check_auto_pause
        wallpaper.reattach_finished.connect(self.request_backgrounds, Qt.ConnectionType.QueuedConnection)
        screen.logicalDotsPerInchChanged.connect(self.request_backgrounds, Qt.ConnectionType.QueuedConnection)

        for signal in (wallpaper.playback_started, wallpaper.reattach_finished):
            signal.connect(lambda: self.group_controller.on_ready(wallpaper), Qt.ConnectionType.QueuedConnection)
        wallpaper.instance_video.playback_info_changed.connect(
            self.group_controller.refresh_loops, Qt.ConnectionType.QueuedConnection
        )
        self.group_controller.add_screen(wallpaper, config, lambda: next(iter(get_media()), None), startup_ms=startup_ms)
        wallpaper.media_changed.connect(self.refresh_tooltip, Qt.ConnectionType.QueuedConnection)
        wallpaper.media_changed.connect(self.request_backgrounds, Qt.ConnectionType.QueuedConnection)

        if attached:
            wallpaper.show()

        if startup_ms is None:
            config_store.media.save()
            self.request_backgrounds()
            self.rebuild_screen_menus()


    def remove_screen(self, screen: QScreen) -> None:
        """
        移除已拔除螢幕的桌布並釋放資源
        """

        if self.is_exiting:
            return

        for screen_id, wallpaper in tuple(self.wallpapers.items()):
            if wallpaper.target_screen is not screen:
                continue

            del self.wallpapers[screen_id]
            self.group_controller.remove_screen(screen_id)
            self.rebuild_screen_menus()

            try:
                wallpaper.shutdown()

            except Exception:
                logger.exception("釋放已拔除螢幕的桌布失敗 - %s", screen_id)

            finally:
                # 重掛仍持有桌布與子計時器, 等流程離開後才刪除 Qt 物件
                if wallpaper.is_recreating:
                    wallpaper.reattach_finished.connect(
                        wallpaper.deleteLater,
                        Qt.ConnectionType(
                            Qt.ConnectionType.QueuedConnection.value | Qt.ConnectionType.SingleShotConnection.value
                        )
                    )
                else:
                    wallpaper.deleteLater()

            # 匯入結果可能正在等待已拔除桌布的重掛訊號
            if self.import_thread is not None and not self.import_thread.isRunning():
                self.finish_import(self.import_thread)
            break


    def create_media_menu(self, title: str, parent: QMenu) -> MediaPreviewMenu:

        menu = MediaPreviewMenu(title, parent)
        menu.setMouseTracking(True)
        menu.setToolTipsVisible(True)

        menu.controller = MediaPreviewController(
            menu,
            media_dir=MEDIA_DIR,
            thumbnail_dir=THUMBNAIL_DIR,
            loading_image_path=LOADING_IMAGE_PATH,
            preview_size=self.preview_size,
            preview_delay_ms=self.preview_delay_ms,
            preview_reset_delay_ms=self.preview_reset_delay_ms,
            preview_animation_duration_ms=self.preview_animation_duration_ms,
            thumbnail_thread=self.thumbnail_thread,
        )
        return menu


    def rebuild_screen_menus(self) -> None:
        """
        建立單螢幕選單與各螢幕子選單
        """

        self.media_menu.controller.reset_preview()
        self.menu.removeAction(self.media_menu.menuAction())

        for menu in self.screen_menus.values():
            self.menu.removeAction(menu.menuAction())
            menu.close()
            menu.controller.reset_preview()
            menu.deleteLater()

        self.screen_menus.clear()
        self.screen_labels.clear()
        self.play_all_from_start_action.setVisible(len(self.wallpapers) > 1)

        if len(self.wallpapers) == 1:
            self.menu.insertMenu(self.add_media_action, self.media_menu)

        elif len(self.wallpapers) > 1:

            for screen_id in self.wallpapers:

                menu = self.create_media_menu("", self.menu)

                menu.aboutToShow.connect(
                    lambda s=screen_id, m=menu: self.refresh_screen_menu(s, m)
                )

                self.screen_menus[screen_id] = menu
                self.menu.insertMenu(self.add_media_action, menu)

            self.refresh_screen_titles()

        self.refresh_playback_actions()
        self.refresh_tooltip()


    def refresh_screen_titles(self) -> None:
        """
        更新螢幕選單標題, 取不到方位時只顯示原本的螢幕編號
        """

        if not self.screen_menus:
            return

        positions = get_monitor_positions(self.screen_menus)

        for number, (screen_id, menu) in enumerate(self.screen_menus.items(), start=1):

            label = ""

            position = positions.get(screen_id)
            if position is not None:

                direction, rank = position
                label = tr(f"monitor_{direction}")
                if rank is not None:
                    label = tr("monitor_position_numbered").format(position=label, number=rank)

            self.screen_labels[screen_id] = number, label
            menu.setTitle(self.screen_title((screen_id,)))


    def screen_title(self, group: tuple[str, ...], *, positions: bool = True) -> str:
        """
        依相同順序列出編號和方位, 位置不完整時只列編號
        """

        numbers, labels = zip(*(self.screen_labels[member] for member in group))
        title = tr("monitor") + " " + " ".join(map(str, numbers))
        if positions and all(labels):
            title += f" ({', '.join(labels)})"
        return title


    def refresh_tooltip(self) -> None:
        """
        所有螢幕使用同一媒體時, 在系統匣提示顯示桌布名稱
        """

        if self.is_exiting:
            return

        text = tr("app_name")
        media_paths = {wallpaper.current_media for wallpaper in self.wallpapers.values()}

        if len(media_paths) == 1:
            path = next(iter(media_paths))

            if path is not None:
                text = f"{text} - {shorten_media_name(path.stem)}"

        self.tray.setToolTip(text)


    def refresh_playback_actions(
        self,
        actions: Sequence[tuple[QAction, str]] | None = None,
        screen_id: str | None = None
    ) -> None:
        """
        依螢幕與播放狀態更新播放選單項目的文字, 勾選與可用狀態
        """

        wallpapers = self.get_wallpapers(screen_id)
        multiple = screen_id is None and len(wallpapers) > 1
        playback = wallpapers[0].playback_state if len(wallpapers) == 1 else None

        enabled = {
            "play": any(w.current_media is not None for w in wallpapers),
            "pause": any(
                w.current_media is not None and w.current_media.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS and
                w.playback_state.requested_state != "stop"
                for w in wallpapers
            ),
            "stop": bool(wallpapers),
        }

        if actions is None:
            actions = self.playback_actions
            self.play_all_from_start_action.setEnabled(enabled["play"])

        for action, state in actions:
            text_key = f"all_{state}" if multiple else state
            if state == "play" and playback and playback.auto_pause_reasons:
                text_key = "play_auto_paused"

            action.setText(tr(text_key))
            action.setCheckable(not multiple)
            action.setChecked(bool(playback and playback.requested_state == state))
            action.setEnabled(enabled[state])


    def get_wallpapers(self, screen_id: str | None = None) -> tuple[Wallpaper, ...]:
        """
        取得指定螢幕的 Wallpaper, 未指定時回傳所有螢幕
        """

        if self.is_exiting:
            return ()

        if screen_id is None:
            return tuple(self.wallpapers.values())

        wallpaper = self.wallpapers.get(screen_id)
        return (wallpaper,) if wallpaper is not None else ()


    def play(self, screen_id: str | None = None) -> None:

        self.group_controller.command("play", screen_id)


    def pause(self, screen_id: str | None = None) -> None:

        self.group_controller.command("pause", screen_id)


    def stop(self, screen_id: str | None = None) -> None:
        """
        取消本次匯入對指定群組的自動套用, 包含正在等待重掛的結果
        """

        if screen_id is None:
            self.import_targets.clear()
        else:
            self.import_targets.difference_update(self.groups.members(screen_id))

        self.group_controller.command("stop", screen_id)


    def refresh_language_menu(self) -> None:
        """
        建立語言選單
        """

        self.options_language_menu.clear()

        for language_display, language_code in SUPPORTED_LANGUAGES.items():

            action = QAction(language_display, self.options_language_menu)
            action.triggered.connect(
                lambda checked=False, c=language_code: self.set_language(c)
            )
            action.setCheckable(True)
            action.setChecked(language_code == self.current_language_code)

            self.options_language_menu.addAction(action)


    def refresh_screen_menu(self, screen_id: str, menu: MediaPreviewMenu) -> None:
        """
        建立指定螢幕的操作與媒體選單
        """

        menu.clear()

        self.add_playback_actions(menu, screen_id)
        menu.addSeparator()

        if len(self.wallpapers) > 1:
            self.add_group_menu(menu, screen_id)

        self.populate_media_menu(menu, screen_id, config_store.load())
        menu.balance_columns()


    def add_scaling_menu(self, menu: QMenu, screen_id: str | None, config: dict) -> None:
        """
        建立縮放選單, 完整顯示時依媒體類型加入可用的背景選項
        """

        wallpaper = self.wallpapers.get(screen_id) if screen_id is not None else None
        title = tr("scaling_mode")
        if wallpaper and wallpaper.current_media:
            mode_text = tr(f"scaling_{wallpaper.scaling_mode}")
            title += f" - {mode_text}"

        scaling_menu = menu.addMenu(title)
        scaling_menu.setEnabled(bool(wallpaper and wallpaper.current_media))
        group = QActionGroup(scaling_menu)

        for mode in ("fill", "fit", "stretch"):
            action = scaling_menu.addAction(tr(f"scaling_{mode}"))
            action.setCheckable(True)
            action.setChecked(bool(wallpaper and wallpaper.scaling_mode == mode))
            group.addAction(action)

            action.triggered.connect(
                lambda checked=False, value=mode: self.set_scaling(screen_id, value)
            )

        if wallpaper is None or wallpaper.current_media is None or wallpaper.scaling_mode != "fit":
            return

        color_menu = menu.addMenu(tr("background_color"))
        color_style = BackgroundColorMenuStyle(color_menu)
        color_menu.setStyle(color_style)
        swatch_size = color_style.swatch_size
        color_group = QActionGroup(color_menu)
        is_image = wallpaper.is_image()
        ray_options = {"ray1": "background_ray1", "ray2": "background_ray2"} if is_image else {}

        background_options = {
            None: "background_color_auto",
            "blur": "background_blur",
            **ray_options,
            "#000000": "color_black",
            "#212322": "color_PMS419_moonless_night",
            "#54575a": "color_PMS425_sesame",
            "#8a8d8e": "color_PMS423_metal",
            "#d0d3d5": "color_PMS427_concrete",
            "#e6e1e7": "color_PMS663_cloud",
            "#ffffff": "color_white",
            "#483729": "color_PMS7533_cocoa",
            "#8f292b": "color_PMS7623_brick",
            "#ffb3bb": "color_PMS176_cherry_blossom",
            "#f98e2c": "color_PMS715_orange",
            "#facfa9": "color_PMS2015_wood_plank",
            "#f7e1a5": "color_PMS7401_sand",
            "#f6cf3f": "color_PMS129_sunflower",
            "#eaeb6c": "color_PMS386_lemon",
            "#75d87e": "color_PMS2268_leaf",
            "#7d9c91": "color_PMS5565_sage",
            "#0e7f6f": "color_PMS2244_forest",
            "#8ab8e9": "color_PMS278_sky",
            "#002554": "color_PMS655_deep_sea",
            "#a8a2c3": "color_PMS7445_taro",
            "#6f40a2": "color_PMS2077_grape",
        }

        media_path = wallpaper.current_media.relative_to(MEDIA_DIR).as_posix()
        background = config["backgroundColor"].get(media_path)
        selected_background = background if background in background_options else None
        separator_after = "ray2" if is_image else "blur"

        for background, label in background_options.items():

            action = color_menu.addAction(tr(label))

            if background is not None and background.startswith("#"):

                swatch = QPixmap(swatch_size, swatch_size)
                swatch.fill(QColor("#808080"))
                painter = QPainter(swatch)
                painter.fillRect(1, 1, swatch_size - 2, swatch_size - 2, QColor(background))
                painter.end()

                action.setIcon(QIcon(swatch))

            action.setCheckable(True)
            action.setChecked(background == selected_background)
            color_group.addAction(action)

            action.triggered.connect(
                lambda checked=False, value=background: self.set_background_color(screen_id, value)
            )

            if background == separator_after:
                color_menu.addSeparator()


    def set_scaling(self, screen_id: str | None, mode: str) -> None:
        """
        設定並保存素材的縮放模式
        """

        wallpaper = self.wallpapers.get(screen_id) if screen_id is not None else None
        if self.is_exiting or wallpaper is None or wallpaper.is_exiting or wallpaper.current_media is None:
            return

        path = wallpaper.current_media
        media_path = path.relative_to(MEDIA_DIR).as_posix()
        config = config_store.load()
        modes = config["scalingMode"].setdefault(media_path, {})
        if not modes:
            modes.update(landscape=mode, portrait=mode)
        else:
            modes[wallpaper.get_orientation()] = mode

        if not config_store.save(config):
            return

        for target in self.wallpapers.values():
            if target.current_media == path:
                target.apply_scaling(config)

        for menu in (self.media_menu, *self.screen_menus.values()):
            menu.controller.set_display_config(config)

        self.request_backgrounds()


    def set_background_color(self, screen_id: str | None, color: str | None) -> None:
        """
        保存素材共用的留白設定, None 表示重新自動取色
        """

        wallpaper = self.wallpapers.get(screen_id) if screen_id is not None else None
        if (
            self.is_exiting or wallpaper is None or
            wallpaper.is_exiting or wallpaper.current_media is None
        ):
            return


        path = wallpaper.current_media
        media_path = path.relative_to(MEDIA_DIR).as_posix()
        config = config_store.load()
        colors = config["backgroundColor"]

        if color is None:
            colors.pop(media_path, None)

        else:
            colors[media_path] = color


        if not config_store.save(config):
            return


        for menu in (self.media_menu, *self.screen_menus.values()):
            menu.controller.set_display_config(config)


        for target in self.wallpapers.values():
            if target.current_media == path and (color is not None or target.applied_background is not None):
                target.apply_scaling(config)

        self.request_backgrounds()


    def request_backgrounds(self) -> None:
        """
        依完整顯示桌布的設定請求自動取色縮圖或背景圖片
        """

        if self.is_exiting:
            return

        config = config_store.load()
        requests = []
        for wallpaper in self.wallpapers.values():
            request = wallpaper.get_background_request(config)
            if request is not None and request != wallpaper.applied_background:
                requests.append(request)

        self.background_requests = set(requests)
        self.thumbnail_thread.request(*requests)


    def apply_background(self, request: ThumbnailRequest, image: QImage) -> None:
        """
        只將成品套用至仍需要該請求的桌布
        """

        if self.is_exiting or request not in self.background_requests or image.isNull():
            return

        self.background_requests.discard(request)
        config = config_store.load()
        # 媒體變更與重掛訊號可能仍在 Qt 佇列中, 套用前依目前螢幕重新取得請求
        targets = [w for w in self.wallpapers.values() if w.get_background_request(config) == request]
        if not targets:
            return

        if request.kind != "thumbnail_orig":
            for wallpaper in targets:
                wallpaper.set_background_image(image, request)
            return

        colors = config["backgroundColor"]
        key = request.path.relative_to(MEDIA_DIR).as_posix()
        color = image.scaled(1, 1, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        colors[key] = color.pixelColor(0, 0).name()
        if not config_store.save(config):
            return

        for wallpaper in self.wallpapers.values():
            if wallpaper.current_media == request.path:
                wallpaper.apply_scaling(config)
        for menu in (self.media_menu, *self.screen_menus.values()):
            menu.controller.set_display_config(config)


    def add_group_menu(self, menu: QMenu, screen_id: str) -> None:
        """
        只列出在線成員, 自己是唯一在線成員時隱藏目前群組與退出按鈕
        """

        group_menu = menu.addMenu(tr("monitor_group"))
        choices = QActionGroup(group_menu)
        grouped = False
        metrics = group_menu.fontMetrics()
        available = self.menu.screen().availableGeometry().width()
        width = max(1, available - 64)

        def add_choice(title: str, members: tuple[str, ...] = ()) -> QAction:

            label = title
            if members and metrics.horizontalAdvance(label) > width:
                label = self.screen_title(members, positions=False) + " …"
                if metrics.horizontalAdvance(label) > width:
                    label = " ".join(str(self.screen_labels[key][0]) for key in members)

            label = metrics.elidedText(label, Qt.TextElideMode.ElideRight, width)
            action = group_menu.addAction(label)
            if label != title:
                action.setToolTip(title)
                group_menu.setToolTipsVisible(True)
            return action

        for group in self.group_controller.online_groups():
            current = screen_id in group
            if current and len(group) == 1:
                continue

            action = add_choice(self.screen_title(group), group)
            choices.addAction(action)
            action.setCheckable(True)
            if current:
                action.setChecked(True)
                grouped = True
            else:
                action.triggered.connect(
                    lambda checked=False, target=group[0]: self.group_controller.join(screen_id, target)
                )

        group_menu.menuAction().setCheckable(True)
        group_menu.menuAction().setChecked(grouped)
        if grouped:
            group_menu.addSeparator()
            leave = add_choice(tr("leave_monitor_group"))
            leave.triggered.connect(lambda: self.group_controller.leave(screen_id))


    def add_playback_actions(self, menu: QMenu, screen_id: str | None = None) -> tuple[tuple[QAction, str], ...]:
        """
        新增播放控制項目並回傳動作與狀態的對應
        """

        actions = []
        for state, command in (
            ("play", self.play),
            ("pause", self.pause),
            ("stop", self.stop),
        ):
            action = QAction(menu)
            action.triggered.connect(
                lambda checked=False, s=screen_id, callback=command: callback(s)
            )
            menu.addAction(action)
            actions.append((action, state))

        self.refresh_playback_actions(actions, screen_id)

        return tuple(actions)


    def refresh_media_menu(self, config: dict | None = None) -> None:
        """
        重新建立媒體選單
        """

        if config is None:
            try:
                config = config_store.load()
            except OSError:
                return

        self.media_menu.clear()

        screen_id = next(iter(self.wallpapers)) if len(self.wallpapers) == 1 else None

        self.populate_media_menu(self.media_menu, screen_id, config)
        self.media_menu.balance_columns()


    def populate_media_menu(self, menu: MediaPreviewMenu, screen_id: str | None, config: dict) -> None:
        """
        新增縮放設定, 最近紀錄與媒體清單項目
        """

        self.add_scaling_menu(menu, screen_id, config)
        menu.addSeparator()
        wallpaper = self.wallpapers.get(screen_id) if screen_id is not None else None
        menu.controller.target_screen = wallpaper.target_screen if wallpaper is not None else None

        menu.controller.set_display_config(config)
        recent = [MEDIA_DIR / path for path in config["recentVideo"][:config["recentDisplayCount"]]]

        # 每欄最多占半個螢幕, 預留勾選欄與選單邊距
        parent = menu.parentWidget()
        screen = parent.screen() if isinstance(parent, QMenu) and parent.isVisible() else menu.screen()
        available_width = screen.availableGeometry().width()
        metrics = menu.fontMetrics()
        name_width = max(1, available_width // 2 - 64)

        def media_label(path: Path) -> str:

            name = shorten_media_name(path.name)
            return metrics.elidedText(name, Qt.TextElideMode.ElideMiddle, name_width)

        def update_action(action: QAction, path: Path | None) -> None:

            # 末頁不足一頁時保留空白列, 清除上一頁的路徑與勾選
            action.setText(media_label(path).replace("&", "&&") if path else " ")
            action.setToolTip(path.name if path else "")
            action.setData(str(path) if path else None)
            action.setChecked(bool(wallpaper and path and path == wallpaper.current_media))
            action.setEnabled(wallpaper is not None and path is not None and path.is_file())

        for media_path in recent:
            update_action(self.add_media_menu_action(menu, screen_id), media_path)

        if recent:
            clear_action = QAction(tr("clear_recent_videos"), menu)
            clear_action.triggered.connect(self.clear_recent_media)
            menu.addAction(clear_action)
            menu.addSeparator()

        media_files = get_media()

        if not media_files:
            action = QAction(tr("no_video"), menu)
            action.setEnabled(False)
            menu.addAction(action)

            return

        page_size = min(config["mediaPageSize"], len(media_files))
        rows = [self.add_media_menu_action(menu, screen_id) for _ in range(page_size)]

        # 先用最寬的檔名量出含勾選欄與邊距的項目寬度
        widest = max(map(media_label, media_files), key=metrics.horizontalAdvance)
        rows[0].setText(widest.replace("&", "&&"))
        if len(media_files) > page_size or (page_size > 1 and menu.sizeHint().width() > available_width):
            menu.add_page_controls(rows, available_width, tr("previous_page"), tr("next_page"))
            page_size = len(rows)

        # 鍵盤定位只使用當頁的桌布列, 不包含上方的最近紀錄
        menu.media_rows = tuple(rows)

        def show_page(page: int) -> None:

            for index, action in enumerate(rows, page * page_size):
                path = media_files[index] if index < len(media_files) else None
                update_action(action, path)

        if len(media_files) == page_size:
            show_page(0)
            return

        page = 0
        candidates = recent
        if wallpaper and wallpaper.current_media:
            candidates = [wallpaper.current_media, *recent]

        for path in candidates:
            try:
                page = media_files.index(path) // page_size
                break
            except ValueError:
                continue

        page_count = (len(media_files) + page_size - 1) // page_size
        menu.set_pages(page, page_count, show_page)


    def clear_recent_media(self) -> None:
        """
        清除最近播放的媒體清單
        """

        config_store.media.clear_recent()
        config_store.media.save()

        logger.info("清除最近播放清單")


    def add_media_menu_action(self, menu: MediaPreviewMenu, screen_id: str | None) -> QAction:
        """
        翻頁時重用同一列, 點選時才讀取該列的路徑
        """

        action = QAction(menu)
        action.setCheckable(True)
        action.triggered.connect(lambda: self.play_from_menu(Path(action.data()), screen_id))
        menu.addAction(action)
        return action


    def set_language(self, language_code: str) -> None:

        if self.is_exiting or language_code == self.current_language_code:
            return

        config = config_store.load()
        config["language"] = language_code

        if not config_store.save(config):
            return

        self.current_language_code = language_code

        logger.info("設定語言 - %s", language_code)
        self.restart()


    def play_from_menu(self, path: Path, screen_id: str | None) -> None:

        if screen_id is None and len(self.wallpapers) == 1:
            screen_id = next(iter(self.wallpapers))

        if self.is_exiting or screen_id is None:
            return

        self.select_media(path, (screen_id,))


    def select_media(self, path: Path, screen_ids: tuple[str, ...], *, imported: bool = False) -> dict | None:
        """
        套用指定群組的桌布, 一次操作只更新一次最近紀錄
        """

        if self.is_exiting or (not imported and not any(key in self.wallpapers for key in screen_ids)):
            return None

        try:
            media_path = config_store.relative_media_path(path)
            if imported:
                config_store.media.use_recent(media_path)
            config = config_store.load(for_update=True)
        except (OSError, ValueError):
            self.report_media_error(path)
            return None

        if self.group_controller.select_media(media_path, screen_ids, config, self.report_media_error):
            if not imported:
                # 手動切換桌布時沒有動 import_targets, 所以匯入完成後仍會被自動套用覆蓋, 刻意的, 不是錯誤
                # (仔細想想這樣比較好)
                config_store.media.use_recent(media_path)
            logger.info("選擇桌布 - 播放")

        return config_store.media.save(config)


    def report_media_error(self, path: Path) -> None:

        logger.exception("載入桌布時發生錯誤 - %s", path)
        self.tray.showMessage(
            tr("app_name"),
            tr("media_load_failed"),
            QSystemTrayIcon.MessageIcon.Information,
            3000
        )


    def add_media(self) -> None:
        """
        開啟選檔視窗, 記錄單檔匯入後的套用目標並啟動背景匯入
        """

        if self.is_exiting or self.import_thread is not None:
            return

        self.add_media_action.setEnabled(False)

        patterns = " ".join(
            f"*{ext}"
            for ext in sorted(SUPPORTED_MEDIA_EXTENSIONS)
        )

        filenames, _ = QFileDialog.getOpenFileNames(
            None,
            tr("add_media"),
            "",
            f'{tr("media_files")} ({patterns})'
        )

        if self.is_exiting:
            return

        if not filenames:
            self.add_media_action.setEnabled(True)
            return

        self.add_media_action.setText(tr("checking_media"))

        self.cancel_import_action.setEnabled(True)
        self.cancel_import_action.setVisible(True)

        self.import_targets.clear()
        if len(filenames) == 1:
            groups = self.group_controller.online_groups()
            if len(groups) == 1 or (groups and not get_media()):
                for group in groups:
                    self.import_targets.update(self.groups.members(group[0]))

        self.import_thread = MediaImportThread([Path(filename) for filename in filenames])
        self.import_thread.progress.connect(self.update_import_progress, Qt.ConnectionType.QueuedConnection)
        self.import_thread.finished.connect(lambda w=self.import_thread: self.finish_import(w))
        self.import_thread.start()


    def update_import_progress(self, worker: MediaImportThread, percent: int, index: int, comparing: bool) -> None:

        if self.import_thread is worker and not worker.isInterruptionRequested():
            key = "comparing_media" if comparing else "importing_media"
            self.add_media_action.setText(tr(key).format(index=index, total=len(worker.sources), percent=percent))


    def cancel_import(self) -> None:

        if self.import_thread is not None and self.import_thread.isRunning():
            self.import_thread.requestInterruption()
            self.cancel_import_action.setEnabled(False)


    def finish_import(self, worker: MediaImportThread) -> None:
        """
        更新匯入選單並回報錯誤, 單檔需自動套用時等待目標螢幕完成重掛
        """

        if self.import_thread is not worker:
            return

        # 等待重掛期間也可能重新分組, 避免透過組員套用到已停止或無關的群組
        screen_ids = tuple(
            screen_id
            for group in self.group_controller.online_groups()
            if self.import_targets.issuperset(self.groups.members(group[0]))
            for screen_id in group
        )

        # 巢狀事件迴圈仍會收到匯入完成訊號, 等當次重掛離開後才切換媒體
        if (
            screen_ids and not self.is_exiting and
            not worker.cancelled and worker.destination is not None
        ):
            for screen_id in screen_ids:
                wallpaper = self.wallpapers.get(screen_id)

                if wallpaper is not None and wallpaper.is_recreating and not wallpaper.is_exiting:
                    wallpaper.reattach_finished.connect(
                        lambda w=worker: self.finish_import(w),
                        Qt.ConnectionType(
                            Qt.ConnectionType.QueuedConnection.value | Qt.ConnectionType.SingleShotConnection.value
                        )
                    )
                    return

        self.import_thread = None
        self.import_targets.clear()
        worker.deleteLater()

        self.add_media_action.setText(tr("add_media"))
        self.add_media_action.setEnabled(True)
        self.cancel_import_action.setVisible(False)

        if self.is_exiting:
            return

        if worker.destinations:

            if self.preview_size > 0:
                for destination in dict.fromkeys(worker.destinations):
                    self.thumbnail_thread.request(ThumbnailRequest(destination, "thumbnail_orig", self.preview_size))

            config = None
            if not worker.cancelled and worker.destination is not None:
                config = self.select_media(worker.destination, screen_ids, imported=True)

            if self.media_menu.isVisible():
                self.refresh_media_menu(config)

        if worker.error:
            self.tray.showMessage(
                tr("app_name"),
                tr("media_add_failed").format(error=worker.error),
                QSystemTrayIcon.MessageIcon.Information,
                3000
            )

        elif worker.errors:
            message = QMessageBox()
            message.setWindowTitle(tr("app_name"))
            message.setIcon(QMessageBox.Icon.Warning)
            message.setText(tr("media_import_summary").format(
                imported=worker.imported_count, reused=worker.reused_count, failed=len(worker.errors)
            ))
            message.setDetailedText("\n".join(worker.errors))
            message.exec()


    def wait_for_import(self) -> None:
        """
        等待匯入媒體的背景執行緒結束
        """

        if self.import_thread is not None:
            self.import_thread.requestInterruption()
            self.import_thread.wait()


    def open_media_folder(self) -> None:

        os.startfile(str(MEDIA_DIR))


    def open_config_file(self) -> None:

        os.startfile(str(CONFIG_PATH))


    def open_log_folder(self) -> None:

        os.startfile(str(LOG_DIR))


    def refresh_clear_image_cache_action(self) -> None:
        """
        更新清除圖片快取按鈕的可用狀態(有檔案且沒有清除正在進行中)
        """

        worker = self.image_cache_clear_thread
        self.clear_image_cache_action.setEnabled(
            not self.is_exiting and not worker.isRunning() and
            next(worker.iter_png_files(), None) is not None
        )

    def clear_image_cache(self) -> None:
        """
        清除圖片快取
        """

        if self.is_exiting or self.image_cache_clear_thread.isRunning():
            return

        self.clear_image_cache_action.setEnabled(False)
        self.image_cache_clear_thread.start()

    def reset_defaults(self) -> None:
        """
        標記還原要求並執行重啟流程
        """

        if self.is_exiting:
            return

        self.reset_requested = True
        self.restart()


    def set_hardware_decoding(self, mode: str) -> None:
        """
        保存硬體解碼模式後重啟, 讀寫設定失敗時還原選單勾選
        """

        if self.is_exiting or mode == self.hardware_decoding:
            self.hardware_decoding_actions[self.hardware_decoding].setChecked(True)
            return

        try:
            config = config_store.load()
        except OSError:
            self.hardware_decoding_actions[self.hardware_decoding].setChecked(True)
            return

        config["hardwareDecoding"] = mode
        if not config_store.save(config):
            self.hardware_decoding_actions[self.hardware_decoding].setChecked(True)
            return

        self.hardware_decoding = mode
        logger.info("設定硬體解碼 - %s", mode)
        self.restart()


    def set_playback_option(self, config_key: str, checked: bool, attribute: str | None = None) -> bool:
        """
        保存播放選項, 有對應屬性時即時套用到各螢幕
        """

        if self.is_exiting:
            return False

        try:
            config = config_store.load(for_update=True)
        except OSError:
            return False

        config[config_key] = checked
        if not config_store.save(config):
            return False

        if config_key == "trimSmallLengthDifferences":
            self.group_controller.set_length_trimming(checked, config["lengthTrimThresholdMs"])
        elif attribute is not None:
            for wallpaper in self.get_wallpapers():
                setattr(wallpaper, attribute, checked)
            self.group_controller.synchronize()

        return True


    def set_font_size(self, font_size: int) -> None:
        """
        保存文字大小並即時套用到應用程式
        """

        if not self.is_exiting and font_size != self.font_size:
            try:
                config = config_store.load()

            except OSError:
                pass

            else:
                config["fontSize"] = font_size

                if config_store.save(config):
                    self.font_size = font_size
                    font = self.app.font()
                    font.setPointSize(font_size)
                    self.app.setFont(font)

        for size, action in self.font_size_actions.items():
            action.setChecked(size == self.font_size)


    def set_preview_size(self, preview_size: int) -> None:
        """
        保存預覽大小並套用到所有螢幕選單
        """

        if self.is_exiting or preview_size == self.preview_size:
            self.preview_size_actions[self.preview_size].setChecked(True)
            return

        try:
            config = config_store.load()
        except OSError:
            self.preview_size_actions[self.preview_size].setChecked(True)
            return

        config["previewSize"] = preview_size

        if not config_store.save(config):
            self.preview_size_actions[self.preview_size].setChecked(True)
            return

        self.preview_size = preview_size
        for menu in (self.media_menu, *self.screen_menus.values()):
            menu.controller.set_preview_size(preview_size)


    def update_media_page_size(self, size: int | None = None) -> None:
        """
        保存每頁顯示筆數與更新勾選
        """

        if self.is_exiting:
            return

        try:
            config = config_store.load(for_update=size is not None)

        except OSError:
            pass

        else:
            self.media_page_size = config["mediaPageSize"]
            if size is not None and size != self.media_page_size:
                config["mediaPageSize"] = size
                if config_store.save(config):
                    self.media_page_size = size

        for value, action in self.media_page_size_actions.items():
            action.setChecked(value == self.media_page_size)


    def update_recent_display_count(self, count: int | None = None) -> None:
        """
        保存最近記錄顯示筆數
        """

        if self.is_exiting:
            return

        try:
            config = config_store.load(for_update=True)

        except OSError:
            pass

        else:
            self.recent_display_count = config["recentDisplayCount"]
            if count is not None and count != self.recent_display_count:
                config["recentDisplayCount"] = count
                if config_store.save(config):
                    self.recent_display_count = count

        for value, action in self.recent_display_actions.items():
            action.setChecked(value == self.recent_display_count)


    def toggle_startup(self, checked: bool) -> None:

        try:
            if checked:
                create_task(FILE)
            else:
                delete_task()
        except (OSError, subprocess.CalledProcessError):
            logger.exception("切換開機自動啟動失敗 - checked=%s", checked)


    def shutdown(self) -> None:
        """
        停止共用背景工作並逐台釋放桌布, 重複呼叫不重複清理
        """

        if self.is_exiting:
            return

        self.is_exiting = True
        self.image_cache_clear_thread.requestInterruption()
        self.playback_sync_timer.stop()
        self.group_controller.shutdown()
        self.wait_for_import()

        if self.import_thread is not None:
            self.import_thread.deleteLater()
            self.import_thread = None

        try:
            self.thumbnail_thread.stop()

        except Exception:
            logger.exception("退出時停止縮圖工作失敗")

        self.image_cache_clear_thread.wait()

        for menu in self.screen_menus.values():
            menu.controller.reset_preview()

        self.media_menu.controller.reset_preview()
        wallpapers = tuple(self.wallpapers.items())
        self.wallpapers.clear()

        for screen_id, wallpaper in wallpapers:
            try:
                wallpaper.shutdown()

            except Exception:
                logger.exception("退出時釋放桌布失敗 - %s", screen_id)


    def restart(self) -> None:
        """
        標記重啟要求並執行退出流程
        """

        if self.is_exiting:
            return

        self.restart_requested = True
        self.exit()


    def exit(self) -> None:

        self.shutdown()

        self.app.quit()
        logger.info("退出")


def main() -> int:
    """
    檢查是否已有執行中的實例, 等待桌面就緒後啟動系統匣, 退出時處理還原與重啟要求
    """

    global config_store, LANG

    already_running, mutex = is_already_running()

    initialize_paths()

    config_store = ConfigStore(CONFIG_PATH, MEDIA_DIR, ROOT_DIR / "lang")

    if already_running:

        mutex.Close()

        LANG = config_store.load_language()
        show_already_running_toast()

        return 0

    initialize_logging()
    version = read_version()
    logger.info("程式啟動 - %s", f"v{version}" if version else "版本未知")

    for directory in (SINGLE_IMPORT_DIR, THUMBNAIL_DIR, THUMBNAIL_DIR.parent / "backgrounds"):
        cleanup_temp_files(directory)

    if not initialize_vlc():
        return 1

    try:
        first_launch = not CONFIG_PATH.exists()

        # 修復或建立設定檔, 寫入失敗時重試一次
        config = config_store.load(for_update=True)
        for _ in range(2):
            if config_store.save(config):
                break
        else:
            return 1

        LANG = config_store.load_language()

    except OSError:
        return 1

    cleanup_orphaned_thumbnails(MEDIA_DIR, THUMBNAIL_DIR)
    cleanup_orphaned_thumbnails(MEDIA_DIR, THUMBNAIL_DIR.parent / "backgrounds")

    desktop_ready_deadline = time.monotonic() + DESKTOP_READY_TIMEOUT_SECONDS
    while not check_desktop_ready():

        remaining = desktop_ready_deadline - time.monotonic()
        if remaining <= 0:
            logger.error("啟動時等待 Windows 桌面就緒逾時 (%s 秒)", DESKTOP_READY_TIMEOUT_SECONDS)
            mutex.Close()
            return 1

        time.sleep(1)

    if "--task" not in sys.argv:
        run_as_admin()

    # 靜態圖讀取與影片取圖共用 Qt 單張圖片配置的上限
    QImageReader.setAllocationLimit(512)

    # 建立 Qt 應用程式
    app = QApplication(sys.argv)

    # 系統匣程式在關閉選檔視窗後仍需繼續執行
    app.setQuitOnLastWindowClosed(False)

    font = QFont()
    font.setPointSize(config_store.load()["fontSize"])
    app.setFont(font)

    # 建立系統匣
    tray = Tray(app)

    if first_launch:
        tray.tray.showMessage(
            tr("app_name"),
            tr("first_launch_message").format(add_media=tr("add_media")),
            QSystemTrayIcon.MessageIcon.Information,
            5000
        )

    # Qt 主迴圈
    exit_code = app.exec()

    if tray.restart_requested:

        tray.shutdown()

        if tray.reset_requested:

            # 除了語言設定, 其他都清除
            config = {"language": config_store.load()["language"]}
            if not config_store.save(config):
                return 1

            try:
                delete_task()
            except (OSError, subprocess.CalledProcessError):
                # 刪除失敗 或 不存在 都會被當錯誤
                logger.exception("還原預設值 - 無法刪除開機排程")

            logger.info("還原預設值")

        logging.shutdown()

        mutex.Close()

        command = [sys.executable]
        if not getattr(sys, "frozen", False):
            command.append(str(FILE))
        command.extend(sys.argv[1:])

        try:
            subprocess.Popen(
                command,
                cwd=ROOT_DIR,
                env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"},
                creationflags=subprocess.DETACHED_PROCESS
            )

        except OSError:
            logger.exception("重新啟動程式失敗")
            return 1

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
