package app.immersiontools

import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.immersiontools.core.Fix
import app.immersiontools.core.MiningState
import app.immersiontools.core.StatusKind
import app.immersiontools.core.selectedText

@Composable
fun MiningSheet(
    state: MiningState,
    downloading: Boolean,
    onTapWord: (Int) -> Unit,
    onExtend: (Int) -> Unit,
    onEdited: (String) -> Unit,
    onAdd: () -> Unit,
    onFix: (Fix) -> Unit,
    onClose: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var editing by rememberSaveable(state.line) { mutableStateOf(false) }
    var draft by rememberSaveable(state.line) { mutableStateOf(state.line) }

    Surface(modifier.fillMaxWidth(), shadowElevation = 8.dp) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Column(
                Modifier.heightIn(max = 280.dp).verticalScroll(rememberScrollState()),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                if (editing) {
                    OutlinedTextField(draft, { draft = it }, Modifier.fillMaxWidth(), label = { Text("Fix the text") })
                } else {
                    TappableLine(state, onTapWord, onExtend)
                    Text(
                        if (state.translating) waiting(downloading) else state.translation,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                    val selection = state.selection
                    if (selection == null) {
                        Text(
                            "Tap a word to focus the card on it. Hold another word for a phrase.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                        )
                    } else {
                        val word = selectedText(state.line, state.tokens, selection)
                        val gloss = if (state.glossing) waiting(downloading) else state.gloss
                        Text("$word: $gloss", style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    }
                }
            }
            state.status?.let { status ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        status.text,
                        Modifier.weight(1f),
                        color = when (status.kind) {
                            StatusKind.INFO -> MaterialTheme.colorScheme.onSurfaceVariant
                            StatusKind.OK -> Colors.Success
                            StatusKind.WARNING -> Colors.Warning
                            StatusKind.ERROR -> MaterialTheme.colorScheme.error
                        },
                    )
                    when (status.fix) {
                        Fix.NONE -> Unit
                        Fix.GRANT_PERMISSION -> TextButton({ onFix(status.fix) }) { Text("Allow") }
                        Fix.OPEN_SETTINGS -> TextButton({ onFix(status.fix) }) { Text("Settings") }
                    }
                }
            }
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (editing) {
                    TextButton({ editing = false; draft = state.line }) { Text("Cancel") }
                    Button({ editing = false; if (draft.isNotBlank() && draft != state.line) onEdited(draft) }) { Text("Done") }
                } else {
                    TextButton(onClose) { Text("Close") }
                    TextButton({ editing = true }) { Text("Edit") }
                    Button(onAdd, Modifier.weight(1f), enabled = !state.adding) { Text("Add to Anki") }
                }
            }
        }
    }
}

private fun waiting(downloading: Boolean) =
    if (downloading) "Downloading the language model (about 30 MB, first time only)…" else "Translating…"

/** The sentence as normal text whose words can be tapped or held. */
@Composable
private fun TappableLine(state: MiningState, onTapWord: (Int) -> Unit, onExtend: (Int) -> Unit) {
    var layout by remember { mutableStateOf<TextLayoutResult?>(null) }
    val tokens by rememberUpdatedState(state.tokens)
    val tap by rememberUpdatedState(onTapWord)
    val extend by rememberUpdatedState(onExtend)

    fun tokenAt(position: Offset): Int? {
        val text = layout ?: return null
        val offset = text.getOffsetForPosition(position)
        // The nearest gap between characters can be on either side of the one touched.
        val left = if (offset > 0) text.getBoundingBox(offset - 1) else null
        val index = if (left != null && position.x in left.left..left.right && position.y in left.top..left.bottom) offset - 1 else offset
        return tokens.indexOfFirst { index in it.start until it.end }.takeIf { it >= 0 }
    }

    val text = buildAnnotatedString {
        append(state.line)
        val selection = state.selection ?: return@buildAnnotatedString
        addStyle(
            SpanStyle(background = Colors.SelectedToken, fontWeight = FontWeight.Bold),
            state.tokens[selection.first].start,
            state.tokens[selection.last].end,
        )
    }
    Text(
        text,
        Modifier.fillMaxWidth().pointerInput(Unit) {
            detectTapGestures(
                onTap = { tokenAt(it)?.let(tap) },
                onLongPress = { tokenAt(it)?.let(extend) },
            )
        },
        fontSize = 22.sp,
        lineHeight = 36.sp,
        onTextLayout = { layout = it },
    )
}
