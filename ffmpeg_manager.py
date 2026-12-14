"""
Standalone FFmpeg / FFprobe resolution, auto-fetch, binary injection, and capability self-check module.

Resolution priority:
  1. LOFI_FFMPEG_BIN environment variable (+ LOFI_FFPROBE_BIN or sibling ffprobe)
  2. Local/bundled bin directory (<app_dir>/bin/ffmpeg or frozen bundle bin/ffmpeg)
  3. Automatic download & extraction into <app_dir>/bin/ (when missing and network fetch allowed)
  4. System PATH fallback (shutil.which("ffmpeg"))
"""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

REQUIRED_FILTERS = ("drawtext", "geq", "tmix", "curves", "gblur")
REQUIRED_ENCODERS = ("libx264",)
ALL_REQUIRED_CAPABILITIES = REQUIRED_FILTERS + REQUIRED_ENCODERS

FETCH_MARKER_NAME = ".fetched_by_lofi_studio.json"

# Reliable Linux x86_64 static GPL FFmpeg archives (include libx264, drawtext, geq, tmix, curves, gblur)
DEFAULT_STATIC_URLS: dict[tuple[str, str], list[str]] = {
    ("linux", "x86_64"): [
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linux64-gpl.tar.xz",
        "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz",
    ],
    ("linux", "aarch64"): [
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-linuxarm64-gpl.tar.xz",
        "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-arm64-static.tar.xz",
    ],
    ("windows", "x86_64"): [
        "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip",
    ],
}


@dataclass
class FFmpegRuntimeInfo:
    """Resolved FFmpeg/FFprobe binary paths, origin, version, and self-check capabilities."""

    ffmpeg_path: str | None
    ffprobe_path: str | None
    source_kind: str  # "env" | "bundled" | "fetched" | "system" | "missing"
    source_label: str  # Human-readable Chinese label
    version: str = "未知"
    capabilities: dict[str, bool] = field(default_factory=dict)
    missing_capabilities: list[str] = field(default_factory=list)
    notice: str = ""

    @property
    def is_ready(self) -> bool:
        return bool(self.ffmpeg_path)

    @property
    def all_capabilities_ok(self) -> bool:
        return self.is_ready and not self.missing_capabilities

    def summary_badge(self) -> str:
        if not self.is_ready:
            return "FFmpeg 未就绪"
        cap_tag = "核心能力完整" if self.all_capabilities_ok else f"缺少 {','.join(self.missing_capabilities)}"
        return f"{self.source_label} · {self.version} · {cap_tag}"


def get_app_base_dir() -> Path:
    """Return the writable application root directory (works for source, AppImage, and frozen builds)."""
    appimage = os.environ.get("APPIMAGE", "").strip()
    if appimage:
        return Path(appimage).resolve().parent
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def get_candidate_bin_dirs(base_dir: Path | None = None) -> list[Path]:
    """
    Return bin/ directories to check for bundled or cached ffmpeg binaries.
    Handles AppImage APPDIR, PyInstaller _MEIPASS (embedded bundle), and <app_dir>/bin.
    """
    dirs: list[Path] = []
    root = base_dir if base_dir is not None else get_app_base_dir()
    dirs.append(root / "bin")
    if getattr(sys, "frozen", False):
        exe_bin = Path(sys.executable).resolve().parent / "bin"
        if exe_bin not in dirs:
            dirs.append(exe_bin)
    appdir = os.environ.get("APPDIR", "").strip()
    if appdir:
        appdir_bin = Path(appdir) / "usr" / "bin" / "bin"
        if appdir_bin not in dirs:
            dirs.append(appdir_bin)
        appdir_root_bin = Path(appdir) / "bin"
        if appdir_root_bin not in dirs:
            dirs.append(appdir_root_bin)
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        mp_bin = Path(meipass) / "bin"
        if mp_bin not in dirs:
            dirs.append(mp_bin)
    return dirs


def _exe_name(base: str) -> str:
    return f"{base}.exe" if os.name == "nt" else base


def _ensure_executable(path: Path) -> None:
    if os.name == "nt" or not path.exists():
        return
    try:
        mode = path.stat().st_mode
        path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    except OSError:
        pass


