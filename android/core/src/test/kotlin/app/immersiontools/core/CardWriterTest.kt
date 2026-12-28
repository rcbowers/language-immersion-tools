package app.immersiontools.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class CardWriterTest {
    private class Store(
        val decks: Map<Long, String>? = mapOf(1L to "Español"),
        val fieldNames: List<String> = listOf("Front", "Back", "Notes"),
        val duplicate: Boolean = false,
    ) : AnkiStore {
        val notes = mutableListOf<List<String>>()
        var tags = emptySet<String>()
        override fun decks() = decks
        override fun noteTypes() = mapOf(7L to "Basic")
        override fun fields(noteType: Long) = fieldNames
        override fun hasDuplicate(noteType: Long, firstField: String) = duplicate
        override fun add(noteType: Long, deck: Long, fields: List<String>, tags: Set<String>): Boolean {
            this.tags = tags
            return notes.add(fields)
        }
    }

    private val card = MiningCard("casa", "Voy a casa", "home", Span(6, 10))
    private val target = CardTarget(deck = "Español")

    @Test
    fun `fields and tags are filled in`() {
        val store = Store()
        assertEquals(AddResult.Added, writeCard(store, card, target))
        assertEquals(listOf("Voy a <span style=\"color: red;\">[casa]</span>", "home", ""), store.notes.single())
        assertEquals(setOf("sentence-mining", "language-immersion-tools", "source:camera"), store.tags)
        writeCard(store, card.copy(source = "Relato de un náufrago.pdf"), target)
        assertTrue("source:Relato_de_un_náufrago.pdf" in store.tags)
    }

    @Test
    fun `duplicates are not added`() {
        val store = Store(duplicate = true)
        assertEquals(AddResult.Duplicate, writeCard(store, card, target))
        assertTrue(store.notes.isEmpty())
    }

    @Test
    fun `problems with the setup point to settings`() {
        fun fix(store: Store, target: CardTarget) = (writeCard(store, card, target) as AddResult.Failed).fix
        assertEquals(Fix.CHOOSE_DECK, fix(Store(), CardTarget()))
        assertEquals(Fix.CHOOSE_DECK, fix(Store(), target.copy(deck = "gone")))
        assertEquals(Fix.OPEN_SETTINGS, fix(Store(), target.copy(noteType = "gone")))
        assertEquals(Fix.OPEN_SETTINGS, fix(Store(fieldNames = listOf("Front")), target))
        assertEquals(Fix.OPEN_ANKI, fix(Store(decks = null), target))
    }
}
