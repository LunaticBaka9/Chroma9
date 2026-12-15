package com.lofistudio.android.ui.components

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Slider
import androidx.compose.material3.SliderDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.lofistudio.android.model.FilterParams
import com.lofistudio.android.model.Presets
import com.lofistudio.android.ui.theme.LoFiColors
import com.lofistudio.android.viewmodel.ControlTab
import kotlin.math.roundToInt

private val LocalHistoryCommit = compositionLocalOf<() -> Unit> { {} }

@Composable
fun ControlPanel(
    params: FilterParams,
    activePresetKey: String?,
    selectedTab: ControlTab,
    onApplyPreset: (String) -> Unit,
    onSelectTab: (ControlTab) -> Unit,
    onUpdateParams: (Long, (FilterParams) -> FilterParams) -> Unit,
    onQuickCustomText: (String) -> Unit,
    onCommitHistory: () -> Unit = {},
    modifier: Modifier = Modifier
) {
    CompositionLocalProvider(LocalHistoryCommit provides onCommitHistory) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .background(Color.Transparent)
    ) {
        // 1. Quick Preset Bar
        LazyRow(
            contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            modifier = Modifier.fillMaxWidth()
        ) {
            items(Presets.BUILTIN, key = { it.key }) { preset ->
                val isSelected = activePresetKey == preset.key
                val accent = when (preset.key) {
                    "wong_kar_wai" -> LoFiColors.AccentAmber
                    "vlc_vintage" -> Color(0xFF68B5E8)
                    "jp_cold_film" -> LoFiColors.AccentTeal
                    else -> LoFiColors.TextSecondary
                }
                Surface(
                    onClick = { onApplyPreset(preset.key) },
                    shape = RoundedCornerShape(10.dp),
                    color = if (isSelected) accent.copy(alpha = 0.2f) else LoFiColors.BgCard,
                    border = BorderStroke(1.dp, if (isSelected) accent else LoFiColors.Border)
                ) {
                    Text(
                        text = preset.shortLabel,
                        color = if (isSelected) accent else LoFiColors.TextPrimary,
                        fontSize = 12.sp,
                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 7.dp)
                    )
                }
            }
        }

        // 2. Parameter Group Tabs
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 2.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            ControlTab.entries.forEach { tab ->
                val selected = tab == selectedTab
                Surface(
                    onClick = { onSelectTab(tab) },
                    shape = RoundedCornerShape(9.dp),
                    color = if (selected) LoFiColors.BgElevated else Color.Transparent,
                    border = BorderStroke(
                        1.dp,
                        if (selected) LoFiColors.AccentTeal.copy(alpha = 0.8f) else LoFiColors.Border.copy(alpha = 0.5f)
                    ),
                    modifier = Modifier.weight(1f)
                ) {
                    Box(
                        contentAlignment = Alignment.Center,
                        modifier = Modifier.padding(vertical = 7.dp)
                    ) {
                        Text(
                            text = tab.label,
                            color = if (selected) LoFiColors.AccentTeal else LoFiColors.TextSecondary,
                            fontSize = 12.sp,
                            fontWeight = if (selected) FontWeight.Bold else FontWeight.Normal
                        )
                    }
                }
            }
        }

        Spacer(Modifier.height(4.dp))

        // 3. Scrollable Controls Content
        LazyColumn(
            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 6.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier
                .fillMaxWidth()
                .weight(1f)
        ) {
            when (selectedTab) {
                ControlTab.TONE_COLOR -> {
                    item(key = "tone_card") {
                        SectionCard("影调与曝光 · Tone & Exposure") {
                            FloatParamSlider("亮度 Brightness", params.brightness, -0.50f..0.50f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(brightness = v) }
                            }
                            FloatParamSlider("对比度 Contrast", params.contrast, 0.50f..2.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(contrast = v) }
                            }
                            FloatParamSlider("伽马 Gamma", params.gamma, 0.50f..2.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(gamma = v) }
                            }
                            FloatParamSlider("暗部黑位抬升 Black Lift", params.blackLift, 0.00f..0.25f, "%.3f") { v ->
                                onUpdateParams(120L) { it.copy(blackLift = v) }
                            }
                            FloatParamSlider("高光柔和压缩 Roll-off", params.highlightRolloff, 0.00f..0.30f, "%.3f") { v ->
                                onUpdateParams(120L) { it.copy(highlightRolloff = v) }
                            }
                        }
                    }

                    item(key = "color_card") {
                        SectionCard("色彩与冷暖分离 · Color & Split Toning") {
                            FloatParamSlider("饱和度 Saturation", params.saturation, 0.00f..2.50f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(saturation = v) }
                            }
                            FloatParamSlider("暗部冷暖 Shadow B↔R", params.shadowTemp, -1.00f..1.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(shadowTemp = v) }
                            }
                            FloatParamSlider("高光冷暖 Highlight B↔R", params.highlightTemp, -1.00f..1.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(highlightTemp = v) }
                            }
                            FloatParamSlider("绿色偏青 Green → Cyan", params.greenCyan, -1.00f..1.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(greenCyan = v) }
                            }
                            FloatParamSlider("全局色相 Hue (°)", params.hueShift, -30.0f..30.0f, "%.1f°") { v ->
                                onUpdateParams(120L) { it.copy(hueShift = v) }
                            }
                        }
                    }

                    item(key = "optics_card") {
                        SectionCard("低分与老镜头质感 · Lo-Fi Optics") {
                            SwitchRow("启用降采样回弹 (老 DV 软边缘)", params.downscaleEnabled) { on ->
                                onUpdateParams(0L) { it.copy(downscaleEnabled = on) }
                            }
                            if (params.downscaleEnabled) {
                                IntParamSlider("降采样宽度 (px)", params.downscaleWidth, 640..1920, "%d px") { v ->
                                    onUpdateParams(120L) { it.copy(downscaleWidth = v) }
                                }
                            }
                            FloatParamSlider("柔光光晕透明度 Bloom", params.bloomOpacity, 0.00f..1.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(bloomOpacity = v) }
                            }
                            if (params.bloomOpacity > 0.005f) {
                                IntParamSlider("光晕阈值 Threshold", params.bloomThreshold, 100..245, "%d") { v ->
                                    onUpdateParams(120L) { it.copy(bloomThreshold = v) }
                                }
                                FloatParamSlider("光晕半径 Sigma", params.bloomSigma, 1.0f..40.0f, "%.1f") { v ->
                                    onUpdateParams(120L) { it.copy(bloomSigma = v) }
                                }
                            }
                            IntParamSlider("色散紫边 · 水平 CA H", params.caH, -12..12, "%d px") { v ->
                                onUpdateParams(120L) { it.copy(caH = v) }
                            }
                            IntParamSlider("色散紫边 · 垂直 CA V", params.caV, -12..12, "%d px") { v ->
                                onUpdateParams(120L) { it.copy(caV = v) }
                            }
                            IntParamSlider("胶片颗粒 Grain", params.grainStrength, 0..40, "%d") { v ->
                                onUpdateParams(120L) { it.copy(grainStrength = v) }
                            }
                            FloatParamSlider("四角暗角 Vignette", params.vignetteAngle, 0.00f..1.15f, "%.3f rad") { v ->
                                onUpdateParams(120L) { it.copy(vignetteAngle = v) }
                            }
                        }
                    }
                }

                ControlTab.RETRO_FX -> {
                    item(key = "step_print_card") {
                        SectionCard("时间动态与抽帧 · Motion & Step-Print") {
                            SwitchRow("启用王家卫抽帧 (视频导出时生效)", params.stepPrintEnabled) { on ->
                                onUpdateParams(0L) { it.copy(stepPrintEnabled = on) }
                            }
                            IntParamSlider("抽帧帧率 Step FPS", params.stepFps, 10..24, "%d fps") { v ->
                                onUpdateParams(60L) { it.copy(stepFps = v) }
                            }
                            IntParamSlider("残像混合帧数 tmix", params.tmixFrames, 2..10, "%d 帧") { v ->
                                onUpdateParams(60L) { it.copy(tmixFrames = v) }
                            }
                            CompactTextField(
                                label = "残像权重 tmix Weights",
                                value = params.tmixWeights,
                                onValueChange = { txt -> onUpdateParams(200L) { it.copy(tmixWeights = txt) } }
                            )
                            Spacer(Modifier.height(4.dp))
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Text("输出帧率", color = LoFiColors.TextSecondary, fontSize = 12.sp)
                                listOf("original" to "原帧率", "24" to "24 fps", "18" to "18 fps").forEach { (k, label) ->
                                    SelectChip(
                                        label = label,
                                        selected = params.fpsMode == k,
                                        onClick = { onUpdateParams(0L) { it.copy(fpsMode = k) } }
                                    )
                                }
                            }
                        }
                    }

                    item(key = "retro_fx_card") {
                        SectionCard("复古特效与播放质感 · Retro FX & Playback") {
                            // VLC Playback
                            SwitchRow("VLC 怀旧/低码率回放质感", params.vlcEnabled) { on ->
                                onUpdateParams(0L) { it.copy(vlcEnabled = on) }
                            }
                            if (params.vlcEnabled) {
                                FloatParamSlider("回放模拟强度", params.vlcIntensity, 0.00f..1.00f, "%.2f") { v ->
                                    onUpdateParams(120L) { it.copy(vlcIntensity = v) }
                                }
                            }

                            // CRT Scanlines
                            SwitchRow("老式 CRT 扫描线", params.crtEnabled) { on ->
                                onUpdateParams(0L) { it.copy(crtEnabled = on) }
                            }
                            if (params.crtEnabled) {
                                IntParamSlider("扫描线间距", params.crtSpacing, 2..4, "%d px") { v ->
                                    onUpdateParams(120L) { it.copy(crtSpacing = v) }
                                }
                                FloatParamSlider("扫描线深度", params.crtDepth, 0.00f..0.60f, "%.2f") { v ->
                                    onUpdateParams(120L) { it.copy(crtDepth = v) }
                                }
                            }

                            // Edge Light Leak
                            SwitchRow("胶片边缘漏光 (暖橙红)", params.lightLeakEnabled) { on ->
                                onUpdateParams(0L) { it.copy(lightLeakEnabled = on) }
                            }
                            if (params.lightLeakEnabled) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    Text("漏光位置", color = LoFiColors.TextSecondary, fontSize = 12.sp)
                                    SelectChip(
                                        label = "左边缘",
                                        selected = params.lightLeakSide == "left",
                                        onClick = { onUpdateParams(0L) { it.copy(lightLeakSide = "left") } }
                                    )
                                    SelectChip(
                                        label = "右边缘",
                                        selected = params.lightLeakSide == "right",
                                        onClick = { onUpdateParams(0L) { it.copy(lightLeakSide = "right") } }
                                    )
                                }
                                FloatParamSlider("漏光强度", params.lightLeakIntensity, 0.00f..1.00f, "%.2f") { v ->
                                    onUpdateParams(120L) { it.copy(lightLeakIntensity = v) }
                                }
                            }

                            // Date Stamp
                            SwitchRow("右下角复古日期戳 (Date Stamp)", params.dateStampEnabled) { on ->
                                onUpdateParams(0L) { it.copy(dateStampEnabled = on) }
                            }
                            if (params.dateStampEnabled) {
                                CompactTextField(
                                    label = "日期文本",
                                    value = params.dateStampText,
                                    onValueChange = { txt -> onUpdateParams(150L) { it.copy(dateStampText = txt) } }
                                )
                            }

                            // VHS Bottom Head-Switch Tracking
                            SwitchRow("磁带底边扰动与边缘软化", params.vhsHeadSwitchEnabled) { on ->
                                onUpdateParams(0L) { it.copy(vhsHeadSwitchEnabled = on) }
                            }
                            if (params.vhsHeadSwitchEnabled) {
                                FloatParamSlider("磁带扰动强度", params.vhsHeadSwitchIntensity, 0.00f..1.00f, "%.2f") { v ->
                                    onUpdateParams(120L) { it.copy(vhsHeadSwitchIntensity = v) }
                                }
                            }

                            // Film Dust / Projector Specks & Lint Hair
                            FloatParamSlider("胶片灰尘 / 杂点 Film Dust", params.filmDust, 0.00f..1.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(filmDust = v) }
                            }

                            // Film Scratches (vertical drifting continuous/dashed scratches & curved filaments)
                            FloatParamSlider("胶片划痕 Film Scratches", params.filmScratch, 0.00f..1.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(filmScratch = v) }
                            }

                            // Brightness Flicker (vintage projector lamp/shutter exposure breathing)
                            FloatParamSlider("亮度闪烁 Brightness Flicker", params.brightnessFlicker, 0.00f..1.00f, "%.2f") { v ->
                                onUpdateParams(120L) { it.copy(brightnessFlicker = v) }
                            }
                        }
                    }
                }

                ControlTab.CUSTOM_TEXT -> {
                    item(key = "custom_text_card") {
                        CustomTextCard(
                            params = params,
                            onUpdateParams = onUpdateParams,
                            onQuickCustomText = onQuickCustomText
                        )
                    }
                }
            }
        }
    }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun CustomTextCard(
    params: FilterParams,
    onUpdateParams: (Long, (FilterParams) -> FilterParams) -> Unit,
    onQuickCustomText: (String) -> Unit
) {
    var advancedExpanded by remember { mutableStateOf(false) }

    SectionCard("自定义自由文字层 · Custom Free Text") {
        SwitchRow("启用自定义自由文字层", params.customTextEnabled) { on ->
            onUpdateParams(0L) { it.copy(customTextEnabled = on) }
        }

        // Priority 1: Direct text input (auto-enables when non-blank)
        CompactTextField(
            label = "画面叠字内容（输入或点快捷按钮自动开启）",
            value = params.customTextContent,
            placeholder = "例如：深夜散步 · VOL.01",
            onValueChange = { txt ->
                onUpdateParams(120L) { p ->
                    p.copy(
                        customTextContent = txt,
                        customTextEnabled = if (txt.isNotBlank()) true else p.customTextEnabled
                    )
                }
            }
        )

        // Priority 2: One-click quick fill buttons
        Text("一键快捷填字", color = LoFiColors.TextMuted, fontSize = 11.sp)
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Presets.QUICK_TEXT_TEMPLATES.forEach { (label, content) ->
                Surface(
                    onClick = { onQuickCustomText(content) },
                    shape = RoundedCornerShape(8.dp),
                    color = LoFiColors.BgElevated,
                    border = BorderStroke(1.dp, LoFiColors.AccentAmber.copy(alpha = 0.55f))
                ) {
                    Text(
                        text = label,
                        color = LoFiColors.AccentAmber,
                        fontSize = 11.sp,
                        fontWeight = FontWeight.Medium,
                        modifier = Modifier.padding(horizontal = 9.dp, vertical = 6.dp)
                    )
                }
            }
        }

        // Priority 3: Position (auto-enables when tapped)
        Text("位置（自动保留 4.5%~5% 安全边距）", color = LoFiColors.TextMuted, fontSize = 11.sp)
        FlowRow(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            listOf(
                "top_left" to "左上",
                "top_right" to "右上",
                "bottom_left" to "左下",
                "bottom_right" to "右下",
                "center" to "居中"
            ).forEach { (posKey, posLabel) ->
                SelectChip(
                    label = posLabel,
                    selected = params.customTextPosition == posKey,
                    onClick = {
                        onUpdateParams(0L) { p ->
                            p.copy(
                                customTextPosition = posKey,
                                customTextEnabled = if (p.customTextContent.isNotBlank()) true else p.customTextEnabled
                            )
                        }
                    }
                )
            }
        }

        // Priority 4: Font Size (auto-enables)
        IntParamSlider("字号 (1080p 基准)", params.customTextSize, 14..120, "%d pt") { v ->
            onUpdateParams(100L) { p ->
                p.copy(
                    customTextSize = v,
                    customTextEnabled = if (p.customTextContent.isNotBlank()) true else p.customTextEnabled
                )
            }
        }

        // Priority 5: Color swatches + Hex
        Text("文字颜色", color = LoFiColors.TextMuted, fontSize = 11.sp)
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.fillMaxWidth()
        ) {
            listOf(
                "#FFFFFF" to Color.White,
                "#FF7A1A" to Color(0xFFFF7A1A),
                "#FFD866" to Color(0xFFFFD866),
                "#4CC9B0" to Color(0xFF4CC9B0),
                "#FF6B81" to Color(0xFFFF6B81),
                "#9EDBFF" to Color(0xFF9EDBFF)
            ).forEach { (hex, col) ->
                val selected = params.customTextColor.equals(hex, ignoreCase = true)
                Box(
                    modifier = Modifier
                        .size(28.dp)
                        .clip(CircleShape)
                        .background(col)
                        .clickable {
                            onUpdateParams(0L) { p ->
                                p.copy(
                                    customTextColor = hex,
                                    customTextEnabled = if (p.customTextContent.isNotBlank()) true else p.customTextEnabled
                                )
                            }
                        }
                        .padding(2.dp)
                ) {
                    if (selected) {
                        Box(
                            modifier = Modifier
                                .matchParentSize()
                                .background(Color.Transparent, CircleShape)
                                .padding(3.dp)
                                .background(Color(0x88000000), CircleShape)
                        )
                    }
                }
            }
        }

        // Collapsible advanced XY / border / shadow / time window
        Surface(
            onClick = { advancedExpanded = !advancedExpanded },
            shape = RoundedCornerShape(8.dp),
            color = LoFiColors.BgElevated
        ) {
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 10.dp, vertical = 8.dp)
            ) {
                Text(
                    text = "高级选项（XY 微调 / 描边阴影 / 生效时间段）",
                    color = LoFiColors.TextSecondary,
                    fontSize = 11.sp,
                    modifier = Modifier.weight(1f)
                )
                Icon(
                    imageVector = if (advancedExpanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                    contentDescription = null,
                    tint = LoFiColors.TextSecondary,
                    modifier = Modifier.size(18.dp)
                )
            }
        }

        AnimatedVisibility(visible = advancedExpanded) {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                IntParamSlider("X 坐标微调", params.customTextOffsetX, -400..400, "%d px") { v ->
                    onUpdateParams(100L) { it.copy(customTextOffsetX = v) }
                }
                IntParamSlider("Y 坐标微调", params.customTextOffsetY, -400..400, "%d px") { v ->
                    onUpdateParams(100L) { it.copy(customTextOffsetY = v) }
                }
                IntParamSlider("文字描边宽度", params.customTextBorder, 0..8, "%d px") { v ->
                    onUpdateParams(100L) { it.copy(customTextBorder = v) }
                }
                SwitchRow("文字投影阴影", params.customTextShadow) { on ->
                    onUpdateParams(0L) { it.copy(customTextShadow = on) }
                }
                FloatParamSlider("起始秒数 (0=片头)", params.customTextStart, 0f..60f, "%.1f s") { v ->
                    onUpdateParams(120L) { it.copy(customTextStart = v) }
                }
                FloatParamSlider("结束秒数 (0=全程)", params.customTextEnd, 0f..60f, "%.1f s") { v ->
                    onUpdateParams(120L) { it.copy(customTextEnd = v) }
                }
            }
        }
    }
}

