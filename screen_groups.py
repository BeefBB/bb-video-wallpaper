"""
螢幕群組, 桌布選擇與播放同步
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypeGuard
from uuid import uuid4

from PySide6.QtCore import Qt, QTimer

from playback import (
    PlaybackCommand, PlaybackState, PlaybackTarget, PlaybackTimeline, big_ben, get_loop_lengths, update_auto_pause,
)
from thumbnails import SUPPORTED_VIDEO_EXTENSIONS

if TYPE_CHECKING:
    from config import ConfigStore


logger = logging.getLogger(__name__)

# VLC 定位後可能仍回報舊進度, 等待更新再補查一次
VERIFY_DELAY_MS = 500


class GroupWallpaper(PlaybackTarget, Protocol):

    def set_play_media(self, path: Path, config: dict, /, *, state: PlaybackState | None = None) -> None: ...

    def clear_media(self) -> None: ...

    def get_playback_time(self) -> int | None: ...

    def get_playback_length(self) -> int: ...

    def is_seekable(self) -> bool: ...

    def seek_time(self, position: int) -> bool: ...

    def rewind_video(self) -> None: ...


class AutoPauseHandler(Protocol):

    def __call__(self, wallpaper: GroupWallpaper, *, from_timer: bool = False) -> bool: ...


def valid_screen_id(value: object) -> TypeGuard[str]:

    return isinstance(value, str) and bool(value.strip()) and "\0" not in value


class ScreenGroups:
    """
    保存所有螢幕的群組編號, 無編號的螢幕各自獨立
    """

    def __init__(self, groups: Mapping[str, str]) -> None:

        self._ids = dict(groups)


    def together(self, first: str, second: str) -> bool:

        return first == second or (first in self._ids and self._ids[first] == self._ids.get(second))


    def members(self, screen_id: str) -> tuple[str, ...]:
        """
        寫入設定時包含離線成員
        """

        group_id = self._ids.get(screen_id)
        if group_id is None:
            return (screen_id,)

        return tuple(member for member, value in self._ids.items() if value == group_id)


    def online(self, screen_ids: Iterable[str]) -> tuple[tuple[str, ...], ...]:
        """
        依螢幕建立順序排列群組與成員, 保留單人群組
        """

        groups: dict[tuple[bool, str], list[str]] = {}
        for screen_id in screen_ids:
            # 手動設定的群組編號可能剛好等於另一台螢幕的識別
            group_id = self._ids.get(screen_id)
            key = (group_id is not None, group_id or screen_id)
            groups.setdefault(key, []).append(screen_id)

        return tuple(tuple(group) for group in groups.values())


    def join(self, screen_id: str, target_id: str) -> dict[str, str]:
        """
        只移動指定螢幕, 回傳需要保存的編號
        """

        if self.together(screen_id, target_id):
            return {}

        changes = {}
        group_id = self._ids.get(target_id)
        if group_id is None:
            group_id = uuid4().hex.upper()
            changes[target_id] = group_id

        changes[screen_id] = group_id
        self._ids.update(changes)
        return changes


    def leave(self, screen_id: str) -> bool:

        return self._ids.pop(screen_id, None) is not None


@dataclass(frozen=True)
class _Selection:
    path: Path | None
    state: PlaybackState
    reload_media: bool = False
    from_start: bool = False


@dataclass(frozen=True)
class _TrimmedLoop:
    length_ms: int
    deadline_ms: int | None


class ScreenGroupController:
    """
    在 Qt 主執行緒協調在線桌布, 依完整群組保存使用者的操作
    """

    def __init__(
        self,
        wallpapers: Mapping[str, GroupWallpaper],
        config_store: ConfigStore,
        groups: ScreenGroups,
        *,
        sync_tolerance_ms: int = 250,
        trim_enabled: bool = False,
        trim_threshold_ms: int = 800,
    ) -> None:

        self.wallpapers = wallpapers
        self.config_store = config_store
        self.groups = groups
        self._sync_tolerance_ms = sync_tolerance_ms
        # 重掛期間只保留最新的選擇, 待輸出恢復後補套
        self._pending: dict[str, _Selection] = {}
        # 同組共用不可變的時間紀錄, 退出群組後可從原進度各自繼續
        self._timelines: dict[str, PlaybackTimeline] = {}
        self._verify_after: dict[str, int] = {}
        self._trim_enabled = trim_enabled
        self._trim_threshold_ms = trim_threshold_ms
        self._loops: dict[str, _TrimmedLoop] = {}
        self._realign: set[str] = set()
        self._loop_timer = QTimer()
        self._loop_timer.setSingleShot(True)
        self._loop_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._loop_timer.timeout.connect(self.refresh_loops)
        self.is_exiting = False


    def online_groups(self) -> tuple[tuple[str, ...], ...]:

        if self.is_exiting:
            return ()

        return self.groups.online(self.wallpapers)


    def _online_members(self, screen_id: str) -> tuple[GroupWallpaper, ...]:

        return tuple(w for key, w in self.wallpapers.items() if not w.is_exiting and self.groups.together(key, screen_id))


    def _selection(self, wallpaper: GroupWallpaper) -> _Selection:

        return self._pending.get(wallpaper.screen_id) or _Selection(wallpaper.current_media, wallpaper.playback_state)


    def _set_timeline(self, group: tuple[str, ...], timeline: PlaybackTimeline | None) -> None:

        for member in group:
            if timeline is None:
                self._timelines.pop(member, None)
                self._verify_after.pop(member, None)
                self._loops.pop(member, None)
                self._realign.discard(member)
            else:
                self._timelines[member] = timeline


    def _update_timeline(
        self, group: tuple[str, ...], path: Path | None, state: PlaybackCommand, now_ms: int, *, restart: bool = False
    ) -> None:

        if state == "stop" or path is None or path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
            self._set_timeline(group, None)
            return

        previous = None if restart else self._timelines.get(group[0])
        timeline = previous or PlaybackTimeline()
        self._set_timeline(group, timeline.set_playing(state == "play", now_ms))


    def _apply(
        self, wallpaper: GroupWallpaper, selection: _Selection, config: dict | None = None, *, force: bool = False
    ) -> None:
        """
        加入或還原時沿用已載入的同一素材, 主動選取時才重新載入
        """

        screen_id = wallpaper.screen_id
        if wallpaper.is_recreating:
            self._pending[screen_id] = selection
            return

        if selection.path is None:
            if wallpaper.current_media is not None:
                wallpaper.clear_media()
        elif selection.reload_media or selection.path != wallpaper.current_media:
            if config is None:
                config = self.config_store.load()
            wallpaper.set_play_media(selection.path, config, state=selection.state)
            self._verify_after.pop(screen_id, None)
            self._loops.pop(screen_id, None)
            self._realign.discard(screen_id)
        else:
            if selection.from_start:
                wallpaper.rewind_video()
                if not wallpaper.is_image():
                    # 舊片尾可能在其他播放器歸零時到期
                    loop = self._loops.get(screen_id)
                    if loop is not None:
                        self._loops[screen_id] = _TrimmedLoop(loop.length_ms, None)
                    self._realign.discard(screen_id)
                    self._verify_after[screen_id] = big_ben() + VERIFY_DELAY_MS
            wallpaper.apply_playback_state(selection.state, force=force)

        self._pending.pop(screen_id, None)


    def _remember(self, screen_id: str, media_path: str | None, command: PlaybackCommand) -> None:

        media = self.config_store.media
        for member in self.groups.members(screen_id):
            media.set_wallpaper(member, media_path)
            media.playback_states[member] = command


    def add_screen(
        self, wallpaper: GroupWallpaper, config: dict, first_media: Callable[[], Path | None], *, startup_ms: int | None
    ) -> None:
        """
        回到已有在線成員的群組時, 直接載入群組目前的桌布, 避免短暫播放舊紀錄
        """

        screen_id = wallpaper.screen_id
        peers = [w for w in self._online_members(screen_id) if w is not wallpaper]
        changes = self.config_store.media
        saved = config["screenWallpapers"] | changes.wallpapers
        if peers:
            selection = self._selection(peers[0])
            self._set_timeline((screen_id,), self._timelines.get(peers[0].screen_id))
        else:
            states = config["screenPlaybackStates"] | changes.playback_states
            path = None
            command = states.get(screen_id, "play")
            # 手動編輯或尚未寫入過桌布的螢幕, 也可使用同組的有效紀錄
            for member in dict.fromkeys((screen_id, *self.groups.members(screen_id))):
                name = saved.get(member)
                if name and (self.config_store.media_dir / name).is_file():
                    path = self.config_store.media_dir / name
                    command = states.get(member, command)
                    break

            if path is None:
                recent = config["recentVideo"]
                if recent and (self.config_store.media_dir / recent[0]).is_file():
                    path = self.config_store.media_dir / recent[0]
                else:
                    try:
                        path = first_media()
                    except OSError:
                        logger.exception("讀取桌布清單失敗 - %s", screen_id)
                        return

            if path is None:
                return

            selection = _Selection(path, PlaybackState(command if config["restorePlaybackState"] else "play"))
            now_ms = startup_ms if startup_ms is not None else big_ben()
            self._update_timeline((screen_id,), path, selection.state.effective_state, now_ms)

        try:
            media_path = self.config_store.relative_media_path(selection.path) if selection.path else None
            self._apply(wallpaper, selection, config)
        except Exception:
            if peers:
                self._pending[screen_id] = selection
            else:
                self._set_timeline((screen_id,), None)
            logger.exception("載入初始桌布失敗 - %s - %s", screen_id, selection.path)
        else:
            if selection.path is not None:
                if peers:
                    changes.set_wallpaper(screen_id, media_path)
                    changes.playback_states[screen_id] = wallpaper.playback_state.requested_state
                elif saved.get(screen_id) != media_path:
                    # 替代桌布載入成功後, 同步更新同組離線成員的紀錄
                    self._remember(screen_id, media_path, wallpaper.playback_state.requested_state)
                elif not config["restorePlaybackState"]:
                    for member in self.groups.members(screen_id):
                        changes.playback_states[member] = "play"
                logger.info("初始桌布 - %s", selection.path)

        if startup_ms is None:
            self._refresh(screen_id)


    def remove_screen(self, screen_id: str) -> None:
        """
        只移除本次連線的工作, 離線成員仍保存原群組
        """

        self._pending.pop(screen_id, None)
        self._set_timeline((screen_id,), None)
        self._refresh(screen_id)


    def join(self, screen_id: str, target_id: str) -> None:

        wallpaper = self.wallpapers.get(screen_id)
        target = self.wallpapers.get(target_id)
        if (
            self.is_exiting or wallpaper is None or target is None or
            wallpaper.is_exiting or target.is_exiting
        ):
            return

        selection = self._selection(target)
        try:
            media_path = self.config_store.relative_media_path(selection.path) if selection.path else None
        except (OSError, ValueError):
            logger.exception("無法保存目標群組的桌布 - %s", selection.path)
            return

        previous = self._online_members(screen_id)
        changes = self.groups.join(screen_id, target_id)
        if not changes:
            return

        self.config_store.media.groups.update(changes)
        self._remember(screen_id, media_path, selection.state.requested_state)
        self._verify_after.pop(screen_id, None)
        self._set_timeline((screen_id,), self._timelines.get(target_id))
        try:
            self._apply(wallpaper, selection)
        except Exception:
            self._pending[screen_id] = selection
            logger.exception("加入群組時載入桌布失敗 - %s", screen_id)

        self.config_store.media.save()
        self._refresh_after_move(screen_id, previous)
        logger.info("加入螢幕群組 - %s -> %s", screen_id, target_id)


    def leave(self, screen_id: str) -> None:

        if self.is_exiting or screen_id not in self.wallpapers:
            return

        previous = self._online_members(screen_id)
        if not self.groups.leave(screen_id):
            return

        self.config_store.media.groups[screen_id] = None
        self.config_store.media.save()
        self._refresh_after_move(screen_id, previous)
        logger.info("退出螢幕群組 - %s", screen_id)


    def _refresh_after_move(self, screen_id: str, previous: tuple[GroupWallpaper, ...]) -> None:

        for member in previous:
            if member.screen_id != screen_id:
                self._refresh(member.screen_id)
                break
        self._refresh(screen_id)


    def select_media(
        self, media_path: str, screen_ids: tuple[str, ...], config: dict, report_error: Callable[[Path], None]
    ) -> bool:
        """
        每組只處理一次, 有成員成功或等待重掛時才保存新選擇
        """

        path = self.config_store.media_dir / media_path
        selection = _Selection(path, PlaybackState("play"), reload_media=True)
        now_ms = big_ben()
        selected = False
        reported = False
        for group in self.online_groups():
            if not any(member in screen_ids for member in group):
                continue

            failed = []
            for screen_id in group:
                wallpaper = self.wallpapers[screen_id]
                try:
                    self._apply(wallpaper, selection, config)
                except Exception:
                    failed.append(wallpaper)
                    if not reported:
                        report_error(path)
                        reported = True
                    else:
                        logger.exception("群組成員載入桌布失敗 - %s", screen_id)

            if len(failed) == len(group):
                # 讀取新素材前已停止舊輸出, 全組失敗時嘗試恢復
                for wallpaper in failed:
                    try:
                        wallpaper.apply_playback_state(force=True)
                    except Exception:
                        logger.exception("恢復原桌布失敗 - %s", wallpaper.screen_id)
                continue

            for wallpaper in failed:
                self._pending[wallpaper.screen_id] = selection
            self._update_timeline(group, path, "play", now_ms, restart=True)
            self._remember(group[0], media_path, "play")
            self._refresh(group[0], now_ms=now_ms)
            selected = True

        return selected


    def command(self, command: PlaybackCommand, screen_id: str | None = None, *, from_start: bool = False) -> None:
        """
        套用手動播放要求, 全部暫停時略過圖片與已停止的影片
        """

        from_start = command == "play" and from_start
        # 一次操作共用同一時刻, 不計入各播放器依序執行命令的時間差
        now_ms = big_ben()
        affected_groups: list[str] = []
        for group in self.online_groups():
            if screen_id is not None and screen_id not in group:
                continue

            first = self.wallpapers[group[0]]
            current = self._selection(first)
            if command != "stop" and current.path is None:
                continue
            if command == "pause" and (
                not current.path or current.path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS or
                current.state.requested_state == "stop"
            ):
                continue

            self._update_timeline(group, current.path, command, now_ms, restart=from_start)
            for member in group:
                pending = self._pending.get(member)
                selection = _Selection(
                    current.path, PlaybackState(command),
                    reload_media=bool(pending and pending.reload_media),
                    from_start=from_start or bool(pending and pending.from_start and command != "stop"),
                )
                try:
                    self._apply(self.wallpapers[member], selection, force=command != "pause")
                except Exception:
                    self._pending[member] = selection
                    logger.exception("套用播放狀態失敗 - %s", member)

            for member in self.groups.members(group[0]):
                self.config_store.media.playback_states[member] = command
            affected_groups.append(group[0])

        # 先送完所有播放要求再偵測遮蔽
        for member in affected_groups:
            self._refresh(member, now_ms=now_ms)

        self.config_store.media.save()
        logger.info("手動播放狀態 - %s - %s", screen_id or "全部", "從頭播放" if from_start else command)


    def on_ready(self, wallpaper: GroupWallpaper) -> None:
        """
        重新連線後忽略舊物件留在 Qt 佇列中的通知
        """

        if self.is_exiting or self.wallpapers.get(wallpaper.screen_id) is not wallpaper:
            return

        self._synchronize_group(self._online_members(wallpaper.screen_id))


    def synchronize(self) -> None:

        for group in self.online_groups():
            self._synchronize_group(tuple(self.wallpapers[member] for member in group))

        self.config_store.media.save()


    def _synchronize_group(self, members: tuple[GroupWallpaper, ...]) -> None:

        for wallpaper in members:
            selection = self._pending.get(wallpaper.screen_id)
            if selection is None or wallpaper.is_recreating or wallpaper.is_exiting:
                continue
            try:
                self._apply(wallpaper, selection)
            except Exception:
                logger.exception("補套群組桌布失敗 - %s", wallpaper.screen_id)

        self._update_auto_pause(members)
        self._align(members)


    def _refresh(self, screen_id: str, *, now_ms: int | None = None) -> None:

        if self.is_exiting:
            return

        members = self._online_members(screen_id)
        self._update_auto_pause(members, now_ms=now_ms)
        self._align(members)


    def _update_auto_pause(self, members: tuple[GroupWallpaper, ...], *, now_ms: int | None = None) -> bool:

        if any(w.screen_id in self._pending for w in members):
            return False
        try:
            if now_ms is None:
                now_ms = big_ben()
            if not update_auto_pause(members):
                return False

            first = members[0]
            self._update_timeline(
                tuple(w.screen_id for w in members), first.current_media, first.playback_state.effective_state, now_ms
            )
            return True
        except Exception:
            logger.exception("檢查群組自動暫停失敗")
            return False


    def set_length_trimming(self, enabled: bool, threshold_ms: int) -> None:

        self._trim_enabled = enabled
        self._trim_threshold_ms = threshold_ms
        self.refresh_loops()


    def refresh_loops(self) -> None:
        """
        片長或定位能力變更, 或最近的修剪時間到達
        """

        if not self.is_exiting and (self._trim_enabled or self._loops):
            self._align(())


    def _active_lengths(self) -> dict[str, int]:
        """
        依時間紀錄取得在線影片的原始片長, 包含暫停中的影片, 略過等待換片的舊輸出
        """

        lengths: dict[str, int] = {}
        for screen_id in self._timelines:
            wallpaper = self.wallpapers[screen_id]
            pending = self._pending.get(screen_id)
            if (
                wallpaper.is_exiting or wallpaper.play_state == "stop" or
                (pending and (pending.reload_media or pending.path != wallpaper.current_media))
            ):
                continue
            try:
                length = wallpaper.get_playback_length()
                if length > 0:
                    lengths[screen_id] = length
            except Exception:
                logger.exception("取得影片長度失敗 - %s", screen_id)
        return lengths


    def _update_loops(self, now_ms: int) -> None:
        """
        跨群組計算循環長度, 用同一個計時器預約最近的片尾
        """

        lengths = self._active_lengths() if self._trim_enabled and self._trim_threshold_ms else {}
        targets = get_loop_lengths(set(lengths.values()), self._trim_threshold_ms)
        loops: dict[str, _TrimmedLoop] = {}
        next_deadline = None
        for screen_id, original in lengths.items():
            length = targets[original]
            if length == original:
                continue

            wallpaper = self.wallpapers[screen_id]
            timeline = self._timelines[screen_id]
            deadline = None
            if wallpaper.is_recreating or screen_id in self._pending:
                # 重掛可能跨過片尾, 恢復輸出時依最新時間定位
                self._realign.add(screen_id)
            elif not wallpaper.is_seekable():
                continue
            elif timeline.started_at_ms is not None:
                # 從累計播放時間推算下一輪, 不累積上次計時器的延遲
                deadline = now_ms + length - timeline.elapsed(now_ms) % length
                if next_deadline is None or deadline < next_deadline:
                    next_deadline = deadline
            loops[screen_id] = _TrimmedLoop(length, deadline)

        # 其他事件也可能比計時器先處理到期的影片, 不可直接跳過這次循環
        self._realign.update(self._loops.keys() - loops.keys())
        due: set[tuple[int, PlaybackTimeline]] = set()
        for screen_id, loop in loops.items():
            old = self._loops.get(screen_id)
            if old is None or old.length_ms != loop.length_ms:
                self._realign.add(screen_id)
            elif old.deadline_ms is not None and old.deadline_ms <= now_ms:
                self._realign.add(screen_id)
                if loop.deadline_ms is not None:
                    due.add((loop.length_ms, self._timelines[screen_id]))
        if due:
            # 最短片自然循環也會累積延遲, 同一起點的影片在這次片頭一起校正
            for screen_id, length in lengths.items():
                if (length, self._timelines[screen_id]) in due:
                    self._realign.add(screen_id)
        self._loops = loops

        if next_deadline is None:
            self._loop_timer.stop()
        else:
            self._loop_timer.start(max(1, min(2**31 - 1, next_deadline - big_ben())))


    def _align(self, members: tuple[GroupWallpaper, ...], *, verify_only: bool = False) -> None:
        """
        依累計播放時間與各自的循環長度校正, 不需要其他播放器提供進度
        """

        now_ms = big_ben()
        if not verify_only and (self._trim_enabled or self._loops):
            self._update_loops(now_ms)
        if self._realign:
            members += tuple(w for key, w in self.wallpapers.items() if key in self._realign and w not in members)

        for wallpaper in members:
            screen_id = wallpaper.screen_id
            force = screen_id in self._realign
            verify_after = self._verify_after.get(screen_id)
            if force:
                self._verify_after.pop(screen_id, None)
            elif verify_after is not None:
                if now_ms < verify_after:
                    continue
                self._verify_after.pop(screen_id)
            elif verify_only:
                continue

            timeline = self._timelines.get(screen_id)
            if (
                timeline is None or wallpaper.is_recreating or wallpaper.is_exiting or screen_id in self._pending or
                wallpaper.is_image() or wallpaper.play_state == "stop"
            ):
                continue

            try:
                current = wallpaper.get_playback_time()
                loop = self._loops.get(screen_id)
                length = loop.length_ms if loop else wallpaper.get_playback_length()
                if current is None or length <= 0:
                    if length <= 0:
                        self._realign.discard(screen_id)
                    # 尚未取得片長或進度時, 就緒通知可立即補查
                    if not verify_only:
                        self._verify_after[screen_id] = now_ms
                    continue

                self._realign.discard(screen_id)
                expected = timeline.elapsed(now_ms) % length
                # 被修剪的片尾不能當成片頭, 提前循環與片長變更也不套用容許誤差
                if not force and (loop is None or current < length):
                    difference = abs(expected - current) % length
                    if min(difference, length - difference) <= self._sync_tolerance_ms:
                        continue

                # 剛載入時 VLC 可能暫時無法定位, 不論是否接受要求都只補查一次
                wallpaper.seek_time(expected)
                if not verify_only or force:
                    self._verify_after[screen_id] = big_ben() + VERIFY_DELAY_MS
            except Exception:
                logger.exception("校正播放進度失敗 - %s", screen_id)


    def check_auto_pause(self, wallpaper: GroupWallpaper, *, from_timer: bool = False) -> bool:

        if self.is_exiting or self.wallpapers.get(wallpaper.screen_id) is not wallpaper:
            return False

        members = self._online_members(wallpaper.screen_id)
        if not members or (from_timer and members[0] is not wallpaper):
            return True

        if self._update_auto_pause(members):
            logger.info("自動暫停 - %s", members[0].play_state)
            self._align(members)
        elif from_timer and self._verify_after:
            self._align(members, verify_only=True)

        return True


    def shutdown(self) -> None:

        self.is_exiting = True
        self._loop_timer.stop()
        self._loops.clear()
        self._realign.clear()
        self.config_store.media.save()
        self._pending.clear()
        self._timelines.clear()
        self._verify_after.clear()
