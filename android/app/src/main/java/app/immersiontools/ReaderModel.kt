package app.immersiontools

import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.book.Book
import app.immersiontools.core.book.BookException
import app.immersiontools.core.book.BookFile
import app.immersiontools.core.book.BookInfo
import app.immersiontools.core.book.Library
import app.immersiontools.core.book.Match
import app.immersiontools.core.book.Position
import app.immersiontools.core.book.ReadingSession
import app.immersiontools.core.book.TextBlock
import app.immersiontools.core.book.readEpub
import app.immersiontools.core.book.readPdf
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import kotlin.coroutines.CoroutineContext

class OpenBook(val info: BookInfo, val book: Book)

/** The library, the open book and the place in it. [language] is that of new books that don't say. */
class ReaderModel(
    private val scope: CoroutineScope,
    private val services: Services,
    private val settings: Settings,
    private val library: Library,
    private val language: () -> String,
    private val clock: () -> Long = System::currentTimeMillis,
) {
    var books by mutableStateOf<List<BookInfo>>(emptyList())
        private set
    /** How much of the book being opened has been read, from 0 to 1. */
    var loading by mutableStateOf<Float?>(null)
        private set
    var problem by mutableStateOf<String?>(null)
    var open by mutableStateOf<OpenBook?>(null)
        private set
    /** Where the page starts. */
    var position by mutableStateOf(Position(0))
        private set

    /** What a search led to, shown on the page until it is turned. */
    var found by mutableStateOf<Match?>(null)
        private set

    val session = ReadingSession(scope, services.translator, { card, language ->
        services.add(card.copy(source = open?.info?.fileName.orEmpty()), settings.target(language).first())
    })
    val look: Flow<ReadingLook> = settings.look
    private var work: Job? = null
    private val disk = Mutex() // keeps saves in order

    init {
        scope.launch {
            books = withContext(Dispatchers.IO) {
                library.removeUnfinished()
                library.books()
            }
        }
    }

    fun setLook(look: ReadingLook) {
        scope.launch { settings.setLook(look) }
    }

    fun picture(name: String): File? = open?.let { library.picture(it.info.id, name) }

    /** Copy a book into the library and open it. */
    fun add(uri: Uri) = work {
        var id: String? = null
        var added = false
        try {
            val folder = withContext(Dispatchers.IO) { library.create() }.also { id = it }
            val name = services.copyBook(uri, library.source(folder))
            val book = parse(folder, name)
            val info = BookInfo(folder, book.title, name, languageOf(book), opened = clock())
            save(info)
            added = true
            show(info, book)
        } finally {
            if (!added) id?.let { unfinished -> scope.launch(Dispatchers.IO) { library.remove(unfinished) } }
        }
    }

    fun open(info: BookInfo) = work {
        val book = withContext(Dispatchers.IO) { BookFile.read(library.parsed(info.id)) } ?: parse(info.id, info.fileName)
        val opened = info.copy(opened = clock())
        save(opened)
        show(opened, book)
    }

    fun cancel() {
        work?.cancel()
        loading = null
    }

    fun close() {
        session.open(null, language())
        open = null
    }

    fun remove(info: BookInfo) {
        books = books.filter { it.id != info.id }
        scope.launch { withContext(Dispatchers.IO) { disk.withLock { library.remove(info.id) } } }
    }

    fun goTo(place: Position) {
        val now = open ?: return
        position = place
        found = null
        session.clear()
        update(now, now.info.copy(distance = now.book.distance(place), progress = now.book.progress(place)))
    }

    fun goTo(match: Match) {
        goTo(Position(match.block, match.span.start))
        found = match
    }

    /** What language the open book is in. */
    fun setLanguage(language: String) {
        val now = open ?: return
        if (language == now.info.language) return
        update(now, now.info.copy(language = language))
        session.open(now.book, language)
    }

    private fun update(now: OpenBook, info: BookInfo) {
        open = OpenBook(info, now.book)
        scope.launch { save(info) }
    }

    private suspend fun save(info: BookInfo) {
        books = (books.filter { it.id != info.id } + info).sortedByDescending { it.opened }
        withContext(Dispatchers.IO) { disk.withLock { library.save(info) } }
    }

    private fun show(info: BookInfo, book: Book) {
        position = book.positionAt(info.distance)
        found = null
        session.open(book, info.language)
        open = OpenBook(info, book)
    }

    private fun work(task: suspend () -> Unit) {
        work?.cancel()
        problem = null
        loading = 0f
        work = scope.launch {
            try {
                task()
                loading = null
            } catch (e: CancellationException) {
                throw e
            } catch (e: BookException) {
                fail(e.message)
            } catch (e: IOException) {
                fail("Could not open the book: ${e.message}")
            } catch (_: OutOfMemoryError) {
                fail("This book is too large for this phone.")
            }
        }
    }

    private fun fail(message: String?) {
        loading = null
        problem = message
    }

    private suspend fun parse(id: String, fileName: String): Book = withContext(Dispatchers.IO) {
        val context: CoroutineContext = coroutineContext
        var shown = 0f
        val progress = { done: Float ->
            context.ensureActive()
            if (done - shown > 0.01f) {
                shown = done
                scope.launch { if (context[Job]?.isActive == true) loading = done }
            }
        }
        val source = library.source(id)
        val name = fileName.substringBeforeLast('.')
        val pictures = PictureFolder(library.picture(id, "").also { it.deleteRecursively() })
        val start = source.inputStream().use { input -> ByteArray(1024).let { String(it, 0, input.read(it).coerceAtLeast(0), Charsets.ISO_8859_1) } }
        val book = when {
            "%PDF-" in start -> services.openPdf(source).use { readPdf(it, name, pictures, progress) }
            start.startsWith("PK") -> readEpub(source, name, pictures, progress)
            else -> throw BookException("This isn't a PDF or EPUB.")
        }
        BookFile.write(book, library.parsed(id))
        book
    }

    private fun languageOf(book: Book): String {
        book.language?.takeIf { it in LANGUAGES }?.let { return it }
        val sample = book.blocks.asSequence().filterIsInstance<TextBlock>().take(200).joinToString("") { it.text }
        return if (sample.count { it in '\u3040'..'\u30FF' } * 10 > sample.length) JAPANESE else language()
    }
}
