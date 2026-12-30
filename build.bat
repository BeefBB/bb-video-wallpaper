@echo off
setlocal

cd /d "%~dp0"

echo [1/6] Check the virtual environment...

if not exist ".venv" (
    echo .venv not found. Creating virtual environment...

    python -m venv .venv
    .venv\Scripts\pip.exe install -r requirements.txt
)

echo.
echo [2/6] Building with PyInstaller...

.venv\Scripts\python.exe create-version-info.py
if errorlevel 1 (
    echo Failed to create EXE version information.
    pause
    exit /b 1
)

.venv\Scripts\pyinstaller.exe --noconfirm --onedir --noconsole --uac-admin ^
 --icon=icon/bb-video-wallpaper.ico ^
 --name="BB Video Wallpaper" ^
 --version-file="build\version-info.txt" ^
 --add-data "icon;icon" ^
 --add-data "version.txt:." ^
 bb-video-wallpaper.py

if errorlevel 1 (
    echo PyInstaller failed.
    pause
    exit /b 1
)

echo.
echo [3/6] Remove Qt translation files...

set "qtTranslations=dist\BB Video Wallpaper\_internal\PySide6\translations\*.qm"
if exist "%qtTranslations%" del /f /q "%qtTranslations%"
if exist "%qtTranslations%" echo Failed to remove Qt translation files.

echo.
echo [4/6] Copying VLC files...

xcopy /E /I /Y "VLC-lite" "dist\BB Video Wallpaper\VLC"
if errorlevel 1 goto copy_failed

echo.
echo [5/6] Copying Language files...

xcopy /E /I /Y "lang" "dist\BB Video Wallpaper\lang"
if errorlevel 1 goto copy_failed

echo.
echo [6/6] Cleaning up build files...

timeout /t 3 /nobreak >nul

for /L %%i in (1,1,5) do (

    rmdir /S /Q "build" >nul 2>&1

    if not exist "build" goto cleanup_done

    timeout /t 1 /nobreak >nul

)

:cleanup_done

if exist "BB Video Wallpaper.spec" (
    del /Q "BB Video Wallpaper.spec"
)

echo.
echo Build completed.
pause
exit /b 0

:copy_failed
echo File copy failed. Build aborted.
pause
exit /b 1
