package app.immersiontools

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.immersiontools.core.Fix
import app.immersiontools.core.languageName
import app.immersiontools.core.words.CardLevel
import app.immersiontools.core.words.KnownChoices
import app.immersiontools.core.words.Summary
import app.immersiontools.core.words.WordState
import app.immersiontools.core.words.bandName
import app.immersiontools.core.words.bandOf

private enum class WordList(val label: String) { NEW("New"), LEARNING("Learning"), KNOWN("Known"), IGNORED("Ignored"), NAMES("Names") }

@Composable
private fun stateColor(state: WordState): Color = when (state) {
    WordState.KNOWN -> MaterialTheme.colorScheme.primary
    WordState.LEARNING -> lerp(MaterialTheme.colorScheme.surface, MaterialTheme.colorScheme.primary, 0.5f)
    else -> MaterialTheme.colorScheme.outlineVariant
}

/** How many of a book's words are known. */
@Composable
fun WordsScreen(
    model: WordsModel,
    anki: AnkiLookup,
    onFix: (Fix) -> Unit,
    onImport: () -> Unit,
    onExport: () -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val book = model.shown ?: return
    val language = book.language
    var list by rememberSaveable { mutableStateOf(WordList.NEW) }
    var band by rememberSaveable { mutableStateOf<Int?>(null) }
    val summary = model.summary
    Column(modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        TopBar(onBack) {
            Text(book.title, Modifier.weight(1f).padding(horizontal = 8.dp), style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        val working = model.working
        if (summary == null) {
            Column(Modifier.widthIn(max = 640.dp).fillMaxSize().padding(24.dp), Arrangement.spacedBy(16.dp, Alignment.CenterVertically), Alignment.CenterHorizontally) {
                model.problem?.let {
                    Text(it, style = MaterialTheme.typography.bodyLarge)
                    TextButton(model::retry) { Text("Try again") }
                } ?: run {
                    Text("Counting the words", style = MaterialTheme.typography.titleLarge)
                    Progress(working)
                    Hint("This takes a moment for a long book. You can leave this page; it goes on.")
                    TextButton(model::cancel) { Text("Cancel") }
                }
            }
            return@Column
        }
        val shown = remember(model.words, list, band) {
            model.words.filter { (word, state, isName) ->
                (if (list == WordList.NAMES) isName else !isName && state.name == list.name) && (band == null || bandOf(word.rank) == band)
            }
        }
        LazyColumn(Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(horizontal = 16.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            item {
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    if (model.otherLanguage) Warning("This book doesn't seem to be in ${languageName(language)}. Its language can be changed while reading, under Aa.")
                    Headline(summary, model.nothingKnown(language))
                    if (working != null) Progress(working)
                }
            }
            item { Group("How common its words are in ${languageName(language)}") { Histogram(summary, band) { band = if (band == it) null else it } } }
            item {
                Group("Count as known") {
                    Choices(model, language, anki, onFix, onImport, onExport)
                }
            }
            item {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Row(Modifier.horizontalScroll(rememberScrollState()), Arrangement.spacedBy(8.dp)) {
                        for (choice in WordList.entries) FilterChip(list == choice, { list = choice }, { Text(choice.label) })
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Hint(wordCount(shown.size) + (band?.let { " · ${bandName(it)}" } ?: "") + if (shown.isEmpty()) "" else " · tap one to mark it", Modifier.weight(1f))
                        if (band != null) TextButton({ band = null }) { Text("Show all") }
                    }
                }
            }
            items(shown, { it.word.base }) { item -> WordRow(item, model.marks[language]?.get(item.word.base)) { model.mark(language, item.word.base, it) } }
            item { Box(Modifier.height(24.dp)) }
        }
    }
}

@Composable
private fun Warning(text: String) = MessageBox(text, LocalExtraColors.current.warningContainer, LocalExtraColors.current.onWarningContainer)

@Composable
private fun Progress(working: Working?) {
    Column(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
        val done = working?.done
        if (done != null) LinearProgressIndicator({ done }, Modifier.fillMaxWidth(), drawStopIndicator = {}) else LinearProgressIndicator(Modifier.fillMaxWidth())
        Text(working?.text ?: "Starting…", style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun Headline(summary: Summary, nothingKnown: Boolean) {
    Column(Modifier.padding(horizontal = 4.dp)) {
        if (nothingKnown) {
            Text(wordCount(summary.total).replace(" word", " different word"), style = MaterialTheme.typography.headlineMedium)
            Hint("Choose below what counts as known, to see how many of them you know.")
        } else {
            Text("You know ${summary.percent}%", style = MaterialTheme.typography.headlineMedium)
            Hint("%,d of the %,d different words in this book".format(summary.known, summary.total))
        }
    }
}

/** One bar for each band; a tapped one filters the list. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Histogram(summary: Summary, chosen: Int?, onBand: (Int) -> Unit) {
    val most = summary.bands.maxOf { it.values.sum() }.coerceAtLeast(1)
    val states = listOf(WordState.KNOWN to "Known", WordState.LEARNING to "Learning", WordState.NEW to "New")
    Column {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
            for ((state, name) in states) Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Box(Modifier.size(12.dp).background(stateColor(state), RoundedCornerShape(3.dp)))
                Text(name, style = MaterialTheme.typography.labelMedium)
            }
        }
        summary.bands.forEachIndexed { index, band ->
            val total = band.values.sum()
            val known = band.getValue(WordState.KNOWN)
            Column(
                Modifier.fillMaxWidth().clip(RoundedCornerShape(8.dp))
                    .background(if (chosen == index) MaterialTheme.colorScheme.secondaryContainer else Color.Transparent)
                    .clickable(role = Role.Button) { onBand(index) }.padding(horizontal = 6.dp, vertical = 8.dp)
                    .clearAndSetSemantics { contentDescription = "${bandName(index)}: $known of $total known, ${band[WordState.LEARNING]} learning" },
                Arrangement.spacedBy(5.dp),
            ) {
                Row {
                    Text(bandName(index), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium)
                    Text("%,d of %,d".format(known, total), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
                Row(Modifier.fillMaxWidth(total.toFloat() / most).height(14.dp).clip(RoundedCornerShape(topEnd = 4.dp, bottomEnd = 4.dp)), Arrangement.spacedBy(2.dp)) {
                    for ((state) in states) band.getValue(state).takeIf { it > 0 }?.let { Box(Modifier.weight(it.toFloat()).fillMaxHeight().background(stateColor(state))) }
                }
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Choices(model: WordsModel, language: String, anki: AnkiLookup, onFix: (Fix) -> Unit, onImport: () -> Unit, onExport: () -> Unit) {
    val now = model.choicesFor(language)
    fun set(new: KnownChoices) = model.setChoices(language, new)
    model.cardsProblem?.let { problem ->
        val old = if (model.cardCountFor(language) > 0) " These are your cards from last time." else ""
        MessageBox(problem.message + old, LocalExtraColors.current.warningContainer, LocalExtraColors.current.onWarningContainer, action = fixLabel(problem.fix), onAction = { onFix(problem.fix) })
    }
    Switched("Words I made a card for", now.cardWords) { set(now.copy(cardWords = it)) }
    Switched("All words in my cards' sentences", now.sentenceWords) { set(now.copy(sentenceWords = it)) }
    Choice("Which cards", now.cards.label, CardLevel.entries.map { it.label }) { label -> set(now.copy(cards = CardLevel.entries.first { it.label == label })) }
    if (anki is AnkiLookup.Found) {
        val same = "The deck cards are added to"
        Choice("Deck", now.deck.ifEmpty { same }, listOf(same) + anki.choices.decks) { set(now.copy(deck = if (it == same) "" else it)) }
    }
    fun limitName(limit: Int) = if (limit == 0) "Don't count them" else "Top %,d".format(limit)
    Choice("Most common words of the language", limitName(now.commonLimit), KnownChoices.LIMITS.map(::limitName)) { name ->
        set(now.copy(commonLimit = KnownChoices.LIMITS.first { limitName(it) == name }))
    }
    HorizontalDivider()
    val marked = model.marks[language].orEmpty().size
    Column {
        Text("Marked by hand: ${wordCount(marked)}", style = MaterialTheme.typography.bodyLarge)
        Hint("Save them as a file to use them in the desktop app, or add a file from there.")
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onImport) { Text("Add from a file") }
            TextButton(onExport, enabled = marked > 0) { Text("Save as a file") }
        }
    }
}

@Composable
private fun Switched(label: String, on: Boolean, onChange: (Boolean) -> Unit) {
    Row(
        Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(on, role = Role.Switch, onValueChange = onChange),
        Arrangement.spacedBy(12.dp), Alignment.CenterVertically,
    ) {
        Text(label, Modifier.weight(1f), style = MaterialTheme.typography.bodyLarge)
        Switch(on, null)
    }
}

@Composable
private fun WordRow(item: ListedWord, mark: WordState?, onMark: (WordState) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Surface(Modifier.fillMaxWidth(), MaterialTheme.shapes.medium) {
        Column(Modifier.clickable(role = Role.Button) { open = true }.semantics { }.padding(horizontal = 16.dp, vertical = 10.dp), Arrangement.spacedBy(2.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(item.word.base, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                Text(item.word.rank?.let { "No. %,d".format(it) } ?: "Rare", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Text(item.word.example, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
            DropdownMenu(open, { open = false }, Modifier.noticeTouches()) {
                val options = listOf(WordState.KNOWN to "I know it", WordState.LEARNING to "I'm learning it", WordState.IGNORED to "Ignore it", WordState.NEW to "Remove the mark")
                for ((state, name) in options) if (state != (mark ?: WordState.NEW)) DropdownMenuItem({ Text(name) }, { open = false; onMark(state) })
            }
        }
    }
}
