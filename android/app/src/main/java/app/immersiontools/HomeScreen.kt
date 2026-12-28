package app.immersiontools

import app.immersiontools.core.languageName
import androidx.annotation.DrawableRes
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.immersiontools.core.book.BookInfo

/** Where the app starts: what to learn from. */
@Composable
fun HomeScreen(
    language: String,
    lastBook: BookInfo?,
    /** How many cards aren't in Anki yet. */
    waitingCards: Int,
    /** Whether immersion is logged at all. */
    logging: Boolean,
    /** Minutes that aren't logged yet; null if there is nothing to log. */
    notLogged: Int?,
    onLanguage: (String) -> Unit,
    onContinue: (BookInfo) -> Unit,
    onPhoto: () -> Unit,
    onRead: () -> Unit,
    onWaiting: () -> Unit,
    onLog: () -> Unit,
    onSettings: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        MainBar(language, onLanguage, onSettings)
        Column(
            Modifier.widthIn(max = 640.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Text("Immersion Tools Beta", Modifier.padding(top = 16.dp, bottom = 8.dp), style = MaterialTheme.typography.headlineSmall)
            if (waitingCards > 0) MessageBox(
                "${cardCount(waitingCards)} waiting for AnkiDroid", LocalExtraColors.current.warningContainer, LocalExtraColors.current.onWarningContainer,
                action = "Show", onAction = onWaiting,
            )
            if (lastBook != null) {
                Surface(
                    { onContinue(lastBook) },
                    Modifier.fillMaxWidth(),
                    shape = MaterialTheme.shapes.large,
                    color = MaterialTheme.colorScheme.primaryContainer,
                    contentColor = MaterialTheme.colorScheme.onPrimaryContainer,
                ) {
                    Column(Modifier.padding(20.dp), Arrangement.spacedBy(8.dp)) {
                        Text("Continue reading", style = MaterialTheme.typography.labelLarge)
                        Text(lastBook.title, style = MaterialTheme.typography.titleLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)
                        Progress(lastBook)
                    }
                }
            }
            Mode(R.drawable.ic_photo_camera, "Photo", "Photograph a page or sign and tap its sentences.", onPhoto)
            Mode(R.drawable.ic_book, "Read", "Open a PDF or EPUB and tap words as you read.", onRead)
            if (logging) Mode(
                R.drawable.ic_log, "Log immersion",
                when (notLogged) {
                    null -> "Nothing new to log yet."
                    0 -> "Not logged yet."
                    else -> "$notLogged min not logged yet."
                },
                onLog,
            )
        }
    }
}

@Composable
private fun Mode(@DrawableRes icon: Int, title: String, text: String, onClick: () -> Unit) {
    Surface(onClick, Modifier.fillMaxWidth(), shape = MaterialTheme.shapes.large, shadowElevation = 2.dp) {
        Row(Modifier.padding(20.dp), Arrangement.spacedBy(20.dp), Alignment.CenterVertically) {
            Surface(shape = MaterialTheme.shapes.medium, color = MaterialTheme.colorScheme.secondaryContainer) {
                Icon(painterResource(icon), null, Modifier.padding(16.dp).size(28.dp), MaterialTheme.colorScheme.primary)
            }
            Column(Modifier.weight(1f), Arrangement.spacedBy(4.dp)) {
                Text(title, style = MaterialTheme.typography.titleLarge)
                Text(text, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
        }
    }
}

fun percent(progress: Float) = "${(progress * 100).toInt()}%"

@Composable
private fun Progress(book: BookInfo) {
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        LinearProgressIndicator({ book.progress }, Modifier.weight(1f), drawStopIndicator = {})
        Text(percent(book.progress), style = MaterialTheme.typography.labelMedium)
    }
}

/** The books that have been opened. */
@Composable
fun LibraryScreen(
    books: List<BookInfo>,
    /** The known share of the words of each book that was counted. */
    percents: Map<String, Int>,
    loading: Float?,
    problem: String?,
    onOpen: (BookInfo) -> Unit,
    onAdd: () -> Unit,
    onRemove: (BookInfo) -> Unit,
    onWords: (BookInfo) -> Unit,
    onCancel: () -> Unit,
    onSettings: () -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
) {
    var removing by remember { mutableStateOf<BookInfo?>(null) }
    Column(modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        TopBar(onBack) {
            Text("Books", Modifier.weight(1f).padding(start = 8.dp), style = MaterialTheme.typography.titleLarge)
            ActionIcon(R.drawable.ic_settings, "Settings", onSettings)
        }
        LazyColumn(
            Modifier.weight(1f).widthIn(max = 640.dp).fillMaxWidth().padding(horizontal = 16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            if (books.isEmpty()) item {
                Text(
                    "Open a PDF or EPUB from your phone. It is copied into the app, and its text is fitted to the screen.",
                    Modifier.padding(horizontal = 4.dp, vertical = 24.dp),
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            items(books, { it.id }) { book ->
                Surface(Modifier.fillMaxWidth(), MaterialTheme.shapes.medium) {
                    Row(
                        Modifier.clickable(enabled = loading == null, role = Role.Button) { onOpen(book) }.padding(start = 16.dp, top = 12.dp, bottom = 12.dp, end = 4.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f), Arrangement.spacedBy(6.dp)) {
                            Text(book.title, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                            Text(languageName(book.language) + percents[book.id]?.let { " · $it% of its words known" }.orEmpty(), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            Progress(book)
                        }
                        ActionIcon(R.drawable.ic_words, "Words of ${book.title}", { onWords(book) }, enabled = loading == null)
                        ActionIcon(R.drawable.ic_delete, "Remove ${book.title}", { removing = book })
                    }
                }
            }
        }
        Column(Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(16.dp), Arrangement.spacedBy(12.dp)) {
            if (problem != null) MessageBox(problem, MaterialTheme.colorScheme.errorContainer, MaterialTheme.colorScheme.onErrorContainer)
            if (loading != null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f), Arrangement.spacedBy(8.dp)) {
                        Text("Opening the book…", style = MaterialTheme.typography.bodyMedium)
                        Box(Modifier.fillMaxWidth()) {
                            if (loading > 0) LinearProgressIndicator({ loading }, Modifier.fillMaxWidth(), drawStopIndicator = {})
                            else LinearProgressIndicator(Modifier.fillMaxWidth())
                        }
                    }
                    TextButton(onCancel) { Text("Cancel") }
                }
            } else {
                Button(onAdd, Modifier.fillMaxWidth().heightIn(min = 52.dp)) {
                    Icon(painterResource(R.drawable.ic_add), null, Modifier.padding(end = 8.dp))
                    Text("Open a book", style = MaterialTheme.typography.titleMedium)
                }
            }
        }
    }
    removing?.let { book ->
        AlertDialog(
            { removing = null }, modifier = Modifier.noticeTouches(),
            confirmButton = { TextButton({ removing = null; onRemove(book) }) { Text("Remove") } },
            dismissButton = { TextButton({ removing = null }) { Text("Cancel") } },
            title = { Text("Remove this book?") },
            text = { Text("“${book.title}” and your place in it are removed from the app. The original file and your Anki cards stay.") },
        )
    }
}