@Composable
private fun SectionCard(
    title: String,
    content: @Composable () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(12.dp),
        color = LoFiColors.BgCard,
        border = BorderStroke(1.dp, LoFiColors.Border),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            verticalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.padding(12.dp)
        ) {
            Text(
                text = title,
                color = LoFiColors.AccentTeal,
                fontSize = 12.sp,
                fontWeight = FontWeight.Bold,
                letterSpacing = 0.4.sp
            )
            content()
        }
    }
}

@Composable
private fun SwitchRow(
    label: String,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit
) {
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier.fillMaxWidth()
    ) {
        Text(
            text = label,
            color = LoFiColors.TextPrimary,
            fontSize = 12.sp,
            modifier = Modifier.weight(1f)
        )
        Switch(
            checked = checked,
            onCheckedChange = onCheckedChange,
            colors = SwitchDefaults.colors(
                checkedThumbColor = Color(0xFF0A1412),
                checkedTrackColor = LoFiColors.AccentTeal,
                uncheckedThumbColor = LoFiColors.TextMuted,
                uncheckedTrackColor = LoFiColors.BgElevated
            )
        )
    }
}

@Composable
private fun SelectChip(
    label: String,
    selected: Boolean,
    onClick: () -> Unit
) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(8.dp),
        color = if (selected) LoFiColors.AccentTeal.copy(alpha = 0.18f) else LoFiColors.BgElevated,
        border = BorderStroke(1.dp, if (selected) LoFiColors.AccentTeal else LoFiColors.Border)
    ) {
        Text(
            text = label,
            color = if (selected) LoFiColors.AccentTeal else LoFiColors.TextSecondary,
            fontSize = 11.sp,
            fontWeight = if (selected) FontWeight.SemiBold else FontWeight.Normal,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
        )
    }
}

