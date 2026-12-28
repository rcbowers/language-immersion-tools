package app.immersiontools

import app.immersiontools.core.words.WordState
import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.Animatable
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.nestedscroll.NestedScrollConnection
import androidx.compose.ui.input.nestedscroll.NestedScrollSource
import androidx.compose.ui.input.nestedscroll.nestedScroll
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.Velocity
import androidx.compose.ui.unit.dp
import app.immersiontools.core.Fix
import app.immersiontools.core.MiningState
import app.immersiontools.core.selectedText
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

class PanelActions(
    /** Between the words and their whole sentence. */
    val switch: () -> Unit,
    val edit: (String) -> Unit,
    val add: () -> Unit,
    val chooseDeck: () -> Unit,
    val fix: (Fix) -> Unit,
    /** Read the book aloud from here. */
    val listen: () -> Unit,
    val close: () -> Unit,
    val markOf: (String) -> WordState?,
    val mark: (String, WordState) -> Unit,
)

private val CLOSING_SPEED = 600.dp // a second

/**
 * The translation of what is picked in a book, over the bottom of the page. [whole] is for the sentence.
 * Swiping it down closes it. [open] is false while it slides away.
 */
@Composable
fun TranslationPanel(
    state: MiningState,
    whole: Boolean,
    deck: String,
    downloading: Boolean,
    actions: PanelActions,
    screenHeight: Dp,
    open: Boolean,
    modifier: Modifier = Modifier,
) {
    var editing by rememberSaveable(state.line, state.selection?.first, state.selection?.last) { mutableStateOf(false) }
    var draft by rememberSaveable(stateSaver = TextFieldValue.Saver) { mutableStateOf(TextFieldValue()) }
    val translation = if (whole) state.translation else state.gloss
    val waiting = if (whole) state.translating else state.glossing
    val word = state.selection?.takeIf { it.last < state.tokens.size }?.let { selectedText(state.line, state.tokens, it) }.orEmpty()
    BackHandler(editing) { editing = false }

    val scope = rememberCoroutineScope()
    val lowered = remember { Animatable(0f) }
    var height by remember { mutableIntStateOf(0) }
    val closingSpeed = with(LocalDensity.current) { CLOSING_SPEED.toPx() }
    val close by rememberUpdatedState(actions.close)
    LaunchedEffect(open, editing) { if (open) lowered.animateTo(0f) }
    fun lower(by: Float) {
        scope.launch { lowered.snapTo((lowered.value + by).coerceAtLeast(0f)) }
    }
    suspend fun release(speed: Float) {
        if (lowered.value > 0f && (speed > closingSpeed || (lowered.value > height / 3f && speed > -closingSpeed))) close()
        else lowered.animateTo(0f)
    }
    // A long translation scrolls; only what is left of the swipe at its top moves the panel.
    val scrolling = remember {
        object : NestedScrollConnection {
            override fun onPreScroll(available: Offset, source: NestedScrollSource): Offset {
                if (available.y >= 0 || lowered.value == 0f) return Offset.Zero
                val used = available.y.coerceAtLeast(-lowered.value)
                lower(used)
                return Offset(0f, used)
            }
            override fun onPostScroll(consumed: Offset, available: Offset, source: NestedScrollSource): Offset {
                if (available.y <= 0 || source != NestedScrollSource.UserInput) return Offset.Zero
                lower(available.y)
                return Offset(0f, available.y)
            }
            override suspend fun onPreFling(available: Velocity): Velocity {
                if (lowered.value == 0f) return Velocity.Zero
                release(available.y)
                return available
            }
        }
    }

    Surface(
        modifier.fillMaxWidth().onSizeChanged { height = it.height }.offset { IntOffset(0, lowered.value.roundToInt()) }.testTag("panel")
            .pointerInput(Unit) {} // touches don't reach the page below
            // Not while editing, so that a swipe doesn't throw away what was typed.
            .then(
                if (editing) Modifier
                else Modifier.nestedScroll(scrolling).draggable(rememberDraggableState(::lower), Orientation.Vertical, onDragStopped = { release(it) })
            ),
        RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp),
        MaterialTheme.colorScheme.surface,
        shadowElevation = 16.dp,
    ) {
        Column(
            Modifier.safeBottom().imePadding().heightIn(min = screenHeight * 0.3f, max = screenHeight * 0.6f)
                .padding(start = 20.dp, end = 20.dp, top = 8.dp, bottom = 4.dp),
            Arrangement.SpaceBetween,
            Alignment.CenterHorizontally,
        ) {
            Column(Modifier.widthIn(max = 640.dp).fillMaxWidth().weight(1f, fill = false)) {
                Box(
                    Modifier.align(Alignment.CenterHorizontally).size(32.dp, 4.dp)
                        .background(MaterialTheme.colorScheme.outlineVariant, RoundedCornerShape(2.dp))
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) {
                        Text(
                            if (whole) "Whole sentence" else word,
                            color = if (whole) MaterialTheme.colorScheme.onSurfaceVariant else MaterialTheme.colorScheme.onSurface,
                            style = if (whole) MaterialTheme.typography.titleSmall else MaterialTheme.typography.titleLarge,
                            maxLines = 2,
                            overflow = TextOverflow.Ellipsis,
                        )
                        if (!whole) WordUseText(state)
                    }
                    val base = state.use?.base.orEmpty()
                    if (!editing && !whole && base.isNotEmpty()) {
                        val mark = actions.markOf(base)
                        TextButton({ actions.mark(base, if (mark == null) WordState.KNOWN else WordState.NEW) }) {
                            Text(if (mark == null) "I know it" else mark.name.lowercase().replaceFirstChar(Char::uppercase) + " ✓")
                        }
                    }
                    if (!editing) {
                        TextButton({ draft = TextFieldValue(translation, TextRange(translation.length)); editing = true }, enabled = !waiting) { Text("Edit") }
                    }
                    ActionIcon(R.drawable.ic_close, "Close", actions.close)
                }
                Column(Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()).padding(bottom = 8.dp)) {
                    when {
                        editing -> EditField(draft, "Translation") { draft = it }
                        waiting -> Waiting(downloading)
                        else -> Text(translation.ifEmpty { "No translation" }, style = MaterialTheme.typography.bodyLarge)
                    }
                }
            }
            Column(Modifier.widthIn(max = 640.dp).fillMaxWidth(), Arrangement.spacedBy(4.dp), Alignment.CenterHorizontally) {
                if (editing) {
                    Row(Modifier.padding(bottom = 8.dp), Arrangement.spacedBy(12.dp)) {
                        OutlinedButton({ editing = false }, Modifier.weight(1f).heightIn(min = 48.dp)) { Text("Cancel") }
                        Button({
                            if (draft.text != translation) actions.edit(draft.text)
                            editing = false
                        }, Modifier.weight(1f).heightIn(min = 48.dp)) { Text("Save") }
                    }
                } else {
                    StatusMessage(state, actions.fix)
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
                        OutlinedButton(actions.switch, Modifier.weight(1f).heightIn(min = 48.dp)) {
                            Text(if (whole) "Back to word" else "Translate sentence", maxLines = 2)
                        }
                        AddToAnki(state, actions.add, Modifier.weight(1f))
                    }
                    Row(Modifier.fillMaxWidth(), Arrangement.SpaceBetween, Alignment.CenterVertically) {
                        TextButton(actions.listen) {
                            Icon(painterResource(R.drawable.ic_play), null, Modifier.padding(end = 4.dp).size(20.dp))
                            Text("Start audio here", maxLines = 1)
                        }
                        TextButton(actions.chooseDeck, Modifier.weight(1f, fill = false)) {
                            Text(if (deck.isEmpty()) "Choose a deck" else "to $deck", Modifier.weight(1f, fill = false), maxLines = 1, overflow = TextOverflow.Ellipsis)
                            Icon(painterResource(R.drawable.ic_arrow_drop_down), "Change deck")
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun AddToAnki(state: MiningState, onAdd: () -> Unit, modifier: Modifier) {
    val added = state.selection in state.added
    val extras = LocalExtraColors.current
    Button(
        onAdd,
        modifier.heightIn(min = 48.dp),
        enabled = !state.adding && !added,
        colors = if (!added) ButtonDefaults.buttonColors()
        else ButtonDefaults.buttonColors(disabledContainerColor = extras.successContainer, disabledContentColor = extras.success),
    ) {
        if (added && !state.adding) Icon(painterResource(R.drawable.ic_check), null, Modifier.padding(end = 8.dp))
        Text(if (state.adding) "Adding…" else if (added) (if (state.selection in state.waiting) "Kept" else "Added") else "Add to Anki", maxLines = 2)
    }
}
