package com.lofistudio.android.ui.components

import android.graphics.Bitmap
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AddPhotoAlternate
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.CenterFocusStrong
import androidx.compose.material.icons.filled.Compare
import androidx.compose.material.icons.filled.Fullscreen
import androidx.compose.material.icons.filled.FullscreenExit
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Outline
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import com.lofistudio.android.model.MediaItemState
import com.lofistudio.android.ui.theme.LoFiColors
import com.lofistudio.android.viewmodel.CompareMode
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * Clips a container strictly at an exact pixel X coordinate in container space,
 * ensuring the clipped original image boundary aligns pixel-for-pixel with the split divider line.
 */
private class LeftPxClipShape(private val clipRightPx: Float) : Shape {
    override fun createOutline(size: Size, layoutDirection: LayoutDirection, density: Density): Outline {
        val right = clipRightPx.coerceIn(0f, size.width)
        return Outline.Rectangle(Rect(0f, 0f, right, size.height))
    }
}

/**
 * Computes the exact rendered rectangle of a ContentScale.Fit bitmap inside a container,
 * taking current zoom and pan translation into account.
 */
private fun computeRenderedImageRect(
    containerW: Float,
    containerH: Float,
    bmpW: Int,
    bmpH: Int,
    zoom: Float,
    panX: Float,
    panY: Float
): Rect {
    val safeBmpW = bmpW.coerceAtLeast(1).toFloat()
    val safeBmpH = bmpH.coerceAtLeast(1).toFloat()
    val fitScale = min(containerW / safeBmpW, containerH / safeBmpH)
    val scaledW = safeBmpW * fitScale * zoom
    val scaledH = safeBmpH * fitScale * zoom
    val left = (containerW - scaledW) / 2f + panX
    val top = (containerH - scaledH) / 2f + panY
    return Rect(left, top, left + scaledW, top + scaledH)
}

