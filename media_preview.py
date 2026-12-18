"""
桌布選單的滑鼠與鍵盤預覽, 縮圖顯示與視窗定位
媒體目錄, 縮圖目錄與載入圖片由呼叫端提供
"""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QMenu, QProxyStyle, QToolButton, QToolTip, QWidget, QWidgetAction,
)
from PySide6.QtCore import (
    QEasingCurve, QEvent, QMetaObject, QObject, QPoint, QPropertyAnimation, QRectF, QSize, Qt, QTimer, Slot,
)
from PySide6.QtGui import QAction, QColor, QCursor, QImage, QKeyEvent, QPainter, QPixmap, QScreen, QWheelEvent

from config import get_scaling_mode
from display_painting import fit_image_rect
from thumbnails import ThumbnailRequest, ThumbnailThread, get_ray_mode
from windows_integration import screen_pixel_size


class MediaPreviewController(QObject):
    """
    同一桌布選單的所有分頁共用預覽視窗與預覽狀態
    """

    def __init__(
        self,
        parent: QMenu,
        *,
        media_dir: Path,
        thumbnail_dir: Path,
        loading_image_path: Path,
        preview_size: int = 3,
        preview_delay_ms: int = 1000,
        preview_reset_delay_ms: int = 2000,
        preview_animation_duration_ms: int = 140,
        thumbnail_thread: ThumbnailThread | None = None
    ) -> None:
        """
        建立懸停預覽視窗與計時器, 連接共用或自行建立的縮圖執行緒
        """

        super().__init__(parent)
        self.target_screen: QScreen | None = None
        self.media_dir = media_dir
        self.display_config: dict = {}

        # 預覽視窗不指定父視窗, 避免 Windows 顯示預覽時將選單帶到前方
        self.preview = QLabel(None, Qt.WindowType.ToolTip)
        self.destroyed.connect(self.preview.deleteLater)
        self.preview.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.preview.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.preview.setStyleSheet("background: #202020; padding: 4px;")

        self.preview_animation = QPropertyAnimation(self.preview, b"pos", self)
        self.preview_animation.setDuration(preview_animation_duration_ms)
        self.preview_animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        self.loading_image_path = loading_image_path
        self.preview_mode = False
        self.preview_menu: MediaPreviewMenu | None = None
        self.preview_action: QAction | None = None
        self.preview_requests: tuple[ThumbnailRequest, ...] = ()
        self.displayed_request: ThumbnailRequest | None = None
        self.preview_screen: QScreen | None = None
        self.screen_connections: list[QMetaObject.Connection] = []

        self.thumbnail_thread: ThumbnailThread = (
            thumbnail_thread if thumbnail_thread is not None
            else ThumbnailThread(media_dir, thumbnail_dir, self)
        )
        self.thumbnail_thread.image_ready.connect(self.update_preview)

        # 首次懸停達設定時間後顯示預覽
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(preview_delay_ms)
        self.preview_timer.timeout.connect(self.show_preview)

        # 離開所有桌布選項達設定時間後退出預覽模式
        self.reset_timer = QTimer(self)
        self.reset_timer.setSingleShot(True)
        self.reset_timer.setInterval(preview_reset_delay_ms)
        self.reset_timer.timeout.connect(self.reset_preview)

        self.set_preview_size(preview_size)


    def set_preview_size(self, preview_size: int) -> None:
        """
        套用尺寸與對應載入圖片, 清除先前的預覽狀態
        """

        self.reset_preview()
        self.preview_size = preview_size

        if preview_size == 0:
            return

        width = preview_size * 100
        self.loading_pixmap = QPixmap(
            self.loading_image_path.with_name(f"loading{width}.jpg")
        )

        if self.loading_pixmap.isNull():

            self.loading_pixmap = QPixmap(width, max(1, round(width * 9 / 16)))
            self.loading_pixmap.fill(Qt.GlobalColor.darkGray)

        self.loading_pixmap = self.loading_pixmap.scaledToWidth(
            width, Qt.TransformationMode.SmoothTransformation
        )
        self.preview_pixmap = self.loading_pixmap


    def hover(self, menu: "MediaPreviewMenu", action: QAction, *, refresh: bool = False) -> None:
        """
        首次選取媒體項目時延遲顯示預覽, 已在預覽模式時立即切換
        """

        if self.preview_size == 0:
            return

        self.reset_timer.stop()

        if not refresh and menu is self.preview_menu and action == self.preview_action:
            return

        self.preview_menu = menu
        self.preview_action = action

        if self.preview_mode:
            self.show_preview()

        else:
            self.preview_timer.start()


    def leave(self, menu: QMenu) -> None:

        if menu is not self.preview_menu:
            return

        self._hide_preview()
        if self.preview_mode:
            self.reset_timer.start()


    def _hide_preview(self) -> None:

        self.preview_timer.stop()
        self.preview_animation.stop()
        self.preview_menu = None
        self.preview_action = None
        self.preview_requests = ()
        self.displayed_request = None
        self._watch_preview_screen(None)
        self.preview.hide()


    def reset_preview(self) -> None:

        self._hide_preview()
        self.reset_timer.stop()
        self.preview_pixmap = QPixmap()
        self.preview_mode = False
        self.preview.clear()


    def _watch_preview_screen(self, screen: QScreen | None) -> None:
        """
        解除舊螢幕的訊號連線, 在新目標螢幕的幾何或 DPI 變更時更新預覽
        """

        if screen is self.preview_screen:
            return

        for connection in self.screen_connections:
            self.disconnect(connection)
        self.screen_connections.clear()
        self.preview_screen = screen
        if screen is not None:
            for signal in (screen.geometryChanged, screen.logicalDotsPerInchChanged):
                self.screen_connections.append(signal.connect(self.show_preview))


    def set_display_config(self, config: dict) -> None:

        self.display_config = config
        if self.preview_mode:
            self.show_preview()


    def _display_options(self, path: Path, screen: QScreen) -> tuple[str, str | None]:

        media_path = path.relative_to(self.media_dir).as_posix()
        geometry = screen.geometry()
        orientation = "landscape" if geometry.width() >= geometry.height() else "portrait"
        mode = get_scaling_mode(self.display_config, media_path, orientation)
        return mode, self.display_config.get("backgroundColor", {}).get(media_path)


    def show_preview(self) -> None:
        """
        確認目前預覽項目, 依目標螢幕設定請求縮圖並顯示預覽
        """

        menu = self.preview_menu
        action = self.preview_action

        if (
            self.preview_size == 0 or
            menu is None or
            not menu.isVisible() or
            action is None or
            menu.current_preview_action() != action
        ):
            return

        path = Path(action.data())
        screen = menu.screen()
        target_screen = self.target_screen or screen
        self._watch_preview_screen(target_screen)
        mode, background = self._display_options(path, target_screen)
        requests = self._get_preview_requests(path, target_screen, mode, background)
        if requests != self.preview_requests:
            # 切換成品時先換成載入圖片, 不保留上一個項目的縮圖
            self.preview_requests = requests
            self.displayed_request = None
            self.preview_pixmap = self.loading_pixmap
            self.thumbnail_thread.request(*requests, priority=True)
        self.display_preview(menu, action, screen, target_screen, mode, background)


    def _get_preview_requests(
        self, path: Path, screen: QScreen, mode: str, background: str | None
    ) -> tuple[ThumbnailRequest, ...]:
        """
        依縮放與背景設定選擇縮圖請求, 模糊預覽先請求原圖縮圖再請求合成圖
        """

        original = ThumbnailRequest(path, "thumbnail_orig", self.preview_size)
        if mode == "fit":
            if background == "blur":
                size = screen_pixel_size(screen) or screen.geometry().size()
                return original, ThumbnailRequest(path, "thumbnail_blur", self.preview_size, size.toTuple())

            ray_mode = get_ray_mode(path, background)
            if ray_mode is not None:
                size = screen_pixel_size(screen)
                if size is not None:
                    return (ThumbnailRequest(path, "thumbnail_ray", self.preview_size, size.toTuple(), ray_mode),)

        return (original,)


    @Slot(object, QImage)
    def update_preview(self, request: ThumbnailRequest, image: QImage) -> None:
        """
        接收目前預覽的縮圖, 已顯示合成圖時略過晚到的原圖縮圖
        """

        if request not in self.preview_requests or image.isNull():
            return

        # 合成圖已顯示時, 晚到的普通縮圖不能蓋回去
        if self.displayed_request is not None and request != self.preview_requests[-1]:
            return

        self.displayed_request = request
        self.preview_pixmap = QPixmap.fromImage(image)
        self.show_preview()


    def display_preview(
        self, menu: QMenu, action: QAction, screen: QScreen, target_screen: QScreen, mode: str, background: str | None
    ) -> None:
        """
        依目標螢幕比例與縮放模式繪製預覽, 將預覽視窗移到選單旁的可見範圍
        """

        # 比例依目標螢幕, 尺寸與位置限制依選單所在螢幕
        available = screen.availableGeometry()
        preview_width = self.preview_size * 100

        size = target_screen.geometry().size().scaled(
            min(preview_width, max(1, available.width() - 8)),
            min(preview_width, max(1, available.height() - 8)),
            Qt.AspectRatioMode.KeepAspectRatio
        )
        size = QSize(max(1, size.width()), max(1, size.height()))

        if self.displayed_request is None:
            mode, background = "fill", None
        elif self.displayed_request.kind != "thumbnail_orig":
            # 合成圖已包含依目標螢幕比例繪製的前景與背景
            mode = "stretch"
        elif mode == "fit" and background is None:
            average = self.preview_pixmap.toImage().scaled(
                1, 1, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
            )
            background = average.pixelColor(0, 0).name()

        source = QRectF(self.preview_pixmap.rect())
        bounds = QRectF(0, 0, size.width(), size.height())
        destination = QRectF(bounds)

        if mode == "fill":
            # 直接繪製置中裁切範圍, 避免先放大整張極寬或極高的縮圖
            scale = max(size.width() / source.width(), size.height() / source.height())
            width, height = size.width() / scale, size.height() / scale
            source = QRectF((source.width() - width) / 2, (source.height() - height) / 2, width, height)

        elif mode == "fit":
            destination = fit_image_rect(source.size(), bounds)

        pixmap = QPixmap(size)
        pixmap.fill(QColor("#000000" if background in (None, "blur", "ray1", "ray2") else background))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawPixmap(destination, self.preview_pixmap, source)
        painter.end()

        self.preview.setPixmap(pixmap)
        self.preview.setFixedSize(size + QSize(8, 8))

        # 優先放在選單左側, 空間不足時改放右側
        menu_rect = menu.frameGeometry()
        x = menu_rect.left() - self.preview.width() - 8

        if x < available.left():
            x = menu_rect.right() + 8

        y = menu.mapToGlobal(menu.actionGeometry(action).topLeft()).y()
        x = max(available.left(), min(x, available.right() - self.preview.width() + 1))
        y = max(available.top(), min(y, available.bottom() - self.preview.height() + 1))

        position = QPoint(x, y)
        appearing = not self.preview.isVisible()

        if appearing:

            self.preview_animation.stop()
            offset = 16 if x < menu_rect.left() else -16
            start_x = max(available.left(), min(x + offset, available.right() - self.preview.width() + 1))
            self.preview.move(start_x, y)

        # 同一位置的縮圖更新不重播動畫, 換項目時從目前位置接續
        if appearing or self.preview_animation.endValue() != position:

            self.preview_animation.stop()
            self.preview_animation.setStartValue(self.preview.pos())
            self.preview_animation.setEndValue(position)
            self.preview_animation.start()

        self.preview.show()
        self.preview_mode = True


