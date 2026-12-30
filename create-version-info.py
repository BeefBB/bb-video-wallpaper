import re
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VarFileInfo,
    VarStruct,
    VSVersionInfo,
)

project_dir = Path(__file__).parent
version = (project_dir / "version.txt").read_text(encoding="utf-8").strip()

# Windows 數字版本使用四段整數, 文字版本保留字母後綴
match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)[a-zA-Z]*", version)
if not match:
    raise SystemExit(f"Invalid version in version.txt: {version!r}")

major, minor, patch = map(int, match.groups())
numeric_version = (major, minor, patch, 0)
if max(numeric_version) > 65535:
    raise SystemExit("Each version number must be between 0 and 65535.")

app_name = "BB Video Wallpaper"
string_table = StringTable(
    "040904B0",
    [
        StringStruct("FileDescription", app_name),
        StringStruct("FileVersion", version),
        StringStruct("ProductName", app_name),
        StringStruct("ProductVersion", version),
        StringStruct("CompanyName", "BeefBB"),
        StringStruct("LegalCopyright", "Copyright (c) 2026 BeefBB"),
        StringStruct("OriginalFilename", f"{app_name}.exe"),
    ],
)
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numeric_version, prodvers=numeric_version),
    kids=[
        StringFileInfo([string_table]),
        VarFileInfo([VarStruct("Translation", [0x0409, 1200])]),
    ],
)

output = project_dir / "build" / "version-info.txt"
output.parent.mkdir(exist_ok=True)
output.write_text(str(version_info), encoding="utf-8")