@Composable
private fun FloatParamSlider(
    label: String,
    value: Float,
    range: ClosedFloatingPointRange<Float>,
    format: String,
    onValueChange: (Float) -> Unit
) {
    var showEditDialog by remember { mutableStateOf(false) }
    val commitHistory = LocalHistoryCommit.current

    Column(modifier = Modifier.fillMaxWidth()) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(
                text = label,
                color = LoFiColors.TextSecondary,
                fontSize = 12.sp,
                modifier = Modifier.weight(1f)
            )
            Surface(
                onClick = { showEditDialog = true },
                shape = RoundedCornerShape(6.dp),
                color = LoFiColors.BgElevated,
                border = BorderStroke(0.5.dp, LoFiColors.Border)
            ) {
                Text(
                    text = format.format(value),
                    color = LoFiColors.AccentTeal,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
                )
            }
        }
        Slider(
            value = value.coerceIn(range.start, range.endInclusive),
            onValueChange = onValueChange,
            onValueChangeFinished = commitHistory,
            valueRange = range,
            colors = SliderDefaults.colors(
                thumbColor = LoFiColors.AccentTeal,
                activeTrackColor = LoFiColors.AccentTeal,
                inactiveTrackColor = LoFiColors.Border
            ),
            modifier = Modifier
                .fillMaxWidth()
                .height(32.dp)
        )
    }

    if (showEditDialog) {
        NumericInputDialog(
            title = label,
            initialText = "%.3f".format(value).trimEnd('0').trimEnd('.'),
            rangeHint = "范围：${"%.2f".format(range.start)} ~ ${"%.2f".format(range.endInclusive)}（超界自动钳制）",
            onDismiss = { showEditDialog = false },
            onConfirm = { raw ->
                raw.toFloatOrNull()?.let { parsed ->
                    onValueChange(parsed.coerceIn(range.start, range.endInclusive))
                    commitHistory()
                }
                showEditDialog = false
            }
        )
    }
}

