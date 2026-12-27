package app.immersiontools.core.book

import app.immersiontools.core.JAPANESE
import app.immersiontools.core.SPANISH
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceTimeBy
import kotlinx.coroutines.test.runCurrent
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

@OptIn(ExperimentalCoroutinesApi::class)
class NarratorTest {
    private class Voice : Speaker {
        override var listener: SpeakerListener? = null
        val queue = mutableListOf<Pair<String, String>>()
        var styles = mutableListOf<SpeechStyle>()
        var problem: SpeechException? = null
        override suspend fun prepare(language: String, style: SpeechStyle) { styles += style; problem?.let { throw it } }
        override fun say(id: String, text: String) { queue += id to text }
        override fun stop() = queue.clear()
        override suspend fun voices(language: String) = emptyList<SpeechVoice>()
        fun begin() = listener!!.onStart(queue.first().first)
        fun finish() = queue.removeAt(0).let { listener!!.onDone(it.first) }
        val texts get() = queue.map { it.second }
    }

    private val voice = Voice()
    private var style = SpeechStyle()
    private val text = "Llegó de noche. No durmió. Al fin, amaneció."
    private val book = Book("b", listOf(
        TextBlock("Uno.", TextKind.HEADING), TextBlock(text), PictureBlock("0", 9, 9), TextBlock("* * *", TextKind.MARK), TextBlock("Fin."),
    ), emptyList(), emptyList())

    private fun run(test: suspend TestScope.(Narrator) -> Unit) = runTest {
        val dispatcher = StandardTestDispatcher(testScheduler)
        val narrator = Narrator(CoroutineScope(dispatcher), voice) { style }
        narrator.open(book, SPANISH)
        test(narrator)
        narrator.stop()
    }

    private val Narrator.now get() = state.value

    @Test
    fun `it reads from the tapped sentence to the end of the book`() = run { n ->
        n.choose(Position(0)); assertEquals(Stage.CHOOSING, n.now.stage)
        n.start(Position(1, text.indexOf("durmió") + 3)); runCurrent()
        assertEquals(listOf("No durmió.", "Al fin, amaneció.", "Fin."), voice.texts) // no picture, no ornament
        voice.begin()
        assertEquals("No durmió.", n.now.passage!!.sentence.let { text.substring(it.start, it.end) })
        voice.finish(); voice.begin()
        voice.listener!!.onWord(voice.queue.first().first, 8, 16)
        assertEquals("amaneció", n.now.passage!!.word!!.let { text.substring(it.start, it.end) })
        assertEquals(Position(1, text.indexOf("amaneció")), n.now.passage!!.place)
        voice.finish(); voice.begin(); assertEquals(4, n.now.passage!!.block)
        voice.finish()
        assertEquals(Narration(), n.now)
    }

    @Test
    fun `after a pause it goes on from the start of the sentence`() = run { n ->
        n.choose(Position(0)); n.start(Position(1)); runCurrent()
        voice.begin(); voice.finish(); voice.begin()
        val id = voice.queue.first().first
        voice.listener!!.onWord(id, 3, 9)
        n.pause()
        assertEquals(emptyList(), voice.texts)
        assertEquals(Stage.PAUSED, n.now.stage); assertNull(n.now.passage!!.word)
        val paused = n.now
        voice.listener!!.onDone(id); voice.listener!!.onWord(id, 0, 2); voice.listener!!.onError(id) // too late
        assertEquals(paused, n.now)
        style = SpeechStyle("other", 80)
        n.resume(); runCurrent()
        assertEquals("No durmió.", voice.texts.first())
        assertEquals(style, voice.styles.last()) // changes made meanwhile count
    }

    @Test
    fun `the place to return to is the one before listening began`() = run { n ->
        n.choose(Position(1, 5)); n.start(Position(1)); runCurrent(); voice.begin()
        n.pause(); n.choose(Position(4)); assertEquals(Position(1, 5), n.now.returnTo)
        n.cancelChoosing(); assertEquals(Stage.PAUSED, n.now.stage)
        n.stop(); assertNull(n.now.returnTo)
        n.choose(Position(4)); assertEquals(Position(4), n.now.returnTo)
        n.cancelChoosing(); assertEquals(Narration(), n.now)
    }

