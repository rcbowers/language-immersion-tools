package app.immersiontools.core.log

import java.io.IOException
import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException

/** What the user can do about a log that was not saved. */
enum class LogFix { NONE, CHOOSE_FOLDER, OPEN_SETTINGS }

/** A problem to show as it is. */
class LogException(message: String, val fix: LogFix = LogFix.NONE) : IOException(message)

enum class NotePlace(val label: String) { END("At the end"), START("At the start"), HEADING("Under a heading") }

/** The text of a note. Refuses what would be damaged by writing it back. */
fun decodeNote(data: ByteArray): String = try {
    Charsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(data)).toString()
} catch (_: CharacterCodingException) {
    throw LogException("This isn't a text note, so nothing was written to it.")
}

/** The parts of the path of a note within the vault. */
fun notePath(path: String): List<String> {
    val parts = path.trim().split('/').map { it.trim() }.filter { it.isNotEmpty() }
    if (parts.isEmpty() || parts.any { it == "." || it == ".." }) throw LogException("Choose a note for the log first.", LogFix.OPEN_SETTINGS)
    return if (parts.last().endsWith(".md", ignoreCase = true)) parts else parts.dropLast(1) + "${parts.last()}.md"
}

/**
 * A line of a note, with where it starts and ends; [next] is after its line break. [plain] is false for the
 * frontmatter and for code.
 */
internal class NoteLine(val text: String, val start: Int, val end: Int, val next: Int, val plain: Boolean)

private val FENCE = Regex("""^[ >]*(?:[-*+] +|\d+[.)] +)*(`{3,}|~{3,})(.*)$""")
private const val BYTE_ORDER_MARK = '\uFEFF'

internal fun linesOf(note: String): List<NoteLine> {
    val lines = mutableListOf<NoteLine>()
    val textStart = frontmatterEnd(note)
    /** What opened the code block this is in. */
    var fence = ""
    var start = 0
    while (start < note.length) {
        val newline = note.indexOf('\n', start)
        val next = if (newline < 0) note.length else newline + 1
        var end = if (newline < 0) note.length else newline
        if (end > start && note[end - 1] == '\r') end--
        val text = note.substring(start, end)
        var plain = start >= textStart
        if (plain) {
            val mark = FENCE.find(text)
            val ticks = mark?.groupValues?.get(1).orEmpty()
            val rest = mark?.groupValues?.get(2).orEmpty()
            if (fence.isNotEmpty()) {
                plain = false
                if (ticks.startsWith(fence) && rest.isBlank()) fence = ""
            } else if (ticks.startsWith("~") || (ticks.isNotEmpty() && '`' !in rest)) {
                plain = false
                fence = ticks
            }
        }
        lines += NoteLine(text, start, end, next, plain)
        start = next
    }
    return lines
}

/** Where the text after the frontmatter starts; 0, or after a byte order mark, if there is none. */
private fun frontmatterEnd(note: String): Int {
    val start = if (note.startsWith(BYTE_ORDER_MARK)) 1 else 0
    var at = start
    var first = true
    while (at < note.length) {
        val newline = note.indexOf('\n', at)
        val next = if (newline < 0) note.length else newline + 1
        val line = note.substring(at, next).trimEnd()
        if (first && line != "---") return start
        if (!first && (line == "---" || line == "...")) return next
        first = false
        at = next
    }
    return start
}

/** The line break [note] uses. */
internal fun lineBreakOf(note: String): String {
    val newline = note.indexOf('\n')
    return if (newline > 0 && note[newline - 1] == '\r') "\r\n" else "\n"
}

internal class Heading(val level: Int, val title: String)

private val HEADING = Regex("""^ {0,3}(#{1,6})(?:[ \t]+(.*?))?(?:[ \t]+#+)?[ \t]*$""")

internal fun headingOf(line: NoteLine): Heading? =
    HEADING.find(line.text)?.takeIf { line.plain }?.let { Heading(it.groupValues[1].length, it.groupValues[2].trim()) }

/** [note] with [text] added as a block of its own. Nothing else changes. */
fun addToNote(note: String, text: String, place: NotePlace, heading: String = ""): String {
    val at = when (place) {
        NotePlace.END -> note.length
        NotePlace.START -> frontmatterEnd(note)
        NotePlace.HEADING -> sectionEnd(note, heading)
    }
    val br = lineBreakOf(note)
    val before = note.substring(0, at)
    val after = note.substring(at)
    val lead = when {
        before.isBlank() || before == "$BYTE_ORDER_MARK" -> ""
        !before.endsWith("\n") -> br + br
        before.trimEnd('\n', '\r').let { before.substring(it.length).count { c -> c == '\n' } } >= 2 -> ""
        else -> br
    }
    val trail = if (after.isEmpty() || after.lineSequence().first().isBlank()) "" else br
    return before + lead + withLineBreaks(text, br) + br + trail + after
}

/** A new note with [text], and the [heading] it belongs under. */
fun newNote(text: String, place: NotePlace, heading: String): String {
    if (place != NotePlace.HEADING) return text + "\n"
    val (level, title) = wanted(heading)
    return "${"#".repeat(level ?: 1)} $title\n\n$text\n"
}

internal fun withLineBreaks(text: String, br: String) = text.replace("\r\n", "\n").replace("\n", br)

/** The level, if it was given, and the title of a heading as it is written in the settings. */
private fun wanted(heading: String): Pair<Int?, String> {
    val marks = heading.trim().takeWhile { it == '#' }.length
    val title = heading.trim().drop(marks).trim()
    if (title.isEmpty()) throw LogException("Choose a heading for the log first.", LogFix.OPEN_SETTINGS)
    return marks.takeIf { it in 1..6 } to title
}

/** After the last text under [heading], before the blank lines that follow it. */
private fun sectionEnd(note: String, heading: String): Int {
    val (level, title) = wanted(heading)
    val lines = linesOf(note)
    val found = lines.indices.filter { i ->
        headingOf(lines[i])?.let { it.title.equals(title, ignoreCase = true) && (level == null || level == it.level) } == true
    }
    if (found.isEmpty()) throw LogException("There is no heading \"$title\", so nothing was written.", LogFix.OPEN_SETTINGS)
    if (found.size > 1) throw LogException("There are ${found.size} headings \"$title\", so nothing was written.", LogFix.OPEN_SETTINGS)
    val first = found.single()
    val own = headingOf(lines[first])!!.level
    val until = (first + 1..lines.lastIndex).firstOrNull { i -> headingOf(lines[i])?.let { it.level <= own } == true } ?: lines.size
    return lines.subList(first, until).last { it.text.isNotBlank() }.next
}
