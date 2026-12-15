package com.lofistudio.android.model

data class PresetTemplate(
    val key: String,
    val name: String,
    val shortLabel: String,
    val description: String,
    val params: FilterParams
)

object Presets {
    val BUILTIN: List<PresetTemplate> = listOf(
        PresetTemplate(
            key = "wong_kar_wai",
            name = "王家卫港风（Wong Kar-Wai HK）",
            shortLabel = "王家卫港风",
            description = "14fps 抽帧残像混合 24fps 输出，暗部偏青、高光霓虹暖红，浓郁港片柔光与 PI/4 暗角。",
            params = FilterParams(
                stepPrintEnabled = true,
                stepFps = 14,
                tmixFrames = 4,
                tmixWeights = "1 1.3 1.7 2.2",
                brightness = -0.02f,
                contrast = 1.05f,
                gamma = 1.03f,
                blackLift = 0.05f,
                highlightRolloff = 0.18f,
                saturation = 1.18f,
                shadowTemp = -0.35f,
                highlightTemp = 0.38f,
                greenCyan = 0.15f,
                hueShift = 0.0f,
                downscaleEnabled = false,
                bloomOpacity = 0.26f,
                bloomThreshold = 185,
                bloomSigma = 16.0f,
                caH = 1,
                caV = 0,
                grainStrength = 6,
                vignetteAngle = FilterParams.PI_OVER_4,
                vhsHeadSwitchEnabled = false,
                vhsHeadSwitchIntensity = 0.0f,
                filmDust = 0.0f,
                fpsMode = "24"
            )
        ),
        PresetTemplate(
            key = "vlc_vintage",
            name = "VLC 老片回放（VLC Vintage）",
            shortLabel = "VLC 老片回放",
            description = "约 72% 双线性缩放回弹、轻度边缘柔化、低饱和灰调映射与 960px 软质感。",
            params = FilterParams(
                vlcEnabled = true,
                vlcIntensity = 0.65f,
                brightness = 0.015f,
                contrast = 0.95f,
                gamma = 1.04f,
                blackLift = 0.04f,
                highlightRolloff = 0.0f,
                saturation = 0.90f,
                greenCyan = 0.08f,
                downscaleEnabled = true,
                downscaleWidth = 960,
                bloomOpacity = 0.15f,
                bloomThreshold = 210,
                bloomSigma = 10.0f,
                grainStrength = 4,
                vhsHeadSwitchEnabled = false,
                vhsHeadSwitchIntensity = 0.0f,
                filmDust = 0.0f,
                fpsMode = "original"
            )
        ),
        PresetTemplate(
            key = "jp_cold_film",
            name = "日系清冷（JP Cold Film）",
            shortLabel = "日系清冷",
            description = "低饱和清透冷调，暗部微抬偏蓝、绿色偏青，柔和通透高光与轻柔光晕。",
            params = FilterParams(
                brightness = 0.03f,
                contrast = 0.96f,
                gamma = 1.08f,
                blackLift = 0.05f,
                highlightRolloff = 0.10f,
                saturation = 0.82f,
                shadowTemp = -0.42f,
                highlightTemp = -0.12f,
                greenCyan = 0.45f,
                hueShift = -2.0f,
                bloomOpacity = 0.22f,
                bloomThreshold = 195,
                bloomSigma = 11.0f,
                caH = 1,
                grainStrength = 5,
                vignetteAngle = 0.20f,
                fpsMode = "original"
            )
        ),
        PresetTemplate(
            key = "neutral",
            name = "原片默认（Neutral）",
            shortLabel = "原片重置",
            description = "关闭所有滤镜与文字叠层，保留原始画面。",
            params = FilterParams()
        )
    )

    val BY_KEY: Map<String, PresetTemplate> = BUILTIN.associateBy { it.key }

    fun colorArgbForPreset(key: String?): Long = when (key) {
        "wong_kar_wai" -> 0xFFD97736L
        "vlc_vintage" -> 0xFF3B82C4L
        "jp_cold_film" -> 0xFF2E9E89L
        "neutral" -> 0xFF4E5869L
        else -> 0xFF7E5BEFL
    }

    fun shortLabelForPreset(key: String?): String =
        key?.let { BY_KEY[it]?.shortLabel } ?: "自定义"

    val QUICK_TEXT_TEMPLATES: List<Pair<String, String>> = listOf(
        "片名角标" to "深夜散步 · VOL.01",
        "深夜记录" to "深夜记录 · 02:15 AM",
        "播放提示 PLAY ▶" to "PLAY ▶  SP",
        "状态标尺 -----|---" to "SATURATION: -----|---"
    )
}
