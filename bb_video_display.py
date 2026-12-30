"""
Qt 影片顯示模組, 接收主程式提供的 HWND 並共用既有 QApplication

在 Qt 主執行緒先建立 QApplication 與目標視窗
使用前設定 VLC DLL 搜尋位置

    import bb_video_display

    display = bb_video_display.Instance()
    display.set_hwnd(int(target_window.winId()))
    display.set_scaling("fit", "#202020")
    display.set_media("video.mp4")
    display.play()

預設為 fill 與黑色背景, 靜音並循環播放
hardware_decoding 接受 any, d3d11va, dxva2, none, 預設 any
process_events=True 允許在等待 VLC 停止時處理 Qt 事件
"""

from collections import deque
from collections.abc import Callable
import ctypes
from ctypes import wintypes
import logging
from pathlib import Path
import threading
import time
from typing import TYPE_CHECKING
import weakref

import win32api
import win32con
import win32gui

from PySide6.QtCore import (
    QByteArray, QAbstractNativeEventFilter, QEventLoop, QObject, QRectF, QSizeF,
    Qt, QThread, Signal, Slot,
)
from PySide6.QtGui import QColor, QImage, QPainter, QPaintEvent, QRasterWindow, QWindow
from PySide6.QtWidgets import QApplication

from display_painting import draw_cover_image

from windows_integration import wake_vlc_video_windows

if TYPE_CHECKING:
    import vlc


__all__ = ["Instance"]


logger = logging.getLogger(__name__)
_VLC_VAR_STRING = 0x0040


class _VlcValue(ctypes.Union):
    """VLC 3 在 64 位元 Windows 使用的變數值 union"""

    _fields_ = [("integer", ctypes.c_int64), ("string", ctypes.c_char_p)]


class _TargetEvents(QAbstractNativeEventFilter):
    """
    將目標視窗的尺寸與銷毀訊息轉交 Qt 事件佇列
    """

    def __init__(self, display: "Instance") -> None:

        super().__init__()
        self._display = weakref.ref(display)


    def nativeEventFilter(
        self, event_type: QByteArray | bytes | bytearray | memoryview, message: int
    ) -> tuple[bool, int]:
        """
        篩選目標視窗的尺寸, 位置與銷毀訊息, 透過 Qt 訊號通知影片輸出
        """

        display = self._display()
        if display is None or event_type != b"windows_generic_MSG":
            return False, 0

        msg = wintypes.MSG.from_address(int(message))

        if display._hwnd and msg.hWnd == display._hwnd:
            if msg.message in (win32con.WM_SIZE, win32con.WM_WINDOWPOSCHANGED, win32con.WM_DESTROY):
                # 離開原生訊息處理後再停止或重排 VLC, 避免在銷毀回呼內等待播放器
                display._target_event.emit(display._hwnd, msg.message == win32con.WM_DESTROY)

        return False, 0


class _StopThread(QThread):
    """
    "停止VLC"執行緒, 重掛時在背景執行以避免干擾 Qt 主執行緒
    """

    def __init__(self, stop: Callable[[], None], parent: QObject) -> None:

        super().__init__(parent)
        self._stop = stop
        self.error: Exception | None = None


    def run(self) -> None:

        try:
            self._stop()
        except Exception as error:
            self.error = error


