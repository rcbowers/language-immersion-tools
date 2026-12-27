package app.immersiontools.core.book

import app.immersiontools.core.AddResult
import app.immersiontools.core.MiningCard
import app.immersiontools.core.SPANISH
import app.immersiontools.core.Span
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.test.StandardTestDispatcher
import kotlinx.coroutines.test.TestScope
import kotlinx.coroutines.test.advanceUntilIdle
import kotlinx.coroutines.test.runTest
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull
import kotlin.test.assertTrue

@OptIn(ExperimentalCoroutinesApi::class)
class ReadingSessionTest {
    private val asked = mutableListOf<String>()
    private val translated = mutableListOf<String>()
    private val added = mutableListOf<MiningCard>()
    private val text = "Llegó a EE. UU. de noche.\nNo durmió. Al fin, amaneció."
    private val book = Book("b", listOf(TextBlock("Otro párrafo."), TextBlock(text)), emptyList(), emptyList())

    private fun run(test: suspend TestScope.(ReadingSession) -> Unit) = runTest {
        val session = ReadingSession(
            CoroutineScope(StandardTestDispatcher(testScheduler)),
            { text, _ -> asked += text; "<$text>" },
            { card, _ -> added += card; AddResult.Added },
            StandardTestDispatcher(testScheduler),
            onTranslated = { translated += it },
        )
        session.open(book, SPANISH)
        test(session)
    }

    private fun ReadingSession.words() = picked.value!!.words.let { text.substring(it.start, it.end) }
    private fun ReadingSession.sentence() = picked.value!!.sentence.let { text.substring(it.start, it.end) }

    @Test
    fun `a tapped word is translated, but its sentence only when asked`() = run { s ->
        s.tap(1, text.indexOf("noche") + 2); advanceUntilIdle()
        assertEquals("noche", s.words())
        assertEquals(listOf("noche"), asked)
        s.mining.addCard(); advanceUntilIdle()
        s.pickSentence(); advanceUntilIdle()
        assertEquals(listOf("noche", "Llegó a EE. UU. de noche."), asked)
        assertEquals(s.picked.value!!.sentence, s.picked.value!!.highlighted)
        s.mining.addCard(); advanceUntilIdle()
        assertEquals(listOf("noche" to "<noche>", "" to "<Llegó a EE. UU. de noche.>"), added.map { it.word to it.translation })
        assertTrue(added.all { it.sentence == "Llegó a EE. UU. de noche." })
        s.pickWords(); advanceUntilIdle()
        assertEquals("<noche>", s.mining.state.value.gloss)
        assertEquals(2, asked.size)
    }

    @Test
    fun `a whole sentence can be picked at once`() = run { s ->
        s.tapSentence(1, text.indexOf("No")); advanceUntilIdle()
        assertTrue(s.picked.value!!.whole)
        assertEquals("No durmió.", s.sentence())
        assertEquals("<No durmió.>", s.mining.state.value.translation)
        assertEquals(emptyList(), translated) // no word was tapped
        s.pickWords(); advanceUntilIdle()
        assertEquals("No", s.words())
    }

    @Test
    fun `the ends of the highlight move over words and never cross`() = run { s ->
        s.tap(1, text.indexOf("durmió")); advanceUntilIdle()
        val start = s.picked.value!!
        val back = s.preview(start, start = false, offset = 0)
        assertEquals(start.words, back.words)
        assertEquals(start.words, s.preview(start, start = true, offset = text.length).words)
        s.pick(s.preview(start, start = false, offset = text.indexOf("fin") + 1)); advanceUntilIdle()
        assertEquals("durmió. Al fin", s.words())
        assertEquals("No durmió. Al fin, amaneció.", s.sentence())
        assertEquals("<durmió. Al fin>", s.mining.state.value.gloss)
        s.pick(s.preview(s.picked.value!!, start = true, offset = text.indexOf("noche"))); advanceUntilIdle()
        assertEquals(text, s.sentence())
        s.mining.addCard(); advanceUntilIdle()
        assertEquals("noche. No durmió. Al fin", added.single().word)
        assertEquals(text.replace('\n', ' '), added.single().sentence)
    }

    @Test
    fun `the end of a whole sentence can be moved to pick part of it`() = run { s ->
        s.tap(1, text.indexOf("noche")); advanceUntilIdle()
        s.pickSentence(); advanceUntilIdle()
        s.pick(s.preview(s.picked.value!!, start = false, offset = text.indexOf("EE") + 1)); advanceUntilIdle()
        assertEquals("Llegó a EE", s.words())
        assertEquals(false, s.picked.value!!.whole)
    }

    @Test
    fun `spaces pick nothing, and clearing forgets`() = run { s ->
        s.tap(1, text.indexOf(" a ")); advanceUntilIdle()
        assertNull(s.picked.value)
        s.tap(0, 0); s.clear(); advanceUntilIdle()
        assertNull(s.picked.value)
        s.tap(0, 0); advanceUntilIdle()
        assertEquals(Span(0, 4), s.picked.value!!.words)
    }
}
