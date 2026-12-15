#!/usr/bin/env python3
"""
Chroma9 — Neo-Retro / Lo-Fi 影像与调色工具箱
PySide6 + FFmpeg desktop studio for Linux (KDE Plasma 6 / Wayland) & Windows.
"""

from __future__ import annotations

import math
import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

# Preserve the untouched desktop environment for external native tools (kdialog, mpv)
# so KDE Plasma dialogs always render with the user's native desktop theme.
_ORIGINAL_ENV: dict[str, str] = os.environ.copy()

# Detach this app from plasma-integration / desktop platform themes BEFORE importing PySide6
# and instantiating QApplication, so light desktop themes never bleed into our dark studio UI.
os.environ["QT_QPA_PLATFORMTHEME"] = ""
if os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("QT_QPA_PLATFORM"):
    os.environ["QT_QPA_PLATFORM"] = "wayland;xcb"

from PySide6 import QtCore, QtGui, QtMultimedia, QtMultimediaWidgets, QtWidgets

import adb_tools
import engine
import ffmpeg_manager
from presets import (
    BUILTIN_PRESETS,
    PRESET_BY_KEY,
    FilterParams,
    TimelineSegment,
    load_preset_json,
    resolve_segment_at,
    save_preset_json,
    segment_color_for_preset,
    segment_label_for_preset,
)

APP_DIR = ffmpeg_manager.get_app_base_dir()
ASSETS_DIR = APP_DIR / "assets"
APP_ICON_PATH = ASSETS_DIR / "lofi_studio_icon.png"
IMPORTS_DIR = APP_DIR / "imports"
EXPORTS_DIR = APP_DIR / "exports"
PRESETS_DIR = APP_DIR / "presets"
DESKTOP_APP_ID = "chroma9"


def resolve_app_icon_path() -> Path | None:
    """Resolve the bundled Chroma9 icon path across source, AppImage, and PyInstaller runs."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "assets" / "lofi_studio_icon.png")
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir / "assets" / "lofi_studio_icon.png")
        candidates.append(exe_dir / "_internal" / "assets" / "lofi_studio_icon.png")
    appdir = os.environ.get("APPDIR", "").strip()
    if appdir:
        candidates.append(Path(appdir) / "chroma9.png")
        candidates.append(Path(appdir) / "usr" / "share" / "icons" / "hicolor" / "512x512" / "apps" / "chroma9.png")
    candidates.append(APP_ICON_PATH)
    candidates.append(Path(__file__).resolve().parent / "assets" / "lofi_studio_icon.png")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def load_app_icon() -> QtGui.QIcon:
    """Build a crisp multi-size QIcon from assets/lofi_studio_icon.png."""
    icon_path = resolve_app_icon_path()
    if icon_path is None:
        return QtGui.QIcon()
    src = QtGui.QPixmap(str(icon_path))
    if src.isNull():
        return QtGui.QIcon()
    icon = QtGui.QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256, 512):
        scaled = src.scaled(
            size,
            size,
            QtCore.Qt.AspectRatioMode.KeepAspectRatio,
            QtCore.Qt.TransformationMode.SmoothTransformation,
        )
        icon.addPixmap(scaled)
    return icon

DARK_STYLESHEET = """
#MainRoot {
    background-color: #111317;
    color: #E6EAF0;
    font-family: "Noto Sans CJK SC", "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}
#MainRoot QWidget {
    color: #E6EAF0;
}
#MainRoot QFrame#TopBar {
    background-color: #171A21;
    border-bottom: 1px solid #282E3A;
}
#MainRoot QFrame#MediaStripBar {
    background-color: #13161D;
    border-bottom: 1px solid #252B36;
}
#MainRoot QListWidget#TopMediaStrip {
    background-color: #0E1117;
    border: 1px solid #262D3B;
    border-radius: 6px;
    padding: 2px 3px;
    outline: none;
}
#MainRoot QListWidget#TopMediaStrip::item {
    background-color: #1B202A;
    border: 1px solid #2D3545;
    border-radius: 5px;
    padding: 4px 9px;
    margin: 2px 3px;
    color: #DCE3EC;
}
#MainRoot QListWidget#TopMediaStrip::item:hover {
    background-color: #242B38;
    border-color: #4CC9B0;
}
#MainRoot QListWidget#TopMediaStrip::item:selected {
    background-color: #1C3E39;
    border: 1px solid #4CC9B0;
    color: #FFFFFF;
    font-weight: 600;
}
#MainRoot QPushButton#StripBtn {
    background-color: #1E2430;
    border: 1px solid #30394A;
    border-radius: 5px;
    padding: 4px 9px;
    font-size: 12px;
    color: #DCE3EC;
}
#MainRoot QPushButton#StripBtn:hover {
    background-color: #283040;
    border-color: #4CC9B0;
}
#MainRoot QPushButton#StripBtn:disabled {
    background-color: #151921;
    border-color: #222733;
    color: #525C6E;
}
#MainRoot QPushButton#StripAmberBtn {
    background-color: #9C6228;
    border: 1px solid #D1883C;
    border-radius: 5px;
    padding: 4px 10px;
    font-size: 12px;
    color: #FFF7EE;
    font-weight: 600;
}
#MainRoot QPushButton#StripAmberBtn:hover {
    background-color: #B57230;
}
#MainRoot QFrame#ControlPanel, #MainRoot QFrame#PreviewFooter {
    background-color: #161920;
    border: 1px solid #252B36;
    border-radius: 8px;
}
#MainRoot QLabel#AppTitle {
    font-size: 15px;
    font-weight: 700;
    color: #4CC9B0;
    letter-spacing: 0.6px;
}
#MainRoot QLabel#SubHint {
    color: #8B95A5;
    font-size: 12px;
}
#MainRoot QLabel#BadgeLabel {
    background-color: #1E2430;
    border: 1px solid #2E3748;
    border-radius: 5px;
    padding: 3px 8px;
    color: #B8C4D4;
    font-size: 12px;
}
#MainRoot QPushButton {
    background-color: #222733;
    border: 1px solid #323A4A;
    border-radius: 6px;
    padding: 6px 12px;
    color: #E6EAF0;
    font-weight: 500;
}
#MainRoot QPushButton:hover {
    background-color: #2B3242;
    border-color: #4CC9B0;
}
#MainRoot QPushButton:pressed {
    background-color: #1B202A;
}
#MainRoot QPushButton:disabled {
    background-color: #1A1D24;
    color: #5C6575;
    border-color: #252A34;
}
#MainRoot QPushButton#PrimaryBtn {
    background-color: #2A8C7A;
    border: 1px solid #3EB39C;
    color: #FFFFFF;
    font-weight: 600;
}
#MainRoot QPushButton#PrimaryBtn:hover {
    background-color: #34A48F;
}
#MainRoot QPushButton#AmberBtn {
    background-color: #9C6228;
    border: 1px solid #D1883C;
    color: #FFF7EE;
    font-weight: 600;
}
#MainRoot QPushButton#AmberBtn:hover {
    background-color: #B57230;
}
#MainRoot QPushButton#PresetBtn {
    background-color: #1E232E;
    border: 1px solid #2E3646;
    border-radius: 13px;
    padding: 4px 8px;
    font-size: 12px;
}
#MainRoot QPushButton#PresetBtn:hover {
    border-color: #4CC9B0;
    color: #4CC9B0;
}
#MainRoot QPushButton#PresetBtn[active="true"] {
    background-color: #1C3A36;
    border: 1px solid #4CC9B0;
    color: #6CE5CC;
    font-weight: 600;
}
#MainRoot QPushButton#BypassBtn:checked {
    background-color: #9C6228;
    border: 1px solid #F5A962;
    color: #FFF7EE;
    font-weight: 600;
}
#MainRoot QPushButton#TinyResetBtn {
    background-color: transparent;
    border: none;
    color: #6D7787;
    padding: 1px 4px;
    font-size: 12px;
}
#MainRoot QPushButton#TinyResetBtn:hover {
    color: #F5A962;
}
#MainRoot QGroupBox {
    background-color: #1A1E26;
    border: 1px solid #282F3C;
    border-radius: 8px;
    margin-top: 12px;
    padding: 12px 10px 10px 10px;
    font-weight: 600;
    color: #8CD6C7;
}
#MainRoot QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 6px;
    background-color: #1A1E26;
}
#MainRoot QTabWidget::pane {
    border: 1px solid #262C38;
    border-radius: 6px;
    background-color: #15181F;
    top: -1px;
}
#MainRoot QTabBar::tab {
    background-color: #1B1F28;
    border: 1px solid #262C38;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 7px 12px;
    margin-right: 3px;
    color: #9AA4B2;
    font-weight: 500;
}
#MainRoot QTabBar::tab:selected {
    background-color: #232A36;
    color: #4CC9B0;
    border-color: #3A4659;
    font-weight: 600;
}
#MainRoot QSlider::groove:horizontal {
    height: 5px;
    background: #2B3240;
    border-radius: 2px;
}
#MainRoot QSlider::sub-page:horizontal {
    background: #3EB39C;
    border-radius: 2px;
}
#MainRoot QSlider::handle:horizontal {
    background: #E8F3F1;
    border: 2px solid #3EB39C;
    width: 13px;
    height: 13px;
    margin: -5px 0;
    border-radius: 7px;
}
#MainRoot QSlider::handle:horizontal:hover {
    background: #FFFFFF;
    border-color: #6CE5CC;
}
#MainRoot QLineEdit,
#MainRoot QComboBox,
#MainRoot QSpinBox,
#MainRoot QDoubleSpinBox,
#MainRoot QPlainTextEdit,
#MainRoot QListWidget,
#MainRoot QTableWidget {
    background-color: #12151B;
    border: 1px solid #2D3442;
    border-radius: 5px;
    padding: 4px 7px;
    color: #E6EAF0;
    selection-background-color: #255A52;
}
#MainRoot QComboBox::drop-down {
    border: none;
    width: 20px;
}
#MainRoot QHeaderView::section {
    background-color: #1D222C;
    color: #A8B3C4;
    border: none;
    border-right: 1px solid #2B3240;
    border-bottom: 1px solid #2B3240;
    padding: 5px 6px;
    font-weight: 600;
}
#MainRoot QProgressBar {
    background-color: #1A1E27;
    border: 1px solid #2C3442;
    border-radius: 5px;
    text-align: center;
    height: 18px;
    color: #FFFFFF;
    font-size: 11px;
}
#MainRoot QProgressBar::chunk {
    background-color: #329F8A;
    border-radius: 4px;
}
#MainRoot QScrollArea,
#MainRoot QScrollArea > QWidget,
#MainRoot QScrollArea > QWidget > QWidget {
    border: none;
    background-color: #15181F;
}
#MainRoot QScrollBar:vertical {
    background: #14171E;
    width: 9px;
    margin: 0;
}
#MainRoot QScrollBar::handle:vertical {
    background: #2F3747;
    border-radius: 4px;
    min-height: 24px;
}
#MainRoot QScrollBar::handle:vertical:hover {
    background: #445066;
}
#MainRoot QScrollBar::add-line:vertical, #MainRoot QScrollBar::sub-line:vertical {
    height: 0;
}
#MainRoot QSplitter::handle {
    background-color: #232833;
    width: 3px;
}
#MainRoot QCheckBox {
    spacing: 7px;
}
#MainRoot QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #3C4659;
    background-color: #12151B;
}
#MainRoot QCheckBox::indicator:checked {
    background-color: #329F8A;
    border-color: #4CC9B0;
}
#MainRoot QStatusBar {
    background-color: #15181F;
    color: #9AA4B2;
    border-top: 1px solid #252B36;
}
"""


def build_dark_palette() -> QtGui.QPalette:
    """Build a complete self-contained dark QPalette covering every standard Qt color role."""
    pal = QtGui.QPalette()
    Role = QtGui.QPalette.ColorRole
    Group = QtGui.QPalette.ColorGroup

    window = QtGui.QColor("#111317")
    window_text = QtGui.QColor("#E6EAF0")
    base = QtGui.QColor("#12151B")
    alt_base = QtGui.QColor("#1A1E26")
    tooltip_base = QtGui.QColor("#1E2430")
    tooltip_text = QtGui.QColor("#E6EAF0")
    text = QtGui.QColor("#E6EAF0")
    button = QtGui.QColor("#222733")
    button_text = QtGui.QColor("#E6EAF0")
    bright_text = QtGui.QColor("#FFFFFF")
    link = QtGui.QColor("#4CC9B0")
    highlight = QtGui.QColor("#2A8C7A")
    highlighted_text = QtGui.QColor("#FFFFFF")
    placeholder = QtGui.QColor("#6E7888")

    # Standard active/inactive roles
    for grp in (Group.Active, Group.Inactive):
        pal.setColor(grp, Role.Window, window)
        pal.setColor(grp, Role.WindowText, window_text)
        pal.setColor(grp, Role.Base, base)
        pal.setColor(grp, Role.AlternateBase, alt_base)
        pal.setColor(grp, Role.ToolTipBase, tooltip_base)
        pal.setColor(grp, Role.ToolTipText, tooltip_text)
        pal.setColor(grp, Role.Text, text)
        pal.setColor(grp, Role.Button, button)
        pal.setColor(grp, Role.ButtonText, button_text)
        pal.setColor(grp, Role.BrightText, bright_text)
        pal.setColor(grp, Role.Link, link)
        pal.setColor(grp, Role.Highlight, highlight)
        pal.setColor(grp, Role.HighlightedText, highlighted_text)
        pal.setColor(grp, Role.PlaceholderText, placeholder)
        pal.setColor(grp, Role.Light, QtGui.QColor("#2E3543"))
        pal.setColor(grp, Role.Midlight, QtGui.QColor("#242A36"))
        pal.setColor(grp, Role.Mid, QtGui.QColor("#1C2029"))
        pal.setColor(grp, Role.Dark, QtGui.QColor("#0D0F13"))
        pal.setColor(grp, Role.Shadow, QtGui.QColor("#08090C"))

    # Disabled roles
    disabled_fg = QtGui.QColor("#5C6575")
    pal.setColor(Group.Disabled, Role.Window, window)
    pal.setColor(Group.Disabled, Role.WindowText, disabled_fg)
    pal.setColor(Group.Disabled, Role.Base, QtGui.QColor("#15181F"))
    pal.setColor(Group.Disabled, Role.AlternateBase, alt_base)
    pal.setColor(Group.Disabled, Role.Text, disabled_fg)
    pal.setColor(Group.Disabled, Role.Button, QtGui.QColor("#1A1D24"))
    pal.setColor(Group.Disabled, Role.ButtonText, disabled_fg)
    pal.setColor(Group.Disabled, Role.Highlight, QtGui.QColor("#25333A"))
    pal.setColor(Group.Disabled, Role.HighlightedText, disabled_fg)
    pal.setColor(Group.Disabled, Role.PlaceholderText, QtGui.QColor("#4B5260"))
    return pal


# ---------------------------------------------------------------------------
# High-Contrast Non-Native Dark QFileDialog Helpers (Bypass KDE KFileDialog)
# ---------------------------------------------------------------------------
FILE_DIALOG_STYLESHEET = """
QFileDialog#LoFiFileDialog {
    background-color: #151820;
    color: #F0F4F8;
    font-family: "Noto Sans CJK SC", "Inter", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFileDialog#LoFiFileDialog QWidget {
    background-color: #151820;
    color: #F0F4F8;
}
QFileDialog#LoFiFileDialog QLabel {
    background-color: transparent;
    color: #DCE4EE;
    font-weight: 500;
}
QFileDialog#LoFiFileDialog QTreeView,
QFileDialog#LoFiFileDialog QListView {
    background-color: #101319;
    alternate-background-color: #161B24;
    color: #F0F4F8;
    border: 1px solid #30394A;
    border-radius: 6px;
    outline: none;
    selection-background-color: #2A8C7A;
    selection-color: #FFFFFF;
}
QFileDialog#LoFiFileDialog QTreeView::item,
QFileDialog#LoFiFileDialog QListView::item {
    padding: 4px 6px;
    color: #F0F4F8;
}
QFileDialog#LoFiFileDialog QTreeView::item:hover,
QFileDialog#LoFiFileDialog QListView::item:hover {
    background-color: #222B3B;
    color: #FFFFFF;
}
QFileDialog#LoFiFileDialog QTreeView::item:selected,
QFileDialog#LoFiFileDialog QListView::item:selected {
    background-color: #2A8C7A;
    color: #FFFFFF;
    font-weight: 600;
}
QFileDialog#LoFiFileDialog QTreeView::item:selected:!active,
QFileDialog#LoFiFileDialog QListView::item:selected:!active {
    background-color: #226B5D;
    color: #FFFFFF;
}
QFileDialog#LoFiFileDialog QHeaderView::section {
    background-color: #1D2330;
    color: #D2DCE8;
    border: none;
    border-right: 1px solid #2E3748;
    border-bottom: 1px solid #2E3748;
    padding: 5px 8px;
    font-weight: 600;
}
QFileDialog#LoFiFileDialog QLineEdit,
QFileDialog#LoFiFileDialog QComboBox {
    background-color: #0E1117;
    color: #F2F6FA;
    border: 1px solid #3A455A;
    border-radius: 5px;
    padding: 5px 8px;
    selection-background-color: #2A8C7A;
    selection-color: #FFFFFF;
}
QFileDialog#LoFiFileDialog QLineEdit:focus,
QFileDialog#LoFiFileDialog QComboBox:focus {
    border-color: #4CC9B0;
}
QFileDialog#LoFiFileDialog QComboBox QAbstractItemView {
    background-color: #141821;
    color: #F0F4F8;
    border: 1px solid #3A455A;
    selection-background-color: #2A8C7A;
    selection-color: #FFFFFF;
}
QFileDialog#LoFiFileDialog QPushButton {
    background-color: #242B38;
    color: #F0F4F8;
    border: 1px solid #3C475C;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 500;
    min-width: 72px;
}
QFileDialog#LoFiFileDialog QPushButton:hover {
    background-color: #2F3849;
    border-color: #4CC9B0;
    color: #FFFFFF;
}
QFileDialog#LoFiFileDialog QPushButton:pressed {
    background-color: #1B212C;
}
QFileDialog#LoFiFileDialog QPushButton:default {
    background-color: #2A8C7A;
    border-color: #4CC9B0;
    color: #FFFFFF;
    font-weight: 600;
}
QFileDialog#LoFiFileDialog QPushButton:disabled {
    background-color: #191D26;
    color: #636E80;
    border-color: #28303E;
}
QFileDialog#LoFiFileDialog QToolButton {
    background-color: #222835;
    color: #F0F4F8;
    border: 1px solid #384357;
    border-radius: 5px;
    padding: 4px;
}
QFileDialog#LoFiFileDialog QToolButton:hover {
    background-color: #2F384A;
    border-color: #4CC9B0;
}
QFileDialog#LoFiFileDialog QToolButton:checked {
    background-color: #1F4E46;
    border-color: #4CC9B0;
}
QFileDialog#LoFiFileDialog QScrollBar:vertical {
    background: #12151C;
    width: 10px;
    margin: 0;
}
QFileDialog#LoFiFileDialog QScrollBar::handle:vertical {
    background: #354054;
    border-radius: 4px;
    min-height: 24px;
}
QFileDialog#LoFiFileDialog QScrollBar::handle:vertical:hover {
    background: #4C5B75;
}
QFileDialog#LoFiFileDialog QScrollBar:horizontal {
    background: #12151C;
    height: 10px;
    margin: 0;
}
QFileDialog#LoFiFileDialog QScrollBar::handle:horizontal {
    background: #354054;
    border-radius: 4px;
    min-width: 24px;
}
QFileDialog#LoFiFileDialog QScrollBar::add-line,
QFileDialog#LoFiFileDialog QScrollBar::sub-line {
    width: 0;
    height: 0;
}
QFileDialog#LoFiFileDialog QSplitter::handle {
    background-color: #28303E;
    width: 3px;
}
"""


def _create_non_native_file_dialog(
    parent: QtWidgets.QWidget | None,
    title: str,
    start_dir: str,
    *,
    file_mode: QtWidgets.QFileDialog.FileMode,
    accept_mode: QtWidgets.QFileDialog.AcceptMode = QtWidgets.QFileDialog.AcceptMode.AcceptOpen,
    name_filter: str = "",
    selected_filename: str = "",
    default_suffix: str = "",
) -> QtWidgets.QFileDialog:
    """
    Create an isolated, high-contrast dark Qt QFileDialog with DontUseNativeDialog
    explicitly enabled so KDE KFileDialog is completely bypassed while preserving
    proper Wayland parent-child window stacking.
    """
    dlg = QtWidgets.QFileDialog(parent, title)
    dlg.setObjectName("LoFiFileDialog")
    dlg.setWindowModality(QtCore.Qt.WindowModality.WindowModal)

    options = QtWidgets.QFileDialog.Option.DontUseNativeDialog
    if file_mode == QtWidgets.QFileDialog.FileMode.Directory:
        options |= QtWidgets.QFileDialog.Option.ShowDirsOnly
    dlg.setOptions(options)
    dlg.setOption(QtWidgets.QFileDialog.Option.DontUseNativeDialog, True)

    dlg.setFileMode(file_mode)
    dlg.setAcceptMode(accept_mode)
    dlg.setViewMode(QtWidgets.QFileDialog.ViewMode.Detail)
    dlg.setPalette(build_dark_palette())
    dlg.setStyleSheet(FILE_DIALOG_STYLESHEET)
    dlg.resize(900, 580)

    resolved_dir = Path(start_dir) if start_dir else Path.home()
    if resolved_dir.exists() and resolved_dir.is_dir():
        dlg.setDirectory(str(resolved_dir))
    else:
        dlg.setDirectory(str(Path.home()))

    if name_filter:
        dlg.setNameFilter(name_filter)
    if default_suffix:
        dlg.setDefaultSuffix(default_suffix.lstrip("."))
    if selected_filename:
        dlg.selectFile(selected_filename)

    return dlg


def pick_open_file(
    parent: QtWidgets.QWidget | None,
    title: str,
    start_dir: str,
    name_filter: str,
) -> str:
    """Open single file picker using non-native high-contrast dark QFileDialog."""
    if start_dir:
        os.makedirs(start_dir, exist_ok=True)
    dlg = _create_non_native_file_dialog(
        parent,
        title,
        start_dir,
        file_mode=QtWidgets.QFileDialog.FileMode.ExistingFile,
        accept_mode=QtWidgets.QFileDialog.AcceptMode.AcceptOpen,
        name_filter=name_filter,
    )
    if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        files = dlg.selectedFiles()
        return files[0] if files else ""
    return ""


def pick_open_files(
    parent: QtWidgets.QWidget | None,
    title: str,
    start_dir: str,
    name_filter: str,
) -> list[str]:
    """Open multi-file picker using non-native high-contrast dark QFileDialog."""
    if start_dir:
        os.makedirs(start_dir, exist_ok=True)
    dlg = _create_non_native_file_dialog(
        parent,
        title,
        start_dir,
        file_mode=QtWidgets.QFileDialog.FileMode.ExistingFiles,
        accept_mode=QtWidgets.QFileDialog.AcceptMode.AcceptOpen,
        name_filter=name_filter,
    )
    if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        return dlg.selectedFiles()
    return []


def pick_save_file(
    parent: QtWidgets.QWidget | None,
    title: str,
    start_path: str,
    name_filter: str,
) -> str:
    """Open save-file picker using non-native high-contrast dark QFileDialog."""
    p = Path(start_path)
    parent_dir = str(p.parent) if p.parent and str(p.parent) != "." else str(EXPORTS_DIR)
    os.makedirs(parent_dir, exist_ok=True)
    dlg = _create_non_native_file_dialog(
        parent,
        title,
        parent_dir,
        file_mode=QtWidgets.QFileDialog.FileMode.AnyFile,
        accept_mode=QtWidgets.QFileDialog.AcceptMode.AcceptSave,
        name_filter=name_filter,
        selected_filename=p.name,
        default_suffix=p.suffix,
    )
    if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        files = dlg.selectedFiles()
        return files[0] if files else ""
    return ""


def pick_existing_directory(
    parent: QtWidgets.QWidget | None,
    title: str,
    start_dir: str,
) -> str:
    """Open directory picker using non-native high-contrast dark QFileDialog."""
    target_dir = start_dir or str(EXPORTS_DIR)
    os.makedirs(target_dir, exist_ok=True)
    dlg = _create_non_native_file_dialog(
        parent,
        title,
        target_dir,
        file_mode=QtWidgets.QFileDialog.FileMode.Directory,
        accept_mode=QtWidgets.QFileDialog.AcceptMode.AcceptOpen,
    )
    if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
        files = dlg.selectedFiles()
        return files[0] if files else ""
    return ""


def format_time(sec: float) -> str:
    sec = max(0.0, sec)
    m = int(sec // 60)
    s = sec - m * 60
    return f"{m:02d}:{s:04.1f}"


MAX_HISTORY_DEPTH = 40


@dataclass
class EditSnapshot:
    """Complete undo/redo snapshot of a media item's grading params, preset tag, and PR timeline segments."""

    params: FilterParams
    preset_key: str | None
    segmented_mode: bool
    segments: list[TimelineSegment]
    selected_segment_id: str | None

    def clone(self) -> "EditSnapshot":
        return EditSnapshot(
            params=self.params.copy(),
            preset_key=self.preset_key,
            segmented_mode=self.segmented_mode,
            segments=[
                TimelineSegment(
                    id=s.id,
                    start_ms=s.start_ms,
                    end_ms=s.end_ms,
                    params=s.params.copy(),
                    preset_key=s.preset_key,
                    label=s.label,
                    color_hex=s.color_hex,
                )
                for s in self.segments
            ],
            selected_segment_id=self.selected_segment_id,
        )

    def same_as(self, other: "EditSnapshot") -> bool:
        if (
            self.preset_key != other.preset_key
            or self.segmented_mode != other.segmented_mode
            or self.selected_segment_id != other.selected_segment_id
            or self.params.to_dict() != other.params.to_dict()
            or len(self.segments) != len(other.segments)
        ):
            return False
        for a, b in zip(self.segments, other.segments):
            if (
                a.id != b.id
                or a.start_ms != b.start_ms
                or a.end_ms != b.end_ms
                or a.preset_key != b.preset_key
                or a.label != b.label
                or a.color_hex != b.color_hex
                or a.params.to_dict() != b.params.to_dict()
            ):
                return False
        return True


