package app.immersiontools

import app.immersiontools.core.languageOf
import app.immersiontools.core.isUnspaced
import app.immersiontools.core.ENGLISH
import app.immersiontools.core.LANGUAGES
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.immersiontools.core.CardQueue
import app.immersiontools.core.book.Book
import app.immersiontools.core.book.BookException
import app.immersiontools.core.book.BookFile
import app.immersiontools.core.book.BookInfo
import app.immersiontools.core.book.Library
import app.immersiontools.core.book.Match
import app.immersiontools.core.book.Narration
import app.immersiontools.core.book.Narrator
import app.immersiontools.core.book.Page
import app.immersiontools.core.book.Position
import app.immersiontools.core.book.ReadingSession
import app.immersiontools.core.book.SpeechException
import app.immersiontools.core.book.SpeechStyle
import app.immersiontools.core.book.SpeechVoice
import app.immersiontools.core.book.Stage
import app.immersiontools.core.book.TextBlock
import app.immersiontools.core.book.readEpub
import app.immersiontools.core.book.readPdf
import app.immersiontools.core.log.Material
import app.immersiontools.core.log.Place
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
    private val immersion: ImmersionModel,
    private val cards: CardQueue,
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

    val session = ReadingSession(
        scope, services.translator,
        { card, language ->
            val place = place
            val result = cards.add(card.copy(source = open?.info?.fileName.orEmpty()), language)
            if (place != null) immersion.tracker.addCard(place, card, result)
            result
        },
        onTranslated = { words -> place?.let { immersion.tracker.translateWord(it, words) } },
    )
    /** The open book, for counting time and words. */
    val place: Place? get() = open?.info?.let { Place(it.language, Material(it.id, it.title)) }
    /** Reads the open book aloud. */
    val narrator = Narrator(scope, services.speaker) { language -> settings.speech(language).first() }
    /** The voices for the open book; empty until [findVoices]. */
    var voices by mutableStateOf<List<SpeechVoice>>(emptyList())
        private set
    private val controls = ListeningControls(::resumeListening, narrator::pause, narrator::stop)
    /** What the lock screen shows. */
    private var shown: Listening? = null
    val look: Flow<ReadingLook> = settings.look
    private var work: Job? = null
    private val disk = Mutex() // keeps saves in order

    private val loadingLibrary: Job

    init {
        loadingLibrary = scope.launch {
            books = withContext(Dispatchers.IO) {
                library.removeUnfinished()
                library.books()
            }
        }
        scope.launch {
            var saved: Position? = null
            narrator.state.collect { now ->
                val sentence = now.passage?.let { Position(it.block, it.sentence.start) }
                if (now.stage == Stage.PLAYING && now.passage != null) {
                    follow(now.passage!!.place, save = sentence != saved)
                    saved = sentence
                }
                showListening(now)
                val playing = place?.takeIf { now.stage == Stage.PLAYING }
                immersion.play(playing, now.passage?.takeIf { playing != null }?.let { open?.book?.pageAt(it.place) })
            }
        }
    }

    /** The pages of the open book on the screen; null when something covers them. */
    fun showPages(pages: IntRange?) {
        open?.let { immersion.tracker.showPages(it.info.id, pages) }
    }

    /** Move with the voice. Unlike [goTo] this doesn't stop it. */
    private fun follow(place: Position, save: Boolean) {
        val now = open ?: return
        position = place
        if (save) update(now, now.info.copy(distance = now.book.distance(place), progress = now.book.progress(place)))
    }

    private fun showListening(now: Narration) {
        val book = open
        val listening = if (book == null || now.passage == null || now.stage == Stage.OFF || now.stage == Stage.CHOOSING) null
        else Listening(book.info.title, book.book.chapterAt(now.passage!!.block)?.title.orEmpty(), now.stage == Stage.PLAYING, controls)
        if (listening == shown) return
        shown = listening
        services.showListening(listening)
    }

    /** Ask the reader to tap where to start listening. */
    fun chooseStart() {
        session.clear()
        found = null
        narrator.choose(position)
    }

    /** Read aloud from the sentence at [place]. */
    fun listenFrom(place: Position) {
        session.clear()
        found = null
        narrator.start(place, position)
    }

    /** Read aloud from the first sentence that starts on [page]. */
    fun listenFrom(page: Page) {
        session.clear()
        found = null
        narrator.startPage(page.start, page.end, position)
    }

    /** Translate the sentence that was interrupted. */
    fun translateSpoken() {
        val passage = narrator.state.value.passage ?: return
        session.tapSentence(passage.block, passage.sentence.start)
    }

    /** Stop listening, and go back to the page from before. */
    fun returnFromListening() {
        val place = narrator.state.value.returnTo
        narrator.stop()
        if (place != null) goTo(place)
    }

    fun resumeListening() {
        session.clear()
        found = null
        narrator.resume()
    }

    fun findVoices() {
        val language = open?.info?.language ?: return
        scope.launch {
            voices = try {
                services.speaker.voices(language)
            } catch (_: SpeechException) {
                emptyList() // said when playing
            }
        }
    }

    fun speech(language: String): Flow<SpeechStyle> = settings.speech(language)

    fun setSpeed(speed: Int) {
        scope.launch { settings.setSpeed(speed) }
    }

    fun setVoice(voice: String) {
        val language = open?.info?.language ?: return
        scope.launch { settings.setVoice(language, voice) }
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

    fun open(info: BookInfo) = work { load(info) }

    private suspend fun load(info: BookInfo) {
        val book = withContext(Dispatchers.IO) { BookFile.read(library.parsed(info.id)) } ?: parse(info.id, info.fileName)
        val opened = info.copy(opened = clock())
        save(opened)
        show(opened, book)
    }

    /** Go on with the book that was open when Android closed the app. */
    fun reopen(id: String) = work {
        loadingLibrary.join()
        books.firstOrNull { it.id == id }?.let { load(it) }
    }

    fun cancel() {
        work?.cancel()
        loading = null
    }

    fun close() {
        narrator.open(null, language())
        session.open(null, language())
        open = null
    }

    fun remove(info: BookInfo) {
        books = books.filter { it.id != info.id }
        scope.launch { withContext(Dispatchers.IO) { disk.withLock { library.remove(info.id) } } }
    }

    fun goTo(place: Position) {
        val now = open ?: return
        narrator.pause() // the reader is looking elsewhere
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
        narrator.open(now.book, language)
        voices = emptyList()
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
        narrator.open(book, info.language)
        voices = emptyList()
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
        // A book that doesn't say, in Latin letters, is in the language being learned, unless that has others.
        return languageOf(sample, language().takeUnless(::isUnspaced) ?: ENGLISH)
    }
}
