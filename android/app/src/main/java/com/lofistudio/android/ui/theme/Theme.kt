package com.lofistudio.android.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

object LoFiColors {
    val BgRoot = Color(0xFF111317)
    val BgSurface = Color(0xFF171A21)
    val BgCard = Color(0xFF1D222B)
    val BgElevated = Color(0xFF232936)
    val Border = Color(0xFF2E3646)
    val BorderActive = Color(0xFF4CC9B0)
    val AccentTeal = Color(0xFF4CC9B0)
    val AccentAmber = Color(0xFFF5A962)
    val AccentRose = Color(0xFFE06C75)
    val TextPrimary = Color(0xFFE6ECF5)
    val TextSecondary = Color(0xFF9BA7BA)
    val TextMuted = Color(0xFF6B778C)
}

private val LoFiDarkScheme = darkColorScheme(
    primary = LoFiColors.AccentTeal,
    onPrimary = Color(0xFF0A1412),
    secondary = LoFiColors.AccentAmber,
    onSecondary = Color(0xFF1A1208),
    tertiary = Color(0xFF68B5E8),
    background = LoFiColors.BgRoot,
    onBackground = LoFiColors.TextPrimary,
    surface = LoFiColors.BgSurface,
    onSurface = LoFiColors.TextPrimary,
    surfaceVariant = LoFiColors.BgCard,
    onSurfaceVariant = LoFiColors.TextSecondary,
    outline = LoFiColors.Border,
    error = LoFiColors.AccentRose,
    onError = Color.White
)

@Composable
fun LoFiStudioTheme(content: @Composable () -> Unit) {
    MaterialTheme(
        colorScheme = LoFiDarkScheme,
        content = content
    )
}
