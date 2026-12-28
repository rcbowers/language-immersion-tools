package app.immersiontools

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.gestures.detectDragGesturesAfterLongPress
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.immersiontools.core.Fix
import app.immersiontools.core.MiningState
import app.immersiontools.core.Selection
import app.immersiontools.core.StatusKind
import app.immersiontools.core.selectedText

/** What can be done on the text page. */
class TextActions(
    val tapWord: (Int) -> Unit,
    val holdWord: (Int) -> Unit,
    val selectWords: (Int, Int) -> Unit,
    val clearSelection: () -> Unit,
    val editLine: (String) -> Unit,
    val editTranslation: (String) -> Unit,
    val editGloss: (String) -> Unit,
    val add: () -> Unit,
    val chooseDeck: () -> Unit,
    val fix: (Fix) -> Unit,
)

private enum class Editing(val label: String) { SENTENCE("Fix the text"), TRANSLATION("Translation"), WORD("Word translation") }

/** The picked text, its translation and the card made from it. [strip] leads back to the photo. */
@Composable
fun TextPage(
    state: MiningState,
    deck: String,
    downloading: Boolean,
    actions: TextActions,
    modifier: Modifier = Modifier,
    strip: @Composable () -> Unit,
) {
    var editing by rememberSaveable(state.line, state.selection?.first, state.selection?.last) { mutableStateOf<Editing?>(null) }
    var draft by rememberSaveable(stateSaver = TextFieldValue.Saver) { mutableStateOf(TextFieldValue()) }

    fun edit(what: Editing, text: String) {
        draft = TextFieldValue(text, TextRange(text.length))
        editing = what
    }

    fun save() {
        val text = draft.text
        when (editing) {
            Editing.SENTENCE -> if (text.isNotBlank() && text != state.line) actions.editLine(text)
            Editing.TRANSLATION -> if (text != state.translation) actions.editTranslation(text)
            Editing.WORD -> if (text != state.gloss) actions.editGloss(text)
            null -> Unit
        }
        editing = null
    }

    BackHandler(editing != null) { editing = null }

    Column(modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        strip()
        Column(
            Modifier.weight(1f).widthIn(max = 640.dp).fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(start = 20.dp, end = 8.dp, top = 16.dp, bottom = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (editing == Editing.SENTENCE) {
                EditField(draft, Editing.SENTENCE.label) { draft = it }
            } else {
                WithPencil("Fix the text", editing == null, { edit(Editing.SENTENCE, state.line) }) {
                    TappableLine(state, enabled = editing == null, actions)
                }
            }
            if (editing == Editing.TRANSLATION) {
                EditField(draft, Editing.TRANSLATION.label) { draft = it }
            } else {
                WithPencil("Edit translation", editing == null && !state.translating, { edit(Editing.TRANSLATION, state.translation) }) {
                    if (state.translating) Waiting(downloading)
                    else Text(
                        state.translation.ifEmpty { "No translation" },
                        Modifier.padding(vertical = 10.dp),
                        style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
            val selection = state.selection
            when {
                selection == null -> Text(
                    "Tap a word to make a card for it. Hold and slide for a phrase.",
                    Modifier.padding(end = 12.dp),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                editing == Editing.WORD -> EditField(draft, Editing.WORD.label) { draft = it }
                else -> WordCard(
                    selectedText(state.line, state.tokens, selection), state, downloading, editing == null,
                    onEdit = { edit(Editing.WORD, state.gloss) }, onClear = actions.clearSelection,
                )
            }
        }
        Surface(Modifier.fillMaxWidth(), color = MaterialTheme.colorScheme.surface, shadowElevation = 12.dp) {
            Column(Modifier.padding(16.dp), Arrangement.spacedBy(8.dp), Alignment.CenterHorizontally) {
                if (editing != null) {
                    Row(Modifier.widthIn(max = 608.dp).fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        OutlinedButton({ editing = null }, Modifier.weight(1f).heightIn(min = 52.dp)) { Text("Cancel") }
                        Button(::save, Modifier.weight(1f).heightIn(min = 52.dp)) { Text("Save") }
                    }
                } else {
                    StatusMessage(state, actions.fix)
                    AddButton(state, actions.add)
                    TextButton(actions.chooseDeck) {
                        Text(
                            if (deck.isEmpty()) "Choose a deck" else "to $deck",
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                        )
                        Icon(painterResource(R.drawable.ic_arrow_drop_down), "Change deck")
                    }
                }
            }
        }
    }
}

@Composable
private fun WithPencil(label: String, enabled: Boolean, onEdit: () -> Unit, content: @Composable () -> Unit) {
    Row(verticalAlignment = Alignment.Top) {
        Column(Modifier.weight(1f)) { content() }
        ActionIcon(R.drawable.ic_edit, label, onEdit, enabled = enabled)
    }
}

@Composable
internal fun EditField(value: TextFieldValue, label: String, onChange: (TextFieldValue) -> Unit) {
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.requestFocus() }
    OutlinedTextField(
        value, onChange,
        Modifier.fillMaxWidth().padding(end = 12.dp).focusRequester(focus),
        label = { Text(label) },
        textStyle = MaterialTheme.typography.bodyLarge,
    )
}

@Composable
internal fun Waiting(downloading: Boolean) {
    Row(Modifier.padding(vertical = 10.dp), Arrangement.spacedBy(10.dp), Alignment.CenterVertically) {
        CircularProgressIndicator(Modifier.size(18.dp), strokeWidth = 2.dp)
        Text(
            if (downloading) "Downloading the language model (about 30 MB, first time only)…" else "Translating…",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

@Composable
private fun WordCard(word: String, state: MiningState, downloading: Boolean, enabled: Boolean, onEdit: () -> Unit, onClear: () -> Unit) {
    Surface(
        Modifier.fillMaxWidth().padding(end = 12.dp).testTag("word card"),
        MaterialTheme.shapes.medium,
        MaterialTheme.colorScheme.secondaryContainer,
    ) {
        Row(Modifier.padding(start = 16.dp, top = 8.dp, bottom = 8.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(word, style = MaterialTheme.typography.titleLarge)
                WordUseText(state)
                if (state.glossing) Waiting(downloading)
                else Text(state.gloss.ifEmpty { "No translation" }, style = MaterialTheme.typography.bodyLarge)
            }
            ActionIcon(R.drawable.ic_edit, "Edit word translation", onEdit, enabled = enabled && !state.glossing)
            ActionIcon(R.drawable.ic_close, "Clear word", onClear)
        }
    }
}

/** How common the selected word is. */
@Composable
internal fun WordUseText(state: MiningState) {
    val use = state.use ?: return
    Text(use.description, color = MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.labelLarge)
}

/** Problems and progress; that a card was added shows on the button itself. */
@Composable
internal fun StatusMessage(state: MiningState, onFix: (Fix) -> Unit) {
    val status = state.status ?: return
    if (status.kind == StatusKind.OK || state.adding) return
    val (container, content) = when (status.kind) {
        StatusKind.ERROR -> MaterialTheme.colorScheme.errorContainer to MaterialTheme.colorScheme.onErrorContainer
        StatusKind.WARNING -> LocalExtraColors.current.run { warningContainer to onWarningContainer }
        else -> MaterialTheme.colorScheme.secondaryContainer to MaterialTheme.colorScheme.onSecondaryContainer
    }
    MessageBox(status.text, container, content, Modifier.widthIn(max = 608.dp), fixLabel(status.fix)) { onFix(status.fix) }
}

@Composable
private fun AddButton(state: MiningState, onAdd: () -> Unit) {
    val selection = state.selection
    val added = selection in state.added
    val extras = LocalExtraColors.current
    val label = when {
        state.adding -> "Adding…"
        added -> if (selection in state.waiting) "Kept for later" else "Added"
        selection == null -> "Add sentence"
        else -> "Add “${selectedText(state.line, state.tokens, selection)}”"
    }
    Button(
        onAdd,
        Modifier.widthIn(max = 608.dp).fillMaxWidth().heightIn(min = 52.dp),
        enabled = !state.adding && !added,
        colors = if (!added) ButtonDefaults.buttonColors()
        else ButtonDefaults.buttonColors(disabledContainerColor = extras.successContainer, disabledContentColor = extras.success),
    ) {
        if (added && !state.adding) Icon(painterResource(R.drawable.ic_check), null, Modifier.padding(end = 8.dp))
        Text(label, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

/** The sentence as normal text whose words can be tapped, or held and slid over for a phrase. */
@Composable
private fun TappableLine(state: MiningState, enabled: Boolean, actions: TextActions) {
    var layout by remember { mutableStateOf<TextLayoutResult?>(null) }
    var sliding by remember(state.line) { mutableStateOf<Selection?>(null) }
    val tokens by rememberUpdatedState(state.tokens)
    val act by rememberUpdatedState(actions)
    val haptics = LocalHapticFeedback.current

    fun tokenAt(position: Offset): Int? {
        val text = layout ?: return null
        val offset = text.getOffsetForPosition(position)
        // The nearest gap between characters can be on either side of the one touched.
        val left = if (offset > 0) text.getBoundingBox(offset - 1) else null
        val index = if (left != null && position.x in left.left..left.right && position.y in left.top..left.bottom) offset - 1 else offset
        return tokens.indexOfFirst { index in it.start until it.end }.takeIf { it >= 0 }
    }

    val success = LocalExtraColors.current.success
    val focus = SpanStyle(MaterialTheme.colorScheme.onPrimaryContainer, background = MaterialTheme.colorScheme.primaryContainer)
    val text = buildAnnotatedString {
        append(state.line)
        fun style(words: Selection, style: SpanStyle) {
            if (words.last < state.tokens.size) addStyle(style, state.tokens[words.first].start, state.tokens[words.last].end)
        }
        for (words in state.added.filterNotNull()) style(words, SpanStyle(success, textDecoration = TextDecoration.Underline))
        (sliding ?: state.selection)?.let { style(it, focus) }
    }
    var gestures = Modifier.fillMaxWidth().testTag("sentence")
    if (enabled) {
        gestures = gestures
            .pointerInput(Unit) { detectTapGestures { position -> tokenAt(position)?.let { act.tapWord(it) } } }
            .pointerInput(Unit) {
                var first: Int? = null
                var last: Int? = null
                fun finish(select: Boolean) {
                    val from = first
                    val to = last
                    sliding = null
                    first = null
                    if (!select || from == null || to == null) return
                    if (from == to) act.holdWord(from) else act.selectWords(from, to)
                }
                detectDragGesturesAfterLongPress(
                    onDragStart = { position ->
                        first = tokenAt(position)
                        last = first
                        if (first != null) haptics.performHapticFeedback(HapticFeedbackType.LongPress)
                    },
                    onDragEnd = { finish(true) },
                    onDragCancel = { finish(false) },
                ) { change, _ ->
                    val from = first ?: return@detectDragGesturesAfterLongPress
                    val to = tokenAt(change.position) ?: return@detectDragGesturesAfterLongPress
                    last = to
                    sliding = minOf(from, to)..maxOf(from, to)
                }
            }
    }
    Text(
        text, gestures,
        fontSize = 24.sp,
        lineHeight = 40.sp,
        fontWeight = FontWeight.Medium,
        style = MaterialTheme.typography.bodyLarge,
        onTextLayout = { layout = it },
    )
}
