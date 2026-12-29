"""
設定檔驗證, 讀寫與語言載入
路徑由主程式提供
"""

import json
import locale
import logging
import os
import re
from configparser import ConfigParser, Error as ConfigParserError
from datetime import datetime
from pathlib import Path
from shutil import copyfileobj

from playback import PlaybackCommand
from screen_groups import valid_screen_id
from thumbnails import get_ray_mode


logger = logging.getLogger(__name__)


# QTimer 與 QPropertyAnimation 的毫秒參數使用 32 位元有號整數
QT_INT_MAX = 2**31 - 1

CONFIG_DEFAULTS = {
    "restorePlaybackState": True,
    "trimSmallLengthDifferences": False,
    "autoPauseIfFullscreen": True,
    "autoPauseIfScreenOff": True,
    "autoPauseIfOnBattery": False,
}

CONFIG_KEY_ORDER = (
    # 介面
    "language",
    "fontSize",
    # 桌布顯示
    "screenWallpapers",
    "scalingMode",
    "backgroundColor",
    # 螢幕群組
    "screenGroups",
    # 播放
    "hardwareDecoding",
    "restorePlaybackState",
    "screenPlaybackStates",
    "playbackSyncIntervalMs",
    "playbackSyncToleranceMs",
    "trimSmallLengthDifferences",
    "lengthTrimThresholdMs",
    # 自動暫停
    "autoPauseIfFullscreen",
    "fullscreenDetectionDelayMs",
    "autoPauseIfScreenOff",
    "autoPauseIfOnBattery",
    "autoPauseCheckIntervalMs",
    # 預覽
    "previewSize",
    "previewDelayMs",
    "previewResetDelayMs",
    "previewAnimationDurationMs",
    # 媒體選單
    "mediaPageSize",
    "recentDisplayCount",
    "recentVideo",
    # 匯入
    "maxBatchImportKiB",
)
SYNC_KEY_RENAMES = {
    "followSyncIntervalMs": "playbackSyncIntervalMs",
    "followSyncToleranceMs": "playbackSyncToleranceMs",
}
CONFIG_KEYS = set(CONFIG_KEY_ORDER) | set(SYNC_KEY_RENAMES)

SUPPORTED_LANGUAGES = {
    "繁體中文": "zh-TW",
    "简体中文": "zh-CN",
    "日本語": "ja-JP",
    "한국어": "ko-KR",
    "English": "en-US",
}


def get_scaling_mode(config: dict, media_path: str, orientation: str) -> str:
    """
    優先使用目前方向, 再沿用另一方向, 沒有紀錄時填滿
    """

    modes = config.get("scalingMode", {}).get(media_path, {})
    return modes.get(orientation, next(iter(modes.values()), "fill"))


def _punctuation_candidates(text: str, position: int) -> set[str]:
    """
    在錯誤, 未閉合括號與巢狀設定欄位附近嘗試修改, 不更動字串內的內容
    """

    punctuation = ",:{}[]"
    positions = {position}
    previous = position - 1

    while previous >= 0 and text[previous] in " \t\r\n":
        previous -= 1

    if previous >= 0 and text[previous] in punctuation:
        positions.add(previous)

    edit_positions = set()
    in_string = False
    escaped = False
    openings: list[int] = []
    field_pattern = re.compile(r'\s*"([^"\\]*)"\s*:')

    # 多掃描一個位置, 讓檔尾也能補入括號
    for index, char in enumerate(text + " "):

        # 解析錯誤可能出現在多餘起始括號之後, 也嘗試修改當時尚未閉合的括號
        if index == position and not in_string:
            edit_positions.update(openings)

        # 已知設定欄位出現在巢狀物件時, 也嘗試在它前面補上結尾括號
        if not in_string and char == "," and len(openings) > 1:
            field = field_pattern.match(text, index + 1)
            if field and field[1] in CONFIG_KEYS:
                edit_positions.add(index)

        if index in positions and not in_string:
            edit_positions.add(index)

        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False

        elif char == '"':
            in_string = True

        elif char in "{[":
            openings.append(index)

        elif char in "}]" and openings:
            openings.pop()

    candidates = set()

    for index in edit_positions:
        prefix, suffix = text[:index], text[index:]

        for mark in punctuation:
            candidates.add(prefix + mark + suffix)

        if suffix and suffix[0] in punctuation:
            candidates.add(prefix + suffix[1:])
            for mark in punctuation:
                candidates.add(prefix + mark + suffix[1:])

    return candidates


