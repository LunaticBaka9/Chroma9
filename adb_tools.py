"""ADB integration helpers for detecting Android devices and pulling camera media."""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from engine import SUPPORTED_EXTENSIONS

DEFAULT_CAMERA_DIR = "/sdcard/DCIM/Camera"


@dataclass
class AdbDevice:
    serial: str
    state: str
    model: str = ""

    @property
    def label(self) -> str:
        name = self.model or self.serial
        return f"{name} ({self.state})"


def adb_available() -> bool:
    return shutil.which("adb") is not None


def list_devices() -> tuple[list[AdbDevice], str]:
    """Return connected ADB devices and an optional error/status string."""
    if not adb_available():
        return [], "系统未安装 adb 命令"
    try:
        res = subprocess.run(["adb", "devices", "-l"], capture_output=True, text=True, check=False, timeout=8)
    except subprocess.TimeoutExpired:
        return [], "ADB 检测超时（请检查设备连接或 USB 调试状态）"
    except OSError as exc:
        return [], f"无法调用 adb: {exc}"

    if res.returncode != 0:
        return [], res.stderr.strip() or "adb devices 执行失败"

    devices: list[AdbDevice] = []
    for line in res.stdout.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        serial, state = parts[0], parts[1]
        model = ""
        for token in parts[2:]:
            if token.startswith("model:"):
                model = token.split(":", 1)[1].replace("_", " ")
                break
        devices.append(AdbDevice(serial=serial, state=state, model=model))
    return devices, ""


def list_remote_media(
    remote_dir: str = DEFAULT_CAMERA_DIR,
    limit: int = 20,
    serial: str | None = None,
) -> tuple[list[str], str]:
    """List the newest photo/video filenames in remote_dir on the connected Android device."""
    if not adb_available():
        return [], "系统未安装 adb"

    clean_dir = remote_dir.rstrip("/")
    base = ["adb"]
    if serial:
        base.extend(["-s", serial])

    shell_cmd = f"ls -1t {shlex_quote(clean_dir)} 2>/dev/null"
    try:
        res = subprocess.run(base + ["shell", shell_cmd], capture_output=True, text=True, check=False, timeout=12)
    except subprocess.TimeoutExpired:
        return [], f"列出手机目录 {clean_dir} 超时"
    except OSError as exc:
        return [], f"ADB 执行异常: {exc}"

    if res.returncode != 0:
        return [], res.stderr.strip() or f"无法访问设备目录 {clean_dir}"

    files: list[str] = []
    for raw in res.stdout.splitlines():
        name = raw.strip().rstrip("\r")
        if not name or name.startswith("."):
            continue
        if Path(name).suffix.lower() in SUPPORTED_EXTENSIONS:
            files.append(f"{clean_dir}/{name}")
            if len(files) >= limit:
                break
    return files, ""


def pull_remote_files(
    remote_paths: list[str],
    local_dir: str | Path,
    serial: str | None = None,
    on_file: Callable[[int, int, str], None] | None = None,
) -> tuple[list[Path], list[str]]:
    """Pull remote files via adb pull into local_dir. Returns (pulled_paths, errors)."""
    dest_dir = Path(local_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    base = ["adb"]
    if serial:
        base.extend(["-s", serial])

    pulled: list[Path] = []
    errors: list[str] = []
    total = len(remote_paths)

    for idx, rpath in enumerate(remote_paths, start=1):
        fname = Path(rpath).name
        target = dest_dir / fname
        if on_file:
            on_file(idx, total, fname)
        try:
            res = subprocess.run(
                base + ["pull", rpath, str(target)],
                capture_output=True,
                text=True,
                check=False,
                timeout=120,
            )
            if res.returncode == 0 and target.exists():
                pulled.append(target)
            else:
                errors.append(f"{fname}: {res.stderr.strip() or res.stdout.strip() or '拉取失败'}")
        except subprocess.TimeoutExpired:
            errors.append(f"{fname}: 拉取超时")
        except OSError as exc:
            errors.append(f"{fname}: {exc}")
    return pulled, errors


def shlex_quote(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"
