package app.immersiontools.core.log

import java.time.LocalDate
import java.time.format.DateTimeFormatter

/** What to do with listening while the app isn't on the screen. */
enum class ScreenOff(val label: String) {
    SEPARATE("Separately, as free-flow"), TOGETHER("Together with reading"), SKIP("Don't count")
}

/** One book, or the photos, as it goes into a log. */
data class LogItem(
    val title: String,
    val minutes: Int,
    val pages: List<Int> = emptyList(),
    val added: List<String> = emptyList(),
    val translated: List<String> = emptyList(),
) {
    /** The title in full, then what there is to say about it. */
    fun describe(): String {
        val count = pageCount(pages)
        val amount = listOf(count, minutes(minutes)).filter { it.isNotEmpty() }.joinToString()
        val where = when {
            pages.isEmpty() -> title
            pages.size == 1 -> "$title, page ${pageRanges(pages)}"
            else -> "$title, pages ${pageRanges(pages)}"
        }
        return if (amount.isEmpty()) where else "$where ($amount)"
    }
}

/** What there is to log for a [language], by its name, on a day. */
data class Summary(
    val day: LocalDate,
    val language: String,
    /** All the time in the app. */
    val minutes: Int,
    val books: List<LogItem>,
    val photos: LogItem?,
    /** Books that were listened to with the screen off, if that is kept apart. */
    val listening: List<LogItem>,
    val listeningMinutes: Int,
    val added: List<String>,
    val translated: List<String>,
) {
    val isEmpty get() = minutes == 0 && books.isEmpty() && photos == null && listening.isEmpty() && added.isEmpty() && translated.isEmpty()
}

fun summarize(day: LocalDate, language: String, tally: Tally, screenOff: ScreenOff): Summary {
    val materials = tally.materials
    val heard = materials.values.sumOf { it.heardTime }
    val together = screenOff == ScreenOff.TOGETHER
    fun item(id: String): LogItem? = materials[id]?.let {
        LogItem(
            oneLine(it.title), toMinutes(it.time + if (together) it.heardTime else 0),
            (if (together) it.pages + it.heardPages else it.pages).sorted(), it.added.map(::oneLine), it.translated.map(::oneLine),
        )
    }?.takeUnless { it.minutes == 0 && it.pages.isEmpty() && it.added.isEmpty() && it.translated.isEmpty() }
    val apart = screenOff == ScreenOff.SEPARATE
    val listening = if (!apart) emptyList() else materials.values
        .map { LogItem(oneLine(it.title), toMinutes(it.heardTime), it.heardPages.sorted()) }
        .filter { it.minutes > 0 || it.pages.isNotEmpty() }
    return Summary(
        day, language, toMinutes(tally.time + if (together) heard else 0),
        (materials.keys - Material.PHOTOS.id).mapNotNull(::item), item(Material.PHOTOS.id),
        listening, if (apart) toMinutes(heard) else 0,
        materials.values.flatMap { it.added }.map(::oneLine), withoutRepeats(materials.values.flatMap { it.translated }.map(::oneLine)),
    )
}

/** What of [record] still has to go to [part], for one day and language. */
fun remaining(record: List<Unlogged>, day: LocalDate, language: String, part: Part): Tally =
    record.filter { it.day == day && it.language == language && part !in it.done }.fold(Tally()) { sum, item -> sum + item.tally }

private fun oneLine(text: String) = text.trim().replace(Regex("""\s+"""), " ")
private fun toMinutes(time: Long) = ((time + 30_000) / 60_000).toInt()

private fun minutes(count: Int) = if (count == 0) "" else "$count min"
private fun pageCount(pages: List<Int>) = when (pages.size) { 0 -> ""; 1 -> "1 page"; else -> "${pages.size} pages" }
private fun number(count: Int) = if (count == 0) "" else "$count"

/** Such as "3-5, 9". */
fun pageRanges(pages: List<Int>): String {
    val ranges = mutableListOf<IntRange>()
    for (page in pages.sorted()) {
        val previous = ranges.lastOrNull()
        if (previous != null && page <= previous.last + 1) ranges[ranges.lastIndex] = previous.first..page else ranges += page..page
    }
    return ranges.joinToString { if (it.first == it.last) "${it.first}" else "${it.first}-${it.last}" }
}

// ---- dates -----------------------------------------------------------------------

private const val PLAIN_DATE = "yyyy-MM-dd"

