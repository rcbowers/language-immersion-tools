package app.immersiontools.core.book

import app.immersiontools.core.SPANISH
import app.immersiontools.core.Span
import app.immersiontools.core.tokenize
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** [CHOOSING] is waiting for the reader to tap where to start. */
enum class Stage { OFF, CHOOSING, PLAYING, PAUSED }

/** What is being said: a sentence, and the [word] in it if the voice tells. */
data class Passage(val block: Int, val sentence: Span, val word: Span? = null) {
    val highlighted get() = word ?: sentence
    val place get() = Position(block, highlighted.start)
}

data class Narration(
    val stage: Stage = Stage.OFF,
    val passage: Passage? = null,
    /** Where the reader was before listening. */
    val returnTo: Position? = null,
    /** Minutes of listening until it pauses by itself. */
    val sleep: Int? = null,
    val problem: SpeechException? = null,
)

/** Reads a book aloud. To be used from one thread, like [ReadingSession]. */
class Narrator(
    private val scope: CoroutineScope,
    private val speaker: Speaker,
    private val worker: CoroutineDispatcher = Dispatchers.Default,
    private val style: suspend (language: String) -> SpeechStyle,
) : SpeakerListener {
    private val _state = MutableStateFlow(Narration())
    val state: StateFlow<Narration> = _state.asStateFlow()

    private var book: Book? = null
    private var script: Script? = null
    private var language = SPANISH
    /** Where to go on after a pause. */
    private var resumeAt = Position(0)
    /** Handed to the speaker and not finished; the first is being said. */
    private val waiting = ArrayDeque<Pair<String, Utterance>>()
    private var next: Position? = null
    private var count = 0
    private var starting: Job? = null
    private var sleeping: Job? = null

    init {
        speaker.listener = this
    }

    fun open(book: Book?, language: String) {
        stop()
        this.book = book
        this.language = language
        script = book?.let(::Script)
    }

    /** Let the reader tap where to start. [here] is the place to return to, unless there is one already. */
    fun choose(here: Position) {
        if (book == null) return
        silence()
        _state.update { it.copy(stage = Stage.CHOOSING, returnTo = it.returnTo ?: here, problem = null) }
    }

    fun cancelChoosing() {
        if (_state.value.stage != Stage.CHOOSING) return
        if (_state.value.passage == null) stop() else _state.update { it.copy(stage = Stage.PAUSED) }
    }

    /** Read aloud from the word at [place]. */
    fun start(place: Position) {
        val text = (book?.blocks?.getOrNull(place.block) as? TextBlock)?.text
        val language = language
        play {
            if (text == null) place
            else withContext(worker) { tokenize(text.replace('\n', ' '), language) }
                .firstOrNull { place.offset in it.start until it.end }?.let { place.copy(offset = it.start) } ?: place
        }
    }

    fun pause() {
        if (_state.value.stage != Stage.PLAYING) return
        silence()
        // Shows the sentence, because that is where it goes on.
        _state.update { it.copy(stage = Stage.PAUSED, passage = it.passage?.copy(word = null)) }
    }

    /** Go on from the start of the sentence that was interrupted. */
    fun resume() {
        if (_state.value.stage == Stage.PAUSED) play { resumeAt }
    }

    /** Stop listening. */
    fun stop() {
        silence()
        _state.value = Narration()
    }

    fun sleepAfter(minutes: Int?) {
        _state.update { it.copy(sleep = minutes) }
        if (_state.value.stage == Stage.PLAYING) countDown()
    }

    private fun play(from: suspend () -> Position) {
        val script = script ?: return
        silence()
        _state.update { it.copy(stage = Stage.PLAYING, problem = null) }
        starting = scope.launch {
            try {
                resumeAt = from()
                speaker.prepare(language, style(language))
                next = resumeAt
                fill(script)
                if (waiting.isEmpty()) stop() else countDown()
            } catch (e: SpeechException) {
                fail(e)
            }
        }
    }

    /** Hand over a few sentences ahead, so that there are no gaps. */
    private fun fill(script: Script) {
        while (waiting.size < AHEAD) {
            val utterance = next?.let(script::at) ?: return
            next = utterance.next
            val id = "${count++}"
            waiting += id to utterance
            speaker.say(id, utterance.text)
        }
    }

    private fun silence() {
        starting?.cancel()
        sleeping?.cancel()
        waiting.clear()
        next = null
        speaker.stop()
    }

    private fun fail(problem: SpeechException) {
        silence()
        _state.update { it.copy(stage = Stage.PAUSED, problem = problem) }
    }

    private fun countDown() {
        sleeping?.cancel()
        if (_state.value.sleep == null) return
        sleeping = scope.launch {
            while (true) {
                delay(60_000)
                val left = (_state.value.sleep ?: return@launch) - 1
                _state.update { it.copy(sleep = left.takeIf { left > 0 }) }
                if (left <= 0) return@launch pause()
            }
        }
    }

    // ---- from the speaker; what it says about something already given up is ignored ----

    override fun onStart(id: String) {
        val (_, said) = waiting.firstOrNull { it.first == id } ?: return
        resumeAt = Position(said.block, said.span.start)
        _state.update { it.copy(passage = Passage(said.block, said.span)) }
    }

    override fun onWord(id: String, start: Int, end: Int) {
        val (_, said) = waiting.firstOrNull { it.first == id } ?: return
        if (start < 0 || start >= end || end > said.text.length) return
        val word = Span(said.span.start + start, said.span.start + end)
        _state.update { it.copy(passage = Passage(said.block, said.span, word)) }
    }

    override fun onDone(id: String) {
        if (waiting.none { it.first == id }) return
        do { val finished = waiting.removeFirst().first } while (finished != id)
        script?.let(::fill)
        if (waiting.isEmpty()) stop() // the end of the book
    }

    override fun onError(id: String) {
        if (waiting.any { it.first == id }) fail(SpeechException("The voice stopped working. Try again, or choose another voice."))
    }

    override fun onInterrupted() = pause()

    private companion object {
        const val AHEAD = 3
    }
}
