package com.lofistudio.android.ui

import android.content.res.Configuration
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lofistudio.android.ui.components.ControlPanel
import com.lofistudio.android.ui.components.FullscreenPreviewDialog
import com.lofistudio.android.ui.components.PreviewStage
import com.lofistudio.android.ui.components.TopMediaStrip
import com.lofistudio.android.ui.theme.LoFiColors
import com.lofistudio.android.viewmodel.StudioViewModel

@Composable
fun StudioScreen(
    viewModel: StudioViewModel,
    onImportClick: () -> Unit
) {
    val state by viewModel.uiState.collectAsState()
    val context = LocalContext.current
    val isLandscape = LocalConfiguration.current.orientation == Configuration.ORIENTATION_LANDSCAPE
    var isFullscreenPreview by remember { mutableStateOf(false) }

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

            // Adaptive Portrait vs Landscape body
            if (isLandscape) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .weight(1f)
                ) {
                    PreviewStage(
                        activeItem = state.activeItem,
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
                            if (state.activeItem != null && state.originalBitmap != null) {
                                isFullscreenPreview = true
                            }
                        },
                        modifier = Modifier
                            .weight(0.56f)
                            .fillMaxHeight()
                    )
                    VerticalDivider(color = LoFiColors.Border, thickness = 1.dp)
                    ControlPanel(
                        params = state.activeParams,
                        activePresetKey = state.activePresetKey,
                        selectedTab = state.selectedTab,
                        onApplyPreset = { viewModel.applyPreset(it) },
                        onSelectTab = { viewModel.selectTab(it) },
                        onUpdateParams = { debounce, fn -> viewModel.updateParams(debounce, fn) },
                        onQuickCustomText = { viewModel.applyQuickCustomText(it) },
                        modifier = Modifier
                            .weight(0.44f)
                            .fillMaxHeight()
                    )
                }
            } else {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .weight(1f)
                ) {
                    PreviewStage(
                        activeItem = state.activeItem,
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
                            if (state.activeItem != null && state.originalBitmap != null) {
                                isFullscreenPreview = true
                            }
                        },
                        modifier = Modifier
                            .fillMaxWidth()
                            .weight(0.44f)
                    )
                    HorizontalDivider(color = LoFiColors.Border, thickness = 1.dp)
                    ControlPanel(
                        params = state.activeParams,
                        activePresetKey = state.activePresetKey,
                        selectedTab = state.selectedTab,
                        onApplyPreset = { viewModel.applyPreset(it) },
                        onSelectTab = { viewModel.selectTab(it) },
                        onUpdateParams = { debounce, fn -> viewModel.updateParams(debounce, fn) },
                        onQuickCustomText = { viewModel.applyQuickCustomText(it) },
                        modifier = Modifier
                            .fillMaxWidth()
                            .weight(0.56f)
                    )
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
        val activeItem = state.activeItem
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
