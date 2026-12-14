#!/usr/bin/env python3
"""
Cross-platform packaging helper for Chroma9 (Linux AppImage, Windows .exe onedir/onefile, & portable folder).

FFmpeg bundling modes:
  - --mode embedded : Bundles bin/ffmpeg & bin/ffprobe directly into the package
                      (offline ready; app locks onto 内置/bin without network fetch).
  - --mode light    : Excludes bin/ffmpeg & bin/ffprobe to keep package small
                      (app auto-fetches static FFmpeg into bin/ on first run or falls back to PATH).

Targets:
  - --target appimage         : Builds dist/Chroma9-x86_64.AppImage (Linux x86_64)
  - --target windows-onedir   : Builds dist/Chroma9/Chroma9.exe (Windows)
  - --target windows-onefile  : Builds dist/Chroma9.exe (Windows)
  - --target portable         : Builds dist/Chroma9-{mode}/ source portable bundle
"""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import subprocess
import sys
import urllib.request
from pathlib import Path

import ffmpeg_manager

APP_NAME = "Chroma9"
APP_ID = "chroma9"
PROJECT_DIR = Path(__file__).resolve().parent
APP_FILES = ("main.py", "engine.py", "presets.py", "adb_tools.py", "ffmpeg_manager.py", "run.sh")
ICON_PNG = PROJECT_DIR / "assets" / "lofi_studio_icon.png"
APPIMAGETOOL_URL = (
    "https://github.com/AppImage/appimagetool/releases/download/continuous/"
    "appimagetool-x86_64.AppImage"
)


