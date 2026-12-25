package app.immersiontools

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Button
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

/** The photo to pick text from. [line] is the text picked earlier, which can be reopened. */
@Composable
fun PhotoScreen(
    state: PhotoState,
    line: String,
    language: String,
    onLanguage: (String) -> Unit,
    onTapWord: (Int) -> Unit,
    onDragWords: (Int, Int) -> Unit,
    onReopen: () -> Unit,
    onClear: () -> Unit,
    onRetake: () -> Unit,
    onGallery: () -> Unit,
    onSettings: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val photo = state.photo ?: return
    val placement = state.placement ?: return
    Column(modifier.fillMaxSize()) {
        MainBar(language, onLanguage, onSettings, onRetake)
        Box(Modifier.weight(1f).fillMaxWidth()) {
            PhotoView(photo, placement, state.page, state.picked, onTapWord, onDragWords, onTapEmpty = {})
            if (state.reading) {
                if (state.progress > 0) LinearProgressIndicator({ state.progress }, Modifier.fillMaxWidth())
                else LinearProgressIndicator(Modifier.fillMaxWidth())
                Pill("Reading text…", Modifier.align(Alignment.TopCenter))
            } else if (state.error == null && !state.everPicked) {
                Pill("Tap a sentence or drag across words", Modifier.align(Alignment.TopCenter))
            }
            if (state.error != null) {
                Surface(
                    Modifier.align(Alignment.Center).padding(24.dp),
                    MaterialTheme.shapes.large,
                    shadowElevation = 8.dp,
                ) {
                    Column(Modifier.padding(24.dp), Arrangement.spacedBy(12.dp), Alignment.CenterHorizontally) {
                        Text(state.error, style = MaterialTheme.typography.bodyLarge)
                        Button(onRetake, Modifier.fillMaxWidth()) { Text("Retake") }
                        OutlinedButton(onGallery, Modifier.fillMaxWidth()) { Text("Choose another photo") }
                    }
                }
            }
        }
        if (state.picked != null && line.isNotEmpty()) {
            Surface(Modifier.fillMaxWidth(), shadowElevation = 12.dp) {
                Row(
                    Modifier.clickable(onClickLabel = "Open the sentence", onClick = onReopen).heightIn(min = 64.dp).padding(start = 20.dp, end = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Text(
                        line,
                        Modifier.weight(1f),
                        style = MaterialTheme.typography.bodyLarge,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                    )
                    Text("Open", Modifier.padding(start = 12.dp), MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.labelLarge)
                    ActionIcon(R.drawable.ic_close, "Clear sentence", onClear)
                }
            }
        }
    }
}

@Composable
private fun Pill(text: String, modifier: Modifier) {
    Text(
        text,
        modifier.padding(16.dp).clip(CircleShape).background(Color(0xCC000000)).padding(horizontal = 18.dp, vertical = 10.dp)
            .semantics { liveRegion = LiveRegionMode.Polite },
        color = Color.White,
        style = MaterialTheme.typography.labelLarge,
    )
}
