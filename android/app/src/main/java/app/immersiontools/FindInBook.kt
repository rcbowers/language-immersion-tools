package app.immersiontools

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.Button
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.saveable.Saver
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.immersiontools.core.book.Book
import app.immersiontools.core.book.Match
import app.immersiontools.core.book.Matches
import app.immersiontools.core.book.Position
import app.immersiontools.core.book.search
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withContext

/** A search and its results, kept while the book is open so that another result can be tried. */
class SearchState(query: String = "") {
    var query by mutableStateOf(query)
    /** Null while searching. */
    var matches by mutableStateOf<Matches?>(null)
    var searched = ""
    val list = LazyListState()

    companion object {
        val Saver = Saver<SearchState, String>({ it.query }, { SearchState(it) })
    }
}

@Composable
fun SearchScreen(book: Book, state: SearchState, onBack: () -> Unit, onGo: (Match) -> Unit) {
    val focus = remember { FocusRequester() }
    val keyboard = LocalFocusManager.current
    LaunchedEffect(Unit) { if (state.query.isEmpty()) focus.requestFocus() }
    LaunchedEffect(state.query) {
        if (state.matches != null && state.query == state.searched) return@LaunchedEffect
        state.matches = null
        delay(250) // until typing pauses
        val query = state.query
        val matches = withContext(Dispatchers.Default) { search(book, query) { ensureActive() } }
        state.list.requestScrollToItem(0)
        state.searched = query
        state.matches = matches
    }
    Surface(Modifier.fillMaxSize()) {
        Column(Modifier.safeDrawingPadding()) {
            TopBar(onBack) {
                OutlinedTextField(
                    state.query, { state.query = it }, Modifier.weight(1f).padding(end = 12.dp, top = 4.dp, bottom = 4.dp).focusRequester(focus),
                    placeholder = { Text("Search this book") },
                    trailingIcon = if (state.query.isEmpty()) null else ({ ActionIcon(R.drawable.ic_close, "Clear", { state.query = ""; focus.requestFocus() }) }),
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                    keyboardActions = KeyboardActions { keyboard.clearFocus() },
                )
            }
            if (state.query.isBlank()) return@Column
            val matches = state.matches
            val count = matches?.found?.size ?: 0
            Text(
                when {
                    matches == null -> "Searching…"
                    matches.more -> "The first $count results"
                    count == 0 -> "Nothing found"
                    count == 1 -> "1 result"
                    else -> "$count results"
                },
                Modifier.padding(horizontal = 20.dp, vertical = 8.dp), MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.labelLarge,
            )
            LazyColumn(state = state.list) {
                items(matches?.found.orEmpty()) { match ->
                    Column(Modifier.fillMaxWidth().clickable { onGo(match) }.padding(horizontal = 20.dp, vertical = 12.dp)) {
                        Text(
                            buildAnnotatedString {
                                append(match.excerpt)
                                addStyle(SpanStyle(MaterialTheme.colorScheme.primary, fontWeight = FontWeight.Bold), match.inExcerpt.start, match.inExcerpt.end)
                            },
                            style = MaterialTheme.typography.bodyLarge,
                        )
                        val page = "Page %,d".format(book.pageAt(Position(match.block, match.span.start)))
                        Text(
                            listOfNotNull(page, book.chapterAt(match.block)?.title).joinToString(" · "), Modifier.padding(top = 4.dp),
                            MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis,
                        )
                    }
                    HorizontalDivider()
                }
            }
        }
    }
}

/** Asks for a page number. */
@Composable
fun PageField(book: Book, position: Position, onGo: (Int) -> Unit) {
    var typed by remember { mutableStateOf("") }
    val page = typed.toIntOrNull()?.takeIf { it in 1..book.pageCount }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { focus.requestFocus() }
    Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
        OutlinedTextField(
            typed, { text -> typed = text.filter { it.isDigit() }.take(6) }, Modifier.weight(1f).focusRequester(focus),
            label = { Text("Page, 1 to %,d".format(book.pageCount)) },
            placeholder = { Text("${book.pageAt(position)}") },
            isError = typed.isNotEmpty() && page == null,
            singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number, imeAction = ImeAction.Go),
            keyboardActions = KeyboardActions { page?.let(onGo) },
        )
        Button({ page?.let(onGo) }, enabled = page != null) { Text("Go") }
    }
    Text(
        if (book.pages.isEmpty()) "EPUBs have no fixed pages, so these are estimates. They stay the same when you change the text size."
        else "Counted from the first page of the PDF. The number printed on a page may differ.",
        Modifier.fillMaxWidth().padding(top = 8.dp), MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.bodyMedium,
    )
}