class _VideoWindow(QRasterWindow):
    """
    繪製背景並提供影片輸出子視窗
    """

    def __init__(self, target_hwnd: int, color: QColor) -> None:

        super().__init__()

        self.target_hwnd = target_hwnd
        self.host_hwnd = 0
        self.video_hwnd = 0
        self.host_window: QWindow | None = None
        self.background_color = QColor(color)
        self.background_image: QImage | None = None

        self.setTitle("Qt video display")
        self.setFlags(
            Qt.WindowType.SubWindow |
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowDoesNotAcceptFocus |
            Qt.WindowType.WindowTransparentForInput
        )


    def show(self) -> None:
        """
        顯示影片視窗, 需要時建立原生容器及影片輸出子視窗
        """

        if not win32gui.IsWindow(self.target_hwnd):
            raise RuntimeError("必須先設定有效的目標視窗")

        try:
            if not self.host_hwnd:
                self.create()
                self.host_hwnd = win32gui.CreateWindowEx(
                    win32con.WS_EX_LAYERED |
                    win32con.WS_EX_TRANSPARENT |
                    win32con.WS_EX_NOACTIVATE |
                    win32con.WS_EX_TOOLWINDOW,
                    "Static",
                    "",
                    win32con.WS_CHILD | win32con.WS_CLIPCHILDREN | win32con.WS_CLIPSIBLINGS,
                    0, 0, 1, 1,
                    self.target_hwnd,
                    None,
                    win32api.GetModuleHandle(None),
                    None
                )
                win32gui.SetLayeredWindowAttributes(self.host_hwnd, 0, 255, win32con.LWA_ALPHA)

                # 以原生容器作為 Qt 視窗的父視窗
                self.host_window = QWindow.fromWinId(self.host_hwnd)

                if self.host_window is None:
                    raise RuntimeError("Qt 無法連接影片容器")

                self.setParent(self.host_window)
                self.setPosition(0, 0)

            super().show()
            hwnd = int(self.winId())
            style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE) & 0xFFFFFFFF
            win32gui.SetWindowLong(
                hwnd,
                win32con.GWL_STYLE,
                (style & ~win32con.WS_POPUP) | win32con.WS_CHILD |
                win32con.WS_CLIPCHILDREN | win32con.WS_CLIPSIBLINGS
            )

            if not self.video_hwnd:
                self.video_hwnd = win32gui.CreateWindowEx(
                    win32con.WS_EX_TRANSPARENT | win32con.WS_EX_NOACTIVATE,
                    "Static",
                    "",
                    win32con.WS_CHILD | win32con.WS_CLIPCHILDREN | win32con.WS_CLIPSIBLINGS,
                    0, 0, 1, 1,
                    hwnd,
                    None,
                    win32api.GetModuleHandle(None),
                    None
                )

            self.sync_geometry()
            win32gui.ShowWindow(self.host_hwnd, win32con.SW_SHOWNOACTIVATE)

        except Exception:
            self.close()
            raise


    def hide(self) -> None:
        """
        隱藏影片視窗與原生容器
        """

        if self.host_hwnd and win32gui.IsWindow(self.host_hwnd):
            win32gui.ShowWindow(self.host_hwnd, win32con.SW_HIDE)

        super().hide()


    def close(self) -> bool:
        """
        關閉影片視窗並釋放原生容器
        """

        self.hide()
        self.setParent(None)
        self.destroy()
        self.host_window = None

        if self.host_hwnd and win32gui.IsWindow(self.host_hwnd):
            win32gui.DestroyWindow(self.host_hwnd)
        self.host_hwnd = self.video_hwnd = 0
        return True


    def paintEvent(self, event: QPaintEvent) -> None:

        painter = QPainter(self)
        bounds = QRectF(0, 0, self.width(), self.height())
        painter.fillRect(bounds, self.background_color)
        if self.background_image is not None:
            draw_cover_image(painter, bounds, self.background_image)


    def sync_geometry(self) -> None:
        """
        依目標視窗的客戶區同步原生容器與 Qt 視窗尺寸
        """

        if not win32gui.IsWindow(self.target_hwnd) or not win32gui.IsWindow(self.host_hwnd):
            return

        left, top, right, bottom = win32gui.GetClientRect(self.target_hwnd)
        width, height = right - left, bottom - top
        win32gui.SetWindowPos(
            self.host_hwnd, 0, 0, 0, width, height,
            win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE
        )
        ratio = self.devicePixelRatio()
        self.resize(round(width / ratio), round(height / ratio))
        self.update()


