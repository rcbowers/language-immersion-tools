package app.immersiontools.core

/** Card building. Ports `core/screen_miner_service.py` and `highlight_word_in_sentence` from the desktop app. */

data class Span(val start: Int, val end: Int) {
    operator fun contains(index: Int) = index in start until end
    fun overlaps(other: Span) = start < other.end && other.start < end
}

/** First and last token index, inclusive. */
typealias Selection = IntRange

/** [source] is where the text is from: the camera, or the file name of a book. */
data class MiningCard(
    val word: String,
    val sentence: String,
    val translation: String,
    val wordSpan: Span? = null,
    val source: String = "camera",
) {
    /** The card's front. */
    fun frontHtml() = highlightWord(sentence, word, wordSpan)
}

fun joinLines(text: String, language: String): String =
    text.lines().map { it.trim() }.filter { it.isNotEmpty() }.joinToString(if (isUnspaced(language)) "" else " ")

// A sentence runs to its closing punctuation; Latin punctuation also needs a space after it.
private val SENTENCE = Regex(""".+?(?:[。！？]+[」』）"”]*|[.!?…]+["'»”’)\]]*(?=\s|$)|$)""")
private val ABBREVIATION =
    Regex("""(?:^|[^\p{L}\p{M}\p{N}_])(?:sr|sra|srta|dr|dra|ud|uds|mr|mrs|mme)\.$""", RegexOption.IGNORE_CASE)

/** Where each sentence of [text] starts and ends. */
fun splitSentences(text: String): List<Span> {
    val sentences = mutableListOf<Span>()
    var carried = -1
    for (match in SENTENCE.findAll(text)) {
        val start = if (carried >= 0) carried else match.range.first
        val end = match.range.last + 1
        val piece = text.substring(start, end)
        val rest = text.substring(end).trimStart()
        val ellipsis = piece.endsWith("…") || piece.endsWith("...")
        // "Sr. García" and "es que… no sé" carry on; "Espera… No." does not.
        if (rest.isNotEmpty() && (ABBREVIATION.containsMatchIn(piece) || (ellipsis && rest[0].isLowerCase()))) {
            carried = start
            continue
        }
        carried = -1
        if (piece.isNotBlank()) {
            val lead = piece.length - piece.trimStart().length
            sentences += Span(start + lead, start + piece.trimEnd().length)
        }
    }
    return sentences
}

fun selectedText(line: String, tokens: List<Token>, selection: Selection): String =
    line.substring(tokens[selection.first].start, tokens[selection.last].end)

/** What to translate for a selection: a single conjugated Japanese word uses its dictionary form. */
fun glossQuery(line: String, tokens: List<Token>, selection: Selection, language: String): String {
    val only = tokens[selection.first]
    if (selection.first == selection.last && only.lemma.isNotEmpty() && language == JAPANESE) return only.lemma
    return joinLines(selectedText(line, tokens, selection), language)
}

/** With a selection the back is the word's translation, otherwise the whole line's. */
fun buildCard(
    line: String,
    tokens: List<Token>,
    selection: Selection?,
    language: String,
    lineTranslation: String,
    gloss: String,
): MiningCard {
    val sentence = joinLines(line, language)
    if (selection == null) return MiningCard("", sentence, lineTranslation.trim())
    val word = joinLines(selectedText(line, tokens, selection), language)
    val before = joinLines(line.substring(0, tokens[selection.first].start), language)
    val offset = sentence.indexOf(word, before.length)
    return MiningCard(word, sentence, gloss.trim(), if (offset >= 0) Span(offset, offset + word.length) else null)
}

private fun escapeHtml(text: String) = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

private fun marked(html: String) = """<span style="color: red;">[$html]</span>"""

fun highlightWord(sentence: String, word: String, span: Span? = null): String {
    if (word.isEmpty()) return escapeHtml(sentence)
    if (span != null && span.start in 0 until span.end && span.end <= sentence.length &&
        sentence.substring(span.start, span.end).equals(word, ignoreCase = true)
    ) {
        return escapeHtml(sentence.substring(0, span.start)) +
            marked(escapeHtml(sentence.substring(span.start, span.end))) +
            escapeHtml(sentence.substring(span.end))
    }
    return Regex(Regex.escape(escapeHtml(word)), RegexOption.IGNORE_CASE)
        .replace(escapeHtml(sentence)) { marked(it.value) }
}
