package app.immersiontools.core.log

/** What to put in a column of a table. */
enum class CellValue(val label: String, val value: (Summary, LogItem) -> String) {
    BLANK("Leave blank", { _, _ -> "" }),
    TEXT("Fixed text", { _, _ -> "" }),
    DATE("Date", { all, _ -> all.day.toString() }),
    LANGUAGE("Language", { all, _ -> all.language }),
    TITLE("Title", { _, item -> item.title }),
    UNIT("“pages”, if there are any", { _, item -> if (item.pages.isEmpty()) "" else "pages" }),
    PAGE_COUNT("Number of pages", { _, item -> if (item.pages.isEmpty()) "" else "${item.pages.size}" }),
    PAGES("Which pages", { _, item -> pageRanges(item.pages) }),
    MINUTES("Minutes", { _, item -> if (item.minutes == 0) "" else "${item.minutes}" }),
    ADDED("Words added to Anki", { _, item -> item.added.joinToString() }),
    ADDED_COUNT("Number of words added", { _, item -> if (item.added.isEmpty()) "" else "${item.added.size}" }),
    TRANSLATED("Words translated", { _, item -> item.translated.joinToString() }),
    TRANSLATED_COUNT("Number of words translated", { _, item -> if (item.translated.isEmpty()) "" else "${item.translated.size}" }),
}

/** [text] is for [CellValue.TEXT], and may contain the date. */
data class Cell(val value: CellValue = CellValue.BLANK, val text: String = "")

/** A table in a note, told apart by the heading or [label] above it and its [columns]. */
data class NoteTable(val label: String, val columns: List<String>)

private class Found(val table: NoteTable, val prefix: String, val separator: NoteLine, val last: NoteLine)

private val SEPARATOR = Regex("""^:?-+:?$""")
private val QUOTE = Regex("""^ {0,3}(?:> ?)*""")
private val INDENTED = Regex("""^(?: {0,3}(?:> ?)++)?(?: {4}|\t)""") // code
private val LABEL = Regex("""^(?:\*\*.+\*\*:?|__.+__:?|.*:(?:\*\*|__)?)$""")

/** The cells of a row; null if it has no bars. */
private fun cellsOf(row: String): List<String>? {
    val text = row.trim()
    val bars = text.indices.filter { text[it] == '|' && (it == 0 || text[it - 1] != '\\') }
    if (bars.isEmpty()) return null
    val cells = (listOf(-1) + bars + text.length).zipWithNext { from, to -> text.substring(from + 1, to).trim() }
    return cells.subList(if (bars.first() == 0) 1 else 0, if (bars.last() == text.lastIndex) cells.size - 1 else cells.size)
}

private fun find(note: String): List<Found> {
    val lines = linesOf(note)
    fun prefix(line: NoteLine) = QUOTE.find(line.text)!!.value
    fun cells(line: NoteLine): List<String>? {
        val content = line.text.substring(prefix(line).length)
        return if (!line.plain || INDENTED.containsMatchIn(line.text) || headingOf(line) != null) null else cellsOf(content)
    }
    val found = mutableListOf<Found>()
    var i = 0
    while (i + 1 < lines.size) {
        val columns = cells(lines[i])
        val marks = cells(lines[i + 1])
        if (columns.isNullOrEmpty() || marks == null || marks.size != columns.size || !marks.all(SEPARATOR::matches)) {
            i++
            continue
        }
        var last = i + 1
        while (last + 1 < lines.size && cells(lines[last + 1]) != null) last++
        found += Found(NoteTable(labelAbove(lines, i), columns), prefix(lines[i]), lines[i + 1], lines[last])
        i = last + 1
    }
    return found
}

/** The label right above a table, or else the heading it is under. */
private fun labelAbove(lines: List<NoteLine>, table: Int): String {
    fun content(line: NoteLine) = line.text.replace(QUOTE, "").trim()
    val above = lines.subList(0, table).lastOrNull { content(it).isNotEmpty() }?.takeIf { it.plain && headingOf(it) == null }
    val text = above?.let(::content).orEmpty()
    if (LABEL.matches(text) && cellsOf(text) == null) return text.replace(Regex("""\*\*|__"""), "").trim().trimEnd(':').trim()
    return lines.subList(0, table).asReversed().firstNotNullOfOrNull(::headingOf)?.title.orEmpty()
}

/** The tables of [note], in order. Those that look the same are all there. */
fun tablesIn(note: String): List<NoteTable> = find(note).map { it.table }

/** [note] with [rows] in [table], below its other rows or, with [top], above them. Nothing else changes. */
fun addRows(note: String, table: NoteTable, rows: String, top: Boolean): String {
    val matching = find(note).filter { it.table == table }
    val name = if (table.label.isEmpty()) "the chosen table" else "the table \"${table.label}\""
    if (matching.isEmpty()) throw LogException("${name.replaceFirstChar(Char::uppercase)} is gone, or its columns have changed. Nothing was written.", LogFix.OPEN_SETTINGS)
    if (matching.size > 1) throw LogException("There are ${matching.size} tables that look like $name, so nothing was written.", LogFix.OPEN_SETTINGS)
    val found = matching.single()
    val after = if (top) found.separator else found.last
    val br = lineBreakOf(note)
    // Blank lines would end the table.
    val text = rows.trim('\n', '\r').lines().joinToString(br) { found.prefix + it }
    val added = if (after.next == after.end) br + text else text + br
    return note.substring(0, after.next) + added + note.substring(after.next)
}

/** A first idea of what goes in the column [name]. */
fun guessCell(name: String): Cell {
    val words = name.lowercase().split(Regex("""[^\p{L}]+""")).filter { it.isNotEmpty() }
    fun has(vararg any: String) = words.any { it in any }
    val number = '#' in name || has("count", "number", "how", "many")
    return Cell(
        when {
            has("date", "day", "when", "fecha", "日付") -> CellValue.DATE
            has("translated", "translations", "looked") -> if (number) CellValue.TRANSLATED_COUNT else CellValue.TRANSLATED
            has("word", "words", "vocabulary", "vocab", "anki", "cards", "added") -> if (number || has("cards")) CellValue.ADDED_COUNT else CellValue.ADDED
            has("language", "idioma") -> CellValue.LANGUAGE
            has("content", "title", "material", "book", "source", "what", "name", "activity", "libro", "título") -> CellValue.TITLE
            has("type", "unit", "units", "kind", "tipo") -> CellValue.UNIT
            has("minutes", "mins", "min", "time", "duration", "minutos", "tiempo") -> CellValue.MINUTES
            has("amount", "pages", "quantity", "count", "páginas", "cantidad") -> CellValue.PAGE_COUNT
            else -> CellValue.BLANK
        }
    )
}

/** A row for each of [items]. */
fun tableRows(items: List<LogItem>, summary: Summary, cells: List<Cell>): String = items.joinToString("\n") { item ->
    cells.joinToString(" | ", "| ", " |") { cell ->
        val text = if (cell.value == CellValue.TEXT) fillDate(cell.text, summary.day) else cell.value.value(summary, item)
        text.replace("|", "\\|").replace(Regex("""\s+"""), " ").trim()
    }
}
