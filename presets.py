"""Preset definitions, FilterParams dataclass, and JSON persistence for Lo-Fi Studio."""

from __future__ import annotations

import json
import math
import uuid
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any


@dataclass
class FilterParams:
    """All grading, Lo-Fi optics, motion step-print, retro FX, and encoding parameters."""

    # --- 影调与曝光 (Tone & Exposure) ---
    brightness: float = 0.0         # -0.500 .. +0.500 (eq brightness)
    contrast: float = 1.0           #  0.50  ..  2.00  (eq contrast)
    gamma: float = 1.0              #  0.50  ..  2.00  (eq gamma)
    black_lift: float = 0.0         #  0.00  ..  0.25  (curves master black lift / fade)
    highlight_rolloff: float = 0.0  #  0.00  ..  0.30  (curves master highlight compression)

    # --- 色彩与冷暖分离 (Color & Split Toning) ---
    saturation: float = 1.0         #  0.00  ..  2.50  (eq saturation)
    shadow_temp: float = 0.0        # -1.00 (cool blue) .. +1.00 (warm red)
    highlight_temp: float = 0.0     # -1.00 (cool blue) .. +1.00 (warm amber)
    green_cyan: float = 0.0         # -1.00 (warm yellow-green) .. +1.00 (JP cyan-green)
    hue_shift: float = 0.0          # -30.0  .. +30.0 degrees (hue=h)

    # --- 低分辨率与老镜头质感 (Low-Res & Vintage Optics) ---
    downscale_enabled: bool = False
    downscale_width: int = 960      #  640 .. 1920 px (downscale then bicubic upscale)

    bloom_opacity: float = 0.0      #  0.00 ..  1.00 (0 = skipped)
    bloom_threshold: int = 190      #  100 ..  245  (0..255 threshold)
    bloom_sigma: float = 12.0       #  1.0 ..  40.0 (Gaussian blur radius)

    ca_h: int = 0                   # -12 .. +12 px (rgbashift horizontal)
    ca_v: int = 0                   # -12 .. +12 px (rgbashift vertical)

    grain_strength: int = 0         #  0 .. 40 (noise alls)
    vignette_angle: float = 0.0     #  0.00 .. 1.15 rad (0 = skipped)

    # --- 时间动态与抽帧 (Motion & Step-Print) ---
    step_print_enabled: bool = False
    step_fps: int = 14              # 10 .. 24 fps
    tmix_frames: int = 4            #  2 .. 10 frames
    tmix_weights: str = "1 1.3 1.7 2.2"

    # --- 复古特效与播放质感 (Retro FX & Playback) ---
    vlc_enabled: bool = False
    vlc_intensity: float = 0.65     # 0.0 .. 1.0

    crt_enabled: bool = False
    crt_spacing: int = 3            # 2 .. 4 px
    crt_depth: float = 0.28         # 0.0 .. 0.6

    light_leak_enabled: bool = False
    light_leak_side: str = "left"   # "left" | "right"
    light_leak_intensity: float = 0.55  # 0.0 .. 1.0

    date_stamp_enabled: bool = False
    date_stamp_text: str = "'26  12  14"

    vhs_head_switch_enabled: bool = False
    vhs_head_switch_intensity: float = 0.0  # 0.0 .. 1.0

    film_dust: float = 0.0                  # 0.0 .. 1.0 (projector specks & lint hair)
    film_scratch: float = 0.0               # 0.0 .. 1.0 (vertical drifting scratches & curved filaments)
    brightness_flicker: float = 0.0         # 0.0 .. 1.0 (vintage projector lamp/shutter exposure breathing)

    # --- 自定义文字与复古 OSD (Custom Text & Retro OSD) ---
    custom_text_enabled: bool = False
    custom_text_content: str = ""
    custom_text_position: str = "bottom_left"  # top_left | top_right | bottom_left | bottom_right | center
    custom_text_offset_x: int = 0              # -400 .. +400 px (relative to 1080p)
    custom_text_offset_y: int = 0              # -400 .. +400 px (relative to 1080p)
    custom_text_size: int = 44                 # 14 .. 120 (relative to 1080p height)
    custom_text_color: str = "#FFFFFF"
    custom_text_border: int = 2                # 0 .. 8 px
    custom_text_shadow: bool = True
    custom_text_start: float = 0.0             # seconds (0 = from start)
    custom_text_end: float = 0.0               # seconds (0 = full duration)

    osd_gauge_enabled: bool = False
    osd_gauge_text: str = "SATURATION: -----|---"

    # --- 输出编码控制 (Output & Encoding) ---
    fps_mode: str = "original"      # "original" | "24" | "18"
    crf: int = 22                   # 14 .. 35
    audio_mode: str = "copy"        # "copy" | "aac_192" | "aac_128" | "mute"

    def clamped(self) -> "FilterParams":
        """Return a safely clamped copy of parameters to guarantee valid FFmpeg syntax."""
        weights_str = str(self.tmix_weights).strip() if self.tmix_weights is not None else "1 1.3 1.7 2.2"
        date_str = str(self.date_stamp_text) if self.date_stamp_text is not None else "'26  12  14"
        valid_pos = ("top_left", "top_right", "bottom_left", "bottom_right", "center")
        ct_color = str(self.custom_text_color or "#FFFFFF").strip()
        if not ct_color:
            ct_color = "#FFFFFF"
        ct_start = max(0.0, float(self.custom_text_start))
        ct_end = max(0.0, float(self.custom_text_end))
        return FilterParams(
            brightness=_clamp(float(self.brightness), -0.5, 0.5),
            contrast=_clamp(float(self.contrast), 0.5, 2.0),
            gamma=_clamp(float(self.gamma), 0.5, 2.0),
            black_lift=_clamp(float(self.black_lift), 0.0, 0.25),
            highlight_rolloff=_clamp(float(self.highlight_rolloff), 0.0, 0.30),
            saturation=_clamp(float(self.saturation), 0.0, 2.5),
            shadow_temp=_clamp(float(self.shadow_temp), -1.0, 1.0),
            highlight_temp=_clamp(float(self.highlight_temp), -1.0, 1.0),
            green_cyan=_clamp(float(self.green_cyan), -1.0, 1.0),
            hue_shift=_clamp(float(self.hue_shift), -30.0, 30.0),
            downscale_enabled=bool(self.downscale_enabled),
            downscale_width=int(_clamp(int(self.downscale_width), 320, 1920)),
            bloom_opacity=_clamp(float(self.bloom_opacity), 0.0, 1.0),
            bloom_threshold=int(_clamp(int(self.bloom_threshold), 80, 250)),
            bloom_sigma=_clamp(float(self.bloom_sigma), 0.5, 40.0),
            ca_h=int(_clamp(int(self.ca_h), -16, 16)),
            ca_v=int(_clamp(int(self.ca_v), -16, 16)),
            grain_strength=int(_clamp(int(self.grain_strength), 0, 40)),
            vignette_angle=_clamp(float(self.vignette_angle), 0.0, 1.25),
            step_print_enabled=bool(self.step_print_enabled),
            step_fps=int(_clamp(int(self.step_fps), 10, 24)),
            tmix_frames=int(_clamp(int(self.tmix_frames), 2, 10)),
            tmix_weights=weights_str or "1 1.3 1.7 2.2",
            vlc_enabled=bool(self.vlc_enabled),
            vlc_intensity=_clamp(float(self.vlc_intensity), 0.0, 1.0),
            crt_enabled=bool(self.crt_enabled),
            crt_spacing=int(_clamp(int(self.crt_spacing), 2, 4)),
            crt_depth=_clamp(float(self.crt_depth), 0.0, 0.6),
            light_leak_enabled=bool(self.light_leak_enabled),
            light_leak_side=self.light_leak_side if self.light_leak_side in ("left", "right") else "left",
            light_leak_intensity=_clamp(float(self.light_leak_intensity), 0.0, 1.0),
            date_stamp_enabled=bool(self.date_stamp_enabled),
            date_stamp_text=date_str,
            vhs_head_switch_enabled=bool(self.vhs_head_switch_enabled),
            vhs_head_switch_intensity=_clamp(float(self.vhs_head_switch_intensity), 0.0, 1.0),
            film_dust=_clamp(float(self.film_dust), 0.0, 1.0),
            film_scratch=_clamp(float(self.film_scratch), 0.0, 1.0),
            brightness_flicker=_clamp(float(self.brightness_flicker), 0.0, 1.0),
            custom_text_enabled=bool(self.custom_text_enabled),
            custom_text_content=str(self.custom_text_content or ""),
            custom_text_position=self.custom_text_position if self.custom_text_position in valid_pos else "bottom_left",
            custom_text_offset_x=int(_clamp(int(self.custom_text_offset_x), -400, 400)),
            custom_text_offset_y=int(_clamp(int(self.custom_text_offset_y), -400, 400)),
            custom_text_size=int(_clamp(int(self.custom_text_size), 14, 120)),
            custom_text_color=ct_color,
            custom_text_border=int(_clamp(int(self.custom_text_border), 0, 8)),
            custom_text_shadow=bool(self.custom_text_shadow),
            custom_text_start=ct_start,
            custom_text_end=ct_end,
            osd_gauge_enabled=bool(self.osd_gauge_enabled),
            osd_gauge_text=str(self.osd_gauge_text if self.osd_gauge_text is not None else "SATURATION: -----|---"),
            fps_mode=self.fps_mode if self.fps_mode in ("original", "24", "18") else "original",
            crf=int(_clamp(int(self.crf), 14, 35)),
            audio_mode=(
                self.audio_mode
                if self.audio_mode in ("copy", "aac_192", "aac_128", "mute")
                else "copy"
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self.clamped())

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "FilterParams":
        valid_keys = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in data.items() if k in valid_keys}
        return cls(**filtered).clamped()

    def copy(self) -> "FilterParams":
        return FilterParams(**asdict(self))


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


