package app.immersiontools

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp

/** The desktop app's sepia palette (`gui/theme.py`). */
private val SepiaLight = lightColorScheme(
    primary = Color(0xFF9A5B2E),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFECD9C2),
    onPrimaryContainer = Color(0xFF6F3F1A),
    secondaryContainer = Color(0xFFECE2C8),
    onSecondaryContainer = Color(0xFF3B3226),
    background = Color(0xFFF4ECD8),
    onBackground = Color(0xFF3B3226),
    surface = Color(0xFFFBF6E9),
    onSurface = Color(0xFF3B3226),
    surfaceVariant = Color(0xFFECE2C8),
    onSurfaceVariant = Color(0xFF6B5D49),
    surfaceContainerLow = Color(0xFFFBF6E9),
    surfaceContainer = Color(0xFFFBF6E9),
    surfaceContainerHigh = Color(0xFFFBF6E9),
    surfaceContainerHighest = Color(0xFFECE2C8),
    outline = Color(0xFF9A8B72),
    outlineVariant = Color(0xFFDDD0B4),
    inverseSurface = Color(0xFF3B3226),
    inverseOnSurface = Color(0xFFF4ECD8),
    inversePrimary = Color(0xFFDD9A63),
    error = Color(0xFFB91C1C),
    errorContainer = Color(0xFFF6DDD3),
    onErrorContainer = Color(0xFF7F1D1D),
)

/** Its dark counterpart; the desktop app has none. */
private val SepiaDark = darkColorScheme(
    primary = Color(0xFFDD9A63),
    onPrimary = Color(0xFF2E1807),
    primaryContainer = Color(0xFF58361D),
    onPrimaryContainer = Color(0xFFF7DCC3),
    secondaryContainer = Color(0xFF3D3226),
    onSecondaryContainer = Color(0xFFF0E6D2),
    background = Color(0xFF1D1712),
    onBackground = Color(0xFFF0E6D2),
    surface = Color(0xFF29211A),
    onSurface = Color(0xFFF0E6D2),
    surfaceVariant = Color(0xFF3D3226),
    onSurfaceVariant = Color(0xFFCBBB9F),
    surfaceContainerLow = Color(0xFF29211A),
    surfaceContainer = Color(0xFF30271F),
    surfaceContainerHigh = Color(0xFF30271F),
    surfaceContainerHighest = Color(0xFF3D3226),
    outline = Color(0xFF94856C),
    outlineVariant = Color(0xFF4C4033),
    inverseSurface = Color(0xFFF0E6D2),
    inverseOnSurface = Color(0xFF3B3226),
    inversePrimary = Color(0xFF9A5B2E),
    error = Color(0xFFF2948A),
    errorContainer = Color(0xFF55251F),
    onErrorContainer = Color(0xFFF9D6D0),
)

/** Colors Material has no role for. */
class ExtraColors(val success: Color, val successContainer: Color, val warningContainer: Color, val onWarningContainer: Color)

private val LightExtras = ExtraColors(Color(0xFF2F6B2B), Color(0xFFDDE8CC), Color(0xFFF5E3B3), Color(0xFF6B4300))
private val DarkExtras = ExtraColors(Color(0xFF9CCB92), Color(0xFF2C3D26), Color(0xFF4A3A14), Color(0xFFF3D998))
val LocalExtraColors = staticCompositionLocalOf { LightExtras }

/** Marks on the photo; the same in light and dark because the photo is. */
class PhotoColors(val found: Color, val picked: Color)

val LocalPhotoColors = staticCompositionLocalOf { PhotoColors(Color(0x2EFFB300), Color(0x73FF8A1F)) }

val Inter = FontFamily(
    Font(R.font.inter_regular),
    Font(R.font.inter_medium, FontWeight.Medium),
    Font(R.font.inter_semibold, FontWeight.SemiBold),
)

private val InterTypography = Typography().run {
    fun TextStyle.inter() = copy(fontFamily = Inter)
    copy(
        headlineSmall = headlineSmall.inter(), titleLarge = titleLarge.inter().copy(fontWeight = FontWeight.SemiBold),
        titleMedium = titleMedium.inter().copy(fontWeight = FontWeight.SemiBold), titleSmall = titleSmall.inter(),
        bodyLarge = bodyLarge.inter(), bodyMedium = bodyMedium.inter(), bodySmall = bodySmall.inter(),
        labelLarge = labelLarge.inter(), labelMedium = labelMedium.inter(), labelSmall = labelSmall.inter(),
    )
}

private val Rounded = Shapes(small = RoundedCornerShape(10.dp), medium = RoundedCornerShape(16.dp), large = RoundedCornerShape(24.dp))

@Composable
fun AppTheme(dark: Boolean = isSystemInDarkTheme(), content: @Composable () -> Unit) {
    CompositionLocalProvider(LocalExtraColors provides if (dark) DarkExtras else LightExtras) {
        MaterialTheme(if (dark) SepiaDark else SepiaLight, shapes = Rounded, typography = InterTypography, content = content)
    }
}