@Composable
fun PreviewStage(
    activeItem: MediaItemState?,
    originalBitmap: Bitmap?,
    processedBitmap: Bitmap?,
    compareMode: CompareMode,
    bypassEnabled: Boolean,
    renderBadgeText: String,
    onCompareModeChange: (CompareMode) -> Unit,
    onToggleBypass: () -> Unit,
    onSeekVideo: (Long) -> Unit,
    onImportClick: () -> Unit,
    onLoadDemoClick: () -> Unit,
    onOpenFullscreen: () -> Unit,
    bottomContentPadding: Dp = 0.dp,
    endContentPadding: Dp = 0.dp,
    showVideoScrubber: Boolean = true,
    modifier: Modifier = Modifier
) {
    var zoom by remember(activeItem?.id) { mutableFloatStateOf(1f) }
    var panX by remember(activeItem?.id) { mutableFloatStateOf(0f) }
    var panY by remember(activeItem?.id) { mutableFloatStateOf(0f) }
    var splitRatio by remember(activeItem?.id) { mutableFloatStateOf(0.5f) }

    Box(
        modifier = modifier
            .fillMaxSize()
            .background(Color(0xFF070A0E))
            .clipToBounds()
    ) {
        // Main preview canvas (fills full backdrop while keeping image centered in unobstructed viewport)
        Box(
            modifier = Modifier
                .fillMaxSize()
                .padding(
                    top = 46.dp,
                    bottom = bottomContentPadding,
                    end = endContentPadding
                )
                .clipToBounds(),
            contentAlignment = Alignment.Center
        ) {
            if (originalBitmap == null || processedBitmap == null) {
                EmptyPreviewCard(
                    onImportClick = onImportClick,
                    onLoadDemoClick = onLoadDemoClick
                )
            } else {
                PreviewCanvasContent(
                    itemKey = activeItem?.id,
                    originalBitmap = originalBitmap,
                    processedBitmap = processedBitmap,
                    compareMode = compareMode,
                    bypassEnabled = bypassEnabled,
                    zoom = zoom,
                    panX = panX,
                    panY = panY,
                    splitRatio = splitRatio,
                    maxZoom = 4f,
                    onTransformChange = { nextZoom, nextPanX, nextPanY ->
                        zoom = nextZoom
                        panX = nextPanX
                        panY = nextPanY
                    },
                    onSplitRatioChange = { splitRatio = it },
                    onSingleTap = onOpenFullscreen,
                    onDoubleTap = null,
                    showFullscreenHint = true,
                    modifier = Modifier.fillMaxSize()
                )
            }
        }

        // Floating translucent top mode pill bar
        Surface(
            shape = RoundedCornerShape(14.dp),
            color = Color(0xCC121721),
            border = BorderStroke(1.dp, LoFiColors.Border.copy(alpha = 0.8f)),
            shadowElevation = 6.dp,
            modifier = Modifier
                .align(Alignment.TopCenter)
                .fillMaxWidth()
                .padding(start = 8.dp, end = 8.dp + endContentPadding, top = 6.dp)
        ) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 8.dp, vertical = 5.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Row(
                    modifier = Modifier
                        .weight(1f)
                        .horizontalScroll(rememberScrollState()),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    CompareMode.entries.forEach { mode ->
                        val active = compareMode == mode && !bypassEnabled
                        ModePill(
                            label = mode.label,
                            active = active,
                            activeColor = LoFiColors.AccentTeal,
                            onClick = { onCompareModeChange(mode) }
                        )
                    }
                    ModePill(
                        label = "基准直出",
                        active = bypassEnabled,
                        activeColor = LoFiColors.AccentAmber,
                        onClick = onToggleBypass
                    )
                }

                if (zoom > 1.02f) {
                    Surface(
                        onClick = { zoom = 1f; panX = 0f; panY = 0f },
                        shape = RoundedCornerShape(8.dp),
                        color = LoFiColors.BgElevated
                    ) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 4.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Default.CenterFocusStrong,
                                contentDescription = "重置缩放",
                                tint = LoFiColors.AccentTeal,
                                modifier = Modifier.size(13.dp)
                            )
                            Spacer(Modifier.width(3.dp))
                            Text("${(zoom * 100).roundToInt()}%", color = LoFiColors.TextPrimary, fontSize = 10.sp)
                        }
                    }
                }

                Text(
                    text = if (bypassEnabled) "已旁路" else renderBadgeText,
                    color = if (bypassEnabled) LoFiColors.AccentAmber else LoFiColors.TextSecondary,
                    fontSize = 10.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )

                if (originalBitmap != null) {
                    Surface(
                        onClick = onOpenFullscreen,
                        shape = RoundedCornerShape(8.dp),
                        color = LoFiColors.BgCard,
                        border = BorderStroke(1.dp, LoFiColors.Border)
                    ) {
                        Box(
                            contentAlignment = Alignment.Center,
                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 4.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Default.Fullscreen,
                                contentDescription = "全屏预览",
                                tint = LoFiColors.AccentTeal,
                                modifier = Modifier.size(16.dp)
                            )
                        }
                    }
                }
            }
        }

        // Optional inline video scrubber (disabled when StudioScreen hosts PremiereTimelineTrack)
        if (showVideoScrubber && activeItem != null && activeItem.isVideo && activeItem.durationMs > 0L) {
            Box(
                modifier = Modifier
                    .align(Alignment.BottomCenter)
                    .fillMaxWidth()
                    .padding(bottom = bottomContentPadding)
            ) {
                VideoScrubberRow(
                    activeItem = activeItem,
                    onSeekVideo = onSeekVideo
                )
            }
        }
    }
}

