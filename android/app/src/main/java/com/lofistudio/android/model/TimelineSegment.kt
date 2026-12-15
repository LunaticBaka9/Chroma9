package com.lofistudio.android.model

import java.util.UUID

/**
 * Premiere-style video filter clip segment covering [startMs, endMs].
 */
data class TimelineSegment(
    val id: String = UUID.randomUUID().toString(),
    val startMs: Long,
    val endMs: Long,
    val params: FilterParams,
    val presetKey: String? = null,
    val label: String = Presets.shortLabelForPreset(presetKey),
    val colorArgb: Long = Presets.colorArgbForPreset(presetKey)
) {
    companion object {
        const val MIN_DURATION_MS: Long = 200L

        fun resolveAt(segments: List<TimelineSegment>, timestampMs: Long): TimelineSegment? {
            if (segments.isEmpty()) return null
            val ordered = segments.sortedBy { it.startMs }
            ordered.forEachIndexed { idx, seg ->
                val isLast = idx == ordered.lastIndex
                if (timestampMs >= seg.startMs && timestampMs < seg.endMs) return seg
                if (isLast && timestampMs == seg.endMs && seg.endMs > seg.startMs) return seg
            }
            return null
        }
    }
}
