package com.lofistudio.android.viewmodel

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.lofistudio.android.engine.LoFiBitmapEngine
import com.lofistudio.android.engine.MediaStoreExporter
import com.lofistudio.android.model.EditSnapshot
import com.lofistudio.android.model.FilterParams
import com.lofistudio.android.model.MediaItemState
import com.lofistudio.android.model.Presets
import com.lofistudio.android.model.TimelineSegment
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.FileOutputStream
import java.util.UUID

enum class CompareMode(val label: String) {
    SPLIT_WIPE("分屏"),
    SIDE_BY_SIDE("双屏"),
    EFFECT_ONLY("成品")
}

enum class ControlTab(val label: String) {
    TONE_COLOR("影调色彩"),
    RETRO_FX("复古视效"),
    CUSTOM_TEXT("自由文字")
}

data class StudioUiState(
    val mediaItems: List<MediaItemState> = emptyList(),
    val activeItemId: String? = null,
    val originalBitmap: Bitmap? = null,
    val processedBitmap: Bitmap? = null,
    val compareMode: CompareMode = CompareMode.SPLIT_WIPE,
    val bypassEnabled: Boolean = false,
    val selectedTab: ControlTab = ControlTab.TONE_COLOR,
    val isRenderingPreview: Boolean = false,
    val renderBadgeText: String = "等待导入素材",
    val isExporting: Boolean = false,
    val exportProgress: Float = 0f,
    val exportStatusText: String = "",
    val statusMessage: String = "点击顶部「+ 导入」选择图片或视频，或载入示例图体验实时调色",
    val globalTemplateParams: FilterParams = FilterParams(),
    val globalTemplateKey: String? = "neutral",
    val globalUndoStack: List<EditSnapshot> = emptyList(),
    val globalRedoStack: List<EditSnapshot> = emptyList(),
    val hasPendingHistory: Boolean = false
) {
    val activeItem: MediaItemState?
        get() = mediaItems.firstOrNull { it.id == activeItemId }

    val activeParams: FilterParams
        get() = activeItem?.activeEditParams ?: globalTemplateParams

    val activePresetKey: String?
        get() = activeItem?.activeEditPresetKey ?: globalTemplateKey

    val canUndo: Boolean
        get() = (activeItem?.canUndo ?: globalUndoStack.isNotEmpty()) || hasPendingHistory

    val canRedo: Boolean
        get() = activeItem?.canRedo ?: globalRedoStack.isNotEmpty()
}

class StudioViewModel : ViewModel() {

    companion object {
        private const val MAX_HISTORY_DEPTH = 40
        private const val HISTORY_COALESCE_MS = 400L
    }

    private val _uiState = MutableStateFlow(StudioUiState())
    val uiState: StateFlow<StudioUiState> = _uiState.asStateFlow()

    private var renderJob: Job? = null
    private var decodeJob: Job? = null
    private var exportJob: Job? = null
    private var historyCommitJob: Job? = null
    private var pendingBeforeSnapshot: EditSnapshot? = null
    private var pendingTargetItemId: String? = null

    private fun currentSnapshotOf(st: StudioUiState, itemId: String? = st.activeItemId): EditSnapshot {
        val item = itemId?.let { id -> st.mediaItems.firstOrNull { it.id == id } }
        return item?.toEditSnapshot() ?: EditSnapshot(
            params = st.globalTemplateParams,
            presetKey = st.globalTemplateKey,
            segmentedMode = false,
            segments = emptyList(),
            selectedSegmentId = null
        )
    }

