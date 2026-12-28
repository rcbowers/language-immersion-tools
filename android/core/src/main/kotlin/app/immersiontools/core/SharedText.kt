package app.immersiontools.core

/** Longer texts are cut at the end of a sentence: each one is translated on its own. */
const val LONGEST_SHARED = 2_000

private val LINK = Regex("""https?://\S+""")

/** The text to learn from in what another app shared; empty if it is only a link. Browsers add quotes and the address. */
fun sharedText(text: String): String {
    val plain = text.replace(LINK, "").trim()
    val quoted = plain.length > 1 && plain.first() == '"' && plain.last() == '"' && plain.count { it == '"' } == 2 && LINK.containsMatchIn(text)
    val clean = if (quoted) plain.substring(1, plain.length - 1).trim() else plain
    if (clean.length <= LONGEST_SHARED) return clean
    val end = splitSentences(clean.replace('\n', ' ')).lastOrNull { it.end <= LONGEST_SHARED }?.end ?: LONGEST_SHARED
    return clean.substring(0, end)
}
