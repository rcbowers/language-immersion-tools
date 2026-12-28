package app.immersiontools.core

import kotlinx.coroutines.runBlocking
import java.io.File
import kotlin.io.path.createTempDirectory
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class CardQueueTest {
    private val file = File(createTempDirectory().toFile().apply { deleteOnExit() }, "cards/waiting.json")
    private val away = AddResult.Failed("Needs permission.", Fix.GRANT_PERMISSION, unavailable = true)
    private var answer: (MiningCard, CardTarget) -> AddResult = { _, _ -> away }
    private var target = CardTarget("Español")
    private val written = mutableListOf<Pair<MiningCard, CardTarget>>()

    private fun queue() = CardQueue(file, { target }) { card, target -> answer(card, target).also { if (it == AddResult.Added) written += card to target } }
    private fun card(word: String) = MiningCard(word, "Voy a \"$word\"\nya", "x", Span(7, 7 + word.length), "Un libro.epub")

    @Test
    fun `cards wait while AnkiDroid is away, also after a restart, and are sent in order`() = runBlocking<Unit> {
        val first = queue()
        assertEquals(AddResult.Kept("Needs permission.", Fix.GRANT_PERMISSION), first.add(card("casa"), "es"))
        first.add(card("mar"), "es"); first.add(card("casa"), "es") // pressed twice
        assertEquals(0, first.send())
        val later = queue()
        later.load()
        assertEquals(listOf(card("casa"), card("mar")), later.waiting.value.map { it.card })
        answer = { _, _ -> AddResult.Added }
        assertEquals(2, later.send()); assertEquals(0, later.send())
        assertEquals(listOf(card("casa") to target, card("mar") to target), written)
        assertTrue(queue().run { load(); waiting.value.isEmpty() })
    }

    @Test
    fun `a card that got there before the app was closed is not added twice`() = runBlocking<Unit> {
        val queue = queue()
        queue.add(card("casa"), "es")
        answer = { _, _ -> AddResult.Duplicate }
        assertEquals(1, queue.send())
        assertTrue(queue.waiting.value.isEmpty() && written.isEmpty())
    }

    @Test
    fun `a refused card stays with its reason and doesn't hold up the others`() = runBlocking<Unit> {
        val queue = queue()
        queue.add(card("casa"), "es"); queue.add(card("mar"), "es")
        answer = { card, _ -> if (card.word == "casa") AddResult.Failed("AnkiDroid refused the card.") else AddResult.Added }
        assertEquals(1, queue.send())
        assertEquals(listOf("casa" to "AnkiDroid refused the card."), queue.waiting.value.map { it.card.word to it.problem })
        queue.remove(queue.waiting.value.single().id)
        assertTrue(queue.waiting.value.isEmpty())
    }

    @Test
    fun `cards go to the deck of that time, or the current one if that is gone`() = runBlocking<Unit> {
        val queue = queue()
        target = CardTarget(); queue.add(card("casa"), "es")
        target = CardTarget("Libros"); queue.add(card("mar"), "es")
        target = CardTarget("Español")
        answer = { _, to -> if (to.deck.isEmpty()) AddResult.Failed("Choose a deck.", Fix.CHOOSE_DECK) else AddResult.Added }
        assertEquals(2, queue.send())
        assertEquals(listOf("Español", "Libros"), written.map { it.second.deck })
    }

    @Test
    fun `other problems are told at once`() = runBlocking<Unit> {
        answer = { _, _ -> AddResult.Failed("No such field.", Fix.OPEN_SETTINGS) }
        val queue = queue()
        assertEquals(AddResult.Failed("No such field.", Fix.OPEN_SETTINGS), queue.add(card("casa"), "es"))
        assertTrue(queue.waiting.value.isEmpty())
    }

    @Test
    fun `a damaged file is put aside`() = runBlocking<Unit> {
        file.parentFile!!.mkdirs(); file.writeText("[{\"id\":")
        val queue = queue()
        queue.add(card("casa"), "es")
        assertEquals("[{\"id\":", File(file.path + ".damaged").readText())
        assertEquals(1, queue().run { load(); waiting.value.size })
    }

    @Test
    fun `shared text is freed of what browsers add`() {
        assertEquals("La noche estaba en calma.", sharedText("\"La noche estaba en calma.\"\n https://example.com/a#:~:text=La"))
        assertEquals("\"Hola\", dijo.", sharedText("\"Hola\", dijo."))
        assertEquals("", sharedText("https://example.com/a"))
        val long = "Una frase corta. ".repeat(400)
        assertTrue(sharedText(long).run { length in LONGEST_SHARED - 20..LONGEST_SHARED && endsWith("corta.") })
    }
}
