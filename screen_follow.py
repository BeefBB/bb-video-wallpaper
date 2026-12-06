"""
螢幕跟隨關係與播放同步
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypeGuard, cast

from playback import PlaybackState, PlaybackTarget, update_auto_pause

if TYPE_CHECKING:
    from config import ConfigStore


logger = logging.getLogger(__name__)

class FollowWallpaper(PlaybackTarget, Protocol):

    def set_play_media(self, path: Path, config: dict, /, *, state: PlaybackState | None = None) -> None: ...

    def get_playback_time(self) -> int | None: ...

    def get_playback_length(self) -> int: ...

    def seek_time(self, position: int) -> bool: ...


class AutoPauseHandler(Protocol):
    """
    依跟隨關係檢查自動暫停狀態
    """

    def __call__(self, wallpaper: FollowWallpaper, *, from_timer: bool = False) -> bool: ...


def valid_screen_id(value: object) -> TypeGuard[str]:

    return isinstance(value, str) and bool(value.strip()) and "\0" not in value


class FollowGraph:
    """
    以跟隨者識別查找直接來源
    """

    def __init__(self, sources: object = None) -> None:

        self._sources: dict[str, str] = self.normalize(sources)


    @staticmethod
    def normalize(raw: object) -> dict[str, str]:
        """
        略過無效識別, 並移除循環內的關係
        """

        if not isinstance(raw, dict):
            return {}

        entries = cast(dict[object, object], raw)
        sources: dict[str, str] = {
            follower: source for follower, source in entries.items()
            if valid_screen_id(follower) and valid_screen_id(source) and follower != source
        }
        visited: set[str] = set()
        cyclic: set[str] = set()

        for start in sources:
            path: list[str] = []
            positions: dict[str, int] = {}
            screen_id = start

            while screen_id in sources and screen_id not in visited:
                if screen_id in positions:
                    cyclic.update(path[positions[screen_id]:])
                    break

                positions[screen_id] = len(path)
                path.append(screen_id)
                screen_id = sources[screen_id]

            visited.update(path)

        return {follower: source for follower, source in sources.items() if follower not in cyclic}


    @property
    def sources(self) -> dict[str, str]:

        return self._sources.copy()


    def root(self, screen_id: str) -> str:

        while screen_id in self._sources:
            screen_id = self._sources[screen_id]

        return screen_id


    def subtree(self, screen_id: str) -> tuple[str, ...]:
        """
        依來源先於跟隨者的順序取得子群組, 包含指定螢幕
        """

        result = [screen_id]

        for source in result:
            result.extend(follower for follower, parent in self._sources.items() if parent == source)

        return tuple(result)


    def can_follow(self, follower: str, source: str) -> bool:

        return (
            valid_screen_id(follower) and valid_screen_id(source) and
            follower != source and source not in self.subtree(follower)
        )


    def follow(self, follower: str, source: str) -> None:

        if not self.can_follow(follower, source):
            raise ValueError("跟隨關係不能形成循環")

        self._sources[follower] = source


    def detach(self, screen_id: str) -> bool:

        return self._sources.pop(screen_id, None) is not None


    def remove_screen(self, screen_id: str, screen_ids: Iterable[str]) -> bool:
        """
        移除在線螢幕指向指定來源的關係
        """

        available = set(screen_ids)
        removed = [
            follower for follower, source in self._sources.items()
            if follower in available and source == screen_id
        ]

        for follower in removed:
            del self._sources[follower]

        return bool(removed)


    def retain_screens(self, screen_ids: Iterable[str]) -> None:
        """
        移除在線螢幕指向離線來源的關係
        """

        available = set(screen_ids)
        self._sources = {
            follower: source for follower, source in self._sources.items()
            if follower not in available or source in available
        }


class FollowController:
    """
    依跟隨關係套用來源的媒體, 狀態與進度
    """

    def __init__(
        self,
        wallpapers: Mapping[str, FollowWallpaper],
        config_store: ConfigStore,
        *,
        sync_tolerance_ms: int | None = None,
    ) -> None:

        self.wallpapers = wallpapers
        self.config_store = config_store
        self._sync_tolerance_ms = 500 if sync_tolerance_ms is None else sync_tolerance_ms
        self.graph = FollowGraph()
        self._pending_selection: set[str] = set()
        self.is_exiting = False


    def restore(self, sources: object) -> None:
        """
        還原跟隨關係, 標記需從設定移除的關係並同步群組
        """

        if self.is_exiting:
            return

        self.graph = FollowGraph(sources)
        self.graph.retain_screens(self.wallpapers)

        if isinstance(sources, dict):
            for follower in sources.keys() - self.graph.sources.keys():
                self.config_store.media.follows[follower] = None

        # 來源離線或沒有媒體時, 先套用本機狀態, 再同步仍跟隨它的螢幕
        for screen_id, wallpaper in self.wallpapers.items():
            source = self.wallpapers[self.graph.root(screen_id)]
            if wallpaper.is_recreating or (wallpaper is not source and source.current_media is not None):
                continue
            try:
                wallpaper.apply_playback_state()
            except Exception:
                logger.exception("套用螢幕初始播放狀態失敗 - %s", screen_id)

        self._pending_selection.update(self.graph.sources)
        self.synchronize()


    def can_follow(self, follower: str, source: str) -> bool:

        target = self.wallpapers.get(follower)
        origin = self.wallpapers.get(source)

        return bool(
            not self.is_exiting and target is not None and origin is not None and
            not target.is_exiting and not origin.is_exiting and origin.current_media and
            self.graph.can_follow(follower, source)
        )


    def follow(self, follower: str, source: str) -> bool:
        """
        建立跟隨關係後同步來源群組, 並重新檢查群組的自動暫停狀態
        """

        if not self.can_follow(follower, source):
            return False

        self.graph.follow(follower, source)
        self.config_store.media.follows[follower] = source
        self._pending_selection.update(self.graph.subtree(follower))

        self.synchronize(source, remember_playback=True)
        self.check_auto_pause(self.wallpapers[source])

        return True


    def detach(self, screen_id: str) -> None:

        if self.is_exiting:
            return

        if self.graph.detach(screen_id):
            self.config_store.media.follows[screen_id] = None

        self._pending_selection.intersection_update(self.graph.sources)


    def media_selected(self, screen_ids: list[str], media_path: str, config: dict) -> None:
        """
        先解除直接選取螢幕的跟隨, 再同步各自的子螢幕
        """

        for screen_id in screen_ids:
            self.config_store.media.set_wallpaper(screen_id, media_path)
            self.graph.detach(screen_id)
            self.config_store.media.follows[screen_id] = None
            self._pending_selection.discard(screen_id)

        for screen_id in screen_ids:
            self._synchronize_group(screen_id, config, selected_path=media_path, remember_playback=True)


    def remove_screen(self, screen_id: str) -> None:
        """
        解除在線螢幕對已移除來源的跟隨, 保存變更並清理待同步的選取紀錄
        """

        if self.is_exiting:
            return

        before = self.graph.sources
        if self.graph.remove_screen(screen_id, self.wallpapers):
            for follower in before.keys() - self.graph.sources.keys():
                self.config_store.media.follows[follower] = None
            self.config_store.media.save()

        self._pending_selection.intersection_update(self.graph.sources)


    def on_ready(self, wallpaper: FollowWallpaper) -> None:
        """
        只處理登錄表中仍指向同一桌布物件的通知
        """

        screen_id = wallpaper.screen_id
        if not self.is_exiting and self.wallpapers.get(screen_id) is wallpaper:
            self.synchronize(screen_id)


    def synchronize(self, screen_id: str | None = None, *, remember_playback: bool = False) -> None:
        """
        在 Qt 主執行緒連續套用群組
        """

        if self.is_exiting:
            return

        roots = (
            (self.graph.root(screen_id),) if screen_id is not None else
            tuple(dict.fromkeys(self.graph.root(follower) for follower in self.graph.sources))
        )

        config = None
        for root in roots:
            config = self._synchronize_group(root, config, remember_playback=remember_playback)
        self.config_store.media.save(config)


    def _synchronize_group(
        self, root: str, config: dict | None, *, selected_path: str | None = None, remember_playback: bool = False
    ) -> dict | None:
        """
        將來源媒體與播放狀態套用至跟隨者, 重掛時延後套用
        比對影片進度時考慮循環播放, 差距超過容許值才調整
        """

        source = self.wallpapers.get(root)
        followers = self.graph.subtree(root)[1:]

        if (
            source is None or source.is_exiting or
            source.current_media is None or not followers
        ):
            return config

        source_media = source.current_media
        media_path = selected_path

        for screen_id in followers:
            target = self.wallpapers.get(screen_id)

            if target is None or target.is_exiting:
                continue

            try:
                changed_media = target.current_media != source_media
                deferred = source.is_recreating or target.is_recreating
                previous_request = target.playback_state.requested_state

                if not deferred:
                    if changed_media:
                        if config is None:
                            config = self.config_store.load(for_update=True)
                        target.set_play_media(source_media, config, state=source.playback_state)
                    else:
                        target.apply_playback_state(source.playback_state)

                requested = source.playback_state.requested_state
                if remember_playback or (not deferred and previous_request != requested):
                    self.config_store.media.playback_states[screen_id] = requested

                # 重掛只延後播放, 已選的桌布仍屬於這一次操作
                if selected_path is not None or screen_id in self._pending_selection or (changed_media and not deferred):
                    if media_path is None:
                        media_path = self.config_store.relative_media_path(source_media)
                    self.config_store.media.set_wallpaper(screen_id, media_path)
                    self._pending_selection.discard(screen_id)

                if deferred or source.is_image() or source.play_state == "stop":
                    continue

                source_time = source.get_playback_time()
                target_time = target.get_playback_time()

                if source_time is None or target_time is None:
                    continue

                difference = abs(source_time - target_time)
                length = source.get_playback_length()

                if length > 0 and difference <= length:
                    difference = min(difference, length - difference)

                if difference > self._sync_tolerance_ms:
                    target.seek_time(source_time)

            except Exception:
                logger.exception("同步跟隨螢幕失敗 - %s -> %s", screen_id, root)

        return config


    def check_auto_pause(self, wallpaper: FollowWallpaper, *, from_timer: bool = False) -> bool:
        """
        檢查指定桌布所在群組, 未登錄的桌布交回呼叫端處理
        """

        if self.is_exiting or self.wallpapers.get(wallpaper.screen_id) is not wallpaper:
            return False

        root = self.graph.root(wallpaper.screen_id)
        # 跟隨者的計時通知不重複掃描同一群組
        if from_timer and wallpaper.screen_id != root:
            return True

        members = [self.wallpapers[screen_id] for screen_id in self.graph.subtree(root) if screen_id in self.wallpapers]
        if update_auto_pause(members):
            logger.info("自動暫停 - %s", members[0].play_state)
            self.synchronize(root)

        return True


    def shutdown(self) -> None:

        self.is_exiting = True
        self.config_store.media.save()
        self._pending_selection.clear()
