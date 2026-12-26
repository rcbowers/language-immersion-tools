package app.immersiontools.core.book

import app.immersiontools.core.Span

/** Sentences of book text. Ports `split_sentences(prose=True)` from the desktop's `core/sentence_splitter.py`. */

private const val CLOSERS = """["'»”’)\]]*"""
private const val CAPITAL = """[\p{L}&&[^a-zà-öø-ÿ]]"""

// A sentence runs to its closing punctuation; Latin punctuation also needs a space after it. Footnote
// numbers can be stuck to the full stop: "intacto.3 Por eso", "intacto.[3] Por eso".
private val SENTENCE = Regex(
    """.+?(?:[。！？]+[」』）"”]*""" +
        """|(?<=[\p{L}_])[.!?…]+$CLOSERS\[?\d{1,3}\]?(?=\s+[^\p{L}\p{N}_\s]*$CAPITAL)""" +
        """|[.!?…]+$CLOSERS(?=\s|$)|$)"""
)
private const val BEFORE = """(?<![\p{L}\p{N}_])"""
private val NOT_AN_END = Regex(
    """(?:$BEFORE(?:sr|sra|sres|srta|dr|dra|ud|uds|mr|mrs|mme|prof|profa|núm|págs?|p\.\s?ej|cf|vs)\.|…|\.\.\.)$""",
    RegexOption.IGNORE_CASE,
)
private val SHORT_NOT_AN_END = Regex(
    """(?:$BEFORE(?:pp?|vol|cap|art|fig|ed|gral|lic|ing|st|ee)\.|^[^\p{L}\p{N}_]*\d{1,3}\.)$""",
    RegexOption.IGNORE_CASE,
)
private val INITIAL = Regex("""(?:^|[\s(«“"])$CAPITAL\.$""") // "J. R. Pérez"
private const val OPENERS = "—–-«“\"'( "

/** Where each sentence of [text] starts and ends. */
fun splitProse(text: String): List<Span> {
    val line = text.replace('\n', ' ')
    val sentences = mutableListOf<Span>()
    var carried = -1
    fun add(start: Int, end: Int) {
        val piece = line.substring(start, end)
        if (piece.isBlank()) return
        val from = start + piece.length - piece.trimStart().length
        val to = start + piece.trimEnd().length
        // A note number belongs to the sentence before: "… mentiras». [41]"
        if (sentences.isNotEmpty() && piece.none { it.isLetter() }) sentences += Span(sentences.removeAt(sentences.lastIndex).start, to)
        else sentences += Span(from, to)
    }
    for (match in SENTENCE.findAll(line)) {
        val start = if (carried >= 0) carried else match.range.first
        val end = match.range.last + 1
        val rest = line.substring(end, minOf(line.length, end + 40)).trimStart()
        if (rest.isNotEmpty() && carriesOn(line.substring(start, end), rest)) {
            carried = start
        } else {
            carried = -1
            add(start, end)
        }
    }
    if (carried >= 0) add(carried, line.length)
    return sentences
}

private fun carriesOn(piece: String, rest: String): Boolean {
    val trailing = NOT_AN_END.find(piece)?.value
    if (trailing != null && (trailing != "…" && trailing != "..." || rest[0].isLowerCase())) return true
    // "—¿Vienes? —preguntó Ana" is one sentence, as is "etc. y otros".
    if (rest.trimStart { it in OPENERS }.firstOrNull()?.isLowerCase() == true) return true
    return SHORT_NOT_AN_END.containsMatchIn(piece) || INITIAL.containsMatchIn(piece)
}