@Composable
fun FullscreenPreviewDialog(
    activeItem: MediaItemState,
    originalBitmap: Bitmap,
    processedBitmap: Bitmap,
    compareMode: CompareMode,
    bypassEnabled: Boolean,
    renderBadgeText: String,
    onCompareModeChange: (CompareMode) -> Unit,
    onToggleBypass: () -> Unit,
    onSeekVideo: (Long) -> Unit,
    onDismiss: () -> Unit
) {
    var zoom by remember(activeItem.id) { mutableFloatStateOf(1f) }
    var panX by remember(activeItem.id) { mutableFloatStateOf(0f) }
    var panY by remember(activeItem.id) { mutableFloatStateOf(0f) }
    var splitRatio by remember(activeItem.id) { mutableFloatStateOf(0.5f) }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(
            usePlatformDefaultWidth = false,
            decorFitsSystemWindows = false,
            dismissOnBackPress = true,
            dismissOnClickOutside = false
        )
    ) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .background(Color(0xFF05070A))
                .statusBarsPadding()
                .navigationBarsPadding()
        ) {
            // Top bar: file info + zoom reset + prominent exit button
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(LoFiColors.BgSurface.copy(alpha = 0.92f))
                    .padding(horizontal = 12.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = activeItem.displayName,
                        color = LoFiColors.TextPrimary,
                        fontSize = 13.sp,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                    Text(
                        text = "${activeItem.width}×${activeItem.height} · ${if (bypassEnabled) "基准直出对照" else renderBadgeText}",
                        color = if (bypassEnabled) LoFiColors.AccentAmber else LoFiColors.TextMuted,
                        fontSize = 10.sp,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }

                if (zoom > 1.02f) {
                    Surface(
                        onClick = { zoom = 1f; panX = 0f; panY = 0f },
                        shape = RoundedCornerShape(8.dp),
                        color = LoFiColors.BgElevated,
                        border = BorderStroke(1.dp, LoFiColors.AccentTeal.copy(alpha = 0.5f))
                    ) {
                        Text(
                            text = "${(zoom * 100).roundToInt()}% 重置",
                            color = LoFiColors.AccentTeal,
                            fontSize = 11.sp,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp)
                        )
                    }
                }

                Surface(
                    onClick = onDismiss,
                    shape = RoundedCornerShape(9.dp),
                    color = LoFiColors.BgElevated,
                    border = BorderStroke(1.dp, LoFiColors.AccentTeal)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.FullscreenExit,
                            contentDescription = "退出全屏",
                            tint = LoFiColors.AccentTeal,
                            modifier = Modifier.size(16.dp)
                        )
                        Spacer(Modifier.width(4.dp))
                        Text(
                            text = "退出全屏",
                            color = LoFiColors.TextPrimary,
                            fontSize = 12.sp,
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }
            }

            // Fullscreen interactive preview stage
            Box(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f)
                    .background(Color(0xFF05070A))
                    .clipToBounds(),
                contentAlignment = Alignment.Center
            ) {
                PreviewCanvasContent(
                    itemKey = activeItem.id,
                    originalBitmap = originalBitmap,
                    processedBitmap = processedBitmap,
                    compareMode = compareMode,
                    bypassEnabled = bypassEnabled,
                    zoom = zoom,
                    panX = panX,
                    panY = panY,
                    splitRatio = splitRatio,
                    maxZoom = 5f,
                    onTransformChange = { nextZoom, nextPanX, nextPanY ->
                        zoom = nextZoom
                        panX = nextPanX
                        panY = nextPanY
                    },
                    onSplitRatioChange = { splitRatio = it },
                    onSingleTap = null,
                    onDoubleTap = {
                        if (zoom > 1.2f) {
                            zoom = 1f; panX = 0f; panY = 0f
                        } else {
                            zoom = 2.4f; panX = 0f; panY = 0f
                        }
                    },
                    showFullscreenHint = false,
                    modifier = Modifier.fillMaxSize()
                )
            }

            // Optional video timeline scrubber
            if (activeItem.isVideo && activeItem.durationMs > 0L) {
                VideoScrubberRow(
                    activeItem = activeItem,
                    onSeekVideo = onSeekVideo
                )
            }

            // Bottom mode & bypass controls bar
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(LoFiColors.BgSurface.copy(alpha = 0.94f))
                    .padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Row(
                    modifier = Modifier
                        .weight(1f)
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    CompareMode.entries.forEach { mode ->
                        val active = compareMode == mode && !bypassEnabled
                        ModePill(
                            label = mode.label,
                            active = active,
                            activeColor = LoFiColors.AccentTeal,
                            onClick = { onCompareModeChange(mode) }
                        )
                    }
                    ModePill(
                        label = "基准直出",
                        active = bypassEnabled,
                        activeColor = LoFiColors.AccentAmber,
                        onClick = onToggleBypass
                    )
                }
                Text(
                    text = "双击/双指缩放",
                    color = LoFiColors.TextMuted,
                    fontSize = 10.sp
                )
            }
        }
    }
}

