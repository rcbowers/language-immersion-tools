package app.immersiontools.core.book

import app.immersiontools.core.Span
import java.text.Normalizer

/** Where a search matched. The match is at [inExcerpt] within [excerpt], the text around it. */
data class Match(val block: Int, val span: Span, val excerpt: String, val inExcerpt: Span)

/** [more] if there were more matches than were asked for. */
data class Matches(val found: List<Match>, val more: Boolean)

private const val BEFORE = 40
private const val AFTER = 80

/** Find [query], ignoring capitals and accents. [check] is called now and then, and may throw to stop. */
fun search(book: Book, query: String, limit: Int = 300, check: () -> Unit = {}): Matches {
    val wanted = fold(Normalizer.normalize(query.trim(), Normalizer.Form.NFC).replace(Regex("""\s+"""), " "))
    val found = mutableListOf<Match>()
    if (wanted.isEmpty()) return Matches(found, false)
    for ((index, block) in book.blocks.withIndex()) {
        if (index % 200 == 0) check()
        val text = (block as? TextBlock)?.text ?: continue
        val folded = fold(text)
        var at = folded.indexOf(wanted)
        while (at >= 0) {
            if (found.size == limit) return Matches(found, true)
            found += match(index, text, Span(at, at + wanted.length))
            at = folded.indexOf(wanted, at + wanted.length)
        }
    }
    return Matches(found, false)
}

private fun match(block: Int, text: String, span: Span): Match {
    // Whole words, unless they are very long, as Japanese sentences are.
    var start = maxOf(0, span.start - BEFORE)
    if (start > 0) text.indexOf(' ', start).takeIf { it in start until span.start }?.let { start = it + 1 }
    var end = minOf(text.length, span.end + AFTER)
    if (end < text.length) text.lastIndexOf(' ', end).takeIf { it >= span.end }?.let { end = it }
    val lead = if (start > 0) "…" else ""
    val excerpt = lead + text.substring(start, end).replace('\n', ' ') + if (end < text.length) "…" else ""
    val shift = lead.length - start
    return Match(block, span, excerpt, Span(span.start + shift, span.end + shift))
}

/** The same length as [text], so that places in one are places in the other. */
private fun fold(text: String) = String(CharArray(text.length) { fold(text[it]) })

private fun fold(char: Char): Char = when {
    char < '\u0080' -> if (char == '\n') ' ' else char.lowercaseChar()
    char < '\u0250' -> LATIN[char.code - 0x80]
    char == '’' || char == '‘' -> '\''
    else -> char.lowercaseChar()
}

private val LATIN = CharArray(0x250 - 0x80) {
    val char = (it + 0x80).toChar()
    if (char == '\u00A0') ' ' else Normalizer.normalize(char.toString(), Normalizer.Form.NFD)[0].lowercaseChar()
}
