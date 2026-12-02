"""
螢幕跟隨關係與播放同步
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, TypeGuard, cast

from playback import PlaybackTarget, update_auto_pause

if TYPE_CHECKING:
    from config import ConfigStore, ConfigUpdate


logger = logging.getLogger(__name__)

class FollowWallpaper(PlaybackTarget, Protocol):

    def set_play_media(self, path: Path, config: dict, /) -> None: ...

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
        # 解除跟隨未存檔時, 記住同一次要補存的跟隨螢幕
        self._pending_detachments: dict[str, set[str]] = {}
        self.is_exiting = False


    def restore(self, sources: object) -> bool:

        if self.is_exiting:
            return True

        self.graph = FollowGraph(sources)
        self.graph.retain_screens(self.wallpapers)

        update = self.config_store.begin_update()
        retained = self.graph.sources
        if isinstance(sources, dict):
            for screen_id in sources.keys() - retained.keys():
                update.set_follow(screen_id, None)
        self._pending_selection.update(retained)
        return self._synchronize_roots((self.graph.root(follower) for follower in retained), update)


    def can_follow(self, follower: str, source: str) -> bool:

        target = self.wallpapers.get(follower)
        origin = self.wallpapers.get(source)

        return bool(
            not self.is_exiting and target is not None and origin is not None and
            not target.is_exiting and not origin.is_exiting and origin.current_media and
            self.graph.can_follow(follower, source)
        )


    def follow(self, follower: str, source: str) -> bool | None:
        """
        未套用時回傳 None, 已套用時回傳設定保存結果
        """

        if not self.can_follow(follower, source):
            return None

        update = self.config_store.begin_update()
        try:
            saved_graph = FollowGraph(update.config["screenFollows"])
        except OSError:
            return None
        if not saved_graph.can_follow(follower, source):
            logger.warning("設定檔的跟隨關係會形成循環 - %s -> %s", follower, source)
            return None
        self.graph.follow(follower, source)
        self._pending_detachments.pop(follower, None)
        self._pending_selection.update(self.graph.subtree(follower))
        update.set_follow(follower, source)
        saved = self._synchronize_roots((self.graph.root(source),), update)
        self.check_auto_pause(self.wallpapers[source])

        return saved


    def remove_screen(self, screen_id: str) -> None:

        if self.is_exiting:
            return

        previous = self.graph.sources
        if self.graph.remove_screen(screen_id, self.wallpapers):
            update = self.config_store.begin_update()
            for follower in previous.keys() - self.graph.sources.keys():
                update.set_follow(follower, None)
            update.save()

        self._pending_selection.intersection_update(self.graph.sources)


    def on_ready(self, wallpaper: FollowWallpaper) -> None:
        """
        只處理登錄表中仍指向同一桌布物件的通知
        """

        screen_id = wallpaper.screen_id
        if not self.is_exiting and self.wallpapers.get(screen_id) is wallpaper:
            self.synchronize(screen_id)


    def synchronize(self, screen_id: str | None = None, *, detach: bool = False) -> bool:
        """
        在 Qt 主執行緒連續套用群組
        """

        if self.is_exiting:
            return True

        update = self.config_store.begin_update()
        if detach and screen_id is not None:
            if self.graph.detach(screen_id):
                self._pending_selection.discard(screen_id)
                self._pending_detachments[screen_id] = set()
            retry_followers = self._pending_detachments.get(screen_id)
            if retry_followers is not None:
                update.set_follow(screen_id, None)
                saved = self._synchronize_roots((screen_id,), update, retry_followers=retry_followers)
                if saved:
                    del self._pending_detachments[screen_id]
                return saved

        roots = (
            (self.graph.root(screen_id),) if screen_id is not None else
            (self.graph.root(follower) for follower in self.graph.sources)
        )
        return self._synchronize_roots(roots, update)


    def synchronize_selection(self, screen_ids: Iterable[str], update: ConfigUpdate) -> bool:
        """
        手動選擇桌布時, 即使跟隨者已播放相同媒體也一併保存
        """

        roots = tuple(screen_ids)
        for screen_id in roots:
            self._pending_detachments.pop(screen_id, None)
            self.graph.detach(screen_id)
            update.set_follow(screen_id, None)
            self._pending_selection.discard(screen_id)
        for root in roots:
            self._pending_selection.update(self.graph.subtree(root)[1:])
        return self._synchronize_roots(roots, update)


    def _synchronize_roots(
        self, roots: Iterable[str], update: ConfigUpdate, *, retry_followers: set[str] | None = None
    ) -> bool:

        synchronized: set[str] = set()
        # 已含最近紀錄或跟隨關係時需整筆重試, 避免下一輪只補寫其中的跟隨者
        retry_wallpapers = not update.changed
        try:
            for root in dict.fromkeys(roots):
                self._synchronize_group(root, update, synchronized, retry_followers)

            saved = update.save()
        except OSError:
            saved = False

        if not saved and retry_followers is not None:
            retry_followers.update(synchronized)
        if saved or not retry_wallpapers:
            self._pending_selection.difference_update(synchronized)
        return saved


    def _synchronize_group(
        self, root: str, update: ConfigUpdate, synchronized: set[str], retry_followers: set[str] | None
    ) -> None:

        source = self.wallpapers.get(root)
        followers = self.graph.subtree(root)[1:]

        if (
            source is None or source.is_exiting or source.is_recreating or
            source.current_media is None or not followers
        ):
            return

        source_media = source.current_media

        for screen_id in followers:
            target = self.wallpapers.get(screen_id)

            if target is None or target.is_exiting or target.is_recreating:
                continue

            config = None
            if target.current_media != source_media:
                self._pending_selection.add(screen_id)
                config = update.config

            try:
                if config is not None:
                    target.set_play_media(source_media, config)

                target.apply_playback_state(source.playback_state)

                if screen_id in self._pending_selection or (retry_followers is not None and screen_id in retry_followers):
                    update.remember_wallpaper(screen_id, source_media)
                    synchronized.add(screen_id)

                if source.is_image() or source.play_state == "stop":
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
        self._pending_selection.clear()
        self._pending_detachments.clear()