@Composable
private fun IntParamSlider(
    label: String,
    value: Int,
    range: IntRange,
    format: String,
    onValueChange: (Int) -> Unit
) {
    var showEditDialog by remember { mutableStateOf(false) }
    val commitHistory = LocalHistoryCommit.current

    Column(modifier = Modifier.fillMaxWidth()) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.fillMaxWidth()
        ) {
            Text(
                text = label,
                color = LoFiColors.TextSecondary,
                fontSize = 12.sp,
                modifier = Modifier.weight(1f)
            )
            Surface(
                onClick = { showEditDialog = true },
                shape = RoundedCornerShape(6.dp),
                color = LoFiColors.BgElevated,
                border = BorderStroke(0.5.dp, LoFiColors.Border)
            ) {
                Text(
                    text = format.format(value),
                    color = LoFiColors.AccentTeal,
                    fontSize = 11.sp,
                    fontWeight = FontWeight.Medium,
                    modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
                )
            }
        }
        Slider(
            value = value.coerceIn(range.first, range.last).toFloat(),
            onValueChange = { onValueChange(it.roundToInt().coerceIn(range.first, range.last)) },
            onValueChangeFinished = commitHistory,
            valueRange = range.first.toFloat()..range.last.toFloat(),
            colors = SliderDefaults.colors(
                thumbColor = LoFiColors.AccentTeal,
                activeTrackColor = LoFiColors.AccentTeal,
                inactiveTrackColor = LoFiColors.Border
            ),
            modifier = Modifier
                .fillMaxWidth()
                .height(32.dp)
        )
    }

    if (showEditDialog) {
        NumericInputDialog(
            title = label,
            initialText = value.toString(),
            rangeHint = "范围：${range.first} ~ ${range.last}（超界自动钳制）",
            onDismiss = { showEditDialog = false },
            onConfirm = { raw ->
                raw.toFloatOrNull()?.let { parsed ->
                    onValueChange(parsed.roundToInt().coerceIn(range.first, range.last))
                    commitHistory()
                }
                showEditDialog = false
            }
        )
    }
}

