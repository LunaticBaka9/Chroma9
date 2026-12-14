#!/usr/bin/env python3
"""
Packaging helper for Lo-Fi Studio supporting two distribution strategies:
  1. --mode embedded : Bundles bin/ffmpeg & bin/ffprobe directly into the package
                       (offline ready; app locks onto 内置/bin without network fetch).
  2. --mode light    : Excludes bin/ffmpeg & bin/ffprobe to keep package small
                       (app auto-fetches static FFmpeg into bin/ on first run or falls back to PATH).
"""

from __future__ import annotations

import argparse
import os
import shutil
import stat
import sys
from pathlib import Path

import ffmpeg_manager

PROJECT_DIR = Path(__file__).resolve().parent
APP_FILES = ("main.py", "engine.py", "presets.py", "adb_tools.py", "ffmpeg_manager.py", "run.sh")


def _copy_executable(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    if os.name != "nt":
        mode = dst.stat().st_mode
        dst.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def prepare_embedded_binaries(target_bin: Path, *, allow_download: bool, copy_system: bool) -> bool:
    """Populate target_bin/ffmpeg & target_bin/ffprobe for embedded distribution."""
    local_bin = PROJECT_DIR / "bin"
    ff_name = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
    fp_name = "ffprobe.exe" if os.name == "nt" else "ffprobe"

    # 1. Reuse existing project bin/ if present
    if (local_bin / ff_name).is_file():
        print(f"[embedded] Reusing existing {local_bin / ff_name}")
        _copy_executable(local_bin / ff_name, target_bin / ff_name)
        if (local_bin / fp_name).is_file():
            _copy_executable(local_bin / fp_name, target_bin / fp_name)
        return True

    # 2. Fetch static release into target_bin if download allowed
    if allow_download:
        print("[embedded] Downloading static FFmpeg into package bin/ ...")
        ff_p, fp_p, err = ffmpeg_manager.download_ffmpeg_to_bin(
            target_bin,
            on_status=lambda msg: print(f"  {msg}"),
        )
        if ff_p and ff_p.is_file():
            # Remove auto-fetch marker so packaged build reports "内置/bin"
            marker = target_bin / ffmpeg_manager.FETCH_MARKER_NAME
            marker.unlink(missing_ok=True)
            print(f"[embedded] Embedded downloaded ffmpeg: {ff_p} (ffprobe: {fp_p})")
            return True
        print(f"[embedded] Download failed: {err}")

    # 3. Optional fallback: copy system ffmpeg/ffprobe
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


def build_portable_dist(mode: str, out_dir: Path, *, allow_download: bool, copy_system: bool) -> Path:
    dist_root = out_dir / f"lofi-studio-{mode}"
    if dist_root.exists():
        shutil.rmtree(dist_root)
    dist_root.mkdir(parents=True, exist_ok=True)

    for fname in APP_FILES:
        src = PROJECT_DIR / fname
        if src.is_file():
            shutil.copy2(src, dist_root / fname)
    icon_src = PROJECT_DIR / "assets" / "lofi_studio_icon.png"
    if icon_src.is_file():
        (dist_root / "assets").mkdir(exist_ok=True)
        shutil.copy2(icon_src, dist_root / "assets" / "lofi_studio_icon.png")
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

    print(f"[done] Built {mode} package -> {dist_root}")
    return dist_root


def main() -> int:
    parser = argparse.ArgumentParser(description="Lo-Fi Studio 打包构建脚本（内嵌 FFmpeg vs 轻量按需拉取）")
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

    build_portable_dist(
        args.mode,
        Path(args.out),
        allow_download=not args.no_download,
        copy_system=args.copy_system_ffmpeg,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
