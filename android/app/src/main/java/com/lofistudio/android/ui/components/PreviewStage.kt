package com.lofistudio.android.ui.components

import android.graphics.Bitmap
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTransformGestures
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
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AddPhotoAlternate
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.CenterFocusStrong
import androidx.compose.material.icons.filled.Compare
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
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Outline
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lofistudio.android.model.MediaItemState
import com.lofistudio.android.ui.theme.LoFiColors
import com.lofistudio.android.viewmodel.CompareMode
import kotlin.math.roundToInt

private class LeftFractionClipShape(private val fraction: Float) : Shape {
    override fun createOutline(size: Size, layoutDirection: LayoutDirection, density: Density): Outline {
        val f = fraction.coerceIn(0f, 1f)
        return Outline.Rectangle(Rect(0f, 0f, size.width * f, size.height))
    }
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
    modifier: Modifier = Modifier
) {
    var zoom by remember(activeItem?.id) { mutableFloatStateOf(1f) }
    var panX by remember(activeItem?.id) { mutableFloatStateOf(0f) }
    var panY by remember(activeItem?.id) { mutableFloatStateOf(0f) }
    var splitRatio by remember { mutableFloatStateOf(0.5f) }

    Column(
        modifier = modifier
            .fillMaxWidth()
            .background(LoFiColors.BgRoot)
    ) {
        // Preview toolbar
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .background(LoFiColors.BgSurface.copy(alpha = 0.85f))
                .padding(horizontal = 10.dp, vertical = 6.dp),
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
            Spacer(Modifier.weight(1f))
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
                text = renderBadgeText,
                color = LoFiColors.TextSecondary,
                fontSize = 10.sp,
                maxLines = 1
            )
        }

        // Main preview canvas
        BoxWithConstraints(
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
                .background(Color(0xFF0A0C0F))
                .clipToBounds(),
            contentAlignment = Alignment.Center
        ) {
            if (originalBitmap == null || processedBitmap == null) {
                EmptyPreviewCard(
                    onImportClick = onImportClick,
                    onLoadDemoClick = onLoadDemoClick
                )
            } else {
                val origImg = remember(originalBitmap) { originalBitmap.asImageBitmap() }
                val procImg = remember(processedBitmap) { processedBitmap.asImageBitmap() }
                val maxW = constraints.maxWidth.toFloat().coerceAtLeast(1f)

                val transformModifier = Modifier
                    .fillMaxSize()
                    .pointerInput(activeItem?.id) {
                        detectTransformGestures { _, pan, gestureZoom, _ ->
                            val nextZoom = (zoom * gestureZoom).coerceIn(1f, 4f)
                            zoom = nextZoom
                            if (nextZoom <= 1.01f) {
                                panX = 0f; panY = 0f
                            } else {
                                val maxOffset = (nextZoom - 1f) * 320f
                                panX = (panX + pan.x).coerceIn(-maxOffset, maxOffset)
                                panY = (panY + pan.y).coerceIn(-maxOffset, maxOffset)
                            }
                        }
                    }

                when {
                    bypassEnabled || compareMode == CompareMode.EFFECT_ONLY -> {
                        val img = if (bypassEnabled) origImg else procImg
                        Box(modifier = transformModifier, contentAlignment = Alignment.Center) {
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
                            modifier = transformModifier,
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
                        // Interactive Split-Wipe comparison
                        Box(modifier = transformModifier) {
                            // Right / Full Layer: Processed Effect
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
                            // Left Clipped Layer: Original
                            Image(
                                bitmap = origImg,
                                contentDescription = "原片",
                                contentScale = ContentScale.Fit,
                                modifier = Modifier
                                    .fillMaxSize()
                                    .clip(LeftFractionClipShape(splitRatio))
                                    .graphicsLayer {
                                        scaleX = zoom; scaleY = zoom
                                        translationX = panX; translationY = panY
                                    }
                            )

                            CornerBadge("原片 · BEFORE", LoFiColors.TextSecondary, Modifier.align(Alignment.TopStart).padding(8.dp))
                            CornerBadge("效果 · AFTER", LoFiColors.AccentTeal, Modifier.align(Alignment.TopEnd).padding(8.dp))

                            // Draggable divider line + handle
                            val dividerPx = (maxW * splitRatio).roundToInt()
                            Box(
                                modifier = Modifier
                                    .offset { IntOffset(dividerPx - 18, 0) }
                                    .width(36.dp)
                                    .fillMaxHeight()
                                    .pointerInput(maxW) {
                                        detectHorizontalDragGestures { change, dragAmount ->
                                            change.consume()
                                            splitRatio = (splitRatio + dragAmount / maxW).coerceIn(0.05f, 0.95f)
                                        }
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
            }
        }

        // Video timeline scrubber (only visible when active item is a video)
        if (activeItem != null && activeItem.isVideo && activeItem.durationMs > 0L) {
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