@dataclass(frozen=True)
class PresetTemplate:
    key: str
    name: str
    short_label: str
    description: str
    params: FilterParams


BUILTIN_PRESETS: list[PresetTemplate] = [
    PresetTemplate(
        key="neutral",
        name="原片默认（Neutral）",
        short_label="原片重置",
        description="所有滤镜关闭，保留原始画面参数。",
        params=FilterParams(),
    ),
    PresetTemplate(
        key="jp_cold_film",
        name="日系清冷（JP Cold Film）",
        short_label="日系清冷",
        description="低饱和清透冷调，暗部微抬偏蓝、绿色偏青，柔和通透高光与轻柔光晕。",
        params=FilterParams(
            brightness=0.03,
            contrast=0.96,
            gamma=1.08,
            black_lift=0.05,
            highlight_rolloff=0.10,
            saturation=0.82,
            shadow_temp=-0.42,
            highlight_temp=-0.12,
            green_cyan=0.45,
            hue_shift=-2.0,
            downscale_enabled=False,
            downscale_width=1280,
            bloom_opacity=0.22,
            bloom_threshold=195,
            bloom_sigma=11.0,
            ca_h=1,
            ca_v=0,
            grain_strength=5,
            vignette_angle=0.20,
            fps_mode="original",
            crf=20,
            audio_mode="copy",
        ),
    ),
    PresetTemplate(
        key="night_walk_dv",
        name="深夜散步 Lo-Fi（Night Walk DV）",
        short_label="深夜散步 DV",
        description="青蓝暗影与暖色路灯光晕交织，960px 软糯 DV 质感 + 紫边色散 + 24fps 动态颗粒。",
        params=FilterParams(
            brightness=-0.02,
            contrast=1.08,
            gamma=1.04,
            black_lift=0.08,
            highlight_rolloff=0.14,
            saturation=0.90,
            shadow_temp=-0.50,
            highlight_temp=0.32,
            green_cyan=0.28,
            hue_shift=-3.0,
            downscale_enabled=True,
            downscale_width=860,
            bloom_opacity=0.46,
            bloom_threshold=165,
            bloom_sigma=16.0,
            ca_h=3,
            ca_v=1,
            grain_strength=13,
            vignette_angle=0.46,
            fps_mode="24",
            crf=23,
            audio_mode="aac_192",
        ),
    ),
    PresetTemplate(
        key="sunset_vintage",
        name="黄昏暖调（Sunset Vintage）",
        short_label="黄昏暖调",
        description="胶片琥珀暖金高光、奶油黑位与柔和高光压缩，自带复古夕阳光晕。",
        params=FilterParams(
            brightness=0.02,
            contrast=1.05,
            gamma=1.02,
            black_lift=0.06,
            highlight_rolloff=0.18,
            saturation=1.14,
            shadow_temp=0.26,
            highlight_temp=0.58,
            green_cyan=-0.18,
            hue_shift=2.5,
            downscale_enabled=False,
            downscale_width=1080,
            bloom_opacity=0.36,
            bloom_threshold=175,
            bloom_sigma=14.0,
            ca_h=2,
            ca_v=0,
            grain_strength=9,
            vignette_angle=0.34,
            fps_mode="24",
            crf=21,
            audio_mode="copy",
        ),
    ),
    PresetTemplate(
        key="low_res_retro",
        name="低分辨率复古（Low-Res Retro）",
        short_label="低分复古",
        description="640px 降采样回弹老式 CCD/DV 软边缘、明显紫边与颗粒、18fps 抽帧复古感。",
        params=FilterParams(
            brightness=0.01,
            contrast=1.12,
            gamma=0.98,
            black_lift=0.10,
            highlight_rolloff=0.15,
            saturation=0.80,
            shadow_temp=-0.22,
            highlight_temp=0.20,
            green_cyan=0.22,
            hue_shift=0.0,
            downscale_enabled=True,
            downscale_width=640,
            bloom_opacity=0.32,
            bloom_threshold=178,
            bloom_sigma=9.5,
            ca_h=4,
            ca_v=2,
            grain_strength=18,
            vignette_angle=0.56,
            fps_mode="18",
            crf=25,
            audio_mode="aac_128",
        ),
    ),
    PresetTemplate(
        key="wong_kar_wai",
        name="王家卫港风（Wong Kar-Wai HK）",
        short_label="王家卫港风",
        description="14fps 抽帧残像混合 24fps 输出，暗部偏青、高光霓虹暖红，浓郁港片柔光与 PI/4 暗角。",
        params=FilterParams(
            step_print_enabled=True,
            step_fps=14,
            tmix_frames=4,
            tmix_weights="1 1.3 1.7 2.2",
            brightness=-0.02,
            contrast=1.05,
            gamma=1.03,
            black_lift=0.05,
            highlight_rolloff=0.18,
            saturation=1.18,
            shadow_temp=-0.35,
            highlight_temp=0.38,
            green_cyan=0.15,
            hue_shift=0.0,
            downscale_enabled=False,
            downscale_width=960,
            bloom_opacity=0.26,
            bloom_threshold=185,
            bloom_sigma=16.0,
            ca_h=1,
            ca_v=0,
            grain_strength=6,
            vignette_angle=round(math.pi / 4.0, 4),
            vlc_enabled=False,
            crt_enabled=False,
            light_leak_enabled=False,
            date_stamp_enabled=False,
            vhs_head_switch_enabled=False,
            vhs_head_switch_intensity=0.0,
            film_dust=0.0,
            fps_mode="24",
            crf=21,
            audio_mode="copy",
        ),
    ),
    PresetTemplate(
        key="vlc_vintage",
        name="VLC 老片回放（VLC Vintage Playback）",
        short_label="VLC 老片回放",
        description="模拟早期 VLC 软解低码率回放：约 72% 双线性缩放回弹、轻度边缘柔化、4:2:0 灰调映射与 960px 软质感。",
        params=FilterParams(
            vlc_enabled=True,
            vlc_intensity=0.65,
            brightness=0.015,
            contrast=0.95,
            gamma=1.04,
            black_lift=0.04,
            highlight_rolloff=0.0,
            saturation=0.90,
            shadow_temp=0.0,
            highlight_temp=0.0,
            green_cyan=0.08,
            hue_shift=0.0,
            downscale_enabled=True,
            downscale_width=960,
            bloom_opacity=0.15,
            bloom_threshold=210,
            bloom_sigma=10.0,
            ca_h=0,
            ca_v=0,
            grain_strength=4,
            vignette_angle=0.0,
            step_print_enabled=False,
            crt_enabled=False,
            light_leak_enabled=False,
            date_stamp_enabled=False,
            vhs_head_switch_enabled=False,
            vhs_head_switch_intensity=0.0,
            film_dust=0.0,
            fps_mode="original",
            crf=23,
            audio_mode="copy",
        ),
    ),
]