    @Test
    fun `starting without choosing first remembers where the reader was`() = run { n ->
        n.start(Position(1, 20), here = Position(1, 3)); runCurrent(); voice.begin()
        assertEquals(Position(1, 3), n.now.returnTo)
        n.pause(); n.start(Position(4), here = Position(1)); assertEquals(Position(1, 3), n.now.returnTo)
    }

    @Test
    fun `a page starts with the first sentence that begins on it`() = run { n ->
        n.startPage(Position(1, 5), Position(2)); runCurrent()
        assertEquals("No durmió.", voice.texts.first())
        n.startPage(Position(1, 5), Position(1, 10)); runCurrent() // none does
        assertEquals("Llegó de noche.", voice.texts.first())
        n.startPage(Position(2), Position(3)); runCurrent() // only a picture
        assertEquals("Fin.", voice.texts.first())
    }

    @Test
    fun `a pause before the voice is ready keeps the new place`() = run { n ->
        n.start(Position(1, text.indexOf("fin"))); n.pause(); n.resume(); runCurrent()
        assertEquals("Al fin, amaneció.", voice.texts.first())
    }

    @Test
    fun `a pause while the voice is still starting keeps it quiet`() = run { n ->
        n.start(Position(1)); n.pause(); runCurrent()
        assertEquals(emptyList(), voice.texts); assertEquals(Stage.PAUSED, n.now.stage)
    }

    @Test
    fun `problems pause it, and it can be tried again`() = run { n ->
        voice.problem = SpeechException("No voice", needsVoice = true)
        n.start(Position(1)); runCurrent()
        assertEquals(Stage.PAUSED, n.now.stage); assertTrue(n.now.problem!!.needsVoice)
        voice.problem = null
        n.resume(); runCurrent(); voice.begin()
        assertNull(n.now.problem)
        voice.listener!!.onError(voice.queue.first().first)
        assertNotNull(n.now.problem); assertEquals(Stage.PAUSED, n.now.stage)
    }

    @Test
    fun `the sleep timer counts only while playing`() = run { n ->
        n.start(Position(1)); runCurrent(); voice.begin()
        n.sleepAfter(2)
        advanceTimeBy(61_000); assertEquals(1, n.now.sleep)
        n.pause(); advanceTimeBy(600_000); assertEquals(1, n.now.sleep)
        n.resume(); runCurrent(); advanceTimeBy(61_000)
        assertEquals(Stage.PAUSED, n.now.stage); assertNull(n.now.sleep)
    }

    @Test
    fun `footnote numbers are not read, and places stay right`() {
        val noted = "Nunca queda intacto.3 Por eso dudan.[4] Costó 3.50 en 1985."
        val script = Script(Book("b", listOf(TextBlock(noted)), emptyList(), emptyList()))
        var place = Position(0)
        val said = generateSequence { script.at(place)?.also { place = it.next } }.toList()
        assertEquals(listOf("Nunca queda intacto.", "Por eso dudan.", "Costó 3.50 en 1985."), said.map { it.text.trim() })
        assertTrue(said.all { it.text.length == it.span.end - it.span.start })
    }

    @Test
    fun `long sentences are cut without losing anything`() {
        for (long in listOf("palabra, ".repeat(300).trim() + ".", "あ".repeat(2500))) {
            val script = Script(Book("b", listOf(TextBlock(long)), emptyList(), emptyList()))
            var place = Position(0)
            val said = generateSequence { script.at(place)?.also { place = it.next } }.toList()
            assertTrue(said.size > 2 && said.all { it.text.length <= LONGEST })
            assertEquals(long, said.joinToString("") { it.text })
        }
    }

    @Test
    fun `Japanese starts at the tapped sentence`() = run { n ->
        n.open(Book("b", listOf(TextBlock("雨だった。昨日は映画を見た。")), emptyList(), emptyList()), JAPANESE)
        n.start(Position(0, 9)); runCurrent()
        assertEquals("昨日は映画を見た。", voice.texts.first())
    }
}
