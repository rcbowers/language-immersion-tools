package app.immersiontools.core

import kotlinx.coroutines.CompletableDeferred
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
class MiningSessionTest {
    private val asked = mutableListOf<String>()
    private val waiting = mutableMapOf<String, CompletableDeferred<String>>()
    private val added = mutableListOf<MiningCard>()
    private var result: AddResult = AddResult.Added

    private val translated = mutableListOf<String>()

    private fun TestScope.session() = MiningSession(
        CoroutineScope(StandardTestDispatcher(testScheduler)),
        { text, _ -> asked += text; waiting[text]?.await() ?: "<$text>" },
        { card, _ -> added += card; result },
        StandardTestDispatcher(testScheduler),
        onTranslated = { translated += it },
    )

    private fun run(test: suspend TestScope.(MiningSession) -> Unit) = runTest { test(session()) }
    private fun hold(text: String) = CompletableDeferred<String>().also { waiting[text] = it }

    @Test
    fun `sentences are translated one at a time`() = run { s ->
        s.setLine("Hola. Voy a\ncasa.", SPANISH)
        testScheduler.advanceUntilIdle()
        assertEquals("<Hola.> <Voy a casa.>", s.state.value.translation)
        assertEquals("Hola. Voy a casa.", s.state.value.line)
    }

    @Test
    fun `a tapped word becomes the focus, and no word means a sentence card`() = run { s ->
        s.setLine("Voy a casa", SPANISH); advanceUntilIdle()
        s.addCard(); advanceUntilIdle()
        s.tap(2); advanceUntilIdle()
        s.addCard(); advanceUntilIdle()
        assertEquals(listOf("" to "<Voy a casa>", "casa" to "<casa>"), added.map { it.word to it.translation })
        assertEquals(StatusKind.OK, s.state.value.status?.kind)
    }

    @Test
    fun `phrases extend from the first word and a second tap clears`() = run { s ->
        s.setLine("uno dos tres cuatro", SPANISH); advanceUntilIdle()
        s.tap(1); s.extend(3); assertEquals(1..3, s.state.value.selection)
        s.extend(0); assertEquals(0..1, s.state.value.selection)
        s.tap(2); s.tap(2); assertNull(s.state.value.selection)
        s.tap(99); assertNull(s.state.value.selection)
    }

    @Test
    fun `results for an older line or word are dropped`() = run { s ->
        val old = hold("viejo")
        s.setLine("viejo", SPANISH); advanceUntilIdle()
        s.setLine("uno dos", SPANISH); advanceUntilIdle()
        old.complete("OLD"); advanceUntilIdle()
        assertEquals("<uno dos>", s.state.value.translation)
        val uno = hold("uno")
        s.tap(0); advanceUntilIdle(); s.tap(1); advanceUntilIdle()
        uno.complete("OLD"); advanceUntilIdle()
        assertEquals("<dos>", s.state.value.gloss)
    }

    @Test
    fun `adding waits for the translation`() = run { s ->
        val gloss = hold("casa")
        s.setLine("Voy a casa", SPANISH); advanceUntilIdle()
        s.tap(2); s.addCard(); advanceUntilIdle()
        assertTrue(added.isEmpty())
        gloss.complete("home"); advanceUntilIdle()
        assertEquals("home", added.single().translation)
    }

    @Test
    fun `picking another word cancels a waiting add`() = run { s ->
        hold("casa")
        s.setLine("Voy a casa", SPANISH); advanceUntilIdle()
        s.tap(2); s.addCard(); s.tap(0); advanceUntilIdle()
        assertTrue(added.isEmpty())
    }

    @Test
    fun `a failed translation is reported and add retries it`() = run { s ->
        hold("hola").completeExceptionally(IllegalStateException("offline"))
        s.setLine("hola", SPANISH); advanceUntilIdle()
        assertEquals("Translation failed: offline", s.state.value.status?.text)
        waiting.clear()
        s.addCard(); advanceUntilIdle()
        assertEquals("<hola>", added.single().translation)
    }

    @Test
    fun `words already translated are not asked again`() = run { s ->
        s.setLine("uno dos", SPANISH); advanceUntilIdle()
        s.tap(0); advanceUntilIdle(); s.tap(1); advanceUntilIdle(); s.tap(0); advanceUntilIdle()
        assertEquals("<uno>", s.state.value.gloss)
        assertEquals(1, asked.count { it == "uno" })
    }

