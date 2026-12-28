package app.immersiontools.core.words

import org.jsoup.parser.Parser

/** The sentence and the mined word in an Anki field. Ports the desktop's `core/card_text.py`. */

private val IGNORE = setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)
private val RED = Regex("""<span[^>]*color:\s*red[^>]*>(.*?)</span>""", IGNORE)
private val BRACKETS = Regex("""\[([^\[\]]+)\]""")
private val SOUND = Regex("""\[(?:sound|anki):[^\]]+\]""", IGNORE)
private val CLOZE = Regex("""\{\{c\d+::(.*?)(?:::[^}]*)?\}\}""", IGNORE)
private val BREAK = Regex("""<\s*(?:br|/?div|/?p|/?li|/?tr|/?h\d)\b[^>]*>""", IGNORE)
private val RUBY = Regex("""<r[tp]\b[^>]*>.*?</r[tp]>""", IGNORE)
private val HIDDEN = Regex("""<(style|script)\b.*?</\1>""", IGNORE)
private val TAG = Regex("<[^>]+>")
private val SPACES = Regex("""\s+""")

private fun withoutTags(field: String): String {
    val plain = TAG.replace(BREAK.replace(HIDDEN.replace(RUBY.replace(field, ""), " "), "\n"), "")
    return Parser.unescapeEntities(plain, false).replace("\u200B", "").replace('\u00A0', ' ')
}

/** The word the app marked: red, or in square brackets, or the answer of a cloze. Empty without a mark. */
fun minedWord(field: String): String {
    val text = SOUND.replace(field, " ")
    RED.find(text)?.let { red ->
        val inner = withoutTags(red.groupValues[1]).trim()
        return (BRACKETS.find(inner)?.groupValues?.get(1) ?: inner).trim()
    }
    BRACKETS.find(withoutTags(text))?.let { return it.groupValues[1].trim() }
    return CLOZE.find(text)?.let { withoutTags(it.groupValues[1]).trim() }.orEmpty()
}

/** The field as it reads on the card, without marks. */
fun plainText(field: String): String = withoutTags(CLOZE.replace(SOUND.replace(field, " ")) { it.groupValues[1] }).lines()
    .map { line -> SPACES.replace(BRACKETS.replace(line) { it.groupValues[1] }, " ").trim() }
    .filter { it.isNotEmpty() }.joinToString("\n")
