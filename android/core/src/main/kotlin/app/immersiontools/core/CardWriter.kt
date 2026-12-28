package app.immersiontools.core

/** What the user can do about a card that was not added. */
enum class Fix { NONE, GRANT_PERMISSION, CHOOSE_DECK, OPEN_SETTINGS, INSTALL_ANKI, OPEN_ANKI }

sealed interface AddResult {
    data object Added : AddResult
    data object Duplicate : AddResult
    /** Not in Anki yet, but in the [CardQueue]. */
    data class Kept(val why: String, val fix: Fix) : AddResult
    /** [unavailable]: AnkiDroid could not be asked, so the same card may work later. */
    data class Failed(val message: String, val fix: Fix = Fix.NONE, val unavailable: Boolean = false) : AddResult
}

/** Where cards go. A blank deck means none has been chosen for the language yet. */
data class CardTarget(
    val deck: String = "",
    val noteType: String = "Basic",
    val sentenceField: String = "Front",
    val translationField: String = "Back",
)

/** The parts of AnkiDroid that are needed; null means AnkiDroid gave no answer. */
interface AnkiStore {
    fun decks(): Map<Long, String>?
    fun noteTypes(): Map<Long, String>?
    fun fields(noteType: Long): List<String>?
    fun hasDuplicate(noteType: Long, firstField: String): Boolean
    fun add(noteType: Long, deck: Long, fields: List<String>, tags: Set<String>): Boolean
}

/** The desktop's tags; Anki doesn't allow spaces in them. */
fun cardTags(source: String) =
    setOfNotNull("sentence-mining", "language-immersion-tools", source.trim().replace(Regex("""\s+"""), "_").ifEmpty { null }?.let { "source:$it" })

fun writeCard(store: AnkiStore, card: MiningCard, target: CardTarget): AddResult {
    fun settings(message: String) = AddResult.Failed(message, Fix.OPEN_SETTINGS)
    fun chooseDeck(message: String) = AddResult.Failed(message, Fix.CHOOSE_DECK)
    val silent = AddResult.Failed("AnkiDroid isn't responding. Open it once.", Fix.OPEN_ANKI, unavailable = true)

    if (target.deck.isBlank()) return chooseDeck("Choose an Anki deck first.")
    val decks = store.decks() ?: return silent
    val deck = decks.entries.firstOrNull { it.value == target.deck }?.key
        ?: return chooseDeck("The deck \"${target.deck}\" isn't in AnkiDroid.")
    val types = store.noteTypes() ?: return silent
    val type = types.entries.firstOrNull { it.value == target.noteType }?.key
        ?: return settings("The note type \"${target.noteType}\" isn't in AnkiDroid.")
    val names = store.fields(type) ?: return silent
    val missing = listOf(target.sentenceField, target.translationField).filter { it !in names }
    if (missing.isNotEmpty()) return settings("\"${target.noteType}\" has no field ${missing.joinToString()}.")

    val fields = names.map {
        when (it) {
            target.sentenceField -> card.frontHtml()
            target.translationField -> card.translation
            else -> ""
        }
    }
    // AnkiDroid adds duplicates without complaint; Anki compares the first field.
    if (fields[0].isNotEmpty() && store.hasDuplicate(type, fields[0])) return AddResult.Duplicate
    return if (store.add(type, deck, fields, cardTags(card.source))) AddResult.Added else AddResult.Failed("AnkiDroid refused the card.")
}
