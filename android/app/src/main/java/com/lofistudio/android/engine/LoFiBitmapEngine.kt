package com.lofistudio.android.engine

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RadialGradient
import android.graphics.Shader
import android.graphics.Typeface
import com.lofistudio.android.model.FilterParams
import java.util.Random
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.roundToLong
import kotlin.math.sin

/**
 * Native Android rendering engine implementing the full Lo-Fi Studio filter graph
 * with desktop-aligned math and fast precomputed LUTs for smooth mobile preview.
 */
object LoFiBitmapEngine {

    data class RenderStats(
        val bitmap: Bitmap,
        val elapsedMs: Long,
        val activeNodes: List<String>
    )

    fun render(
        source: Bitmap,
        rawParams: FilterParams,
        srcFullWidth: Int = source.width,
        srcFullHeight: Int = source.height,
        frameIndex: Int = 0,
        videoTimeSec: Float? = null,
        isVideoExport: Boolean = false,
        skipPostOverlays: Boolean = false
    ): RenderStats {
        val t0 = System.nanoTime()
        val p = rawParams.clamped()
        val active = mutableListOf<String>()

        val w = source.width.coerceAtLeast(2)
        val h = source.height.coerceAtLeast(2)
        val scaleRatio = if (srcFullWidth > 0) w.toFloat() / srcFullWidth.toFloat() else 1f

        var work = source.copy(Bitmap.Config.ARGB_8888, true)

        // 1. Low-Res Downscale Bounce
        if (p.downscaleEnabled && p.downscaleWidth < srcFullWidth) {
            val effW = max(64, ((p.downscaleWidth * scaleRatio).roundToInt() / 2) * 2)
            if (effW < w) {
                val effH = max(64, ((effW.toFloat() * h / w).roundToInt() / 2) * 2)
                val small = Bitmap.createScaledBitmap(work, effW, effH, true)
                val bounced = Bitmap.createScaledBitmap(small, w, h, true)
                small.recycle()
                if (work !== source) work.recycle()
                work = bounced
                active += "Downscale(${p.downscaleWidth}px)"
            }
        }

        // 2. VLC Vintage / Low-Bitrate Soft Playback
        if (p.vlcEnabled && p.vlcIntensity > 0.005f) {
            val k = p.vlcIntensity
            val sf = max(0.45f, 1.0f - 0.43f * k)
            val vw = max(64, ((w * sf).roundToInt() / 2) * 2)
            val vh = max(64, ((h * sf).roundToInt() / 2) * 2)
            val small = Bitmap.createScaledBitmap(work, vw, vh, true)
            val bounced = Bitmap.createScaledBitmap(small, w, h, true)
            small.recycle()
            if (work !== source) work.recycle()
            work = bounced
            active += "VLC(${"%.2f".format(k)})"
        }

        val pixels = IntArray(w * h)
        work.getPixels(pixels, 0, w, 0, 0, w, h)

        // 3. Tone, Curves, Split-Toning, Saturation, Hue, Green->Cyan (Single-Pass LUT + Chroma)
        val hasEq = abs(p.brightness) > 1e-4f || abs(p.contrast - 1f) > 1e-4f ||
            abs(p.gamma - 1f) > 1e-4f || abs(p.saturation - 1f) > 1e-4f
        val hasCurves = p.blackLift > 1e-4f || p.highlightRolloff > 1e-4f ||
            abs(p.shadowTemp) > 1e-4f || abs(p.highlightTemp) > 1e-4f
        val hasHue = abs(p.hueShift) >= 0.05f
        val hasGreenCyan = abs(p.greenCyan) >= 0.005f
        val hasVlcTone = p.vlcEnabled && p.vlcIntensity > 0.005f

        if (hasEq || hasCurves || hasHue || hasGreenCyan || hasVlcTone) {
            val vlcC = if (hasVlcTone) max(0.80f, 1f - 0.06f * p.vlcIntensity) else 1f
            val vlcS = if (hasVlcTone) max(0.75f, 1f - 0.10f * p.vlcIntensity) else 1f
            val vlcB = if (hasVlcTone) 0.015f * p.vlcIntensity else 0f

            val effContrast = p.contrast * vlcC
            val effBrightness = p.brightness + vlcB
            val effSat = p.saturation * vlcS

            val lutR = buildChannelLut(effBrightness, effContrast, p.gamma, p.blackLift, p.highlightRolloff, p.shadowTemp * 0.11f, p.highlightTemp * 0.11f)
            val lutG = buildChannelLut(effBrightness, effContrast, p.gamma, p.blackLift, p.highlightRolloff, 0f, 0f)
            val lutB = buildChannelLut(effBrightness, effContrast, p.gamma, p.blackLift, p.highlightRolloff, -p.shadowTemp * 0.11f, -p.highlightTemp * 0.11f)

            val hueRad = p.hueShift * (PI / 180.0)
            val cosH = cos(hueRad).toFloat()
            val sinH = sin(hueRad).toFloat()
            val gc = p.greenCyan

            for (i in pixels.indices) {
                val c = pixels[i]
                var r = lutR[(c shr 16) and 0xFF].toFloat()
                var g = lutG[(c shr 8) and 0xFF].toFloat()
                var b = lutB[c and 0xFF].toFloat()

                // Saturation
                if (abs(effSat - 1f) > 1e-4f) {
                    val luma = 0.299f * r + 0.587f * g + 0.114f * b
                    r = luma + (r - luma) * effSat
                    g = luma + (g - luma) * effSat
                    b = luma + (b - luma) * effSat
                }

                // Hue rotation
                if (hasHue) {
                    val nr = r * (0.299f + 0.701f * cosH + 0.168f * sinH) +
                        g * (0.587f - 0.587f * cosH + 0.330f * sinH) +
                        b * (0.114f - 0.114f * cosH - 0.497f * sinH)
                    val ng = r * (0.299f - 0.299f * cosH - 0.328f * sinH) +
                        g * (0.587f + 0.413f * cosH + 0.035f * sinH) +
                        b * (0.114f - 0.114f * cosH + 0.292f * sinH)
                    val nb = r * (0.299f - 0.300f * cosH + 1.250f * sinH) +
                        g * (0.587f - 0.588f * cosH - 1.050f * sinH) +
                        b * (0.114f + 0.886f * cosH - 0.203f * sinH)
                    r = nr; g = ng; b = nb
                }

                // Green -> Cyan selective shift (targets green-dominant pixels cleanly)
                if (hasGreenCyan) {
                    val maxRB = max(r, b)
                    if (g > maxRB) {
                        val greenness = ((g - maxRB) / 255f).coerceIn(0f, 1f)
                        val shift = greenness * gc * 68f
                        r -= shift * 0.48f
                        b += shift * 0.72f
                    }
                }

                val ri = r.roundToInt().coerceIn(0, 255)
                val gi = g.roundToInt().coerceIn(0, 255)
                val bi = b.roundToInt().coerceIn(0, 255)
                pixels[i] = (0xFF shl 24) or (ri shl 16) or (gi shl 8) or bi
            }
            if (hasEq) active += "EQ"
            if (hasCurves) active += "Curves"
            if (hasHue) active += "Hue"
            if (hasGreenCyan) active += "Green→Cyan"
        }

        // 4. Chromatic Aberration (rgbashift R/B horizontal & vertical)
        val effCaH = scaleShift(p.caH, scaleRatio)
        val effCaV = scaleShift(p.caV, scaleRatio)
        if (effCaH != 0 || effCaV != 0) {
            val copy = pixels.copyOf()
            for (y in 0 until h) {
                val ry = (y + effCaV).coerceIn(0, h - 1) * w
                val by = (y - effCaV).coerceIn(0, h - 1) * w
                val row = y * w
                for (x in 0 until w) {
                    val rx = (x + effCaH).coerceIn(0, w - 1)
                    val bx = (x - effCaH).coerceIn(0, w - 1)
                    val r = (copy[ry + rx] shr 16) and 0xFF
                    val g = (copy[row + x] shr 8) and 0xFF
                    val b = copy[by + bx] and 0xFF
                    pixels[row + x] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
                }
            }
            active += "CA(${p.caH},${p.caV})"
        }

        // 5. Film Grain (fast deterministic LCG noise)
        if (p.grainStrength > 0) {
            val amp = p.grainStrength * 1.45f
            var seed = (frameIndex * 747796405) xor 0x517CC1B7
            for (i in pixels.indices) {
                seed = seed * 1664525 + 1013904223
                val n = (((seed ushr 16) and 0xFF) / 127.5f - 1.0f) * amp
                val delta = n.roundToInt()
                val c = pixels[i]
                val r = (((c shr 16) and 0xFF) + delta).coerceIn(0, 255)
                val g = (((c shr 8) and 0xFF) + delta).coerceIn(0, 255)
                val b = ((c and 0xFF) + delta).coerceIn(0, 255)
                pixels[i] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
            }
            active += "Grain(${p.grainStrength})"
        }

        // 6. Vintage CRT Scanlines
        if (p.crtEnabled && p.crtDepth > 0.005f) {
            val spacing = p.crtSpacing.coerceIn(2, 4)
            val keep = (1.0f - p.crtDepth).coerceIn(0.35f, 1.0f)
            for (y in 0 until h step spacing) {
                val row = y * w
                for (x in 0 until w) {
                    val c = pixels[row + x]
                    val r = (((c shr 16) and 0xFF) * keep).roundToInt()
                    val g = (((c shr 8) and 0xFF) * keep).roundToInt()
                    val b = ((c and 0xFF) * keep).roundToInt()
                    pixels[row + x] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
                }
            }
            active += "CRT(${spacing}px)"
        }

        // 7. Film Edge Light Leak (warm orange-red gradient on left or right edge)
        if (p.lightLeakEnabled && p.lightLeakIntensity > 0.005f) {
            val intensity = p.lightLeakIntensity
            val bandW = (w * 0.34f).coerceAtLeast(1f)
            val isRight = p.lightLeakSide == "right"
            for (y in 0 until h) {
                val vMod = (0.75f + 0.25f * sin(y.toFloat() / h.toFloat() * PI.toFloat()))
                val row = y * w
                val xStart = if (isRight) max(0, (w - bandW).toInt()) else 0
                val xEnd = if (isRight) w else min(w, bandW.toInt() + 1)
                for (x in xStart until xEnd) {
                    val dist = if (isRight) (w - 1 - x).toFloat() else x.toFloat()
                    val t = (1f - dist / bandW).coerceIn(0f, 1f)
                    val falloff = t * t * vMod * intensity
                    if (falloff <= 0.001f) continue
                    val c = pixels[row + x]
                    val r = min(255, ((c shr 16) and 0xFF) + (235f * falloff).roundToInt())
                    val g = min(255, ((c shr 8) and 0xFF) + (105f * falloff).roundToInt())
                    val b = min(255, (c and 0xFF) + (22f * falloff).roundToInt())
                    pixels[row + x] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
                }
            }
            active += "Leak(${if (isRight) "R" else "L"})"
        }

        // 8. VHS Bottom Head-Switch Tracking Disturbance & Soft Analog Edges
        if (p.vhsHeadSwitchEnabled && p.vhsHeadSwitchIntensity > 0.005f) {
            val k = p.vhsHeadSwitchIntensity
            val bandStartY = (h * (1.0f - (0.025f + 0.038f * k))).toInt().coerceIn(0, h - 1)
            val skewPx = 5f + 18f * k
            val flicker = 0.06f + 0.16f * k
            val edgeW = max(2, (w * (0.010f + 0.010f * k)).roundToInt())

            // Bottom tracking wave skew + flicker
            val bandRows = h - bandStartY
            val bandCopy = IntArray(bandRows * w)
            System.arraycopy(pixels, bandStartY * w, bandCopy, 0, bandCopy.size)
            for (by in 0 until bandRows) {
                val y = bandStartY + by
                val dx = (skewPx * sin(y * 0.9 + frameIndex * 3.7)).roundToInt()
                val gain = (1.0 + flicker * sin(y * 2.1 + frameIndex * 5.1)).toFloat()
                val dstRow = y * w
                val srcRow = by * w
                for (x in 0 until w) {
                    val sx = (x + dx).coerceIn(0, w - 1)
                    val c = bandCopy[srcRow + sx]
                    val r = (((c shr 16) and 0xFF) * gain).roundToInt().coerceIn(0, 255)
                    val g = (((c shr 8) and 0xFF) * gain).roundToInt().coerceIn(0, 255)
                    val b = ((c and 0xFF) * gain).roundToInt().coerceIn(0, 255)
                    pixels[dstRow + x] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
                }
            }
            // Left/Right analog blanking edge softening
            for (y in 0 until bandStartY) {
                val row = y * w
                for (x in 0 until edgeW) {
                    val f = 0.52f + 0.48f * (x.toFloat() / edgeW)
                    pixels[row + x] = scaleRgb(pixels[row + x], f)
                    val rx = w - 1 - x
                    pixels[row + rx] = scaleRgb(pixels[row + rx], f)
                }
            }
            active += "VHS(${"%.2f".format(k)})"
        }

        work.setPixels(pixels, 0, w, 0, 0, w, h)
        val canvas = Canvas(work)

        // 9. Bloom / Halation (fast downscaled threshold + separable blur + SCREEN blend)
        if (p.bloomOpacity > 0.005f) {
            applyBloom(canvas, pixels, w, h, p.bloomThreshold, p.bloomSigma * scaleRatio, p.bloomOpacity)
            active += "Bloom"
        }

        // 10. Vignette
        if (p.vignetteAngle > 0.005f) {
            val strength = (p.vignetteAngle / 1.15f).coerceIn(0f, 1f)
            val radius = (max(w, h) * (0.88f - 0.18f * strength)).coerceAtLeast(10f)
            val alpha = (strength * 215f).roundToInt().coerceIn(0, 235)
            val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                shader = RadialGradient(
                    w * 0.5f,
                    h * 0.5f,
                    radius,
                    intArrayOf(Color.TRANSPARENT, Color.argb((alpha * 0.35f).roundToInt(), 0, 0, 0), Color.argb(alpha, 0, 0, 0)),
                    floatArrayOf(0.42f, 0.76f, 1.0f),
                    Shader.TileMode.CLAMP
                )
            }
            canvas.drawRect(0f, 0f, w.toFloat(), h.toFloat(), paint)
            active += "Vignette"
        }

