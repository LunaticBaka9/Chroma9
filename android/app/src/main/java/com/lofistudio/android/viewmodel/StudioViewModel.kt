package com.lofistudio.android.viewmodel

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Shader
import android.net.Uri
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.lofistudio.android.engine.LoFiBitmapEngine
import com.lofistudio.android.engine.MediaStoreExporter
import com.lofistudio.android.model.FilterParams
import com.lofistudio.android.model.MediaItemState
import com.lofistudio.android.model.Presets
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
    val globalTemplateKey: String? = "neutral"
) {
    val activeItem: MediaItemState?
        get() = mediaItems.firstOrNull { it.id == activeItemId }

    val activeParams: FilterParams
        get() = activeItem?.params ?: globalTemplateParams

    val activePresetKey: String?
        get() = activeItem?.presetKey ?: globalTemplateKey
}

class StudioViewModel : ViewModel() {

    private val _uiState = MutableStateFlow(StudioUiState())
    val uiState: StateFlow<StudioUiState> = _uiState.asStateFlow()

    private var renderJob: Job? = null
    private var decodeJob: Job? = null
    private var exportJob: Job? = null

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
     * Generates a rich synthetic Neo-Retro night-street sample JPEG into cache and imports it,
     * allowing immediate testing even when the gallery is empty.
     */
    fun loadDemoSample(context: Context) {
        val appCtx = context.applicationContext
        viewModelScope.launch {
            val demoFile = withContext(Dispatchers.IO) {
                val file = File(appCtx.cacheDir, "lofi_demo_nightwalk.jpg")
                if (!file.exists()) {
                    val bmp = createDemoSceneBitmap(1280, 800)
                    FileOutputStream(file).use { bmp.compress(Bitmap.CompressFormat.JPEG, 92, it) }
                    bmp.recycle()
                }
                file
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
                displayName = "night_walk_demo.jpg",
                isVideo = false,
                width = 1280,
                height = 800,
                params = baseTemplate,
                baselineParams = baseTemplate,
                presetKey = baseKey
            )
            _uiState.update { st ->
                st.copy(
                    mediaItems = st.mediaItems + item,
                    activeItemId = item.id,
                    statusMessage = "已载入内置夜景测试样本，可自由测试预设、特效、自由文字与相册导出"
                )
            }
            loadPreviewForItem(appCtx, item.id)
        }
    }