class ConfigStore:
    """
    管理設定與語言檔
    """

    def __init__(self, config_path: Path, media_dir: Path, lang_dir: Path) -> None:

        self.config_path = config_path
        self.media_dir = media_dir
        self.lang_dir = lang_dir
        self.media = MediaChanges(self)


    def _read_config(self):
        """
        最多修復兩個標點, 依驗證異常數與修改數選擇唯一結果
        """

        with open(self.config_path, "r", encoding="utf-8-sig") as f:
            text = f.read()

        try:
            return json.loads(text)

        except json.JSONDecodeError as error:
            original_error = error

        if not text.strip():
            raise original_error

        def unique_object(pairs):
            config = dict(pairs)
            if len(config) != len(pairs):
                raise ValueError("修復結果包含重複欄位")
            return config

        pending = [(text, original_error)]
        seen = {text}
        repaired = {}
        tokens = r'"(?:\\.|[^"\\])*"|[^"\s,:{}\[\]]+'
        original_tokens = re.findall(tokens, text)

        for count in range(1, 3):
            next_pending = []

            for source, error in pending:
                for candidate in _punctuation_candidates(source, error.pos):
                    if candidate in seen:
                        continue
                    seen.add(candidate)

                    try:
                        config = json.loads(candidate, object_pairs_hook=unique_object)

                    except json.JSONDecodeError as candidate_error:
                        if count == 1:
                            next_pending.append((candidate, candidate_error))
                        continue

                    except ValueError:
                        continue

                    if not isinstance(config, dict):
                        continue

                    # 保留字串與原始值的邊界, 避免刪除標點後將 1,2 合併為 12
                    if re.findall(tokens, candidate) != original_tokens:
                        continue

                    key = json.dumps(config, ensure_ascii=False, sort_keys=True)
                    if key not in repaired:
                        _, issues = self.validate(config, log_issues=False)
                        repaired[key] = ((len(issues), count), config)

            # 第一輪沒有零異常的結果時, 再嘗試修改兩個標點
            if count == 1 and any(score == (0, 1) for score, _ in repaired.values()):
                break

            pending = next_pending

        if repaired:
            best_score = min(result[0] for result in repaired.values())
            best = [result for result in repaired.values() if result[0] == best_score]

            if len(best) == 1:
                score, config = best[0]
                logger.warning(
                    "設定檔已在記憶體修復 %s 個標點, 驗證異常 %s 處",
                    score[1], score[0]
                )
                return config

        raise original_error


    def _normalize_media_path(self, value) -> str | None:
        """
        檢查並標準化媒體資料夾內的相對路徑, 不允許絕對路徑或跳出資料夾的路徑
        失敗時回傳 None
        """

        if not isinstance(value, str) or not value or "\0" in value:
            return None

        try:
            path = Path(value)

            if path.drive or path.root or not path.parts or ".." in path.parts:
                return None

            media_root = self.media_dir.resolve()

            if not (media_root / path).resolve().is_relative_to(media_root):
                return None

        except (OSError, ValueError, RuntimeError):
            return None

        return path.as_posix()


    def relative_media_path(self, path: Path) -> str:
        """
        將媒體路徑轉為可保存的相對路徑, 無效時拒絕保存
        """

        media_path = self._normalize_media_path(path.relative_to(self.media_dir).as_posix())

        if media_path is None:
            raise ValueError("桌布路徑必須位於媒體資料夾內")

        return media_path


    def validate(self, raw, *, log_issues: bool = True) -> tuple[dict, list[str]]:
        """
        回傳修正後設定與異常清單
        """

        issues: list[str] = []

        def report(message: str, *args) -> None:
            issues.append(message % args if args else message)
            if log_issues:
                logger.warning(message, *args)

        if not isinstance(raw, dict):
            report("設定檔最外層必須是物件, 使用預設設定")
            raw = {}

        config = raw.copy()
        # 舊版的單向跟隨關係無法代表使用者同意雙向控制
        config.pop("screenFollows", None)
        config.pop("followRestoreDelayMs", None)
        for old_key, new_key in SYNC_KEY_RENAMES.items():
            if old_key in config:
                config.setdefault(new_key, config.pop(old_key))

        # 開關選項, 使用布林值
        for key, default in CONFIG_DEFAULTS.items():

            if key not in config:
                config[key] = default

            elif not isinstance(config[key], bool):
                report("設定欄位 %s 型別錯誤, 使用預設值", key)
                config[key] = default

        hardware_decoding = config.get("hardwareDecoding", "any")
        if not isinstance(hardware_decoding, str) or hardware_decoding not in ("any", "d3d11va", "dxva2", "none"):
            report("設定欄位 hardwareDecoding 無效, 使用自動")
            hardware_decoding = "any"
        config["hardwareDecoding"] = hardware_decoding

        # 字體大小, 使用整數 pt, 限制在 6 到 48
        font_size = config.get("fontSize", 11)
        if type(font_size) is not int:
            report("設定欄位 fontSize 無效, 使用預設值")
            font_size = 11
        elif not 6 <= font_size <= 48:
            report("設定欄位 fontSize 超出 6 到 48, 已限制範圍")
        config["fontSize"] = max(6, min(48, font_size))

        # 最近紀錄顯示筆數, 使用整數, 限制在 0 到 20
        recent_display_count = config.get("recentDisplayCount", 6)
        if type(recent_display_count) is not int:
            report("設定欄位 recentDisplayCount 無效, 使用預設值")
            recent_display_count = 6
        elif not 0 <= recent_display_count <= 20:
            report("設定欄位 recentDisplayCount 超出 0 到 20, 已限制範圍")
        config["recentDisplayCount"] = max(0, min(20, recent_display_count))

        # 預覽大小使用整數, 0 表示禁用, 1 到 5 對應尺寸
        preview_size = config.get("previewSize", 3)
        if type(preview_size) is not int:
            report("設定欄位 previewSize 無效, 使用預設值")
            preview_size = 3
        elif not 0 <= preview_size <= 5:
            report("設定欄位 previewSize 超出 0 到 5, 已限制範圍")
        config["previewSize"] = max(0, min(5, preview_size))

        # 整數設定, 各自限制範圍
        for key, default, minimum, maximum in (
            ("mediaPageSize", 30, 1, 300),
            ("previewDelayMs", 1000, 0, QT_INT_MAX),
            ("previewResetDelayMs", 2000, 0, QT_INT_MAX),
            ("previewAnimationDurationMs", 140, 0, QT_INT_MAX),
            ("fullscreenDetectionDelayMs", 10000, 0, QT_INT_MAX),
            ("autoPauseCheckIntervalMs", 500, 100, QT_INT_MAX),
            ("playbackSyncIntervalMs", 60000, 1000, QT_INT_MAX),
            ("playbackSyncToleranceMs", 250, 0, None),
            ("lengthTrimThresholdMs", 800, 0, None),
        ):
            value = config.get(key, default)
            if type(value) is not int:
                report("設定欄位 %s 無效, 使用預設值", key)
                value = default
            elif value < minimum:
                report("設定欄位 %s 低於 %s, 已限制範圍", key, minimum)
                value = minimum
            elif maximum is not None and value > maximum:
                report("設定欄位 %s 超過 %s, 已限制範圍", key, maximum)
                value = maximum
            config[key] = value

        # 多選匯入總大小上限, 使用正整數 KiB
        max_batch_import_kib = config.get("maxBatchImportKiB", 30 * 1024 * 1024)
        if type(max_batch_import_kib) is not int or max_batch_import_kib <= 0:
            report("設定欄位 maxBatchImportKiB 無效, 使用預設值")
            max_batch_import_kib = 30 * 1024 * 1024
        config["maxBatchImportKiB"] = max_batch_import_kib

        # 順位: 指定語言 > 安裝語言 > 系統語言 > 繁體中文
        if "language" not in config:

            installer_config = ConfigParser(interpolation=None)

            try:
                installer_config.read(
                    self.lang_dir.parent / "install-language.ini",
                    encoding="utf-8-sig"
                )
                language = installer_config.get("Setup", "Language", fallback="")

            except (OSError, UnicodeError, ConfigParserError):
                language = ""

            if language not in SUPPORTED_LANGUAGES.values():

                try:
                    language = str(locale.getdefaultlocale()[0]).replace("_", "-")

                except (ValueError, TypeError):
                    language = "zh-TW"

            if language not in SUPPORTED_LANGUAGES.values():
                language = "zh-TW"

            config["language"] = language

        language = config["language"]
        if (
            not isinstance(language, str) or
            language not in SUPPORTED_LANGUAGES.values()
        ):
            report("設定欄位 language 無效, 使用繁體中文")
            config["language"] = "zh-TW"

        recent = config.get("recentVideo", [])
        normalized_recent = []
        seen = set()

        if isinstance(recent, list):

            for index, media_path in enumerate(recent):

                normalized = self._normalize_media_path(media_path)
                if normalized is None:
                    report("設定欄位 recentVideo[%s] 無效, 已移除", index)
                    continue

                path = Path(normalized)
                if path in seen:
                    report("設定欄位 recentVideo[%s] 重複, 已移除", index)

                elif len(normalized_recent) >= 20:
                    report("設定欄位 recentVideo[%s] 超過 20 筆上限, 已移除", index)

                else:
                    seen.add(path)
                    normalized_recent.append(path.as_posix())

        else:
            report("設定欄位 recentVideo 必須是清單, 使用空清單")

        config["recentVideo"] = normalized_recent

        # 各螢幕的桌布選擇
        screen_wallpapers = config.get("screenWallpapers", {})
        normalized_wallpapers = {}

        if isinstance(screen_wallpapers, dict):
            for screen_id, media_path in screen_wallpapers.items():
                if not valid_screen_id(screen_id):
                    report("設定欄位 screenWallpapers.%s 螢幕識別無效, 已移除", screen_id)
                    continue

                if screen_id in CONFIG_KEYS:
                    report("設定欄位 screenWallpapers.%s 應位於最外層, 已移除", screen_id)
                    continue

                normalized = self._normalize_media_path(media_path)
                if normalized is not None:
                    normalized_wallpapers[screen_id] = normalized
                else:
                    report("設定欄位 screenWallpapers.%s 媒體路徑無效, 已移除", screen_id)

        else:
            report("設定欄位 screenWallpapers 必須是物件, 使用空物件")

        config["screenWallpapers"] = normalized_wallpapers

        playback_states = config.get("screenPlaybackStates", {})
        states = {}
        if isinstance(playback_states, dict):
            for screen_id, state in playback_states.items():
                if (
                    not valid_screen_id(screen_id) or screen_id in CONFIG_KEYS or
                    state not in ("play", "pause", "stop")
                ):
                    report("設定欄位 screenPlaybackStates.%s 無效, 已移除", screen_id)
                    continue
                states[screen_id] = state
        else:
            report("設定欄位 screenPlaybackStates 必須是物件, 使用空物件")
        config["screenPlaybackStates"] = states

        for key in ("scalingMode", "backgroundColor"):
            entries = config.get(key, {})
            normalized_entries = {}

            if not isinstance(entries, dict):
                report("設定欄位 %s 必須是物件, 使用空物件", key)
                entries = {}

            for media_path, value in entries.items():
                normalized = self._normalize_media_path(media_path)
                if normalized is None:
                    report("設定欄位 %s.%s 媒體路徑無效, 已移除", key, media_path)
                    continue

                if key == "scalingMode":
                    if not isinstance(value, dict):
                        report("設定欄位 scalingMode.%s 必須是物件, 已移除", media_path)
                        continue

                    modes = {}
                    for orientation, mode in value.items():
                        if orientation in ("landscape", "portrait") and mode in ("fill", "fit", "stretch"):
                            modes[orientation] = mode
                        else:
                            report("設定欄位 scalingMode.%s.%s 無效, 已移除", media_path, orientation)
                    if modes:
                        normalized_entries[normalized] = modes

                elif value == "blur":
                    normalized_entries[normalized] = value

                elif value in ("ray1", "ray2"):
                    ray_mode = get_ray_mode(Path(normalized), value)
                    if ray_mode is None:
                        report("設定欄位 backgroundColor.%s 的光暈背景僅限圖片, 已移除", media_path)
                    else:
                        normalized_entries[normalized] = ray_mode

                elif isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                    normalized_entries[normalized] = value.lower()

                else:
                    report("設定欄位 backgroundColor.%s 必須是六位色碼, blur, ray1 或 ray2, 已移除", media_path)

            config[key] = normalized_entries

        screen_groups = config.get("screenGroups", {})
        groups = {}
        if isinstance(screen_groups, dict):
            for screen_id, group_id in screen_groups.items():
                if (
                    not valid_screen_id(screen_id) or screen_id in CONFIG_KEYS or
                    not valid_screen_id(group_id)
                ):
                    report("設定欄位 screenGroups.%s 無效, 已移除", screen_id)
                    continue
                groups[screen_id] = group_id
        else:
            report("設定欄位 screenGroups 必須是物件, 使用空物件")
        config["screenGroups"] = groups

        return config, issues


    def load(self, *, repair: bool = True, for_update: bool = False) -> dict:
        """
        讀取並驗證設定, JSON 解析失敗時嘗試修復標點
        內容無法修復或最外層不是物件時使用預設值
        for_update 讓呼叫端將修復後的設定與這次變更一併保存
        存取錯誤向外傳遞
        """

        invalid = False

        try:
            config = self._read_config()

        except FileNotFoundError:
            config = {}

        except ValueError:
            config = {}
            invalid = True
            logger.exception("設定檔內容無法修復, 使用預設設定")

        except OSError:
            logger.exception("讀取 config 時發生錯誤")
            raise

        else:
            invalid = not isinstance(config, dict)

        config, _ = self.validate(config)

        if repair and invalid:

            # 存檔重試時沿用同一份壞檔的備份
            timestamp = datetime.fromtimestamp(self.config_path.stat().st_mtime).strftime("%Y%m%d-%H%M%S-%f")
            backup_path = self.config_path.with_suffix(f".invalid-{timestamp}{self.config_path.suffix}")

            created = False
            try:
                with self.config_path.open("rb") as source, backup_path.open("xb") as backup:
                    created = True
                    copyfileobj(source, backup)
                logger.warning("已備份損壞的設定檔至 %s", backup_path)

            except FileExistsError:
                pass

            except OSError:
                logger.exception("無法備份損壞的設定檔至 %s", backup_path)
                if created:
                    backup_path.unlink(missing_ok=True)
                raise

            # 編輯時讓備份後的原檔保留到整筆變更寫入成功
            if not for_update and not self.media.pending:
                self.save(config)

        return config


    def save(self, config) -> bool:
        """
        先將設定寫入暫存檔再取代原檔, 失敗時清理暫存檔並回傳 False
        """

        temp_path = self.config_path.with_suffix(".tmp")

        try:

            ordered_config = {key: config[key] for key in CONFIG_KEY_ORDER if key in config}
            for key, value in config.items():
                if key not in ordered_config:
                    ordered_config[key] = value

            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(
                    ordered_config,
                    f,
                    indent=2,
                    ensure_ascii=False
                )
                f.flush()
                os.fsync(f.fileno())

            os.replace(temp_path, self.config_path)
            return True

        except Exception:

            try:
                if temp_path.exists():
                    temp_path.unlink()

            except Exception:
                pass

            logger.exception("儲存 config 時發生錯誤")

            return False


    def load_language(self) -> dict:

        language_code = self.load(repair=False)["language"]
        path = self.lang_dir / f"{language_code}.json"
        if not path.is_file():
            path = self.lang_dir / "zh-TW.json"

        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)