@Composable
private fun PreviewCanvasContent(
    itemKey: String?,
    originalBitmap: Bitmap,
    processedBitmap: Bitmap,
    compareMode: CompareMode,
    bypassEnabled: Boolean,
    zoom: Float,
    panX: Float,
    panY: Float,
    splitRatio: Float,
    maxZoom: Float,
    onTransformChange: (Float, Float, Float) -> Unit,
    onSplitRatioChange: (Float) -> Unit,
    onSingleTap: (() -> Unit)?,
    onDoubleTap: (() -> Unit)?,
    showFullscreenHint: Boolean,
    modifier: Modifier = Modifier
) {
    val origImg = remember(originalBitmap) { originalBitmap.asImageBitmap() }
    val procImg = remember(processedBitmap) { processedBitmap.asImageBitmap() }
    val density = LocalDensity.current

    BoxWithConstraints(
        modifier = modifier.clipToBounds(),
        contentAlignment = Alignment.Center
    ) {
        val containerW = constraints.maxWidth.toFloat().coerceAtLeast(1f)
        val containerH = constraints.maxHeight.toFloat().coerceAtLeast(1f)

        // Exact rendered rectangle of the fitted image in container coordinates
        val imgRect = computeRenderedImageRect(
            containerW = containerW,
            containerH = containerH,
            bmpW = originalBitmap.width,
            bmpH = originalBitmap.height,
            zoom = zoom,
            panX = panX,
            panY = panY
        )

        val currentZoom by rememberUpdatedState(zoom)
        val currentPanX by rememberUpdatedState(panX)
        val currentPanY by rememberUpdatedState(panY)
        val currentSplitRatio by rememberUpdatedState(splitRatio)
        val currentOnTransform by rememberUpdatedState(onTransformChange)
        val currentOnSplitChange by rememberUpdatedState(onSplitRatioChange)
        val currentOnSingleTap by rememberUpdatedState(onSingleTap)
        val currentOnDoubleTap by rememberUpdatedState(onDoubleTap)
        val currentContainerW by rememberUpdatedState(containerW)
        val currentContainerH by rememberUpdatedState(containerH)

        val gestureModifier = Modifier
            .fillMaxSize()
            .pointerInput(itemKey, maxZoom) {
                detectTransformGestures { _, pan, gestureZoom, _ ->
                    val nextZoom = (currentZoom * gestureZoom).coerceIn(1f, maxZoom)
                    if (nextZoom <= 1.01f) {
                        currentOnTransform(1f, 0f, 0f)
                    } else {
                        val maxOffsetX = (currentContainerW * (nextZoom - 1f) * 0.55f).coerceAtLeast(180f)
                        val maxOffsetY = (currentContainerH * (nextZoom - 1f) * 0.55f).coerceAtLeast(180f)
                        val nextPanX = (currentPanX + pan.x).coerceIn(-maxOffsetX, maxOffsetX)
                        val nextPanY = (currentPanY + pan.y).coerceIn(-maxOffsetY, maxOffsetY)
                        currentOnTransform(nextZoom, nextPanX, nextPanY)
                    }
                }
            }
            .let { base ->
                if (onSingleTap != null || onDoubleTap != null) {
                    base.pointerInput(itemKey, onSingleTap != null, onDoubleTap != null) {
                        detectTapGestures(
                            onTap = { currentOnSingleTap?.invoke() },
                            onDoubleTap = { currentOnDoubleTap?.invoke() }
                        )
                    }
                } else base
            }

        when {
            bypassEnabled || compareMode == CompareMode.EFFECT_ONLY -> {
                val img = if (bypassEnabled) origImg else procImg
                Box(modifier = gestureModifier, contentAlignment = Alignment.Center) {
                    Image(
                        bitmap = img,
                        contentDescription = "预览画面",
                        contentScale = ContentScale.Fit,
                        modifier = Modifier
                            .fillMaxSize()
                            .graphicsLayer {
                                scaleX = zoom
                                scaleY = zoom
                                translationX = panX
                                translationY = panY
                            }
                    )
                    CornerBadge(
                        text = if (bypassEnabled) "原片基准直出 · BYPASS" else "实时效果 · AFTER",
                        color = if (bypassEnabled) LoFiColors.AccentAmber else LoFiColors.AccentTeal,
                        modifier = Modifier
                            .align(Alignment.TopStart)
                            .padding(8.dp)
                    )
                }
            }

            compareMode == CompareMode.SIDE_BY_SIDE -> {
                Row(
                    modifier = gestureModifier,
                    horizontalArrangement = Arrangement.spacedBy(2.dp)
                ) {
                    Box(modifier = Modifier.weight(1f).fillMaxHeight()) {
                        Image(
                            bitmap = origImg,
                            contentDescription = "原片",
                            contentScale = ContentScale.Fit,
                            modifier = Modifier
                                .fillMaxSize()
                                .graphicsLayer {
                                    scaleX = zoom; scaleY = zoom
                                    translationX = panX; translationY = panY
                                }
                        )
                        CornerBadge("原片", LoFiColors.TextSecondary, Modifier.align(Alignment.TopStart).padding(6.dp))
                    }
                    Box(modifier = Modifier.weight(1f).fillMaxHeight()) {
                        Image(
                            bitmap = procImg,
                            contentDescription = "效果",
                            contentScale = ContentScale.Fit,
                            modifier = Modifier
                                .fillMaxSize()
                                .graphicsLayer {
                                    scaleX = zoom; scaleY = zoom
                                    translationX = panX; translationY = panY
                                }
                        )
                        CornerBadge("效果", LoFiColors.AccentTeal, Modifier.align(Alignment.TopEnd).padding(6.dp))
                    }
                }
            }

            else -> {
                // Pixel-accurate Split-Wipe comparison aligned strictly to rendered imageRect
                val visibleLeft = imgRect.left.coerceIn(0f, containerW)
                val visibleRight = imgRect.right.coerceIn(0f, containerW)
                val visibleW = (visibleRight - visibleLeft).coerceAtLeast(1f)
                val dividerX = visibleLeft + visibleW * splitRatio.coerceIn(0f, 1f)

                val visibleTop = imgRect.top.coerceIn(0f, containerH)
                val visibleBottom = imgRect.bottom.coerceIn(0f, containerH)
                val visibleH = (visibleBottom - visibleTop).coerceAtLeast(48f)

                val handleWidthDp = 40.dp
                val handleHalfPx = with(density) { (handleWidthDp / 2).roundToPx() }
                val visibleHDp = with(density) { visibleH.toDp() }

                Box(modifier = gestureModifier) {
                    // Bottom / Right Layer: Processed Effect
                    Image(
                        bitmap = procImg,
                        contentDescription = "效果",
                        contentScale = ContentScale.Fit,
                        modifier = Modifier
                            .fillMaxSize()
                            .graphicsLayer {
                                scaleX = zoom; scaleY = zoom
                                translationX = panX; translationY = panY
                            }
                    )

                    // Top / Left Layer: Original clipped strictly at dividerX in container space
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .clip(LeftPxClipShape(dividerX))
                    ) {
                        Image(
                            bitmap = origImg,
                            contentDescription = "原片",
                            contentScale = ContentScale.Fit,
                            modifier = Modifier
                                .fillMaxSize()
                                .graphicsLayer {
                                    scaleX = zoom; scaleY = zoom
                                    translationX = panX; translationY = panY
                                }
                        )
                    }

                    CornerBadge("原片 · BEFORE", LoFiColors.TextSecondary, Modifier.align(Alignment.TopStart).padding(8.dp))
                    CornerBadge("效果 · AFTER", LoFiColors.AccentTeal, Modifier.align(Alignment.TopEnd).padding(8.dp))

                    // Draggable divider line + circular handle centered pixel-accurately at dividerX
                    val currentVisibleW by rememberUpdatedState(visibleW)
                    Box(
                        modifier = Modifier
                            .offset {
                                IntOffset(
                                    x = dividerX.roundToInt() - handleHalfPx,
                                    y = visibleTop.roundToInt()
                                )
                            }
                            .width(handleWidthDp)
                            .height(visibleHDp)
                            .pointerInput(itemKey) {
                                detectHorizontalDragGestures { change, dragAmount ->
                                    change.consume()
                                    val next = (currentSplitRatio + dragAmount / currentVisibleW).coerceIn(0.02f, 0.98f)
                                    currentOnSplitChange(next)
                                }
                            }
                            .pointerInput(itemKey) {
                                // Consume taps directly on the handle so tapping it doesn't accidentally open fullscreen
                                detectTapGestures(onTap = {})
                            },
                        contentAlignment = Alignment.Center
                    ) {
                        Box(
                            modifier = Modifier
                                .width(2.dp)
                                .fillMaxHeight()
                                .background(LoFiColors.AccentTeal)
                        )
                        Surface(
                            shape = CircleShape,
                            color = LoFiColors.BgSurface,
                            border = BorderStroke(1.5.dp, LoFiColors.AccentTeal),
                            modifier = Modifier.size(30.dp)
                        ) {
                            Box(contentAlignment = Alignment.Center) {
                                Icon(
                                    imageVector = Icons.Default.Compare,
                                    contentDescription = "拖动对比",
                                    tint = LoFiColors.AccentTeal,
                                    modifier = Modifier.size(16.dp)
                                )
                            }
                        }
                    }
                }
            }
        }

        if (showFullscreenHint && onSingleTap != null) {
            Surface(
                onClick = onSingleTap,
                shape = RoundedCornerShape(6.dp),
                color = Color(0x990C0F14),
                border = BorderStroke(0.5.dp, LoFiColors.Border),
                modifier = Modifier
                    .align(Alignment.BottomEnd)
                    .padding(6.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp)
                ) {
                    Icon(
                        imageVector = Icons.Default.Fullscreen,
                        contentDescription = "点按全屏",
                        tint = LoFiColors.TextSecondary,
                        modifier = Modifier.size(12.dp)
                    )
                    Spacer(Modifier.width(3.dp))
                    Text("点按全屏", color = LoFiColors.TextSecondary, fontSize = 9.sp)
                }
            }
        }
    }
}