@dataclass
class MediaItemState:
    """Independent per-media grading state, video timestamp, PR timeline segments, undo/redo history, batch selection, and export status."""

    key: str
    info: engine.MediaInfo
    params: FilterParams
    baseline_params: FilterParams
    preset_key: str | None = None
    timestamp: float = 0.0
    checked: bool = True
    exported: bool = False
    segmented_mode: bool = False
    segments: list[TimelineSegment] = field(default_factory=list)
    selected_segment_id: str | None = None
    undo_stack: list[EditSnapshot] = field(default_factory=list)
    redo_stack: list[EditSnapshot] = field(default_factory=list)

    @property
    def is_modified(self) -> bool:
        return self.segmented_mode or (self.params.to_dict() != self.baseline_params.to_dict())

    def active_export_segments(self) -> list[TimelineSegment] | None:
        if self.info.is_video and self.segmented_mode and self.segments:
            return self.segments
        return None

    @property
    def type_icon(self) -> str:
        return "🎬" if self.info.is_video else "🖼"

    @property
    def preset_label(self) -> str:
        if self.preset_key and self.preset_key in PRESET_BY_KEY:
            return PRESET_BY_KEY[self.preset_key].short_label
        return "自定义"

    @property
    def status_tag(self) -> str:
        parts: list[str] = []
        if self.exported:
            parts.append("✓已导")
        if self.is_modified:
            parts.append(f"●已调·{self.preset_label}")
        else:
            parts.append(self.preset_label)
        return " ".join(parts)

    def strip_text(self) -> str:
        name = self.info.path.name
        if len(name) > 22:
            name = name[:13] + "…" + name[-8:]
        return f"{self.type_icon} {name}  [{self.status_tag}]"

    def batch_text(self) -> str:
        return f"{self.type_icon} {self.info.path.name}   [{self.status_tag}]   ({self.info.path.parent.name})"

    def tooltip_text(self) -> str:
        kind = f"视频 {self.info.width}×{self.info.height} {self.info.fps:.1f}fps" if self.info.is_video else f"图片 {self.info.width}×{self.info.height}"
        state = "已自定义微调" if self.is_modified else f"模板: {self.preset_label}"
        exp = " · 本次已导出" if self.exported else ""
        return f"{self.info.path}\n{kind}\n参数状态: {state}{exp}"


# ---------------------------------------------------------------------------
# Custom Interactive Comparison Preview Canvas (Side-by-Side + Split Wipe)
# ---------------------------------------------------------------------------
class ComparisonPreviewWidget(QtWidgets.QWidget):
    """Dual-pane side-by-side AND interactive split-wipe comparison canvas with drag-and-drop."""

    filesDropped = QtCore.Signal(list)

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.setMinimumSize(480, 320)
        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)

        self._orig_pixmap: QtGui.QPixmap | None = None
        self._proc_pixmap: QtGui.QPixmap | None = None
        self._mode: str = "side_by_side"  # "side_by_side" | "split"
        self._split_ratio: float = 0.5
        self._dragging_split: bool = False
        self._drag_hover: bool = False
        self._rendering: bool = False
        self._status_overlay: str = ""
        self._last_img_rect = QtCore.QRect()

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        self.update()

    def set_original(self, pixmap: QtGui.QPixmap | None) -> None:
        self._orig_pixmap = pixmap
        self.update()

    def set_processed(self, pixmap: QtGui.QPixmap | None) -> None:
        self._proc_pixmap = pixmap
        self._rendering = False
        self.update()

    def set_rendering(self, rendering: bool, text: str = "实时渲染中...") -> None:
        self._rendering = rendering
        self._status_overlay = text
        self.update()

    # --- Drag & Drop ---
    def dragEnterEvent(self, event: QtGui.QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    ext = Path(url.toLocalFile()).suffix.lower()
                    if ext in engine.SUPPORTED_EXTENSIONS or ext == ".json":
                        self._drag_hover = True
                        event.acceptProposedAction()
                        self.update()
                        return
        event.ignore()

    def dragLeaveEvent(self, event: QtGui.QDragLeaveEvent) -> None:
        self._drag_hover = False
        self.update()

    def dropEvent(self, event: QtGui.QDropEvent) -> None:
        self._drag_hover = False
        self.update()
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.filesDropped.emit(paths)
            event.acceptProposedAction()

    # --- Split Wipe Mouse Handling ---
    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._mode == "split" and event.button() == QtCore.Qt.MouseButton.LeftButton:
            if self._last_img_rect.isValid() and self._last_img_rect.width() > 0:
                self._dragging_split = True
                self._update_split_from_x(event.position().x())

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._mode == "split":
            if self._dragging_split:
                self._update_split_from_x(event.position().x())
            elif self._last_img_rect.contains(event.position().toPoint()):
                self.setCursor(QtCore.Qt.CursorShape.SplitHCursor)
            else:
                self.unsetCursor()
        else:
            self.unsetCursor()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        self._dragging_split = False

    def _update_split_from_x(self, x: float) -> None:
        r = self._last_img_rect
        if r.width() <= 0:
            return
        self._split_ratio = max(0.02, min(0.98, (x - r.left()) / r.width()))
        self.update()

    # --- Paint ---
    def paintEvent(self, event: QtGui.QPaintEvent) -> None:
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, True)

        rect = self.rect()
        # Background
        painter.fillRect(rect, QtGui.QColor("#0C0E12"))
        pen_border = QtGui.QPen(
            QtGui.QColor("#4CC9B0" if self._drag_hover else "#252B36"),
            2 if self._drag_hover else 1,
        )
        painter.setPen(pen_border)
        painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 8, 8)

        if self._orig_pixmap is None or self._orig_pixmap.isNull():
            self._draw_empty_state(painter, rect)
            return

        proc = self._proc_pixmap if (self._proc_pixmap and not self._proc_pixmap.isNull()) else self._orig_pixmap

        if self._mode == "side_by_side":
            self._paint_side_by_side(painter, rect, self._orig_pixmap, proc)
        else:
            self._paint_split_wipe(painter, rect, self._orig_pixmap, proc)

        if self._rendering:
            self._draw_pill(
                painter,
                QtCore.QPoint(rect.center().x() - 62, rect.bottom() - 36),
                self._status_overlay,
                bg=QtGui.QColor(22, 34, 34, 215),
                fg=QtGui.QColor("#6CE5CC"),
            )

    def _draw_empty_state(self, painter: QtGui.QPainter, rect: QtCore.QRect) -> None:
        painter.setPen(QtGui.QColor("#4CC9B0" if self._drag_hover else "#697588"))
        f = painter.font()
        f.setPointSize(14)
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(
            rect.adjusted(20, -24, -20, 0),
            QtCore.Qt.AlignmentFlag.AlignCenter,
            "拖入视频 / 图片文件至此开始实时对比预览",
        )
        f.setPointSize(11)
        f.setBold(False)
        painter.setFont(f)
        painter.setPen(QtGui.QColor("#6E7888"))
        painter.drawText(
            rect.adjusted(20, 34, -20, 0),
            QtCore.Qt.AlignmentFlag.AlignCenter,
            "支持 .mp4 / .mkv / .mov / .jpg / .png   ·   也可直接拖入 .json 预设文件",
        )

    def _fit_rect(self, bounds: QtCore.QRect, img_size: QtCore.QSize) -> QtCore.QRect:
        if img_size.isEmpty() or bounds.isEmpty():
            return QtCore.QRect()
        scaled = img_size.scaled(bounds.size(), QtCore.Qt.AspectRatioMode.KeepAspectRatio)
        x = bounds.x() + (bounds.width() - scaled.width()) // 2
        y = bounds.y() + (bounds.height() - scaled.height()) // 2
        return QtCore.QRect(x, y, scaled.width(), scaled.height())

    def _draw_pill(
        self,
        painter: QtGui.QPainter,
        pos: QtCore.QPoint,
        text: str,
        bg: QtGui.QColor = QtGui.QColor(15, 18, 24, 195),
        fg: QtGui.QColor = QtGui.QColor("#DCE3EC"),
    ) -> None:
        f = painter.font()
        f.setPointSize(10)
        f.setBold(True)
        painter.setFont(f)
        fm = QtGui.QFontMetrics(f)
        tw = fm.horizontalAdvance(text)
        th = fm.height()
        box = QtCore.QRect(pos.x(), pos.y(), tw + 18, th + 8)
        painter.setPen(QtGui.QPen(QtGui.QColor(70, 82, 100, 170), 1))
        painter.setBrush(bg)
        painter.drawRoundedRect(box, 5, 5)
        painter.setPen(fg)
        painter.drawText(box, QtCore.Qt.AlignmentFlag.AlignCenter, text)

    def _paint_side_by_side(
        self,
        painter: QtGui.QPainter,
        rect: QtCore.QRect,
        orig: QtGui.QPixmap,
        proc: QtGui.QPixmap,
    ) -> None:
        pad = 10
        gap = 8
        half_w = (rect.width() - pad * 2 - gap) // 2
        h = rect.height() - pad * 2

        left_box = QtCore.QRect(pad, pad, half_w, h)
        right_box = QtCore.QRect(pad + half_w + gap, pad, half_w, h)

        # Divider line between panes
        mid_x = pad + half_w + gap // 2
        painter.setPen(QtGui.QPen(QtGui.QColor("#252C38"), 1))
        painter.drawLine(mid_x, pad, mid_x, rect.height() - pad)

        lr = self._fit_rect(left_box, orig.size())
        rr = self._fit_rect(right_box, proc.size())

        painter.drawPixmap(lr, orig)
        painter.drawPixmap(rr, proc)

        self._draw_pill(painter, QtCore.QPoint(left_box.left() + 8, left_box.top() + 8), "原片 · BEFORE")
        self._draw_pill(
            painter,
            QtCore.QPoint(right_box.left() + 8, right_box.top() + 8),
            "滤镜预览 · AFTER",
            bg=QtGui.QColor(20, 42, 40, 205),
            fg=QtGui.QColor("#6CE5CC"),
        )

    def _paint_split_wipe(
        self,
        painter: QtGui.QPainter,
        rect: QtCore.QRect,
        orig: QtGui.QPixmap,
        proc: QtGui.QPixmap,
    ) -> None:
        bounds = rect.adjusted(10, 10, -10, -10)
        img_rect = self._fit_rect(bounds, orig.size())
        self._last_img_rect = img_rect
        if img_rect.isEmpty():
            return

        split_x = int(img_rect.left() + img_rect.width() * self._split_ratio)

        # Draw processed on full rect, then clip original on left side
        painter.drawPixmap(img_rect, proc)
        painter.save()
        painter.setClipRect(QtCore.QRect(img_rect.left(), img_rect.top(), split_x - img_rect.left(), img_rect.height()))
        painter.drawPixmap(img_rect, orig)
        painter.restore()

        # Draw split handle line
        painter.setPen(QtGui.QPen(QtGui.QColor("#4CC9B0"), 2))
        painter.drawLine(split_x, img_rect.top(), split_x, img_rect.bottom())

        # Handle circle knob
        cy = img_rect.center().y()
        painter.setBrush(QtGui.QColor("#142524"))
        painter.setPen(QtGui.QPen(QtGui.QColor("#6CE5CC"), 2))
        painter.drawEllipse(QtCore.QPoint(split_x, cy), 13, 13)
        painter.setPen(QtGui.QColor("#E8F5F3"))
        f = painter.font()
        f.setPointSize(9)
        f.setBold(True)
        painter.setFont(f)
        painter.drawText(QtCore.QRect(split_x - 12, cy - 10, 24, 20), QtCore.Qt.AlignmentFlag.AlignCenter, "⇆")

        self._draw_pill(painter, QtCore.QPoint(img_rect.left() + 8, img_rect.top() + 8), "原片 · BEFORE")
        self._draw_pill(
            painter,
            QtCore.QPoint(max(img_rect.left() + 120, img_rect.right() - 128), img_rect.top() + 8),
            "滤镜预览 · AFTER",
            bg=QtGui.QColor(20, 42, 40, 205),
            fg=QtGui.QColor("#6CE5CC"),
        )