PRESET_BY_KEY: dict[str, PresetTemplate] = {p.key: p for p in BUILTIN_PRESETS}

PRESET_COLOR_MAP: dict[str, str] = {
    "wong_kar_wai": "#D97736",
    "vlc_vintage": "#3B82C4",
    "jp_cold_film": "#2E9E89",
    "night_walk_dv": "#5B6EE1",
    "sunset_vintage": "#D95D67",
    "low_res_retro": "#A86CD9",
    "neutral": "#4E5869",
}


def segment_color_for_preset(preset_key: str | None) -> str:
    if preset_key and preset_key in PRESET_COLOR_MAP:
        return PRESET_COLOR_MAP[preset_key]
    return "#7E5BEF"


def segment_label_for_preset(preset_key: str | None) -> str:
    if preset_key and preset_key in PRESET_BY_KEY:
        return PRESET_BY_KEY[preset_key].short_label
    return "自定义"


@dataclass
class TimelineSegment:
    """A Premiere-style filter clip segment covering [start_ms, end_ms] on a video timeline."""

    start_ms: int
    end_ms: int
    params: FilterParams = field(default_factory=FilterParams)
    preset_key: str | None = "neutral"
    label: str = "原片重置"
    color_hex: str = "#4E5869"
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def normalized(self, max_duration_ms: int) -> "TimelineSegment":
        s = max(0, min(int(self.start_ms), max_duration_ms))
        e = max(s, min(int(self.end_ms), max_duration_ms))
        return TimelineSegment(
            id=self.id,
            start_ms=s,
            end_ms=e,
            params=self.params.clamped(),
            preset_key=self.preset_key,
            label=self.label or segment_label_for_preset(self.preset_key),
            color_hex=self.color_hex or segment_color_for_preset(self.preset_key),
        )