def _copy_executable(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    if os.name != "nt":
        mode = dst.stat().st_mode
        dst.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _ensure_windows_ico(build_dir: Path) -> Path | None:
    """Convert assets/lofi_studio_icon.png into a multi-size Chroma9.ico for Windows builds."""
    if not ICON_PNG.is_file():
        return None
    ico_path = build_dir / f"{APP_NAME}.ico"
    build_dir.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image  # type: ignore

        with Image.open(ICON_PNG) as im:
            im.convert("RGBA").save(
                ico_path,
                format="ICO",
                sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
            )
        return ico_path
    except Exception as exc:
        print(f"[warn] Could not generate .ico via Pillow ({exc}); building without .ico.")
        return None


def _find_or_fetch_appimagetool() -> Path:
    sys_tool = shutil.which("appimagetool")
    if sys_tool:
        return Path(sys_tool)
    local_tool = PROJECT_DIR / "tools" / "appimagetool-x86_64.AppImage"
    if local_tool.is_file():
        local_tool.chmod(local_tool.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return local_tool
    local_tool.parent.mkdir(parents=True, exist_ok=True)
    print(f"[appimage] Downloading appimagetool -> {local_tool}")
    req = urllib.request.Request(APPIMAGETOOL_URL, headers={"User-Agent": "Chroma9-Builder/1.0"})
    with urllib.request.urlopen(req, timeout=90) as resp, open(local_tool, "wb") as out:
        shutil.copyfileobj(resp, out)
    local_tool.chmod(local_tool.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return local_tool


def prepare_embedded_binaries(target_bin: Path, *, allow_download: bool, copy_system: bool) -> bool:
    """Populate target_bin/ffmpeg & target_bin/ffprobe for embedded distribution."""
    local_bin = PROJECT_DIR / "bin"
    ff_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    fp_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"

    if (local_bin / ff_name).is_file():
        print(f"[embedded] Reusing existing {local_bin / ff_name}")
        _copy_executable(local_bin / ff_name, target_bin / ff_name)
        if (local_bin / fp_name).is_file():
            _copy_executable(local_bin / fp_name, target_bin / fp_name)
        return True

    if allow_download:
        print("[embedded] Downloading static FFmpeg into package bin/ ...")
        ff_p, fp_p, err = ffmpeg_manager.download_ffmpeg_to_bin(
            target_bin,
            on_status=lambda msg: print(f"  {msg}"),
        )
        if ff_p and ff_p.is_file():
            marker = target_bin / ffmpeg_manager.FETCH_MARKER_NAME
            marker.unlink(missing_ok=True)
            print(f"[embedded] Embedded downloaded ffmpeg: {ff_p} (ffprobe: {fp_p})")
            return True
        print(f"[embedded] Download failed: {err}")

    if copy_system:
        sys_ff = shutil.which("ffmpeg")
        sys_fp = shutil.which("ffprobe")
        if sys_ff:
            _copy_executable(Path(sys_ff), target_bin / ff_name)
            if sys_fp:
                _copy_executable(Path(sys_fp), target_bin / fp_name)
            print(f"[embedded] Copied system binaries from {sys_ff}")
            return True

    return False


def _run_pyinstaller(
    *,
    onefile: bool,
    out_dir: Path,
    work_dir: Path,
    icon_path: Path | None = None,
) -> Path:
    sep = ";" if os.name == "nt" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--name",
        APP_NAME,
        "--distpath",
        str(out_dir),
        "--workpath",
        str(work_dir),
        "--specpath",
        str(work_dir),
        "--onefile" if onefile else "--onedir",
    ]
    if ICON_PNG.is_file():
        cmd += ["--add-data", f"{ICON_PNG}{sep}assets"]
    if icon_path and icon_path.is_file():
        cmd += ["--icon", str(icon_path)]

    # Trim unused heavy PySide6 modules to keep Chroma9 lean
    for excluded in (
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore",
        "PySide6.Qt3DRender",
        "PySide6.QtQuick",
        "PySide6.QtQml",
        "PySide6.QtSql",
        "PySide6.QtDesigner",
        "PySide6.QtBluetooth",
        "PySide6.QtNfc",
        "PySide6.QtPositioning",
        "PySide6.QtSensors",
        "PySide6.QtSerialPort",
        "PySide6.QtTest",
        "tkinter",
    ):
        cmd += ["--exclude-module", excluded]

    cmd.append(str(PROJECT_DIR / "main.py"))
    print("[pyinstaller]", " ".join(cmd))
    subprocess.run(cmd, cwd=str(PROJECT_DIR), check=True)
    if onefile:
        return out_dir / (f"{APP_NAME}.exe" if os.name == "nt" else APP_NAME)
    return out_dir / APP_NAME


def build_linux_appimage(mode: str, out_dir: Path, *, allow_download: bool, copy_system: bool) -> Path:
    """Build dist/Chroma9-x86_64.AppImage from a PyInstaller onedir bundle."""
    build_root = PROJECT_DIR / "build" / "appimage"
    pyi_dist = build_root / "pyi_dist"
    pyi_work = build_root / "pyi_work"
    appdir = build_root / f"{APP_NAME}.AppDir"
    if appdir.exists():
        shutil.rmtree(appdir)

    bundle_dir = _run_pyinstaller(onefile=False, out_dir=pyi_dist, work_dir=pyi_work, icon_path=ICON_PNG)

    usr_bin = appdir / "usr" / "bin"
    usr_bin.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(bundle_dir, usr_bin)

    if mode == "embedded":
        ok = prepare_embedded_binaries(
            appdir / "bin",
            allow_download=allow_download,
            copy_system=copy_system,
        )
        if not ok:
            raise RuntimeError("内嵌 AppImage 打包失败：无法获取 ffmpeg 二进制文件")

    # Standard AppDir metadata (.desktop, icon, AppRun)
    if ICON_PNG.is_file():
        shutil.copy2(ICON_PNG, appdir / f"{APP_ID}.png")
        icon_dest = appdir / "usr" / "share" / "icons" / "hicolor" / "512x512" / "apps" / f"{APP_ID}.png"
        icon_dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ICON_PNG, icon_dest)

    desktop_content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        f"Name={APP_NAME}\n"
        "GenericName=Neo-Retro Video & Color Grading Studio\n"
        "Comment=Neo-Retro / Lo-Fi 影像与调色工具箱\n"
        f"Exec={APP_NAME}\n"
        f"Icon={APP_ID}\n"
        "Categories=AudioVideo;Video;Graphics;\n"
        "Terminal=false\n"
        f"StartupWMClass={APP_ID}\n"
    )
    (appdir / f"{APP_NAME}.desktop").write_text(desktop_content, encoding="utf-8")
    apps_dir = appdir / "usr" / "share" / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    (apps_dir / f"{APP_NAME}.desktop").write_text(desktop_content, encoding="utf-8")

    apprun = appdir / "AppRun"
    apprun.write_text(
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        'HERE="$(dirname "$(readlink -f "${0}")")"\n'
        'export APPDIR="$HERE"\n'
        f'exec "$HERE/usr/bin/{APP_NAME}" "$@"\n',
        encoding="utf-8",
    )
    apprun.chmod(apprun.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    out_dir.mkdir(parents=True, exist_ok=True)
    out_appimage = out_dir / f"{APP_NAME}-x86_64.AppImage"
    if out_appimage.exists():
        out_appimage.unlink()

    tool = _find_or_fetch_appimagetool()
    env = os.environ.copy()
    env["ARCH"] = "x86_64"
    env["APPIMAGE_EXTRACT_AND_RUN"] = "1"
    subprocess.run([str(tool), str(appdir), str(out_appimage)], env=env, check=True)
    out_appimage.chmod(out_appimage.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"[done] Built Linux AppImage -> {out_appimage}")
    return out_appimage


def build_windows_exe(
    mode: str,
    out_dir: Path,
    *,
    onefile: bool,
    allow_download: bool,
    copy_system: bool,
) -> Path:
    """Build Windows Chroma9.exe (onefile) or Chroma9/Chroma9.exe (onedir)."""
    build_work = PROJECT_DIR / "build" / ("win_onefile" if onefile else "win_onedir")
    ico_path = _ensure_windows_ico(build_work)
    out_dir.mkdir(parents=True, exist_ok=True)

    artifact = _run_pyinstaller(onefile=onefile, out_dir=out_dir, work_dir=build_work, icon_path=ico_path)
    if mode == "embedded":
        target_bin = (out_dir / "bin") if onefile else (artifact / "bin")
        ok = prepare_embedded_binaries(target_bin, allow_download=allow_download, copy_system=copy_system)
        if not ok:
            raise RuntimeError("Windows 内嵌打包失败：无法获取 ffmpeg.exe")
    print(f"[done] Built Windows artifact -> {artifact}")
    return artifact


def build_portable_dist(mode: str, out_dir: Path, *, allow_download: bool, copy_system: bool) -> Path:
    dist_root = out_dir / f"{APP_NAME}-{mode}"
    if dist_root.exists():
        shutil.rmtree(dist_root)
    dist_root.mkdir(parents=True, exist_ok=True)

    for fname in APP_FILES:
        src = PROJECT_DIR / fname
        if src.is_file():
            shutil.copy2(src, dist_root / fname)
    if ICON_PNG.is_file():
        (dist_root / "assets").mkdir(exist_ok=True)
        shutil.copy2(ICON_PNG, dist_root / "assets" / "lofi_studio_icon.png")
    for sub in ("presets", "imports", "exports"):
        (dist_root / sub).mkdir(exist_ok=True)

    if mode == "embedded":
        ok = prepare_embedded_binaries(
            dist_root / "bin",
            allow_download=allow_download,
            copy_system=copy_system,
        )
        if not ok:
            raise RuntimeError("内嵌打包失败：无法获取 ffmpeg 二进制文件（可加 --copy-system-ffmpeg 或联网拉取）")
    else:
        print("[light] Skipping bin/ffmpeg; runtime will auto-fetch into bin/ or fallback to system PATH.")

    print(f"[done] Built {mode} portable package -> {dist_root}")
    return dist_root


def main() -> int:
    parser = argparse.ArgumentParser(description="Chroma9 跨平台打包脚本（Linux AppImage / Windows exe / 便携包）")
    parser.add_argument(
        "--target",
        choices=("portable", "appimage", "windows-onedir", "windows-onefile"),
        default="portable",
        help="打包目标：appimage=Chroma9-x86_64.AppImage；windows-onedir/onefile=Chroma9.exe；portable=源码便携目录",
    )
    parser.add_argument(
        "--mode",
        choices=("embedded", "light"),
        default="light",
        help="embedded=内嵌 bin/ffmpeg 离线即用；light=轻量包，启动时按需拉取到 bin/",
    )
    parser.add_argument("--out", default=str(PROJECT_DIR / "dist"), help="输出目录")
    parser.add_argument("--no-download", action="store_true", help="内嵌模式下禁用联网拉取")
    parser.add_argument(
        "--copy-system-ffmpeg",
        action="store_true",
        help="内嵌模式下若 bin/ 无文件且未拉取，则复制本机系统 ffmpeg/ffprobe",
    )
    args = parser.parse_args()

    out_path = Path(args.out)
    if args.target == "appimage":
        build_linux_appimage(
            args.mode,
            out_path,
            allow_download=not args.no_download,
            copy_system=args.copy_system_ffmpeg,
        )
    elif args.target == "windows-onedir":
        build_windows_exe(
            args.mode,
            out_path,
            onefile=False,
            allow_download=not args.no_download,
            copy_system=args.copy_system_ffmpeg,
        )
    elif args.target == "windows-onefile":
        build_windows_exe(
            args.mode,
            out_path,
            onefile=True,
            allow_download=not args.no_download,
            copy_system=args.copy_system_ffmpeg,
        )
    else:
        build_portable_dist(
            args.mode,
            out_path,
            allow_download=not args.no_download,
            copy_system=args.copy_system_ffmpeg,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