class Instance(QObject):
    """
    在 Qt 主執行緒使用, 建立物件時不載入 VLC 或建立視窗
    """

    playback_started = Signal()
    playback_info_changed = Signal()
    error = Signal(str)
    _player_event = Signal(int, str)
    _target_event = Signal(object, bool)

    def __init__(self, hardware_decoding: str = "any") -> None:
        """
        初始化播放與輸出狀態, 讓 Qt 透過事件佇列處理播放器與目標視窗的通知
        """

        app = QApplication.instance()
        if app is None:
            raise RuntimeError("必須先建立 QApplication")

        super().__init__(app)

        self._hardware_decoding = hardware_decoding
        self._hwnd = 0
        self._window: _VideoWindow | None = None
        self._target_events: _TargetEvents | None = None

        self._instance: vlc.Instance | None = None
        self._player: vlc.MediaPlayer | None = None
        self._media: vlc.Media | None = None
        self._events: vlc.EventManager | None = None
        self._event_types: list[vlc.EventType] = []

        self._stop_thread: _StopThread | None = None
        self._closing = False
        self._generation = 0
        self._recent_ends: deque[float] = deque(maxlen=3)

        self._state = "stop"
        self._visible = False
        self._pending_time: int | None = None
        self._length_ms = 0
        self._video_size: QSizeF | None = None
        self._video_transposed = False
        self._output_transposed = False
        self._set_output: Callable | None = None

        self._scaling_mode = "fill"
        self._background_color = QColor(Qt.GlobalColor.black)
        self._background_image: QImage | None = None
        self.current_media: Path | None = None

        self._player_event.connect(self._on_player_event, Qt.ConnectionType.QueuedConnection)
        self._target_event.connect(self._on_target_event, Qt.ConnectionType.QueuedConnection)
        app.aboutToQuit.connect(self.close)


    def set_hwnd(self, hwnd: int, *, process_events: bool = False) -> None:
        """
        設定目標 HWND, 0 表示解除掛載
        """

        hwnd = int(hwnd)
        if hwnd and not win32gui.IsWindow(hwnd):
            raise ValueError("無效的目標視窗控制代碼")

        if hwnd == self._hwnd and (self._window is None or win32gui.IsWindow(self._window.video_hwnd)):
            self._layout()
            return

        needs_stop = self._stop_thread is not None
        if not needs_stop and self._player is not None:
            import vlc
            state = self._player.get_state()
            needs_stop = state not in (vlc.State.Stopped, vlc.State.NothingSpecial)  # type: ignore
            # 重掛時保留最後可取得的進度, 已播完則由片頭接續
            if self._pending_time is None and self._state != "stop" and state != vlc.State.Ended:  # type: ignore
                current = self._player.get_time()
                self._pending_time = current if current > 0 else None

        if needs_stop:
            if not self._stop_player(process_events=process_events):
                return
        else:
            self._detach_events()

        if self._player is not None:
            self._player.set_hwnd(0)
        if self._window is not None:
            self._window.close()
            self._window = None
        self._hwnd = hwnd

        if hwnd and self._state != "stop":
            self._start_player()
        elif hwnd and self._visible and self._media is not None:
            self.show()


    def get_hwnd(self) -> int:
        """
        取得目標 HWND
        """

        return self._hwnd


    def set_media(self, path: Path | str) -> None:
        """
        載入影片, 保留播放意圖, 清除舊進度
        """

        source = Path(path).resolve(strict=True)
        if not source.is_file():
            raise ValueError("影片來源必須是檔案")

        self._ensure_player()
        assert self._instance is not None and self._player is not None
        media = self._instance.media_new(str(source))
        if media is None:
            raise RuntimeError("無法建立 VLC 媒體")

        try:
            # 套用硬體解碼(不要在"instance=vlc.Instance()"裡加, 不會生效)
            media.add_option(f":avcodec-hw={self._hardware_decoding}")
            if not self._stop_player():
                media.release()
                return
            self._player.set_media(media)
        except Exception:
            media.release()
            raise

        if self._media is not None:
            self._media.release()
        self._media = media
        self.current_media = source
        self._recent_ends.clear()
        self._pending_time = None
        self._length_ms = 0
        self._video_size = None
        self._video_transposed = False
        self._layout()

        if self._state != "stop" and self._hwnd:
            self._start_player()


    def set_scaling(self, mode: str, background_color: QColor | str) -> None:
        """
        設定縮放模式(fill/fit/stretch)及不透明背景色
        """

        if mode not in ("fill", "fit", "stretch"):
            raise ValueError("無效的縮放模式")

        color = QColor(background_color)
        if not color.isValid() or color.alpha() != 255:
            raise ValueError("背景色必須是有效的不透明顏色")

        self._scaling_mode = mode
        self._background_color = color
        self._layout()


    def set_background_image(self, image: QImage | None) -> None:
        """
        更新 Qt 背景, 保留 VLC 的輸出與播放進度
        """

        self._background_image = image
        if self._window is not None:
            self._window.background_image = image if self._scaling_mode == "fit" else None
            self._window.update()


    def show(self) -> None:
        """
        顯示輸出
        """

        if self._media is None or self._player is None:
            raise RuntimeError("尚未設定影片")

        if not self._hwnd or not win32gui.IsWindow(self._hwnd):
            raise RuntimeError("必須先設定有效的目標視窗")

        if self._window is not None and not win32gui.IsWindow(self._window.video_hwnd):
            raise RuntimeError("影片輸出已失效, 請重新設定目標視窗")

        self._visible = True

        if self._window is None:
            window = _VideoWindow(self._hwnd, self._background_color)
            window.show()
            self._window = window
            self._player.set_hwnd(window.video_hwnd)

            if self._target_events is None:
                self._target_events = _TargetEvents(self)
                app = QApplication.instance()
                assert app is not None
                app.installNativeEventFilter(self._target_events)

        else:
            self._window.show()

        self._layout()


    def hide(self) -> None:
        """
        隱藏輸出
        """

        self._visible = False
        if self._window is not None:
            self._window.hide()


    @Slot()
    def close(self, *, process_events: bool = False) -> None:
        """
        釋放資源, 保留目標 HWND 與顯示選項
        """

        if self._closing:
            return

        self._closing = True
        error: Exception | None = None
        steps: list[Callable[[], object]] = [lambda: self.stop(process_events=process_events)]

        app = QApplication.instance()
        if app is not None and self._target_events is not None:
            events = self._target_events
            steps.append(lambda: app.removeNativeEventFilter(events))

        if self._player is not None:
            player = self._player
            steps.extend((lambda: player.set_hwnd(0), player.release))

        if self._media is not None:
            steps.append(self._media.release)

        if self._instance is not None:
            steps.append(self._instance.release)

        if self._window is not None:
            window = self._window
            steps.append(lambda: window.close())

        try:
            for cleanup in steps:
                try:
                    cleanup()

                except Exception as failure:
                    if error is None:
                        error = failure

                    else:
                        logger.exception("釋放影片資源失敗")

        finally:
            self._target_events = None
            self._player = None
            self._events = None
            self._event_types.clear()
            self._media = None
            self._instance = None
            self._window = None

            self.current_media = None
            self._video_size = None
            self._video_transposed = False
            self._output_transposed = False

            self._closing = False

        if error is not None:
            raise error


    def play(self) -> None:
        """
        顯示輸出並播放
        """

        self._request_playback("play")


    def pause(self) -> None:
        """
        顯示輸出並暫停
        """

        self._request_playback("pause")


    def stop(self, *, process_events: bool = False) -> None:
        """
        隱藏輸出並停止播放, 清除等待中的進度要求
        """

        self._state = "stop"
        self._recent_ends.clear()
        self._pending_time = None
        self._length_ms = 0
        self.hide()
        self._stop_player(process_events=process_events)


    def get_time(self) -> int | None:
        """
        取得播放進度
        """

        if (
            self._player is None or self._state == "stop" or
            self._pending_time is not None or not self._is_ready()
        ):
            return None

        position = self._player.get_time()
        return position if position >= 0 else None


    def get_length(self) -> int:
        """
        重掛同一部影片時沿用已知的原始片長, 停止或換片時清除
        """

        if self._player is not None and self._state != "stop" and self._hwnd and self._stop_thread is None:
            length = self._player.get_length()
            if length > 0:
                self._length_ms = length
        return self._length_ms


    def is_seekable(self) -> bool:

        return self._player is not None and bool(self._player.is_seekable())


    def set_time(self, position: int) -> bool:
        """
        以毫秒設定進度, 尚未就緒時保留要求, 無法定位時回傳 False
        """

        if position < 0 or self._media is None or self._player is None:
            return False

        if self._is_ready() and not self._player.is_seekable():
            return False

        self._pending_time = position
        self._apply_pending()
        return True


    def _ensure_player(self) -> None:
        """
        建立 VLC 資源
        """

        if self._player is not None:
            return

        import vlc

        instance = vlc.Instance("--no-video-title-show", "--input-repeat=65535", "--no-audio", "--no-disable-screensaver")
        if instance is None:
            raise RuntimeError("無法建立 VLC 實例")

        try:
            player = instance.media_player_new()
            if player is None:
                raise RuntimeError("無法建立 VLC 播放器")

        except Exception:
            instance.release()
            raise

        self._instance = instance
        self._player = player
        self._events = player.event_manager()
        player.video_set_key_input(False)
        player.video_set_mouse_input(False)


    def _request_playback(self, state: str) -> None:
        """
        請求播放控制, 若尚未就緒則保留意圖
        """

        if self._media is None:
            raise RuntimeError("尚未設定影片")

        if self._hwnd:
            self.show()
        else:
            self._visible = True

        self._state = state
        if not self._hwnd:
            return

        assert self._player is not None
        if self._is_ready():
            self._player.set_pause(int(state == "pause"))
        elif not self._event_types:
            self._start_player()


    def _start_player(self) -> None:
        """
        綁定這次輸出的回呼, 保留目前可見性並開始載入影片
        """

        import vlc

        visible = self._visible
        self.show()
        if not visible:
            self.hide()

        assert self._player is not None and self._events is not None
        if self._video_transposed or self._output_transposed:
            # VLC 3 綁定 HWND 時會清空 vout, 旋轉影片改用可正確裁切的原生 OpenGL 輸出
            if self._set_output is None:
                set_output = ctypes.CDLL("libvlccore.dll").var_SetChecked
                set_output.argtypes = (ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int, _VlcValue)
                set_output.restype = ctypes.c_int
                self._set_output = set_output
            output = b"glwin32" if self._video_transposed else b""
            if self._set_output(self._player, b"vout", _VLC_VAR_STRING, _VlcValue(string=output)) != 0:
                raise RuntimeError("無法設定影片輸出")
        self._output_transposed = self._video_transposed

        self._detach_events()

        for name in (
            "Playing", "Vout", "SeekableChanged", "LengthChanged", "ESSelected", "EndReached", "EncounteredError"
        ):
            event_type = getattr(vlc.EventType, f"MediaPlayer{name}")
            self._events.event_attach(
                event_type,
                lambda event, generation=self._generation, kind=name: self._player_event.emit(generation, kind)
            )
            self._event_types.append(event_type)

        if self._player.play() == -1:
            self.stop()
            raise RuntimeError("無法開始播放影片")


    def _detach_events(self) -> None:
        """
        解除 VLC 回呼, 讓先前排入 Qt 佇列的通知失效
        """

        self._generation += 1

        if self._events is not None:
            for event_type in self._event_types:
                self._events.event_detach(event_type)

        self._event_types.clear()


    def _stop_player(self, *, process_events: bool = False) -> bool:
        """
        重掛時共用停止工作, 若等待期間被較新的操作取代則回傳 False
        """

        self._detach_events()
        generation = self._generation
        player = self._player

        if player is None:
            return True

        if not process_events and self._stop_thread is None:
            self._stop_sync(player)
            return True

        loop = QEventLoop(self)
        worker = self._stop_thread
        owns_worker = worker is None

        if worker is None:
            worker = _StopThread(lambda: self._stop_sync(player), self)
            self._stop_thread = worker

        worker.finished.connect(loop.quit)
        if owns_worker:
            worker.start()

        if worker.isRunning():
            loop.exec(QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents)
        worker.wait()

        worker.finished.disconnect(loop.quit)
        error = worker.error

        if owns_worker:
            self._stop_thread = None
            worker.deleteLater()

        loop.deleteLater()

        if error is not None:
            raise error

        return generation == self._generation


    def _stop_sync(self, player: "vlc.MediaPlayer") -> None:
        """
        同步停止輸出, 背景喚醒 VLC 視窗並在返回前回收執行緒
        """

        finished = threading.Event()

        def wake() -> None:

            while not finished.wait(0.05):
                try:
                    wake_vlc_video_windows()
                except Exception:
                    logger.exception("喚醒 VLC 原生視窗失敗")

        worker = threading.Thread(target=wake, daemon=True)
        worker.start()

        try:
            player.stop()
        finally:
            finished.set()
            worker.join()


    def _is_ready(self) -> bool:
        """
        VLC 播放器是否已就緒
        """

        if self._player is None:
            return False

        import vlc

        return self._player.get_state() in (vlc.State.Playing, vlc.State.Paused)  # type: ignore


    def _apply_pending(self) -> None:
        """
        播放器就緒後套用待處理的進度與暫停要求, 尚無法定位時保留進度
        """

        if self._player is None or not self._is_ready() or self._state == "stop":
            return

        # 暫停時若在影像輸出建立前定位, VLC 可能只更新進度而仍顯示首幀
        if (
            self._pending_time is not None and self._player.is_seekable() and
            (self._state != "pause" or self._player.has_vout())
        ):
            self._player.set_time(self._pending_time)
            self._pending_time = None

        if self._state == "pause":
            self._player.set_pause(1)


    def _read_video_size(self) -> None:
        """
        讀取目前影像軌的顯示比例, 包含像素比例與旋轉方向
        """

        if self._player is None or self._media is None:
            return

        import vlc

        selected = self._player.video_get_track()
        tracks = ctypes.POINTER(vlc.MediaTrack)()
        count = vlc.libvlc_media_tracks_get(self._media, ctypes.byref(tracks))
        track_array = ctypes.cast(tracks, ctypes.POINTER(ctypes.POINTER(vlc.MediaTrack)))

        try:
            for index in range(count):
                track = track_array[index].contents
                if track.id != selected or track.type != vlc.TrackType.video or not track.audio:  # type: ignore
                    continue

                # python-vlc 將 union 展開成獨立欄位, video 資料實際位於第一個指標槽位
                video = ctypes.cast(track.audio, ctypes.POINTER(vlc.VideoTrack)).contents
                width, height = video.width, video.height
                if not width or not height:
                    continue

                if video.sar_num and video.sar_den:
                    width *= video.sar_num
                    height *= video.sar_den
                self._video_transposed = video.orientation in (
                    vlc.VideoOrient.left_top, vlc.VideoOrient.left_bottom,  # type: ignore
                    vlc.VideoOrient.right_top, vlc.VideoOrient.right_bottom  # type: ignore
                )
                if self._video_transposed:
                    width, height = height, width
                self._video_size = QSizeF(width, height)
                break

        finally:
            vlc.libvlc_media_tracks_release(track_array, count)


    def _layout(self) -> None:
        """
        依縮放模式調整影片子視窗, 外圍由 Qt 背景覆蓋
        """

        window = self._window
        if window is None or self._player is None or not win32gui.IsWindow(window.video_hwnd):
            return

        window.sync_geometry()
        window.background_color = QColor(self._background_color)
        window.background_image = self._background_image if self._scaling_mode == "fit" else None
        window.update()

        _, _, width, height = win32gui.GetClientRect(int(window.winId()))
        if width <= 0 or height <= 0:
            return

        video_width, video_height = width, height
        # 旋轉影片避開 VLC 的原生裁切, 由父視窗裁切放大的輸出
        clip_video = self._scaling_mode == "fill" and self._video_transposed
        if self._video_size is not None and (self._scaling_mode == "fit" or clip_video):
            aspect = Qt.AspectRatioMode.KeepAspectRatioByExpanding if clip_video else Qt.AspectRatioMode.KeepAspectRatio
            size = self._video_size.scaled(QSizeF(width, height), aspect)
            video_width, video_height = max(1, round(size.width())), max(1, round(size.height()))

        win32gui.SetWindowPos(
            window.video_hwnd, 0, (width - video_width) // 2, (height - video_height) // 2,
            video_width, video_height, win32con.SWP_NOZORDER | win32con.SWP_NOACTIVATE
        )

        self._player.video_set_scale(0)
        # VLC 的拉伸比例使用旋轉前的影像方向
        ratio = f"{height}:{width}" if self._video_transposed else f"{width}:{height}"
        # VLC 3 可能略過待處理裁切的空值重設, 改用明確比例還原
        crop = None if self._video_transposed else ratio
        if crop is not None and self._scaling_mode == "fit":
            video_size = self._video_size
            crop = f"{round(video_size.width())}:{round(video_size.height())}" if video_size is not None else None
        self._player.video_set_crop_geometry(crop)
        self._player.video_set_aspect_ratio(ratio if self._scaling_mode == "stretch" else None)

        show_video = self._video_size is not None and self._state != "stop" and self._player.has_vout() > 0
        win32gui.ShowWindow(window.video_hwnd, win32con.SW_SHOWNOACTIVATE if show_video else win32con.SW_HIDE)


    def _playback_failed(self, message: str) -> None:

        if self._state != "stop":
            self.stop()
        self.playback_info_changed.emit()
        self.error.emit(message)


    @Slot(int, str)
    def _on_player_event(self, generation: int, kind: str) -> None:
        """
        處理本次播放的 VLC 事件, 依影像方向重啟輸出或更新版面並套用待處理的播放要求
        """

        if generation != self._generation or self._state == "stop" or self._player is None:
            return

        if self._hwnd and not win32gui.IsWindow(self._hwnd):
            self.set_hwnd(0)
            return

        if kind == "EncounteredError":
            logger.error("無法播放影片 - %s", self.current_media)
            self._playback_failed(f"無法播放影片: {self.current_media}")
            return

        if kind == "EndReached":
            if self._closing or self._stop_thread is not None or not self._hwnd or self._media is None:
                return

            # 正常耗盡 VLC 的 65535 次重播需很長時間, 避免異常影片反覆重啟
            now = time.monotonic()
            self._recent_ends.append(now)
            if len(self._recent_ends) == self._recent_ends.maxlen and now - self._recent_ends[0] < 10:
                logger.error("影片反覆提前結束 - %s", self.current_media)
                self._playback_failed(f"影片反覆提前結束: {self.current_media}")
                return

            try:
                # 保留播放或暫停意圖, 只重啟本次輸出
                if self._window is not None and not win32gui.IsWindow(self._window.video_hwnd):
                    self.set_hwnd(self._hwnd)
                elif self._stop_player():
                    self._start_player()
            except Exception:
                logger.exception("接續播放影片失敗 - %s", self.current_media)
                self._playback_failed(f"無法接續播放影片: {self.current_media}")
            return

        if kind == "LengthChanged":
            self.playback_info_changed.emit()
            return

        self._read_video_size()
        if self._video_transposed != self._output_transposed:
            if self._pending_time is None:
                position = self._player.get_time()
                self._pending_time = position if position > 0 else None
            if self._stop_player():
                self._start_player()
            return
        self._layout()
        self._apply_pending()

        if kind == "Playing":
            self.playback_started.emit()
        elif kind == "SeekableChanged":
            self.playback_info_changed.emit()


    @Slot(object, bool)
    def _on_target_event(self, hwnd: int, destroyed: bool) -> None:

        if hwnd != self._hwnd:
            return

        if destroyed and not win32gui.IsWindow(hwnd):
            self.set_hwnd(0)
        else:
            self._layout()
