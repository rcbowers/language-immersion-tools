package app.immersiontools.core.log

import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertTrue

class DraftTest {
    private val day = LocalDate.of(2026, 12, 27)
    private val azkaban = "Harry Potter y el prisionero de Azkaban"
    private fun min(count: Int) = count * 60_000L
    private val full = Tally(min(42), linkedMapOf(
        "b" to MaterialTally(azkaban, min(35), (112..118).toSet(), min(20), (119..121).toSet(), listOf("balsa"), listOf("balsa", "orilla")),
        "photos" to MaterialTally("Photos", min(7), added = listOf("náufrago"), translated = listOf("náufrago", "Balsa", "remo")),
    ))

    private fun draft(tally: Tally, screenOff: ScreenOff = ScreenOff.SEPARATE, template: String = DEFAULT_TEMPLATE) =
        fillTemplate(template, summarize(day, "Spanish", tally, screenOff))

    @Test
    fun `the default draft`() {
        assertEquals(
            """
            ## 2026-12-27 Spanish
            Time: 42 min
            Material: Harry Potter y el prisionero de Azkaban, pages 112-118 (7 pages, 35 min)
            Photos: 7 min
            Listening, screen off: 20 min
            Anki words added (2): balsa, náufrago
            Words translated (4): balsa, orilla, náufrago, remo
            """.trimIndent(),
            draft(full),
        )
    }

    @Test
    fun `lines with nothing in them are left out`() {
        assertEquals("## 2026-12-27 Spanish\nTime: 3 min", draft(Tally(min(3))))
    }

    @Test
    fun `listening can count as reading, or not at all`() {
        val together = draft(full, ScreenOff.TOGETHER)
        assertTrue("Time: 62 min" in together)
        assertTrue("$azkaban, pages 112-121 (10 pages, 55 min)" in together)
        assertTrue("Listening" !in together)
        val without = draft(full, ScreenOff.SKIP)
        assertTrue("Time: 42 min" in without && "(7 pages, 35 min)" in without && "Listening" !in without)
        val onlyHeard = Tally(0, mapOf("b" to MaterialTally(azkaban, heardTime = min(20))))
        assertTrue(summarize(day, "Spanish", onlyHeard, ScreenOff.SKIP).isEmpty)
        assertTrue(!summarize(day, "Spanish", onlyHeard, ScreenOff.SEPARATE).isEmpty)
    }

    @Test
    fun `each book has its line, with its whole title`() {
        val long = "El ingenioso hidalgo don Quijote de la Mancha, compuesto por Miguel de Cervantes Saavedra, ".repeat(6) + "{added} | fin"
        val tally = Tally(min(9), linkedMapOf("a" to MaterialTally(long, min(5), setOf(3)), "b" to MaterialTally(azkaban, min(4), setOf(1, 2, 9))))
        assertEquals(
            "- $long: 3\n- $azkaban: 1-2, 9",
            draft(tally, template = "- {book}: {pages}"),
        )
        assertTrue("Material: $long, page 3 (1 page, 5 min)\nMaterial: $azkaban, pages 1-2, 9 (3 pages, 4 min)" in draft(tally))
    }

    @Test
    fun `less than half a minute is nothing to log`() {
        assertTrue(summarize(day, "Spanish", Tally(20_000, mapOf("b" to MaterialTally(azkaban, 20_000))), ScreenOff.SEPARATE).isEmpty)
    }

    @Test
    fun `dates in a template or a path`() {
        assertEquals("Daily/2026-12-27.md", fillDate("Daily/{date:yyyy-MM-dd}.md", day))
        assertEquals("2026/12/2026-12-27 2026-12-27", fillDate("{date:YYYY/MM/YYYY-MM-DD} {date}", day))
        assertEquals("{date:nope} {other}", fillDate("{date:nope} {other}", day))
        assertEquals("{date:HH:mm}", fillDate("{date:HH:mm}", day))
        assertEquals("{unknown} 42", draft(full, template = "{unknown} {minutes}"))
    }

    @Test
    fun `where a language's log goes is kept`() {
        val table = NoteTable("Interactive | immersion", listOf("Date", "", "A\\|b"))
        val target = LogTarget(
            "Daily/{date}.md", NotePlace.HEADING, "## Log", "{time}\n\"x\"", true,
            TableTarget("a/b.md", table, listOf(Cell(CellValue.DATE), Cell(), Cell(CellValue.TEXT, "pages")), top = true), true, null,
        )
        assertEquals(target, LogTarget.fromJson(target.toJson()))
        assertEquals(LogTarget(), LogTarget.fromJson(""))
        assertEquals(LogTarget(), LogTarget.fromJson(LogTarget().toJson()))
    }
}