@Composable
private fun VideoScrubberRow(
    activeItem: MediaItemState,
    onSeekVideo: (Long) -> Unit
) {
    var sliderMs by remember(activeItem.id, activeItem.timestampMs) {
        mutableFloatStateOf(activeItem.timestampMs.toFloat())
    }
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .background(LoFiColors.BgSurface)
            .padding(horizontal = 12.dp, vertical = 2.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = formatTimeMs(sliderMs.toLong()),
            color = LoFiColors.AccentTeal,
            fontSize = 11.sp,
            modifier = Modifier.width(44.dp)
        )
        Slider(
            value = sliderMs,
            onValueChange = { sliderMs = it },
            onValueChangeFinished = { onSeekVideo(sliderMs.toLong()) },
            valueRange = 0f..activeItem.durationMs.toFloat().coerceAtLeast(100f),
            colors = SliderDefaults.colors(
                thumbColor = LoFiColors.AccentTeal,
                activeTrackColor = LoFiColors.AccentTeal,
                inactiveTrackColor = LoFiColors.Border
            ),
            modifier = Modifier.weight(1f)
        )
        Text(
            text = formatTimeMs(activeItem.durationMs),
            color = LoFiColors.TextMuted,
            fontSize = 11.sp,
            modifier = Modifier.width(44.dp)
        )
    }
}

