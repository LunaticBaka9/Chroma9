"""FFmpeg filter chain builder, media probing, real-time frame preview, and export engine."""

from __future__ import annotations

import functools
import json
import math
import shlex
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import ffmpeg_manager
from presets import FilterParams, TimelineSegment

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"}
VIDEO_EXTENSIONS = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".ts", ".flv"}
SUPPORTED_EXTENSIONS = IMAGE_EXTENSIONS | VIDEO_EXTENSIONS

PREFERRED_MONO_FONTS = [
    "/usr/share/fonts/TTF/JetBrainsMonoNerdFontMono-Bold.ttf",
    "/usr/share/fonts/TTF/JetBrainsMonoNLNerdFont-Bold.ttf",
    "/usr/share/fonts/TTF/JetBrainsMono-Bold.ttf",
    "/usr/share/fonts/TTF/JetBrainsMono-Regular.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
    "/usr/share/fonts/liberation/LiberationMono-Bold.ttf",
    "/usr/share/fonts/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/noto/NotoSansMono-Bold.ttf",
    "/usr/share/fonts/noto/NotoSansMono-Regular.ttf",
    "/usr/share/fonts/noto/NotoSansMono-Light.ttf",
    "/usr/local/share/fonts/c/CascadiaMono.ttf",
    "/usr/share/fonts/TTF/FiraCode-Bold.ttf",
    "/usr/share/fonts/TTF/FiraCode-Regular.ttf",
    "/usr/share/fonts/TTF/MesloLGSDZNerdFontMono-Bold.ttf",
]

PREFERRED_CJK_FONTS = [
    "/usr/share/fonts/adobe-source-han-sans/SourceHanSansCN-Bold.otf",
    "/usr/share/fonts/adobe-source-han-sans/SourceHanSansCN-Normal.otf",
    "/usr/local/share/fonts/n/NotoSansSC_VF.ttf",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Light.ttc",
    "/usr/share/fonts/adobe-source-han-sans/SourceHanSansTW-Bold.otf",
    "/usr/share/fonts/FounderType/FounderType-KaiTi-SC.ttf",
]


@dataclass
class MediaInfo:
    path: Path
    media_type: str  # "image" | "video"
    width: int
    height: int
    fps: float
    duration: float
    has_audio: bool
    codec: str

    @property
    def is_video(self) -> bool:
        return self.media_type == "video"


def is_supported_media(path: str | Path) -> bool:
    return Path(path).suffix.lower() in SUPPORTED_EXTENSIONS


@functools.lru_cache(maxsize=1)
def find_monospace_font() -> str | None:
    """
    Auto-detect a scalable TrueType/OpenType monospace font suitable for FFmpeg drawtext.
    Avoids bitmap/1bpp .ttc fonts (like simsun.ttc) that cause libfreetype drawtext errors.
    """
    for cand in PREFERRED_MONO_FONTS:
        if Path(cand).is_file():
            return cand

    if shutil.which("fc-list"):
        try:
            res = subprocess.run(
                ["fc-list", ":scalable=true:spacing=100", "file"],
                capture_output=True,
                text=True,
                check=False,
                timeout=4,
            )
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    fpath = line.split(":", 1)[0].strip()
                    low = fpath.lower()
                    if (
                        fpath
                        and low.endswith((".ttf", ".otf"))
                        and "simsun" not in low
                        and "mingliu" not in low
                        and Path(fpath).is_file()
                    ):
                        return fpath
        except Exception:
            pass
    return None


@functools.lru_cache(maxsize=1)
def find_cjk_font() -> str | None:
    """Auto-detect a scalable CJK font (Source Han Sans / Noto CJK / etc.) for Chinese drawtext."""
    for cand in PREFERRED_CJK_FONTS:
        if Path(cand).is_file():
            return cand

    if shutil.which("fc-list"):
        try:
            res = subprocess.run(
                ["fc-list", ":lang=zh:scalable=true", "file"],
                capture_output=True,
                text=True,
                check=False,
                timeout=4,
            )
            if res.returncode == 0:
                for line in res.stdout.splitlines():
                    fpath = line.split(":", 1)[0].strip()
                    low = fpath.lower()
                    if (
                        fpath
                        and low.endswith((".ttf", ".otf", ".ttc"))
                        and "simsun" not in low
                        and "mingliu" not in low
                        and Path(fpath).is_file()
                    ):
                        return fpath
        except Exception:
            pass
    return find_monospace_font()


def pick_font_for_text(text: str, *, prefer_mono: bool = True) -> str | None:
    """Select CJK font when text contains non-ASCII/Chinese characters, otherwise monospace font."""
    has_non_ascii = any(ord(ch) > 127 for ch in text)
    if has_non_ascii:
        return find_cjk_font() or find_monospace_font()
    if prefer_mono:
        return find_monospace_font() or find_cjk_font()
    return find_cjk_font() or find_monospace_font()


def _sanitize_color(raw_color: str, fallback: str = "#FFFFFF") -> str:
    """Return a clean FFmpeg color literal (#RRGGBB or simple alpha name)."""
    c = str(raw_color or "").strip()
    if c.startswith("#") and len(c) in (7, 9) and all(ch in "0123456789abcdefABCDEF" for ch in c[1:]):
        return c
    if c.isalpha() and len(c) <= 20:
        return c
    return fallback


def ffmpeg_has_drawtext() -> bool:
    """Check whether the active ffmpeg binary includes the drawtext filter."""
    return bool(ffmpeg_manager.get_runtime_info().capabilities.get("drawtext", False))


def probe_media(file_path: str | Path) -> MediaInfo:
    """Inspect an image or video file via ffprobe."""
    p = Path(file_path)
    if not p.exists():
        raise FileNotFoundError(f"文件不存在: {p}")

    ext = p.suffix.lower()
    cmd = [
        ffmpeg_manager.get_ffprobe_bin(),
        "-v", "error",
        "-print_format", "json",
        "-show_format",
        "-show_streams",
        str(p),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"ffprobe 无法读取文件: {res.stderr.strip()}")

    data = json.loads(res.stdout)
    streams = data.get("streams", [])
    fmt = data.get("format", {})

    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v_stream:
        raise RuntimeError("未在文件中检测到有效图像或视频流。")

    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    width = int(v_stream.get("width", 0) or 0)
    height = int(v_stream.get("height", 0) or 0)
    codec = str(v_stream.get("codec_name", "unknown"))

    # Handle EXIF / video rotation metadata (90 / 270 swaps displayed width/height)
    rotation = 0
    for side in v_stream.get("side_data_list", []) or []:
        if "rotation" in side:
            try:
                rotation = abs(int(side["rotation"]))
            except (TypeError, ValueError):
                pass
    tags = v_stream.get("tags", {}) or {}
    if "rotate" in tags:
        try:
            rotation = abs(int(tags["rotate"]))
        except (TypeError, ValueError):
            pass
    if rotation in (90, 270):
        width, height = height, width

    # Parse FPS
    fps = 0.0
    r_fps = v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "0/1"
    if "/" in str(r_fps):
        num, den = str(r_fps).split("/", 1)
        try:
            fnum, fden = float(num), float(den)
            if fden > 0:
                fps = fnum / fden
        except ValueError:
            fps = 0.0

    # Parse duration
    duration = 0.0
    for cand in (v_stream.get("duration"), fmt.get("duration")):
        if cand is not None:
            try:
                val = float(cand)
                if val > 0:
                    duration = val
                    break
            except (TypeError, ValueError):
                pass

    is_image = ext in IMAGE_EXTENSIONS or (
        ext not in VIDEO_EXTENSIONS and (duration <= 0.0 or codec in ("mjpeg", "png", "webp", "bmp"))
    )
    media_type = "image" if is_image else "video"
    if media_type == "image":
        duration = 0.0
        has_audio = False

    return MediaInfo(
        path=p,
        media_type=media_type,
        width=max(2, width),
        height=max(2, height),
        fps=fps,
        duration=duration,
        has_audio=has_audio,
        codec=codec,
    )


