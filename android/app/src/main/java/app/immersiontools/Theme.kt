package app.immersiontools

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color

/** The desktop app's sepia palette (`gui/theme.py`). */
object Colors {
    private val Accent = Color(0xFF9A5B2E)
    private val Text = Color(0xFF3B3226)
    private val Surface = Color(0xFFFBF6E9)
    val Success = Color(0xFF3F7D3A)
    val Warning = Color(0xFFA16207)
    val FoundWord = Color(0x40FFC400)
    val PickedWord = Color(0x80FF7800)
    val SelectedToken = Color(0x599A5B2E)

    val scheme = lightColorScheme(
        primary = Accent,
        onPrimary = Color.White,
        secondaryContainer = Color(0xFFECE2C8),
        onSecondaryContainer = Text,
        background = Color(0xFFF4ECD8),
        onBackground = Text,
        surface = Surface,
        onSurface = Text,
        onSurfaceVariant = Color(0xFF6B5D49),
        surfaceContainer = Surface,
        surfaceContainerHighest = Color(0xFFECE2C8),
        outline = Color(0xFF9A8B72),
        error = Color(0xFFB91C1C),
    )
}

@Composable
fun AppTheme(content: @Composable () -> Unit) = MaterialTheme(colorScheme = Colors.scheme, content = content)
