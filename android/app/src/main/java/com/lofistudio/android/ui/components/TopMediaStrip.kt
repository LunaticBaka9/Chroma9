package com.lofistudio.android.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AddPhotoAlternate
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Image
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lofistudio.android.model.MediaItemState
import com.lofistudio.android.ui.theme.LoFiColors

@Composable
fun TopMediaStrip(
    mediaItems: List<MediaItemState>,
    activeItemId: String?,
    isExporting: Boolean,
    onImportClick: () -> Unit,
    onExportClick: () -> Unit,
    onSelectItem: (String) -> Unit,
    onResetCurrent: () -> Unit,
    onRemoveItem: (String) -> Unit,
    onApplyToAll: () -> Unit,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .background(LoFiColors.BgSurface)
            .padding(horizontal = 12.dp, vertical = 8.dp)
    ) {
        // Header action row
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Column(modifier = Modifier.weight(1f)) {
                Text(
                    text = "LO-FI STUDIO",
                    color = LoFiColors.AccentTeal,
                    fontSize = 15.sp,
                    fontWeight = FontWeight.Bold,
                    letterSpacing = 1.2.sp
                )
                Text(
                    text = if (mediaItems.isEmpty()) "未导入素材" else "${mediaItems.size} 条素材 · 独立参数",
                    color = LoFiColors.TextMuted,
                    fontSize = 11.sp
                )
            }

            OutlinedButton(
                onClick = onImportClick,
                shape = RoundedCornerShape(10.dp),
                border = BorderStroke(1.dp, LoFiColors.AccentTeal.copy(alpha = 0.65f)),
                contentPadding = PaddingValues(horizontal = 11.dp, vertical = 6.dp),
                modifier = Modifier.height(36.dp)
            ) {
                Icon(
                    imageVector = Icons.Default.AddPhotoAlternate,
                    contentDescription = "导入素材",
                    tint = LoFiColors.AccentTeal,
                    modifier = Modifier.size(16.dp)
                )
                Spacer(Modifier.width(5.dp))
                Text("导入", color = LoFiColors.TextPrimary, fontSize = 13.sp, fontWeight = FontWeight.Medium)
            }

            Button(
                onClick = onExportClick,
                enabled = activeItemId != null && !isExporting,
                shape = RoundedCornerShape(10.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = LoFiColors.AccentTeal,
                    contentColor = Color(0xFF0A1412),
                    disabledContainerColor = LoFiColors.BgElevated,
                    disabledContentColor = LoFiColors.TextMuted
                ),
                contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
                modifier = Modifier.height(36.dp)
            ) {
                Icon(
                    imageVector = Icons.Default.Download,
                    contentDescription = "导出",
                    modifier = Modifier.size(16.dp)
                )
                Spacer(Modifier.width(4.dp))
                Text(
                    text = if (isExporting) "导出中" else "导出",
                    fontSize = 13.sp,
                    fontWeight = FontWeight.Bold
                )
            }
        }

        // Scrollable media chips strip when items exist
        if (mediaItems.isNotEmpty()) {
            Spacer(Modifier.height(8.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                LazyRow(
                    modifier = Modifier.weight(1f),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    items(mediaItems, key = { it.id }) { item ->
                        val selected = item.id == activeItemId
                        MediaChipCard(
                            item = item,
                            selected = selected,
                            onClick = { onSelectItem(item.id) },
                            onRemove = { onRemoveItem(item.id) }
                        )
                    }
                }
                Spacer(Modifier.width(6.dp))
                IconButton(
                    onClick = onResetCurrent,
                    modifier = Modifier
                        .size(36.dp)
                        .background(LoFiColors.BgCard, RoundedCornerShape(9.dp))
                ) {
                    Icon(
                        imageVector = Icons.Default.Refresh,
                        contentDescription = "重置当前素材",
                        tint = LoFiColors.AccentAmber,
                        modifier = Modifier.size(18.dp)
                    )
                }
                if (mediaItems.size > 1) {
                    Spacer(Modifier.width(4.dp))
                    Surface(
                        onClick = onApplyToAll,
                        shape = RoundedCornerShape(9.dp),
                        color = LoFiColors.BgCard,
                        border = BorderStroke(1.dp, LoFiColors.Border)
                    ) {
                        Text(
                            text = "铺底",
                            color = LoFiColors.TextSecondary,
                            fontSize = 11.sp,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 9.dp)
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun MediaChipCard(
    item: MediaItemState,
    selected: Boolean,
    onClick: () -> Unit,
    onRemove: () -> Unit
) {
    val border = if (selected) LoFiColors.BorderActive else LoFiColors.Border
    val bg = if (selected) LoFiColors.BgElevated else LoFiColors.BgCard
    Surface(
        shape = RoundedCornerShape(10.dp),
        color = bg,
        border = BorderStroke(if (selected) 1.5.dp else 1.dp, border),
        modifier = Modifier.clickable(onClick = onClick)
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.padding(start = 8.dp, end = 4.dp, top = 5.dp, bottom = 5.dp)
        ) {
            Icon(
                imageVector = if (item.isVideo) Icons.Default.Movie else Icons.Default.Image,
                contentDescription = null,
                tint = if (selected) LoFiColors.AccentTeal else LoFiColors.TextSecondary,
                modifier = Modifier.size(16.dp)
            )
            Spacer(Modifier.width(6.dp))
            Column(modifier = Modifier.width(106.dp)) {
                Text(
                    text = item.displayName,
                    color = LoFiColors.TextPrimary,
                    fontSize = 12.sp,
                    fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Text(
                    text = item.statusTag,
                    color = if (item.isModified) LoFiColors.AccentAmber else LoFiColors.TextMuted,
                    fontSize = 10.sp,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
            }
            Box(
                modifier = Modifier
                    .size(24.dp)
                    .clickable(onClick = onRemove),
                contentAlignment = Alignment.Center
            ) {
                Icon(
                    imageVector = Icons.Default.Close,
                    contentDescription = "移除",
                    tint = LoFiColors.TextMuted,
                    modifier = Modifier.size(14.dp)
                )
            }
        }
    }
}
