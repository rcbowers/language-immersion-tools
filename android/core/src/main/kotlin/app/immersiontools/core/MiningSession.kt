package app.immersiontools.core

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

fun interface Translator {
    suspend fun translate(text: String, language: String): String
}

fun interface CardSink {
    suspend fun add(card: MiningCard, language: String): AddResult
}

enum class StatusKind { INFO, OK, WARNING, ERROR }

data class Status(val text: String, val kind: StatusKind = StatusKind.INFO, val fix: Fix = Fix.NONE)

data class MiningState(
    val line: String = "",
    val language: String = SPANISH,
    val tokens: List<Token> = emptyList(),
    val translation: String = "",
    val translating: Boolean = false,
    val selection: Selection? = null,
    val gloss: String = "",
    val glossing: Boolean = false,
    /** How common the selected word is; null for several words, or until it is known. */
    val use: WordUse? = null,
    val adding: Boolean = false,
    val status: Status? = null,
    /** What is in Anki, or on its way there, from this line; null stands for the whole sentence. */
    val added: Set<Selection?> = emptySet(),
    /** What of that still waits for AnkiDroid. */
    val waiting: Set<Selection?> = emptySet(),
)

/**
 * One line being mined: its translation, the selected word(s) and the card. Behaves like the desktop's
 * `ScreenMinerController`. All calls and [scope] must use the same single thread (the main one).
 * [onTranslated] is told the selected words that got a translation.
 */