def _detect_version(ffmpeg_bin: str, timeout: float = 5.0) -> tuple[bool, str]:
    """Run `ffmpeg -version` to confirm the binary executes cleanly and parse its version string."""
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-version"],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False, ""
    if res.returncode != 0 or not res.stdout:
        return False, ""

    first_line = res.stdout.splitlines()[0].strip()
    m = re.search(r"ffmpeg\s+version\s+([^\s]+)", first_line, re.IGNORECASE)
    version = m.group(1) if m else first_line[:32]
    return True, version


def probe_capabilities(ffmpeg_bin: str, timeout: float = 6.0) -> tuple[dict[str, bool], list[str]]:
    """Verify required filters (drawtext, geq, tmix, curves, gblur) and encoder (libx264)."""
    caps: dict[str, bool] = {k: False for k in ALL_REQUIRED_CAPABILITIES}

    try:
        res_f = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
        if res_f.returncode == 0:
            txt = res_f.stdout
            for flt in REQUIRED_FILTERS:
                caps[flt] = bool(re.search(rf"\s{re.escape(flt)}\s", txt))
    except (OSError, subprocess.TimeoutExpired):
        pass

    try:
        res_e = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            check=False,
            timeout=timeout,
        )
        if res_e.returncode == 0:
            txt = res_e.stdout
            for enc in REQUIRED_ENCODERS:
                caps[enc] = bool(re.search(rf"\s{re.escape(enc)}\s", txt))
    except (OSError, subprocess.TimeoutExpired):
        pass

    missing = [k for k in ALL_REQUIRED_CAPABILITIES if not caps.get(k, False)]
    return caps, missing


def _find_companion_ffprobe(ffmpeg_path: str, bin_dirs: list[Path]) -> str | None:
    """Resolve ffprobe paired with ffmpeg_path, falling back to env, bin/, or system PATH."""
    env_probe = os.environ.get("LOFI_FFPROBE_BIN", "").strip()
    if env_probe and Path(env_probe).is_file():
        _ensure_executable(Path(env_probe))
        return str(Path(env_probe).resolve())

    sibling = Path(ffmpeg_path).resolve().parent / _exe_name("ffprobe")
    if sibling.is_file():
        _ensure_executable(sibling)
        return str(sibling)

    for bdir in bin_dirs:
        cand = bdir / _exe_name("ffprobe")
        if cand.is_file():
            _ensure_executable(cand)
            return str(cand.resolve())

    sys_probe = shutil.which("ffprobe")
    return sys_probe


def _get_fetch_urls() -> list[str]:
    custom = os.environ.get("LOFI_FFMPEG_DOWNLOAD_URL", "").strip()
    if custom:
        return [u.strip() for u in custom.split(",") if u.strip()]

    sys_name = platform.system().lower()
    arch = platform.machine().lower()
    if arch in ("amd64", "x86_64"):
        arch = "x86_64"
    elif arch in ("arm64", "aarch64"):
        arch = "aarch64"
    return list(DEFAULT_STATIC_URLS.get((sys_name, arch), []))


