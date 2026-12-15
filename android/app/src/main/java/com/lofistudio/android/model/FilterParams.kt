package com.lofistudio.android.model

import org.json.JSONObject
import kotlin.math.PI
import kotlin.math.roundToInt

/**
 * Desktop-aligned grading, Lo-Fi optics, motion step-print, retro FX, and custom text parameters.
 * Field names match `/home/lunaticbaka/Tools/lofi-studio/presets.py` so JSON presets stay compatible.
 */
data class FilterParams(
    // --- 影调与曝光 (Tone & Exposure) ---
    val brightness: Float = 0.0f,          // -0.50 .. +0.50
    val contrast: Float = 1.0f,            //  0.50 ..  2.00
    val gamma: Float = 1.0f,               //  0.50 ..  2.00
    val blackLift: Float = 0.0f,           //  0.00 ..  0.25
    val highlightRolloff: Float = 0.0f,    //  0.00 ..  0.30

    // --- 色彩与冷暖分离 (Color & Split Toning) ---
    val saturation: Float = 1.0f,          //  0.00 ..  2.50
    val shadowTemp: Float = 0.0f,          // -1.00 .. +1.00
    val highlightTemp: Float = 0.0f,       // -1.00 .. +1.00
    val greenCyan: Float = 0.0f,           // -1.00 .. +1.00
    val hueShift: Float = 0.0f,            // -30.0 .. +30.0 deg

    // --- 低分辨率与老镜头质感 (Lo-Fi & Optics) ---
    val downscaleEnabled: Boolean = false,
    val downscaleWidth: Int = 960,         // 640 .. 1920 px
    val bloomOpacity: Float = 0.0f,        // 0.00 .. 1.00
    val bloomThreshold: Int = 190,         // 100 .. 245
    val bloomSigma: Float = 12.0f,         // 1.0 .. 40.0
    val caH: Int = 0,                      // -12 .. +12 px
    val caV: Int = 0,                      // -12 .. +12 px
    val grainStrength: Int = 0,            // 0 .. 40
    val vignetteAngle: Float = 0.0f,       // 0.00 .. 1.15 rad

    // --- 时间动态与抽帧 (Motion & Step-Print) ---
    val stepPrintEnabled: Boolean = false,
    val stepFps: Int = 14,                 // 10 .. 24 fps
    val tmixFrames: Int = 4,               // 2 .. 10 frames
    val tmixWeights: String = "1 1.3 1.7 2.2",

    // --- 复古特效与播放质感 (Retro FX & Playback) ---
    val vlcEnabled: Boolean = false,
    val vlcIntensity: Float = 0.65f,       // 0.00 .. 1.00
    val crtEnabled: Boolean = false,
    val crtSpacing: Int = 3,               // 2 .. 4 px
    val crtDepth: Float = 0.28f,           // 0.00 .. 0.60
    val lightLeakEnabled: Boolean = false,
    val lightLeakSide: String = "left",    // "left" | "right"
    val lightLeakIntensity: Float = 0.55f, // 0.00 .. 1.00
    val dateStampEnabled: Boolean = false,
    val dateStampText: String = "'26  12  14",
    val vhsHeadSwitchEnabled: Boolean = false,
    val vhsHeadSwitchIntensity: Float = 0.55f, // 0.00 .. 1.00
    val filmDust: Float = 0.0f,                // 0.00 .. 1.00 (projector specks & lint hair)
    val filmScratch: Float = 0.0f,             // 0.00 .. 1.00 (vertical drifting scratches & curved filaments)
    val brightnessFlicker: Float = 0.0f,       // 0.00 .. 1.00 (vintage projector lamp/shutter breathing)

    // --- 自定义自由文字层 (Custom Free Text) ---
    val customTextEnabled: Boolean = false,
    val customTextContent: String = "",
    val customTextPosition: String = "bottom_left", // top_left | top_right | bottom_left | bottom_right | center
    val customTextOffsetX: Int = 0,        // -400 .. +400
    val customTextOffsetY: Int = 0,        // -400 .. +400
    val customTextSize: Int = 44,          // 14 .. 120 (relative to 1080p)
    val customTextColor: String = "#FFFFFF",
    val customTextBorder: Int = 2,         // 0 .. 8
    val customTextShadow: Boolean = true,
    val customTextStart: Float = 0.0f,     // seconds
    val customTextEnd: Float = 0.0f,       // seconds (0 = full duration)

    // --- 编码控制 ---
    val fpsMode: String = "original"       // "original" | "24" | "18"
) {
    fun clamped(): FilterParams = copy(
        brightness = brightness.coerceIn(-0.5f, 0.5f),
        contrast = contrast.coerceIn(0.5f, 2.0f),
        gamma = gamma.coerceIn(0.5f, 2.0f),
        blackLift = blackLift.coerceIn(0.0f, 0.25f),
        highlightRolloff = highlightRolloff.coerceIn(0.0f, 0.30f),
        saturation = saturation.coerceIn(0.0f, 2.5f),
        shadowTemp = shadowTemp.coerceIn(-1.0f, 1.0f),
        highlightTemp = highlightTemp.coerceIn(-1.0f, 1.0f),
        greenCyan = greenCyan.coerceIn(-1.0f, 1.0f),
        hueShift = hueShift.coerceIn(-30.0f, 30.0f),
        downscaleWidth = downscaleWidth.coerceIn(320, 1920),
        bloomOpacity = bloomOpacity.coerceIn(0.0f, 1.0f),
        bloomThreshold = bloomThreshold.coerceIn(80, 250),
        bloomSigma = bloomSigma.coerceIn(0.5f, 40.0f),
        caH = caH.coerceIn(-12, 12),
        caV = caV.coerceIn(-12, 12),
        grainStrength = grainStrength.coerceIn(0, 40),
        vignetteAngle = vignetteAngle.coerceIn(0.0f, 1.15f),
        stepFps = stepFps.coerceIn(10, 24),
        tmixFrames = tmixFrames.coerceIn(2, 10),
        vlcIntensity = vlcIntensity.coerceIn(0.0f, 1.0f),
        crtSpacing = crtSpacing.coerceIn(2, 4),
        crtDepth = crtDepth.coerceIn(0.0f, 0.6f),
        lightLeakSide = if (lightLeakSide == "right") "right" else "left",
        lightLeakIntensity = lightLeakIntensity.coerceIn(0.0f, 1.0f),
        vhsHeadSwitchIntensity = vhsHeadSwitchIntensity.coerceIn(0.0f, 1.0f),
        filmDust = filmDust.coerceIn(0.0f, 1.0f),
        filmScratch = filmScratch.coerceIn(0.0f, 1.0f),
        brightnessFlicker = brightnessFlicker.coerceIn(0.0f, 1.0f),
        customTextPosition = if (customTextPosition in VALID_POSITIONS) customTextPosition else "bottom_left",
        customTextOffsetX = customTextOffsetX.coerceIn(-400, 400),
        customTextOffsetY = customTextOffsetY.coerceIn(-400, 400),
        customTextSize = customTextSize.coerceIn(14, 120),
        customTextBorder = customTextBorder.coerceIn(0, 8),
        customTextStart = customTextStart.coerceAtLeast(0.0f),
        customTextEnd = customTextEnd.coerceAtLeast(0.0f),
        fpsMode = if (fpsMode in listOf("original", "24", "18")) fpsMode else "original"
    )

    fun parsedTmixWeights(): FloatArray {
        val tokens = tmixWeights.replace(",", " ").trim().split(Regex("\\s+"))
            .mapNotNull { it.toFloatOrNull()?.takeIf { v -> v.isFinite() && v > 0f } }
        val n = tmixFrames.coerceIn(2, 10)
        val arr = FloatArray(n) { i ->
            when {
                tokens.isEmpty() -> 1f
                i < tokens.size -> tokens[i]
                else -> tokens.last()
            }
        }
        val sum = arr.sum().coerceAtLeast(1e-5f)
        for (i in arr.indices) arr[i] /= sum
        return arr
    }

    fun toJson(): JSONObject = JSONObject().apply {
        put("brightness", brightness.toDouble())
        put("contrast", contrast.toDouble())
        put("gamma", gamma.toDouble())
        put("black_lift", blackLift.toDouble())
        put("highlight_rolloff", highlightRolloff.toDouble())
        put("saturation", saturation.toDouble())
        put("shadow_temp", shadowTemp.toDouble())
        put("highlight_temp", highlightTemp.toDouble())
        put("green_cyan", greenCyan.toDouble())
        put("hue_shift", hueShift.toDouble())
        put("downscale_enabled", downscaleEnabled)
        put("downscale_width", downscaleWidth)
        put("bloom_opacity", bloomOpacity.toDouble())
        put("bloom_threshold", bloomThreshold)
        put("bloom_sigma", bloomSigma.toDouble())
        put("ca_h", caH)
        put("ca_v", caV)
        put("grain_strength", grainStrength)
        put("vignette_angle", vignetteAngle.toDouble())
        put("step_print_enabled", stepPrintEnabled)
        put("step_fps", stepFps)
        put("tmix_frames", tmixFrames)
        put("tmix_weights", tmixWeights)
        put("vlc_enabled", vlcEnabled)
        put("vlc_intensity", vlcIntensity.toDouble())
        put("crt_enabled", crtEnabled)
        put("crt_spacing", crtSpacing)
        put("crt_depth", crtDepth.toDouble())
        put("light_leak_enabled", lightLeakEnabled)
        put("light_leak_side", lightLeakSide)
        put("light_leak_intensity", lightLeakIntensity.toDouble())
        put("date_stamp_enabled", dateStampEnabled)
        put("date_stamp_text", dateStampText)
        put("vhs_head_switch_enabled", vhsHeadSwitchEnabled)
        put("vhs_head_switch_intensity", vhsHeadSwitchIntensity.toDouble())
        put("film_dust", filmDust.toDouble())
        put("film_scratch", filmScratch.toDouble())
        put("brightness_flicker", brightnessFlicker.toDouble())
        put("custom_text_enabled", customTextEnabled)
        put("custom_text_content", customTextContent)
        put("custom_text_position", customTextPosition)
        put("custom_text_offset_x", customTextOffsetX)
        put("custom_text_offset_y", customTextOffsetY)
        put("custom_text_size", customTextSize)
        put("custom_text_color", customTextColor)
        put("custom_text_border", customTextBorder)
        put("custom_text_shadow", customTextShadow)
        put("custom_text_start", customTextStart.toDouble())
        put("custom_text_end", customTextEnd.toDouble())
        put("fps_mode", fpsMode)
    }

    companion object {
        val VALID_POSITIONS = setOf("top_left", "top_right", "bottom_left", "bottom_right", "center")
        val PI_OVER_4: Float = ((PI / 4.0) * 10000.0).roundToInt() / 10000.0f
    }
}