class MediaChanges:
    """
    在主執行緒收集桌布選擇與播放狀態的變更, 重試時套用到最新設定
    """

    def __init__(self, store: ConfigStore) -> None:

        self.store = store
        self.wallpapers: dict[str, str | None] = {}
        self.playback_states: dict[str, PlaybackCommand] = {}
        self.groups: dict[str, str | None] = {}
        self.recent: list[str] = []
        self.history_cleared = False


    @property
    def pending(self) -> bool:

        return bool(self.wallpapers or self.playback_states or self.groups or self.recent or self.history_cleared)


    def set_wallpaper(self, screen_id: str, media_path: str | None) -> None:

        if not valid_screen_id(screen_id):
            raise ValueError("無效的螢幕識別")
        self.wallpapers[screen_id] = media_path


    def use_recent(self, media_path: str) -> None:

        key = Path(media_path)
        self.recent = [media_path] + [item for item in self.recent if Path(item) != key][:19]


    def clear_recent(self) -> None:

        self.recent.clear()
        self.history_cleared = True


    def save(self, config: dict | None = None) -> dict | None:
        """
        失敗時保留待寫欄位, 回傳選單可使用的原設定
        """

        if not self.pending:
            return config

        if config is None:
            try:
                config = self.store.load(for_update=True)
            except OSError:
                return None

        updated = config.copy()
        updated["screenPlaybackStates"] = config["screenPlaybackStates"] | self.playback_states
        for key, changes in (("screenGroups", self.groups), ("screenWallpapers", self.wallpapers)):
            entries = config[key].copy()
            for screen_id, value in changes.items():
                if value is None:
                    entries.pop(screen_id, None)
                else:
                    entries[screen_id] = value
            updated[key] = entries

        recent_keys = {Path(item) for item in self.recent}
        previous = [] if self.history_cleared else config["recentVideo"]
        updated["recentVideo"] = (self.recent + [item for item in previous if Path(item) not in recent_keys])[:20]

        # 主動選取或清空時也保存驗證結果, 延後同步遇到相同桌布則略過寫入
        if (self.recent or self.history_cleared or updated != config) and not self.store.save(updated):
            return config

        self.wallpapers.clear()
        self.playback_states.clear()
        self.groups.clear()
        self.recent.clear()
        self.history_cleared = False
        return updated