def _extract_binaries_from_archive(archive_path: Path, target_bin_dir: Path) -> tuple[Path | None, Path | None]:
    """Extract ffmpeg and ffprobe binaries from a .tar.* or .zip archive into target_bin_dir."""
    target_bin_dir.mkdir(parents=True, exist_ok=True)
    ff_name = _exe_name("ffmpeg")
    fp_name = _exe_name("ffprobe")
    found_ff: Path | None = None
    found_fp: Path | None = None

    with tempfile.TemporaryDirectory(prefix="lofi_ff_extract_") as tmp_dir:
        tmp_root = Path(tmp_dir)

        if archive_path.suffix.lower() == ".zip":
            with zipfile.ZipFile(archive_path, "r") as zf:
                for info in zf.infolist():
                    if info.is_dir():
                        continue
                    bname = Path(info.filename).name
                    if bname not in (ff_name, fp_name):
                        continue
                    dest_tmp = tmp_root / bname
                    with zf.open(info, "r") as src, open(dest_tmp, "wb") as dst:
                        shutil.copyfileobj(src, dst)
        else:
            with tarfile.open(archive_path, "r:*") as tf:
                for member in tf.getmembers():
                    if not member.isfile():
                        continue
                    bname = Path(member.name).name
                    if bname not in (ff_name, fp_name):
                        continue
                    extracted = tf.extractfile(member)
                    if extracted is None:
                        continue
                    dest_tmp = tmp_root / bname
                    with extracted, open(dest_tmp, "wb") as dst:
                        shutil.copyfileobj(extracted, dst)

        for bname, is_ffmpeg in ((ff_name, True), (fp_name, False)):
            src_file = tmp_root / bname
            if not src_file.is_file() or src_file.stat().st_size < 100_000:
                continue
            final_path = target_bin_dir / bname
            staging = target_bin_dir / f".{bname}.tmp"
            shutil.copy2(src_file, staging)
            _ensure_executable(staging)
            os.replace(staging, final_path)
            _ensure_executable(final_path)
            if is_ffmpeg:
                found_ff = final_path
            else:
                found_fp = final_path

    return found_ff, found_fp


def download_ffmpeg_to_bin(
    target_bin_dir: Path,
    *,
    connect_timeout: float = 10.0,
    total_timeout: float = 45.0,
    on_status: Callable[[str], None] | None = None,
) -> tuple[Path | None, Path | None, str]:
    """
    Download and extract static ffmpeg + ffprobe into target_bin_dir with strict timeout
    and full error handling. Never raises on network or archive failure.
    Returns (ffmpeg_path, ffprobe_path, error_message).
    """
    urls = _get_fetch_urls()
    if not urls:
        return None, None, f"当前平台 ({platform.system()}/{platform.machine()}) 暂无内置静态包下载地址"

    target_bin_dir.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + max(5.0, total_timeout)
    last_err = "未知下载错误"

    for idx, url in enumerate(urls, start=1):
        remaining = deadline - time.monotonic()
        if remaining <= 2.0:
            last_err = f"自动拉取超时（超过 {int(total_timeout)}s）"
            break

        if on_status:
            on_status(f"正在从源 {idx}/{len(urls)} 拉取静态 FFmpeg...")

        suffix = ".zip" if url.lower().endswith(".zip") else ".tar.xz"
        tmp_archive: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(prefix="lofi_ff_dl_", suffix=suffix, delete=False) as tf:
                tmp_archive = Path(tf.name)

            req = urllib.request.Request(
                url,
                headers={"User-Agent": "LoFiStudio-FFmpegManager/1.0"},
            )
            sock_timeout = min(connect_timeout, max(2.0, remaining))
            with urllib.request.urlopen(req, timeout=sock_timeout) as resp, open(tmp_archive, "wb") as out_f:
                total_bytes = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                last_report = time.monotonic()
                while True:
                    if time.monotonic() > deadline:
                        raise TimeoutError(f"下载超过总时限 {int(total_timeout)}s")
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out_f.write(chunk)
                    downloaded += len(chunk)
                    now = time.monotonic()
                    if on_status and (now - last_report) >= 0.4:
                        last_report = now
                        mb = downloaded / (1024 * 1024)
                        if total_bytes > 0:
                            pct = min(99, int(downloaded * 100 / total_bytes))
                            on_status(f"正在拉取 FFmpeg: {mb:.1f} MB ({pct}%)")
                        else:
                            on_status(f"正在拉取 FFmpeg: {mb:.1f} MB...")

            if on_status:
                on_status("正在解压并赋予执行权限...")
            ff_path, fp_path = _extract_binaries_from_archive(tmp_archive, target_bin_dir)
            if ff_path and ff_path.is_file():
                ok, ver = _detect_version(str(ff_path))
                if ok:
                    marker = target_bin_dir / FETCH_MARKER_NAME
                    try:
                        marker.write_text(
                            json.dumps(
                                {"source_url": url, "version": ver, "timestamp": int(time.time())},
                                indent=2,
                            )
                            + "\n",
                            encoding="utf-8",
                        )
                    except OSError:
                        pass
                    return ff_path, fp_path, ""
                last_err = "解压后的 ffmpeg 无法正常执行"
            else:
                last_err = "压缩包中未找到 ffmpeg 可执行文件"
        except (urllib.error.URLError, TimeoutError, OSError, tarfile.TarError, zipfile.BadZipFile) as exc:
            last_err = f"{type(exc).__name__}: {exc}"
        except Exception as exc:
            last_err = str(exc)
        finally:
            if tmp_archive and tmp_archive.exists():
                try:
                    tmp_archive.unlink()
                except OSError:
                    pass

    return None, None, last_err