class MiningSession(
    private val scope: CoroutineScope,
    private val translator: Translator,
    private val cards: CardSink,
    private val worker: CoroutineDispatcher = Dispatchers.Default,
    private val split: (String) -> List<Span> = ::splitSentences,
    private val onTranslated: (String) -> Unit = {},
) {
    private val _state = MutableStateFlow(MiningState())
    val state: StateFlow<MiningState> = _state.asStateFlow()

    private var tokenJob: Job? = null
    private var lineJob: Job? = null
    private var glossJob: Job? = null
    private var useJob: Job? = null
    private var addWhenTranslated = false
    private var anchor = 0
    private val glosses = mutableMapOf<String, String>()

    fun setLine(text: String, language: String) {
        clear()
        val line = joinLines(text, language)
        if (line.isEmpty()) return
        _state.value = MiningState(line, language)
        tokenJob = scope.launch {
            try {
                val tokens = withContext(worker) { tokenize(line, language) }
                _state.update { it.copy(tokens = tokens) }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                fail("Could not split this into words: ${e.message}")
            }
        }
        translateLine()
    }

    /**
     * Select words of a sentence that has been split into [tokens] already, as in a book. The sentence
     * itself is only translated by [selectWhole].
     */
    fun openWords(line: String, language: String, tokens: List<Token>, words: Selection) {
        if (_state.value.line != line || _state.value.language != language) {
            clear()
            _state.value = MiningState(line, language, tokens)
        }
        selectWords(words.first, words.last)
    }

    /** Make the card about the whole line, and translate that if it isn't yet. */
    fun selectWhole() {
        select(null)
        val now = _state.value
        if (now.line.isNotEmpty() && now.translation.isBlank() && !now.translating) translateLine()
    }

    /** Forget the line, and any result still on its way. */
    fun clear() {
        tokenJob?.cancel()
        lineJob?.cancel()
        glossJob?.cancel()
        useJob?.cancel()
        addWhenTranslated = false
        glosses.clear()
        _state.value = MiningState()
    }

    /** Tap a word to focus it, tap it again to clear. */
    fun tap(index: Int) {
        if (index !in _state.value.tokens.indices) return
        if (_state.value.selection == index..index) {
            select(null)
        } else {
            anchor = index
            select(index..index)
        }
    }

    /** Grow the selection into a phrase from the word tapped first. */
    fun extend(index: Int) {
        if (index !in _state.value.tokens.indices) return
        if (_state.value.selection == null) return tap(index)
        select(minOf(anchor, index)..maxOf(anchor, index))
    }

    /** Select a phrase in one go. */
    fun selectWords(first: Int, last: Int) {
        val words = _state.value.tokens.indices
        if (first !in words || last !in words) return
        anchor = first
        select(minOf(first, last)..maxOf(first, last))
    }

    fun clearSelection() = select(null)

    /** Replace the line's translation by hand; blank asks the translator again. */
    fun editTranslation(text: String) {
        if (_state.value.line.isEmpty()) return
        lineJob?.cancel()
        addWhenTranslated = false
        _state.update { it.copy(translation = text.trim(), translating = false, status = null) }
        if (text.isBlank()) translateLine()
    }

    /** Replace the selected word's translation by hand; blank asks the translator again. */
    fun editGloss(text: String) {
        val now = _state.value
        val query = glossQuery(now.line, now.tokens, now.selection ?: return, now.language)
        glossJob?.cancel()
        addWhenTranslated = false
        glosses.remove(query)
        _state.update { it.copy(gloss = text.trim(), glossing = false, status = null) }
        if (text.isBlank()) translateSelection() else glosses[query] = text.trim()
    }

    fun addCard() {
        val now = _state.value
        if (now.line.isEmpty() || now.adding) return
        val word = now.selection != null
        val translated = if (word) now.gloss else now.translation
        if (translated.isBlank()) {
            // Still running, or failed earlier and worth another try.
            if (word && !now.glossing) translateSelection() else if (!word && !now.translating) translateLine()
            addWhenTranslated = true
            _state.update { it.copy(status = Status("Will add the card once it is translated…")) }
            return
        }
        val card = buildCard(now.line, now.tokens, now.selection, now.language, now.translation, now.gloss)
        _state.update { it.copy(adding = true, status = Status("Adding to Anki…")) }
        scope.launch {
            val result = try {
                cards.add(card, now.language)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                AddResult.Failed("Card not added: ${e.message}")
            }
            val status = when (result) {
                AddResult.Added -> Status("Added to Anki: ${card.word.ifEmpty { "whole sentence" }}", StatusKind.OK)
                AddResult.Duplicate -> Status("Already in Anki.", StatusKind.WARNING)
                is AddResult.Kept -> Status("Kept until AnkiDroid is ready. ${result.why}", StatusKind.WARNING, result.fix)
                is AddResult.Failed -> Status(result.message, StatusKind.ERROR, result.fix)
            }
            val done = result !is AddResult.Failed
            _state.update {
                // A different line may be open by now; it keeps its own state.
                if (it.line != now.line) it.copy(status = status)
                else it.copy(adding = false, status = status, added = if (done) it.added + setOf(now.selection) else it.added,
                    waiting = if (result is AddResult.Kept) it.waiting + setOf(now.selection) else it.waiting)
            }
        }
    }

    /** The cards that waited for AnkiDroid have been sent. */
    fun sent() = _state.update { it.copy(status = null, waiting = emptySet()) }

    private fun select(selection: Selection?) {
        if (selection == _state.value.selection) return
        glossJob?.cancel()
        useJob?.cancel()
        addWhenTranslated = false
        _state.update { it.copy(selection = selection, gloss = "", glossing = false, use = null, status = null) }
        if (selection == null) return
        translateSelection()
        if (selection.first == selection.last) lookUpUse()
    }

    private fun lookUpUse() {
        val now = _state.value
        val token = now.tokens[now.selection?.first ?: return]
        useJob = scope.launch {
            val use = withContext(worker) { WordRanks.use(token, now.language) }
            _state.update { it.copy(use = use) }
        }
    }

    private fun translateLine() {
        val now = _state.value
        _state.update { it.copy(translating = true) }
        lineJob = scope.launch {
            // One sentence at a time: translators tend to drop sentences from longer input.
            val translation = attempt {
                split(now.line).map { translator.translate(now.line.substring(it.start, it.end), now.language) }
                    .joinToString(" ")
            }
            _state.update { it.copy(translation = translation.orEmpty(), translating = false) }
            if (_state.value.selection == null) resumeAdd(translation)
        }
    }

    private fun translateSelection() {
        val now = _state.value
        val query = glossQuery(now.line, now.tokens, now.selection ?: return, now.language)
        glosses[query]?.let { known ->
            _state.update { it.copy(gloss = known) }
            return
        }
        _state.update { it.copy(glossing = true) }
        glossJob = scope.launch {
            val gloss = attempt { translator.translate(query, now.language) }
            if (!gloss.isNullOrBlank()) {
                glosses[query] = gloss
                onTranslated(joinLines(selectedText(now.line, now.tokens, now.selection), now.language))
            }
            _state.update { it.copy(gloss = gloss.orEmpty(), glossing = false) }
            resumeAdd(gloss)
        }
    }

    private fun resumeAdd(translated: String?) {
        if (!addWhenTranslated) return
        addWhenTranslated = false
        if (!translated.isNullOrBlank()) addCard()
        else if (translated != null) fail("There is no translation for this.")
    }

    private suspend fun attempt(work: suspend () -> String): String? = try {
        work()
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        fail("Translation failed: ${e.message}")
        null
    }

    private fun fail(message: String) = _state.update { it.copy(status = Status(message, StatusKind.ERROR)) }
}