@Composable
private fun ModePill(
    label: String,
    active: Boolean,
    activeColor: Color,
    onClick: () -> Unit
) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(8.dp),
        color = if (active) activeColor.copy(alpha = 0.18f) else LoFiColors.BgCard,
        border = BorderStroke(1.dp, if (active) activeColor else LoFiColors.Border)
    ) {
        Text(
            text = label,
            color = if (active) activeColor else LoFiColors.TextSecondary,
            fontSize = 11.sp,
            fontWeight = if (active) FontWeight.SemiBold else FontWeight.Normal,
            modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp)
        )
    }
}

@Composable
private fun CornerBadge(text: String, color: Color, modifier: Modifier = Modifier) {
    Surface(
        shape = RoundedCornerShape(6.dp),
        color = Color(0xAA0C0F14),
        border = BorderStroke(0.5.dp, color.copy(alpha = 0.5f)),
        modifier = modifier
    ) {
        Text(
            text = text,
            color = color,
            fontSize = 10.sp,
            fontWeight = FontWeight.Medium,
            modifier = Modifier.padding(horizontal = 6.dp, vertical = 3.dp)
        )
    }
}

@Composable
private fun EmptyPreviewCard(
    onImportClick: () -> Unit,
    onLoadDemoClick: () -> Unit
) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center,
        modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp)
    ) {
        Text(
            text = "Neo-Retro / Lo-Fi 实时预览区",
            color = LoFiColors.TextPrimary,
            fontSize = 14.sp,
            fontWeight = FontWeight.SemiBold
        )
        Spacer(Modifier.height(4.dp))
        Text(
            text = "支持多选导入照片与视频 · 双指缩放 · 滑动分屏对比",
            color = LoFiColors.TextMuted,
            fontSize = 11.sp
        )
        Spacer(Modifier.height(10.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Button(
                onClick = onImportClick,
                shape = RoundedCornerShape(10.dp),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = LoFiColors.AccentTeal,
                    contentColor = Color(0xFF0A1412)
                ),
                modifier = Modifier.height(38.dp)
            ) {
                Icon(Icons.Default.AddPhotoAlternate, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(5.dp))
                Text("选择相册 / 文件", fontSize = 12.sp, fontWeight = FontWeight.Bold)
            }
            OutlinedButton(
                onClick = onLoadDemoClick,
                shape = RoundedCornerShape(10.dp),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                border = BorderStroke(1.dp, LoFiColors.AccentAmber.copy(alpha = 0.7f)),
                modifier = Modifier.height(38.dp)
            ) {
                Icon(
                    Icons.Default.AutoAwesome,
                    contentDescription = null,
                    tint = LoFiColors.AccentAmber,
                    modifier = Modifier.size(15.dp)
                )
                Spacer(Modifier.width(4.dp))
                Text("载入示例图", color = LoFiColors.AccentAmber, fontSize = 12.sp)
            }
        }
    }
}

private fun formatTimeMs(ms: Long): String {
    val totalSec = (ms / 1000L).coerceAtLeast(0L)
    val m = totalSec / 60
    val s = totalSec % 60
    return "%02d:%02d".format(m, s)
}
