package com.lofistudio.android.model

import android.net.Uri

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
    val exported: Boolean = false
) {
    val isModified: Boolean
        get() = params != baselineParams

    val presetLabel: String
        get() = presetKey?.let { Presets.BY_KEY[it]?.shortLabel } ?: "自定义"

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
