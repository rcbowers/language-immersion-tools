package app.immersiontools.core.words

import app.immersiontools.core.CHINESE
import app.immersiontools.core.ChineseSplitter
import app.immersiontools.core.WordForms
import app.immersiontools.core.book.Book
import app.immersiontools.core.book.TextBlock
import app.immersiontools.core.normal
import app.immersiontools.core.tokenize
import org.json.JSONException
import org.json.JSONObject
import java.io.File
import java.io.IOException

private const val VERSION = 1 // raise it when counting changes, so that old counts aren't used

/** The words of a book's first [done] blocks of [total]. */
class BookCount(val language: String, val done: Int, val total: Int, val words: List<CountedWord>) {
    val finished get() = done >= total
}

private fun writeWhole(file: File, text: String) {
    file.parentFile?.mkdirs()
    val partial = File(file.path + ".part")
    partial.writeText(text)
    if (!partial.renameTo(file)) throw IOException("${file.name} could not be replaced")
}

/** Keeps a count, also a half-finished one, so that it goes on where it was after Android has closed the app. */
class CountFile(private val file: File) {
    fun write(count: BookCount) = writeWhole(file, buildString {
        append("$VERSION\t${count.language}\t${count.done}\t${count.total}\n")
        for (it in count.words) append("${it.base}\t${it.form}\t${it.rank ?: ""}\t${if (it.lower) 1 else 0}\t${if (it.name) 1 else 0}\t${it.example}\n")
    })

    /** Null if nothing usable was counted. */
    fun read(): BookCount? = try {
        val lines = file.readLines()
        val (version, language, done, total) = lines.first().split('\t')
        if (version.toInt() != VERSION) null
        else BookCount(language, done.toInt(), total.toInt(), lines.drop(1).map { line ->
            val (base, form, rank, lower, name) = line.split('\t', limit = 6)
            CountedWord(base, form, rank.toIntOrNull(), line.split('\t', limit = 6)[5], lower == "1", name == "1")
        })
    } catch (_: IOException) {
        null
    } catch (_: RuntimeException) { // damaged: it is counted again
        null
    }
}

/**
 * Counts the words of [book], from where [file] left off. [onProgress] is told the block it is at and may throw to stop;
 * the words until then are kept.
 */
fun countBook(book: Book, language: String, forms: WordForms, file: CountFile, clock: () -> Long = System::currentTimeMillis, onProgress: (Int, Int) -> Unit): BookCount {
    val total = book.blocks.size
    val counter = WordCounter(language, forms)
    val before = file.read()?.takeIf { it.language == language && it.total == total }
    before?.let { counter.restore(it.words) }
    var saved = clock()
    fun keep(done: Int) = BookCount(language, done, total, counter.counted.toList()).also {
        try {
            file.write(it)
        } catch (_: IOException) {
            // Storage is full. The count is still right, it only can't be kept.
        }
    }
    var done = before?.done ?: 0
    if (done == 0) keep(0) // so that it is known to be wanted
    while (done < total) {
        onProgress(done, total)
        (book.blocks[done] as? TextBlock)?.let { counter.add(it.text) }
        done++
        if (clock() - saved > 1_500) {
            keep(done)
            saved = clock()
        }
    }
    onProgress(total, total)
    return keep(total)
}

/** The words on the cards as last read. [key] is the deck and field they are from. */
class CardFile(private val file: File) {
    class Saved(val key: String, val at: Long, val cards: CardWords)

    fun write(saved: Saved) = writeWhole(file, buildString {
        append("$VERSION\t${saved.at}\t${saved.cards.notes}\t${saved.key.replace('\n', ' ')}\n")
        for (base in saved.cards.targets.keys + saved.cards.sentences.keys) {
            append("$base\t${saved.cards.targets[base]?.ordinal ?: ""}\t${saved.cards.sentences[base]?.ordinal ?: ""}\n")
        }
    })

    fun read(): Saved? = try {
        val lines = file.readLines()
        val (version, at, notes, key) = lines.first().split('\t', limit = 4)
        val targets = mutableMapOf<String, CardLevel>()
        val sentences = mutableMapOf<String, CardLevel>()
        for (line in lines.drop(1)) {
            val (base, target, sentence) = line.split('\t')
            target.toIntOrNull()?.let { targets[base] = CardLevel.entries[it] }
            sentence.toIntOrNull()?.let { sentences[base] = CardLevel.entries[it] }
        }
        if (version.toInt() != VERSION) null else Saved(key, at.toLong(), CardWords(targets, sentences, notes.toInt()))
    } catch (_: IOException) {
        null
    } catch (_: RuntimeException) {
        null
    }
}

/** Words marked by hand: base form to state, for each language. */
typealias Marks = Map<String, Map<String, WordState>>

/** The same file as the desktop's `word_marks.json`. */
class MarkFile(private val file: File) {
    fun write(marks: Marks) = writeWhole(file, JSONObject(marks.mapValues { (_, words) -> JSONObject(words.mapValues { it.value.name.lowercase() }) }).toString())

    fun read(): Marks = try {
        if (!file.exists()) emptyMap()
        else JSONObject(file.readText()).let { all ->
            all.keys().asSequence().associateWith { language ->
                val words = all.getJSONObject(language)
                words.keys().asSequence().mapNotNull { word -> markOf(words.getString(word))?.let { word to it } }.toMap()
            }
        }
    } catch (_: JSONException) {
        file.renameTo(File(file.path + ".damaged")) // never write over marks that can't be read
        emptyMap()
    }
}

private fun markOf(name: String) = WordState.entries.firstOrNull { it != WordState.NEW && it.name.equals(name.trim(), ignoreCase = true) }

private const val HEADER = "Word,Status"

/** To move marks to the desktop app or another phone; both read it with [readMarks]. */
fun marksText(marks: Map<String, WordState>): String =
    "\uFEFF$HEADER\r\n" + marks.entries.sortedBy { it.key }.joinToString("") { "${it.key},${it.value.name.lowercase()}\r\n" }

/** From [marksText], or any list with a word at the start of each line; those count as known. Ports `core/word_import.py`. */
fun readMarks(text: String, language: String, forms: WordForms): Map<String, WordState> {
    val found = LinkedHashMap<String, WordState>()
    for (line in text.removePrefix("\uFEFF").lines()) {
        if (line.trim().equals(HEADER, ignoreCase = true)) continue
        val cells = line.split('\t', ';', ',').map { it.trim().trim('"') }
        val mark = cells.getOrNull(1)?.let(::markOf)
        if (mark != null && cells[0].isNotEmpty()) { // a base form already
            found[normal(cells[0]).let { if (language == CHINESE) ChineseSplitter.simplified(it) else it }] = mark
        } else for (token in tokenize(cells[0], language)) {
            if (token.text.any { it.isLetter() }) forms.lookUp(token).base.takeIf { it.isNotEmpty() }?.let { found[it] = WordState.KNOWN }
        }
    }
    return found
}
