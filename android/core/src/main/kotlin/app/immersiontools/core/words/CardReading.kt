package app.immersiontools.core.words

import app.immersiontools.core.WordForms

/** AnkiDroid's notes, found with searches as in Anki's browser. */
interface NoteSource {
    fun ids(search: String): Set<Long>
    fun notes(search: String, each: (id: Long, noteType: Long, fields: List<String>) -> Unit)
    fun fieldNames(noteType: Long): List<String>
}

private fun quoted(deck: String) = "\"deck:" + deck.replace("\\", "\\\\").replace("\"", "\\\"").replace("*", "\\*").replace("_", "\\_") + "\""

/** Notes in [deck] and its subdecks, without the subdecks of [others], which belong to other languages. */
fun deckQuery(deck: String, others: Collection<String> = emptyList()): String =
    (listOf(quoted(deck)) + others.filter { it.startsWith("$deck::", ignoreCase = true) }.map { "-" + quoted(it) }).joinToString(" ")

/** The words on the cards that [search] finds. The sentence is in [sentenceField], or else in a note's first field. */
fun readCardWords(source: NoteSource, search: String, sentenceField: String, language: String, forms: WordForms, onProgress: (Int, Int) -> Unit): CardWords {
    val all = source.ids(search)
    if (all.isEmpty()) return CardWords()
    val reviewed = source.ids("$search -is:new")
    val mature = source.ids("$search prop:ivl>=21")
    val places = mutableMapOf<Long, Int>()
    val collector = CardWordCollector(language, forms)
    var done = 0
    source.notes(search) { id, type, fields ->
        onProgress(done++, all.size)
        val place = places.getOrPut(type) { source.fieldNames(type).indexOf(sentenceField).coerceAtLeast(0) }
        collector.add(fields.getOrElse(place) { "" }, if (id in mature) CardLevel.MATURE else if (id in reviewed) CardLevel.REVIEWED else CardLevel.ANY)
    }
    return collector.result()
}