class _MediaMenuStyle(QProxyStyle):

    column_margin: int | None = None

    def styleHint(self, hint, option=None, widget=None, returnData=None) -> int:

        # 部分 Windows 樣式允許選取停用項目, 讓方向鍵略過末頁空白列
        if hint == self.StyleHint.SH_Menu_AllowActiveAndDisabled:
            return 0

        return super().styleHint(hint, option, widget, returnData)


    def pixelMetric(self, metric, option=None, widget=None) -> int:

        # QMenu 計算換欄高度時會傳入 option, 定位選單時仍使用原本的螢幕邊距
        if (
            metric == self.PixelMetric.PM_MenuDesktopFrameWidth and
            option is not None and self.column_margin is not None
        ):
            return self.column_margin

        return super().pixelMetric(metric, option, widget)


class MediaPreviewMenu(QMenu):
    """
    在同一個選單內翻頁, 將滑鼠或鍵盤選取的項目交給預覽控制器
    """

    controller: MediaPreviewController
    media_rows: tuple[QAction, ...] = ()
    _keyboard_cursor: QPoint | None = None
    _show_page: Callable[[int], None] | None = None
    _page_bar: QWidget | None = None
    _turning_page = False

    def __init__(self, title: str = "", parent: QWidget | None = None) -> None:

        super().__init__(title, parent)
        self._column_style = _MediaMenuStyle(self.style().name())
        self._column_style.setParent(self)
        self.setStyle(self._column_style)
        self.hovered.connect(self._keyboard_hover)


    def clear(self) -> None:

        self.controller.reset_preview()
        self.media_rows = ()
        self._keyboard_cursor = None
        self._show_page = None
        self._page_bar = None

        self._column_style.column_margin = None
        self.setSeparatorsCollapsible(True)

        # clear() 只移除子選單入口, 子選單本體需另外釋放
        for action in self.actions():
            submenu = action.menu()
            if submenu is not None:
                submenu.deleteLater()

        super().clear()


    def balance_columns(self) -> None:
        """
        保留 Qt 排出的欄數, 依項目實際高度平均分欄
        """

        actions = self.actions()
        rects = [self.actionGeometry(action) for action in actions]
        starts = [i for i in range(1, len(rects)) if rects[i].x() != rects[i - 1].x()]
        if not starts:
            return

        top = rects[0].top()
        limit = max(rect.bottom() for rect in rects) + 1 - top
        heights = [rect.height() for rect in rects]
        remaining = sum(heights)
        end = len(actions)
        columns: list[tuple[int, int]] = []

        # 從末欄往前補, 依序記錄各欄的結束索引與高度
        while starts:
            target = remaining / (len(starts) + 1)
            start = starts.pop()
            height = sum(heights[start:end])
            while start > 0:
                previous = heights[start - 1]
                if height + previous > limit or height + previous / 2 >= target:
                    break
                start -= 1
                height += previous

            columns.append((end, height))
            remaining -= height
            end = start

        columns.append((end, remaining))

        # 子選單首次顯示前可能仍指向主螢幕, 依已顯示的父選單計算分欄高度
        parent = self.parentWidget()
        screen = parent.screen() if isinstance(parent, QMenu) and parent.isVisible() else self.screen()
        screen_height = screen.availableGeometry().height()
        tallest = max(height for _, height in columns)
        self._column_style.column_margin = (screen_height - tallest) // 2 - top
        self.setStyle(self._column_style)

        # 跳過末欄, 其餘欄若還能容納下一列, 補齊空間讓 Qt 在分界處換欄
        capacity = screen_height - 2 * (top + self._column_style.column_margin)
        for end, height in columns[1:]:
            gap = capacity - height
            if gap < heights[end]:
                continue

            self.setSeparatorsCollapsible(False)  # 避免空白處與相鄰的分隔線合併
            spacer = QWidget()
            spacer.setFixedSize(1, gap)
            spacer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            action = QWidgetAction(self)
            action.setDefaultWidget(spacer)
            action.setSeparator(True)  # 方向鍵跳過空白處
            action.setEnabled(False)
            self.insertAction(actions[end], action)


    def add_page_controls(self, rows: list[QAction], available_width: int, previous_title: str, next_title: str) -> None:
        """
        加入翻頁按鈕, 欄數超出畫面時減少本次開啟的桌布列數
        """

        self._page_bar = bar = QWidget()
        bar.installEventFilter(self)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(0, 0, 0, 0)
        self._page_label = QLabel("1 / 1")
        self._page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        for step, arrow, title in (
            (-1, Qt.ArrowType.LeftArrow, previous_title),
            (1, Qt.ArrowType.RightArrow, next_title),
        ):
            button = QToolButton()
            button.setAutoRaise(True)
            button.setArrowType(arrow)
            button.setAccessibleName(title)
            button.setToolTip(title)
            # 按鈕直接換頁, 不觸發會關閉選單的 QWidgetAction
            button.clicked.connect(lambda checked=False, delta=step: self._turn_page(delta))
            layout.addWidget(button)
        layout.insertWidget(1, self._page_label, 1)
        bar.setMinimumWidth(self.actionGeometry(rows[0]).width())

        controls = QWidgetAction(self)
        controls.setDefaultWidget(bar)
        controls.setSeparator(True)  # 方向鍵跳過按鈕列, 按鈕仍可點擊
        self.setSeparatorsCollapsible(False)
        self.addSeparator()
        self.addAction(controls)

        if self.sizeHint().width() > available_width:
            # 只保留畫面內的欄, 預留分隔線與翻頁按鈕的位置
            margin = self.sizeHint().width() - self.actionGeometry(controls).right()
            visible = sum(self.actionGeometry(row).right() + margin <= available_width for row in rows)
            limit = max(1, visible - 2)
            while len(rows) > limit:
                row = rows.pop()
                self.removeAction(row)
                row.deleteLater()


    def set_pages(self, page: int, count: int, show_page: Callable[[int], None]) -> None:

        self._page = page
        self._page_count = count
        self._show_page = show_page
        self._wheel_delta = 0
        self._page_label.setMinimumWidth(self.fontMetrics().horizontalAdvance(f"{count} / {count}"))
        self._turn_page(0)


    def _turn_page(self, step: int, *, keyboard: bool = False) -> None:

        if self._show_page is None:
            return

        current = self.activeAction() if keyboard else None
        self._page = (self._page + step) % self._page_count
        self._page_label.setText(f"{self._page + 1} / {self._page_count}")
        self._turning_page = self.isVisible() and step != 0
        try:
            self._show_page(self._page)
        finally:
            self._turning_page = False

        if self.isVisible():
            self.update()
            QToolTip.hideText()
            if not keyboard:
                self._resume_mouse()
            elif current is None or current not in self.media_rows:
                self._select_media_row(last=False)
            elif not current.isEnabled():
                self._select_media_row(last=True)
            else:
                # 翻頁會重用同一個 QAction, 仍須刷新它對應的新檔案
                self.controller.hover(self, current, refresh=True)


    def _select_media_row(self, *, last: bool) -> None:

        rows = reversed(self.media_rows) if last else self.media_rows
        action = next((row for row in rows if row.isEnabled()), None)
        self.setActiveAction(action)  # type: ignore[arg-type]
        if action is None:
            self.controller.leave(self)


    def keyPressEvent(self, event: QKeyEvent) -> None:

        key = event.key()
        if key not in (
            Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Tab, Qt.Key.Key_Backtab,
            Qt.Key.Key_Home, Qt.Key.Key_End, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown,
        ):
            super().keyPressEvent(event)
            return

        self._keyboard_cursor = QCursor.pos()
        QToolTip.hideText()

        if key in (Qt.Key.Key_PageUp, Qt.Key.Key_PageDown) and self._show_page is not None:
            self._turn_page(-1 if key == Qt.Key.Key_PageUp else 1, keyboard=True)
            event.accept()
        elif key in (Qt.Key.Key_Home, Qt.Key.Key_End) and self.media_rows:
            self._select_media_row(last=key == Qt.Key.Key_End)
            event.accept()
        else:
            current = self.activeAction()
            super().keyPressEvent(event)
            # 跨欄時若落在末頁空白列或翻頁按鈕, 保留原本的桌布
            if self.isVisible() and self.activeAction() is None and current is not None and current.data() is not None:
                self.setActiveAction(current)


    def _keyboard_hover(self, action: QAction) -> None:

        # 從父選單用方向鍵進入時, 第一筆由 Qt 自動選取
        if self._keyboard_cursor is not None and action is self.activeAction():
            self._update_hover(action)


    def actionEvent(self, event) -> None:

        # 各頁共用相同的列與欄寬, 避免每改一個檔名就重排整份選單
        if self._turning_page and event.type() == QEvent.Type.ActionChanged:
            return
        super().actionEvent(event)


    def eventFilter(self, watched, event) -> bool:

        if watched is self._page_bar:
            if event.type() == QEvent.Type.Enter:
                self._keyboard_cursor = None
                self.setActiveAction(None)  # type: ignore[arg-type]
                self.controller.leave(self)
            # 點擊頁碼或按鈕間的空白處時不觸發選單項目
            elif event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
                event.accept()
                return True

        return super().eventFilter(watched, event)


    def wheelEvent(self, event: QWheelEvent) -> None:

        if self._show_page is None:
            super().wheelEvent(event)
        else:
            # 高精度滾輪可能分多次送出一格的轉動量
            self._wheel_delta += event.angleDelta().y()
            steps = int(self._wheel_delta / 120)
            if steps:
                self._wheel_delta -= steps * 120
                self._turn_page(-steps)
            event.accept()

        if self._keyboard_cursor is not None:
            self._resume_mouse()


    def showEvent(self, event) -> None:

        self._keyboard_cursor = QCursor.pos()
        super().showEvent(event)
        parent = self.parentWidget()
        if self.columnCount() <= 1 or not isinstance(parent, QMenu) or not parent.isVisible():
            return

        # Qt 會將多欄選單貼齊螢幕頂端, 改讓首列對齊父選單的入口
        entry = parent.actionGeometry(self.menuAction())
        if entry.isEmpty():
            return

        available = parent.screen().availableGeometry()
        y = parent.mapToGlobal(entry.topLeft()).y() - self.actionGeometry(self.actions()[0]).top()
        y = max(available.top(), min(y, available.bottom() - self.height() + 1))
        self.move(self.x(), y)


    def event(self, event) -> bool:

        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            # 部分 Windows 樣式會在按下滑鼠時反白停用的空白列
            action = self.actionAt(event.position().toPoint())
            if action is not None and not action.isEnabled() and not action.text().strip():
                return True

        if event.type() == QEvent.Type.ToolTip:

            action = self.actionAt(event.pos())
            # 空提示會回退到項目文字, 因此直接略過未截斷項目的提示事件
            if (
                self._keyboard_cursor is not None or
                action is None or
                action.data() is None or
                action.text() == action.toolTip().replace("&", "&&")
            ):
                QToolTip.hideText()
                return True

        return super().event(event)


    def mouseMoveEvent(self, event) -> None:

        # 忽略游標未移動時由視窗顯示引發的滑鼠事件
        if self._keyboard_cursor == event.globalPosition().toPoint():
            return

        self._keyboard_cursor = None
        super().mouseMoveEvent(event)
        self._update_hover(self.actionAt(event.position().toPoint()))


    def current_preview_action(self) -> QAction | None:

        if self._keyboard_cursor is not None:
            return self.activeAction()
        return self.actionAt(self.mapFromGlobal(QCursor.pos()))


    def _resume_mouse(self) -> None:

        self._keyboard_cursor = None
        self._update_hover(self.current_preview_action(), refresh=True)


    def _update_hover(self, action: QAction | None, *, refresh: bool = False) -> None:

        if action is None or not action.isEnabled() or action.data() is None:
            if refresh or (action is not None and not action.isEnabled() and self.activeAction() is action):
                self.setActiveAction(None)  # type: ignore[arg-type]
            self.controller.leave(self)
        else:
            if refresh:
                self.setActiveAction(action)
            self.controller.hover(self, action, refresh=refresh)


    def leaveEvent(self, event) -> None:

        self.controller.leave(self)
        super().leaveEvent(event)


    def hideEvent(self, event) -> None:

        self._keyboard_cursor = None
        self.controller.reset_preview()
        super().hideEvent(event)