def resolve_segment_at(segments: list[TimelineSegment], timestamp_ms: int) -> TimelineSegment | None:
    """Return the segment covering timestamp_ms (inclusive end only for exact final endpoint)."""
    if not segments:
        return None
    ordered = sorted(segments, key=lambda seg: seg.start_ms)
    for idx, seg in enumerate(ordered):
        is_last = idx == len(ordered) - 1
        if seg.start_ms <= timestamp_ms < seg.end_ms:
            return seg
        if is_last and timestamp_ms == seg.end_ms and seg.end_ms > seg.start_ms:
            return seg
    return None


def save_preset_json(path: str | Path, params: FilterParams, name: str = "Custom Preset") -> None:
    """Save FilterParams to a formatted JSON preset file."""
    payload = {
        "app": "lofi-studio",
        "version": 2,
        "name": name,
        "params": params.to_dict(),
    }
    Path(path).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def load_preset_json(path: str | Path) -> tuple[str, FilterParams]:
    """Load FilterParams from a JSON preset file."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if isinstance(raw, dict) and "params" in raw and isinstance(raw["params"], dict):
        name = str(raw.get("name", Path(path).stem))
        return name, FilterParams.from_dict(raw["params"])
    if isinstance(raw, dict):
        return Path(path).stem, FilterParams.from_dict(raw)
    raise ValueError("无效的 JSON 预设格式")