/** Null if [pattern] isn't one. Obsidian's YYYY and DD work too. */
private fun formatDate(day: LocalDate, pattern: String): String? = try {
    var quoted = false
    val letters = pattern.map {
        if (it == '\'') quoted = !quoted
        if (quoted) it else when (it) { 'Y' -> 'y'; 'D' -> 'd'; else -> it }
    }.joinToString("")
    DateTimeFormatter.ofPattern(letters).format(day)
} catch (_: IllegalArgumentException) {
    null
} catch (_: java.time.DateTimeException) {
    null // a time of day
}

private val DATE = Regex("""\{date(?::([^{}]*))?\}""")

/** Fill in {date} and {date:pattern}. What isn't a date pattern stays as it is. */
fun fillDate(text: String, day: LocalDate) = DATE.replace(text) { match ->
    formatDate(day, match.groupValues[1].ifEmpty { PLAIN_DATE }) ?: match.value
}

// ---- the text ----------------------------------------------------------------------

/** [HEADING] says nothing about what was done. Lines about a [BOOK] or [LISTENING] are repeated for each one. */
enum class About { HEADING, DAY, BOOK, LISTENING }

/** What can stand in a template between braces, besides {date}. */
enum class Placeholder(val key: String, val meaning: String, val about: About, val value: (Summary, LogItem) -> String) {
    LANGUAGE("language", "The language", About.HEADING, { all, _ -> all.language }),
    TIME("time", "All the time in the app, such as 42 min", About.DAY, { all, _ -> minutes(all.minutes) }),
    MINUTES("minutes", "The same, only the number", About.DAY, { all, _ -> number(all.minutes) }),
    MATERIAL("material", "A book's title, pages and time", About.BOOK, { _, book -> book.describe() }),
    BOOK("book", "Its title", About.BOOK, { _, book -> book.title }),
    PAGES("pages", "Its pages, such as 112-118", About.BOOK, { _, book -> pageRanges(book.pages) }),
    PAGE_COUNT("page count", "How many pages", About.BOOK, { _, book -> number(book.pages.size) }),
    BOOK_MINUTES("book minutes", "Minutes in the book, only the number", About.BOOK, { _, book -> number(book.minutes) }),
    PHOTOS("photos", "Time with photos, such as 7 min", About.DAY, { all, _ -> minutes(all.photos?.minutes ?: 0) }),
    PHOTO_MINUTES("photo minutes", "The same, only the number", About.DAY, { all, _ -> number(all.photos?.minutes ?: 0) }),
    LISTENING("listening", "Listening with the screen off, such as 20 min", About.DAY, { all, _ -> minutes(all.listeningMinutes) }),
    LISTENING_MINUTES("listening minutes", "The same, only the number", About.DAY, { all, _ -> number(all.listeningMinutes) }),
    LISTENING_MATERIAL("listening material", "Title, pages and time of a book heard with the screen off", About.LISTENING, { _, book -> book.describe() }),
    ADDED("added", "Words added to Anki", About.DAY, { all, _ -> all.added.joinToString() }),
    ADDED_COUNT("added count", "How many", About.DAY, { all, _ -> number(all.added.size) }),
    TRANSLATED("translated", "Words translated", About.DAY, { all, _ -> all.translated.joinToString() }),
    TRANSLATED_COUNT("translated count", "How many", About.DAY, { all, _ -> number(all.translated.size) }),
}

const val DEFAULT_TEMPLATE = """## {date:yyyy-MM-dd} {language}
Time: {time}
Material: {material}
Photos: {photos}
Listening, screen off: {listening}
Anki words added ({added count}): {added}
Words translated ({translated count}): {translated}"""

/** The draft of a log. Lines whose placeholders all have nothing to say are left out. */
fun fillTemplate(template: String, summary: Summary): String = template.lines().flatMap { line ->
    val fields = ANY_FIELD.findAll(line).mapNotNull { field(it) }.toSet()
    val items = when {
        fields.any { it.about == About.BOOK } -> summary.books
        fields.any { it.about == About.LISTENING } -> summary.listening
        else -> listOf(NO_ITEM)
    }
    val telling = fields.filter { it.about != About.HEADING }
    items.filter { item -> telling.isEmpty() || telling.any { it.value(summary, item).isNotEmpty() } }
        // In one go, so that braces in a title or a word stay as they are.
        .map { item -> ANY_FIELD.replace(line) { match -> field(match)?.value?.invoke(summary, item) ?: fillDate(match.value, summary.day) } }
}.joinToString("\n")

private val ANY_FIELD = Regex("""\{[^{}]*\}""")
private val NO_ITEM = LogItem("", 0)
private fun field(match: MatchResult) = Placeholder.entries.firstOrNull { "{${it.key}}" == match.value }