def _even(n: int) -> int:
    return max(2, (int(round(n)) // 2) * 2)


def _clamp01(v: float) -> float:
    return max(0.0, min(1.0, v))


def _sanitize_tmix_weights(raw_weights: str, frames: int) -> str:
    """Parse and normalize tmix weights so FFmpeg always receives `frames` valid positive numbers."""
    parsed: list[float] = []
    for tok in str(raw_weights).replace(",", " ").split():
        try:
            v = float(tok)
            if math.isfinite(v) and v > 0.0:
                parsed.append(v)
        except ValueError:
            continue
    if not parsed:
        parsed = [1.0] * frames
    while len(parsed) < frames:
        parsed.append(parsed[-1])
    parsed = parsed[:frames]
    return " ".join(f"{v:g}" for v in parsed)


def _escape_drawtext_text(text: str) -> str:
    """
    Escape text safely for FFmpeg drawtext with expansion=none.
    Replaces ASCII single quotes with typographic apostrophe (U+2019) so single-quoted
    filtergraph text parameters never break syntax while rendering authentic film date marks.
    """
    s = text.replace("'", "’")
    s = s.replace("\\", "\\\\")
    s = s.replace(":", "\\:")
    s = s.replace("%", "\\%")
    s = s.replace(",", "\\,")
    s = s.replace(";", "\\;")
    return s


def _build_curves_filter(p: FilterParams) -> str | None:
    """Build a strictly monotonic, always-valid FFmpeg curves filter string."""
    clauses: list[str] = []

    # Master curve: black lift + highlight roll-off
    if p.black_lift > 1e-4 or p.highlight_rolloff > 1e-4:
        y0 = _clamp01(p.black_lift)
        y25 = _clamp01(max(y0 + 0.04, 0.25 + p.black_lift * 0.45))
        y50 = _clamp01(max(y25 + 0.04, min(0.72, 0.50 + p.black_lift * 0.12 - p.highlight_rolloff * 0.05)))
        y75 = _clamp01(max(y50 + 0.04, 0.75 - p.highlight_rolloff * 0.18))
        y1 = _clamp01(max(y75 + 0.03, 1.0 - p.highlight_rolloff * 0.45))
        clauses.append(
            f"m='0/{y0:.3f} 0.25/{y25:.3f} 0.5/{y50:.3f} 0.75/{y75:.3f} 1/{y1:.3f}'"
        )

    # Color temperature / split toning via Red & Blue shadow/highlight curves
    if abs(p.shadow_temp) > 1e-4 or abs(p.highlight_temp) > 1e-4:
        sr = p.shadow_temp * 0.11
        hr = p.highlight_temp * 0.11
        sb = -sr
        hb = -hr

        r0 = _clamp01(max(0.0, sr * 0.22))
        r25 = _clamp01(max(r0 + 0.04, min(0.45, 0.25 + sr)))
        r75 = _clamp01(max(r25 + 0.10, min(0.95, 0.75 + hr)))
        r1 = _clamp01(max(r75 + 0.03, min(1.0, 1.0 + hr * 0.22)))

        b0 = _clamp01(max(0.0, sb * 0.22))
        b25 = _clamp01(max(b0 + 0.04, min(0.45, 0.25 + sb)))
        b75 = _clamp01(max(b25 + 0.10, min(0.95, 0.75 + hb)))
        b1 = _clamp01(max(b75 + 0.03, min(1.0, 1.0 + hb * 0.22)))

        clauses.append(f"r='0/{r0:.3f} 0.25/{r25:.3f} 0.75/{r75:.3f} 1/{r1:.3f}'")
        clauses.append(f"b='0/{b0:.3f} 0.25/{b25:.3f} 0.75/{b75:.3f} 1/{b1:.3f}'")

    if not clauses:
        return None
    return "curves=" + ":".join(clauses)


@dataclass
class FilterGraphResult:
    use_complex: bool
    filter_spec: str
    active_nodes: list[str]
    output_pad: str | None = None  # e.g. "[vout]" when use_complex is True


def build_filter_graph(
    params: FilterParams,
    src_w: int,
    src_h: int,
    *,
    is_video: bool = True,
    render_w: int | None = None,
    render_h: int | None = None,
    for_export: bool = False,
    input_pad: str = "[0:v]",
    output_pad: str = "[vout]",
    pad_prefix: str = "",
    force_output_fps: int | None = None,
    seed_offset: int = 0,
) -> FilterGraphResult:
    """
    Build a guaranteed-valid FFmpeg filter chain from FilterParams.
    Strictly skips ALL disabled nodes to keep live preview fast and CLI clean.

    Canonical pipeline order:
      1. Step-print FPS + tmix motion trails (video export / 3s clip)
      2. Tone & color curves (eq -> curves -> hue -> selectivecolor)
      3. Downscale bounce + VLC low-bitrate playback softness + Bloom halation
      4. Optics & retro FX (chromatic aberration -> grain -> CRT scanlines -> light leak -> vignette)
      5. Bottom-right quartz date stamp (drawtext)
      6. Output container FPS & yuv420p even-dimension safety (video export)
    """
    p = params.clamped()
    target_w = _even(render_w if render_w else src_w)
    target_h = _even(render_h if render_h else src_h)
    scale_ratio = (target_w / src_w) if src_w > 0 else 1.0

    pre_nodes: list[str] = []
    post_nodes: list[str] = []
    active_names: list[str] = []
    already_scaled_even = False

    # 1. Step-print FPS + tmix trails (temporal filter: video export & 3s clip)
    if p.step_print_enabled and is_video:
        if for_export:
            w_str = _sanitize_tmix_weights(p.tmix_weights, p.tmix_frames)
            pre_nodes.append(f"fps={p.step_fps},tmix=frames={p.tmix_frames}:weights='{w_str}'")
        active_names.append(f"StepPrint({p.step_fps}fps·tmix{p.tmix_frames})")

    # 2. Tone & Exposure: eq
    eq_parts: list[str] = []
    if abs(p.brightness) > 1e-4:
        eq_parts.append(f"brightness={p.brightness:.3f}")
    if abs(p.contrast - 1.0) > 1e-4:
        eq_parts.append(f"contrast={p.contrast:.3f}")
    if abs(p.gamma - 1.0) > 1e-4:
        eq_parts.append(f"gamma={p.gamma:.3f}")
    if abs(p.saturation - 1.0) > 1e-4:
        eq_parts.append(f"saturation={p.saturation:.3f}")
    if eq_parts:
        pre_nodes.append("eq=" + ":".join(eq_parts))
        active_names.append("EQ")

    # 2b. Curves: Black Lift, Highlight Roll-off, Split Toning (B/R)
    curves_node = _build_curves_filter(p)
    if curves_node:
        pre_nodes.append(curves_node)
        active_names.append("Curves")

    # 2c. Hue & Green-to-Cyan shift
    if abs(p.hue_shift) >= 0.05:
        pre_nodes.append(f"hue=h={p.hue_shift:.2f}")
        active_names.append("Hue")

    if abs(p.green_cyan) >= 0.005:
        c_val = p.green_cyan * 0.65
        y_val = -p.green_cyan * 0.65
        pre_nodes.append(f"selectivecolor=greens='{c_val:.3f} 0 {y_val:.3f} 0'")
        active_names.append("Green→Cyan")

    # 3a. Low-Res Downscale + Bicubic Upscale (DV soft edges)
    if p.downscale_enabled and p.downscale_width < src_w:
        effective_dw = _even(max(64, round(p.downscale_width * scale_ratio)))
        if effective_dw < target_w:
            pre_nodes.append(
                f"scale={effective_dw}:-2:flags=area,scale={target_w}:{target_h}:flags=bicubic"
            )
            already_scaled_even = True
            active_names.append(f"Downscale({p.downscale_width}px)")

    # 3b. VLC Vintage / Low-Bitrate Software Playback Texture
    if p.vlc_enabled and p.vlc_intensity > 0.005:
        k = p.vlc_intensity
        # At k=0.65 -> ~72% scale factor; bilinear down+up + subtle boxblur + 4:2:0 subsampling + mild gray shift
        scale_f = max(0.45, 1.0 - 0.43 * k)
        vlc_w = _even(max(64, round(target_w * scale_f)))
        max_rad = max(1, min(target_w, target_h) // 8)
        luma_r = min(max_rad, 1 if k < 0.75 else 2)
        chroma_r = min(max_rad, 1)
        vlc_c = max(0.80, 1.0 - 0.06 * k)
        vlc_s = max(0.75, 1.0 - 0.10 * k)
        vlc_b = 0.015 * k
        pre_nodes.append(
            f"scale={vlc_w}:-2:flags=bilinear,"
            f"scale={target_w}:{target_h}:flags=bilinear,"
            f"boxblur=luma_radius={luma_r}:luma_power=1:chroma_radius={chroma_r}:chroma_power=1,"
            f"format=yuv420p,"
            f"eq=contrast={vlc_c:.3f}:saturation={vlc_s:.3f}:brightness={vlc_b:.3f}"
        )
        already_scaled_even = True
        active_names.append(f"VLC({k:.2f})")

    # 4. Post-bloom optical & retro effects
    # 4a. Chromatic Aberration (rgbashift)
    eff_ca_h = int(round(p.ca_h * scale_ratio)) if p.ca_h != 0 else 0
    eff_ca_v = int(round(p.ca_v * scale_ratio)) if p.ca_v != 0 else 0
    if p.ca_h != 0 and eff_ca_h == 0:
        eff_ca_h = 1 if p.ca_h > 0 else -1
    if p.ca_v != 0 and eff_ca_v == 0:
        eff_ca_v = 1 if p.ca_v > 0 else -1

    if eff_ca_h != 0 or eff_ca_v != 0:
        post_nodes.append(
            f"format=rgba,rgbashift=rh={eff_ca_h}:bh={-eff_ca_h}:rv={eff_ca_v}:bv={-eff_ca_v}:edge=smear"
        )
        active_names.append(f"CA({p.ca_h},{p.ca_v})")

    # 4b. Film Grain (noise)
    if p.grain_strength > 0:
        flags = "t+u" if is_video else "u"
        post_nodes.append(f"noise=alls={p.grain_strength}:allf={flags}")
        active_names.append(f"Grain({p.grain_strength})")

    # 4c. Vintage CRT Scanlines (geq on luma plane)
    if p.crt_enabled and p.crt_depth > 0.005:
        spacing = max(2, min(4, int(p.crt_spacing)))
        keep = max(0.35, 1.0 - p.crt_depth)
        post_nodes.append(
            f"format=yuv420p,geq=lum='if(mod(Y,{spacing}),lum(X,Y),lum(X,Y)*{keep:.3f})':cb='cb(X,Y)':cr='cr(X,Y)'"
        )
        active_names.append(f"CRT({spacing}px)")

    # 4d. Film Edge Light Leak (geq warm orange-red gradient on left or right edge)
    if p.light_leak_enabled and p.light_leak_intensity > 0.005:
        intensity = p.light_leak_intensity
        if p.light_leak_side == "right":
            edge_expr = "pow(max(0,1-(W-1-X)/(W*0.34)),2)"
        else:
            edge_expr = "pow(max(0,1-X/(W*0.34)),2)"
        mod_expr = f"{edge_expr}*(0.75+0.25*sin(Y/H*3.1416))"
        post_nodes.append(
            f"format=rgb24,"
            f"geq=r='min(255,r(X,Y)+{235.0 * intensity:.1f}*{mod_expr})'"
            f":g='min(255,g(X,Y)+{105.0 * intensity:.1f}*{mod_expr})'"
            f":b='min(255,b(X,Y)+{22.0 * intensity:.1f}*{mod_expr})'"
        )
        active_names.append(f"Leak({'L' if p.light_leak_side == 'left' else 'R'})")

    # 4e. VHS Bottom Head-Switch Tracking Disturbance & Edge Softening (geq on yuv420p)
    if p.vhs_head_switch_enabled and p.vhs_head_switch_intensity > 0.005:
        k = p.vhs_head_switch_intensity
        band_y = max(0.88, 1.0 - (0.025 + 0.038 * k))
        skew_px = max(2.0, 5.0 + 18.0 * k)
        skew_c = skew_px * 0.5
        flicker = 0.06 + 0.16 * k
        edge_w = 0.010 + 0.010 * k
        post_nodes.append(
            "format=yuv420p,"
            f"geq=lum='if(gt(Y,H*{band_y:.3f}),"
            f"clip(lum(clip(X+{skew_px:.1f}*sin(Y*0.9+N*3.7),0,W-1),Y)*(1+{flicker:.3f}*sin(Y*2.1+N*5.1)),0,255),"
            f"if(lt(X,W*{edge_w:.4f}),lum(X,Y)*(0.52+0.48*X/(W*{edge_w:.4f})),"
            f"if(gt(X,W*{1.0 - edge_w:.4f}),lum(X,Y)*(0.52+0.48*(W-1-X)/(W*{edge_w:.4f})),lum(X,Y))))'"
            f":cb='if(gt(Y,H*{band_y:.3f}),cb(clip(X+{skew_c:.1f}*sin(Y*0.9+N*3.7),0,W-1),Y),cb(X,Y))'"
            f":cr='if(gt(Y,H*{band_y:.3f}),cr(clip(X+{skew_c:.1f}*sin(Y*0.9+N*3.7),0,W-1),Y),cr(X,Y))'"
        )
        active_names.append(f"VHS({k:.2f})")

    # 4f. Vignette
    if p.vignette_angle > 0.005:
        post_nodes.append(f"vignette=angle={p.vignette_angle:.3f}")
        active_names.append("Vignette")

    # 4g. Conform output FPS BEFORE Brightness Flicker / Film Dust / Film Scratches so even Step-Print
    # repeated frames receive smooth per-frame lamp breathing and brand-new jumping dust/scratches
    if for_export and is_video:
        if force_output_fps is not None:
            post_nodes.append(f"fps={int(force_output_fps)}")
            active_names.append(f"{int(force_output_fps)}fps")
        elif p.fps_mode in ("24", "18"):
            post_nodes.append(f"fps={p.fps_mode}")
            active_names.append(f"{p.fps_mode}fps")
        elif p.step_print_enabled:
            post_nodes.append("fps=24")
            active_names.append("24fps")

    # 4h. Vintage Projector Brightness Flicker (restrained multi-harmonic exposure breathing)
    if p.brightness_flicker > 0.005:
        kf = p.brightness_flicker
        if for_export and is_video:
            fl_expr = (
                f"{kf:.3f}*(0.055*sin(2*PI*3.1*t)"
                f"+0.035*sin(2*PI*7.3*t+1.1)"
                f"+0.022*cos(2*PI*13.7*t+2.4))"
            )
            post_nodes.append(f"eq=brightness='{fl_expr}':eval=frame")
        else:
            t_s = (seed_offset / 24.0) if is_video else 0.08
            delta = kf * (
                0.055 * math.sin(2.0 * math.pi * 3.1 * t_s)
                + 0.035 * math.sin(2.0 * math.pi * 7.3 * t_s + 1.1)
                + 0.022 * math.cos(2.0 * math.pi * 13.7 * t_s + 2.4)
            )
            post_nodes.append(f"eq=brightness={delta:.4f}")
        active_names.append(f"Flicker({kf:.2f})")

    # 5. Text & Retro Overlay Layers + final container format (ALWAYS AFTER Film Dust)
    tail_nodes: list[str] = []
    has_dt = ffmpeg_has_drawtext()

    # 5a. Retro Parameter Gauge / Hint Overlay (optional standalone status bar)
    if p.osd_gauge_enabled and p.osd_gauge_text.strip() and has_dt:
        g_txt = p.osd_gauge_text.strip()
        gf = pick_font_for_text(g_txt, prefer_mono=True)
        if gf:
            esc_f = gf.replace("\\", "\\\\").replace(":", "\\:")
            esc_t = _escape_drawtext_text(g_txt)
            tail_nodes.append(
                f"drawtext=fontfile='{esc_f}':expansion=none:text='{esc_t}'"
                f":fontcolor=#7CFF8A:fontsize=h*0.036"
                f":box=1:boxcolor=#050A18@0.65:boxborderw=8"
                f":shadowcolor=#001800@0.85:shadowx=2:shadowy=2"
                f":x=w*0.045:y=h-th-h*0.10"
            )
            active_names.append("OSDGauge")

    # 5b. Custom Free Text Layer (resolution-independent margins 4.5%/5% & 1080p-normalized scaling)
    if p.custom_text_enabled and p.custom_text_content.strip() and has_dt:
        c_txt = p.custom_text_content.strip()
        # Use monospace font for ASCII gauge/VCR hints, CJK font when text contains Chinese/non-ASCII
        prefer_mono = not any(ord(ch) > 127 for ch in c_txt)
        cf = pick_font_for_text(c_txt, prefer_mono=prefer_mono)
        if cf:
            esc_f = cf.replace("\\", "\\\\").replace(":", "\\:")
            esc_t = _escape_drawtext_text(c_txt)
            col = _sanitize_color(p.custom_text_color, "#FFFFFF")

            # Normalize font size, offsets, border, and shadow relative to 1080p frame height
            # so preview (e.g. 1280x800) and full-resolution export (e.g. 2560x1600 / 4K) match identically.
            size_frac = p.custom_text_size / 1080.0
            ox_frac = p.custom_text_offset_x / 1920.0
            oy_frac = p.custom_text_offset_y / 1080.0
            h_scale = target_h / 1080.0

            ox_expr = f"+w*({ox_frac:+.5f})" if p.custom_text_offset_x != 0 else ""
            oy_expr = f"+h*({oy_frac:+.5f})" if p.custom_text_offset_y != 0 else ""

            pos_map = {
                "top_left": (f"w*0.045{ox_expr}", f"h*0.050{oy_expr}"),
                "top_right": (f"w-tw-w*0.045{ox_expr}", f"h*0.050{oy_expr}"),
                "bottom_left": (f"w*0.045{ox_expr}", f"h-th-h*0.050{oy_expr}"),
                "bottom_right": (f"w-tw-w*0.045{ox_expr}", f"h-th-h*0.050{oy_expr}"),
                "center": (f"(w-tw)/2{ox_expr}", f"(h-th)/2{oy_expr}"),
            }
            x_expr, y_expr = pos_map.get(p.custom_text_position, pos_map["bottom_left"])

            dt_parts = [
                f"fontfile='{esc_f}'",
                "expansion=none",
                f"text='{esc_t}'",
                f"fontcolor={col}",
                f"fontsize=h*{size_frac:.5f}",
                f"x={x_expr}",
                f"y={y_expr}",
            ]
            if p.custom_text_border > 0:
                eff_bw = max(1, int(round(p.custom_text_border * h_scale)))
                dt_parts.append(f"borderw={eff_bw}:bordercolor=#000000@0.88")
            if p.custom_text_shadow:
                eff_sh = max(1, int(round(2.0 * h_scale)))
                dt_parts.append(f"shadowcolor=#000000@0.75:shadowx={eff_sh}:shadowy={eff_sh}")
            if for_export and is_video:
                if p.custom_text_end > p.custom_text_start:
                    dt_parts.append(f"enable='between(t,{p.custom_text_start:.2f},{p.custom_text_end:.2f})'")
                elif p.custom_text_start > 0.0:
                    dt_parts.append(f"enable='gte(t,{p.custom_text_start:.2f})'")

            tail_nodes.append("drawtext=" + ":".join(dt_parts))
            active_names.append("CustomText")

    # 5c. Bottom-Right Vintage Quartz Date Stamp (drawtext — ALWAYS LAST visual layer)
    if p.date_stamp_enabled and p.date_stamp_text.strip() and has_dt:
        font_path = pick_font_for_text(p.date_stamp_text.strip(), prefer_mono=True)
        if font_path:
            esc_txt = _escape_drawtext_text(p.date_stamp_text.strip())
            esc_font = font_path.replace("\\", "\\\\").replace(":", "\\:")
            tail_nodes.append(
                f"drawtext=fontfile='{esc_font}':expansion=none:text='{esc_txt}'"
                f":fontcolor=#FF7A1A@0.92:fontsize=h*0.042"
                f":shadowcolor=#7A2000@0.75:shadowx=2:shadowy=2"
                f":x=w-tw-w*0.045:y=h-th-h*0.055"
            )
            active_names.append("DateStamp")

    # 6. Even dimension & yuv420p container safety (video export)
    if for_export and is_video:
        if not already_scaled_even:
            tail_nodes.append(f"scale={target_w}:{target_h}")
        tail_nodes.append("setsar=1,format=yuv420p")

    # 3c & 4i. Combine optional Halation/Bloom branch (before post_nodes) and
    # optional Film Dust / Film Scratches branches (AFTER blurs/tmix/VLC/Bloom/vignette/output-FPS/flicker, before text/output)
    use_bloom = p.bloom_opacity > 0.005
    use_dust = p.film_dust > 0.005
    use_scratch = p.film_scratch > 0.005

    if use_bloom or use_dust or use_scratch:
        parts: list[str] = []
        cur_pad = input_pad
        pre_chain = ",".join(pre_nodes)

        if use_bloom:
            active_names.insert(min(len(active_names), len(pre_nodes)), "Bloom")
            t = max(1, min(254, int(p.bloom_threshold)))
            denom = 255 - t
            eff_sigma = max(0.5, p.bloom_sigma * scale_ratio)
            base_p = f"[{pad_prefix}b_base]"
            hi_p = f"[{pad_prefix}b_hi]"
            glow_p = f"[{pad_prefix}b_glow]"
            blended_p = f"[{pad_prefix}b_out]"
            if pre_chain:
                parts.append(f"{cur_pad}{pre_chain},format=gbrp,split=2{base_p}{hi_p}")
            else:
                parts.append(f"{cur_pad}format=gbrp,split=2{base_p}{hi_p}")
            expr = f"if(gt(val,{t}),(val-{t})*255/{denom},0)"
            parts.append(f"{hi_p}lutrgb=r='{expr}':g='{expr}':b='{expr}',gblur=sigma={eff_sigma:.2f}{glow_p}")
            parts.append(f"{base_p}{glow_p}blend=all_mode=screen:all_opacity={p.bloom_opacity:.3f}{blended_p}")
            cur_pad = blended_p
        elif pre_chain:
            pre_out = f"[{pad_prefix}pre_out]"
            parts.append(f"{cur_pad}{pre_chain}{pre_out}")
            cur_pad = pre_out

        # Apply optics/retro FX + vignette + output FPS + flicker BEFORE Film Dust & Scratches
        post_chain = ",".join(post_nodes)
        if post_chain:
            if use_dust or use_scratch:
                fx_out = f"[{pad_prefix}fx_out]"
                parts.append(f"{cur_pad}{post_chain}{fx_out}")
                cur_pad = fx_out
            else:
                tail_nodes = post_nodes + tail_nodes

        def _p(tag: str) -> str:
            return f"[{pad_prefix}{tag}]"

        if use_dust:
            # Resolution-proportional, spatially decorrelated (hflip/vflip) 3-strata Film Dust:
            # - Layer A (240x140): prominent charcoal circular/elliptical specks (~5-10px on HD/FHD)
            # - Layer B (460x260): crisp dark fine micro-specks (~2.5-5px on HD/FHD)
            # - Layer C (440x248): sparse short tilted charcoal lint/hair fibers
            # Calibrated against FFmpeg noise(c0s=100, c0f=t+u) actual range [72, 187].
            k = p.film_dust
            active_names.append(f"FilmDust({k:.2f})")
            th_big = int(round(82.5 + 9.5 * k))
            th_fine = int(round(81.0 + 9.0 * k))
            th_hair = int(round(81.0 + 5.5 * k))
            dust_op = round(0.68 + 0.30 * k, 3)
            n_flags = "t+u" if (is_video and for_export) else "u"
            base_seed = (seed_offset * 131) % 9973
            seeds = [17 + (base_seed + pr) % 997 for pr in (11, 41, 79, 127, 173, 229, 281, 347, 419)]

            parts.append(f"{cur_pad}split=2{_p('d_base')}{_p('d_src')}")
            parts.append(f"{_p('d_src')}split=3{_p('d_sA')}{_p('d_sB')}{_p('d_sH')}")

            # Layer A: Prominent charcoal round/oval dots
            parts.append(
                f"{_p('d_sA')}scale=240:140:flags=fast_bilinear,format=yuv420p,"
                f"lutyuv=y=128:u=128:v=128,split=3{_p('da1')}{_p('da2')}{_p('da3')}"
            )
            parts.append(f"{_p('da1')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[0]},lutyuv=y='if(lt(val,{th_big}),0,255)':u=128:v=128{_p('dam1')}")
            parts.append(f"{_p('da2')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[1]},hflip,lutyuv=y='if(lt(val,{th_big}),0,255)':u=128:v=128{_p('dam2')}")
            parts.append(f"{_p('da3')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[2]},vflip,lutyuv=y='if(lt(val,{th_big}),0,255)':u=128:v=128{_p('dam3')}")
            parts.append(f"{_p('dam1')}{_p('dam2')}blend=all_mode=lighten{_p('da12')}")
            parts.append(
                f"{_p('da12')}{_p('dam3')}blend=all_mode=lighten,gblur=sigma=0.45,"
                f"lutyuv=y='clip((val-212)*255/32,0,255)':u=128:v=128,scale=460:260:flags=bilinear{_p('da_out')}"
            )

            # Layer B: Crisp fine dark micro-specks
            parts.append(
                f"{_p('d_sB')}scale=460:260:flags=fast_bilinear,format=yuv420p,"
                f"lutyuv=y=128:u=128:v=128,split=3{_p('db1')}{_p('db2')}{_p('db3')}"
            )
            parts.append(f"{_p('db1')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[3]},lutyuv=y='if(lt(val,{th_fine}),0,255)':u=128:v=128{_p('dbm1')}")
            parts.append(f"{_p('db2')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[4]},hflip,lutyuv=y='if(lt(val,{th_fine}),0,255)':u=128:v=128{_p('dbm2')}")
            parts.append(f"{_p('db3')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[5]},vflip,lutyuv=y='if(lt(val,{th_fine}),0,255)':u=128:v=128{_p('dbm3')}")
            parts.append(f"{_p('dbm1')}{_p('dbm2')}blend=all_mode=lighten{_p('db12')}")
            parts.append(
                f"{_p('db12')}{_p('dbm3')}blend=all_mode=lighten,gblur=sigma=0.35,"
                f"lutyuv=y='clip((val-206)*255/38,0,255)':u=128:v=128{_p('db_out')}"
            )

            # Layer C: Sparse crisp short tilted charcoal lint/hair fibers
            parts.append(
                f"{_p('d_sH')}scale=440:248:flags=fast_bilinear,format=yuv420p,"
                f"lutyuv=y=128:u=128:v=128,split=3{_p('dh1')}{_p('dh2')}{_p('dh3')}"
            )
            parts.append(f"{_p('dh1')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[6]},lutyuv=y='if(lt(val,{th_hair}),0,255)':u=128:v=128{_p('dhm1')}")
            parts.append(f"{_p('dh2')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[7]},hflip,lutyuv=y='if(lt(val,{th_hair}),0,255)':u=128:v=128{_p('dhm2')}")
            parts.append(f"{_p('dh3')}noise=c0s=100:c0f={n_flags}:c0_seed={seeds[8]},vflip,lutyuv=y='if(lt(val,{th_hair}),0,255)':u=128:v=128{_p('dhm3')}")
            parts.append(f"{_p('dhm1')}{_p('dhm2')}blend=all_mode=lighten{_p('dh12')}")
            parts.append(
                f"{_p('dh12')}{_p('dhm3')}blend=all_mode=lighten,boxblur=lr=5:lp=1:cr=0:cp=0,"
                f"lutyuv=y='clip((val-236)*255/15,0,255)':u=128:v=128,"
                f"rotate=0.28:fillcolor=white,scale=460:260:flags=bilinear{_p('dh_out')}"
            )

            parts.append(f"{_p('da_out')}{_p('db_out')}blend=all_mode=darken{_p('dab')}")
            parts.append(f"{_p('dab')}{_p('dh_out')}blend=all_mode=darken,format=gbrp{_p('d_sm')}")
            parts.append(f"{_p('d_sm')}{_p('d_base')}scale2ref=flags=bilinear{_p('d_full')}{_p('d_bref')}")
            parts.append(f"{_p('d_bref')}format=gbrp{_p('d_brgb')}")
            parts.append(f"{_p('d_brgb')}{_p('d_full')}blend=all_mode=multiply:all_opacity={dust_op:.3f}{_p('d_out')}")
            cur_pad = _p("d_out")

        if use_scratch:
            # Film Scratches:
            # - Layer 1 (640x120 -> 640x360): Near-vertical continuous & dashed film gate scratches
            #   with organic wobble, slight tilt, multi-frame horizontal drift & burst appear/disappear.
            # - Layer 2 (480x270 -> 640x360): Fine curled / S-wave hair-like filaments (1D horizontal
            #   gblur + sinusoidal vertical displacement warp + tilt).
            ks = p.film_scratch
            active_names.append(f"FilmScratch({ks:.2f})")
            n_flags = "t+u" if (is_video and for_export) else "u"
            base_seed = (seed_offset * 197 + 37) % 9973
            nf = f"(N+{seed_offset + 2})"

            t1_x = f"(W*(0.24+0.04*sin({nf}*0.09+0.5))+4*sin({nf}*0.45))"
            t1_on = f"gt(sin({nf}*0.27+0.3),-0.35)"
            t2_x = f"(W*(0.71+0.05*cos({nf}*0.07+1.7))+3*cos({nf}*0.52))"
            t2_on = f"gt(sin({nf}*0.33+2.1),{0.35 - 0.85 * ks:.3f})"
            t3_x = f"(W*(0.48+0.06*sin({nf}*0.11+2.9))+3.5*sin({nf}*0.61))"
            t3_on = f"gt(sin({nf}*0.41+4.0),{0.65 - 1.10 * ks:.3f})"
            t4_x = f"(W*(0.85+0.04*cos({nf}*0.08+3.8))+2.5*sin({nf}*0.48))"
            t4_on = f"gt(sin({nf}*0.37+5.2),{0.80 - 1.25 * ks:.3f})"

            line_w = 0.68 + 0.45 * ks
            d_val = int(round(92 - 72 * ks))
            dash2 = f"gt(sin(Y*0.16+{nf}*1.9),-0.25)"
            dash4 = f"gt(sin(Y*0.24-{nf}*2.3),-0.10)"
            wob1 = f"0.8*sin(Y*0.07+{nf}*0.7)"
            wob2 = f"1.0*cos(Y*0.06-{nf}*0.6)"
            v_expr = (
                f"if(gt({t1_on},0)*lt(abs(X-({t1_x}+{wob1})),{line_w:.2f}),{d_val},"
                f"if(gt({t2_on},0)*gt({dash2},0)*lt(abs(X-({t2_x}+{wob2})),{line_w * 0.90:.2f}),{d_val + 15},"
                f"if(gt({t3_on},0)*lt(abs(X-({t3_x}-{wob1})),{line_w * 0.82:.2f}),{d_val + 25},"
                f"if(gt({t4_on},0)*gt({dash4},0)*lt(abs(X-({t4_x}+{wob2})),{line_w * 0.78:.2f}),{d_val + 30},255))))"
            )

            th_fil = int(round(79.5 + 4.5 * ks))
            sf_s1 = 23 + (base_seed + 19) % 997
            sf_s2 = 89 + (base_seed + 53) % 997
            sf_s3 = 167 + (base_seed + 97) % 997
            sc_op = round(0.55 + 0.40 * ks, 3)

            parts.append(f"{cur_pad}split=2{_p('sc_base')}{_p('sc_src')}")
            parts.append(f"{_p('sc_src')}split=2{_p('sc_vsrc')}{_p('sc_fsrc')}")
            parts.append(
                f"{_p('sc_vsrc')}scale=640:120:flags=fast_bilinear,format=yuv420p,"
                f"geq=lum='{v_expr}':cb=128:cr=128,"
                f"gblur=sigma=0.25,rotate=0.015:fillcolor=white,scale=640:360:flags=bilinear{_p('sc_vert')}"
            )
            parts.append(
                f"{_p('sc_fsrc')}scale=480:270:flags=fast_bilinear,format=yuv420p,"
                f"lutyuv=y=128:u=128:v=128,split=3{_p('sf1')}{_p('sf2')}{_p('sf3')}"
            )
            parts.append(f"{_p('sf1')}noise=c0s=100:c0f={n_flags}:c0_seed={sf_s1},lutyuv=y='if(lt(val,{th_fil}),0,255)':u=128:v=128{_p('sfm1')}")
            parts.append(f"{_p('sf2')}noise=c0s=100:c0f={n_flags}:c0_seed={sf_s2},hflip,lutyuv=y='if(lt(val,{th_fil}),0,255)':u=128:v=128{_p('sfm2')}")
            parts.append(f"{_p('sf3')}noise=c0s=100:c0f={n_flags}:c0_seed={sf_s3},vflip,lutyuv=y='if(lt(val,{th_fil}),0,255)':u=128:v=128{_p('sfm3')}")
            parts.append(f"{_p('sfm1')}{_p('sfm2')}blend=all_mode=lighten{_p('sf12')}")
            parts.append(
                f"{_p('sf12')}{_p('sfm3')}blend=all_mode=lighten,gblur=sigma=8.5:sigmaV=0.18,"
                f"lutyuv=y='clip((val-242)*255/11,0,255)':u=128:v=128,"
                f"geq=lum='lum(X,clip(Y+7.0*sin(X*0.14+{nf}*1.7),0,H-1))':cb=128:cr=128,"
                f"rotate=0.42:fillcolor=white,scale=640:360:flags=bilinear{_p('sc_fil')}"
            )
            parts.append(f"{_p('sc_vert')}{_p('sc_fil')}blend=all_mode=darken,format=gbrp{_p('sc_sm')}")
            parts.append(f"{_p('sc_sm')}{_p('sc_base')}scale2ref=flags=bilinear{_p('sc_full')}{_p('sc_bref')}")
            parts.append(f"{_p('sc_bref')}format=gbrp{_p('sc_brgb')}")
            parts.append(f"{_p('sc_brgb')}{_p('sc_full')}blend=all_mode=multiply:all_opacity={sc_op:.3f}{_p('sc_out')}")
            cur_pad = _p("sc_out")

        tail_chain = ",".join(tail_nodes)
        if tail_chain:
            parts.append(f"{cur_pad}{tail_chain}{output_pad}")
        else:
            parts.append(f"{cur_pad}null{output_pad}")

        return FilterGraphResult(
            use_complex=True,
            filter_spec=";".join(parts),
            active_nodes=active_names,
            output_pad=output_pad,
        )

    # Pure linear chain (no Bloom/FilmDust split overhead)
    all_nodes = pre_nodes + post_nodes + tail_nodes
    if pad_prefix or input_pad != "[0:v]" or output_pad != "[vout]":
        chain = ",".join(all_nodes) if all_nodes else "null"
        return FilterGraphResult(
            use_complex=True,
            filter_spec=f"{input_pad}{chain}{output_pad}",
            active_nodes=active_names,
            output_pad=output_pad,
        )
    return FilterGraphResult(
        use_complex=False,
        filter_spec=",".join(all_nodes),
        active_nodes=active_names,
        output_pad=None,
    )


def build_segmented_filter_graph(
    segments: list[TimelineSegment],
    media_info: MediaInfo,
    base_params: FilterParams,
    *,
    clip_start: float = 0.0,
    clip_duration: float | None = None,
) -> FilterGraphResult:
    """
    Build a single-pass multi-segment FFmpeg -filter_complex graph covering [clip_start, clip_end].
    Each segment applies its own FilterParams; uncovered gaps pass through neutral untouched video.
    """
    total_dur = max(0.2, float(media_info.duration or 0.0))
    win_start = max(0.0, float(clip_start))
    win_end = min(total_dur, win_start + clip_duration) if clip_duration else total_dur
    if win_end <= win_start:
        win_end = total_dur

    win_start_ms = int(round(win_start * 1000.0))
    win_end_ms = int(round(win_end * 1000.0))

    ordered = sorted(
        [s.normalized(int(round(total_dur * 1000.0))) for s in segments if s.end_ms > s.start_ms],
        key=lambda seg: seg.start_ms,
    )
    slices: list[tuple[int, int, FilterParams, str]] = []
    cursor = win_start_ms
    for seg in ordered:
        s_ms = max(win_start_ms, seg.start_ms)
        e_ms = min(win_end_ms, seg.end_ms)
        if e_ms <= s_ms:
            continue
        if s_ms > cursor:
            slices.append((cursor, s_ms, FilterParams(fps_mode=base_params.fps_mode, crf=base_params.crf, audio_mode=base_params.audio_mode), "原片"))
        slices.append((s_ms, e_ms, seg.params, seg.label))
        cursor = max(cursor, e_ms)
    if cursor < win_end_ms:
        slices.append((cursor, win_end_ms, FilterParams(fps_mode=base_params.fps_mode, crf=base_params.crf, audio_mode=base_params.audio_mode), "原片"))

    if not slices:
        return build_filter_graph(
            base_params,
            media_info.width,
            media_info.height,
            is_video=True,
            for_export=True,
        )

    if base_params.fps_mode == "18":
        out_fps = 18
    elif base_params.fps_mode == "24" or any(sl[2].step_print_enabled for sl in slices):
        out_fps = 24
    else:
        out_fps = max(12, min(60, int(round(media_info.fps or 24.0))))

    parts: list[str] = []
    concat_inputs: list[str] = []
    active_labels: list[str] = []

    for idx, (s_ms, e_ms, seg_params, seg_lbl) in enumerate(slices):
        rel_s = max(0.0, (s_ms - win_start_ms) / 1000.0)
        rel_e = max(rel_s + 0.04, (e_ms - win_start_ms) / 1000.0)
        in_pad = f"[seg{idx}_in]"
        out_pad = f"[seg{idx}_out]"
        parts.append(f"[0:v]trim=start={rel_s:.3f}:end={rel_e:.3f},setpts=PTS-STARTPTS{in_pad}")
        sub_fg = build_filter_graph(
            seg_params,
            media_info.width,
            media_info.height,
            is_video=True,
            for_export=True,
            input_pad=in_pad,
            output_pad=out_pad,
            pad_prefix=f"s{idx}_",
            force_output_fps=out_fps,
            seed_offset=idx + 1,
        )
        parts.append(sub_fg.filter_spec)
        concat_inputs.append(out_pad)
        active_labels.append(f"{seg_lbl}({s_ms/1000:.1f}-{e_ms/1000:.1f}s)")

    if len(concat_inputs) == 1:
        parts.append(f"{concat_inputs[0]}null[vout]")
    else:
        parts.append(f"{''.join(concat_inputs)}concat=n={len(concat_inputs)}:v=1:a=0[vout]")

    return FilterGraphResult(
        use_complex=True,
        filter_spec=";".join(parts),
        active_nodes=[f"分段×{len(slices)}"] + active_labels[:4],
        output_pad="[vout]",
    )


def build_ffmpeg_export_command(
    input_path: str | Path,
    output_path: str | Path,
    params: FilterParams,
    media_info: MediaInfo,
    *,
    start_time: float | None = None,
    duration: float | None = None,
    fast_preview: bool = False,
    segments: list[TimelineSegment] | None = None,
) -> list[str]:
    """Build the complete ffmpeg CLI command for image/video export or 3-sec preview clip."""
    p = params.clamped()
    if media_info.is_video and segments:
        fg = build_segmented_filter_graph(
            segments,
            media_info,
            p,
            clip_start=start_time or 0.0,
            clip_duration=duration,
        )
    else:
        fg = build_filter_graph(
            p,
            media_info.width,
            media_info.height,
            is_video=media_info.is_video,
            for_export=True,
        )

    cmd: list[str] = [ffmpeg_manager.get_ffmpeg_bin(), "-y", "-hide_banner"]

    if media_info.is_video and start_time is not None and start_time > 0.0:
        cmd.extend(["-ss", f"{start_time:.3f}"])

    cmd.extend(["-i", str(input_path)])

    if media_info.is_video and duration is not None and duration > 0.0:
        cmd.extend(["-t", f"{duration:.3f}"])

    if fg.filter_spec:
        if fg.use_complex:
            cmd.extend(["-filter_complex", fg.filter_spec, "-map", fg.output_pad or "[vout]"])
        else:
            cmd.extend(["-vf", fg.filter_spec])
            if media_info.is_video:
                cmd.extend(["-map", "0:v:0"])
    elif media_info.is_video:
        cmd.extend(["-map", "0:v:0"])

    if media_info.is_video:
        preset = "veryfast" if fast_preview else "medium"
        cmd.extend([
            "-c:v", "libx264",
            "-preset", preset,
            "-crf", str(p.crf),
            "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
        ])

        if p.audio_mode == "mute" or not media_info.has_audio:
            cmd.append("-an")
        else:
            cmd.extend(["-map", "0:a?"])
            if p.audio_mode == "copy":
                cmd.extend(["-c:a", "copy"])
            elif p.audio_mode == "aac_192":
                cmd.extend(["-c:a", "aac", "-b:a", "192k"])
            elif p.audio_mode == "aac_128":
                cmd.extend(["-c:a", "aac", "-b:a", "128k"])
    else:
        out_ext = Path(output_path).suffix.lower()
        if out_ext in (".jpg", ".jpeg"):
            q = max(2, min(12, int(round((p.crf - 14) * 0.45 + 2))))
            cmd.extend(["-frames:v", "1", "-q:v", str(q)])
        else:
            cmd.extend(["-frames:v", "1"])

    cmd.append(str(output_path))
    return cmd


def format_shell_command(cmd: list[str]) -> str:
    """Format an ffmpeg argument list as a copy-ready shell command."""
    return shlex.join(cmd)


def extract_preview_base_frame(
    media_path: str | Path,
    media_info: MediaInfo,
    timestamp: float,
    out_png_path: str | Path,
    max_dim: int = 1280,
) -> tuple[int, int]:
    """
    Extract (and optionally downsize for fast live preview) a single reference PNG frame.
    Returns (frame_width, frame_height).
    """
    src_w, src_h = media_info.width, media_info.height
    if max(src_w, src_h) > max_dim:
        scale_factor = max_dim / float(max(src_w, src_h))
        pw = _even(src_w * scale_factor)
        ph = _even(src_h * scale_factor)
    else:
        pw = _even(src_w)
        ph = _even(src_h)

    cmd = [ffmpeg_manager.get_ffmpeg_bin(), "-y", "-hide_banner", "-loglevel", "error"]
    if media_info.is_video and timestamp > 0.0:
        cmd.extend(["-ss", f"{timestamp:.3f}"])
    cmd.extend([
        "-i", str(media_path),
        "-frames:v", "1",
        "-vf", f"scale={pw}:{ph}:flags=lanczos",
        str(out_png_path),
    ])
    res = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"提取预览帧失败: {res.stderr.strip()}")
    return pw, ph


def start_preview_render_process(
    base_frame_path: str | Path,
    base_w: int,
    base_h: int,
    src_w: int,
    src_h: int,
    params: FilterParams,
    is_video: bool,
    seed_offset: int = 0,
) -> tuple[subprocess.Popen[bytes], FilterGraphResult]:
    """
    Launch an FFmpeg subprocess rendering the preview frame to BMP bytes on stdout.
    Caller can terminate() it if superseded by a newer slider movement.
    """
    fg = build_filter_graph(
        params,
        src_w,
        src_h,
        is_video=is_video,
        render_w=base_w,
        render_h=base_h,
        for_export=False,
        seed_offset=seed_offset,
    )

    cmd = [ffmpeg_manager.get_ffmpeg_bin(), "-hide_banner", "-loglevel", "error", "-i", str(base_frame_path)]
    if fg.filter_spec:
        if fg.use_complex:
            cmd.extend(["-filter_complex", fg.filter_spec, "-map", fg.output_pad or "[vout]"])
        else:
            cmd.extend(["-vf", fg.filter_spec])
    cmd.extend(["-frames:v", "1", "-pix_fmt", "bgr24", "-f", "image2pipe", "-vcodec", "bmp", "-"])

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return proc, fg


def run_ffmpeg_with_progress(
    cmd: list[str],
    total_duration: float,
    on_progress: Callable[[float], None] | None = None,
    cancel_flag: Callable[[], bool] | None = None,
) -> tuple[bool, str]:
    """
    Run an ffmpeg export command with `-progress pipe:1` progress reporting.
    Returns (success, error_message).
    """
    exec_cmd = [cmd[0], "-progress", "pipe:1", "-nostats", "-loglevel", "error"] + cmd[1:]
    proc = subprocess.Popen(
        exec_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    try:
        if proc.stdout:
            for line in proc.stdout:
                if cancel_flag and cancel_flag():
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                    return False, "已取消任务"
                line = line.strip()
                if line.startswith("out_time_us=") and total_duration > 0.0 and on_progress:
                    try:
                        us = int(line.split("=", 1)[1])
                        pct = max(0.0, min(99.0, (us / 1_000_000.0) / total_duration * 100.0))
                        on_progress(pct)
                    except ValueError:
                        pass
                elif line == "progress=end" and on_progress:
                    on_progress(100.0)
        stderr_out = proc.stderr.read() if proc.stderr else ""
        rc = proc.wait()
        if rc != 0:
            return False, stderr_out.strip() or f"ffmpeg 退出码 {rc}"
        if on_progress:
            on_progress(100.0)
        return True, ""
    except Exception as exc:
        proc.kill()
        return False, str(exc)