class FFmpegManager:
    """
    Central manager for resolving, injecting, auto-fetching, and self-checking
    ffmpeg & ffprobe binaries across source and packaged distributions.
    """

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir if base_dir is not None else get_app_base_dir()
        self._info: FFmpegRuntimeInfo | None = None

    def _build_info(
        self,
        ffmpeg_path: str,
        source_kind: str,
        source_label: str,
        version: str,
        notice: str = "",
    ) -> FFmpegRuntimeInfo:
        bin_dirs = get_candidate_bin_dirs(self.base_dir)
        ffprobe_path = _find_companion_ffprobe(ffmpeg_path, bin_dirs)
        caps, missing = probe_capabilities(ffmpeg_path)
        return FFmpegRuntimeInfo(
            ffmpeg_path=ffmpeg_path,
            ffprobe_path=ffprobe_path,
            source_kind=source_kind,
            source_label=source_label,
            version=version,
            capabilities=caps,
            missing_capabilities=missing,
            notice=notice,
        )

    def resolve_local_only(self) -> FFmpegRuntimeInfo | None:
        """
        Check ONLY priority 1 (LOFI_FFMPEG_BIN) and priority 2 (bundled/cached bin/ffmpeg).
        Returns FFmpegRuntimeInfo if found and executable, else None. Never hits the network.
        """
        # Priority 1: LOFI_FFMPEG_BIN environment variable
        env_bin = os.environ.get("LOFI_FFMPEG_BIN", "").strip()
        if env_bin:
            env_path = Path(env_bin).expanduser()
            if env_path.is_file():
                _ensure_executable(env_path)
                ok, ver = _detect_version(str(env_path))
                if ok:
                    return self._build_info(
                        str(env_path.resolve()),
                        source_kind="env",
                        source_label="环境变量 (LOFI_FFMPEG_BIN)",
                        version=ver,
                    )

        # Priority 2: Bundled / cached <app_dir>/bin/ffmpeg (or PyInstaller _MEIPASS/bin/ffmpeg)
        ff_exe = _exe_name("ffmpeg")
        for bdir in get_candidate_bin_dirs(self.base_dir):
            cand = bdir / ff_exe
            if cand.is_file():
                _ensure_executable(cand)
                ok, ver = _detect_version(str(cand))
                if ok:
                    is_fetched = (bdir / FETCH_MARKER_NAME).is_file()
                    return self._build_info(
                        str(cand.resolve()),
                        source_kind="fetched" if is_fetched else "bundled",
                        source_label="自动拉取缓存 (bin/)" if is_fetched else "内置/bin",
                        version=ver,
                    )
        return None

    def resolve_system_fallback(self, notice: str = "") -> FFmpegRuntimeInfo:
        """Priority 4: Fallback to system PATH ffmpeg."""
        sys_ff = shutil.which("ffmpeg")
        if sys_ff:
            ok, ver = _detect_version(sys_ff)
            if ok:
                return self._build_info(
                    sys_ff,
                    source_kind="system",
                    source_label="系统回退",
                    version=ver,
                    notice=notice,
                )
        return FFmpegRuntimeInfo(
            ffmpeg_path=None,
            ffprobe_path=shutil.which("ffprobe"),
            source_kind="missing",
            source_label="未找到",
            version="不可用",
            capabilities={k: False for k in ALL_REQUIRED_CAPABILITIES},
            missing_capabilities=list(ALL_REQUIRED_CAPABILITIES),
            notice=notice or "未找到可用的 ffmpeg（环境变量、bin/ 与系统 PATH 均不可用）",
        )

    def ensure_ready(
        self,
        *,
        allow_fetch: bool | None = None,
        force_fetch: bool = False,
        connect_timeout: float = 10.0,
        total_timeout: float = 45.0,
        on_status: Callable[[str], None] | None = None,
    ) -> FFmpegRuntimeInfo:
        """
        Execute the full resolution chain:
          LOFI_FFMPEG_BIN -> bin/ffmpeg -> auto-fetch into bin/ (if allowed) -> system PATH fallback.
        Locks and caches the resulting FFmpegRuntimeInfo.
        """
        if allow_fetch is None:
            env_flag = os.environ.get("LOFI_FFMPEG_AUTO_FETCH", "1").strip().lower()
            allow_fetch = env_flag not in ("0", "false", "no", "off")

        if not force_fetch:
            local = self.resolve_local_only()
            if local is not None:
                self._info = local
                return local

        fetch_notice = ""
        if allow_fetch or force_fetch:
            target_bin = self.base_dir / "bin"
            ff_path, _fp_path, err = download_ffmpeg_to_bin(
                target_bin,
                connect_timeout=connect_timeout,
                total_timeout=total_timeout,
                on_status=on_status,
            )
            if ff_path is not None and ff_path.is_file():
                ok, ver = _detect_version(str(ff_path))
                if ok:
                    info = self._build_info(
                        str(ff_path.resolve()),
                        source_kind="fetched",
                        source_label="自动拉取缓存 (bin/)",
                        version=ver,
                        notice="已自动拉取并注入静态 FFmpeg 到 bin/",
                    )
                    self._info = info
                    return info
            fetch_notice = f"自动拉取未完成（{err}），已安全回退"

        # Priority 4: System PATH fallback
        fallback = self.resolve_system_fallback(notice=fetch_notice)
        self._info = fallback
        return fallback

    def needs_auto_fetch(self) -> bool:
        """Return True if neither LOFI_FFMPEG_BIN nor bin/ffmpeg is present and auto-fetch is enabled."""
        env_flag = os.environ.get("LOFI_FFMPEG_AUTO_FETCH", "1").strip().lower()
        if env_flag in ("0", "false", "no", "off"):
            return False
        return self.resolve_local_only() is None

    def get_info(self, *, auto_init: bool = True) -> FFmpegRuntimeInfo:
        if self._info is None and auto_init:
            # Fast non-network init if called lazily; callers wanting auto-fetch call ensure_ready()
            local = self.resolve_local_only()
            self._info = local if local is not None else self.resolve_system_fallback()
        assert self._info is not None
        return self._info

    def set_info(self, info: FFmpegRuntimeInfo) -> None:
        self._info = info

    def get_ffmpeg_bin(self) -> str:
        info = self.get_info()
        return info.ffmpeg_path or "ffmpeg"

    def get_ffprobe_bin(self) -> str:
        info = self.get_info()
        return info.ffprobe_path or "ffprobe"


# Module-level singleton manager used by engine.py and main.py
_DEFAULT_MANAGER = FFmpegManager()


def get_manager() -> FFmpegManager:
    return _DEFAULT_MANAGER


def ensure_ffmpeg_ready(
    *,
    allow_fetch: bool | None = None,
    force_fetch: bool = False,
    connect_timeout: float = 10.0,
    total_timeout: float = 45.0,
    on_status: Callable[[str], None] | None = None,
) -> FFmpegRuntimeInfo:
    return _DEFAULT_MANAGER.ensure_ready(
        allow_fetch=allow_fetch,
        force_fetch=force_fetch,
        connect_timeout=connect_timeout,
        total_timeout=total_timeout,
        on_status=on_status,
    )


def get_runtime_info() -> FFmpegRuntimeInfo:
    return _DEFAULT_MANAGER.get_info()


def get_ffmpeg_bin() -> str:
    return _DEFAULT_MANAGER.get_ffmpeg_bin()


def get_ffprobe_bin() -> str:
    return _DEFAULT_MANAGER.get_ffprobe_bin()