# ---------------------------------------------------------------------------
# Reusable Precision Parameter Slider Row (with Click-to-Type Inline Input)
# ---------------------------------------------------------------------------
class InlineNumericLabel(QtWidgets.QStackedWidget):
    """Clickable numeric readout that turns into an inline QLineEdit with boundary clamping."""

    valueCommitted = QtCore.Signal(float)

    def __init__(
        self,
        min_val: float,
        max_val: float,
        decimals: int = 2,
        suffix: str = "",
        formatter=None,
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._min = float(min_val)
        self._max = float(max_val)
        self._decimals = int(decimals)
        self._suffix = suffix
        self._formatter = formatter
        self._current_val: float = self._min
        self._editing: bool = False

        self.setSizePolicy(QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Fixed)
        self.setFixedHeight(22)

        # Page 0: Clickable display readout
        self._btn = QtWidgets.QPushButton()
        self._btn.setCursor(QtCore.Qt.CursorShape.PointingHandCursor)
        self._btn.setFlat(True)
        self._btn.setStyleSheet(
            "QPushButton {"
            "  font-family: 'JetBrains Mono', monospace;"
            "  color: #8CD6C7;"
            "  font-size: 12px;"
            "  background: transparent;"
            "  border: 1px solid transparent;"
            "  border-radius: 4px;"
            "  padding: 1px 5px;"
            "  text-align: right;"
            "}"
            "QPushButton:hover {"
            "  background-color: #212836;"
            "  border-color: #3D5266;"
            "  color: #B4F0E3;"
            "}"
        )
        range_hint = f"{self._fmt_raw(self._min)} ~ {self._fmt_raw(self._max)}{self._suffix}"
        self._btn.setToolTip(f"点击直接输入数值（范围: {range_hint}，超界自动取边界值）")
        self._btn.clicked.connect(self.begin_edit)

        # Page 1: Inline numeric editor
        self._edit = QtWidgets.QLineEdit()
        self._edit.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
        self._edit.setFixedHeight(22)
        self._edit.setMinimumWidth(68)
        self._edit.setMaximumWidth(112)
        self._edit.setStyleSheet(
            "QLineEdit {"
            "  font-family: 'JetBrains Mono', monospace;"
            "  font-size: 12px;"
            "  color: #FFFFFF;"
            "  background-color: #0E1218;"
            "  border: 1px solid #4CC9B0;"
            "  border-radius: 4px;"
            "  padding: 0px 5px;"
            "  selection-background-color: #2A8C7A;"
            "}"
        )
        self._edit.installEventFilter(self)
        self._edit.returnPressed.connect(self._commit_edit)
        self._edit.editingFinished.connect(self._commit_edit)

        self.addWidget(self._btn)
        self.addWidget(self._edit)
        self.setCurrentIndex(0)

    def _fmt_raw(self, val: float) -> str:
        if self._decimals == 0:
            return str(int(round(val)))
        return f"{val:.{self._decimals}f}"

    def _fmt_display(self, val: float) -> str:
        if self._formatter is not None:
            return str(self._formatter(val))
        return f"{self._fmt_raw(val)}{self._suffix}"

    def set_display_value(self, val: float) -> None:
        self._current_val = max(self._min, min(self._max, float(val)))
        self._btn.setText(self._fmt_display(self._current_val))

    def begin_edit(self) -> None:
        if self._editing:
            return
        self._editing = True
        self._edit.setText(self._fmt_raw(self._current_val))
        self.setCurrentIndex(1)
        self._edit.setFocus(QtCore.Qt.FocusReason.MouseFocusReason)
        self._edit.selectAll()

    def cancel_edit(self) -> None:
        if not self._editing:
            return
        self._editing = False
        self.setCurrentIndex(0)

    def _parse_and_clamp(self, raw_text: str) -> float | None:
        txt = raw_text.strip()
        if not txt:
            return None
        # Allow users to optionally type unit suffixes like "1000px", "10°", "0.5 rad"
        for unit in (self._suffix.strip(), "px", "rad", "°", "%"):
            if unit and txt.lower().endswith(unit.lower()):
                txt = txt[: -len(unit)].strip()
        try:
            val = float(txt)
        except ValueError:
            return None
        if not math.isfinite(val):
            return None
        clamped = max(self._min, min(self._max, val))
        if self._decimals == 0:
            clamped = float(int(round(clamped)))
        return clamped

    def _commit_edit(self) -> None:
        if not self._editing:
            return
        self._editing = False
        parsed = self._parse_and_clamp(self._edit.text())
        self.setCurrentIndex(0)
        if parsed is None:
            # Invalid input: cleanly restore current display
            self._btn.setText(self._fmt_display(self._current_val))
            return
        self._current_val = parsed
        self._btn.setText(self._fmt_display(parsed))
        self.valueCommitted.emit(parsed)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:
        if watched is self._edit and event.type() == QtCore.QEvent.Type.KeyPress:
            key_ev = event  # type: ignore[assignment]
            if key_ev.key() == QtCore.Qt.Key.Key_Escape:
                self.cancel_edit()
                return True
        return super().eventFilter(watched, event)


class ParamSliderRow(QtWidgets.QWidget):
    """Labeled slider with click-to-edit numeric readout pill and reset button."""

    valueChanged = QtCore.Signal(float)
    dragStarted = QtCore.Signal()
    dragFinished = QtCore.Signal()

    def __init__(
        self,
        label: str,
        min_val: float,
        max_val: float,
        default_val: float,
        step: float = 0.01,
        suffix: str = "",
        decimals: int = 2,
        tooltip: str = "",
        parent: QtWidgets.QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._min = float(min_val)
        self._max = float(max_val)
        self._default = float(default_val)
        self._step = float(step)
        self._suffix = suffix
        self._decimals = int(decimals)
        self._ticks = max(1, int(round((max_val - min_val) / step)))
        self._value: float = float(default_val)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 4)
        layout.setSpacing(3)

        top = QtWidgets.QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self._lbl = QtWidgets.QLabel(label)
        self._lbl.setToolTip(tooltip)

        self._val_editor = InlineNumericLabel(
            min_val=self._min,
            max_val=self._max,
            decimals=self._decimals,
            suffix=self._suffix,
        )
        self._val_editor.valueCommitted.connect(self._on_manual_input)

        self._reset_btn = QtWidgets.QPushButton("↺")
        self._reset_btn.setObjectName("TinyResetBtn")
        self._reset_btn.setFixedSize(20, 18)
        self._reset_btn.setToolTip("点击重置为默认值")
        self._reset_btn.clicked.connect(self.reset_default)

        top.addWidget(self._lbl, 1)
        top.addWidget(self._val_editor)
        top.addWidget(self._reset_btn)

        self._slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self._slider.setRange(0, self._ticks)
        self._slider.setToolTip(tooltip)
        self._slider.sliderPressed.connect(self.dragStarted.emit)
        self._slider.sliderReleased.connect(self.dragFinished.emit)
        self._slider.valueChanged.connect(self._on_tick_changed)

        layout.addLayout(top)
        layout.addWidget(self._slider)

        self.set_value(default_val, silent=True)

    def _tick_to_val(self, tick: int) -> float:
        val = self._min + tick * self._step
        clamped = max(self._min, min(self._max, val))
        if self._decimals == 0:
            return float(int(round(clamped)))
        return round(clamped, max(self._decimals, 4))

    def _val_to_tick(self, val: float) -> int:
        clamped = max(self._min, min(self._max, val))
        return int(round((clamped - self._min) / self._step))

    def _on_tick_changed(self, tick: int) -> None:
        val = self._tick_to_val(tick)
        self._value = val
        self._val_editor.set_display_value(val)
        self.valueChanged.emit(val)

    def _on_manual_input(self, val: float) -> None:
        clamped = max(self._min, min(self._max, float(val)))
        if self._decimals == 0:
            clamped = float(int(round(clamped)))
        self.dragStarted.emit()
        self._value = clamped
        self._val_editor.set_display_value(clamped)
        self._slider.blockSignals(True)
        self._slider.setValue(self._val_to_tick(clamped))
        self._slider.blockSignals(False)
        self.valueChanged.emit(clamped)
        self.dragFinished.emit()

    def value(self) -> float:
        return self._value

    def set_value(self, val: float, silent: bool = False) -> None:
        clamped = max(self._min, min(self._max, float(val)))
        if self._decimals == 0:
            clamped = float(int(round(clamped)))
        self._value = clamped
        self._val_editor.set_display_value(clamped)
        tick = self._val_to_tick(clamped)
        self._slider.blockSignals(True)
        self._slider.setValue(tick)
        self._slider.blockSignals(False)
        if not silent:
            self.valueChanged.emit(clamped)

    def reset_default(self) -> None:
        self.dragStarted.emit()
        self.set_value(self._default, silent=False)
        self.dragFinished.emit()


# ---------------------------------------------------------------------------
# Background Workers (Non-blocking UI)
# ---------------------------------------------------------------------------
class PremiereTimelineWidget(QtWidgets.QWidget):
    """Adobe Premiere Pro style multi-segment filter track with playhead scrub, trim handles, and clip move."""

    playheadChanged = QtCore.Signal(int)     # timestamp_ms
    segmentSelected = QtCore.Signal(str)     # segment id
    segmentsChanged = QtCore.Signal()        # emitted after trim/move
    segmentsDragStarted = QtCore.Signal()    # emitted on press before trim/move
    segmentsDragFinished = QtCore.Signal()   # emitted on release after trim/move

    RULER_H = 22
    TRACK_TOP = 26
    TRACK_H = 38
    MIN_SEG_MS = 200
    HANDLE_W = 10

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(74)
        self.setMaximumHeight(78)
        self.setMouseTracking(True)
        self.duration_ms: int = 1000
        self.playhead_ms: int = 0
        self.segments: list[TimelineSegment] = []
        self.selected_id: str | None = None

        self._drag_mode: str | None = None  # "playhead" | "trim_l" | "trim_r" | "move"
        self._drag_seg_id: str | None = None
        self._drag_start_x: float = 0.0
        self._orig_start_ms: int = 0
        self._orig_end_ms: int = 0

    def set_state(
        self,
        duration_ms: int,
        playhead_ms: int,
        segments: list[TimelineSegment],
        selected_id: str | None,
    ) -> None:
        self.duration_ms = max(200, int(duration_ms))
        self.playhead_ms = max(0, min(self.duration_ms, int(playhead_ms)))
        self.segments = segments
        self.selected_id = selected_id
        self.update()

    def _track_rect(self) -> QtCore.QRectF:
        return QtCore.QRectF(48.0, float(self.TRACK_TOP), max(40.0, self.width() - 58.0), float(self.TRACK_H))

    def _ms_to_x(self, ms: int) -> float:
        r = self._track_rect()
        frac = max(0.0, min(1.0, ms / float(max(1, self.duration_ms))))
        return r.left() + frac * r.width()

    def _x_to_ms(self, x: float) -> int:
        r = self._track_rect()
        frac = max(0.0, min(1.0, (x - r.left()) / max(1.0, r.width())))
        return int(round(frac * self.duration_ms))

    def _snap_ms(self, candidate_ms: int) -> int:
        r = self._track_rect()
        snap_ms = int(round((10.0 / max(1.0, r.width())) * self.duration_ms))
        if abs(candidate_ms - self.playhead_ms) <= snap_ms:
            return self.playhead_ms
        return candidate_ms

    def _hit_test(self, pos: QtCore.QPointF) -> tuple[str, str | None]:
        r = self._track_rect()
        if pos.y() <= self.TRACK_TOP:
            return "playhead", None
        if r.top() <= pos.y() <= r.bottom():
            for seg in self.segments:
                x1 = self._ms_to_x(seg.start_ms)
                x2 = self._ms_to_x(seg.end_ms)
                if x1 - 4 <= pos.x() <= x1 + self.HANDLE_W:
                    return "trim_l", seg.id
                if x2 - self.HANDLE_W <= pos.x() <= x2 + 4:
                    return "trim_r", seg.id
                if x1 < pos.x() < x2:
                    return "move", seg.id
        return "playhead", None

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:
        if event.button() != QtCore.Qt.MouseButton.LeftButton:
            return
        pos = event.position()
        mode, seg_id = self._hit_test(pos)
        self._drag_mode = mode
        self._drag_seg_id = seg_id
        self._drag_start_x = pos.x()
        if mode == "playhead":
            self.playhead_ms = self._x_to_ms(pos.x())
            self.playheadChanged.emit(self.playhead_ms)
            self.update()
        elif seg_id:
            self.selected_id = seg_id
            seg = next((s for s in self.segments if s.id == seg_id), None)
            if seg:
                self._orig_start_ms = seg.start_ms
                self._orig_end_ms = seg.end_ms
            self.segmentsDragStarted.emit()
            self.segmentSelected.emit(seg_id)
            self.update()

    def mouseMoveEvent(self, event: QtGui.QMouseEvent) -> None:
        pos = event.position()
        if not self._drag_mode:
            mode, _ = self._hit_test(pos)
            if mode in ("trim_l", "trim_r"):
                self.setCursor(QtCore.Qt.CursorShape.SizeHorCursor)
            elif mode == "move":
                self.setCursor(QtCore.Qt.CursorShape.OpenHandCursor)
            else:
                self.setCursor(QtCore.Qt.CursorShape.ArrowCursor)
            return

        if self._drag_mode == "playhead":
            self.playhead_ms = self._x_to_ms(pos.x())
            self.playheadChanged.emit(self.playhead_ms)
            self.update()
            return

        seg = next((s for s in self.segments if s.id == self._drag_seg_id), None)
        if not seg:
            return

        others = sorted([s for s in self.segments if s.id != seg.id], key=lambda s: s.start_ms)
        left_bound = 0
        right_bound = self.duration_ms
        for o in others:
            if o.end_ms <= self._orig_start_ms:
                left_bound = max(left_bound, o.end_ms)
            if o.start_ms >= self._orig_end_ms:
                right_bound = min(right_bound, o.start_ms)

        r = self._track_rect()
        delta_ms = int(round(((pos.x() - self._drag_start_x) / max(1.0, r.width())) * self.duration_ms))

        if self._drag_mode == "trim_l":
            cand = self._snap_ms(self._orig_start_ms + delta_ms)
            seg.start_ms = max(left_bound, min(self._orig_end_ms - self.MIN_SEG_MS, cand))
        elif self._drag_mode == "trim_r":
            cand = self._snap_ms(self._orig_end_ms + delta_ms)
            seg.end_ms = max(self._orig_start_ms + self.MIN_SEG_MS, min(right_bound, cand))
        elif self._drag_mode == "move":
            self.setCursor(QtCore.Qt.CursorShape.ClosedHandCursor)
            span = self._orig_end_ms - self._orig_start_ms
            cand_s = self._snap_ms(self._orig_start_ms + delta_ms)
            cand_s = max(left_bound, min(right_bound - span, cand_s))
            seg.start_ms = cand_s
            seg.end_ms = cand_s + span

        self.segmentsChanged.emit()
        self.update()

    def mouseReleaseEvent(self, event: QtGui.QMouseEvent) -> None:
        if self._drag_mode:
            was_seg_drag = self._drag_mode in ("trim_l", "trim_r", "move")
            self._drag_mode = None
            self._drag_seg_id = None
            self.setCursor(QtCore.Qt.CursorShape.ArrowCursor)
            if was_seg_drag:
                self.segmentsDragFinished.emit()
        super().mouseReleaseEvent(event)

    def paintEvent(self, _event: QtGui.QPaintEvent) -> None:
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()

        # Background
        p.fillRect(0, 0, w, h, QtGui.QColor("#0F1218"))
        r = self._track_rect()

        # Ruler strip
        p.fillRect(QtCore.QRectF(0, 0, w, self.RULER_H), QtGui.QColor("#161A22"))
        p.setPen(QtGui.QPen(QtGui.QColor("#2B3240"), 1))
        p.drawLine(0, self.RULER_H, w, self.RULER_H)

        # Track header label "V1 FX"
        p.fillRect(QtCore.QRectF(0, self.TRACK_TOP, 44, self.TRACK_H), QtGui.QColor("#1A202B"))
        p.setPen(QtGui.QColor("#4CC9B0"))
        font_hdr = QtGui.QFont("JetBrains Mono", 8, QtGui.QFont.Weight.Bold)
        p.setFont(font_hdr)
        p.drawText(QtCore.QRectF(2, self.TRACK_TOP, 40, self.TRACK_H), QtCore.Qt.AlignmentFlag.AlignCenter, "V1 FX")

        # Track lane backdrop
        p.fillRect(r, QtGui.QColor("#141820"))
        p.setPen(QtGui.QPen(QtGui.QColor("#262D3B"), 1))
        p.drawRoundedRect(r, 4, 4)

        # Ruler time ticks
        font_tick = QtGui.QFont("JetBrains Mono", 8)
        p.setFont(font_tick)
        tick_count = max(4, min(10, int(r.width() // 85)))
        for i in range(tick_count + 1):
            t_ms = int(round((i / tick_count) * self.duration_ms))
            tx = self._ms_to_x(t_ms)
            p.setPen(QtGui.QColor("#495569"))
            p.drawLine(QtCore.QPointF(tx, self.RULER_H - 6), QtCore.QPointF(tx, self.RULER_H))
            p.setPen(QtGui.QColor("#8C98AC"))
            lbl = format_time(t_ms / 1000.0)
            p.drawText(QtCore.QRectF(tx - 24, 2, 48, 14), QtCore.Qt.AlignmentFlag.AlignCenter, lbl)

        # Draw Premiere colored filter clip segments
        font_clip = QtGui.QFont("Noto Sans CJK SC", 9, QtGui.QFont.Weight.DemiBold)
        p.setFont(font_clip)
        for seg in sorted(self.segments, key=lambda s: s.start_ms):
            x1 = self._ms_to_x(seg.start_ms)
            x2 = self._ms_to_x(seg.end_ms)
            cw = max(6.0, x2 - x1)
            crect = QtCore.QRectF(x1, r.top() + 2, cw, r.height() - 4)
            base_col = QtGui.QColor(seg.color_hex)
            if not base_col.isValid():
                base_col = QtGui.QColor("#3B82C4")
            is_sel = seg.id == self.selected_id
            fill = QtGui.QColor(base_col)
            fill.setAlpha(225 if is_sel else 175)

            p.setBrush(fill)
            p.setPen(QtGui.QPen(QtGui.QColor("#FFFFFF") if is_sel else base_col.lighter(135), 2.0 if is_sel else 1.0))
            p.drawRoundedRect(crect, 5, 5)

            # Left & right trim handle bars
            if cw >= 22:
                handle_col = QtGui.QColor(255, 255, 255, 190 if is_sel else 110)
                p.fillRect(QtCore.QRectF(crect.left() + 2, crect.top() + 7, 3, crect.height() - 14), handle_col)
                p.fillRect(QtCore.QRectF(crect.right() - 5, crect.top() + 7, 3, crect.height() - 14), handle_col)

            # Clip preset label
            if cw >= 36:
                p.setPen(QtGui.QColor("#FFFFFF"))
                txt_rect = crect.adjusted(8, 0, -8, 0)
                elided = p.fontMetrics().elidedText(
                    seg.label, QtCore.Qt.TextElideMode.ElideRight, int(txt_rect.width())
                )
                p.drawText(txt_rect, QtCore.Qt.AlignmentFlag.AlignCenter, elided)

        # Playhead needle + top cap
        px = self._ms_to_x(self.playhead_ms)
        cap = QtGui.QPolygonF([
            QtCore.QPointF(px - 6, 2),
            QtCore.QPointF(px + 6, 2),
            QtCore.QPointF(px + 6, 10),
            QtCore.QPointF(px, 16),
            QtCore.QPointF(px - 6, 10),
        ])
        p.setBrush(QtGui.QColor("#F5A962"))
        p.setPen(QtCore.Qt.PenStyle.NoPen)
        p.drawPolygon(cap)
        p.setPen(QtGui.QPen(QtGui.QColor("#F5A962"), 2.0))
        p.drawLine(QtCore.QPointF(px, 15), QtCore.QPointF(px, h - 2))
        p.end()


class PreviewRenderWorker(QtCore.QThread):
    """Renders a single preview frame via FFmpeg BMP pipe in a background thread."""

    finishedRender = QtCore.Signal(int, QtGui.QImage, float, list, str)

    def __init__(
        self,
        seq: int,
        base_frame_path: Path,
        base_w: int,
        base_h: int,
        src_w: int,
        src_h: int,
        params: FilterParams,
        is_video: bool,
        seed_offset: int = 0,
    ) -> None:
        super().__init__()
        self.seq = seq
        self.base_frame_path = base_frame_path
        self.base_w = base_w
        self.base_h = base_h
        self.src_w = src_w
        self.src_h = src_h
        self.params = params
        self.is_video = is_video
        self.seed_offset = seed_offset
        self._proc: subprocess.Popen[bytes] | None = None
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except OSError:
                pass

    def run(self) -> None:
        t0 = time.perf_counter()
        try:
            self._proc, fg = engine.start_preview_render_process(
                self.base_frame_path,
                self.base_w,
                self.base_h,
                self.src_w,
                self.src_h,
                self.params,
                self.is_video,
                seed_offset=self.seed_offset,
            )
            out, err = self._proc.communicate(timeout=20)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            if self._cancelled:
                return
            if self._proc.returncode != 0:
                self.finishedRender.emit(
                    self.seq,
                    QtGui.QImage(),
                    elapsed_ms,
                    fg.active_nodes,
                    err.decode("utf-8", errors="replace").strip() or "FFmpeg 渲染失败",
                )
                return
            img = QtGui.QImage.fromData(out, "BMP")
            if img.isNull():
                self.finishedRender.emit(self.seq, QtGui.QImage(), elapsed_ms, fg.active_nodes, "无法解码预览帧")
                return
            self.finishedRender.emit(self.seq, img, elapsed_ms, fg.active_nodes, "")
        except Exception as exc:
            if not self._cancelled:
                self.finishedRender.emit(self.seq, QtGui.QImage(), 0.0, [], str(exc))


class ExportTaskWorker(QtCore.QThread):
    """Handles single export, 3-second test clip, or per-item batch queue export with progress."""

    progressChanged = QtCore.Signal(int, str)      # percentage, status text
    itemFinished = QtCore.Signal(str, bool)        # media_key, ok
    finishedTask = QtCore.Signal(bool, str, str)   # ok, message, primary output path

    def __init__(self, jobs: list[tuple[list[str], float, Path, str, str | None]]) -> None:
        """jobs: list of (ffmpeg_cmd, duration_sec, output_path, display_name, media_key)"""
        super().__init__()
        self.jobs = jobs
        self._cancel = False

    def request_cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:
        total = len(self.jobs)
        last_out = ""
        succeeded = 0
        failed: list[str] = []

        for idx, (cmd, dur, out_path, label, media_key) in enumerate(self.jobs):
            if self._cancel:
                self.finishedTask.emit(
                    False,
                    f"导出已取消（已完成 {succeeded}/{total}，失败 {len(failed)}）",
                    last_out,
                )
                return

            os.makedirs(str(out_path.parent), exist_ok=True)
            base_pct = (idx / total) * 100.0
            span = 100.0 / total
            self.progressChanged.emit(int(base_pct), f"[{idx + 1}/{total}] 正在渲染: {label}")

            def _on_prog(p: float, b=base_pct, s=span, i=idx, l=label) -> None:
                self.progressChanged.emit(int(b + (p / 100.0) * s), f"[{i + 1}/{total}] 正在渲染: {l} ({p:.0f}%)")

            ok, err = engine.run_ffmpeg_with_progress(
                cmd,
                total_duration=dur,
                on_progress=_on_prog,
                cancel_flag=lambda: self._cancel,
            )
            if media_key:
                self.itemFinished.emit(media_key, ok)
            if ok:
                succeeded += 1
                last_out = str(out_path)
            else:
                if self._cancel:
                    self.finishedTask.emit(
                        False,
                        f"导出已取消（已完成 {succeeded}/{total}，失败 {len(failed)}）",
                        last_out,
                    )
                    return
                failed.append(f"{label}: {err}")

        self.progressChanged.emit(100, f"全部处理完成（成功 {succeeded}，失败 {len(failed)}）")
        if failed:
            summary = f"批量导出完成：成功 {succeeded} 个，失败 {len(failed)} 个\n" + "\n".join(failed[:5])
            self.finishedTask.emit(False, summary, last_out)
        else:
            msg = f"批量导出完成：成功 {succeeded} 个，失败 0 个" if total > 1 else f"导出完成: {last_out}"
            self.finishedTask.emit(True, msg, last_out)


class FFmpegInitWorker(QtCore.QThread):
    """Runs FFmpeg resolution / optional auto-fetch into bin/ and capability self-check off the GUI thread."""

    statusUpdate = QtCore.Signal(str)
    finishedInit = QtCore.Signal(object)  # FFmpegRuntimeInfo

    def __init__(self, *, allow_fetch: bool = True, force_fetch: bool = False) -> None:
        super().__init__()
        self.allow_fetch = allow_fetch
        self.force_fetch = force_fetch

    def run(self) -> None:
        info = ffmpeg_manager.ensure_ffmpeg_ready(
            allow_fetch=self.allow_fetch,
            force_fetch=self.force_fetch,
            on_status=lambda msg: self.statusUpdate.emit(msg),
        )
        self.finishedInit.emit(info)


class AdbCheckWorker(QtCore.QThread):
    """Checks connected ADB devices asynchronously without blocking the GUI."""

    finishedCheck = QtCore.Signal(bool, str)  # ok, message

    def run(self) -> None:
        devices, err = adb_tools.list_devices()
        if err:
            self.finishedCheck.emit(False, f"检测失败: {err}")
            return
        if not devices:
            self.finishedCheck.emit(False, "未检测到已连接的 ADB 设备（请检查数据线与 USB 调试）")
            return
        online = [d for d in devices if d.state == "device"]
        labels = ", ".join(d.label for d in devices)
        if online:
            self.finishedCheck.emit(True, f"已连接设备: {labels}")
        else:
            self.finishedCheck.emit(False, f"设备未就绪/未授权: {labels}")


class AdbPullWorker(QtCore.QThread):
    """Pulls latest photos/videos from a connected Android device via ADB in the background."""

    statusUpdate = QtCore.Signal(str)
    finishedPull = QtCore.Signal(bool, list, list, str)  # ok, pulled_paths, errors, summary

    def __init__(self, remote_dir: str, limit: int, local_dir: Path) -> None:
        super().__init__()
        self.remote_dir = remote_dir
        self.limit = limit
        self.local_dir = local_dir

    def run(self) -> None:
        self.statusUpdate.emit("正在检测 ADB 设备...")
        devices, err = adb_tools.list_devices()
        if err:
            self.finishedPull.emit(False, [], [err], err)
            return
        online = [d for d in devices if d.state == "device"]
        if not online:
            msg = "未检测到已授权的 ADB 设备（请开启 USB 调试并允许此电脑授权）"
            self.finishedPull.emit(False, [], [msg], msg)
            return

        dev = online[0]
        self.statusUpdate.emit(f"正在列出 {dev.label} 目录 {self.remote_dir} ...")
        remote_files, list_err = adb_tools.list_remote_media(self.remote_dir, self.limit, serial=dev.serial)
        if list_err:
            self.finishedPull.emit(False, [], [list_err], list_err)
            return
        if not remote_files:
            msg = f"{self.remote_dir} 中未找到受支持的照片/视频文件"
            self.finishedPull.emit(False, [], [], msg)
            return

        pulled, errors = adb_tools.pull_remote_files(
            remote_files,
            self.local_dir,
            serial=dev.serial,
            on_file=lambda i, t, name: self.statusUpdate.emit(f"正在拉取 [{i}/{t}]: {name}"),
        )
        ok = len(pulled) > 0 and not errors
        if pulled:
            summary = f"已从 {dev.label} 拉取 {len(pulled)} 个文件并加入下方批量队列"
        else:
            summary = f"未能从 {dev.label} 拉取任何文件"
        self.finishedPull.emit(ok, [str(p) for p in pulled], errors, summary)


# ---------------------------------------------------------------------------
# Embedded 3-Second Preview Clip Player Dialog
# ---------------------------------------------------------------------------
class ClipPreviewDialog(QtWidgets.QDialog):
    """Plays the generated 3-second Lo-Fi preview video clip with loop and mpv fallback."""

    def __init__(self, clip_path: Path, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("MainRoot")
        self.setStyleSheet(DARK_STYLESHEET)
        self.clip_path = clip_path
        self.setWindowTitle(f"3 秒动态片段试看 — {clip_path.name}")
        self.resize(860, 560)

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        self.video_widget = QtMultimediaWidgets.QVideoWidget()
        self.video_widget.setMinimumHeight(420)
        self.video_widget.setStyleSheet("background-color: #090B0E; border-radius: 6px;")
        layout.addWidget(self.video_widget, 1)

        self.player = QtMultimedia.QMediaPlayer(self)
        self.audio = QtMultimedia.QAudioOutput(self)
        self.audio.setVolume(0.8)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoOutput(self.video_widget)
        self.player.setLoops(QtMultimedia.QMediaPlayer.Loops.Infinite)

        controls = QtWidgets.QHBoxLayout()
        self.play_btn = QtWidgets.QPushButton("暂停 / 播放")
        self.play_btn.clicked.connect(self._toggle_play)

        self.mpv_btn = QtWidgets.QPushButton("用 mpv 播放器打开")
        self.mpv_btn.clicked.connect(self._open_mpv)

        self.save_btn = QtWidgets.QPushButton("另存此 3 秒片段...")
        self.save_btn.clicked.connect(self._save_clip)

        close_btn = QtWidgets.QPushButton("关闭")
        close_btn.clicked.connect(self.accept)

        controls.addWidget(self.play_btn)
        controls.addWidget(self.mpv_btn)
        controls.addWidget(self.save_btn)
        controls.addStretch(1)
        controls.addWidget(close_btn)
        layout.addLayout(controls)

        self.player.setSource(QtCore.QUrl.fromLocalFile(str(clip_path)))
        self.player.play()

    def _toggle_play(self) -> None:
        if self.player.playbackState() == QtMultimedia.QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def _open_mpv(self) -> None:
        subprocess.Popen(["mpv", "--loop=inf", str(self.clip_path)], start_new_session=True, env=_ORIGINAL_ENV)

    def _save_clip(self) -> None:
        os.makedirs(str(EXPORTS_DIR), exist_ok=True)
        out = pick_save_file(
            self, "保存 3 秒片段", str(EXPORTS_DIR / self.clip_path.name), "MP4 视频 (*.mp4)"
        )
        if out:
            os.makedirs(str(Path(out).parent), exist_ok=True)
            Path(out).write_bytes(self.clip_path.read_bytes())
            QtWidgets.QMessageBox.information(self, "已保存", f"片段已保存至:\n{out}")

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        self.player.stop()
        super().closeEvent(event)


# ---------------------------------------------------------------------------
# Main Application Window
# ---------------------------------------------------------------------------
class LoFiStudioWindow(QtWidgets.QMainWindow):
    def __init__(self, initial_media: list[str] | str | None = None) -> None:
        super().__init__()
        self.setWindowTitle("Chroma9")
        app_icon = load_app_icon()
        if not app_icon.isNull():
            self.setWindowIcon(app_icon)
        self.resize(1460, 920)
        self.setMinimumSize(1120, 720)

        IMPORTS_DIR.mkdir(parents=True, exist_ok=True)
        EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
        PRESETS_DIR.mkdir(parents=True, exist_ok=True)

        self._temp_dir = Path(tempfile.mkdtemp(prefix="lofi_studio_"))
        self._base_frame_path = self._temp_dir / "base_preview.png"
        self._base_w = 0
        self._base_h = 0

        # Per-media state store keyed by resolved absolute path
        self.media_items: dict[str, MediaItemState] = {}
        self.active_media_key: str | None = None
        self._syncing_lists: bool = False

        self.media_info: engine.MediaInfo | None = None
        self.current_timestamp: float = 0.0
        self.params: FilterParams = FilterParams()
        self.active_preset_key: str | None = "neutral"

        self._render_seq: int = 0
        self._render_worker: PreviewRenderWorker | None = None
        self._retired_render_workers: set[PreviewRenderWorker] = set()
        self._export_worker: ExportTaskWorker | None = None
        self._adb_check_worker: AdbCheckWorker | None = None
        self._adb_worker: AdbPullWorker | None = None
        self._ffmpeg_init_worker: FFmpegInitWorker | None = None

        # Fast non-network FFmpeg check at startup (LOFI_FFMPEG_BIN -> bin/ffmpeg -> temp PATH fallback)
        mgr = ffmpeg_manager.get_manager()
        local_ff = mgr.resolve_local_only()
        self._pending_ffmpeg_fetch = False
        if local_ff is not None:
            mgr.set_info(local_ff)
            self.ffmpeg_info = local_ff
        else:
            needs_fetch = mgr.needs_auto_fetch()
            self._pending_ffmpeg_fetch = needs_fetch
            temp_notice = "bin/ 暂无缓存，正在后台按需拉取静态 FFmpeg（拉取期间使用系统回退）..." if needs_fetch else ""
            fallback_ff = mgr.resolve_system_fallback(notice=temp_notice)
            mgr.set_info(fallback_ff)
            self.ffmpeg_info = fallback_ff

        # Debounce timers (150ms for grading sliders, 180ms for video seek)
        self._preview_debounce = QtCore.QTimer(self)
        self._preview_debounce.setSingleShot(True)
        self._preview_debounce.setInterval(150)
        self._preview_debounce.timeout.connect(self._trigger_preview_render)

        self._seek_debounce = QtCore.QTimer(self)
        self._seek_debounce.setSingleShot(True)
        self._seek_debounce.setInterval(180)
        self._seek_debounce.timeout.connect(self._extract_frame_and_render)

        # Undo / Redo history state with 400ms continuous-edit coalescing
        self._global_undo_stack: list[EditSnapshot] = []
        self._global_redo_stack: list[EditSnapshot] = []
        self._pending_history_before: EditSnapshot | None = None
        self._pending_history_key: str | None = None
        self._is_dragging_control: bool = False
        self._restoring_history: bool = False
        self._history_coalesce_timer = QtCore.QTimer(self)
        self._history_coalesce_timer.setSingleShot(True)
        self._history_coalesce_timer.setInterval(400)
        self._history_coalesce_timer.timeout.connect(self._commit_pending_history)

        self._preset_buttons: dict[str, QtWidgets.QPushButton] = {}
        self._sliders: dict[str, ParamSliderRow] = {}

        self._build_ui()
        self._setup_undo_redo_shortcuts()
        self._update_ffmpeg_runtime_ui(self.ffmpeg_info)
        self._apply_preset("jp_cold_film", render_now=False, record_history=False)
        self._update_undo_redo_buttons()
        self.status_bar.showMessage(
            f"FFmpeg 就绪 [{self.ffmpeg_info.source_label} · {self.ffmpeg_info.version}] · 支持多选导入素材，每条独立调色与导出"
        )

        if self._pending_ffmpeg_fetch:
            QtCore.QTimer.singleShot(150, lambda: self._start_ffmpeg_init(allow_fetch=True, force_fetch=False))

        if initial_media:
            init_list = [initial_media] if isinstance(initial_media, str) else list(initial_media)
            valid = [p for p in init_list if Path(p).exists()]
            if valid:
                QtCore.QTimer.singleShot(80, lambda paths=valid: self.import_media_files(paths, select_first=True))

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QtWidgets.QWidget()
        central.setObjectName("MainRoot")
        central.setStyleSheet(DARK_STYLESHEET)
        self.setCentralWidget(central)
        root = QtWidgets.QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(self._build_top_bar())
        root.addWidget(self._build_media_strip_bar())

        body = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        body.setContentsMargins(10, 8, 10, 10)
        body.addWidget(self._build_left_preview_stage())
        body.addWidget(self._build_right_tabs())
        body.setStretchFactor(0, 66)
        body.setStretchFactor(1, 34)
        body.setSizes([940, 480])

        root.addWidget(body, 1)

        self.status_bar = self.statusBar()
        self.status_bar.setStyleSheet(
            "background-color: #15181F; color: #9AA4B2; border-top: 1px solid #252B36;"
        )
        self.status_bar.showMessage("就绪 · 支持多选导入素材，顶部列表切换逐条独立调色并支持单独/批量导出")

    def _build_top_bar(self) -> QtWidgets.QFrame:
        bar = QtWidgets.QFrame()
        bar.setObjectName("TopBar")
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(12, 7, 12, 7)
        lay.setSpacing(6)

        icon_path = resolve_app_icon_path()
        if icon_path is not None:
            brand_pm = QtGui.QPixmap(str(icon_path))
            if not brand_pm.isNull():
                brand_icon = QtWidgets.QLabel()
                brand_icon.setFixedSize(26, 26)
                brand_icon.setPixmap(
                    brand_pm.scaled(
                        26,
                        26,
                        QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                        QtCore.Qt.TransformationMode.SmoothTransformation,
                    )
                )
                brand_icon.setToolTip("Chroma9")
                lay.addWidget(brand_icon)

        title = QtWidgets.QLabel("Chroma9")
        title.setObjectName("AppTitle")
        lay.addWidget(title)

        sep = QtWidgets.QLabel("│")
        sep.setStyleSheet("color: #323A4A;")
        lay.addWidget(sep)

        open_btn = QtWidgets.QPushButton("导入素材")
        open_btn.setToolTip("支持一次多选导入多个视频或图片文件")
        open_btn.clicked.connect(self._choose_media_files)
        lay.addWidget(open_btn)

        # Built-in one-click style templates
        for tpl in BUILTIN_PRESETS:
            btn = QtWidgets.QPushButton(tpl.short_label)
            btn.setObjectName("PresetBtn")
            btn.setToolTip(f"{tpl.name}\n{tpl.description}")
            btn.clicked.connect(lambda _checked=False, k=tpl.key: self._apply_preset(k))
            self._preset_buttons[tpl.key] = btn
            lay.addWidget(btn)

        lay.addStretch(1)

        imp_btn = QtWidgets.QPushButton("导入 JSON")
        imp_btn.clicked.connect(self._import_preset_json)
        exp_json_btn = QtWidgets.QPushButton("导出 JSON")
        exp_json_btn.clicked.connect(self._export_preset_json)
        copy_cli_btn = QtWidgets.QPushButton("复制 FFmpeg 命令")
        copy_cli_btn.clicked.connect(self._copy_ffmpeg_command)
        self.btn_top_export_current = QtWidgets.QPushButton("导出当前")
        self.btn_top_export_current.setObjectName("PrimaryBtn")
        self.btn_top_export_current.setToolTip("按当前素材专属参数单独导出")
        self.btn_top_export_current.clicked.connect(self._export_current_media)

        lay.addWidget(imp_btn)
        lay.addWidget(exp_json_btn)
        lay.addWidget(copy_cli_btn)
        lay.addWidget(self.btn_top_export_current)
        return bar

    def _build_media_strip_bar(self) -> QtWidgets.QFrame:
        bar = QtWidgets.QFrame()
        bar.setObjectName("MediaStripBar")
        lay = QtWidgets.QHBoxLayout(bar)
        lay.setContentsMargins(14, 5, 14, 5)
        lay.setSpacing(6)

        self.lbl_media_count = QtWidgets.QLabel("素材列表 (0 · 已选 0)")
        self.lbl_media_count.setObjectName("SubHint")
        self.lbl_media_count.setMinimumWidth(122)
        lay.addWidget(self.lbl_media_count)

        self.top_media_list = QtWidgets.QListWidget()
        self.top_media_list.setObjectName("TopMediaStrip")
        self.top_media_list.setFlow(QtWidgets.QListView.Flow.LeftToRight)
        self.top_media_list.setWrapping(False)
        self.top_media_list.setFixedHeight(44)
        self.top_media_list.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.top_media_list.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.top_media_list.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.top_media_list.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.top_media_list.setToolTip("点击切换当前调色素材（每条独立保存参数）；勾选复选框用于批量导出")
        self.top_media_list.itemClicked.connect(self._on_top_strip_item_clicked)
        self.top_media_list.itemChanged.connect(self._on_top_strip_item_changed)
        lay.addWidget(self.top_media_list, 1)

        btn_add = QtWidgets.QPushButton("+ 添加")
        btn_add.setObjectName("StripBtn")
        btn_add.setToolTip("多选导入更多视频或图片到素材列表")
        btn_add.clicked.connect(self._choose_media_files)

        self.btn_undo = QtWidgets.QPushButton("↶ 撤销")
        self.btn_undo.setObjectName("StripBtn")
        self.btn_undo.setToolTip("撤销 (Ctrl+Z)")
        self.btn_undo.setEnabled(False)
        self.btn_undo.clicked.connect(self._undo)

        self.btn_redo = QtWidgets.QPushButton("↷ 重做")
        self.btn_redo.setObjectName("StripBtn")
        self.btn_redo.setToolTip("重做 (Ctrl+Y)")
        self.btn_redo.setEnabled(False)
        self.btn_redo.clicked.connect(self._redo)

        btn_reset = QtWidgets.QPushButton("↺ 重置当前")
        btn_reset.setObjectName("StripBtn")
        btn_reset.setToolTip("仅重置当前选中素材的参数为默认原片，不影响其他素材")
        btn_reset.clicked.connect(self._reset_current_media_params)

        btn_apply_all = QtWidgets.QPushButton("应用到全部")
        btn_apply_all.setObjectName("StripBtn")
        btn_apply_all.setToolTip("将当前素材的参数一键复制到列表中全部素材作为基准")
        btn_apply_all.clicked.connect(self._apply_current_params_to_all)

        btn_sel_all = QtWidgets.QPushButton("全选/反选")
        btn_sel_all.setObjectName("StripBtn")
        btn_sel_all.clicked.connect(self._toggle_batch_select_all)

        btn_remove = QtWidgets.QPushButton("移除")
        btn_remove.setObjectName("StripBtn")
        btn_remove.setToolTip("从列表中移除当前选中素材")
        btn_remove.clicked.connect(self._remove_active_media)

        btn_clear = QtWidgets.QPushButton("清空")
        btn_clear.setObjectName("StripBtn")
        btn_clear.setToolTip("清空素材列表")
        btn_clear.clicked.connect(self._clear_all_media)

        self.btn_strip_batch_export = QtWidgets.QPushButton("批量导出")
        self.btn_strip_batch_export.setObjectName("StripAmberBtn")
        self.btn_strip_batch_export.setToolTip("按每条素材各自专属参数批量导出已勾选素材")
        self.btn_strip_batch_export.clicked.connect(self._run_batch_export)

        for b in (btn_add, self.btn_undo, self.btn_redo, btn_reset, btn_apply_all, btn_sel_all, btn_remove, btn_clear, self.btn_strip_batch_export):
            lay.addWidget(b)

        return bar

    def _build_left_preview_stage(self) -> QtWidgets.QWidget:
        panel = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(panel)
        lay.setContentsMargins(0, 0, 8, 0)
        lay.setSpacing(8)

        # Header controls for preview mode & file info
        hdr = QtWidgets.QHBoxLayout()
        hdr.setSpacing(6)

        self.btn_side_by_side = QtWidgets.QPushButton("双屏对比")
        self.btn_side_by_side.setCheckable(True)
        self.btn_side_by_side.setChecked(True)
        self.btn_side_by_side.clicked.connect(lambda: self._set_compare_mode("side_by_side"))

        self.btn_split_wipe = QtWidgets.QPushButton("滑块分屏")
        self.btn_split_wipe.setCheckable(True)
        self.btn_split_wipe.clicked.connect(lambda: self._set_compare_mode("split"))

        self.btn_bypass_preview = QtWidgets.QPushButton("基准直出对照")
        self.btn_bypass_preview.setObjectName("BypassBtn")
        self.btn_bypass_preview.setCheckable(True)
        self.btn_bypass_preview.setChecked(False)
        self.btn_bypass_preview.setToolTip(
            "临时旁路所有色彩偏移、抽帧、VLC 播放模拟与复古特效，核对原片底色（不改动已保存参数）"
        )
        self.btn_bypass_preview.toggled.connect(self._on_bypass_toggled)

        self.media_badge = QtWidgets.QLabel("未加载文件")
        self.media_badge.setObjectName("BadgeLabel")

        self.render_badge = QtWidgets.QLabel("滤镜就绪")
        self.render_badge.setObjectName("BadgeLabel")

        hdr.addWidget(self.btn_side_by_side)
        hdr.addWidget(self.btn_split_wipe)
        hdr.addWidget(self.btn_bypass_preview)
        hdr.addWidget(self.media_badge, 1)
        hdr.addWidget(self.render_badge)
        lay.addLayout(hdr)

        # Dual-pane comparison canvas
        self.preview_canvas = ComparisonPreviewWidget()
        self.preview_canvas.filesDropped.connect(self._on_files_dropped)
        lay.addWidget(self.preview_canvas, 1)

        # Video transport bar (visible when video is loaded)
        self.video_bar = QtWidgets.QFrame()
        self.video_bar.setObjectName("PreviewFooter")
        vlay = QtWidgets.QHBoxLayout(self.video_bar)
        vlay.setContentsMargins(10, 7, 10, 7)
        vlay.setSpacing(8)

        self.btn_step_back = QtWidgets.QPushButton("-1s")
        self.btn_step_back.setFixedWidth(44)
        self.btn_step_back.clicked.connect(lambda: self._step_video(-1.0))

        self.seek_slider = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.valueChanged.connect(self._on_seek_slider_changed)

        self.btn_step_fwd = QtWidgets.QPushButton("+1s")
        self.btn_step_fwd.setFixedWidth(44)
        self.btn_step_fwd.clicked.connect(lambda: self._step_video(1.0))

        self.time_lbl = QtWidgets.QLabel("00:00.0 / 00:00.0")
        self.time_lbl.setStyleSheet("font-family: 'JetBrains Mono', monospace; color: #A8B5C8;")

        self.btn_preview_3s = QtWidgets.QPushButton("生成 3 秒片段试看")
        self.btn_preview_3s.setObjectName("AmberBtn")
        self.btn_preview_3s.clicked.connect(self._render_3s_preview_clip)

        vlay.addWidget(self.btn_step_back)
        vlay.addWidget(self.seek_slider, 1)
        vlay.addWidget(self.btn_step_fwd)
        vlay.addWidget(self.time_lbl)
        vlay.addWidget(self.btn_preview_3s)
        self.video_bar.setVisible(False)
        lay.addWidget(self.video_bar)

        # Premiere-style segmented filter timeline bar (visible when video is loaded)
        self.pr_timeline_bar = QtWidgets.QFrame()
        self.pr_timeline_bar.setObjectName("PreviewFooter")
        pr_lay = QtWidgets.QVBoxLayout(self.pr_timeline_bar)
        pr_lay.setContentsMargins(10, 6, 10, 6)
        pr_lay.setSpacing(6)

        pr_hdr = QtWidgets.QHBoxLayout()
        pr_hdr.setSpacing(6)
        self.chk_segmented_mode = QtWidgets.QCheckBox("精确设置（分段滤镜）")
        self.chk_segmented_mode.setToolTip("关闭时滤镜作用于整段视频 (0%~100%)；开启后可对不同时间段独立设置滤镜并拖拽/剪切分段")
        self.chk_segmented_mode.toggled.connect(self._on_segmented_mode_toggled)
        pr_hdr.addWidget(self.chk_segmented_mode)

        self.btn_seg_split = QtWidgets.QPushButton("✂ 播放头剪切")
        self.btn_seg_split.setObjectName("StripBtn")
        self.btn_seg_split.setToolTip("在当前播放头位置将滤镜分段一分为二（类似 PR 剃刀工具）")
        self.btn_seg_split.clicked.connect(self._split_segment_at_playhead)
        pr_hdr.addWidget(self.btn_seg_split)

        self.btn_seg_add = QtWidgets.QPushButton("+ 补段")
        self.btn_seg_add.setObjectName("StripBtn")
        self.btn_seg_add.setToolTip("在当前播放头所处的空白区间插入一段新的滤镜分段")
        self.btn_seg_add.clicked.connect(self._add_segment_at_playhead)
        pr_hdr.addWidget(self.btn_seg_add)

        self.btn_seg_del = QtWidgets.QPushButton("删除分段")
        self.btn_seg_del.setObjectName("StripBtn")
        self.btn_seg_del.clicked.connect(self._delete_selected_segment)
        pr_hdr.addWidget(self.btn_seg_del)

        self.lbl_seg_info = QtWidgets.QLabel("全局模式 · 0% ~ 100% 全时长")
        self.lbl_seg_info.setObjectName("SubHint")
        pr_hdr.addStretch(1)
        pr_hdr.addWidget(self.lbl_seg_info)
        pr_lay.addLayout(pr_hdr)

        self.pr_timeline = PremiereTimelineWidget()
        self.pr_timeline.playheadChanged.connect(self._on_pr_playhead_changed)
        self.pr_timeline.segmentSelected.connect(self._on_pr_segment_selected)
        self.pr_timeline.segmentsChanged.connect(self._on_pr_segments_edited)
        self.pr_timeline.segmentsDragStarted.connect(self._on_control_drag_started)
        self.pr_timeline.segmentsDragFinished.connect(self._on_control_drag_finished)
        self.pr_timeline.setVisible(False)
        pr_lay.addWidget(self.pr_timeline)

        for b in (self.btn_seg_split, self.btn_seg_add, self.btn_seg_del):
            b.setVisible(False)
        self.pr_timeline_bar.setVisible(False)
        lay.addWidget(self.pr_timeline_bar)

        # Active filter chain strip
        cli_strip = QtWidgets.QFrame()
        cli_strip.setObjectName("PreviewFooter")
        clay = QtWidgets.QHBoxLayout(cli_strip)
        clay.setContentsMargins(10, 6, 10, 6)
        clay.setSpacing(8)

        lbl = QtWidgets.QLabel("FFmpeg 滤镜链:")
        lbl.setObjectName("SubHint")
        self.filter_preview_line = QtWidgets.QLineEdit()
        self.filter_preview_line.setReadOnly(True)
        self.filter_preview_line.setStyleSheet(
            "font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #9FD9CC;"
        )
        clay.addWidget(lbl)
        clay.addWidget(self.filter_preview_line, 1)
        lay.addWidget(cli_strip)

        return panel

    def _build_right_tabs(self) -> QtWidgets.QTabWidget:
        self.right_tabs = QtWidgets.QTabWidget()
        self.right_tabs.setMinimumWidth(410)
        self.right_tabs.addTab(self._build_grading_tab(), "调色与质感")
        self.right_tabs.addTab(self._build_export_tab(), "编码与命令")
        self.right_tabs.addTab(self._build_adb_batch_tab(), "ADB / 批量")
        return self.right_tabs

    def _add_slider(
        self,
        container_layout: QtWidgets.QVBoxLayout,
        key: str,
        label: str,
        min_v: float,
        max_v: float,
        default_v: float,
        step: float = 0.01,
        suffix: str = "",
        decimals: int = 2,
        tooltip: str = "",
    ) -> ParamSliderRow:
        row = ParamSliderRow(label, min_v, max_v, default_v, step, suffix, decimals, tooltip)
        row.dragStarted.connect(self._on_control_drag_started)
        row.dragFinished.connect(self._on_control_drag_finished)
        row.valueChanged.connect(lambda _v, k=key: self._on_param_ui_changed(k))
        self._sliders[key] = row
        container_layout.addWidget(row)
        return row

    def _build_grading_tab(self) -> QtWidgets.QWidget:
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(inner)
        lay.setContentsMargins(10, 10, 10, 14)
        lay.setSpacing(10)

        # Group 1: 影调与曝光
        g_tone = QtWidgets.QGroupBox("影调与曝光 · Tone & Exposure")
        tl = QtWidgets.QVBoxLayout(g_tone)
        self._add_slider(tl, "brightness", "亮度 (Brightness)", -0.50, 0.50, 0.0, 0.005, "", 3, "FFmpeg eq=brightness")
        self._add_slider(tl, "contrast", "对比度 (Contrast)", 0.50, 2.00, 1.0, 0.01, "", 2, "FFmpeg eq=contrast")
        self._add_slider(tl, "gamma", "伽马 (Gamma)", 0.50, 2.00, 1.0, 0.01, "", 2, "FFmpeg eq=gamma")
        self._add_slider(
            tl, "black_lift", "暗部黑位抬升 (Black Lift / Fade)", 0.00, 0.25, 0.0, 0.005, "", 3,
            "抬升曲线 0 点黑位，营造柔和胶片灰黑感"
        )
        self._add_slider(
            tl, "highlight_rolloff", "高光柔和压缩 (Highlight Roll-off)", 0.00, 0.30, 0.0, 0.005, "", 3,
            "柔和压低高光肩部，避免数码生硬过曝"
        )
        lay.addWidget(g_tone)

        # Group 2: 色彩与冷暖分离
        g_color = QtWidgets.QGroupBox("色彩与冷暖分离 · Color & Split Toning")
        cl = QtWidgets.QVBoxLayout(g_color)
        self._add_slider(cl, "saturation", "整体饱和度 (Saturation)", 0.00, 2.50, 1.0, 0.01, "", 2, "FFmpeg eq=saturation")
        self._add_slider(
            cl, "shadow_temp", "暗部冷暖分离 (Shadow B↔R)", -1.00, 1.00, 0.0, 0.02, "", 2,
            "负值偏冷蓝青，正值偏暖红琥珀"
        )
        self._add_slider(
            cl, "highlight_temp", "高光冷暖分离 (Highlight B↔R)", -1.00, 1.00, 0.0, 0.02, "", 2,
            "负值清冷通透，正值夕阳暖金"
        )
        self._add_slider(
            cl, "green_cyan", "绿色偏青色相 (Green → Cyan)", -1.00, 1.00, 0.0, 0.02, "", 2,
            "正向将植物/环境绿色推向日系清冷青色 (selectivecolor)"
        )
        self._add_slider(cl, "hue_shift", "全局色相偏移 (Hue)", -30.0, 30.0, 0.0, 0.5, "°", 1, "FFmpeg hue=h")
        lay.addWidget(g_color)

        # Group 3: 低分辨率与老镜头质感
        g_opt = QtWidgets.QGroupBox("低分辨率与老镜头质感 · Lo-Fi & Optics")
        ol = QtWidgets.QVBoxLayout(g_opt)

        self.chk_downscale = QtWidgets.QCheckBox("启用降采样回弹 (模拟老 DV 软边缘)")
        self.chk_downscale.setToolTip("先缩放到指定宽度再双三次插值回弹至原分辨率，模拟老式 DV 软糯边缘")
        self.chk_downscale.toggled.connect(lambda _c: self._on_param_ui_changed("downscale_enabled"))
        ol.addWidget(self.chk_downscale)

        self._add_slider(
            ol, "downscale_width", "降采样宽度 (Downscale Width)", 640, 1920, 960, 16, " px", 0,
            "先缩放到该宽度再 bicubic 回弹至原分辨率"
        )
        self._add_slider(
            ol, "bloom_opacity", "高光柔光光晕透明度 (Bloom Opacity)", 0.00, 1.00, 0.0, 0.01, "", 2,
            "设为 0 时自动跳过光晕节点以加速渲染"
        )
        self._add_slider(ol, "bloom_threshold", "光晕亮度阈值 (Threshold)", 100, 245, 190, 1, "", 0, "提取高于该阈值的高光")
        self._add_slider(ol, "bloom_sigma", "光晕高斯半径 (Sigma)", 1.0, 40.0, 12.0, 0.5, " px", 1, "gblur 高斯模糊半径")
        self._add_slider(ol, "ca_h", "镜头色散紫边 · 水平 (CA H)", -12, 12, 0, 1, " px", 0, "rgbashift 水平红蓝偏移")
        self._add_slider(ol, "ca_v", "镜头色散紫边 · 垂直 (CA V)", -12, 12, 0, 1, " px", 0, "rgbashift 垂直红蓝偏移")
        self._add_slider(ol, "grain_strength", "动态胶片颗粒强度 (Grain)", 0, 40, 0, 1, "", 0, "FFmpeg noise 颗粒强度")
        self._add_slider(ol, "vignette_angle", "四角暗角角度 (Vignette)", 0.00, 1.15, 0.0, 0.005, " rad", 3, "FFmpeg vignette 角度")
        lay.addWidget(g_opt)

        # Group 4 (分组 A): 时间动态与抽帧 · Motion & Step-Print
        g_motion = QtWidgets.QGroupBox("时间动态与抽帧 · Motion & Step-Print")
        ml = QtWidgets.QVBoxLayout(g_motion)
        ml.setSpacing(6)

        self.chk_step_print = QtWidgets.QCheckBox("启用王家卫抽帧 (Step-Print + tmix 残像)")
        self.chk_step_print.setToolTip(
            "视频先按 Step FPS 抽帧并用 tmix 混合残像，再统一按编码目标帧率（默认/兼容 24fps）输出"
        )
        self.chk_step_print.toggled.connect(lambda _c: self._on_param_ui_changed("step_print_enabled"))
        ml.addWidget(self.chk_step_print)

        self._add_slider(
            ml, "step_fps", "抽帧帧率 (Step FPS)", 10, 24, 14, 1, " fps", 0,
            "先抽帧到该帧率再执行 tmix 时间混合"
        )
        self._add_slider(
            ml, "tmix_frames", "残像混合帧数 (tmix Frames)", 2, 10, 4, 1, " 帧", 0,
            "FFmpeg tmix 参与残像叠加的连续帧数"
        )

        weights_row = QtWidgets.QHBoxLayout()
        weights_row.addWidget(QtWidgets.QLabel("残像权重 (tmix Weights):"))
        self.edit_tmix_weights = QtWidgets.QLineEdit("1 1.3 1.7 2.2")
        self.edit_tmix_weights.setPlaceholderText("例如: 1 1.3 1.7 2.2")
        self.edit_tmix_weights.setToolTip("以空格分隔的正数权重，自动与混合帧数对齐")
        self.edit_tmix_weights.textChanged.connect(lambda _t: self._on_param_ui_changed("tmix_weights"))
        weights_row.addWidget(self.edit_tmix_weights, 1)
        ml.addLayout(weights_row)
        lay.addWidget(g_motion)

        # Group 5 (分组 B): 复古特效与播放质感 · Retro FX & Playback
        g_retro = QtWidgets.QGroupBox("复古特效与播放质感 · Retro FX & Playback")
        rl = QtWidgets.QVBoxLayout(g_retro)
        rl.setSpacing(6)

        # 1) VLC 怀旧/低码率回放质感
        self.chk_vlc = QtWidgets.QCheckBox("启用 VLC 怀旧/低码率回放质感")
        self.chk_vlc.setToolTip(
            "轻度降分辨率双线性回弹 + boxblur 边缘柔化 + 4:2:0 色度二次采样与微降对比/饱和"
        )
        self.chk_vlc.toggled.connect(lambda _c: self._on_param_ui_changed("vlc_enabled"))
        rl.addWidget(self.chk_vlc)
        self._add_slider(
            rl, "vlc_intensity", "回放模拟强度 (VLC Intensity)", 0.00, 1.00, 0.65, 0.01, "", 2,
            "0.65 约对应 72% 双线性缩放回弹与轻度边缘柔化"
        )

        # 2) 老式 CRT 扫描线
        self.chk_crt = QtWidgets.QCheckBox("启用老式 CRT 扫描线 (geq 隔行暗线)")
        self.chk_crt.setToolTip("基于 FFmpeg geq 在亮度通道叠加隔行 CRT 扫描暗线")
        self.chk_crt.toggled.connect(lambda _c: self._on_param_ui_changed("crt_enabled"))
        rl.addWidget(self.chk_crt)
        self._add_slider(rl, "crt_spacing", "扫描线间距 (px)", 2, 4, 3, 1, " px", 0, "每 N 行生成一条暗扫描线")
        self._add_slider(rl, "crt_depth", "扫描线深度 (Depth)", 0.00, 0.60, 0.28, 0.01, "", 2, "扫描暗线压暗幅度")

        # 3) 胶片边缘漏光
        self.chk_light_leak = QtWidgets.QCheckBox("启用胶片边缘漏光 (geq 暖橙红渐变)")
        self.chk_light_leak.setToolTip("基于 FFmpeg geq 在画面左/右边缘叠加暖橙红胶片漏光")
        self.chk_light_leak.toggled.connect(lambda _c: self._on_param_ui_changed("light_leak_enabled"))
        rl.addWidget(self.chk_light_leak)

        leak_side_row = QtWidgets.QHBoxLayout()
        leak_side_row.addWidget(QtWidgets.QLabel("漏光位置:"))
        self.cmb_light_leak_side = QtWidgets.QComboBox()
        self.cmb_light_leak_side.addItem("左边缘 (Left)", "left")
        self.cmb_light_leak_side.addItem("右边缘 (Right)", "right")
        self.cmb_light_leak_side.currentIndexChanged.connect(lambda: self._on_param_ui_changed("light_leak_side"))
        leak_side_row.addWidget(self.cmb_light_leak_side, 1)
        rl.addLayout(leak_side_row)

        self._add_slider(
            rl, "light_leak_intensity", "漏光强度 (Light Leak)", 0.00, 1.00, 0.55, 0.01, "", 2,
            "边缘暖橙红漏光叠加强度"
        )

        # 4) 右下角复古日期戳
        self.chk_date_stamp = QtWidgets.QCheckBox("启用右下角复古日期戳 (Date Stamp)")
        self.chk_date_stamp.setToolTip("基于 FFmpeg drawtext 在右下角叠加经典胶片琥珀橙色 (#FF7A1A) 日期印记")
        self.chk_date_stamp.toggled.connect(lambda _c: self._on_param_ui_changed("date_stamp_enabled"))
        rl.addWidget(self.chk_date_stamp)

        date_row = QtWidgets.QHBoxLayout()
        date_row.addWidget(QtWidgets.QLabel("日期文本:"))
        self.edit_date_stamp = QtWidgets.QLineEdit("'26  12  14")
        self.edit_date_stamp.setPlaceholderText("'26  12  14")
        self.edit_date_stamp.textChanged.connect(lambda _t: self._on_param_ui_changed("date_stamp_text"))
        date_row.addWidget(self.edit_date_stamp, 1)
        rl.addLayout(date_row)

        # 5) 磁带底边扰动与边缘软化
        self.chk_vhs_head = QtWidgets.QCheckBox("启用磁带底边扰动与边缘软化 (VHS Tracking)")
        self.chk_vhs_head.setToolTip("模拟录像带底边细微磁带追踪扰动线与左右模拟边缘软化")
        self.chk_vhs_head.toggled.connect(lambda _c: self._on_param_ui_changed("vhs_head_switch_enabled"))
        rl.addWidget(self.chk_vhs_head)
        self._add_slider(
            rl, "vhs_head_switch_intensity", "底边扰动强度 (VHS Tracking)", 0.00, 1.00, 0.00, 0.01, "", 2,
            "控制底边磁带追踪偏移幅度、抖动与边缘软化程度"
        )

        # 6) 胶片灰尘 / 胶片杂点 (Film Dust & Specks)
        self._add_slider(
            rl, "film_dust", "胶片灰尘 / 杂点 (Film Dust)", 0.00, 1.00, 0.00, 0.01, "", 2,
            "每帧随机位置叠加轻微半透明软边缘深色尘粒与偶发细短毛絮，视频导出时逐帧随机闪现"
        )

        # 7) 胶片划痕 (Film Scratches)
        self._add_slider(
            rl, "film_scratch", "胶片划痕 (Film Scratches)", 0.00, 1.00, 0.00, 0.01, "", 2,
            "模拟老电影片门纵向贯通/断续漂移刮痕与细长卷曲丝线毛絮，按画面分辨率缩放"
        )

        # 8) 亮度闪烁 (Brightness Flicker)
        self._add_slider(
            rl, "brightness_flicker", "亮度闪烁 (Brightness Flicker)", 0.00, 1.00, 0.00, 0.01, "", 2,
            "模拟老放映机光路与快门微弱波动带来的复古整体曝光呼吸感起伏"
        )

        lay.addWidget(g_retro)

        # Group 6: 自定义自由文字与叠字 · Custom Text Overlay
        g_osd = QtWidgets.QGroupBox("自定义自由文字 · Custom Text")
        osl = QtWidgets.QVBoxLayout(g_osd)
        osl.setSpacing(7)

        # 1) 启用开关 + 文字内容（最高优先级）
        self.chk_custom_text = QtWidgets.QCheckBox("启用自定义自由文字层")
        self.chk_custom_text.setToolTip("填字或修改位置/字号/颜色时会自动勾选启用，也可手动取消关闭")
        self.chk_custom_text.toggled.connect(lambda _c: self._on_param_ui_changed("custom_text_enabled"))
        osl.addWidget(self.chk_custom_text)

        ct_txt_row = QtWidgets.QHBoxLayout()
        ct_txt_row.addWidget(QtWidgets.QLabel("文字内容:"))
        self.edit_custom_text = QtWidgets.QLineEdit()
        self.edit_custom_text.setPlaceholderText("输入要叠加到画面的文字（支持中英文）...")
        self.edit_custom_text.textChanged.connect(lambda _t: self._on_param_ui_changed("custom_text_content"))
        ct_txt_row.addWidget(self.edit_custom_text, 1)
        osl.addLayout(ct_txt_row)

        # 2) 一键快捷预设填字按钮
        quick_grid = QtWidgets.QGridLayout()
        quick_grid.setContentsMargins(0, 0, 0, 2)
        quick_grid.setSpacing(5)
        quick_templates = [
            ("片名角标", "深夜散步 · VOL.01"),
            ("深夜记录", "深夜记录 · 02:15 AM"),
            ("播放提示 PLAY ▶", "PLAY ▶  SP"),
            ("状态标尺 -----|---", "SATURATION: -----|---"),
        ]
        for idx, (btn_label, fill_text) in enumerate(quick_templates):
            qb = QtWidgets.QPushButton(btn_label)
            qb.setObjectName("StripBtn")
            qb.setToolTip(f"一键填入「{fill_text}」并自动启用自由文字层")
            qb.clicked.connect(lambda _c=False, t=fill_text: self._apply_quick_custom_text(t))
            quick_grid.addWidget(qb, idx // 2, idx % 2)
        osl.addLayout(quick_grid)

        # 3) 位置与颜色
        ct_pos_row = QtWidgets.QHBoxLayout()
        ct_pos_row.addWidget(QtWidgets.QLabel("位置:"))
        self.cmb_custom_text_pos = QtWidgets.QComboBox()
        self.cmb_custom_text_pos.addItem("左上", "top_left")
        self.cmb_custom_text_pos.addItem("右上", "top_right")
        self.cmb_custom_text_pos.addItem("左下", "bottom_left")
        self.cmb_custom_text_pos.addItem("右下", "bottom_right")
        self.cmb_custom_text_pos.addItem("居中", "center")
        self.cmb_custom_text_pos.setCurrentIndex(2)
        self.cmb_custom_text_pos.currentIndexChanged.connect(lambda: self._on_param_ui_changed("custom_text_position"))
        ct_pos_row.addWidget(self.cmb_custom_text_pos, 1)

        ct_pos_row.addWidget(QtWidgets.QLabel("颜色:"))
        self.edit_custom_text_color = QtWidgets.QLineEdit("#FFFFFF")
        self.edit_custom_text_color.setFixedWidth(78)
        self.edit_custom_text_color.textChanged.connect(lambda _t: self._on_param_ui_changed("custom_text_color"))
        btn_pick_color = QtWidgets.QPushButton("选色")
        btn_pick_color.setFixedWidth(48)
        btn_pick_color.clicked.connect(self._pick_custom_text_color)
        ct_pos_row.addWidget(self.edit_custom_text_color)
        ct_pos_row.addWidget(btn_pick_color)
        osl.addLayout(ct_pos_row)

        # 4) 字号（按 1080p 相对比例缩放，预览与导出保持一致）
        self._add_slider(
            osl, "custom_text_size", "文字字号 (Font Size)", 14, 120, 44, 1, " pt", 0,
            "按画面高度等比缩放（基于 1080p 基准），确保实时预览与全分辨率导出比例一致"
        )

        # 5) 折叠式高级微调（XY 坐标 / 描边阴影 / 生效时间段）
        self.btn_text_advanced = QtWidgets.QPushButton("▸ 展开微调：XY 坐标 / 描边阴影 / 生效时间段")
        self.btn_text_advanced.setObjectName("StripBtn")
        self.btn_text_advanced.setCheckable(True)
        self.btn_text_advanced.setChecked(False)
        self.btn_text_advanced.toggled.connect(self._toggle_text_advanced_box)
        osl.addWidget(self.btn_text_advanced)

        self.text_advanced_box = QtWidgets.QWidget()
        adv_lay = QtWidgets.QVBoxLayout(self.text_advanced_box)
        adv_lay.setContentsMargins(4, 4, 4, 4)
        adv_lay.setSpacing(6)

        self._add_slider(adv_lay, "custom_text_offset_x", "水平坐标微调 (Offset X)", -400, 400, 0, 2, " px", 0, "相对预设锚点的水平微调")
        self._add_slider(adv_lay, "custom_text_offset_y", "垂直坐标微调 (Offset Y)", -400, 400, 0, 2, " px", 0, "相对预设锚点的垂直微调")
        self._add_slider(adv_lay, "custom_text_border", "文字描边宽度 (Border)", 0, 8, 2, 1, " px", 0, "黑色描边宽度，0 为无描边")

        ct_extra_row = QtWidgets.QHBoxLayout()
        self.chk_custom_text_shadow = QtWidgets.QCheckBox("文字阴影")
        self.chk_custom_text_shadow.setChecked(True)
        self.chk_custom_text_shadow.toggled.connect(lambda _c: self._on_param_ui_changed("custom_text_shadow"))
        ct_extra_row.addWidget(self.chk_custom_text_shadow)

        ct_extra_row.addWidget(QtWidgets.QLabel("生效(秒):"))
        self.spin_text_start = QtWidgets.QDoubleSpinBox()
        self.spin_text_start.setRange(0.0, 36000.0)
        self.spin_text_start.setDecimals(1)
        self.spin_text_start.setSingleStep(0.5)
        self.spin_text_start.setValue(0.0)
        self.spin_text_start.setToolTip("文字开始显示的秒数（0 表示从片头开始）")
        self.spin_text_start.valueChanged.connect(lambda _v: self._on_param_ui_changed("custom_text_start"))
        ct_extra_row.addWidget(self.spin_text_start)

        ct_extra_row.addWidget(QtWidgets.QLabel("~"))

        self.spin_text_end = QtWidgets.QDoubleSpinBox()
        self.spin_text_end.setRange(0.0, 36000.0)
        self.spin_text_end.setDecimals(1)
        self.spin_text_end.setSingleStep(0.5)
        self.spin_text_end.setValue(0.0)
        self.spin_text_end.setToolTip("文字结束显示的秒数（0 表示全程持续到片尾）")
        self.spin_text_end.valueChanged.connect(lambda _v: self._on_param_ui_changed("custom_text_end"))
        ct_extra_row.addWidget(self.spin_text_end)
        adv_lay.addLayout(ct_extra_row)

        self.text_advanced_box.setVisible(False)
        osl.addWidget(self.text_advanced_box)

        # 6) 独立复古参数标尺叠字（可选）
        self.chk_osd_gauge = QtWidgets.QCheckBox("启用独立复古状态标尺 (绿字黑底)")
        self.chk_osd_gauge.setToolTip("在左下角叠加独立等宽录像机状态刻度条或提示")
        self.chk_osd_gauge.toggled.connect(lambda _c: self._on_param_ui_changed("osd_gauge_enabled"))
        osl.addWidget(self.chk_osd_gauge)

        gauge_row = QtWidgets.QHBoxLayout()
        gauge_row.addWidget(QtWidgets.QLabel("标尺文本:"))
        self.edit_osd_gauge = QtWidgets.QLineEdit("SATURATION: -----|---")
        self.edit_osd_gauge.setPlaceholderText("SATURATION: -----|---")
        self.edit_osd_gauge.textChanged.connect(lambda _t: self._on_param_ui_changed("osd_gauge_text"))
        gauge_row.addWidget(self.edit_osd_gauge, 1)
        osl.addLayout(gauge_row)

        lay.addWidget(g_osd)

        lay.addStretch(1)
        scroll.setWidget(inner)
        return scroll

    def _build_export_tab(self) -> QtWidgets.QWidget:
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(10, 10, 10, 14)
        lay.setSpacing(10)

        # FFmpeg Runtime & Capability Self-Check Card
        g_rt = QtWidgets.QGroupBox("FFmpeg 运行时与能力自检 · Runtime")
        rtl = QtWidgets.QVBoxLayout(g_rt)
        rtl.setSpacing(5)

        rt_top = QtWidgets.QHBoxLayout()
        self.lbl_ffmpeg_source = QtWidgets.QLabel("来源: 检测中...")
        self.lbl_ffmpeg_source.setStyleSheet("font-weight: 600; color: #6CE5CC;")
        self.btn_ffmpeg_recheck = QtWidgets.QPushButton("重新自检")
        self.btn_ffmpeg_recheck.setObjectName("StripBtn")
        self.btn_ffmpeg_recheck.clicked.connect(self._recheck_ffmpeg_runtime)
        self.btn_ffmpeg_fetch = QtWidgets.QPushButton("拉取到 bin/")
        self.btn_ffmpeg_fetch.setObjectName("StripBtn")
        self.btn_ffmpeg_fetch.setToolTip("手动拉取静态 FFmpeg + FFprobe 缓存到项目 bin/ 目录")
        self.btn_ffmpeg_fetch.clicked.connect(self._manual_fetch_ffmpeg)
        rt_top.addWidget(self.lbl_ffmpeg_source, 1)
        rt_top.addWidget(self.btn_ffmpeg_recheck)
        rt_top.addWidget(self.btn_ffmpeg_fetch)
        rtl.addLayout(rt_top)

        self.lbl_ffmpeg_path = QtWidgets.QLabel("路径: --")
        self.lbl_ffmpeg_path.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #9AA6B8;")
        self.lbl_ffmpeg_path.setWordWrap(True)
        rtl.addWidget(self.lbl_ffmpeg_path)

        self.lbl_ffmpeg_caps = QtWidgets.QLabel("核心能力: 检测中...")
        self.lbl_ffmpeg_caps.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #8CD6C7;")
        self.lbl_ffmpeg_caps.setWordWrap(True)
        rtl.addWidget(self.lbl_ffmpeg_caps)

        self.lbl_ffmpeg_notice = QtWidgets.QLabel("")
        self.lbl_ffmpeg_notice.setObjectName("SubHint")
        self.lbl_ffmpeg_notice.setWordWrap(True)
        self.lbl_ffmpeg_notice.setVisible(False)
        rtl.addWidget(self.lbl_ffmpeg_notice)

        lay.addWidget(g_rt)

        g_enc = QtWidgets.QGroupBox("视频与图片输出编码 · Encoding")
        form = QtWidgets.QFormLayout(g_enc)
        form.setSpacing(8)

        self.cmb_fps = QtWidgets.QComboBox()
        self.cmb_fps.addItem("保持原帧率 (Original)", "original")
        self.cmb_fps.addItem("电影 24 fps", "24")
        self.cmb_fps.addItem("复古抽帧 18 fps", "18")
        self.cmb_fps.currentIndexChanged.connect(lambda: self._on_param_ui_changed("fps_mode"))
        form.addRow("目标帧率:", self.cmb_fps)

        crf_box = QtWidgets.QHBoxLayout()
        self.sld_crf = QtWidgets.QSlider(QtCore.Qt.Orientation.Horizontal)
        self.sld_crf.setRange(14, 35)
        self.sld_crf.setValue(22)
        self.sld_crf.sliderPressed.connect(self._on_control_drag_started)
        self.sld_crf.sliderReleased.connect(self._on_control_drag_finished)
        self.lbl_crf = InlineNumericLabel(
            min_val=14,
            max_val=35,
            decimals=0,
            formatter=self._format_crf_label,
        )
        self.lbl_crf.set_display_value(22)
        self.lbl_crf.valueCommitted.connect(self._on_crf_manual_input)
        self.sld_crf.valueChanged.connect(self._on_crf_changed)
        crf_box.addWidget(self.sld_crf, 1)
        crf_box.addWidget(self.lbl_crf)
        form.addRow("CRF 画质:", crf_box)

        self.cmb_audio = QtWidgets.QComboBox()
        self.cmb_audio.addItem("保留原音轨 (Copy 无损直出)", "copy")
        self.cmb_audio.addItem("重编码 AAC 192 kbps", "aac_192")
        self.cmb_audio.addItem("重编码 AAC 128 kbps", "aac_128")
        self.cmb_audio.addItem("静音移除音轨 (Mute)", "mute")
        self.cmb_audio.currentIndexChanged.connect(lambda: self._on_param_ui_changed("audio_mode"))
        form.addRow("音频处理:", self.cmb_audio)

        dir_row = QtWidgets.QHBoxLayout()
        self.edit_export_dir = QtWidgets.QLineEdit(str(EXPORTS_DIR))
        btn_dir = QtWidgets.QPushButton("浏览...")
        btn_dir.clicked.connect(lambda: self._pick_directory(self.edit_export_dir))
        dir_row.addWidget(self.edit_export_dir, 1)
        dir_row.addWidget(btn_dir)
        form.addRow("导出目录:", dir_row)

        lay.addWidget(g_enc)

        # Live CLI box
        g_cli = QtWidgets.QGroupBox("完整 FFmpeg 命令行 (实时同步)")
        cl = QtWidgets.QVBoxLayout(g_cli)
        self.txt_ffmpeg_cmd = QtWidgets.QPlainTextEdit()
        self.txt_ffmpeg_cmd.setReadOnly(True)
        self.txt_ffmpeg_cmd.setMaximumHeight(165)
        self.txt_ffmpeg_cmd.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 11px;")
        cl.addWidget(self.txt_ffmpeg_cmd)

        cli_btns = QtWidgets.QHBoxLayout()
        b_copy = QtWidgets.QPushButton("复制完整命令")
        b_copy.clicked.connect(self._copy_ffmpeg_command)
        b_save_json = QtWidgets.QPushButton("保存 JSON 预设")
        b_save_json.clicked.connect(self._export_preset_json)
        b_load_json = QtWidgets.QPushButton("加载 JSON 预设")
        b_load_json.clicked.connect(self._import_preset_json)
        cli_btns.addWidget(b_copy)
        cli_btns.addWidget(b_save_json)
        cli_btns.addWidget(b_load_json)
        cl.addLayout(cli_btns)
        lay.addWidget(g_cli)

        # Export action & progress
        g_run = QtWidgets.QGroupBox("执行导出")
        rl = QtWidgets.QVBoxLayout(g_run)
        self.export_progress = QtWidgets.QProgressBar()
        self.export_progress.setValue(0)
        self.export_status_lbl = QtWidgets.QLabel("等待导出任务...")
        self.export_status_lbl.setObjectName("SubHint")

        btn_row = QtWidgets.QHBoxLayout()
        self.btn_export_main = QtWidgets.QPushButton("一键导出当前媒体")
        self.btn_export_main.setObjectName("PrimaryBtn")
        self.btn_export_main.clicked.connect(self._export_current_media)
        self.btn_cancel_export = QtWidgets.QPushButton("取消")
        self.btn_cancel_export.setEnabled(False)
        self.btn_cancel_export.clicked.connect(self._cancel_export)
        btn_row.addWidget(self.btn_export_main, 1)
        btn_row.addWidget(self.btn_cancel_export)

        rl.addWidget(self.export_progress)
        rl.addWidget(self.export_status_lbl)
        rl.addLayout(btn_row)
        lay.addWidget(g_run)

        lay.addStretch(1)
        scroll.setWidget(w)
        return scroll

    def _build_adb_batch_tab(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(10)

        # Android ADB pull panel
        g_adb = QtWidgets.QGroupBox("Android 设备 · ADB 快捷拉取")
        al = QtWidgets.QVBoxLayout(g_adb)
        al.setSpacing(7)

        dev_row = QtWidgets.QHBoxLayout()
        self.lbl_adb_status = QtWidgets.QLabel("设备状态: 未检测")
        self.lbl_adb_status.setObjectName("SubHint")
        self.lbl_adb_status.setWordWrap(True)
        self.btn_check_adb = QtWidgets.QPushButton("检测设备")
        self.btn_check_adb.clicked.connect(self._check_adb_devices)
        dev_row.addWidget(self.lbl_adb_status, 1)
        dev_row.addWidget(self.btn_check_adb)
        al.addLayout(dev_row)

        path_row = QtWidgets.QHBoxLayout()
        path_row.addWidget(QtWidgets.QLabel("手机路径:"))
        self.edit_adb_remote = QtWidgets.QLineEdit(adb_tools.DEFAULT_CAMERA_DIR)
        path_row.addWidget(self.edit_adb_remote, 1)
        path_row.addWidget(QtWidgets.QLabel("最新:"))
        self.spin_adb_count = QtWidgets.QSpinBox()
        self.spin_adb_count.setRange(1, 50)
        self.spin_adb_count.setValue(6)
        self.spin_adb_count.setSuffix(" 个")
        path_row.addWidget(self.spin_adb_count)
        al.addLayout(path_row)

        self.btn_adb_pull = QtWidgets.QPushButton("一键 ADB Pull 拉取最新照片 / 视频")
        self.btn_adb_pull.setObjectName("AmberBtn")
        self.btn_adb_pull.clicked.connect(self._start_adb_pull)
        al.addWidget(self.btn_adb_pull)

        local_hint = QtWidgets.QLabel(f"拉取目录: {IMPORTS_DIR}（完成后自动加入下方队列）")
        local_hint.setObjectName("SubHint")
        local_hint.setWordWrap(True)
        al.addWidget(local_hint)

        lay.addWidget(g_adb)

        # Batch Queue panel (synced with top media strip; exports using each item's own params)
        g_batch = QtWidgets.QGroupBox("批量导出队列（按每条素材各自专属参数渲染）")
        bl = QtWidgets.QVBoxLayout(g_batch)
        bl.setSpacing(6)

        bar = QtWidgets.QHBoxLayout()
        b_add = QtWidgets.QPushButton("添加素材...")
        b_add.clicked.connect(self._add_batch_files)
        b_prev = QtWidgets.QPushButton("切换预览")
        b_prev.clicked.connect(self._preview_selected_batch_item)
        b_all = QtWidgets.QPushButton("全选/反选")
        b_all.clicked.connect(self._toggle_batch_select_all)
        b_rm = QtWidgets.QPushButton("移除选中")
        b_rm.clicked.connect(self._remove_selected_batch_item)
        b_clear = QtWidgets.QPushButton("清空")
        b_clear.clicked.connect(self._clear_all_media)
        bar.addWidget(b_add)
        bar.addWidget(b_prev)
        bar.addWidget(b_all)
        bar.addWidget(b_rm)
        bar.addWidget(b_clear)
        bl.addLayout(bar)

        self.batch_list = QtWidgets.QListWidget()
        self.batch_list.setToolTip("双击任意文件或点「切换预览」载入该素材及其专属参数")
        self.batch_list.itemDoubleClicked.connect(self._preview_batch_item)
        self.batch_list.itemChanged.connect(self._on_batch_list_item_changed)
        bl.addWidget(self.batch_list, 1)

        self.batch_progress = QtWidgets.QProgressBar()
        self.batch_progress.setValue(0)
        bl.addWidget(self.batch_progress)

        self.batch_status_lbl = QtWidgets.QLabel("就绪 · 勾选上方或下方列表中的素材即可按各自参数批量导出")
        self.batch_status_lbl.setObjectName("SubHint")
        self.batch_status_lbl.setWordWrap(True)
        bl.addWidget(self.batch_status_lbl)

        b_run_row = QtWidgets.QHBoxLayout()
        self.btn_batch_export = QtWidgets.QPushButton("批量按各自参数导出勾选素材")
        self.btn_batch_export.setObjectName("PrimaryBtn")
        self.btn_batch_export.clicked.connect(self._run_batch_export)
        self.btn_batch_cancel = QtWidgets.QPushButton("取消")
        self.btn_batch_cancel.setEnabled(False)
        self.btn_batch_cancel.clicked.connect(self._cancel_export)
        b_run_row.addWidget(self.btn_batch_export, 1)
        b_run_row.addWidget(self.btn_batch_cancel)
        bl.addLayout(b_run_row)

        lay.addWidget(g_batch, 1)
        return w

    # ------------------------------------------------------------------
    # Multi-Media Library, Per-Item State & Preview Lifecycle
    # ------------------------------------------------------------------
    def _on_files_dropped(self, paths: list[str]) -> None:
        media_paths: list[str] = []
        json_paths: list[str] = []
        for path_str in paths:
            ext = Path(path_str).suffix.lower()
            if ext == ".json":
                json_paths.append(path_str)
            elif ext in engine.SUPPORTED_EXTENSIONS:
                media_paths.append(path_str)

        if media_paths:
            self.import_media_files(media_paths, select_first=True)
        if json_paths:
            self._load_preset_from_path(Path(json_paths[-1]))
        if not media_paths and not json_paths and paths:
            self.status_bar.showMessage(f"不支持的文件类型: {paths[0]}")

    def _choose_media_files(self) -> None:
        start_dir = str(Path.home() / "Tools")
        paths = pick_open_files(
            self,
            "导入视频或图片素材（支持多选）",
            start_dir,
            "媒体文件 (*.mp4 *.mkv *.mov *.webm *.jpg *.jpeg *.png *.webp);;所有文件 (*)",
        )
        if paths:
            self.import_media_files(paths, select_first=True)

    def load_media_file(self, file_path: str | Path) -> None:
        """Convenience wrapper to import and activate a single media file."""
        self.import_media_files([file_path], select_first=True)

    def import_media_files(
        self,
        file_paths: list[str | Path],
        *,
        select_first: bool = True,
    ) -> list[str]:
        """
        Import one or more media files into self.media_items.
        Each newly added file inherits an independent copy of the current grading params
        as its starting baseline. Returns the list of valid imported/existing keys.
        """
        self._save_active_state()
        base_params = self.params.copy()
        base_preset = self.active_preset_key

        imported_keys: list[str] = []
        errors: list[str] = []

        for raw_p in file_paths:
            p = Path(raw_p)
            key = str(p.resolve())
            if key in self.media_items:
                self.media_items[key].checked = True
                imported_keys.append(key)
                continue
            try:
                info = engine.probe_media(p)
            except Exception as exc:
                errors.append(f"{p.name}: {exc}")
                continue
            init_ts = min(1.0, info.duration * 0.1) if info.is_video else 0.0
            self.media_items[key] = MediaItemState(
                key=key,
                info=info,
                params=base_params.copy(),
                baseline_params=base_params.copy(),
                preset_key=base_preset,
                timestamp=init_ts,
                checked=True,
                exported=False,
            )
            imported_keys.append(key)

        self._sync_media_lists()

        if imported_keys:
            if select_first or self.active_media_key is None:
                self.select_media_by_key(imported_keys[0])
            msg = (
                f"已导入 {len(imported_keys)} 个素材（共 {len(self.media_items)} 项，每条独立保存调色参数）"
                if len(imported_keys) > 1
                else f"已载入素材: {Path(imported_keys[0]).name}"
            )
            self.status_bar.showMessage(msg)

        if errors:
            QtWidgets.QMessageBox.warning(self, "部分文件无法读取", "\n".join(errors[:6]))
        return imported_keys

    def _save_active_state(self) -> None:
        """Persist current UI params, preset tag, and timestamp back to the active MediaItemState."""
        if not self.active_media_key or self.active_media_key not in self.media_items:
            return
        st = self.media_items[self.active_media_key]
        st.params = self.params.copy()
        st.preset_key = self.active_preset_key
        st.timestamp = self.current_timestamp

    def select_media_by_key(self, key: str) -> None:
        """Switch active media item, persisting previous item's params and restoring target item's params."""
        if key not in self.media_items:
            return
        if self.active_media_key and self.active_media_key != key:
            self._commit_pending_history()
            self._save_active_state()

        st = self.media_items[key]
        self.active_media_key = key
        self.media_info = st.info
        self.current_timestamp = st.timestamp
        self.params = st.params.copy()
        self.active_preset_key = st.preset_key

        # Restore this item's independent sliders, encoding settings, and preset highlight
        self._sync_ui_from_params(self.params)
        self._highlight_preset_button(self.active_preset_key)

        p = st.info.path
        if st.info.is_video:
            self.media_badge.setText(
                f"🎬 {p.name}  ·  {st.info.width}×{st.info.height}  ·  {st.info.fps:.2f}fps  ·  {format_time(st.info.duration)}"
            )
            self.video_bar.setVisible(True)
            self.seek_slider.blockSignals(True)
            pos = int((self.current_timestamp / st.info.duration) * 1000) if st.info.duration > 0 else 0
            self.seek_slider.setValue(pos)
            self.seek_slider.blockSignals(False)
            self.time_lbl.setText(f"{format_time(self.current_timestamp)} / {format_time(st.info.duration)}")
            self.pr_timeline_bar.setVisible(True)
            self._refresh_pr_timeline_ui()
        else:
            self.media_badge.setText(f"🖼 {p.name}  ·  {st.info.width}×{st.info.height}  ·  静态图片")
            self.video_bar.setVisible(False)
            self.pr_timeline_bar.setVisible(False)

        self._highlight_active_in_lists(key)
        self._update_undo_redo_buttons()
        self._extract_frame_and_render()
        self._refresh_ffmpeg_cli_display()
        self.status_bar.showMessage(f"当前素材: {p.name}  [{st.status_tag}]")

    def _clear_preview_empty(self) -> None:
        self._commit_pending_history()
        self.active_media_key = None
        self.media_info = None
        self.current_timestamp = 0.0
        self.media_badge.setText("未加载文件")
        self.render_badge.setText("滤镜就绪")
        self.video_bar.setVisible(False)
        self.pr_timeline_bar.setVisible(False)
        self.preview_canvas.set_original(None)
        self._update_undo_redo_buttons()
        self.preview_canvas.set_processed(None)
        self._refresh_ffmpeg_cli_display()

    def _sync_media_lists(self) -> None:
        """Synchronize both top_media_list and batch_list from self.media_items."""
        self._syncing_lists = True
        try:
            self.top_media_list.clear()
            self.batch_list.clear()

            for key, st in self.media_items.items():
                check = QtCore.Qt.CheckState.Checked if st.checked else QtCore.Qt.CheckState.Unchecked
                tip = st.tooltip_text()

                t_item = QtWidgets.QListWidgetItem(st.strip_text())
                t_item.setData(QtCore.Qt.ItemDataRole.UserRole, key)
                t_item.setFlags(t_item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                t_item.setCheckState(check)
                t_item.setToolTip(tip)
                if st.is_modified:
                    t_item.setForeground(QtGui.QColor("#F5C37C"))
                elif st.exported:
                    t_item.setForeground(QtGui.QColor("#6CE5CC"))
                self.top_media_list.addItem(t_item)

                b_item = QtWidgets.QListWidgetItem(st.batch_text())
                b_item.setData(QtCore.Qt.ItemDataRole.UserRole, key)
                b_item.setFlags(b_item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
                b_item.setCheckState(check)
                b_item.setToolTip(tip)
                if st.is_modified:
                    b_item.setForeground(QtGui.QColor("#F5C37C"))
                elif st.exported:
                    b_item.setForeground(QtGui.QColor("#6CE5CC"))
                self.batch_list.addItem(b_item)

            if self.active_media_key:
                self._highlight_active_in_lists(self.active_media_key)
            self._update_media_count_label()
        finally:
            self._syncing_lists = False

    def _highlight_active_in_lists(self, key: str) -> None:
        prev = self._syncing_lists
        self._syncing_lists = True
        try:
            for lw in (self.top_media_list, self.batch_list):
                for i in range(lw.count()):
                    it = lw.item(i)
                    if it.data(QtCore.Qt.ItemDataRole.UserRole) == key:
                        lw.setCurrentItem(it)
                        lw.scrollToItem(it)
                        break
        finally:
            self._syncing_lists = prev

    def _refresh_single_item_badge(self, key: str) -> None:
        """Update badge text/color for one media item in both lists without rebuilding."""
        st = self.media_items.get(key)
        if not st:
            return
        self._syncing_lists = True
        try:
            tip = st.tooltip_text()
            color = (
                QtGui.QColor("#F5C37C")
                if st.is_modified
                else (QtGui.QColor("#6CE5CC") if st.exported else QtGui.QColor("#DCE3EC"))
            )
            check = QtCore.Qt.CheckState.Checked if st.checked else QtCore.Qt.CheckState.Unchecked

            for lw, text in ((self.top_media_list, st.strip_text()), (self.batch_list, st.batch_text())):
                for i in range(lw.count()):
                    it = lw.item(i)
                    if it.data(QtCore.Qt.ItemDataRole.UserRole) == key:
                        it.setText(text)
                        it.setToolTip(tip)
                        it.setForeground(color)
                        it.setCheckState(check)
                        break
            self._update_media_count_label()
        finally:
            self._syncing_lists = False

    def _update_media_count_label(self) -> None:
        total = len(self.media_items)
        checked = sum(1 for st in self.media_items.values() if st.checked)
        self.lbl_media_count.setText(f"素材列表 ({total} · 已选 {checked})")

    def _on_top_strip_item_clicked(self, item: QtWidgets.QListWidgetItem) -> None:
        if self._syncing_lists:
            return
        key = item.data(QtCore.Qt.ItemDataRole.UserRole)
        if key and key != self.active_media_key:
            self.select_media_by_key(key)

    def _on_top_strip_item_changed(self, item: QtWidgets.QListWidgetItem) -> None:
        if self._syncing_lists:
            return
        key = item.data(QtCore.Qt.ItemDataRole.UserRole)
        if key in self.media_items:
            self.media_items[key].checked = item.checkState() == QtCore.Qt.CheckState.Checked
            self._refresh_single_item_badge(key)

    def _on_batch_list_item_changed(self, item: QtWidgets.QListWidgetItem) -> None:
        if self._syncing_lists:
            return
        key = item.data(QtCore.Qt.ItemDataRole.UserRole)
        if key in self.media_items:
            self.media_items[key].checked = item.checkState() == QtCore.Qt.CheckState.Checked
            self._refresh_single_item_badge(key)

    def _reset_current_media_params(self) -> None:
        """Reset ONLY the currently active media item back to Neutral defaults."""
        self._commit_pending_history()
        before = self._capture_current_snapshot()
        if not self.active_media_key or self.active_media_key not in self.media_items:
            self._apply_preset("neutral", render_now=False)
            return
        st = self.media_items[self.active_media_key]
        neutral = FilterParams()
        st.params = neutral.copy()
        st.baseline_params = neutral.copy()
        st.preset_key = "neutral"
        st.segmented_mode = False
        st.segments = []
        st.selected_segment_id = None
        st.exported = False

        self.params = neutral.copy()
        self.active_preset_key = "neutral"
        self._sync_ui_from_params(self.params)
        self._highlight_preset_button("neutral")
        self._refresh_pr_timeline_ui()
        self._refresh_single_item_badge(st.key)
        self._refresh_ffmpeg_cli_display()
        self._push_undo_snapshot(before)
        self._trigger_preview_render()
        self.status_bar.showMessage(f"已重置当前素材参数为原片默认: {st.info.path.name}")

    def _apply_current_params_to_all(self) -> None:
        """Copy current active parameters as an independent baseline to every item in the media list."""
        if not self.media_items:
            QtWidgets.QMessageBox.information(self, "提示", "素材列表为空，请先导入素材。")
            return
        self._save_active_state()
        tpl_params = self.params.copy()
        tpl_preset = self.active_preset_key

        for st in self.media_items.values():
            st.params = tpl_params.copy()
            st.baseline_params = tpl_params.copy()
            st.preset_key = tpl_preset
            st.exported = False

        self._sync_media_lists()
        self.status_bar.showMessage(
            f"已将当前参数应用到全部 {len(self.media_items)} 个素材（后续仍可逐条独立微调）"
        )

    def _remove_media_by_key(self, key: str) -> None:
        if key not in self.media_items:
            return
        keys = list(self.media_items.keys())
        idx = keys.index(key)
        removed_name = self.media_items[key].info.path.name
        del self.media_items[key]

        was_active = self.active_media_key == key
        self._sync_media_lists()

        if was_active:
            rem_keys = list(self.media_items.keys())
            if rem_keys:
                next_key = rem_keys[min(idx, len(rem_keys) - 1)]
                self.active_media_key = None
                self.select_media_by_key(next_key)
            else:
                self._clear_preview_empty()
        self.status_bar.showMessage(f"已从素材列表移除: {removed_name}")

    def _remove_active_media(self) -> None:
        if self.active_media_key:
            self._remove_media_by_key(self.active_media_key)

    def _remove_selected_batch_item(self) -> None:
        it = self.batch_list.currentItem()
        if it:
            key = it.data(QtCore.Qt.ItemDataRole.UserRole)
            if key:
                self._remove_media_by_key(key)

    def _clear_all_media(self) -> None:
        self.media_items.clear()
        self._sync_media_lists()
        self._clear_preview_empty()
        self.batch_progress.setValue(0)
        self.status_bar.showMessage("已清空素材列表")

    def _extract_frame_and_render(self) -> None:
        if not self.media_info:
            return
        try:
            bw, bh = engine.extract_preview_base_frame(
                self.media_info.path,
                self.media_info,
                self.current_timestamp,
                self._base_frame_path,
                max_dim=1280,
            )
            self._base_w, self._base_h = bw, bh
            orig_pix = QtGui.QPixmap(str(self._base_frame_path))
            self.preview_canvas.set_original(orig_pix)
            self._trigger_preview_render()
        except Exception as exc:
            self.status_bar.showMessage(f"提取预览帧失败: {exc}")

    def _set_compare_mode(self, mode: str) -> None:
        self.btn_side_by_side.setChecked(mode == "side_by_side")
        self.btn_split_wipe.setChecked(mode == "split")
        self.preview_canvas.set_mode(mode)

    def _on_bypass_toggled(self, checked: bool) -> None:
        if checked:
            self.status_bar.showMessage("已开启「基准直出对照」：临时旁路所有调色、抽帧与特效以核对原片底色")
            if self.media_info and self._base_frame_path.exists():
                self._cancel_active_preview_worker()
                orig_pix = QtGui.QPixmap(str(self._base_frame_path))
                self.preview_canvas.set_processed(orig_pix)
                self.render_badge.setText("基准直出对照 · 已旁路")
            else:
                self.render_badge.setText("基准直出对照 · 已开启")
        else:
            self.status_bar.showMessage("已退出「基准直出对照」，恢复实时滤镜预览")
            if self.media_info:
                self._trigger_preview_render()
            else:
                self.render_badge.setText("滤镜就绪")

    def _on_seek_slider_changed(self, value: int) -> None:
        if not self.media_info or not self.media_info.is_video or self.media_info.duration <= 0:
            return
        self.current_timestamp = (value / 1000.0) * max(0.0, self.media_info.duration - 0.1)
        if self.active_media_key in self.media_items:
            self.media_items[self.active_media_key].timestamp = self.current_timestamp
        self.time_lbl.setText(f"{format_time(self.current_timestamp)} / {format_time(self.media_info.duration)}")
        self._sync_segment_for_playhead()
        self._seek_debounce.start()

    def _step_video(self, delta: float) -> None:
        if not self.media_info or not self.media_info.is_video or self.media_info.duration <= 0:
            return
        new_t = max(0.0, min(self.media_info.duration - 0.1, self.current_timestamp + delta))
        self.current_timestamp = new_t
        if self.active_media_key in self.media_items:
            self.media_items[self.active_media_key].timestamp = new_t
        self.seek_slider.blockSignals(True)
        self.seek_slider.setValue(int((new_t / self.media_info.duration) * 1000))
        self.seek_slider.blockSignals(False)
        self.time_lbl.setText(f"{format_time(self.current_timestamp)} / {format_time(self.media_info.duration)}")
        self._sync_segment_for_playhead()
        self._extract_frame_and_render()

    # ------------------------------------------------------------------
    # Premiere-Style Segmented Filter Timeline Actions
    # ------------------------------------------------------------------
    def _refresh_pr_timeline_ui(self) -> None:
        st = self.media_items.get(self.active_media_key or "")
        if not st or not st.info.is_video:
            self.pr_timeline_bar.setVisible(False)
            return
        dur_ms = max(200, int(round(st.info.duration * 1000.0)))
        ph_ms = max(0, min(dur_ms, int(round(self.current_timestamp * 1000.0))))

        self.chk_segmented_mode.blockSignals(True)
        self.chk_segmented_mode.setChecked(st.segmented_mode)
        self.chk_segmented_mode.blockSignals(False)

        show_track = st.segmented_mode
        self.pr_timeline.setVisible(show_track)
        for b in (self.btn_seg_split, self.btn_seg_add, self.btn_seg_del):
            b.setVisible(show_track)

        if show_track:
            self.pr_timeline.set_state(dur_ms, ph_ms, st.segments, st.selected_segment_id)
            sel = next((s for s in st.segments if s.id == st.selected_segment_id), None)
            if sel:
                self.lbl_seg_info.setText(
                    f"共 {len(st.segments)} 段 · 选中: {format_time(sel.start_ms/1000)}~{format_time(sel.end_ms/1000)} [{sel.label}]"
                )
            else:
                self.lbl_seg_info.setText(f"共 {len(st.segments)} 段 · 当前播放头在空白区（原片）")
        else:
            self.lbl_seg_info.setText("全局模式 · 0% ~ 100% 全时长")

    # ------------------------------------------------------------------
    # Undo / Redo History Engine (Per-Media + 400ms / Drag Coalescing)
    # ------------------------------------------------------------------
    def _setup_undo_redo_shortcuts(self) -> None:
        sc_undo = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Z"), self)
        sc_undo.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
        sc_undo.activated.connect(self._handle_shortcut_undo)

        sc_redo = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Y"), self)
        sc_redo.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
        sc_redo.activated.connect(self._handle_shortcut_redo)

        sc_redo_alt = QtGui.QShortcut(QtGui.QKeySequence("Ctrl+Shift+Z"), self)
        sc_redo_alt.setContext(QtCore.Qt.ShortcutContext.WindowShortcut)
        sc_redo_alt.activated.connect(self._handle_shortcut_redo)
        self._undo_shortcuts = (sc_undo, sc_redo, sc_redo_alt)

    def _focused_text_editor(self) -> QtWidgets.QWidget | None:
        fw = QtWidgets.QApplication.focusWidget()
        if isinstance(fw, (QtWidgets.QLineEdit, QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)):
            if not fw.isReadOnly():
                return fw
        if isinstance(fw, QtWidgets.QAbstractSpinBox):
            le = fw.lineEdit()
            if le is not None and not le.isReadOnly():
                return le
        return None

    def _handle_shortcut_undo(self) -> None:
        editor = self._focused_text_editor()
        if editor is not None:
            editor.undo()  # type: ignore[attr-defined]
            return
        self._undo()

    def _handle_shortcut_redo(self) -> None:
        editor = self._focused_text_editor()
        if editor is not None:
            editor.redo()  # type: ignore[attr-defined]
            return
        self._redo()

    def _active_history_stacks(self, media_key: str | None = None) -> tuple[list[EditSnapshot], list[EditSnapshot]]:
        key = media_key if media_key is not None else self.active_media_key
        if key and key in self.media_items:
            st = self.media_items[key]
            return st.undo_stack, st.redo_stack
        return self._global_undo_stack, self._global_redo_stack

    def _capture_current_snapshot(self) -> EditSnapshot:
        st = self.media_items.get(self.active_media_key or "")
        if st is not None:
            return EditSnapshot(
                params=st.params.copy(),
                preset_key=st.preset_key,
                segmented_mode=st.segmented_mode,
                segments=st.segments,
                selected_segment_id=st.selected_segment_id,
            ).clone()
        return EditSnapshot(
            params=self.params.copy(),
            preset_key=self.active_preset_key,
            segmented_mode=False,
            segments=[],
            selected_segment_id=None,
        ).clone()

    def _apply_snapshot(self, snap: EditSnapshot) -> None:
        restored = snap.clone()
        self._restoring_history = True
        try:
            st = self.media_items.get(self.active_media_key or "")
            if st is not None:
                st.params = restored.params.copy()
                st.preset_key = restored.preset_key
                st.segmented_mode = restored.segmented_mode
                st.segments = restored.segments
                st.selected_segment_id = restored.selected_segment_id
                st.exported = False

                if st.info.is_video and st.segmented_mode and st.selected_segment_id:
                    sel = next((s for s in st.segments if s.id == st.selected_segment_id), None)
                    if sel is not None:
                        self.params = sel.params.copy()
                        self.active_preset_key = sel.preset_key
                    else:
                        self.params = st.params.copy()
                        self.active_preset_key = st.preset_key
                else:
                    self.params = st.params.copy()
                    self.active_preset_key = st.preset_key
                self._sync_ui_from_params(self.params)
                self._highlight_preset_button(self.active_preset_key)
                self._refresh_pr_timeline_ui()
                self._refresh_single_item_badge(st.key)
            else:
                self.params = restored.params.copy()
                self.active_preset_key = restored.preset_key
                self._sync_ui_from_params(self.params)
                self._highlight_preset_button(self.active_preset_key)
        finally:
            self._restoring_history = False

        self._refresh_ffmpeg_cli_display()
        self._update_undo_redo_buttons()
        if self.media_info:
            self._trigger_preview_render()

    def _on_control_drag_started(self) -> None:
        if self._restoring_history:
            return
        self._is_dragging_control = True
        self._history_coalesce_timer.stop()
        if self._pending_history_before is None:
            self._pending_history_before = self._capture_current_snapshot()
            self._pending_history_key = self.active_media_key

    def _on_control_drag_finished(self) -> None:
        self._is_dragging_control = False
        self._commit_pending_history()

    def _push_undo_snapshot(self, before: EditSnapshot, media_key: str | None = None) -> None:
        if self._restoring_history:
            return
        cur = self._capture_current_snapshot()
        if before.same_as(cur):
            self._update_undo_redo_buttons()
            return
        undo_stack, redo_stack = self._active_history_stacks(media_key)
        undo_stack.append(before.clone())
        if len(undo_stack) > MAX_HISTORY_DEPTH:
            del undo_stack[:-MAX_HISTORY_DEPTH]
        redo_stack.clear()
        self._update_undo_redo_buttons()

    def _commit_pending_history(self) -> None:
        self._history_coalesce_timer.stop()
        before = self._pending_history_before
        key = self._pending_history_key
        self._pending_history_before = None
        self._pending_history_key = None
        if before is None or self._restoring_history:
            return
        self._push_undo_snapshot(before, media_key=key)

    def _update_undo_redo_buttons(self) -> None:
        if not hasattr(self, "btn_undo") or not hasattr(self, "btn_redo"):
            return
        undo_stack, redo_stack = self._active_history_stacks()
        has_pending_diff = (
            self._pending_history_before is not None
            and not self._pending_history_before.same_as(self._capture_current_snapshot())
        )
        self.btn_undo.setEnabled(bool(undo_stack) or has_pending_diff)
        self.btn_redo.setEnabled(bool(redo_stack))

    def _undo(self) -> None:
        self._is_dragging_control = False
        self._commit_pending_history()
        undo_stack, redo_stack = self._active_history_stacks()
        if not undo_stack:
            self._update_undo_redo_buttons()
            return
        current = self._capture_current_snapshot()
        prev = undo_stack.pop()
        redo_stack.append(current)
        if len(redo_stack) > MAX_HISTORY_DEPTH:
            del redo_stack[:-MAX_HISTORY_DEPTH]
        self._apply_snapshot(prev)
        self.status_bar.showMessage(f"已撤销（剩余可撤销 {len(undo_stack)} 步）")

    def _redo(self) -> None:
        self._is_dragging_control = False
        self._commit_pending_history()
        undo_stack, redo_stack = self._active_history_stacks()
        if not redo_stack:
            self._update_undo_redo_buttons()
            return
        current = self._capture_current_snapshot()
        nxt = redo_stack.pop()
        undo_stack.append(current)
        if len(undo_stack) > MAX_HISTORY_DEPTH:
            del undo_stack[:-MAX_HISTORY_DEPTH]
        self._apply_snapshot(nxt)
        self.status_bar.showMessage(f"已重做（剩余可重做 {len(redo_stack)} 步）")

    def _on_segmented_mode_toggled(self, checked: bool) -> None:
        st = self.media_items.get(self.active_media_key or "")
        if not st or not st.info.is_video:
            return
        self._commit_pending_history()
        before = self._capture_current_snapshot()
        st.segmented_mode = checked
        dur_ms = max(200, int(round(st.info.duration * 1000.0)))
        if checked and not st.segments:
            seg = TimelineSegment(
                start_ms=0,
                end_ms=dur_ms,
                params=st.params.copy(),
                preset_key=st.preset_key,
                label=segment_label_for_preset(st.preset_key),
                color_hex=segment_color_for_preset(st.preset_key),
            )
            st.segments = [seg]
            st.selected_segment_id = seg.id
        elif checked and st.segments and not st.selected_segment_id:
            st.selected_segment_id = st.segments[0].id
        self._refresh_pr_timeline_ui()
        self._sync_segment_for_playhead()
        self._refresh_single_item_badge(st.key)
        self._refresh_ffmpeg_cli_display()
        self._push_undo_snapshot(before)
        self._trigger_preview_render()
        self.status_bar.showMessage(
            "已开启「精确分段滤镜」：拖拽色块边缘裁剪起止点，点击「✂ 播放头剪切」拆分多段不同滤镜"
            if checked
            else "已切回全局模式：当前参数作用于整段视频 (0%~100%)"
        )

    def _on_pr_playhead_changed(self, ms: int) -> None:
        if not self.media_info or not self.media_info.is_video or self.media_info.duration <= 0:
            return
        self.current_timestamp = max(0.0, min(self.media_info.duration - 0.05, ms / 1000.0))
        if self.active_media_key in self.media_items:
            self.media_items[self.active_media_key].timestamp = self.current_timestamp
        self.seek_slider.blockSignals(True)
        self.seek_slider.setValue(int((self.current_timestamp / self.media_info.duration) * 1000))
        self.seek_slider.blockSignals(False)
        self.time_lbl.setText(f"{format_time(self.current_timestamp)} / {format_time(self.media_info.duration)}")
        self._sync_segment_for_playhead()
        self._seek_debounce.start()

    def _on_pr_segment_selected(self, seg_id: str) -> None:
        st = self.media_items.get(self.active_media_key or "")
        if not st or not st.segmented_mode:
            return
        seg = next((s for s in st.segments if s.id == seg_id), None)
        if not seg:
            return
        st.selected_segment_id = seg.id
        self.params = seg.params.copy()
        self.active_preset_key = seg.preset_key
        self._sync_ui_from_params(self.params)
        self._highlight_preset_button(self.active_preset_key)
        self._refresh_pr_timeline_ui()
        self._trigger_preview_render()

    def _on_pr_segments_edited(self) -> None:
        st = self.media_items.get(self.active_media_key or "")
        if not st or not st.segmented_mode:
            return
        st.exported = False
        self._refresh_pr_timeline_ui()
        self._refresh_ffmpeg_cli_display()
        self._preview_debounce.start()

    def _sync_segment_for_playhead(self) -> None:
        st = self.media_items.get(self.active_media_key or "")
        if not st or not st.info.is_video or not st.segmented_mode:
            return
        ph_ms = int(round(self.current_timestamp * 1000.0))
        hit = resolve_segment_at(st.segments, ph_ms)
        if hit is not None:
            if st.selected_segment_id != hit.id:
                st.selected_segment_id = hit.id
                self.params = hit.params.copy()
                self.active_preset_key = hit.preset_key
                self._sync_ui_from_params(self.params)
                self._highlight_preset_button(self.active_preset_key)
        self._refresh_pr_timeline_ui()

    def _split_segment_at_playhead(self) -> None:
        st = self.media_items.get(self.active_media_key or "")
        if not st or not st.info.is_video or not st.segmented_mode:
            return
        ph_ms = int(round(self.current_timestamp * 1000.0))
        hit = resolve_segment_at(st.segments, ph_ms)
        if not hit:
            self.status_bar.showMessage("当前播放头处没有可剪切的滤镜分段，请先拖动播放头到色块内")
            return
        if ph_ms - hit.start_ms < PremiereTimelineWidget.MIN_SEG_MS or hit.end_ms - ph_ms < PremiereTimelineWidget.MIN_SEG_MS:
            self.status_bar.showMessage("播放头太靠近分段边缘（每段至少需保留 0.2 秒），请移动播放头后再剪切")
            return
        self._commit_pending_history()
        before = self._capture_current_snapshot()
        right_seg = TimelineSegment(
            start_ms=ph_ms,
            end_ms=hit.end_ms,
            params=hit.params.copy(),
            preset_key=hit.preset_key,
            label=hit.label,
            color_hex=hit.color_hex,
        )
        hit.end_ms = ph_ms
        st.segments.append(right_seg)
        st.segments.sort(key=lambda s: s.start_ms)
        st.selected_segment_id = right_seg.id
        self.params = right_seg.params.copy()
        self.active_preset_key = right_seg.preset_key
        self._sync_ui_from_params(self.params)
        self._highlight_preset_button(self.active_preset_key)
        self._refresh_pr_timeline_ui()
        self._refresh_ffmpeg_cli_display()
        self._push_undo_snapshot(before)
        self.status_bar.showMessage(f"已在 {format_time(ph_ms/1000)} 处完成剪切，现可为右侧新分段独立切换预设或微调参数")

    def _add_segment_at_playhead(self) -> None:
        st = self.media_items.get(self.active_media_key or "")
        if not st or not st.info.is_video or not st.segmented_mode:
            return
        dur_ms = max(200, int(round(st.info.duration * 1000.0)))
        ph_ms = max(0, min(dur_ms, int(round(self.current_timestamp * 1000.0))))
        if resolve_segment_at(st.segments, ph_ms) is not None:
            self.status_bar.showMessage("当前播放头已有分段覆盖，请移到空白区间再点击「+ 补段」")
            return
        left_b = 0
        right_b = dur_ms
        for s in st.segments:
            if s.end_ms <= ph_ms:
                left_b = max(left_b, s.end_ms)
            if s.start_ms >= ph_ms:
                right_b = min(right_b, s.start_ms)
        if right_b - left_b < PremiereTimelineWidget.MIN_SEG_MS:
            self.status_bar.showMessage("空白区间过窄，无法插入新分段")
            return
        self._commit_pending_history()
        before = self._capture_current_snapshot()
        new_seg = TimelineSegment(
            start_ms=left_b,
            end_ms=right_b,
            params=self.params.copy(),
            preset_key=self.active_preset_key,
            label=segment_label_for_preset(self.active_preset_key),
            color_hex=segment_color_for_preset(self.active_preset_key),
        )
        st.segments.append(new_seg)
        st.segments.sort(key=lambda s: s.start_ms)
        st.selected_segment_id = new_seg.id
        self._refresh_pr_timeline_ui()
        self._refresh_ffmpeg_cli_display()
        self._push_undo_snapshot(before)
        self._trigger_preview_render()

    def _delete_selected_segment(self) -> None:
        st = self.media_items.get(self.active_media_key or "")
        if not st or not st.info.is_video or not st.segmented_mode or not st.selected_segment_id:
            return
        self._commit_pending_history()
        before = self._capture_current_snapshot()
        st.segments = [s for s in st.segments if s.id != st.selected_segment_id]
        st.selected_segment_id = st.segments[0].id if st.segments else None
        self._refresh_pr_timeline_ui()
        self._refresh_ffmpeg_cli_display()
        self._push_undo_snapshot(before)
        self._trigger_preview_render()
        self.status_bar.showMessage("已删除选中分段（空白区间将保留原片画面）")

    # ------------------------------------------------------------------
    # Parameter Sync, Debounced Live Preview & Presets
    # ------------------------------------------------------------------
    def _collect_params_from_ui(self) -> FilterParams:
        return FilterParams(
            brightness=self._sliders["brightness"].value(),
            contrast=self._sliders["contrast"].value(),
            gamma=self._sliders["gamma"].value(),
            black_lift=self._sliders["black_lift"].value(),
            highlight_rolloff=self._sliders["highlight_rolloff"].value(),
            saturation=self._sliders["saturation"].value(),
            shadow_temp=self._sliders["shadow_temp"].value(),
            highlight_temp=self._sliders["highlight_temp"].value(),
            green_cyan=self._sliders["green_cyan"].value(),
            hue_shift=self._sliders["hue_shift"].value(),
            downscale_enabled=self.chk_downscale.isChecked(),
            downscale_width=int(round(self._sliders["downscale_width"].value())),
            bloom_opacity=self._sliders["bloom_opacity"].value(),
            bloom_threshold=int(round(self._sliders["bloom_threshold"].value())),
            bloom_sigma=self._sliders["bloom_sigma"].value(),
            ca_h=int(round(self._sliders["ca_h"].value())),
            ca_v=int(round(self._sliders["ca_v"].value())),
            grain_strength=int(round(self._sliders["grain_strength"].value())),
            vignette_angle=self._sliders["vignette_angle"].value(),
            step_print_enabled=self.chk_step_print.isChecked(),
            step_fps=int(round(self._sliders["step_fps"].value())),
            tmix_frames=int(round(self._sliders["tmix_frames"].value())),
            tmix_weights=self.edit_tmix_weights.text().strip() or "1 1.3 1.7 2.2",
            vlc_enabled=self.chk_vlc.isChecked(),
            vlc_intensity=self._sliders["vlc_intensity"].value(),
            crt_enabled=self.chk_crt.isChecked(),
            crt_spacing=int(round(self._sliders["crt_spacing"].value())),
            crt_depth=self._sliders["crt_depth"].value(),
            light_leak_enabled=self.chk_light_leak.isChecked(),
            light_leak_side=str(self.cmb_light_leak_side.currentData() or "left"),
            light_leak_intensity=self._sliders["light_leak_intensity"].value(),
            date_stamp_enabled=self.chk_date_stamp.isChecked(),
            date_stamp_text=self.edit_date_stamp.text(),
            vhs_head_switch_enabled=self.chk_vhs_head.isChecked(),
            vhs_head_switch_intensity=self._sliders["vhs_head_switch_intensity"].value(),
            film_dust=self._sliders["film_dust"].value(),
            film_scratch=self._sliders["film_scratch"].value(),
            brightness_flicker=self._sliders["brightness_flicker"].value(),
            custom_text_enabled=self.chk_custom_text.isChecked(),
            custom_text_content=self.edit_custom_text.text(),
            custom_text_position=str(self.cmb_custom_text_pos.currentData() or "bottom_left"),
            custom_text_offset_x=int(round(self._sliders["custom_text_offset_x"].value())),
            custom_text_offset_y=int(round(self._sliders["custom_text_offset_y"].value())),
            custom_text_size=int(round(self._sliders["custom_text_size"].value())),
            custom_text_color=self.edit_custom_text_color.text().strip() or "#FFFFFF",
            custom_text_border=int(round(self._sliders["custom_text_border"].value())),
            custom_text_shadow=self.chk_custom_text_shadow.isChecked(),
            custom_text_start=float(self.spin_text_start.value()),
            custom_text_end=float(self.spin_text_end.value()),
            osd_gauge_enabled=self.chk_osd_gauge.isChecked(),
            osd_gauge_text=self.edit_osd_gauge.text(),
            fps_mode=str(self.cmb_fps.currentData() or "original"),
            crf=int(self.sld_crf.value()),
            audio_mode=str(self.cmb_audio.currentData() or "copy"),
        ).clamped()

    def _sync_ui_from_params(self, p: FilterParams) -> None:
        mapping = {
            "brightness": p.brightness,
            "contrast": p.contrast,
            "gamma": p.gamma,
            "black_lift": p.black_lift,
            "highlight_rolloff": p.highlight_rolloff,
            "saturation": p.saturation,
            "shadow_temp": p.shadow_temp,
            "highlight_temp": p.highlight_temp,
            "green_cyan": p.green_cyan,
            "hue_shift": p.hue_shift,
            "downscale_width": float(p.downscale_width),
            "bloom_opacity": p.bloom_opacity,
            "bloom_threshold": float(p.bloom_threshold),
            "bloom_sigma": p.bloom_sigma,
            "ca_h": float(p.ca_h),
            "ca_v": float(p.ca_v),
            "grain_strength": float(p.grain_strength),
            "vignette_angle": p.vignette_angle,
            "step_fps": float(p.step_fps),
            "tmix_frames": float(p.tmix_frames),
            "vlc_intensity": p.vlc_intensity,
            "crt_spacing": float(p.crt_spacing),
            "crt_depth": p.crt_depth,
            "light_leak_intensity": p.light_leak_intensity,
            "vhs_head_switch_intensity": p.vhs_head_switch_intensity,
            "film_dust": p.film_dust,
            "film_scratch": p.film_scratch,
            "brightness_flicker": p.brightness_flicker,
            "custom_text_size": float(p.custom_text_size),
            "custom_text_offset_x": float(p.custom_text_offset_x),
            "custom_text_offset_y": float(p.custom_text_offset_y),
            "custom_text_border": float(p.custom_text_border),
        }
        for k, v in mapping.items():
            self._sliders[k].set_value(v, silent=True)

        for chk, val in (
            (self.chk_downscale, p.downscale_enabled),
            (self.chk_step_print, p.step_print_enabled),
            (self.chk_vlc, p.vlc_enabled),
            (self.chk_crt, p.crt_enabled),
            (self.chk_light_leak, p.light_leak_enabled),
            (self.chk_date_stamp, p.date_stamp_enabled),
            (self.chk_vhs_head, p.vhs_head_switch_enabled),
            (self.chk_custom_text, p.custom_text_enabled),
            (self.chk_custom_text_shadow, p.custom_text_shadow),
            (self.chk_osd_gauge, p.osd_gauge_enabled),
        ):
            chk.blockSignals(True)
            chk.setChecked(val)
            chk.blockSignals(False)

        self.edit_tmix_weights.blockSignals(True)
        self.edit_tmix_weights.setText(p.tmix_weights)
        self.edit_tmix_weights.blockSignals(False)

        self.cmb_light_leak_side.blockSignals(True)
        lidx = self.cmb_light_leak_side.findData(p.light_leak_side)
        if lidx >= 0:
            self.cmb_light_leak_side.setCurrentIndex(lidx)
        self.cmb_light_leak_side.blockSignals(False)

        self.edit_date_stamp.blockSignals(True)
        self.edit_date_stamp.setText(p.date_stamp_text)
        self.edit_date_stamp.blockSignals(False)

        self.edit_custom_text.blockSignals(True)
        self.edit_custom_text.setText(p.custom_text_content)
        self.edit_custom_text.blockSignals(False)

        self.cmb_custom_text_pos.blockSignals(True)
        pidx = self.cmb_custom_text_pos.findData(p.custom_text_position)
        if pidx >= 0:
            self.cmb_custom_text_pos.setCurrentIndex(pidx)
        self.cmb_custom_text_pos.blockSignals(False)

        self.edit_custom_text_color.blockSignals(True)
        self.edit_custom_text_color.setText(p.custom_text_color)
        self.edit_custom_text_color.blockSignals(False)

        self.spin_text_start.blockSignals(True)
        self.spin_text_start.setValue(p.custom_text_start)
        self.spin_text_start.blockSignals(False)

        self.spin_text_end.blockSignals(True)
        self.spin_text_end.setValue(p.custom_text_end)
        self.spin_text_end.blockSignals(False)

        self.edit_osd_gauge.blockSignals(True)
        self.edit_osd_gauge.setText(p.osd_gauge_text)
        self.edit_osd_gauge.blockSignals(False)

        self.cmb_fps.blockSignals(True)
        idx = self.cmb_fps.findData(p.fps_mode)
        if idx >= 0:
            self.cmb_fps.setCurrentIndex(idx)
        self.cmb_fps.blockSignals(False)

        self.sld_crf.blockSignals(True)
        self.sld_crf.setValue(p.crf)
        self.sld_crf.blockSignals(False)
        self._update_crf_label(p.crf)

        self.cmb_audio.blockSignals(True)
        aidx = self.cmb_audio.findData(p.audio_mode)
        if aidx >= 0:
            self.cmb_audio.setCurrentIndex(aidx)
        self.cmb_audio.blockSignals(False)

    def _highlight_preset_button(self, active_key: str | None) -> None:
        for key, btn in self._preset_buttons.items():
            btn.setProperty("active", "true" if key == active_key else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _apply_preset(self, key: str, render_now: bool = True, record_history: bool = True) -> None:
        tpl = PRESET_BY_KEY.get(key)
        if not tpl:
            return
        before = None
        if record_history:
            self._commit_pending_history()
            before = self._capture_current_snapshot()
        self.active_preset_key = key
        self.params = tpl.params.copy()
        self._sync_ui_from_params(self.params)
        self._highlight_preset_button(key)
        if self.active_media_key in self.media_items:
            st = self.media_items[self.active_media_key]
            if st.info.is_video and st.segmented_mode and st.selected_segment_id:
                seg = next((s for s in st.segments if s.id == st.selected_segment_id), None)
                if seg:
                    seg.params = self.params.copy()
                    seg.preset_key = key
                    seg.label = tpl.short_label
                    seg.color_hex = segment_color_for_preset(key)
                self._refresh_pr_timeline_ui()
            else:
                st.params = self.params.copy()
                st.preset_key = key
            st.exported = False
            self._refresh_single_item_badge(st.key)
        if record_history and before is not None:
            self._push_undo_snapshot(before)
        self._refresh_ffmpeg_cli_display()
        self.status_bar.showMessage(f"已为当前素材应用风格模板: {tpl.name}")
        if render_now and self.media_info:
            self._trigger_preview_render()

    def _format_crf_label(self, val: float) -> str:
        iv = int(round(val))
        if iv <= 18:
            hint = "高画质"
        elif iv <= 23:
            hint = "均衡"
        elif iv <= 28:
            hint = "复古压缩"
        else:
            hint = "高压缩 Lo-Fi"
        return f"{iv} ({hint})"

    def _on_crf_changed(self, val: int) -> None:
        self._update_crf_label(val)
        self._on_param_ui_changed("crf")

    def _on_crf_manual_input(self, val: float) -> None:
        iv = max(14, min(35, int(round(val))))
        self.sld_crf.blockSignals(True)
        self.sld_crf.setValue(iv)
        self.sld_crf.blockSignals(False)
        self._update_crf_label(iv)
        self._on_param_ui_changed("crf")

    def _update_crf_label(self, val: int) -> None:
        self.lbl_crf.set_display_value(val)

    def _toggle_text_advanced_box(self, expanded: bool) -> None:
        self.text_advanced_box.setVisible(expanded)
        self.btn_text_advanced.setText(
            "▾ 收起微调：XY 坐标 / 描边阴影 / 生效时间段"
            if expanded
            else "▸ 展开微调：XY 坐标 / 描边阴影 / 生效时间段"
        )

    def _apply_quick_custom_text(self, template_text: str) -> None:
        """Fill custom text from a quick preset button and auto-enable the layer."""
        self._commit_pending_history()
        before = self._capture_current_snapshot()
        self.edit_custom_text.blockSignals(True)
        self.edit_custom_text.setText(template_text)
        self.edit_custom_text.blockSignals(False)
        if not self.chk_custom_text.isChecked():
            self.chk_custom_text.blockSignals(True)
            self.chk_custom_text.setChecked(True)
            self.chk_custom_text.blockSignals(False)
        self._on_param_ui_changed("custom_text_content", record_history=False)
        self._push_undo_snapshot(before)

    def _pick_custom_text_color(self) -> None:
        init_col = QtGui.QColor(self.edit_custom_text_color.text().strip() or "#FFFFFF")
        if not init_col.isValid():
            init_col = QtGui.QColor("#FFFFFF")
        dlg = QtWidgets.QColorDialog(init_col, self)
        dlg.setOption(QtWidgets.QColorDialog.ColorDialogOption.DontUseNativeDialog, True)
        dlg.setPalette(build_dark_palette())
        dlg.setWindowTitle("选择自由文字颜色")
        if dlg.exec() == QtWidgets.QDialog.DialogCode.Accepted:
            chosen = dlg.selectedColor()
            if chosen.isValid():
                self.edit_custom_text_color.setText(chosen.name().upper())

    def _on_param_ui_changed(self, _key: str, record_history: bool = True) -> None:
        if self._restoring_history:
            return

        discrete_keys = {
            "downscale_enabled",
            "step_print_enabled",
            "vlc_enabled",
            "crt_enabled",
            "light_leak_enabled",
            "light_leak_side",
            "date_stamp_enabled",
            "vhs_head_switch_enabled",
            "custom_text_enabled",
            "custom_text_position",
            "custom_text_shadow",
            "osd_gauge_enabled",
            "fps_mode",
            "audio_mode",
        }
        is_discrete = _key in discrete_keys
        discrete_before: EditSnapshot | None = None
        if record_history:
            if is_discrete:
                self._commit_pending_history()
                discrete_before = self._capture_current_snapshot()
            elif self._pending_history_before is None:
                self._pending_history_before = self._capture_current_snapshot()
                self._pending_history_key = self.active_media_key

        # Auto-enable Custom Free Text Layer when user enters text or tweaks position/size/color
        if _key == "custom_text_content" and self.edit_custom_text.text().strip():
            if not self.chk_custom_text.isChecked():
                self.chk_custom_text.blockSignals(True)
                self.chk_custom_text.setChecked(True)
                self.chk_custom_text.blockSignals(False)
        elif _key in ("custom_text_position", "custom_text_size", "custom_text_color"):
            if not self.chk_custom_text.isChecked():
                self.chk_custom_text.blockSignals(True)
                self.chk_custom_text.setChecked(True)
                self.chk_custom_text.blockSignals(False)

        self.params = self._collect_params_from_ui()
        self.active_preset_key = None
        self._highlight_preset_button(None)
        if self.active_media_key in self.media_items:
            st = self.media_items[self.active_media_key]
            if st.info.is_video and st.segmented_mode and st.selected_segment_id:
                seg = next((s for s in st.segments if s.id == st.selected_segment_id), None)
                if seg:
                    seg.params = self.params.copy()
                    seg.preset_key = None
                    seg.label = "自定义"
                    seg.color_hex = segment_color_for_preset(None)
                self._refresh_pr_timeline_ui()
            else:
                st.params = self.params.copy()
                st.preset_key = None
            st.exported = False
            self._refresh_single_item_badge(st.key)

        if record_history:
            if is_discrete and discrete_before is not None:
                self._push_undo_snapshot(discrete_before)
            else:
                if not self._is_dragging_control:
                    self._history_coalesce_timer.start()
                self._update_undo_redo_buttons()

        self._refresh_ffmpeg_cli_display()
        non_visual_keys = {
            "fps_mode",
            "crf",
            "audio_mode",
            "step_print_enabled",
            "step_fps",
            "tmix_frames",
            "tmix_weights",
            "custom_text_start",
            "custom_text_end",
        }
        if self.media_info and _key not in non_visual_keys:
            # Debounce ~150ms to prevent preview stutter during slider dragging
            self._preview_debounce.start()

    def _cancel_active_preview_worker(self) -> None:
        if self._render_worker and self._render_worker.isRunning():
            old = self._render_worker
            old.cancel()
            # Keep a reference until Qt finishes the thread to avoid QThread GC abort
            self._retired_render_workers.add(old)
            old.finished.connect(lambda w=old: self._retired_render_workers.discard(w))

    def _trigger_preview_render(self) -> None:
        if not self.media_info or not self._base_frame_path.exists():
            return

        if self.btn_bypass_preview.isChecked():
            self._cancel_active_preview_worker()
            self.preview_canvas.set_processed(QtGui.QPixmap(str(self._base_frame_path)))
            self.render_badge.setText("基准直出对照 · 已旁路")
            return

        self._cancel_active_preview_worker()

        self._render_seq += 1
        seq = self._render_seq
        self.preview_canvas.set_rendering(True)

        render_params = self.params.copy()
        st = self.media_items.get(self.active_media_key or "")
        if st and st.info.is_video and st.segmented_mode:
            ph_ms = int(round(self.current_timestamp * 1000.0))
            hit = resolve_segment_at(st.segments, ph_ms)
            render_params = hit.params.copy() if hit else FilterParams()

        worker = PreviewRenderWorker(
            seq=seq,
            base_frame_path=self._base_frame_path,
            base_w=self._base_w,
            base_h=self._base_h,
            src_w=self.media_info.width,
            src_h=self.media_info.height,
            params=render_params,
            is_video=self.media_info.is_video,
            seed_offset=int(round(self.current_timestamp * 24.0)) if self.media_info.is_video else 0,
        )
        worker.finishedRender.connect(self._on_preview_rendered)
        self._render_worker = worker
        worker.start()

    def _on_preview_rendered(
        self, seq: int, image: QtGui.QImage, elapsed_ms: float, active_nodes: list, error: str
    ) -> None:
        if seq != self._render_seq:
            return
        if error:
            self.preview_canvas.set_rendering(False)
            self.render_badge.setText("渲染异常")
            self.status_bar.showMessage(f"滤镜渲染报错: {error}")
            return

        pix = QtGui.QPixmap.fromImage(image)
        self.preview_canvas.set_processed(pix)
        node_str = f"{len(active_nodes)} 节点" if active_nodes else "直通原片"
        self.render_badge.setText(f"⚡ {elapsed_ms:.0f} ms · {node_str}")

    def _refresh_ffmpeg_cli_display(self) -> None:
        if self.media_info:
            info = self.media_info
            in_path = info.path
            out_dir = Path(self.edit_export_dir.text().strip() or EXPORTS_DIR)
            out_ext = ".mp4" if info.is_video else (info.path.suffix.lower() if info.path.suffix.lower() in (".png", ".jpg", ".jpeg") else ".png")
            out_path = out_dir / f"{info.path.stem}_lofi{out_ext}"
        else:
            info = engine.MediaInfo(Path("input.mp4"), "video", 1920, 1080, 30.0, 10.0, True, "h264")
            in_path = Path("input.mp4")
            out_path = Path("output_lofi.mp4")

        st = self.media_items.get(self.active_media_key or "")
        segs = st.active_export_segments() if st else None
        if segs:
            fg = engine.build_segmented_filter_graph(segs, info, self.params)
        else:
            fg = engine.build_filter_graph(self.params, info.width, info.height, is_video=info.is_video, for_export=True)
        self.filter_preview_line.setText(fg.filter_spec if fg.filter_spec else "(无启用的视频滤镜 · 原画直通)")

        cmd = engine.build_ffmpeg_export_command(in_path, out_path, self.params, info, segments=segs)
        self.txt_ffmpeg_cmd.setPlainText(engine.format_shell_command(cmd))

    # ------------------------------------------------------------------
    # JSON Presets & CLI Copy
    # ------------------------------------------------------------------
    def _export_preset_json(self) -> None:
        os.makedirs(str(PRESETS_DIR), exist_ok=True)
        path = pick_save_file(
            self, "导出 JSON 预设", str(PRESETS_DIR / "my_lofi_preset.json"), "JSON 预设 (*.json)"
        )
        if not path:
            return
        try:
            out_path = Path(path)
            if not out_path.suffix:
                out_path = out_path.with_suffix(".json")
            os.makedirs(str(out_path.parent), exist_ok=True)
            save_preset_json(out_path, self.params, name=out_path.stem)
            self.status_bar.showMessage(f"预设已导出至: {out_path}")
        except Exception as exc:
            self.status_bar.showMessage(f"导出 JSON 预设失败: {exc}")
            QtWidgets.QMessageBox.critical(self, "导出失败", str(exc))

    def _import_preset_json(self) -> None:
        os.makedirs(str(PRESETS_DIR), exist_ok=True)
        path = pick_open_file(
            self, "导入 JSON 预设", str(PRESETS_DIR), "JSON 预设 (*.json)"
        )
        if path:
            self._load_preset_from_path(Path(path))

    def _load_preset_from_path(self, path: Path) -> None:
        try:
            self._commit_pending_history()
            before = self._capture_current_snapshot()
            name, loaded = load_preset_json(path)
            self.params = loaded
            self.active_preset_key = None
            self._sync_ui_from_params(loaded)
            self._highlight_preset_button(None)
            if self.active_media_key in self.media_items:
                st = self.media_items[self.active_media_key]
                st.params = loaded.copy()
                st.preset_key = None
                st.exported = False
                self._refresh_single_item_badge(st.key)
            self._push_undo_snapshot(before)
            self._refresh_ffmpeg_cli_display()
            if self.media_info:
                self._trigger_preview_render()
            self.status_bar.showMessage(f"已为当前素材导入 JSON 预设: {name}")
        except Exception as exc:
            QtWidgets.QMessageBox.critical(self, "导入预设失败", str(exc))

    def _copy_ffmpeg_command(self) -> None:
        self._refresh_ffmpeg_cli_display()
        cmd_text = self.txt_ffmpeg_cmd.toPlainText()
        QtWidgets.QApplication.clipboard().setText(cmd_text)
        self.status_bar.showMessage("完整 FFmpeg 命令行已复制到剪贴板！")

    # ------------------------------------------------------------------
    # Export & 3-Second Preview Clip
    # ------------------------------------------------------------------
    def _pick_directory(self, line_edit: QtWidgets.QLineEdit) -> None:
        base_dir = line_edit.text().strip() or str(EXPORTS_DIR)
        os.makedirs(base_dir, exist_ok=True)
        d = pick_existing_directory(self, "选择导出目录", base_dir)
        if d:
            os.makedirs(d, exist_ok=True)
            line_edit.setText(d)
            self._refresh_ffmpeg_cli_display()
            self.status_bar.showMessage(f"已更新导出目录: {d}")

    def _render_3s_preview_clip(self) -> None:
        if not self.media_info or not self.media_info.is_video:
            return
        if self._export_worker and self._export_worker.isRunning():
            QtWidgets.QMessageBox.information(self, "正在导出", "请等待当前渲染任务完成或先取消。")
            return

        clip_out = self._temp_dir / f"preview_3s_{int(time.time())}.mp4"
        clip_dur = min(3.0, max(0.5, self.media_info.duration - self.current_timestamp))
        st = self.media_items.get(self.active_media_key or "")
        cmd = engine.build_ffmpeg_export_command(
            self.media_info.path,
            clip_out,
            self.params,
            self.media_info,
            start_time=self.current_timestamp,
            duration=clip_dur,
            fast_preview=True,
            segments=st.active_export_segments() if st else None,
        )

        self.btn_preview_3s.setEnabled(False)
        self.btn_preview_3s.setText("正在生成 3 秒试看...")
        self.status_bar.showMessage("正在渲染 3 秒动态预览片段...")

        worker = ExportTaskWorker([(cmd, clip_dur, clip_out, "3 秒试看片段", None)])
        worker.progressChanged.connect(lambda pct, txt: self.status_bar.showMessage(f"{txt} ({pct}%)"))
        worker.finishedTask.connect(self._on_3s_clip_finished)
        self._export_worker = worker
        worker.start()

    def _on_3s_clip_finished(self, ok: bool, msg: str, out_path: str) -> None:
        self.btn_preview_3s.setEnabled(True)
        self.btn_preview_3s.setText("生成 3 秒片段试看")
        if not ok or not out_path:
            QtWidgets.QMessageBox.warning(self, "3 秒试看生成失败", msg)
            return
        self.status_bar.showMessage("3 秒动态试看片段已就绪")
        dlg = ClipPreviewDialog(Path(out_path), self)
        dlg.exec()

    def _export_current_media(self) -> None:
        if not self.media_info or not self.active_media_key or self.active_media_key not in self.media_items:
            QtWidgets.QMessageBox.information(self, "提示", "请先导入并选择一个视频或图片素材。")
            return
        if self._export_worker and self._export_worker.isRunning():
            QtWidgets.QMessageBox.information(self, "正在导出", "已有导出任务在运行中。")
            return

        self._save_active_state()
        st = self.media_items[self.active_media_key]
        out_dir = Path(self.edit_export_dir.text().strip() or EXPORTS_DIR)
        os.makedirs(str(out_dir), exist_ok=True)
        suffix = ".mp4" if st.info.is_video else (
            st.info.path.suffix.lower() if st.info.path.suffix.lower() in (".png", ".jpg", ".jpeg") else ".png"
        )
        default_out = out_dir / f"{st.info.path.stem}_lofi{suffix}"
        flt = "MP4 视频 (*.mp4)" if st.info.is_video else "PNG 图片 (*.png);;JPEG 图片 (*.jpg)"
        out_str = pick_save_file(self, f"导出当前素材 — {st.info.path.name}", str(default_out), flt)
        if not out_str:
            self.status_bar.showMessage("已取消导出")
            return

        out_path = Path(out_str)
        if not out_path.suffix:
            out_path = out_path.with_suffix(suffix)
        os.makedirs(str(out_path.parent), exist_ok=True)
        self.status_bar.showMessage(f"正在按专属参数导出当前素材至: {out_path} ...")
        cmd = engine.build_ffmpeg_export_command(
            st.info.path, out_path, st.params, st.info, segments=st.active_export_segments()
        )
        self._start_export_jobs([(cmd, st.info.duration, out_path, out_path.name, st.key)], is_batch=False)

    def _start_export_jobs(
        self, jobs: list[tuple[list[str], float, Path, str, str | None]], is_batch: bool
    ) -> None:
        self.btn_export_main.setEnabled(False)
        self.btn_top_export_current.setEnabled(False)
        self.btn_batch_export.setEnabled(False)
        self.btn_strip_batch_export.setEnabled(False)
        self.btn_cancel_export.setEnabled(True)
        self.btn_batch_cancel.setEnabled(True)

        worker = ExportTaskWorker(jobs)
        if is_batch:
            worker.progressChanged.connect(
                lambda p, t: (
                    self.batch_progress.setValue(p),
                    self.batch_status_lbl.setText(t),
                    self.status_bar.showMessage(t),
                )
            )
        else:
            worker.progressChanged.connect(
                lambda p, t: (
                    self.export_progress.setValue(p),
                    self.export_status_lbl.setText(t),
                    self.status_bar.showMessage(t),
                )
            )
        worker.itemFinished.connect(self._on_single_item_exported)
        worker.finishedTask.connect(lambda ok, m, o: self._on_export_finished(ok, m, o, is_batch))
        self._export_worker = worker
        worker.start()

    def _on_single_item_exported(self, media_key: str, ok: bool) -> None:
        if ok and media_key in self.media_items:
            self.media_items[media_key].exported = True
            self._refresh_single_item_badge(media_key)

    def _cancel_export(self) -> None:
        if self._export_worker and self._export_worker.isRunning():
            self._export_worker.request_cancel()
            self.status_bar.showMessage("正在取消导出任务...")

    def _on_export_finished(self, ok: bool, msg: str, _out: str, is_batch: bool) -> None:
        self.btn_export_main.setEnabled(True)
        self.btn_top_export_current.setEnabled(True)
        self.btn_batch_export.setEnabled(True)
        self.btn_strip_batch_export.setEnabled(True)
        self.btn_cancel_export.setEnabled(False)
        self.btn_batch_cancel.setEnabled(False)

        if is_batch:
            self.batch_status_lbl.setText(msg.splitlines()[0])
        else:
            self.export_status_lbl.setText(msg)
        self.status_bar.showMessage(msg.splitlines()[0])

        if ok:
            QtWidgets.QMessageBox.information(self, "导出完成", msg)
        else:
            QtWidgets.QMessageBox.warning(self, "导出提示", msg)

    # ------------------------------------------------------------------
    # ADB Pull & Batch Queue
    # ------------------------------------------------------------------
    def _set_adb_status(self, text: str, level: str = "info") -> None:
        color_map = {
            "info": "#8B95A5",
            "ok": "#4CC9B0",
            "warn": "#F5A962",
            "error": "#F07178",
        }
        color = color_map.get(level, "#8B95A5")
        self.lbl_adb_status.setStyleSheet(f"color: {color}; font-size: 12px;")
        self.lbl_adb_status.setText(text)
        self.status_bar.showMessage(text)

    def _check_adb_devices(self) -> None:
        if self._adb_check_worker and self._adb_check_worker.isRunning():
            return
        self.btn_check_adb.setEnabled(False)
        self._set_adb_status("正在检测 ADB 设备...", "info")
        worker = AdbCheckWorker()
        worker.finishedCheck.connect(self._on_adb_check_finished)
        self._adb_check_worker = worker
        worker.start()

    def _on_adb_check_finished(self, ok: bool, message: str) -> None:
        self.btn_check_adb.setEnabled(True)
        self._set_adb_status(message, "ok" if ok else "warn")

    def _start_adb_pull(self) -> None:
        if self._adb_worker and self._adb_worker.isRunning():
            return
        remote_dir = self.edit_adb_remote.text().strip() or adb_tools.DEFAULT_CAMERA_DIR
        count = int(self.spin_adb_count.value())

        self.btn_adb_pull.setEnabled(False)
        self.btn_check_adb.setEnabled(False)
        self._set_adb_status("正在连接设备准备拉取...", "info")
        worker = AdbPullWorker(remote_dir, count, IMPORTS_DIR)
        worker.statusUpdate.connect(lambda s: self._set_adb_status(s, "info"))
        worker.finishedPull.connect(self._on_adb_pull_finished)
        self._adb_worker = worker
        worker.start()

    def _on_adb_pull_finished(self, ok: bool, pulled_paths: list, errors: list, summary: str) -> None:
        self.btn_adb_pull.setEnabled(True)
        self.btn_check_adb.setEnabled(True)

        if pulled_paths:
            self.import_media_files(pulled_paths, select_first=(self.active_media_key is None))

        if ok:
            self._set_adb_status(f"✓ {summary}", "ok")
            QtWidgets.QMessageBox.information(
                self,
                "ADB 拉取成功",
                f"{summary}\n\n已同步加入顶部素材列表与批量队列，点击即可逐条独立调色。",
            )
        elif pulled_paths and errors:
            self._set_adb_status(f"⚠ {summary}（部分失败 {len(errors)} 项）", "warn")
            QtWidgets.QMessageBox.warning(self, "ADB 拉取部分失败", summary + "\n\n" + "\n".join(errors[:5]))
        else:
            self._set_adb_status(f"✗ {summary}", "error")
            detail = ("\n\n" + "\n".join(errors[:5])) if errors and errors[0] != summary else ""
            QtWidgets.QMessageBox.warning(self, "ADB 拉取失败", summary + detail)

    def _add_batch_files(self) -> None:
        files = pick_open_files(
            self,
            "添加批量处理素材（支持多选）",
            str(IMPORTS_DIR),
            "媒体文件 (*.mp4 *.mkv *.mov *.webm *.jpg *.jpeg *.png *.webp);;所有文件 (*)",
        )
        if files:
            self.import_media_files(files, select_first=(self.active_media_key is None))

    def _preview_selected_batch_item(self) -> None:
        item = self.batch_list.currentItem()
        if item is None and self.batch_list.count() > 0:
            item = self.batch_list.item(0)
        if item is not None:
            self._preview_batch_item(item)

    def _toggle_batch_select_all(self) -> None:
        if not self.media_items:
            return
        any_unchecked = any(not st.checked for st in self.media_items.values())
        for st in self.media_items.values():
            st.checked = any_unchecked
        self._sync_media_lists()

    def _preview_batch_item(self, item: QtWidgets.QListWidgetItem) -> None:
        key = item.data(QtCore.Qt.ItemDataRole.UserRole)
        if key:
            self.select_media_by_key(key)

    def _run_batch_export(self) -> None:
        if self._export_worker and self._export_worker.isRunning():
            QtWidgets.QMessageBox.information(self, "正在导出", "已有导出任务正在执行。")
            return

        self._save_active_state()
        selected_states = [st for st in self.media_items.values() if st.checked]
        if not selected_states:
            QtWidgets.QMessageBox.information(self, "提示", "请先在素材列表中勾选至少一个素材。")
            return

        out_dir = Path(self.edit_export_dir.text().strip() or EXPORTS_DIR)
        os.makedirs(str(out_dir), exist_ok=True)

        jobs: list[tuple[list[str], float, Path, str, str | None]] = []
        used_names: set[str] = set()
        for st in selected_states:
            p = st.info.path
            ext = ".mp4" if st.info.is_video else (
                p.suffix.lower() if p.suffix.lower() in (".png", ".jpg", ".jpeg") else ".png"
            )
            cand_name = f"{p.stem}_lofi{ext}"
            counter = 2
            while cand_name.lower() in used_names:
                cand_name = f"{p.stem}_lofi_{counter}{ext}"
                counter += 1
            used_names.add(cand_name.lower())

            out_path = out_dir / cand_name
            # Build FFmpeg command using THIS item's own independent FilterParams
            cmd = engine.build_ffmpeg_export_command(
                p, out_path, st.params, st.info, segments=st.active_export_segments()
            )
            jobs.append((cmd, st.info.duration, out_path, f"{p.name} [{st.preset_label}]", st.key))

        if jobs:
            self.batch_progress.setValue(0)
            self.right_tabs.setCurrentIndex(2)
            self._start_export_jobs(jobs, is_batch=True)

    # ------------------------------------------------------------------
    # FFmpeg Runtime Management & Self-Check UI
    # ------------------------------------------------------------------
    def _update_ffmpeg_runtime_ui(self, info: ffmpeg_manager.FFmpegRuntimeInfo) -> None:
        self.ffmpeg_info = info
        if info.is_ready:
            color = "#6CE5CC" if info.source_kind in ("bundled", "fetched", "env") else "#F5C37C"
            self.lbl_ffmpeg_source.setStyleSheet(f"font-weight: 600; color: {color};")
            self.lbl_ffmpeg_source.setText(f"来源: {info.source_label}  ·  版本: {info.version}")
            self.lbl_ffmpeg_path.setText(f"ffmpeg: {info.ffmpeg_path}")
            self.lbl_ffmpeg_path.setToolTip(
                f"ffmpeg:  {info.ffmpeg_path}\nffprobe: {info.ffprobe_path or '未找到'}"
            )
        else:
            self.lbl_ffmpeg_source.setStyleSheet("font-weight: 600; color: #F07178;")
            self.lbl_ffmpeg_source.setText("来源: 未找到可用 FFmpeg")
            self.lbl_ffmpeg_path.setText("请检查网络连接后点击「拉取到 bin/」，或安装系统 ffmpeg。")

        cap_tokens = []
        for cap in ffmpeg_manager.ALL_REQUIRED_CAPABILITIES:
            ok = info.capabilities.get(cap, False)
            cap_tokens.append(f"{'✓' if ok else '✗'} {cap}")
        self.lbl_ffmpeg_caps.setText("  ".join(cap_tokens))
        if info.all_capabilities_ok:
            self.lbl_ffmpeg_caps.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #8CD6C7;")
        else:
            self.lbl_ffmpeg_caps.setStyleSheet("font-family: 'JetBrains Mono', monospace; font-size: 11px; color: #F5A962;")

        if info.notice:
            self.lbl_ffmpeg_notice.setText(info.notice)
            self.lbl_ffmpeg_notice.setVisible(True)
        else:
            self.lbl_ffmpeg_notice.setVisible(False)

    def _start_ffmpeg_init(self, *, allow_fetch: bool, force_fetch: bool) -> None:
        if self._ffmpeg_init_worker and self._ffmpeg_init_worker.isRunning():
            return
        self.btn_ffmpeg_recheck.setEnabled(False)
        self.btn_ffmpeg_fetch.setEnabled(False)
        worker = FFmpegInitWorker(allow_fetch=allow_fetch, force_fetch=force_fetch)
        worker.statusUpdate.connect(self._on_ffmpeg_init_status)
        worker.finishedInit.connect(self._on_ffmpeg_init_finished)
        self._ffmpeg_init_worker = worker
        worker.start()

    def _on_ffmpeg_init_status(self, msg: str) -> None:
        self.lbl_ffmpeg_notice.setText(msg)
        self.lbl_ffmpeg_notice.setVisible(True)
        self.status_bar.showMessage(f"FFmpeg 初始化: {msg}")

    def _on_ffmpeg_init_finished(self, info: ffmpeg_manager.FFmpegRuntimeInfo) -> None:
        self.btn_ffmpeg_recheck.setEnabled(True)
        self.btn_ffmpeg_fetch.setEnabled(True)
        self._update_ffmpeg_runtime_ui(info)
        self._refresh_ffmpeg_cli_display()
        suffix = f" · {info.notice}" if info.notice else ""
        self.status_bar.showMessage(f"FFmpeg 状态: {info.summary_badge()}{suffix}")

    def _recheck_ffmpeg_runtime(self) -> None:
        self._start_ffmpeg_init(allow_fetch=False, force_fetch=False)

    def _manual_fetch_ffmpeg(self) -> None:
        self._on_ffmpeg_init_status("开始拉取静态 FFmpeg 到 bin/ ...")
        self._start_ffmpeg_init(allow_fetch=True, force_fetch=True)

    # ------------------------------------------------------------------
    # Cleanup
    # ------------------------------------------------------------------
    def closeEvent(self, event: QtGui.QCloseEvent) -> None:
        if self._render_worker and self._render_worker.isRunning():
            self._render_worker.cancel()
            self._render_worker.wait(1000)
        for rw in list(self._retired_render_workers):
            if rw.isRunning():
                rw.cancel()
                rw.wait(1000)
        self._retired_render_workers.clear()
        if self._export_worker and self._export_worker.isRunning():
            self._export_worker.request_cancel()
            self._export_worker.wait(1500)
        if self._adb_check_worker and self._adb_check_worker.isRunning():
            self._adb_check_worker.wait(1000)
        if self._adb_worker and self._adb_worker.isRunning():
            self._adb_worker.wait(1000)
        if self._ffmpeg_init_worker and self._ffmpeg_init_worker.isRunning():
            self._ffmpeg_init_worker.wait(1000)
        try:
            for f in self._temp_dir.glob("*"):
                f.unlink(missing_ok=True)
            self._temp_dir.rmdir()
        except OSError:
            pass
        super().closeEvent(event)


def main() -> int:
    # Ensure desktop platform theme stays detached even if main() is imported & called directly
    os.environ["QT_QPA_PLATFORMTHEME"] = ""
    if os.environ.get("WAYLAND_DISPLAY") and not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = "wayland;xcb"

    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("Chroma9")
    app.setApplicationDisplayName("Chroma9")
    app.setOrganizationName("Chroma9")
    app.setDesktopFileName(DESKTOP_APP_ID)
    app_icon = load_app_icon()
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)
    app.setStyle("Fusion")
    app.setPalette(build_dark_palette())

    initial_files = sys.argv[1:] if len(sys.argv) > 1 else None
    win = LoFiStudioWindow(initial_media=initial_files)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
