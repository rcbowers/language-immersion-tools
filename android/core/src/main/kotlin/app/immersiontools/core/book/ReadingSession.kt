package app.immersiontools.core.book

import app.immersiontools.core.CardSink
import app.immersiontools.core.MiningSession
import app.immersiontools.core.SPANISH
import app.immersiontools.core.Selection
import app.immersiontools.core.Span
import app.immersiontools.core.Token
import app.immersiontools.core.Translator
import app.immersiontools.core.tokenize
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** What is picked in a paragraph: [words], in the sentence(s) [sentence]. With [whole] the card is about all of it. */
data class Picked(val block: Int, val words: Span, val sentence: Span, val whole: Boolean = false) {
    val highlighted get() = if (whole) sentence else words
}

/**
 * Picking words in a book. [mining] has their translation and makes the card. Like [MiningSession], to be
 * used from one thread.
 */
class ReadingSession(
    private val scope: CoroutineScope,
    translator: Translator,
    cards: CardSink,
    private val worker: CoroutineDispatcher = Dispatchers.Default,
    onTranslated: (String) -> Unit = {},
) {
    /** The words of the paragraph being picked from. */
    private class Paragraph(val block: Int, val text: String, val tokens: List<Token>, val sentences: List<Span>)

    val mining = MiningSession(scope, translator, cards, worker, ::splitProse, onTranslated)
    private val _picked = MutableStateFlow<Picked?>(null)
    val picked: StateFlow<Picked?> = _picked.asStateFlow()

    private var book: Book? = null
    private var language = SPANISH
    private var paragraph: Paragraph? = null
    private var splitting: Job? = null

    fun open(book: Book?, language: String) {
        clear()
        paragraph = null
        this.book = book
        this.language = language
    }

    fun clear() {
        splitting?.cancel()
        _picked.value = null
        mining.clear()
    }

    /** Pick the word at a character of a paragraph. */
    fun tap(block: Int, offset: Int) = within(block) { pickAt(it, offset) }

    /** Pick the whole sentence at a character of a paragraph, and translate it. */
    fun tapSentence(block: Int, offset: Int) = within(block) { from ->
        val word = from.tokens.indexOfFirst { it.end > offset }
        if (word >= 0) {
            pick(from, word..word)
            pickSentence()
        }
    }

    /** Do something with a paragraph once it is split into words. */
    private fun within(block: Int, act: (Paragraph) -> Unit) {
        val text = (book?.blocks?.getOrNull(block) as? TextBlock)?.text ?: return
        splitting?.cancel()
        paragraph?.takeIf { it.block == block }?.let { return act(it) }
        val language = language
        splitting = scope.launch {
            // Same offsets, but on one line, which is how sentences are translated and put on cards.
            val line = text.replace('\n', ' ')
            val split = withContext(worker) { Paragraph(block, line, tokenize(line, language), splitProse(line)) }
            paragraph = split
            act(split)
        }
    }

    private fun pickAt(from: Paragraph, offset: Int) {
        val word = from.tokens.indexOfFirst { offset in it.start until it.end }
        if (word >= 0) pick(from, word..word)
    }

    /** What would be picked with one end of the highlight moved to a character. The ends don't cross. */
    fun preview(from: Picked, start: Boolean, offset: Int): Picked {
        val within = paragraph?.takeIf { it.block == from.block } ?: return from
        val words = wordsIn(within, from.highlighted) ?: return from
        val to = if (start) within.tokens.indexOfFirst { it.end > offset } else within.tokens.indexOfLast { it.start <= offset }
        val moved = when {
            start -> (if (to < 0) words.last else minOf(to, words.last))..words.last
            else -> words.first..maxOf(to, words.first)
        }
        return describe(within, moved)
    }

    /** Take over a [preview]. */
    fun pick(chosen: Picked) {
        val within = paragraph?.takeIf { it.block == chosen.block } ?: return
        pick(within, wordsIn(within, chosen.words) ?: return)
    }

    /** Translate the whole sentence, for a card about it. */
    fun pickSentence() {
        val now = _picked.value ?: return
        _picked.value = now.copy(whole = true)
        mining.selectWhole()
    }

    /** Back from the whole sentence to the words in it. */
    fun pickWords() {
        _picked.value?.let(::pick)
    }

    private fun pick(from: Paragraph, words: Selection) {
        val picked = describe(from, words)
        _picked.value = picked
        val (start, end) = picked.sentence
        val inside = from.tokens.withIndex().filter { (_, token) -> token.start < end && token.end > start }
        val first = inside.first().index
        mining.openWords(
            from.text.substring(start, end), language,
            inside.map { (_, token) -> token.copy(start = token.start - start, end = token.end - start) },
            words.first - first..words.last - first,
        )
    }

    private fun wordsIn(from: Paragraph, span: Span): Selection? {
        val first = from.tokens.indexOfFirst { it.end > span.start }
        val last = from.tokens.indexOfLast { it.start < span.end }
        return if (first in 0..last) first..last else null
    }

    private fun describe(from: Paragraph, words: Selection): Picked {
        val span = Span(from.tokens[words.first].start, from.tokens[words.last].end)
        val sentences = from.sentences.filter { it.overlaps(span) }
        val sentence = if (sentences.isEmpty()) span
        else Span(minOf(span.start, sentences.first().start), maxOf(span.end, sentences.last().end))
        return Picked(from.block, span, sentence)
    }
}
