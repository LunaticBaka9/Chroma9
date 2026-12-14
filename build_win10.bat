@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

echo ================================================
echo   Chroma9 Windows Build Script (onedir + onefile)
echo ================================================

set "SRC_DIR=%~dp0"
set "WORK_DIR=%TEMP%\chroma9-win-build"
set "OUT_DIR=%SRC_DIR%win-dist"

echo [1/4] Syncing source to local fast disk: %WORK_DIR%
if exist "%WORK_DIR%" rmdir /s /q "%WORK_DIR%"
mkdir "%WORK_DIR%"
xcopy /E /I /Y "%SRC_DIR%assets" "%WORK_DIR%\assets\" >nul
for %%F in (main.py engine.py presets.py adb_tools.py ffmpeg_manager.py build_package.py) do (
    copy /Y "%SRC_DIR%%%F" "%WORK_DIR%\%%F" >nul
)

cd /d "%WORK_DIR%"

echo [2/4] Locating Python 3...
set "PY_CMD="
where py >nul 2>&1 && set "PY_CMD=py -3"
if not defined PY_CMD (
    where python >nul 2>&1 && set "PY_CMD=python"
)
if not defined PY_CMD (
    echo [ERROR] Python 3 not found in PATH. Please install Python 3.11+ from python.org or winget install Python.Python.3.11
    pause
    exit /b 1
)

echo [3/4] Setting up build virtualenv and installing PySide6 + Pillow + PyInstaller...
%PY_CMD% -m venv "%WORK_DIR%\.venv-win"
if errorlevel 1 exit /b 1
call "%WORK_DIR%\.venv-win\Scripts\activate.bat"
python -m pip install --upgrade pip
python -m pip install PySide6 Pillow pyinstaller
if errorlevel 1 exit /b 1

echo [4/4] Building Chroma9 (onedir + onefile)...
if exist "%OUT_DIR%" rmdir /s /q "%OUT_DIR%"
mkdir "%OUT_DIR%"

python build_package.py --target windows-onedir --mode light --out "%OUT_DIR%"
if errorlevel 1 exit /b 1

python build_package.py --target windows-onefile --mode light --out "%OUT_DIR%"
if errorlevel 1 exit /b 1

echo.
echo ================================================
echo   SUCCESS! Windows outputs copied to:
echo     - %OUT_DIR%\Chroma9\Chroma9.exe   (onedir)
echo     - %OUT_DIR%\Chroma9.exe           (onefile)
echo ================================================
exit /b 0