        if (!skipPostOverlays) {
            drawPostOverlays(
                canvas = canvas,
                w = w,
                h = h,
                p = p,
                frameIndex = frameIndex,
                videoTimeSec = videoTimeSec,
                isVideoExport = isVideoExport,
                activeOut = active
            )
        }

        if (p.stepPrintEnabled) {
            active += "StepPrint(${p.stepFps}fps)"
        }

        val elapsedMs = (System.nanoTime() - t0) / 1_000_000L
        return RenderStats(work, elapsedMs, active)
    }

    /**
     * Renders post-vignette layers right before final output:
     *   10b. Procedural Film Dust / Projector Specks & Fine Lint Hair (per-frame independent seed)
     *   11. Custom Free Text Layer
     *   12. Bottom-Right Vintage Quartz Date Stamp
     * Exposed so VideoExportEngine can stamp fresh per-frame dust & timed text on every output frame
     * even when Step-Print reuses the graded base frame across multiple output frames.
     */
    fun drawPostOverlays(
        canvas: Canvas,
        w: Int,
        h: Int,
        p: FilterParams,
        frameIndex: Int,
        videoTimeSec: Float?,
        isVideoExport: Boolean,
        activeOut: MutableList<String>? = null
    ) {
        val timeMs = videoTimeSec?.let { (it * 1000f).roundToLong() } ?: 0L

        // 10a. Vintage Projector Brightness Flicker (restrained smooth exposure breathing per frame)
        if (p.brightnessFlicker > 0.005f) {
            drawBrightnessFlicker(canvas, w, h, p.brightnessFlicker, frameIndex, videoTimeSec)
            activeOut?.add("Flicker(${"%.2f".format(p.brightnessFlicker)})")
        }

        // 10b. Procedural Film Dust / Projector Specks & Fine Lint Hair (AFTER all blurs, tmix & vignette)
        if (p.filmDust > 0.005f) {
            val dustSeed = mixFrameSeed(frameIndex, timeMs)
            drawFilmDust(canvas, w, h, p.filmDust, dustSeed)
            activeOut?.add("FilmDust(${"%.2f".format(p.filmDust)})")
        }

        // 10c. Film Scratches (vertical drifting continuous/dashed gate scratches & curled fine filaments)
        if (p.filmScratch > 0.005f) {
            drawFilmScratches(canvas, w, h, p.filmScratch, frameIndex, timeMs)
            activeOut?.add("FilmScratch(${"%.2f".format(p.filmScratch)})")
        }

        // 11. Custom Free Text Layer (desktop-aligned 4.5% / 5% margins + 1080p normalized font size)
        if (p.customTextEnabled && p.customTextContent.isNotBlank()) {
            val inWindow = !isVideoExport || videoTimeSec == null || (
                (p.customTextStart <= 0f || videoTimeSec >= p.customTextStart) &&
                    (p.customTextEnd <= p.customTextStart || videoTimeSec <= p.customTextEnd)
                )
            if (inWindow) {
                drawCustomText(canvas, w, h, p)
                activeOut?.add("CustomText")
            }
        }

        // 12. Bottom-Right Vintage Quartz Date Stamp
        if (p.dateStampEnabled && p.dateStampText.isNotBlank()) {
            drawDateStamp(canvas, w, h, p.dateStampText.trim())
            activeOut?.add("DateStamp")
        }
    }

    /** SplitMix64 avalanche hash so consecutive frames/timestamps never correlate. */
    private fun mixFrameSeed(frameIndex: Int, timeMs: Long): Long {
        var z = (frameIndex.toLong() + 1L) * -7046029254386353131L xor (timeMs * 0x9E3779B97F4A7C15UL.toLong()) xor 0x6A09E667F3BCC908L
        z = (z xor (z ushr 30)) * -4658895280553007687L
        z = (z xor (z ushr 27)) * -7723592293110705685L
        return z xor (z ushr 31)
    }

    private fun drawFilmDust(canvas: Canvas, w: Int, h: Int, intensity: Float, seed: Long) {
        val k = intensity.coerceIn(0f, 1f)
        val rng = Random(seed)
        // Resolution-proportional unit: per-mille of frame short edge (0.72px @ 720p, 1.08px @ 1080p, 2.16px @ 4K)
        val unit = (min(w, h) / 1000f).coerceAtLeast(0.45f)

        // 1) Prominent charcoal circular & slightly elliptical specks with dense ink-black core
        val bigCount = (5 + k * 28f).roundToInt()
        val bigPaint = Paint(Paint.ANTI_ALIAS_FLAG)
        for (i in 0 until bigCount) {
            val cx = rng.nextFloat() * w
            val cy = rng.nextFloat() * h
            val r = ((2.4f + rng.nextFloat() * 4.4f) * unit).coerceAtLeast(1.8f)
            val coreAlpha = ((148f + rng.nextFloat() * 96f) * (0.58f + 0.42f * k)).roundToInt().coerceIn(95, 245)
            val tintR = 10 + rng.nextInt(14)
            val tintG = 9 + rng.nextInt(12)
            val tintB = 8 + rng.nextInt(10)

            bigPaint.shader = RadialGradient(
                cx,
                cy,
                r,
                intArrayOf(
                    Color.argb(coreAlpha, tintR, tintG, tintB),
                    Color.argb((coreAlpha * 0.86f).roundToInt(), tintR, tintG, tintB),
                    Color.TRANSPARENT
                ),
                floatArrayOf(0f, 0.62f, 1f),
                Shader.TileMode.CLAMP
            )
            val sx = 0.68f + rng.nextFloat() * 0.68f
            val sy = 0.68f + rng.nextFloat() * 0.68f
            canvas.save()
            canvas.translate(cx, cy)
            canvas.rotate(rng.nextFloat() * 180f)
            canvas.scale(sx, sy)
            canvas.translate(-cx, -cy)
            canvas.drawCircle(cx, cy, r, bigPaint)
            canvas.restore()
        }

        // 2) Fine crisp dark micro-specks (solid anti-aliased dots so HD/H.264 preserves them cleanly)
        val fineCount = (10 + k * 62f).roundToInt()
        val finePaint = Paint(Paint.ANTI_ALIAS_FLAG).apply { style = Paint.Style.FILL }
        for (i in 0 until fineCount) {
            val cx = rng.nextFloat() * w
            val cy = rng.nextFloat() * h
            val r = ((1.2f + rng.nextFloat() * 1.9f) * unit).coerceAtLeast(1.1f)
            val alpha = ((118f + rng.nextFloat() * 112f) * (0.52f + 0.48f * k)).roundToInt().coerceIn(75, 236)
            val shade = 10 + rng.nextInt(18)
            finePaint.color = Color.argb(alpha, shade, shade - 1, shade - 2)
            canvas.drawCircle(cx, cy, r, finePaint)
        }

        // 3) Fine short curved charcoal lint / hair fibers
        val hairCount = (1 + (k * 6.5f).roundToInt()).coerceAtLeast(if (k >= 0.08f) 1 else 0)
        if (hairCount > 0) {
            val hairPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
                style = Paint.Style.STROKE
                strokeCap = Paint.Cap.ROUND
            }
            val path = Path()
            for (i in 0 until hairCount) {
                val x0 = rng.nextFloat() * w
                val y0 = rng.nextFloat() * h
                val len = (18f + rng.nextFloat() * 36f) * unit
                val angle = rng.nextFloat() * (2.0 * PI)
                val x2 = x0 + (cos(angle) * len).toFloat()
                val y2 = y0 + (sin(angle) * len).toFloat()
                val bend = (rng.nextFloat() - 0.5f) * len * 0.85f
                val mx = (x0 + x2) * 0.5f - (sin(angle) * bend).toFloat()
                val my = (y0 + y2) * 0.5f + (cos(angle) * bend).toFloat()

                val alpha = ((132f + rng.nextFloat() * 102f) * (0.55f + 0.45f * k)).roundToInt().coerceIn(90, 238)
                hairPaint.color = Color.argb(alpha, 16, 14, 12)
                hairPaint.strokeWidth = ((1.15f + rng.nextFloat() * 1.15f) * unit).coerceAtLeast(1.15f)

                path.reset()
                path.moveTo(x0, y0)
                path.quadTo(mx, my, x2, y2)
                canvas.drawPath(path, hairPaint)
            }
        }
    }

    /**
     * Restrained projector lamp/shutter exposure breathing aligned with desktop multi-harmonic curve.
     */
    private fun drawBrightnessFlicker(
        canvas: Canvas,
        w: Int,
        h: Int,
        intensity: Float,
        frameIndex: Int,
        videoTimeSec: Float?
    ) {
        val k = intensity.coerceIn(0f, 1f)
        val tSec = videoTimeSec?.toDouble() ?: 0.08
        val wave = 0.055 * sin(2.0 * PI * 3.1 * tSec) +
            0.035 * sin(2.0 * PI * 7.3 * tSec + 1.1) +
            0.022 * cos(2.0 * PI * 13.7 * tSec + 2.4)
        val jitter = if (videoTimeSec != null) {
            val jRng = Random(mixFrameSeed(frameIndex, (tSec * 1000.0).roundToLong()) xor 0x51A7L)
            (jRng.nextDouble() - 0.5) * 0.024
        } else {
            0.0
        }
        val delta = ((wave + jitter) * k).toFloat().coerceIn(-0.16f, 0.16f)
        val alpha = (abs(delta) * 255f * 1.45f).roundToInt().coerceIn(0, 62)
        if (alpha <= 0) return

        val paint = Paint().apply {
            style = Paint.Style.FILL
            color = if (delta >= 0f) {
                Color.argb(alpha, 255, 250, 240)
            } else {
                Color.argb(alpha, 0, 0, 0)
            }
        }
        canvas.drawRect(0f, 0f, w.toFloat(), h.toFloat(), paint)
    }

    /**
     * Draws authentic aged-film vertical gate scratches (persistent drifting continuous & dashed lines,
     * transient flashes) plus curled / S-curve fine filaments scaled proportionally to frame short edge.
     */
    private fun drawFilmScratches(
        canvas: Canvas,
        w: Int,
        h: Int,
        intensity: Float,
        frameIndex: Int,
        timeMs: Long
    ) {
        val k = intensity.coerceIn(0f, 1f)
        val unit = (min(w, h) / 1000f).coerceAtLeast(0.45f)
        val wf = w.toFloat()
        val hf = h.toFloat()

        val scratchPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            style = Paint.Style.STROKE
            strokeCap = Paint.Cap.ROUND
        }
        val path = Path()

        // 1) Persistent multi-frame drifting vertical gate scratches (live ~6 frames, drift horizontally)
        val trackCount = (1 + (k * 3.8f).roundToInt()).coerceIn(1, 5)
        for (slot in 0 until trackCount) {
            val burstLen = 5 + (slot % 3) * 2 // 5, 7, 9 frames per burst
            val burstId = (frameIndex + slot * 3) / burstLen
            val inBurst = (frameIndex + slot * 3) % burstLen
            val burstRng = Random(mixFrameSeed(burstId * 17 + slot * 97, slot.toLong() * 313L))

            // Randomly appear / disappear across bursts (first track mostly visible for immediate feedback)
            val appearProb = if (slot == 0) 0.85f else (0.35f + 0.55f * k)
            if (burstRng.nextFloat() > appearProb) continue

            val baseX = (0.06f + burstRng.nextFloat() * 0.88f) * wf
            val driftPerFrame = (burstRng.nextFloat() - 0.5f) * 9.0f * unit
            val tiltPx = (burstRng.nextFloat() - 0.5f) * hf * 0.036f // slight organic angle (~±2°)
            val isDashed = burstRng.nextFloat() < 0.48f
            val baseStroke = ((1.25f + burstRng.nextFloat() * 1.95f) * unit * (0.75f + 0.35f * k)).coerceAtLeast(1.15f)

            val frameRng = Random(mixFrameSeed(frameIndex + slot * 41, timeMs + slot * 19L))
            val microJitter = (frameRng.nextFloat() - 0.5f) * 3.2f * unit
            val xTop = baseX + driftPerFrame * inBurst + microJitter
            val xBot = xTop + tiltPx

            val alpha = ((92f + burstRng.nextFloat() * 115f) * (0.55f + 0.45f * k)).roundToInt().coerceIn(65, 228)
            val shade = 12 + burstRng.nextInt(26)
            scratchPaint.color = Color.argb(alpha, shade, shade - 1, shade - 2)
            scratchPaint.strokeWidth = baseStroke

            if (!isDashed) {
                // Full-height continuous slightly wobbling vertical scratch
                val segs = 6
                path.reset()
                path.moveTo(xTop, -hf * 0.02f)
                for (s in 1..segs) {
                    val frac = s.toFloat() / segs
                    val yy = frac * hf * 1.02f
                    val wob = (frameRng.nextFloat() - 0.5f) * 2.4f * unit
                    val xx = xTop + (xBot - xTop) * frac + wob
                    path.lineTo(xx, yy)
                }
                canvas.drawPath(path, scratchPaint)
            } else {
                // Broken / dashed vertical scratch segments
                var yCur = burstRng.nextFloat() * hf * 0.18f
                while (yCur < hf) {
                    val segLen = hf * (0.10f + frameRng.nextFloat() * 0.24f)
                    val yEnd = min(hf, yCur + segLen)
                    val f1 = yCur / hf
                    val f2 = yEnd / hf
                    val wob1 = (frameRng.nextFloat() - 0.5f) * 2.0f * unit
                    val wob2 = (frameRng.nextFloat() - 0.5f) * 2.0f * unit
                    canvas.drawLine(
                        xTop + (xBot - xTop) * f1 + wob1,
                        yCur,
                        xTop + (xBot - xTop) * f2 + wob2,
                        yEnd,
                        scratchPaint
                    )
                    yCur = yEnd + hf * (0.06f + frameRng.nextFloat() * 0.18f)
                }
            }
        }

        // 2) Transient single-frame short broken vertical micro-scratches
        val flashRng = Random(mixFrameSeed(frameIndex, timeMs) xor 0x4F1BBCDCL)
        val flashCount = (k * 3.5f).roundToInt()
        for (i in 0 until flashCount) {
            val x0 = (0.04f + flashRng.nextFloat() * 0.92f) * wf
            val y0 = flashRng.nextFloat() * hf * 0.85f
            val len = hf * (0.08f + flashRng.nextFloat() * 0.28f)
            val dx = (flashRng.nextFloat() - 0.5f) * len * 0.06f
            val alpha = ((80f + flashRng.nextFloat() * 110f) * (0.50f + 0.50f * k)).roundToInt().coerceIn(55, 210)
            scratchPaint.color = Color.argb(alpha, 18, 16, 15)
            scratchPaint.strokeWidth = ((1.0f + flashRng.nextFloat() * 1.4f) * unit).coerceAtLeast(1.0f)
            canvas.drawLine(x0, y0, x0 + dx, (y0 + len).coerceAtMost(hf), scratchPaint)
        }

        // 3) Curled / S-curve fine filaments & hair-like threads (scaled to frame resolution)
        val filCount = (1 + (k * 4.8f).roundToInt()).coerceAtLeast(if (k >= 0.08f) 1 else 0)
        for (i in 0 until filCount) {
            val x0 = (0.05f + flashRng.nextFloat() * 0.90f) * wf
            val y0 = (0.05f + flashRng.nextFloat() * 0.90f) * hf
            val len = (36f + flashRng.nextFloat() * 78f) * unit
            val angle = flashRng.nextFloat() * (2.0 * PI)
            val cosA = cos(angle).toFloat()
            val sinA = sin(angle).toFloat()
            val x3 = x0 + cosA * len
            val y3 = y0 + sinA * len

            // S-curve or deep C-curl control points
            val bend1 = (flashRng.nextFloat() - 0.5f) * len * 1.15f
            val bend2 = (flashRng.nextFloat() - 0.5f) * len * 1.15f
            val cx1 = x0 + cosA * (len * 0.33f) - sinA * bend1
            val cy1 = y0 + sinA * (len * 0.33f) + cosA * bend1
            val cx2 = x0 + cosA * (len * 0.68f) - sinA * bend2
            val cy2 = y0 + sinA * (len * 0.68f) + cosA * bend2

            val alpha = ((118f + flashRng.nextFloat() * 110f) * (0.55f + 0.45f * k)).roundToInt().coerceIn(85, 232)
            scratchPaint.color = Color.argb(alpha, 15, 13, 12)
            scratchPaint.strokeWidth = ((1.15f + flashRng.nextFloat() * 1.25f) * unit).coerceAtLeast(1.15f)

            path.reset()
            path.moveTo(x0, y0)
            path.cubicTo(cx1, cy1, cx2, cy2, x3, y3)
            canvas.drawPath(path, scratchPaint)
        }
    }

    private fun scaleShift(px: Int, ratio: Float): Int {
        if (px == 0) return 0
        val s = (px * ratio).roundToInt()
        return if (s == 0) (if (px > 0) 1 else -1) else s
    }

    private fun scaleRgb(c: Int, f: Float): Int {
        val r = (((c shr 16) and 0xFF) * f).roundToInt().coerceIn(0, 255)
        val g = (((c shr 8) and 0xFF) * f).roundToInt().coerceIn(0, 255)
        val b = ((c and 0xFF) * f).roundToInt().coerceIn(0, 255)
        return (0xFF shl 24) or (r shl 16) or (g shl 8) or b
    }

    private fun buildChannelLut(
        brightness: Float,
        contrast: Float,
        gamma: Float,
        blackLift: Float,
        highlightRolloff: Float,
        shadowShift: Float,
        highlightShift: Float
    ): IntArray {
        val lut = IntArray(256)
        val invGamma = 1.0f / gamma.coerceIn(0.25f, 4.0f)
        val y0 = blackLift.coerceIn(0f, 0.25f)
        val y1 = (1.0f - highlightRolloff * 0.45f).coerceIn(y0 + 0.1f, 1.0f)

        for (i in 0..255) {
            var v = i / 255.0f
            // EQ: contrast around 0.5 + brightness + gamma
            v = ((v - 0.5f) * contrast + 0.5f + brightness).coerceIn(0f, 1f)
            if (abs(gamma - 1f) > 1e-4f) {
                v = v.pow(invGamma)
            }
            // Master curve: black lift + smooth highlight shoulder roll-off
            if (blackLift > 1e-4f || highlightRolloff > 1e-4f) {
                val shoulder = if (v > 0.5f && highlightRolloff > 1e-4f) {
                    val t = (v - 0.5f) * 2f
                    v - highlightRolloff * 0.22f * t * t
                } else {
                    v
                }
                v = (y0 + shoulder * (y1 - y0)).coerceIn(0f, 1f)
            }
            // Split toning: shadow shift centered near 0.25, highlight shift centered near 0.75
            if (abs(shadowShift) > 1e-4f || abs(highlightShift) > 1e-4f) {
                val sw = (1f - v) * (1f - v) * v * 4f
                val hw = v * v * (1f - v) * 4f
                v = (v + shadowShift * sw + highlightShift * hw).coerceIn(0f, 1f)
            }
            lut[i] = (v * 255f).roundToInt().coerceIn(0, 255)
        }
        return lut
    }

    private fun applyBloom(
        canvas: Canvas,
        pixels: IntArray,
        w: Int,
        h: Int,
        threshold: Int,
        sigma: Float,
        opacity: Float
    ) {
        val bw = max(32, w / 4)
        val bh = max(32, h / 4)
        val smallPix = IntArray(bw * bh)
        val denom = (255 - threshold).coerceAtLeast(1).toFloat()

        for (y in 0 until bh) {
            val sy = min(h - 1, y * 4) * w
            val row = y * bw
            for (x in 0 until bw) {
                val c = pixels[sy + min(w - 1, x * 4)]
                val r = (c shr 16) and 0xFF
                val g = (c shr 8) and 0xFF
                val b = c and 0xFF
                val nr = if (r > threshold) (((r - threshold) / denom) * 255f).roundToInt().coerceIn(0, 255) else 0
                val ng = if (g > threshold) (((g - threshold) / denom) * 255f).roundToInt().coerceIn(0, 255) else 0
                val nb = if (b > threshold) (((b - threshold) / denom) * 255f).roundToInt().coerceIn(0, 255) else 0
                smallPix[row + x] = (0xFF shl 24) or (nr shl 16) or (ng shl 8) or nb
            }
        }

        val radius = max(1, (sigma / 3.5f).roundToInt().coerceIn(1, 16))
        boxBlurHorizontal(smallPix, bw, bh, radius)
        boxBlurVertical(smallPix, bw, bh, radius)
        boxBlurHorizontal(smallPix, bw, bh, radius)
        boxBlurVertical(smallPix, bw, bh, radius)

        val glowSmall = Bitmap.createBitmap(smallPix, bw, bh, Bitmap.Config.ARGB_8888)
        val glowFull = Bitmap.createScaledBitmap(glowSmall, w, h, true)
        glowSmall.recycle()

        val paint = Paint(Paint.FILTER_BITMAP_FLAG).apply {
            alpha = (opacity * 255f).roundToInt().coerceIn(0, 255)
            xfermode = PorterDuffXfermode(PorterDuff.Mode.SCREEN)
        }
        canvas.drawBitmap(glowFull, 0f, 0f, paint)
        glowFull.recycle()
    }

    private fun boxBlurHorizontal(pix: IntArray, w: Int, h: Int, r: Int) {
        val div = 2 * r + 1
        val line = IntArray(w)
        for (y in 0 until h) {
            val row = y * w
            var sr = 0; var sg = 0; var sb = 0
            for (i in -r..r) {
                val c = pix[row + i.coerceIn(0, w - 1)]
                sr += (c shr 16) and 0xFF
                sg += (c shr 8) and 0xFF
                sb += c and 0xFF
            }
            for (x in 0 until w) {
                line[x] = (0xFF shl 24) or ((sr / div) shl 16) or ((sg / div) shl 8) or (sb / div)
                val outC = pix[row + (x - r).coerceIn(0, w - 1)]
                val inC = pix[row + (x + r + 1).coerceIn(0, w - 1)]
                sr += ((inC shr 16) and 0xFF) - ((outC shr 16) and 0xFF)
                sg += ((inC shr 8) and 0xFF) - ((outC shr 8) and 0xFF)
                sb += (inC and 0xFF) - (outC and 0xFF)
            }
            System.arraycopy(line, 0, pix, row, w)
        }
    }

    private fun boxBlurVertical(pix: IntArray, w: Int, h: Int, r: Int) {
        val div = 2 * r + 1
        val col = IntArray(h)
        for (x in 0 until w) {
            var sr = 0; var sg = 0; var sb = 0
            for (i in -r..r) {
                val c = pix[i.coerceIn(0, h - 1) * w + x]
                sr += (c shr 16) and 0xFF
                sg += (c shr 8) and 0xFF
                sb += c and 0xFF
            }
            for (y in 0 until h) {
                col[y] = (0xFF shl 24) or ((sr / div) shl 16) or ((sg / div) shl 8) or (sb / div)
                val outC = pix[(y - r).coerceIn(0, h - 1) * w + x]
                val inC = pix[(y + r + 1).coerceIn(0, h - 1) * w + x]
                sr += ((inC shr 16) and 0xFF) - ((outC shr 16) and 0xFF)
                sg += ((inC shr 8) and 0xFF) - ((outC shr 8) and 0xFF)
                sb += (inC and 0xFF) - (outC and 0xFF)
            }
            for (y in 0 until h) pix[y * w + x] = col[y]
        }
    }

    private fun drawCustomText(canvas: Canvas, w: Int, h: Int, p: FilterParams) {
        val text = p.customTextContent.trim()
        if (text.isEmpty()) return

        val hScale = h / 1080f
        val fontSize = max(12f, h * (p.customTextSize / 1080f))
        val parsedColor = try {
            Color.parseColor(p.customTextColor.trim())
        } catch (_: IllegalArgumentException) {
            Color.WHITE
        }
        val isAsciiOnly = text.all { it.code <= 127 }
        val tf = if (isAsciiOnly) Typeface.MONOSPACE else Typeface.DEFAULT_BOLD

        val fillPaint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = parsedColor
            textSize = fontSize
            typeface = Typeface.create(tf, Typeface.BOLD)
            if (p.customTextShadow) {
                val sh = max(1.5f, 2.2f * hScale)
                setShadowLayer(sh * 1.4f, sh, sh, Color.argb(195, 0, 0, 0))
            }
        }
        val fm = fillPaint.fontMetrics
        val tw = fillPaint.measureText(text)
        val th = fm.descent - fm.ascent

        val marginX = w * 0.045f
        val marginY = h * 0.050f
        val ox = w * (p.customTextOffsetX / 1920f)
        val oy = h * (p.customTextOffsetY / 1080f)

        val x = when (p.customTextPosition) {
            "top_left", "bottom_left" -> marginX + ox
            "top_right", "bottom_right" -> w - tw - marginX + ox
            else -> (w - tw) / 2f + ox
        }
        val topY = when (p.customTextPosition) {
            "top_left", "top_right" -> marginY + oy
            "bottom_left", "bottom_right" -> h - th - marginY + oy
            else -> (h - th) / 2f + oy
        }
        val baseline = topY - fm.ascent

        if (p.customTextBorder > 0) {
            val strokePaint = Paint(fillPaint).apply {
                style = Paint.Style.STROKE
                strokeWidth = max(1.5f, p.customTextBorder * 1.8f * hScale)
                strokeJoin = Paint.Join.ROUND
                color = Color.argb(225, 0, 0, 0)
                clearShadowLayer()
            }
            canvas.drawText(text, x, baseline, strokePaint)
        }
        canvas.drawText(text, x, baseline, fillPaint)
    }

    private fun drawDateStamp(canvas: Canvas, w: Int, h: Int, text: String) {
        val display = text.replace("'", "’")
        val fontSize = max(14f, h * 0.042f)
        val paint = Paint(Paint.ANTI_ALIAS_FLAG).apply {
            color = Color.argb(235, 0xFF, 0x7A, 0x1A)
            textSize = fontSize
            typeface = Typeface.create(Typeface.MONOSPACE, Typeface.BOLD)
            setShadowLayer(4f, 2f, 2f, Color.argb(190, 0x7A, 0x20, 0x00))
        }
        val fm = paint.fontMetrics
        val tw = paint.measureText(display)
        val x = w - tw - w * 0.045f
        val baseline = h - h * 0.055f - fm.descent
        canvas.drawText(display, x, baseline, paint)
    }
}