@Composable
private fun NumericInputDialog(
    title: String,
    initialText: String,
    rangeHint: String,
    onDismiss: () -> Unit,
    onConfirm: (String) -> Unit
) {
    var text by remember { mutableStateOf(initialText) }
    AlertDialog(
        onDismissRequest = onDismiss,
        containerColor = LoFiColors.BgCard,
        titleContentColor = LoFiColors.TextPrimary,
        textContentColor = LoFiColors.TextSecondary,
        title = { Text(title, fontSize = 15.sp, fontWeight = FontWeight.Bold) },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text(rangeHint, fontSize = 12.sp, color = LoFiColors.TextMuted)
                OutlinedTextField(
                    value = text,
                    onValueChange = { text = it },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = LoFiColors.AccentTeal,
                        unfocusedBorderColor = LoFiColors.Border,
                        focusedTextColor = LoFiColors.TextPrimary,
                        unfocusedTextColor = LoFiColors.TextPrimary
                    ),
                    modifier = Modifier.fillMaxWidth()
                )
            }
        },
        confirmButton = {
            TextButton(onClick = { onConfirm(text.trim()) }) {
                Text("应用", color = LoFiColors.AccentTeal, fontWeight = FontWeight.Bold)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("取消", color = LoFiColors.TextSecondary)
            }
        }
    )
}

@Composable
private fun CompactTextField(
    label: String,
    value: String,
    placeholder: String = "",
    onValueChange: (String) -> Unit
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        label = { Text(label, fontSize = 11.sp) },
        placeholder = if (placeholder.isNotEmpty()) {
            { Text(placeholder, fontSize = 12.sp, color = LoFiColors.TextMuted) }
        } else null,
        singleLine = true,
        colors = OutlinedTextFieldDefaults.colors(
            focusedBorderColor = LoFiColors.AccentTeal,
            unfocusedBorderColor = LoFiColors.Border,
            focusedLabelColor = LoFiColors.AccentTeal,
            unfocusedLabelColor = LoFiColors.TextMuted,
            focusedTextColor = LoFiColors.TextPrimary,
            unfocusedTextColor = LoFiColors.TextPrimary,
            cursorColor = LoFiColors.AccentTeal
        ),
        modifier = Modifier.fillMaxWidth()
    )
}
