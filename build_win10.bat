@echo off
setlocal enabledelayedexpansion
chcp 65001 >nul

set "SRC_DIR=%~dp0"
set "WORK_DIR=%TEMP%\chroma9-win-build"
set "OUT_DIR=%SRC_DIR%win-dist"
set "UV_EXE=%SRC_DIR%uv.exe"

echo ================================================
echo   Chroma9 Windows Build Script (onedir + onefile)
echo ================================================

echo [1/4] Syncing source to local fast disk: %WORK_DIR%
if exist "%WORK_DIR%" rmdir /s /q "%WORK_DIR%"
mkdir "%WORK_DIR%"
xcopy /E /I /Y "%SRC_DIR%assets" "%WORK_DIR%\assets\" >nul
for %%F in (main.py engine.py presets.py adb_tools.py ffmpeg_manager.py build_package.py) do (
    copy /Y "%SRC_DIR%%%F" "%WORK_DIR%\%%F" >nul
)

cd /d "%WORK_DIR%"

if exist "%UV_EXE%" (
    echo [2/4] Bootstrapping standalone Python 3.11 via uv.exe...
    "%UV_EXE%" venv --python 3.11 "%WORK_DIR%\.venv-win"
    if errorlevel 1 exit /b 1
    echo [3/4] Installing PySide6 + Pillow + PyInstaller via uv.exe...
    "%UV_EXE%" pip install --python "%WORK_DIR%\.venv-win\Scripts\python.exe" PySide6 Pillow pyinstaller
    if errorlevel 1 exit /b 1
    set "VENV_PY=%WORK_DIR%\.venv-win\Scripts\python.exe"
) else (
    echo [2/4] Locating system Python 3...
    set "PY_CMD="
    where py >nul 2>&1 && set "PY_CMD=py -3"
    if not defined PY_CMD (
        where python >nul 2>&1 && set "PY_CMD=python"
    )
    if not defined PY_CMD (
        echo [ERROR] Neither uv.exe nor Python 3 found.
        exit /b 1
    )
    echo [3/4] Setting up build virtualenv and installing PySide6 + Pillow + PyInstaller...
    !PY_CMD! -m venv "%WORK_DIR%\.venv-win"
    if errorlevel 1 exit /b 1
    set "VENV_PY=%WORK_DIR%\.venv-win\Scripts\python.exe"
    "!VENV_PY!" -m pip install --upgrade pip
    "!VENV_PY!" -m pip install PySide6 Pillow pyinstaller
    if errorlevel 1 exit /b 1
)

echo [4/4] Building Chroma9 (onedir + onefile)...
if exist "%OUT_DIR%" rmdir /s /q "%OUT_DIR%"
mkdir "%OUT_DIR%"

"%VENV_PY%" build_package.py --target windows-onedir --mode light --out "%OUT_DIR%"
if errorlevel 1 exit /b 1

"%VENV_PY%" build_package.py --target windows-onefile --mode light --out "%OUT_DIR%"
if errorlevel 1 exit /b 1

echo.
echo ================================================
echo   SUCCESS! Windows outputs written to:
echo     - %OUT_DIR%\Chroma9\Chroma9.exe   (onedir)
echo     - %OUT_DIR%\Chroma9.exe           (onefile)
echo ================================================
exit /b 0