    private fun pushSnapshot(
        st: StudioUiState,
        before: EditSnapshot,
        targetItemId: String? = st.activeItemId
    ): StudioUiState {
        val after = currentSnapshotOf(st, targetItemId)
        if (before == after) return st.copy(hasPendingHistory = false)
        return if (targetItemId != null) {
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == targetItemId) {
                        val nextUndo = (item.undoStack + before).takeLast(MAX_HISTORY_DEPTH)
                        item.copy(undoStack = nextUndo, redoStack = emptyList())
                    } else item
                },
                hasPendingHistory = false
            )
        } else {
            val nextUndo = (st.globalUndoStack + before).takeLast(MAX_HISTORY_DEPTH)
            st.copy(
                globalUndoStack = nextUndo,
                globalRedoStack = emptyList(),
                hasPendingHistory = false
            )
        }
    }

    /** Captures the pre-drag snapshot once at the start of a continuous edit and schedules a 400ms coalesced commit. */
    private fun capturePendingBeforeIfNeeded() {
        val st = _uiState.value
        if (pendingBeforeSnapshot == null || pendingTargetItemId != st.activeItemId) {
            if (pendingBeforeSnapshot != null) {
                commitPendingHistory()
            }
            val fresh = _uiState.value
            pendingBeforeSnapshot = currentSnapshotOf(fresh, fresh.activeItemId)
            pendingTargetItemId = fresh.activeItemId
        }
    }

    private fun scheduleHistoryCommit() {
        historyCommitJob?.cancel()
        historyCommitJob = viewModelScope.launch {
            delay(HISTORY_COALESCE_MS)
            commitPendingHistory()
        }
    }

    /** Flushes any pending continuous slider/timeline drag into a single Undo entry immediately. */
    fun commitPendingHistory() {
        historyCommitJob?.cancel()
        historyCommitJob = null
        val before = pendingBeforeSnapshot ?: run {
            if (_uiState.value.hasPendingHistory) {
                _uiState.update { it.copy(hasPendingHistory = false) }
            }
            return
        }
        val targetId = pendingTargetItemId
        pendingBeforeSnapshot = null
        pendingTargetItemId = null
        _uiState.update { st -> pushSnapshot(st, before, targetId) }
    }

    fun undo() {
        commitPendingHistory()
        val st = _uiState.value
        val activeId = st.activeItemId
        if (activeId != null) {
            val active = st.activeItem ?: return
            if (active.undoStack.isEmpty()) return
            val prev = active.undoStack.last()
            val current = active.toEditSnapshot()
            val nextUndo = active.undoStack.dropLast(1)
            val nextRedo = (active.redoStack + current).takeLast(MAX_HISTORY_DEPTH)
            _uiState.update { s ->
                s.copy(
                    mediaItems = s.mediaItems.map { item ->
                        if (item.id == activeId) {
                            item.copy(
                                params = prev.params,
                                presetKey = prev.presetKey,
                                segmentedMode = prev.segmentedMode,
                                segments = prev.segments,
                                selectedSegmentId = prev.selectedSegmentId,
                                exported = false,
                                undoStack = nextUndo,
                                redoStack = nextRedo
                            )
                        } else item
                    },
                    hasPendingHistory = false,
                    statusMessage = "已撤销（剩余可撤销 ${nextUndo.size} 步）"
                )
            }
            schedulePreviewRender(debounceMs = 0L)
        } else {
            if (st.globalUndoStack.isEmpty()) return
            val prev = st.globalUndoStack.last()
            val current = currentSnapshotOf(st, null)
            val nextUndo = st.globalUndoStack.dropLast(1)
            val nextRedo = (st.globalRedoStack + current).takeLast(MAX_HISTORY_DEPTH)
            _uiState.update { s ->
                s.copy(
                    globalTemplateParams = prev.params,
                    globalTemplateKey = prev.presetKey,
                    globalUndoStack = nextUndo,
                    globalRedoStack = nextRedo,
                    hasPendingHistory = false,
                    statusMessage = "已撤销（剩余可撤销 ${nextUndo.size} 步）"
                )
            }
        }
    }

    fun redo() {
        commitPendingHistory()
        val st = _uiState.value
        val activeId = st.activeItemId
        if (activeId != null) {
            val active = st.activeItem ?: return
            if (active.redoStack.isEmpty()) return
            val next = active.redoStack.last()
            val current = active.toEditSnapshot()
            val nextRedo = active.redoStack.dropLast(1)
            val nextUndo = (active.undoStack + current).takeLast(MAX_HISTORY_DEPTH)
            _uiState.update { s ->
                s.copy(
                    mediaItems = s.mediaItems.map { item ->
                        if (item.id == activeId) {
                            item.copy(
                                params = next.params,
                                presetKey = next.presetKey,
                                segmentedMode = next.segmentedMode,
                                segments = next.segments,
                                selectedSegmentId = next.selectedSegmentId,
                                exported = false,
                                undoStack = nextUndo,
                                redoStack = nextRedo
                            )
                        } else item
                    },
                    hasPendingHistory = false,
                    statusMessage = "已重做（剩余可重做 ${nextRedo.size} 步）"
                )
            }
            schedulePreviewRender(debounceMs = 0L)
        } else {
            if (st.globalRedoStack.isEmpty()) return
            val next = st.globalRedoStack.last()
            val current = currentSnapshotOf(st, null)
            val nextRedo = st.globalRedoStack.dropLast(1)
            val nextUndo = (st.globalUndoStack + current).takeLast(MAX_HISTORY_DEPTH)
            _uiState.update { s ->
                s.copy(
                    globalTemplateParams = next.params,
                    globalTemplateKey = next.presetKey,
                    globalUndoStack = nextUndo,
                    globalRedoStack = nextRedo,
                    hasPendingHistory = false,
                    statusMessage = "已重做（剩余可重做 ${nextRedo.size} 步）"
                )
            }
        }
    }

    fun importUris(context: Context, uris: List<Uri>) {
        if (uris.isEmpty()) return
        val appCtx = context.applicationContext
        viewModelScope.launch {
            _uiState.update { it.copy(statusMessage = "正在导入 ${uris.size} 条素材...") }
            val existingByUri = _uiState.value.mediaItems.associateBy { it.uri.toString() }
            val added = mutableListOf<MediaItemState>()
            val baseTemplate = _uiState.value.globalTemplateParams
            val baseKey = _uiState.value.globalTemplateKey

            for (uri in uris) {
                val keyStr = uri.toString()
                if (existingByUri.containsKey(keyStr)) continue
                val probed = runCatching { MediaStoreExporter.probeUri(appCtx, uri) }.getOrNull() ?: continue
                added += MediaItemState(
                    id = UUID.randomUUID().toString(),
                    uri = uri,
                    displayName = probed.displayName,
                    isVideo = probed.isVideo,
                    width = probed.width,
                    height = probed.height,
                    durationMs = probed.durationMs,
                    params = baseTemplate,
                    baselineParams = baseTemplate,
                    presetKey = baseKey
                )
            }

            if (added.isEmpty()) {
                _uiState.update { it.copy(statusMessage = "所选素材已在列表中或无法读取") }
                return@launch
            }

            val firstNewId = added.first().id
            _uiState.update { st ->
                val merged = st.mediaItems + added
                val targetId = st.activeItemId ?: firstNewId
                st.copy(
                    mediaItems = merged,
                    activeItemId = if (st.activeItemId == null) firstNewId else targetId,
                    statusMessage = "已导入 ${added.size} 条素材（共 ${merged.size} 条），每条独立保存调色参数"
                )
            }
            val selectId = _uiState.value.activeItemId ?: firstNewId
            loadPreviewForItem(appCtx, selectId)
        }
    }

    /**
     * Extracts the bundled demo sample (`assets/demo_sample.jpg`) into cache and imports it,
     * allowing immediate real-time grading, FX, custom text, and gallery export testing.
     */
    fun loadDemoSample(context: Context) {
        val appCtx = context.applicationContext
        viewModelScope.launch {
            val (demoFile, sampleW, sampleH) = withContext(Dispatchers.IO) {
                val file = File(appCtx.cacheDir, "lofi_demo_sample.jpg")
                appCtx.assets.open("demo_sample.jpg").use { input ->
                    FileOutputStream(file).use { output -> input.copyTo(output) }
                }
                val opts = BitmapFactory.Options().apply { inJustDecodeBounds = true }
                BitmapFactory.decodeFile(file.absolutePath, opts)
                Triple(
                    file,
                    opts.outWidth.coerceAtLeast(2),
                    opts.outHeight.coerceAtLeast(2)
                )
            }
            val demoUri = Uri.fromFile(demoFile)
            val existing = _uiState.value.mediaItems.firstOrNull { it.uri == demoUri }
            if (existing != null) {
                selectItem(appCtx, existing.id)
                return@launch
            }
            val baseTemplate = _uiState.value.globalTemplateParams
            val baseKey = _uiState.value.globalTemplateKey
            val item = MediaItemState(
                id = UUID.randomUUID().toString(),
                uri = demoUri,
                displayName = "demo_sample.jpg",
                isVideo = false,
                width = sampleW,
                height = sampleH,
                params = baseTemplate,
                baselineParams = baseTemplate,
                presetKey = baseKey
            )
            _uiState.update { st ->
                st.copy(
                    mediaItems = st.mediaItems + item,
                    activeItemId = item.id,
                    statusMessage = "已载入内置示例图，可自由测试预设、特效、自由文字与相册导出"
                )
            }
            loadPreviewForItem(appCtx, item.id)
        }
    }

    fun selectItem(context: Context, itemId: String) {
        if (_uiState.value.activeItemId == itemId && _uiState.value.originalBitmap != null) return
        commitPendingHistory()
        _uiState.update { it.copy(activeItemId = itemId) }
        loadPreviewForItem(context.applicationContext, itemId)
    }

    fun removeItem(context: Context, itemId: String) {
        val st = _uiState.value
        val remaining = st.mediaItems.filterNot { it.id == itemId }
        val nextActive = when {
            remaining.isEmpty() -> null
            st.activeItemId == itemId -> remaining.first().id
            else -> st.activeItemId
        }
        _uiState.update {
            it.copy(
                mediaItems = remaining,
                activeItemId = nextActive,
                originalBitmap = if (nextActive == null) null else it.originalBitmap,
                processedBitmap = if (nextActive == null) null else it.processedBitmap,
                renderBadgeText = if (nextActive == null) "等待导入素材" else it.renderBadgeText,
                statusMessage = if (remaining.isEmpty()) "素材列表已清空" else "已移除素材，剩余 ${remaining.size} 条"
            )
        }
        if (nextActive != null && nextActive != st.activeItemId) {
            loadPreviewForItem(context.applicationContext, nextActive)
        }
    }

    fun resetCurrentItem() {
        commitPendingHistory()
        val before = currentSnapshotOf(_uiState.value)
        val active = _uiState.value.activeItem
        if (active == null) {
            _uiState.update { st ->
                pushSnapshot(
                    st.copy(
                        globalTemplateParams = FilterParams(),
                        globalTemplateKey = "neutral",
                        statusMessage = "已重置默认参数"
                    ),
                    before,
                    null
                )
            }
            return
        }
        _uiState.update { st ->
            val updated = st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        item.copy(
                            params = FilterParams(),
                            baselineParams = FilterParams(),
                            presetKey = "neutral",
                            segmentedMode = false,
                            segments = emptyList(),
                            selectedSegmentId = null
                        )
                    } else item
                },
                bypassEnabled = false,
                statusMessage = "已将「${active.displayName}」重置为原片默认"
            )
            pushSnapshot(updated, before, active.id)
        }
        schedulePreviewRender(debounceMs = 0L)
    }

    fun applyPreset(presetKey: String) {
        val template = Presets.BY_KEY[presetKey] ?: return
        commitPendingHistory()
        val before = currentSnapshotOf(_uiState.value)
        val activeId = _uiState.value.activeItemId
        if (activeId == null) {
            _uiState.update { st ->
                pushSnapshot(
                    st.copy(
                        globalTemplateParams = template.params,
                        globalTemplateKey = template.key,
                        statusMessage = "已预设模板「${template.shortLabel}」，导入素材后将自动应用"
                    ),
                    before,
                    null
                )
            }
            return
        }
        _uiState.update { st ->
            val updated = st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == activeId) {
                        val baseItemParams = item.activeEditParams
                        // Preserve user's custom text layer unless resetting to neutral
                        val nextParams = if (presetKey == "neutral") {
                            template.params
                        } else {
                            template.params.copy(
                                customTextEnabled = baseItemParams.customTextEnabled,
                                customTextContent = baseItemParams.customTextContent,
                                customTextPosition = baseItemParams.customTextPosition,
                                customTextOffsetX = baseItemParams.customTextOffsetX,
                                customTextOffsetY = baseItemParams.customTextOffsetY,
                                customTextSize = baseItemParams.customTextSize,
                                customTextColor = baseItemParams.customTextColor,
                                customTextBorder = baseItemParams.customTextBorder,
                                customTextShadow = baseItemParams.customTextShadow,
                                customTextStart = baseItemParams.customTextStart,
                                customTextEnd = baseItemParams.customTextEnd
                            )
                        }
                        if (item.isVideo && item.segmentedMode && item.selectedSegmentId != null) {
                            item.copy(
                                segments = item.segments.map { seg ->
                                    if (seg.id == item.selectedSegmentId) {
                                        seg.copy(
                                            params = nextParams,
                                            presetKey = template.key,
                                            label = template.shortLabel,
                                            colorArgb = Presets.colorArgbForPreset(template.key)
                                        )
                                    } else seg
                                }
                            )
                        } else {
                            item.copy(
                                params = nextParams,
                                presetKey = template.key
                            )
                        }
                    } else item
                },
                bypassEnabled = false,
                statusMessage = "已套用「${template.shortLabel}」"
            )
            pushSnapshot(updated, before, activeId)
        }
        schedulePreviewRender(debounceMs = 0L)
    }

    fun applyCurrentToAll() {
        val active = _uiState.value.activeItem ?: return
        _uiState.update { st ->
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    item.copy(params = active.params, presetKey = active.presetKey)
                },
                statusMessage = "已将「${active.displayName}」的参数铺底到全部 ${st.mediaItems.size} 条素材"
            )
        }
    }

    fun updateParams(debounceMs: Long = 120L, transform: (FilterParams) -> FilterParams) {
        val isDiscrete = debounceMs == 0L
        var discreteBefore: EditSnapshot? = null
        if (isDiscrete) {
            commitPendingHistory()
            discreteBefore = currentSnapshotOf(_uiState.value)
        } else {
            capturePendingBeforeIfNeeded()
        }

        val activeId = _uiState.value.activeItemId
        if (activeId == null) {
            _uiState.update { st ->
                val updated = st.copy(
                    globalTemplateParams = transform(st.globalTemplateParams).clamped(),
                    globalTemplateKey = null,
                    hasPendingHistory = !isDiscrete
                )
                if (isDiscrete && discreteBefore != null) {
                    pushSnapshot(updated, discreteBefore, null)
                } else {
                    updated
                }
            }
            if (!isDiscrete) scheduleHistoryCommit()
            return
        }
        _uiState.update { st ->
            val updated = st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == activeId) {
                        if (item.isVideo && item.segmentedMode && item.selectedSegmentId != null) {
                            item.copy(
                                segments = item.segments.map { seg ->
                                    if (seg.id == item.selectedSegmentId) {
                                        seg.copy(
                                            params = transform(seg.params).clamped(),
                                            presetKey = null,
                                            label = "自定义",
                                            colorArgb = Presets.colorArgbForPreset(null)
                                        )
                                    } else seg
                                }
                            )
                        } else {
                            item.copy(
                                params = transform(item.params).clamped(),
                                presetKey = null
                            )
                        }
                    } else item
                },
                hasPendingHistory = !isDiscrete
            )
            if (isDiscrete && discreteBefore != null) {
                pushSnapshot(updated, discreteBefore, activeId)
            } else {
                updated
            }
        }
        if (!isDiscrete) scheduleHistoryCommit()
        schedulePreviewRender(debounceMs = debounceMs)
    }

    fun applyQuickCustomText(text: String) {
        updateParams(debounceMs = 0L) { p ->
            p.copy(
                customTextEnabled = true,
                customTextContent = text
            )
        }
        _uiState.update { it.copy(statusMessage = "已填入快捷文字并自动开启自定义文字层") }
    }

    fun setCompareMode(mode: CompareMode) {
        _uiState.update { st ->
            st.copy(
                compareMode = mode,
                bypassEnabled = false,
                statusMessage = "已切换到「${mode.label}」预览模式"
            )
        }
    }

    fun toggleBypass() {
        _uiState.update { st ->
            val next = !st.bypassEnabled
            st.copy(
                bypassEnabled = next,
                statusMessage = if (next) "已开启基准直出对照（可继续调参或切换视图）" else "已退出基准直出，恢复效果预览"
            )
        }
    }

    fun selectTab(tab: ControlTab) {
        _uiState.update { it.copy(selectedTab = tab) }
    }

    fun seekVideo(context: Context, timestampMs: Long) {
        val active = _uiState.value.activeItem ?: return
        if (!active.isVideo) return
        val clamped = timestampMs.coerceIn(0L, active.durationMs.coerceAtLeast(0L))
        _uiState.update { st ->
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        val hitSeg = if (item.segmentedMode) TimelineSegment.resolveAt(item.segments, clamped) else null
                        item.copy(
                            timestampMs = clamped,
                            selectedSegmentId = hitSeg?.id ?: item.selectedSegmentId
                        )
                    } else item
                }
            )
        }
        loadPreviewForItem(context.applicationContext, active.id)
    }

    // ------------------------------------------------------------------
    // Premiere-Style Segmented Video Filter Timeline Actions
    // ------------------------------------------------------------------
    fun toggleSegmentedMode(enabled: Boolean) {
        val active = _uiState.value.activeItem ?: return
        if (!active.isVideo) return
        commitPendingHistory()
        val before = currentSnapshotOf(_uiState.value, active.id)
        val dur = active.durationMs.coerceAtLeast(TimelineSegment.MIN_DURATION_MS)
        _uiState.update { st ->
            val updated = st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        val nextSegs = if (enabled && item.segments.isEmpty()) {
                            listOf(
                                TimelineSegment(
                                    startMs = 0L,
                                    endMs = dur,
                                    params = item.params,
                                    presetKey = item.presetKey
                                )
                            )
                        } else item.segments
                        val nextSel = if (enabled) {
                            item.selectedSegmentId ?: nextSegs.firstOrNull()?.id
                        } else item.selectedSegmentId
                        item.copy(
                            segmentedMode = enabled,
                            segments = nextSegs,
                            selectedSegmentId = nextSel
                        )
                    } else item
                },
                statusMessage = if (enabled) {
                    "已开启精确分段滤镜：拖动左右边缘裁剪区间，点「✂ 剪切」拆分多段滤镜"
                } else {
                    "已切回全局模式：滤镜作用于整段视频 (0%~100%)"
                }
            )
            pushSnapshot(updated, before, active.id)
        }
        schedulePreviewRender(debounceMs = 0L)
    }

    fun selectSegment(context: Context, segId: String) {
        val active = _uiState.value.activeItem ?: return
        val seg = active.segments.firstOrNull { it.id == segId } ?: return
        val needSeek = active.timestampMs < seg.startMs || active.timestampMs > seg.endMs
        val nextTs = if (needSeek) ((seg.startMs + seg.endMs) / 2L) else active.timestampMs
        _uiState.update { st ->
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        item.copy(selectedSegmentId = segId, timestampMs = nextTs)
                    } else item
                }
            )
        }
        if (needSeek) {
            loadPreviewForItem(context.applicationContext, active.id)
        } else {
            schedulePreviewRender(debounceMs = 0L)
        }
    }

    fun trimSegment(segId: String, rawStartMs: Long, rawEndMs: Long) {
        val active = _uiState.value.activeItem ?: return
        val dur = active.durationMs.coerceAtLeast(TimelineSegment.MIN_DURATION_MS)
        val seg = active.segments.firstOrNull { it.id == segId } ?: return
        val others = active.segments.filter { it.id != segId }.sortedBy { it.startMs }
        var leftBound = 0L
        var rightBound = dur
        for (o in others) {
            if (o.endMs <= seg.startMs) leftBound = maxOf(leftBound, o.endMs)
            if (o.startMs >= seg.endMs) rightBound = minOf(rightBound, o.startMs)
        }
        val clampedStart = rawStartMs.coerceIn(leftBound, (rawEndMs - TimelineSegment.MIN_DURATION_MS).coerceAtLeast(leftBound))
        val clampedEnd = rawEndMs.coerceIn((clampedStart + TimelineSegment.MIN_DURATION_MS).coerceAtMost(rightBound), rightBound)
        if (clampedEnd - clampedStart < TimelineSegment.MIN_DURATION_MS) return

        capturePendingBeforeIfNeeded()
        _uiState.update { st ->
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        item.copy(
                            segments = item.segments.map { s ->
                                if (s.id == segId) s.copy(startMs = clampedStart, endMs = clampedEnd) else s
                            }.sortedBy { it.startMs }
                        )
                    } else item
                },
                hasPendingHistory = true
            )
        }
        scheduleHistoryCommit()
        schedulePreviewRender(debounceMs = 80L)
    }

    fun moveSegment(segId: String, rawNewStartMs: Long) {
        val active = _uiState.value.activeItem ?: return
        val dur = active.durationMs.coerceAtLeast(TimelineSegment.MIN_DURATION_MS)
        val seg = active.segments.firstOrNull { it.id == segId } ?: return
        val span = (seg.endMs - seg.startMs).coerceAtLeast(TimelineSegment.MIN_DURATION_MS)
        val others = active.segments.filter { it.id != segId }.sortedBy { it.startMs }
        var leftBound = 0L
        var rightBound = dur
        for (o in others) {
            if (o.endMs <= seg.startMs) leftBound = maxOf(leftBound, o.endMs)
            if (o.startMs >= seg.endMs) rightBound = minOf(rightBound, o.startMs)
        }
        val maxStart = (rightBound - span).coerceAtLeast(leftBound)
        val clampedStart = rawNewStartMs.coerceIn(leftBound, maxStart)
        val clampedEnd = (clampedStart + span).coerceAtMost(rightBound)

        capturePendingBeforeIfNeeded()
        _uiState.update { st ->
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        item.copy(
                            segments = item.segments.map { s ->
                                if (s.id == segId) s.copy(startMs = clampedStart, endMs = clampedEnd) else s
                            }.sortedBy { it.startMs }
                        )
                    } else item
                },
                hasPendingHistory = true
            )
        }
        scheduleHistoryCommit()
        schedulePreviewRender(debounceMs = 80L)
    }

    fun splitSegmentAtPlayhead() {
        val active = _uiState.value.activeItem ?: return
        if (!active.isVideo || !active.segmentedMode) return
        val ph = active.timestampMs
        val hit = TimelineSegment.resolveAt(active.segments, ph)
        if (hit == null) {
            _uiState.update { it.copy(statusMessage = "当前播放头处没有可剪切的滤镜分段") }
            return
        }
        if (ph - hit.startMs < TimelineSegment.MIN_DURATION_MS || hit.endMs - ph < TimelineSegment.MIN_DURATION_MS) {
            _uiState.update { it.copy(statusMessage = "播放头太靠近分段边缘，每段至少需保留 0.2 秒") }
            return
        }
        commitPendingHistory()
        val before = currentSnapshotOf(_uiState.value, active.id)
        val left = hit.copy(endMs = ph)
        val right = TimelineSegment(
            startMs = ph,
            endMs = hit.endMs,
            params = hit.params,
            presetKey = hit.presetKey,
            label = hit.label,
            colorArgb = hit.colorArgb
        )
        _uiState.update { st ->
            val updated = st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        val updatedSegs = item.segments
                            .flatMap { if (it.id == hit.id) listOf(left, right) else listOf(it) }
                            .sortedBy { it.startMs }
                        item.copy(segments = updatedSegs, selectedSegmentId = right.id)
                    } else item
                },
                statusMessage = "已在 ${"%.1f".format(ph / 1000f)}s 处剪切分段，现可单独切换右侧分段预设"
            )
            pushSnapshot(updated, before, active.id)
        }
        schedulePreviewRender(debounceMs = 0L)
    }

    fun addSegmentAtPlayhead() {
        val active = _uiState.value.activeItem ?: return
        if (!active.isVideo || !active.segmentedMode) return
        val dur = active.durationMs.coerceAtLeast(TimelineSegment.MIN_DURATION_MS)
        val ph = active.timestampMs.coerceIn(0L, dur)
        if (TimelineSegment.resolveAt(active.segments, ph) != null) {
            _uiState.update { it.copy(statusMessage = "当前播放头位置已有分段，请移到空白区间再补段") }
            return
        }
        var leftBound = 0L
        var rightBound = dur
        for (s in active.segments) {
            if (s.endMs <= ph) leftBound = maxOf(leftBound, s.endMs)
            if (s.startMs >= ph) rightBound = minOf(rightBound, s.startMs)
        }
        if (rightBound - leftBound < TimelineSegment.MIN_DURATION_MS) {
            _uiState.update { it.copy(statusMessage = "空白区间过窄，无法新增分段") }
            return
        }
        commitPendingHistory()
        val before = currentSnapshotOf(_uiState.value, active.id)
        val newSeg = TimelineSegment(
            startMs = leftBound,
            endMs = rightBound,
            params = active.activeEditParams,
            presetKey = active.activeEditPresetKey
        )
        _uiState.update { st ->
            val updated = st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        item.copy(
                            segments = (item.segments + newSeg).sortedBy { it.startMs },
                            selectedSegmentId = newSeg.id
                        )
                    } else item
                },
                statusMessage = "已补充新滤镜分段 (${"%.1f".format(leftBound / 1000f)}s ~ ${"%.1f".format(rightBound / 1000f)}s)"
            )
            pushSnapshot(updated, before, active.id)
        }
        schedulePreviewRender(debounceMs = 0L)
    }

    fun deleteSelectedSegment() {
        val active = _uiState.value.activeItem ?: return
        val selId = active.selectedSegmentId ?: return
        if (!active.isVideo || !active.segmentedMode) return
        commitPendingHistory()
        val before = currentSnapshotOf(_uiState.value, active.id)
        _uiState.update { st ->
            val updated = st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        val rem = item.segments.filterNot { it.id == selId }
                        item.copy(segments = rem, selectedSegmentId = rem.firstOrNull()?.id)
                    } else item
                },
                statusMessage = "已删除选中分段（空白区间将保留原片）"
            )
            pushSnapshot(updated, before, active.id)
        }
        schedulePreviewRender(debounceMs = 0L)
    }

    fun exportCurrentItem(context: Context) {
        val item = _uiState.value.activeItem
        if (item == null) {
            _uiState.update { it.copy(statusMessage = "请先导入至少一条素材再导出") }
            return
        }
        if (_uiState.value.isExporting) return

        val appCtx = context.applicationContext
        exportJob = viewModelScope.launch {
            _uiState.update {
                it.copy(
                    isExporting = true,
                    exportProgress = 0.02f,
                    exportStatusText = "准备导出 ${item.displayName}..."
                )
            }
            try {
                val res = MediaStoreExporter.exportMediaItem(appCtx, item) { pct, msg ->
                    _uiState.update {
                        it.copy(
                            exportProgress = pct,
                            exportStatusText = msg
                        )
                    }
                }
                res.onSuccess { outName ->
                    val folder = if (item.isVideo) "Movies/LoFiStudio" else "Pictures/LoFiStudio"
                    _uiState.update { st ->
                        st.copy(
                            isExporting = false,
                            exportProgress = 1f,
                            exportStatusText = "",
                            mediaItems = st.mediaItems.map { m ->
                                if (m.id == item.id) m.copy(exported = true) else m
                            },
                            statusMessage = "导出成功：$folder/$outName"
                        )
                    }
                }.onFailure { err ->
                    _uiState.update {
                        it.copy(
                            isExporting = false,
                            exportStatusText = "",
                            statusMessage = "导出失败：${err.message ?: err.javaClass.simpleName}"
                        )
                    }
                }
            } catch (_: CancellationException) {
                _uiState.update {
                    it.copy(
                        isExporting = false,
                        exportStatusText = "",
                        statusMessage = "已取消导出任务"
                    )
                }
            }
        }
    }

    fun cancelExport() {
        exportJob?.cancel()
        exportJob = null
    }

    private fun loadPreviewForItem(appCtx: Context, itemId: String) {
        decodeJob?.cancel()
        decodeJob = viewModelScope.launch {
            val item = _uiState.value.mediaItems.firstOrNull { it.id == itemId } ?: return@launch
            _uiState.update { it.copy(isRenderingPreview = true, renderBadgeText = "正在解码预览帧...") }
            val bmp = MediaStoreExporter.decodePreviewBitmap(
                context = appCtx,
                uri = item.uri,
                isVideo = item.isVideo,
                timestampMs = item.timestampMs,
                maxEdge = 960
            )
            if (bmp == null) {
                _uiState.update {
                    it.copy(
                        isRenderingPreview = false,
                        renderBadgeText = "解码失败",
                        statusMessage = "无法解码 ${item.displayName}，请检查文件权限或格式"
                    )
                }
                return@launch
            }
            _uiState.update {
                it.copy(
                    originalBitmap = bmp,
                    processedBitmap = bmp
                )
            }
            schedulePreviewRender(debounceMs = 0L)
        }
    }

    private fun schedulePreviewRender(debounceMs: Long) {
        renderJob?.cancel()
        renderJob = viewModelScope.launch {
            if (debounceMs > 0L) delay(debounceMs)
            val st = _uiState.value
            val orig = st.originalBitmap ?: return@launch
            val item = st.activeItem ?: return@launch

            _uiState.update { it.copy(isRenderingPreview = true) }
            val effectiveParams = item.resolveParamsAt(item.timestampMs)
            val previewFrameIdx = if (item.isVideo) (item.timestampMs / 40L).toInt() else 0
            val result = withContext(Dispatchers.Default) {
                LoFiBitmapEngine.render(
                    source = orig,
                    rawParams = effectiveParams,
                    srcFullWidth = item.width,
                    srcFullHeight = item.height,
                    frameIndex = previewFrameIdx,
                    videoTimeSec = if (item.isVideo) item.timestampMs / 1000f else null,
                    isVideoExport = false
                )
            }
            val nodeCount = result.activeNodes.size
            val badge = if (nodeCount == 0) {
                "⚡ ${result.elapsedMs} ms · 原片"
            } else {
                "⚡ ${result.elapsedMs} ms · $nodeCount 节点"
            }
            _uiState.update {
                it.copy(
                    processedBitmap = result.bitmap,
                    isRenderingPreview = false,
                    renderBadgeText = badge
                )
            }
        }
    }
}