    fun selectItem(context: Context, itemId: String) {
        if (_uiState.value.activeItemId == itemId && _uiState.value.originalBitmap != null) return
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
        val active = _uiState.value.activeItem
        if (active == null) {
            _uiState.update {
                it.copy(
                    globalTemplateParams = FilterParams(),
                    globalTemplateKey = "neutral",
                    statusMessage = "已重置默认参数"
                )
            }
            return
        }
        _uiState.update { st ->
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == active.id) {
                        item.copy(
                            params = FilterParams(),
                            baselineParams = FilterParams(),
                            presetKey = "neutral"
                        )
                    } else item
                },
                bypassEnabled = false,
                statusMessage = "已将「${active.displayName}」重置为原片默认"
            )
        }
        schedulePreviewRender(debounceMs = 0L)
    }

    fun applyPreset(presetKey: String) {
        val template = Presets.BY_KEY[presetKey] ?: return
        val activeId = _uiState.value.activeItemId
        if (activeId == null) {
            _uiState.update {
                it.copy(
                    globalTemplateParams = template.params,
                    globalTemplateKey = template.key,
                    statusMessage = "已预设模板「${template.shortLabel}」，导入素材后将自动应用"
                )
            }
            return
        }
        _uiState.update { st ->
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == activeId) {
                        // Preserve user's custom text layer unless resetting to neutral
                        val nextParams = if (presetKey == "neutral") {
                            template.params
                        } else {
                            template.params.copy(
                                customTextEnabled = item.params.customTextEnabled,
                                customTextContent = item.params.customTextContent,
                                customTextPosition = item.params.customTextPosition,
                                customTextOffsetX = item.params.customTextOffsetX,
                                customTextOffsetY = item.params.customTextOffsetY,
                                customTextSize = item.params.customTextSize,
                                customTextColor = item.params.customTextColor,
                                customTextBorder = item.params.customTextBorder,
                                customTextShadow = item.params.customTextShadow,
                                customTextStart = item.params.customTextStart,
                                customTextEnd = item.params.customTextEnd
                            )
                        }
                        item.copy(
                            params = nextParams,
                            presetKey = template.key
                        )
                    } else item
                },
                bypassEnabled = false,
                statusMessage = "已为当前素材套用「${template.shortLabel}」"
            )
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
        val activeId = _uiState.value.activeItemId
        if (activeId == null) {
            _uiState.update { st ->
                st.copy(
                    globalTemplateParams = transform(st.globalTemplateParams).clamped(),
                    globalTemplateKey = null
                )
            }
            return
        }
        _uiState.update { st ->
            st.copy(
                mediaItems = st.mediaItems.map { item ->
                    if (item.id == activeId) {
                        item.copy(params = transform(item.params).clamped())
                    } else item
                }
            )
        }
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
        _uiState.update { it.copy(compareMode = mode) }
    }

    fun toggleBypass() {
        _uiState.update { st ->
            val next = !st.bypassEnabled
            st.copy(
                bypassEnabled = next,
                statusMessage = if (next) "已开启基准直出对照（临时旁路所有调色与特效）" else "已恢复实时效果预览"
            )
        }
        schedulePreviewRender(debounceMs = 0L)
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
                    if (item.id == active.id) item.copy(timestampMs = clamped) else item
                }
            )
        }
        loadPreviewForItem(context.applicationContext, active.id)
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

            if (st.bypassEnabled) {
                _uiState.update {
                    it.copy(
                        processedBitmap = orig,
                        isRenderingPreview = false,
                        renderBadgeText = "基准直出对照 · 已旁路滤镜"
                    )
                }
                return@launch
            }

            _uiState.update { it.copy(isRenderingPreview = true) }
            val result = withContext(Dispatchers.Default) {
                LoFiBitmapEngine.render(
                    source = orig,
                    rawParams = item.params,
                    srcFullWidth = item.width,
                    srcFullHeight = item.height,
                    frameIndex = 0,
                    videoTimeSec = if (item.isVideo) item.timestampMs / 1000f else null,
                    isVideoExport = false
                )
            }
            val nodeCount = result.activeNodes.size
            val badge = if (nodeCount == 0) {
                "⚡ ${result.elapsedMs} ms · 原片直通"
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

    private fun createDemoSceneBitmap(w: Int, h: Int): Bitmap {
        val bmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888)
        val c = Canvas(bmp)
        val skyPaint = Paint().apply {
            shader = LinearGradient(
                0f, 0f, 0f, h * 0.65f,
                intArrayOf(Color.rgb(18, 28, 48), Color.rgb(34, 62, 84), Color.rgb(110, 74, 82)),
                floatArrayOf(0f, 0.65f, 1f),
                Shader.TileMode.CLAMP
            )
        }
        c.drawRect(0f, 0f, w.toFloat(), h.toFloat(), skyPaint)

        // Wet street reflection gradient
        val roadPaint = Paint().apply {
            shader = LinearGradient(
                0f, h * 0.62f, 0f, h.toFloat(),
                intArrayOf(Color.rgb(24, 28, 36), Color.rgb(14, 18, 26)),
                null,
                Shader.TileMode.CLAMP
            )
        }
        c.drawRect(0f, h * 0.62f, w.toFloat(), h.toFloat(), roadPaint)

        // City silhouettes
        val bldgPaint = Paint().apply { color = Color.rgb(16, 20, 28) }
        c.drawRect(40f, h * 0.25f, 240f, h * 0.65f, bldgPaint)
        c.drawRect(270f, h * 0.18f, 510f, h * 0.65f, bldgPaint)
        c.drawRect(560f, h * 0.30f, 780f, h * 0.65f, bldgPaint)
        c.drawRect(820f, h * 0.20f, 1080f, h * 0.65f, bldgPaint)
        c.drawRect(1110f, h * 0.28f, 1250f, h * 0.65f, bldgPaint)

        // Neon signs & streetlamps for Bloom / Color Split Testing
        val neonPaint = Paint(Paint.ANTI_ALIAS_FLAG)
        neonPaint.color = Color.rgb(255, 92, 68)
        c.drawRoundRect(310f, h * 0.28f, 470f, h * 0.36f, 12f, 12f, neonPaint)
        neonPaint.color = Color.rgb(72, 236, 212)
        c.drawRoundRect(855f, h * 0.30f, 1035f, h * 0.39f, 12f, 12f, neonPaint)
        neonPaint.color = Color.rgb(255, 224, 150)
        c.drawCircle(665f, h * 0.42f, 34f, neonPaint)
        neonPaint.color = Color.rgb(255, 248, 232)
        c.drawCircle(665f, h * 0.42f, 16f, neonPaint)

        // Reflections on wet street
        neonPaint.color = Color.argb(115, 255, 92, 68)
        c.drawRoundRect(320f, h * 0.69f, 455f, h * 0.86f, 18f, 18f, neonPaint)
        neonPaint.color = Color.argb(115, 72, 236, 212)
        c.drawRoundRect(870f, h * 0.68f, 1020f, h * 0.88f, 18f, 18f, neonPaint)
        neonPaint.color = Color.argb(120, 255, 216, 130)
        c.drawOval(610f, h * 0.70f, 720f, h * 0.90f, neonPaint)

        // Foliage green patch (tests green->cyan shift)
        neonPaint.color = Color.rgb(42, 138, 86)
        c.drawCircle(155f, h * 0.58f, 75f, neonPaint)
        c.drawCircle(225f, h * 0.61f, 60f, neonPaint)

        return bmp
    }
}
