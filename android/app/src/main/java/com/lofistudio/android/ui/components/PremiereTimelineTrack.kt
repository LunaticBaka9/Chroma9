package com.lofistudio.android.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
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
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ContentCut
import androidx.compose.material.icons.filled.DeleteOutline
import androidx.compose.material3.Icon
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lofistudio.android.model.MediaItemState
import com.lofistudio.android.model.TimelineSegment
import com.lofistudio.android.ui.theme.LoFiColors
import kotlin.math.abs
import kotlin.math.roundToInt
import kotlin.math.roundToLong

/**
 * Adobe Premiere Pro style segmented video filter track:
 * - Default mode (OFF): compact toggle showing global 0%~100% coverage.
 * - Precision Segmented Mode (ON): time ruler + draggable playhead + colored clip segments
 *   with left/right edge trim handles, whole-clip drag move, playhead snap, and razor split.
 */
@Composable
fun PremiereTimelineTrack(
    activeItem: MediaItemState,
    onToggleSegmentedMode: (Boolean) -> Unit,
    onSeekPlayhead: (Long) -> Unit,
    onSelectSegment: (String) -> Unit,
    onTrimSegment: (String, Long, Long) -> Unit,
    onMoveSegment: (String, Long) -> Unit,
    onSplitAtPlayhead: () -> Unit,
    onAddAtPlayhead: () -> Unit,
    onDeleteSelected: () -> Unit,
    onSegmentDragFinished: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    if (!activeItem.isVideo || activeItem.durationMs <= 0L) return
    val durMs = activeItem.durationMs.coerceAtLeast(TimelineSegment.MIN_DURATION_MS)
    val playheadMs = activeItem.timestampMs.coerceIn(0L, durMs)
    val density = LocalDensity.current

    Column(
        modifier = modifier
            .fillMaxWidth()
            .background(Color(0xBB10141C), RoundedCornerShape(12.dp))
            .padding(horizontal = 10.dp, vertical = 7.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        // Header row: Precision mode switch + PR Razor Split / Add / Delete + Active segment readout
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .horizontalScroll(rememberScrollState()),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Surface(
                onClick = { onToggleSegmentedMode(!activeItem.segmentedMode) },
                shape = RoundedCornerShape(8.dp),
                color = if (activeItem.segmentedMode) LoFiColors.AccentAmber.copy(alpha = 0.22f) else LoFiColors.BgElevated,
                border = BorderStroke(
                    1.dp,
                    if (activeItem.segmentedMode) LoFiColors.AccentAmber else LoFiColors.Border
                )
            ) {
                Text(
                    text = if (activeItem.segmentedMode) "精确分段 · 开" else "精确分段",
                    color = if (activeItem.segmentedMode) LoFiColors.AccentAmber else LoFiColors.TextSecondary,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.SemiBold,
                    modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp)
                )
            }

            if (activeItem.segmentedMode) {
                SmallTrackActionButton(
                    icon = Icons.Default.ContentCut,
                    label = "剪切",
                    tint = LoFiColors.AccentTeal,
                    onClick = onSplitAtPlayhead
                )
                SmallTrackActionButton(
                    icon = Icons.Default.Add,
                    label = "补段",
                    tint = LoFiColors.TextPrimary,
                    onClick = onAddAtPlayhead
                )
                SmallTrackActionButton(
                    icon = Icons.Default.DeleteOutline,
                    label = "删段",
                    tint = LoFiColors.AccentRose,
                    onClick = onDeleteSelected
                )
                val sel = activeItem.selectedSegment
                Text(
                    text = if (sel != null) {
                        "${formatPreciseMs(sel.startMs)}~${formatPreciseMs(sel.endMs)} · ${sel.label}"
                    } else {
                        "空白区间(原片)"
                    },
                    color = LoFiColors.TextMuted,
                    fontSize = 10.sp,
                    maxLines = 1
                )
            } else {
                Text(
                    text = "全局滤镜 0%~100% · ${formatPreciseMs(playheadMs)} / ${formatPreciseMs(durMs)}",
                    color = LoFiColors.TextMuted,
                    fontSize = 10.sp,
                    maxLines = 1
                )
            }
        }

        // Default global video scrubber when Precision Segmented Mode is OFF
        if (!activeItem.segmentedMode) {
            var scrubMs by remember(activeItem.id, playheadMs) {
                androidx.compose.runtime.mutableFloatStateOf(playheadMs.toFloat())
            }
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                Text(
                    text = formatPreciseMs(scrubMs.toLong()),
                    color = LoFiColors.AccentTeal,
                    fontSize = 10.sp,
                    modifier = Modifier.width(38.dp)
                )
                Slider(
                    value = scrubMs,
                    onValueChange = { scrubMs = it },
                    onValueChangeFinished = { onSeekPlayhead(scrubMs.toLong()) },
                    valueRange = 0f..durMs.toFloat().coerceAtLeast(100f),
                    colors = SliderDefaults.colors(
                        thumbColor = LoFiColors.AccentTeal,
                        activeTrackColor = LoFiColors.AccentTeal,
                        inactiveTrackColor = LoFiColors.Border
                    ),
                    modifier = Modifier
                        .weight(1f)
                        .height(26.dp)
                )
                Text(
                    text = formatPreciseMs(durMs),
                    color = LoFiColors.TextMuted,
                    fontSize = 10.sp,
                    modifier = Modifier.width(38.dp)
                )
            }
        }

        // PR Timeline Canvas + Interactive Clips (shown when Precision Segmented Mode is ON)
        if (activeItem.segmentedMode) {
            val curPlayhead by rememberUpdatedState(playheadMs)
            val curDur by rememberUpdatedState(durMs)
            val curOnSeek by rememberUpdatedState(onSeekPlayhead)

            BoxWithConstraints(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(68.dp)
                    .clip(RoundedCornerShape(8.dp))
                    .background(Color(0xFF0C1017))
            ) {
                val trackW = constraints.maxWidth.toFloat().coerceAtLeast(1f)
                val snapThresholdMs = ((12f / trackW) * durMs).roundToLong().coerceAtLeast(60L)

                fun snapToPlayhead(ms: Long): Long =
                    if (abs(ms - curPlayhead) <= snapThresholdMs) curPlayhead else ms

                // 1) Ruler bar (top 22.dp) - tap or horizontal drag scrubs playhead
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(22.dp)
                        .background(Color(0xFF151B25))
                        .pointerInput(activeItem.id, trackW, durMs) {
                            detectTapGestures { offset ->
                                val t = ((offset.x / trackW).coerceIn(0f, 1f) * curDur).roundToLong()
                                curOnSeek(t)
                            }
                        }
                        .pointerInput(activeItem.id, trackW, durMs) {
                            detectHorizontalDragGestures { change, _ ->
                                change.consume()
                                val t = ((change.position.x / trackW).coerceIn(0f, 1f) * curDur).roundToLong()
                                curOnSeek(t)
                            }
                        }
                ) {
                    Canvas(modifier = Modifier.fillMaxSize()) {
                        val ticks = 5
                        for (i in 0..ticks) {
                            val x = (i.toFloat() / ticks) * size.width
                            drawLine(
                                color = Color(0xFF3A4458),
                                start = Offset(x, size.height - 6.dp.toPx()),
                                end = Offset(x, size.height),
                                strokeWidth = 1.dp.toPx()
                            )
                        }
                        drawLine(
                            color = Color(0xFF283142),
                            start = Offset(0f, size.height),
                            end = Offset(size.width, size.height),
                            strokeWidth = 1.dp.toPx()
                        )
                    }
                    Row(
                        modifier = Modifier
                            .fillMaxSize()
                            .padding(horizontal = 4.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        for (i in 0..4) {
                            val t = (durMs * i) / 4L
                            Text(
                                text = formatPreciseMs(t),
                                color = LoFiColors.TextMuted,
                                fontSize = 9.sp
                            )
                        }
                    }
                }

                // 2) Effect Clip Track Lane (bottom 42.dp)
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(42.dp)
                        .align(Alignment.BottomCenter)
                        .padding(vertical = 3.dp)
                        .pointerInput(activeItem.id, trackW, durMs) {
                            detectTapGestures { offset ->
                                val t = ((offset.x / trackW).coerceIn(0f, 1f) * curDur).roundToLong()
                                curOnSeek(t)
                            }
                        }
                ) {
                    activeItem.segments.sortedBy { it.startMs }.forEach { seg ->
                        val isSelected = seg.id == activeItem.selectedSegmentId
                        val startFrac = (seg.startMs.toFloat() / durMs.toFloat()).coerceIn(0f, 1f)
                        val endFrac = (seg.endMs.toFloat() / durMs.toFloat()).coerceIn(startFrac, 1f)
                        val leftPx = (startFrac * trackW).roundToInt()
                        val widthPx = ((endFrac - startFrac) * trackW).roundToInt().coerceAtLeast(24)
                        val widthDp = with(density) { widthPx.toDp() }
                        val clipColor = Color(seg.colorArgb)

                        val curSeg by rememberUpdatedState(seg)
                        val curOnTrim by rememberUpdatedState(onTrimSegment)
                        val curOnMove by rememberUpdatedState(onMoveSegment)
                        val curOnSelect by rememberUpdatedState(onSelectSegment)
                        val curOnDragEnd by rememberUpdatedState(onSegmentDragFinished)
                        var dragAccumStart by remember(seg.id) { mutableLongStateOf(seg.startMs) }
                        var dragAccumEnd by remember(seg.id) { mutableLongStateOf(seg.endMs) }

                        Surface(
                            shape = RoundedCornerShape(6.dp),
                            color = clipColor.copy(alpha = if (isSelected) 0.90f else 0.65f),
                            border = BorderStroke(
                                width = if (isSelected) 1.5.dp else 1.dp,
                                color = if (isSelected) Color.White else clipColor.copy(alpha = 0.95f)
                            ),
                            modifier = Modifier
                                .offset { IntOffset(leftPx, 0) }
                                .width(widthDp)
                                .fillMaxHeight()
                        ) {
                            Box(modifier = Modifier.fillMaxSize()) {
                                // Center body: tap to select, drag to move entire clip
                                Box(
                                    modifier = Modifier
                                        .fillMaxSize()
                                        .padding(horizontal = 14.dp)
                                        .pointerInput(seg.id, trackW, durMs) {
                                            detectTapGestures(onTap = { curOnSelect(curSeg.id) })
                                        }
                                        .pointerInput(seg.id, trackW, durMs) {
                                            detectHorizontalDragGestures(
                                                onDragStart = {
                                                    curOnSelect(curSeg.id)
                                                    dragAccumStart = curSeg.startMs
                                                },
                                                onHorizontalDrag = { change, dragAmount ->
                                                    change.consume()
                                                    val dMs = ((dragAmount / trackW) * curDur).roundToLong()
                                                    dragAccumStart += dMs
                                                    curOnMove(curSeg.id, snapToPlayhead(dragAccumStart))
                                                },
                                                onDragEnd = { curOnDragEnd() }
                                            )
                                        },
                                    contentAlignment = Alignment.Center
                                ) {
                                    Text(
                                        text = seg.label,
                                        color = Color.White,
                                        fontSize = 10.sp,
                                        fontWeight = FontWeight.Bold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }

                                // Left trim handle
                                Box(
                                    modifier = Modifier
                                        .align(Alignment.CenterStart)
                                        .width(16.dp)
                                        .fillMaxHeight()
                                        .pointerInput(seg.id, trackW, durMs) {
                                            detectHorizontalDragGestures(
                                                onDragStart = {
                                                    curOnSelect(curSeg.id)
                                                    dragAccumStart = curSeg.startMs
                                                },
                                                onHorizontalDrag = { change, dragAmount ->
                                                    change.consume()
                                                    val dMs = ((dragAmount / trackW) * curDur).roundToLong()
                                                    dragAccumStart += dMs
                                                    curOnTrim(curSeg.id, snapToPlayhead(dragAccumStart), curSeg.endMs)
                                                },
                                                onDragEnd = { curOnDragEnd() }
                                            )
                                        },
                                    contentAlignment = Alignment.CenterStart
                                ) {
                                    Box(
                                        modifier = Modifier
                                            .padding(start = 3.dp)
                                            .width(3.dp)
                                            .height(16.dp)
                                            .background(Color.White.copy(alpha = if (isSelected) 0.9f else 0.5f), RoundedCornerShape(2.dp))
                                    )
                                }

                                // Right trim handle
                                Box(
                                    modifier = Modifier
                                        .align(Alignment.CenterEnd)
                                        .width(16.dp)
                                        .fillMaxHeight()
                                        .pointerInput(seg.id, trackW, durMs) {
                                            detectHorizontalDragGestures(
                                                onDragStart = {
                                                    curOnSelect(curSeg.id)
                                                    dragAccumEnd = curSeg.endMs
                                                },
                                                onHorizontalDrag = { change, dragAmount ->
                                                    change.consume()
                                                    val dMs = ((dragAmount / trackW) * curDur).roundToLong()
                                                    dragAccumEnd += dMs
                                                    curOnTrim(curSeg.id, curSeg.startMs, snapToPlayhead(dragAccumEnd))
                                                },
                                                onDragEnd = { curOnDragEnd() }
                                            )
                                        },
                                    contentAlignment = Alignment.CenterEnd
                                ) {
                                    Box(
                                        modifier = Modifier
                                            .padding(end = 3.dp)
                                            .width(3.dp)
                                            .height(16.dp)
                                            .background(Color.White.copy(alpha = if (isSelected) 0.9f else 0.5f), RoundedCornerShape(2.dp))
                                    )
                                }
                            }
                        }
                    }
                }

                // 3) Full-height Playhead needle + top cap overlay
                Canvas(modifier = Modifier.fillMaxSize()) {
                    val px = ((playheadMs.toFloat() / durMs.toFloat()).coerceIn(0f, 1f)) * size.width
                    val capW = 6.dp.toPx()
                    val capH = 10.dp.toPx()
                    val path = Path().apply {
                        moveTo(px - capW, 0f)
                        lineTo(px + capW, 0f)
                        lineTo(px + capW, capH * 0.6f)
                        lineTo(px, capH)
                        lineTo(px - capW, capH * 0.6f)
                        close()
                    }
                    drawPath(path, color = LoFiColors.AccentAmber)
                    drawLine(
                        color = LoFiColors.AccentAmber,
                        start = Offset(px, capH),
                        end = Offset(px, size.height),
                        strokeWidth = 2.dp.toPx()
                    )
                }
            }
        }
    }
}

@Composable
private fun SmallTrackActionButton(
    icon: androidx.compose.ui.graphics.vector.ImageVector,
    label: String,
    tint: Color,
    onClick: () -> Unit
) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(7.dp),
        color = LoFiColors.BgElevated,
        border = BorderStroke(0.8.dp, LoFiColors.Border)
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.padding(horizontal = 7.dp, vertical = 4.dp)
        ) {
            Icon(icon, contentDescription = label, tint = tint, modifier = Modifier.size(13.dp))
            Spacer(Modifier.width(3.dp))
            Text(label, color = tint, fontSize = 10.sp, fontWeight = FontWeight.Medium)
        }
    }
}

private fun formatPreciseMs(ms: Long): String {
    val sec = (ms.coerceAtLeast(0L)) / 1000.0
    val m = (sec / 60).toInt()
    val s = sec - m * 60
    return "%02d:%04.1f".format(m, s)
}
