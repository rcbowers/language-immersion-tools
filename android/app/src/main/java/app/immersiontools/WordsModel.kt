package app.immersiontools

import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.immersiontools.core.LANGUAGES
import app.immersiontools.core.WordForms
import app.immersiontools.core.book.BookFile
import app.immersiontools.core.book.BookInfo
import app.immersiontools.core.book.Library
import app.immersiontools.core.words.BookCount
import app.immersiontools.core.words.CardFile
import app.immersiontools.core.words.CardWords
import app.immersiontools.core.words.CountFile
import app.immersiontools.core.words.CountedWord
import app.immersiontools.core.words.KnownChoices
import app.immersiontools.core.words.MarkFile
import app.immersiontools.core.words.Marks
import app.immersiontools.core.words.Summary
import app.immersiontools.core.words.WordState
import app.immersiontools.core.words.countBook
import app.immersiontools.core.words.deckQuery
import app.immersiontools.core.words.looksLikeAnotherLanguage
import app.immersiontools.core.words.marksText
import app.immersiontools.core.words.readMarks
import app.immersiontools.core.words.summarise
import app.immersiontools.core.words.wordState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException

/** A word of the book on the page. */
data class ListedWord(val word: CountedWord, val state: WordState, /** Not marked, so it isn't counted. */ val isName: Boolean)

/** What is being done for the page: a line of text, and how far it is from 0 to 1 if that is known. */
data class Working(val text: String, val done: Float?)

sealed interface CardsAnswer {
    data class Found(val cards: CardWords) : CardsAnswer
    data class Problem(val problem: AnkiLookup.Problem) : CardsAnswer
}

private const val CARDS_FRESH_MS = 10 * 60_000L

