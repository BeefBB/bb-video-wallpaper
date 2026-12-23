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

from playback import PlaybackCommand, PlaybackState, PlaybackTarget, update_auto_pause
from thumbnails import SUPPORTED_VIDEO_EXTENSIONS

if TYPE_CHECKING:
    from config import ConfigStore


logger = logging.getLogger(__name__)


class GroupWallpaper(PlaybackTarget, Protocol):

    def set_play_media(self, path: Path, config: dict, /, *, state: PlaybackState | None = None) -> None: ...

    def clear_media(self) -> None: ...

    def get_playback_time(self) -> int | None: ...

    def get_playback_length(self) -> int: ...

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
        sync_tolerance_ms: int = 500,
    ) -> None:

        self.wallpapers = wallpapers
        self.config_store = config_store
        self.groups = groups
        self._sync_tolerance_ms = sync_tolerance_ms
        # 重掛期間只保留最新的選擇, 待輸出恢復後補套
        self._pending: dict[str, _Selection] = {}
        # 尚未對齊的新成員不能當作基準, True 表示下次計時器觸發時再確認一次
        self._joining: dict[str, bool] = {}
        self.is_exiting = False


    def online_groups(self) -> tuple[tuple[str, ...], ...]:

        if self.is_exiting:
            return ()

        return self.groups.online(self.wallpapers)


    def _online_members(self, screen_id: str) -> tuple[GroupWallpaper, ...]:

        return tuple(w for key, w in self.wallpapers.items() if not w.is_exiting and self.groups.together(key, screen_id))


    def _selection(self, wallpaper: GroupWallpaper) -> _Selection:

        return self._pending.get(wallpaper.screen_id) or _Selection(wallpaper.current_media, wallpaper.playback_state)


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
        else:
            if selection.from_start:
                wallpaper.rewind_video()
            wallpaper.apply_playback_state(selection.state, force=force)

        self._pending.pop(screen_id, None)


    def _remember(self, screen_id: str, media_path: str | None, command: PlaybackCommand) -> None:

        media = self.config_store.media
        for member in self.groups.members(screen_id):
            media.set_wallpaper(member, media_path)
            media.playback_states[member] = command


    def add_screen(
        self, wallpaper: GroupWallpaper, config: dict, first_media: Callable[[], Path | None], *, startup: bool
    ) -> None:
        """
        回到已有在線成員的群組時, 直接載入群組目前的桌布, 避免短暫播放舊紀錄
        """

        screen_id = wallpaper.screen_id
        peers = [w for w in self._online_members(screen_id) if w is not wallpaper]
        changes = self.config_store.media
        if peers:
            selection = self._selection(peers[0])
            if not startup:
                self._joining[screen_id] = True
        else:
            saved = config["screenWallpapers"] | changes.wallpapers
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

        try:
            media_path = self.config_store.relative_media_path(selection.path) if selection.path else None
            self._apply(wallpaper, selection, config)
        except Exception:
            if peers:
                self._pending[screen_id] = selection
            logger.exception("載入初始桌布失敗 - %s - %s", screen_id, selection.path)
        else:
            if selection.path is not None:
                if screen_id not in config["screenWallpapers"] or peers:
                    changes.set_wallpaper(screen_id, media_path)
                if not peers and not config["restorePlaybackState"]:
                    for member in self.groups.members(screen_id):
                        changes.playback_states[member] = "play"
                elif peers or screen_id not in config["screenWallpapers"]:
                    changes.playback_states[screen_id] = wallpaper.playback_state.requested_state
                logger.info("初始桌布 - %s", selection.path)

        if not startup:
            self._refresh(screen_id)


    def remove_screen(self, screen_id: str) -> None:
        """
        只移除本次連線的工作, 離線成員仍保存原群組
        """

        self._pending.pop(screen_id, None)
        self._joining.pop(screen_id, None)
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
        self._joining.pop(screen_id, None)
        self._joining[screen_id] = True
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

        self._joining.pop(screen_id, None)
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
            for member in group:
                self._joining.pop(member, None)
            self._remember(group[0], media_path, "play")
            self._refresh(group[0])
            selected = True

        return selected


    def command(self, command: PlaybackCommand, screen_id: str | None = None, *, from_start: bool = False) -> None:
        """
        套用手動播放要求, 全部暫停時略過圖片與已停止的影片
        """

        from_start = command == "play" and from_start
        restarted_groups: list[str] = []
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

            for member in group:
                if command == "stop" or from_start:
                    self._joining.pop(member, None)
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
            if from_start:
                restarted_groups.append(group[0])
            else:
                self._refresh(group[0])

        # 先送完所有歸零要求再偵測遮蔽, 避免立即用 VLC 尚未更新的舊進度校正
        for member in restarted_groups:
            self._update_auto_pause(self._online_members(member))

        self.config_store.media.save()
        logger.info("手動播放狀態 - %s - %s", screen_id or "全部", "從頭播放" if from_start else command)


    def on_ready(self, wallpaper: GroupWallpaper, *, reattached: bool = False) -> None:
        """
        重新連線後忽略舊物件留在 Qt 佇列中的通知
        """

        if self.is_exiting or self.wallpapers.get(wallpaper.screen_id) is not wallpaper:
            return

        if reattached:
            # 剛恢復的進度可能已過時, 優先對齊仍在播放的成員
            self._joining[wallpaper.screen_id] = True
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
                if selection.reload_media or wallpaper.current_media != selection.path:
                    self._joining[wallpaper.screen_id] = True
                self._apply(wallpaper, selection)
            except Exception:
                logger.exception("補套群組桌布失敗 - %s", wallpaper.screen_id)

        self._update_auto_pause(members)
        self._align(members)


    def _refresh(self, screen_id: str) -> None:

        if self.is_exiting:
            return

        members = self._online_members(screen_id)
        self._update_auto_pause(members)
        self._align(members)


    def _update_auto_pause(self, members: tuple[GroupWallpaper, ...]) -> bool:

        if any(w.screen_id in self._pending for w in members):
            return False
        try:
            return update_auto_pause(members)
        except Exception:
            logger.exception("檢查群組自動暫停失敗")
            return False


    def _align(self, members: tuple[GroupWallpaper, ...], *, verify: bool = False) -> None:
        """
        優先使用原有成員中第一個可讀取的進度, 校正時考慮影片循環
        """

        if len(members) < 2:
            for member in members:
                self._joining.pop(member.screen_id, None)
            return

        positions: dict[str, int] = {}
        for wallpaper in members:
            if (
                wallpaper.is_recreating or wallpaper.screen_id in self._pending or
                wallpaper.is_image() or wallpaper.play_state == "stop"
            ):
                continue
            try:
                position = wallpaper.get_playback_time()
                if position is not None:
                    positions[wallpaper.screen_id] = position
            except Exception:
                logger.exception("取得播放進度失敗 - %s", wallpaper.screen_id)

        if len(positions) < 2:
            return

        reference = next((key for key in positions if key not in self._joining), None)
        if reference is None:
            # 原有成員都無法讀取時, 優先使用較早加入的成員
            reference = next(key for key in self._joining if key in positions)
        source = self.wallpapers[reference]
        position = positions[reference]
        try:
            length = source.get_playback_length()
        except Exception:
            logger.exception("取得影片長度失敗 - %s", reference)
            return

        for screen_id, current in positions.items():
            target = self.wallpapers[screen_id]
            if target is source or source.current_media != target.current_media:
                continue

            difference = abs(position - current)
            if length > 0 and difference <= length:
                difference = min(difference, length - difference)

            if difference <= self._sync_tolerance_ms:
                self._joining.pop(screen_id, None)
                continue

            try:
                if target.seek_time(position) and screen_id in self._joining:
                    self._joining[screen_id] = not verify
            except Exception:
                logger.exception("校正播放進度失敗 - %s", target.screen_id)


    def check_auto_pause(self, wallpaper: GroupWallpaper, *, from_timer: bool = False) -> bool:

        if self.is_exiting or self.wallpapers.get(wallpaper.screen_id) is not wallpaper:
            return False

        members = self._online_members(wallpaper.screen_id)
        if not members or (from_timer and members[0] is not wallpaper):
            return True

        verify = from_timer and any(self._joining.get(w.screen_id) for w in members)
        if verify:
            for member in members:
                if member.screen_id in self._joining:
                    self._joining[member.screen_id] = False

        if self._update_auto_pause(members):
            logger.info("自動暫停 - %s", members[0].play_state)
            self._align(members)
        elif verify:
            self._align(members, verify=True)

        return True


    def shutdown(self) -> None:

        self.is_exiting = True
        self.config_store.media.save()
        self._pending.clear()
        self._joining.clear()
