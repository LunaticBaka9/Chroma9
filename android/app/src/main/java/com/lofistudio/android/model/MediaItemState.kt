package com.lofistudio.android.model

import android.net.Uri

/** Complete undo/redo snapshot for one media item (or global template). */
data class EditSnapshot(
    val params: FilterParams,
    val presetKey: String?,
    val segmentedMode: Boolean,
    val segments: List<TimelineSegment>,
    val selectedSegmentId: String?
)

data class MediaItemState(
    val id: String,
    val uri: Uri,
    val displayName: String,
    val isVideo: Boolean,
    val width: Int,
    val height: Int,
    val durationMs: Long = 0L,
    val params: FilterParams,
    val baselineParams: FilterParams,
    val presetKey: String? = null,
    val timestampMs: Long = 0L,
    val exported: Boolean = false,
    val segmentedMode: Boolean = false,
    val segments: List<TimelineSegment> = emptyList(),
    val selectedSegmentId: String? = null,
    val undoStack: List<EditSnapshot> = emptyList(),
    val redoStack: List<EditSnapshot> = emptyList()
) {
    fun toEditSnapshot(): EditSnapshot = EditSnapshot(
        params = params,
        presetKey = presetKey,
        segmentedMode = segmentedMode,
        segments = segments,
        selectedSegmentId = selectedSegmentId
    )

    val canUndo: Boolean
        get() = undoStack.isNotEmpty()

    val canRedo: Boolean
        get() = redoStack.isNotEmpty()

    val selectedSegment: TimelineSegment?
        get() = if (isVideo && segmentedMode) {
            segments.firstOrNull { it.id == selectedSegmentId }
        } else null

    /** Parameters displayed and edited in the control panel (selected segment in segmented mode, or global). */
    val activeEditParams: FilterParams
        get() = selectedSegment?.params ?: params

    val activeEditPresetKey: String?
        get() = if (isVideo && segmentedMode) selectedSegment?.presetKey else presetKey

    /** Parameters applied to render a video frame at timeMs (uncovered gap = untouched original). */
    fun resolveParamsAt(timeMs: Long): FilterParams {
        if (!isVideo || !segmentedMode) return params
        return TimelineSegment.resolveAt(segments, timeMs)?.params ?: FilterParams()
    }

    val isModified: Boolean
        get() = (isVideo && segmentedMode) || params != baselineParams

    val presetLabel: String
        get() = if (isVideo && segmentedMode) {
            "分段×${segments.size}"
        } else {
            presetKey?.let { Presets.BY_KEY[it]?.shortLabel } ?: "自定义"
        }

    val statusTag: String
        get() = buildString {
            if (exported) append("✓已导 ")
            if (isModified) {
                append("●已调·")
                append(presetLabel)
            } else {
                append(presetLabel)
            }
        }
}