/** Which words the user knows, and how many of a book's words those are. */
class WordsModel(
    private val scope: CoroutineScope,
    private val services: Services,
    private val settings: Settings,
    private val library: Library,
    private val folder: File,
    private val clock: () -> Long,
) {
    var marks by mutableStateOf<Marks>(emptyMap())
        private set
    var choices by mutableStateOf<Map<String, KnownChoices>>(emptyMap())
        private set
    private var cards by mutableStateOf<Map<String, CardFile.Saved>>(emptyMap())

    /** The book whose page is open. */
    var shown by mutableStateOf<BookInfo?>(null)
        private set
    var working by mutableStateOf<Working?>(null)
        private set
    /** Why the book couldn't be counted. */
    var problem by mutableStateOf<String?>(null)
        private set
    /** Why the cards are missing or old. */
    var cardsProblem by mutableStateOf<AnkiLookup.Problem?>(null)
        private set
    var words by mutableStateOf<List<ListedWord>>(emptyList())
        private set
    var summary by mutableStateOf<Summary?>(null)
        private set
    var otherLanguage by mutableStateOf(false)
        private set
    /** The known share of each book that was counted. */
    var percents by mutableStateOf<Map<String, Int>>(emptyMap())
        private set
    /** Said once; [undoable] offers to take the marks back. */
    var message by mutableStateOf<String?>(null)
    var undoable by mutableStateOf(false)
        private set

    private var count: BookCount? = null
    private var before: Pair<String, Map<String, WordState>>? = null
    private var counting: Job? = null
    private var countingBook: String? = null
    private var reading: Job? = null
    private var judging: Job? = null
    private val disk = Mutex()
    private val loading: Job

    init {
        loading = scope.launch {
            val (savedMarks, savedCards) = withContext(Dispatchers.IO) {
                MarkFile(File(folder, "marks.json")).read() to LANGUAGES.mapNotNull { code -> cardFile(code).read()?.let { code to it } }.toMap()
            }
            marks = savedMarks
            cards = savedCards
            choices = LANGUAGES.associateWith { settings.known(it).first() }
            judge()
        }
        scope.launch { goOn() }
    }

    private fun cardFile(language: String) = CardFile(File(folder, "cards-$language.tsv"))

    /** Finish what was being counted when Android closed the app. */
    private suspend fun goOn() {
        loading.join()
        val unfinished = withContext(Dispatchers.IO) {
            library.books().filter { library.counted(it.id).exists() && CountFile(library.counted(it.id)).read()?.finished == false }
        }
        for (info in unfinished) {
            if (counting?.isActive == true) return // the user has asked for another one meanwhile
            count(info)
            counting?.join()
        }
    }

    // ---- the page -------------------------------------------------------------------

    fun open(info: BookInfo) {
        shown = info
        problem = null
        words = emptyList()
        summary = null
        count = null
        scope.launch {
            loading.join()
            if (shown?.id != info.id) return@launch
            count(info)
            readCards(info.language, onlyIfOld = true)
        }
    }

    /** The count goes on without the page. */
    fun close() {
        shown = null
    }

    fun cancel() {
        counting?.cancel()
        working = null
        // Cancelled by hand, so it doesn't go on by itself.
        val id = countingBook ?: return
        val stopped = counting
        scope.launch { stopped?.join(); withContext(Dispatchers.IO) { disk.withLock { if (CountFile(library.counted(id)).read()?.finished == false) library.counted(id).delete() } } }
        if (count == null) close()
    }

    fun retry() {
        shown?.let(::open)
    }

    private fun count(info: BookInfo) {
        if (counting?.isActive == true && countingBook == info.id) return
        counting?.cancel()
        val earlier = counting
        countingBook = info.id
        counting = scope.launch {
            earlier?.join() // it may be writing its file
            fun mine() = shown?.id == info.id
            if (mine()) working = Working("Looking at the book…", null)
            try {
                val result = withContext(Dispatchers.Default) {
                    val file = CountFile(library.counted(info.id))
                    file.read()?.takeIf { it.finished && it.language == info.language } ?: run {
                        val book = BookFile.read(library.parsed(info.id)) ?: throw IOException("Open this book once, then try again.")
                        val forms = WordForms.of(info.language) ?: throw IOException("Words can't be counted in this language yet.")
                        var told = -1
                        countBook(book, info.language, forms, file) { done, total ->
                            ensureActive()
                            val percent = if (total == 0) 100 else done * 100 / total
                            if (percent != told) {
                                told = percent
                                val chapter = book.chapterAt(done)?.title
                                scope.launch { if (mine() && counting?.isActive == true) working = Working(chapter?.let { "Reading “$it”" } ?: "Reading the book…", percent / 100f) }
                            }
                        }
                    }
                }
                if (mine()) {
                    count = result
                    otherLanguage = looksLikeAnotherLanguage(result.words)
                    if (result.words.isEmpty()) problem = "No words were found in this book."
                }
                judge()
            } catch (e: CancellationException) {
                throw e
            } catch (e: IOException) {
                if (mine()) problem = e.message
            } catch (_: OutOfMemoryError) {
                if (mine()) problem = "This book is too large for this phone."
            }
            if (mine()) working = null
        }
    }

    /** Work out again what is known. */
    private fun judge() {
        judging?.cancel()
        judging = scope.launch {
            val info = shown
            val counted = count
            val judged = withContext(Dispatchers.Default) { counted?.let { judged(it) } }
            if (judged != null && shown?.id == info?.id) {
                words = judged
                summary = summarise(judged.filter { !it.isName }.map { it.word.rank to it.state })
            }
            percents = withContext(Dispatchers.Default) {
                library.books().filter { !nothingKnown(it.language) }.mapNotNull { book ->
                    ensureActive()
                    val saved = CountFile(library.counted(book.id)).read()?.takeIf { it.finished && it.language == book.language } ?: return@mapNotNull null
                    book.id to summarise(judged(saved).filter { !it.isName }.map { it.word.rank to it.state }).percent
                }.toMap()
            }
        }
    }

    private fun judged(count: BookCount): List<ListedWord> {
        val marked = marks[count.language].orEmpty()
        val choice = choicesFor(count.language)
        val known = cards[count.language]?.cards ?: CardWords()
        return count.words.map { ListedWord(it, wordState(it.base, it.rank, choice, known, marked), it.isName && it.base !in marked) }
            .sortedWith(compareBy({ it.word.rank ?: Int.MAX_VALUE }, { it.word.base }))
    }

    /** No cards, marks or common words yet: "0% known" would only say that. */
    fun nothingKnown(language: String) =
        cards[language]?.cards?.sentences.isNullOrEmpty() && marks[language].isNullOrEmpty() && choicesFor(language).commonLimit == 0

    fun choicesFor(language: String) = choices[language] ?: KnownChoices()

    fun cardCountFor(language: String) = cards[language]?.cards?.notes ?: 0

    fun setChoices(language: String, new: KnownChoices) {
        val old = choicesFor(language)
        choices = choices + (language to new)
        scope.launch { settings.setKnown(language, new) }
        judge()
        if (new.deck != old.deck) readCards(language, onlyIfOld = false)
    }

    // ---- cards --------------------------------------------------------------------------

    fun readCards(language: String, onlyIfOld: Boolean) {
        reading?.cancel()
        reading = scope.launch {
            val target = settings.target(language).first()
            val deck = choicesFor(language).deck.ifEmpty { target.deck }
            val key = listOf(deck, target.sentenceField).joinToString("\t")
            val old = cards[language]
            if (onlyIfOld && old != null && old.key == key && clock() - old.at in 0..CARDS_FRESH_MS) return@launch
            if (deck.isEmpty()) {
                cardsProblem = AnkiLookup.Problem("Choose the deck with your cards.", app.immersiontools.core.Fix.OPEN_SETTINGS)
                return@launch
            }
            val others = LANGUAGES.filter { it != language }.map { settings.target(it).first().deck }.filter { it.isNotEmpty() && it != deck }
            val answer = services.readCards(deckQuery(deck, others), target.sentenceField, language) { done, total ->
                scope.launch { if (counting?.isActive != true && shown != null && reading?.isActive == true) working = Working("Reading your cards: $done of $total", done.toFloat() / total) }
            }
            if (counting?.isActive != true) working = null
            when (answer) {
                is CardsAnswer.Problem -> cardsProblem = answer.problem
                is CardsAnswer.Found -> {
                    cardsProblem = null
                    val saved = CardFile.Saved(key, clock(), answer.cards)
                    cards = cards + (language to saved)
                    judge()
                    withContext(Dispatchers.IO) { keep { cardFile(language).write(saved) } }
                }
            }
        }
    }

    // ---- marks ---------------------------------------------------------------------------

    /** Mark base forms, each with its own state; [WordState.NEW] removes the mark. */
    fun mark(language: String, states: Map<String, WordState>, said: String?) {
        val old = marks[language].orEmpty()
        val now = old + states.filterValues { it != WordState.NEW } - states.filterValues { it == WordState.NEW }.keys
        if (now == old) return
        before = language to old
        set(language, now)
        undoable = true
        message = said
    }

    fun mark(language: String, base: String, state: WordState) = mark(
        language, mapOf(base to state),
        when (state) {
            WordState.NEW -> "“$base” isn't marked any more."
            WordState.IGNORED -> "“$base” is ignored."
            else -> "“$base” is marked as ${state.name.lowercase()}."
        },
    )

    /** From the page, where the button itself shows the mark and takes it back. */
    fun markQuietly(language: String, base: String, state: WordState) = mark(language, mapOf(base to state), null)

    fun undo() {
        val (language, old) = before ?: return
        before = null
        undoable = false
        set(language, old)
    }

    private fun set(language: String, now: Map<String, WordState>) {
        marks = marks + (language to now)
        judge()
        scope.launch { withContext(Dispatchers.IO) { keep { MarkFile(File(folder, "marks.json")).write(marks) } } }
    }

    fun export(language: String, to: Uri) = files("The marks couldn't be saved") {
        services.writeText(to, marksText(marks[language].orEmpty()))
        "Saved the marks of ${wordCount(marks[language].orEmpty().size)}."
    }

    fun import(language: String, from: Uri) = files("The file couldn't be read") {
        val text = services.readText(from)
        val found = withContext(Dispatchers.Default) { WordForms.of(language)?.let { readMarks(text, language, it) }.orEmpty() }
        if (found.isEmpty()) "No words were found in this file."
        else {
            mark(language, found, "Marked ${wordCount(found.size)} from the file.")
            null
        }
    }

    private fun files(problem: String, work: suspend () -> String?) {
        scope.launch {
            val said = try {
                work()
            } catch (e: IOException) {
                "$problem: ${e.message}"
            } ?: return@launch
            undoable = false
            message = said
        }
    }

    private suspend fun keep(write: () -> Unit) = disk.withLock {
        try {
            write()
        } catch (_: IOException) {
            // Storage is full; it is written with the next change.
        }
    }
}

fun wordCount(count: Int) = if (count == 1) "1 word" else "%,d words".format(count)
