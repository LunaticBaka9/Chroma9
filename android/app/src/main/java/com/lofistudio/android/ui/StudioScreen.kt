package com.lofistudio.android.ui

import android.content.res.Configuration
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Redo
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Tune
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lofistudio.android.model.Presets
import com.lofistudio.android.ui.components.ControlPanel
import com.lofistudio.android.ui.components.FullscreenPreviewDialog
import com.lofistudio.android.ui.components.PremiereTimelineTrack
import com.lofistudio.android.ui.components.PreviewStage
import com.lofistudio.android.ui.components.TopMediaStrip
import com.lofistudio.android.ui.theme.LoFiColors
import com.lofistudio.android.viewmodel.StudioViewModel

private enum class FloatingPanelState {
    COLLAPSED,
    HALF,
    EXPANDED
}

@Composable
fun StudioScreen(
    viewModel: StudioViewModel,
    onImportClick: () -> Unit
) {
    val state by viewModel.uiState.collectAsState()
    val context = LocalContext.current
    val isLandscape = LocalConfiguration.current.orientation == Configuration.ORIENTATION_LANDSCAPE
    var isFullscreenPreview by remember { mutableStateOf(false) }
    var panelState by remember { mutableStateOf(FloatingPanelState.HALF) }

    val activeItem = state.activeItem

    Box(
        modifier = Modifier
            .fillMaxSize()
            .background(LoFiColors.BgRoot)
            .statusBarsPadding()
            .navigationBarsPadding()
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            // Top bar + horizontally scrollable per-item media strip
            TopMediaStrip(
                mediaItems = state.mediaItems,
                activeItemId = state.activeItemId,
                isExporting = state.isExporting,
                onImportClick = onImportClick,
                onExportClick = { viewModel.exportCurrentItem(context) },
                onSelectItem = { viewModel.selectItem(context, it) },
                onResetCurrent = { viewModel.resetCurrentItem() },
                onRemoveItem = { viewModel.removeItem(context, it) },
                onApplyToAll = { viewModel.applyCurrentToAll() }
            )

            HorizontalDivider(color = LoFiColors.Border, thickness = 1.dp)

            // Main stage: full-bleed PreviewStage backdrop + translucent Floating Control Panel overlay
            BoxWithConstraints(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
            ) {
                val availH = maxHeight
                val availW = maxWidth
                val isVideoWithPr = activeItem?.isVideo == true && activeItem.durationMs > 0L

                val targetPortraitPanelH = when (panelState) {
                    FloatingPanelState.COLLAPSED -> 56.dp
                    FloatingPanelState.HALF -> {
                        val baseFrac = if (isVideoWithPr && activeItem?.segmentedMode == true) 0.54f else 0.46f
                        (availH * baseFrac).coerceIn(250.dp, (availH - 130.dp).coerceAtLeast(250.dp))
                    }
                    FloatingPanelState.EXPANDED -> {
                        (availH * 0.76f).coerceIn(340.dp, (availH - 56.dp).coerceAtLeast(340.dp))
                    }
                }
                val animatedPortraitPanelH by animateDpAsState(
                    targetValue = targetPortraitPanelH,
                    animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
                    label = "floatingPanelHeight"
                )

                // Keep preview centered in clear area when collapsed/half, and let expanded card float over lower preview
                val targetPreviewBottomPad = if (isLandscape) {
                    0.dp
                } else {
                    when (panelState) {
                        FloatingPanelState.COLLAPSED -> 68.dp
                        FloatingPanelState.HALF -> targetPortraitPanelH + 10.dp
                        FloatingPanelState.EXPANDED -> (availH * 0.28f)
                    }
                }
                val animatedPreviewBottomPad by animateDpAsState(
                    targetValue = targetPreviewBottomPad,
                    animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
                    label = "previewBottomPad"
                )

                val targetLandscapePanelW = if (panelState == FloatingPanelState.COLLAPSED) {
                    0.dp
                } else {
                    (availW * 0.43f).coerceIn(310.dp, 400.dp)
                }
                val animatedLandscapePanelW by animateDpAsState(
                    targetValue = targetLandscapePanelW,
                    animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
                    label = "floatingPanelWidth"
                )
                val animatedPreviewEndPad by animateDpAsState(
                    targetValue = if (isLandscape && panelState != FloatingPanelState.COLLAPSED) {
                        targetLandscapePanelW * 0.75f
                    } else {
                        0.dp
                    },
                    animationSpec = spring(stiffness = Spring.StiffnessMediumLow),
                    label = "previewEndPad"
                )

                // Layer 0: Full-bleed Preview Stage
                PreviewStage(
                    activeItem = activeItem,
                    originalBitmap = state.originalBitmap,
                    processedBitmap = state.processedBitmap,
                    compareMode = state.compareMode,
                    bypassEnabled = state.bypassEnabled,
                    renderBadgeText = state.renderBadgeText,
                    onCompareModeChange = { viewModel.setCompareMode(it) },
                    onToggleBypass = { viewModel.toggleBypass() },
                    onSeekVideo = { viewModel.seekVideo(context, it) },
                    onImportClick = onImportClick,
                    onLoadDemoClick = { viewModel.loadDemoSample(context) },
                    onOpenFullscreen = {
                        if (activeItem != null && state.originalBitmap != null) {
                            isFullscreenPreview = true
                        }
                    },
                    bottomContentPadding = animatedPreviewBottomPad,
                    endContentPadding = animatedPreviewEndPad,
                    showVideoScrubber = false,
                    modifier = Modifier.fillMaxSize()
                )

                // Layer 1: Translucent Floating Control Panel
                if (isLandscape) {
                    if (panelState == FloatingPanelState.COLLAPSED) {
                        Surface(
                            onClick = { panelState = FloatingPanelState.HALF },
                            shape = RoundedCornerShape(22.dp),
                            color = Color(0xDC131822),
                            border = BorderStroke(1.dp, LoFiColors.AccentTeal.copy(alpha = 0.7f)),
                            shadowElevation = 10.dp,
                            modifier = Modifier
                                .align(Alignment.CenterEnd)
                                .padding(end = 10.dp)
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.ChevronLeft,
                                    contentDescription = "展开调色面板",
                                    tint = LoFiColors.AccentTeal,
                                    modifier = Modifier.size(18.dp)
                                )
                                Spacer(Modifier.width(4.dp))
                                Text(
                                    text = "调色面板",
                                    color = LoFiColors.TextPrimary,
                                    fontSize = 12.sp,
                                    fontWeight = FontWeight.SemiBold
                                )
                            }
                        }
                    } else {
                        Surface(
                            shape = RoundedCornerShape(20.dp),
                            color = Color(0xDC131822),
                            border = BorderStroke(1.dp, Color(0xFF2D374B)),
                            shadowElevation = 14.dp,
                            modifier = Modifier
                                .align(Alignment.CenterEnd)
                                .padding(8.dp)
                                .width(animatedLandscapePanelW)
                                .fillMaxHeight()
                                .pointerInput(Unit) { detectTapGestures { } }
                        ) {
                            Column(modifier = Modifier.fillMaxSize()) {
                                Row(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(horizontal = 10.dp, vertical = 6.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Icon(
                                        imageVector = Icons.Default.Tune,
                                        contentDescription = null,
                                        tint = LoFiColors.AccentTeal,
                                        modifier = Modifier.size(14.dp)
                                    )
                                    Spacer(Modifier.width(6.dp))
                                    Text(
                                        text = floatingPanelTitle(activeItem, state.activePresetKey),
                                        color = LoFiColors.TextPrimary,
                                        fontSize = 12.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.weight(1f)
                                    )
                                    UndoRedoButtonPair(
                                        canUndo = state.canUndo,
                                        canRedo = state.canRedo,
                                        onUndo = { viewModel.undo() },
                                        onRedo = { viewModel.redo() }
                                    )
                                    Spacer(Modifier.width(6.dp))
                                    PanelChipButton(
                                        label = "收起",
                                        icon = Icons.Default.ChevronRight,
                                        onClick = { panelState = FloatingPanelState.COLLAPSED }
                                    )
                                }

                                if (activeItem != null && activeItem.isVideo && activeItem.durationMs > 0L) {
                                    Box(modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)) {
                                        PremiereTimelineTrack(
                                            activeItem = activeItem,
                                            onToggleSegmentedMode = { viewModel.toggleSegmentedMode(it) },
                                            onSeekPlayhead = { viewModel.seekVideo(context, it) },
                                            onSelectSegment = { viewModel.selectSegment(context, it) },
                                            onTrimSegment = { id, s, e -> viewModel.trimSegment(id, s, e) },
                                            onMoveSegment = { id, s -> viewModel.moveSegment(id, s) },
                                            onSplitAtPlayhead = { viewModel.splitSegmentAtPlayhead() },
                                            onAddAtPlayhead = { viewModel.addSegmentAtPlayhead() },
                                            onDeleteSelected = { viewModel.deleteSelectedSegment() },
                                            onSegmentDragFinished = { viewModel.commitPendingHistory() }
                                        )
                                    }
                                }

                                ControlPanel(
                                    params = state.activeParams,
                                    activePresetKey = state.activePresetKey,
                                    selectedTab = state.selectedTab,
                                    onApplyPreset = { viewModel.applyPreset(it) },
                                    onSelectTab = { viewModel.selectTab(it) },
                                    onUpdateParams = { debounce, fn -> viewModel.updateParams(debounce, fn) },
                                    onQuickCustomText = { viewModel.applyQuickCustomText(it) },
                                    onCommitHistory = { viewModel.commitPendingHistory() },
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .weight(1f)
                                )
                            }
                        }
                    }
                } else {
                    // Portrait bottom floating translucent card / collapsed capsule
                    Surface(
                        shape = RoundedCornerShape(
                            if (panelState == FloatingPanelState.COLLAPSED) 26.dp else 22.dp
                        ),
                        color = Color(0xDC131822),
                        border = BorderStroke(
                            1.dp,
                            if (panelState == FloatingPanelState.COLLAPSED) {
                                LoFiColors.AccentTeal.copy(alpha = 0.55f)
                            } else {
                                Color(0xFF2D374B)
                            }
                        ),
                        shadowElevation = 14.dp,
                        modifier = Modifier
                            .align(Alignment.BottomCenter)
                            .fillMaxWidth()
                            .padding(horizontal = 8.dp, vertical = 6.dp)
                            .height(animatedPortraitPanelH)
                            .pointerInput(Unit) { detectTapGestures { } }
                    ) {
                        if (panelState == FloatingPanelState.COLLAPSED) {
                            // Sleek floating capsule: quick expand button + one-tap presets
                            Row(
                                modifier = Modifier
                                    .fillMaxSize()
                                    .padding(horizontal = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Surface(
                                    onClick = { panelState = FloatingPanelState.HALF },
                                    shape = RoundedCornerShape(16.dp),
                                    color = LoFiColors.AccentTeal.copy(alpha = 0.18f),
                                    border = BorderStroke(1.dp, LoFiColors.AccentTeal)
                                ) {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                    ) {
                                        Icon(
                                            imageVector = Icons.Default.KeyboardArrowUp,
                                            contentDescription = "展开调色面板",
                                            tint = LoFiColors.AccentTeal,
                                            modifier = Modifier.size(16.dp)
                                        )
                                        Spacer(Modifier.width(3.dp))
                                        Text(
                                            text = "展开调色",
                                            color = LoFiColors.AccentTeal,
                                            fontSize = 11.sp,
                                            fontWeight = FontWeight.Bold
                                        )
                                    }
                                }

                                Row(
                                    modifier = Modifier
                                        .weight(1f)
                                        .horizontalScroll(rememberScrollState()),
                                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Presets.BUILTIN.forEach { preset ->
                                        val selected = state.activePresetKey == preset.key
                                        val accent = when (preset.key) {
                                            "wong_kar_wai" -> LoFiColors.AccentAmber
                                            "vlc_vintage" -> Color(0xFF68B5E8)
                                            "jp_cold_film" -> LoFiColors.AccentTeal
                                            else -> LoFiColors.TextSecondary
                                        }
                                        Surface(
                                            onClick = { viewModel.applyPreset(preset.key) },
                                            shape = RoundedCornerShape(14.dp),
                                            color = if (selected) accent.copy(alpha = 0.22f) else LoFiColors.BgCard,
                                            border = BorderStroke(
                                                1.dp,
                                                if (selected) accent else LoFiColors.Border
                                            )
                                        ) {
                                            Text(
                                                text = preset.shortLabel,
                                                color = if (selected) accent else LoFiColors.TextPrimary,
                                                fontSize = 11.sp,
                                                fontWeight = if (selected) FontWeight.Bold else FontWeight.Medium,
                                                maxLines = 1,
                                                modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp)
                                            )
                                        }
                                    }
                                }

                                // Right-edge circular Undo / Redo buttons on collapsed capsule
                                UndoRedoButtonPair(
                                    canUndo = state.canUndo,
                                    canRedo = state.canRedo,
                                    onUndo = { viewModel.undo() },
                                    onRedo = { viewModel.redo() }
                                )
                            }
                        } else {
                            // Expanded / Half translucent floating control card
                            var dragDeltaY by remember { mutableFloatStateOf(0f) }
                            Column(modifier = Modifier.fillMaxSize()) {
                                // Interactive drag handle & state controls
                                Column(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .pointerInput(panelState) {
                                            detectVerticalDragGestures(
                                                onDragStart = { dragDeltaY = 0f },
                                                onVerticalDrag = { change, amount ->
                                                    change.consume()
                                                    dragDeltaY += amount
                                                },
                                                onDragEnd = {
                                                    if (dragDeltaY < -42f) {
                                                        panelState = FloatingPanelState.EXPANDED
                                                    } else if (dragDeltaY > 42f) {
                                                        panelState = if (panelState == FloatingPanelState.EXPANDED) {
                                                            FloatingPanelState.HALF
                                                        } else {
                                                            FloatingPanelState.COLLAPSED
                                                        }
                                                    }
                                                }
                                            )
                                        }
                                        .padding(top = 6.dp, bottom = 2.dp, start = 12.dp, end = 10.dp),
                                    horizontalAlignment = Alignment.CenterHorizontally
                                ) {
                                    // Centered drag pill indicator
                                    Box(
                                        modifier = Modifier
                                            .width(38.dp)
                                            .height(4.dp)
                                            .clip(RoundedCornerShape(2.dp))
                                            .background(LoFiColors.TextMuted.copy(alpha = 0.55f))
                                    )
                                    Spacer(Modifier.height(5.dp))
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                                    ) {
                                        Icon(
                                            imageVector = Icons.Default.Tune,
                                            contentDescription = null,
                                            tint = LoFiColors.AccentTeal,
                                            modifier = Modifier.size(13.dp)
                                        )
                                        Text(
                                            text = floatingPanelTitle(activeItem, state.activePresetKey),
                                            color = LoFiColors.TextSecondary,
                                            fontSize = 11.sp,
                                            fontWeight = FontWeight.SemiBold,
                                            maxLines = 1,
                                            overflow = TextOverflow.Ellipsis,
                                            modifier = Modifier.weight(1f)
                                        )

                                        UndoRedoButtonPair(
                                            canUndo = state.canUndo,
                                            canRedo = state.canRedo,
                                            onUndo = { viewModel.undo() },
                                            onRedo = { viewModel.redo() }
                                        )

                                        if (panelState == FloatingPanelState.HALF) {
                                            PanelChipButton(
                                                label = "全展",
                                                icon = Icons.Default.KeyboardArrowUp,
                                                onClick = { panelState = FloatingPanelState.EXPANDED }
                                            )
                                        } else {
                                            PanelChipButton(
                                                label = "半屏",
                                                icon = Icons.Default.KeyboardArrowDown,
                                                onClick = { panelState = FloatingPanelState.HALF }
                                            )
                                        }
                                        PanelChipButton(
                                            label = "收起",
                                            icon = Icons.Default.KeyboardArrowDown,
                                            onClick = { panelState = FloatingPanelState.COLLAPSED }
                                        )
                                    }
                                }

                                // PR-style Video Segmented Timeline Track (only for video media)
                                if (activeItem != null && activeItem.isVideo && activeItem.durationMs > 0L) {
                                    Box(modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)) {
                                        PremiereTimelineTrack(
                                            activeItem = activeItem,
                                            onToggleSegmentedMode = { viewModel.toggleSegmentedMode(it) },
                                            onSeekPlayhead = { viewModel.seekVideo(context, it) },
                                            onSelectSegment = { viewModel.selectSegment(context, it) },
                                            onTrimSegment = { id, s, e -> viewModel.trimSegment(id, s, e) },
                                            onMoveSegment = { id, s -> viewModel.moveSegment(id, s) },
                                            onSplitAtPlayhead = { viewModel.splitSegmentAtPlayhead() },
                                            onAddAtPlayhead = { viewModel.addSegmentAtPlayhead() },
                                            onDeleteSelected = { viewModel.deleteSelectedSegment() },
                                            onSegmentDragFinished = { viewModel.commitPendingHistory() }
                                        )
                                    }
                                }

                                // Preset bar + Tabs + Sliders
                                ControlPanel(
                                    params = state.activeParams,
                                    activePresetKey = state.activePresetKey,
                                    selectedTab = state.selectedTab,
                                    onApplyPreset = { viewModel.applyPreset(it) },
                                    onSelectTab = { viewModel.selectTab(it) },
                                    onUpdateParams = { debounce, fn -> viewModel.updateParams(debounce, fn) },
                                    onQuickCustomText = { viewModel.applyQuickCustomText(it) },
                                    onCommitHistory = { viewModel.commitPendingHistory() },
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .weight(1f)
                                )
                            }
                        }
                    }
                }
            }

            // Bottom status strip
            HorizontalDivider(color = LoFiColors.Border, thickness = 1.dp)
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier
                    .fillMaxWidth()
                    .background(LoFiColors.BgRoot)
                    .padding(horizontal = 12.dp, vertical = 5.dp)
            ) {
                Text(
                    text = state.statusMessage,
                    color = LoFiColors.TextSecondary,
                    fontSize = 11.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f)
                )
            }
        }

        // Fullscreen Preview Modal
        val origBmp = state.originalBitmap
        val procBmp = state.processedBitmap
        if (isFullscreenPreview && activeItem != null && origBmp != null && procBmp != null) {
            FullscreenPreviewDialog(
                activeItem = activeItem,
                originalBitmap = origBmp,
                processedBitmap = procBmp,
                compareMode = state.compareMode,
                bypassEnabled = state.bypassEnabled,
                renderBadgeText = state.renderBadgeText,
                onCompareModeChange = { viewModel.setCompareMode(it) },
                onToggleBypass = { viewModel.toggleBypass() },
                onSeekVideo = { viewModel.seekVideo(context, it) },
                onDismiss = { isFullscreenPreview = false }
            )
        }

        // Export Progress Banner Overlay
        if (state.isExporting) {
            Box(
                modifier = Modifier
                    .fillMaxSize()
                    .background(LoFiColors.BgRoot.copy(alpha = 0.72f)),
                contentAlignment = Alignment.Center
            ) {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = LoFiColors.BgCard,
                    border = BorderStroke(1.dp, LoFiColors.AccentTeal),
                    modifier = Modifier
                        .fillMaxWidth(0.84f)
                        .padding(16.dp)
                ) {
                    Column(
                        verticalArrangement = Arrangement.spacedBy(10.dp),
                        modifier = Modifier.padding(16.dp)
                    ) {
                        Text(
                            text = "后台导出处理中",
                            color = LoFiColors.AccentTeal,
                            fontSize = 15.sp,
                            fontWeight = FontWeight.Bold
                        )
                        Text(
                            text = state.exportStatusText,
                            color = LoFiColors.TextPrimary,
                            fontSize = 12.sp
                        )
                        LinearProgressIndicator(
                            progress = { state.exportProgress.coerceIn(0f, 1f) },
                            color = LoFiColors.AccentTeal,
                            trackColor = LoFiColors.BgElevated,
                            modifier = Modifier
                                .fillMaxWidth()
                                .height(6.dp)
                        )
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text(
                                text = "${(state.exportProgress * 100).toInt()}%",
                                color = LoFiColors.TextSecondary,
                                fontSize = 12.sp
                            )
                            Spacer(Modifier.weight(1f))
                            TextButton(onClick = { viewModel.cancelExport() }) {
                                Text("取消导出", color = LoFiColors.AccentRose, fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun UndoRedoButtonPair(
    canUndo: Boolean,
    canRedo: Boolean,
    onUndo: () -> Unit,
    onRedo: () -> Unit
) {
    Row(
        horizontalArrangement = Arrangement.spacedBy(5.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        CircularHistoryButton(
            icon = Icons.AutoMirrored.Filled.Undo,
            contentDescription = "撤销",
            enabled = canUndo,
            onClick = onUndo
        )
        CircularHistoryButton(
            icon = Icons.AutoMirrored.Filled.Redo,
            contentDescription = "重做",
            enabled = canRedo,
            onClick = onRedo
        )
    }
}

@Composable
private fun CircularHistoryButton(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    contentDescription: String,
    enabled: Boolean,
    onClick: () -> Unit
) {
    Surface(
        onClick = onClick,
        enabled = enabled,
        shape = CircleShape,
        color = if (enabled) LoFiColors.BgElevated else LoFiColors.BgCard.copy(alpha = 0.55f),
        border = BorderStroke(
            1.dp,
            if (enabled) LoFiColors.AccentTeal.copy(alpha = 0.72f) else LoFiColors.Border.copy(alpha = 0.45f)
        ),
        modifier = Modifier.size(30.dp)
    ) {
        Box(contentAlignment = Alignment.Center) {
            Icon(
                imageVector = icon,
                contentDescription = contentDescription,
                tint = if (enabled) LoFiColors.AccentTeal else LoFiColors.TextMuted.copy(alpha = 0.35f),
                modifier = Modifier.size(16.dp)
            )
        }
    }
}

@Composable
private fun PanelChipButton(
    label: String,
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    onClick: () -> Unit
) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(8.dp),
        color = LoFiColors.BgElevated.copy(alpha = 0.9f),
        border = BorderStroke(1.dp, LoFiColors.Border)
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
        ) {
            Text(label, color = LoFiColors.TextSecondary, fontSize = 10.sp, fontWeight = FontWeight.Medium)
            Spacer(Modifier.width(2.dp))
            Icon(
                imageVector = icon,
                contentDescription = label,
                tint = LoFiColors.TextSecondary,
                modifier = Modifier.size(13.dp)
            )
        }
    }
}

private fun floatingPanelTitle(
    activeItem: com.lofistudio.android.model.MediaItemState?,
    activePresetKey: String?
): String {
    if (activeItem == null) return "悬浮调色面板"
    if (activeItem.isVideo && activeItem.segmentedMode) {
        val sel = activeItem.selectedSegment
        return if (sel != null) {
            "V1 分段 (${activeItem.segments.size}段) · ${sel.label}"
        } else {
            "V1 分段 (${activeItem.segments.size}段) · 空白原片"
        }
    }
    val presetName = activePresetKey?.let { Presets.BY_KEY[it]?.name } ?: "自定义调色"
    return "悬浮调色 · $presetName"
}