    @Test
    fun `a card that fails can be added again`() = run { s ->
        result = AddResult.Failed("no permission", Fix.GRANT_PERMISSION)
        s.setLine("hola", SPANISH); advanceUntilIdle()
        s.addCard(); advanceUntilIdle()
        assertEquals(Status("no permission", StatusKind.ERROR, Fix.GRANT_PERMISSION), s.state.value.status)
        result = AddResult.Duplicate
        s.addCard(); advanceUntilIdle()
        assertEquals("Already in Anki.", s.state.value.status?.text)
    }

    @Test
    fun `japanese verbs are looked up in dictionary form but keep their form on the card`() = run { s ->
        s.setLine("映画を見ました。", JAPANESE); advanceUntilIdle()
        val tokens = s.state.value.tokens
        assertEquals("映画を見ました", tokens.joinToString("") { it.text })
        assertTrue(tokens.all { s.state.value.line.substring(it.start, it.end) == it.text })
        s.tap(tokens.indexOfFirst { it.text == "見" }); advanceUntilIdle()
        assertEquals("<見る>", s.state.value.gloss)
        s.addCard(); advanceUntilIdle()
        assertEquals("映画を<span style=\"color: red;\">[見]</span>ました。", added.single().frontHtml())
    }

    @Test
    fun `an edited translation survives a late one and reaches the card`() = run { s ->
        val late = hold("Voy a casa")
        s.setLine("Voy a casa", SPANISH); advanceUntilIdle()
        s.editTranslation(" I'm going home ")
        late.complete("LATE"); advanceUntilIdle()
        assertEquals("I'm going home", s.state.value.translation)
        s.addCard(); advanceUntilIdle()
        assertEquals("I'm going home", added.single().translation)
    }

    @Test
    fun `an edited word is remembered, and clearing it translates again`() = run { s ->
        val late = hold("casa")
        s.setLine("Voy a casa", SPANISH); advanceUntilIdle()
        s.tap(2); advanceUntilIdle()
        s.editGloss("home")
        late.complete("LATE"); advanceUntilIdle()
        s.tap(0); advanceUntilIdle(); s.tap(2); advanceUntilIdle()
        assertEquals("home", s.state.value.gloss)
        s.editGloss(" "); advanceUntilIdle()
        assertEquals("LATE", s.state.value.gloss)
        s.editTranslation(""); advanceUntilIdle()
        assertEquals("<Voy a casa>", s.state.value.translation)
    }

    @Test
    fun `what was added is tracked until the line changes`() = run { s ->
        s.setLine("Voy a casa", SPANISH); advanceUntilIdle()
        s.addCard(); advanceUntilIdle()
        s.selectWords(2, 1); advanceUntilIdle()
        assertEquals(setOf<Selection?>(null), s.state.value.added)
        result = AddResult.Duplicate
        s.addCard(); advanceUntilIdle()
        assertEquals(setOf(null, 1..2), s.state.value.added)
        s.tap(0); advanceUntilIdle()
        result = AddResult.Failed("no")
        s.addCard(); advanceUntilIdle()
        assertEquals(setOf(null, 1..2), s.state.value.added)
        s.setLine("Otra", SPANISH)
        assertTrue(s.state.value.added.isEmpty())
    }

    @Test
    fun `one word says how common it is`() = run { s ->
        s.setLine("Voy a casa", SPANISH); advanceUntilIdle()
        s.tap(2); advanceUntilIdle()
        assertTrue(s.state.value.use!!.rank!! < 1000)
        s.extend(1); advanceUntilIdle()
        assertNull(s.state.value.use)
        s.tap(2); s.clearSelection(); advanceUntilIdle()
        assertNull(s.state.value.use)
    }

    @Test
    fun `words that got a translation are reported, whole sentences aren't`() = run { s ->
        s.setLine("Voy a casa", SPANISH); advanceUntilIdle()
        assertEquals(emptyList(), translated)
        s.tap(2); advanceUntilIdle(); s.selectWords(1, 2); advanceUntilIdle()
        s.tap(2); advanceUntilIdle() // known already
        assertEquals(listOf("casa", "a casa"), translated)
        hold("Voy").completeExceptionally(java.io.IOException("offline"))
        s.tap(0); advanceUntilIdle()
        hold("a"); s.tap(1); advanceUntilIdle(); s.clear(); advanceUntilIdle() // given up
        assertEquals(listOf("casa", "a casa"), translated)
    }
}
