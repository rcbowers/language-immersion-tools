package app.immersiontools.core.log

import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

class NotesTest {
    private fun end(note: String) = addToNote(note, "NEW", NotePlace.END)
    private fun start(note: String) = addToNote(note, "NEW", NotePlace.START)
    private fun under(heading: String, note: String) = addToNote(note, "NEW", NotePlace.HEADING, heading)

    @Test
    fun `at the end`() {
        assertEquals("NEW\n", end(""))
        assertEquals("a\n\nNEW\n", end("a"))
        assertEquals("a\n\nNEW\n", end("a\n"))
        assertEquals("a\n\nNEW\n", end("a\n\n"))
        assertEquals("a\n\n\n\nNEW\n", end("a\n\n\n\n")) // nothing is tidied up
    }

    @Test
    fun `at the start, below any frontmatter`() {
        assertEquals("NEW\n", start(""))
        assertEquals("NEW\n\na\n", start("a\n"))
        assertEquals("---\ntags: [x]\n---\n\nNEW\n\na", start("---\ntags: [x]\n---\na"))
        assertEquals("---\ntags: [x]\n---\n\nNEW\n\n# a\n", start("---\ntags: [x]\n---\n\n# a\n"))
        assertEquals("---\nx: 1\n---\n\nNEW\n", start("---\nx: 1\n---"))
        assertEquals("NEW\n\n---\na\n", start("---\na\n")) // a line, not frontmatter
        assertEquals("NEW\n\na\n---\nb\n---\n", start("a\n---\nb\n---\n"))
        assertEquals("\uFEFF---\nx: 1\n---\n\nNEW\n\na", start("\uFEFF---\nx: 1\n---\na"))
    }

    @Test
    fun `at the end of the section under a heading`() {
        val note = "# Log\n\nold\n\n### Deeper\ntext\n\n\n# Next\nmore\n"
        assertEquals("# Log\n\nold\n\n### Deeper\ntext\n\nNEW\n\n\n# Next\nmore\n", under("Log", note))
        assertEquals("# Log\n\nNEW\n\n# Next", under("Log", "# Log\n# Next"))
        assertEquals("a\n## log ##\n\nNEW\n", under("Log", "a\n## log ##"))
        assertEquals("# Log\n\n## Log\n\nNEW\n", under("## Log", "# Log\n\n## Log\n"))
        assertEquals("# Log\n```\n# Next\n```\n\nNEW\n", under("Log", "# Log\n```\n# Next\n```\n"))
    }

    @Test
    fun `an unclear heading writes nothing`() {
        assertTrue("no heading \"Log\"" in assertFailsWith<LogException> { under("Log", "```\n# Log\n```\n#Log\n") }.message!!)
        assertTrue("2 headings" in assertFailsWith<LogException> { under("Log", "# Log\n## Log\n") }.message!!)
        assertFailsWith<LogException> { under(" # ", "# Log\n") }
    }

    @Test
    fun `line endings stay as they are`() {
        assertEquals("a\r\nb\r\n\r\n1\r\n2\r\n", addToNote("a\r\nb\r\n", "1\n2", NotePlace.END))
        assertEquals("---\r\nx: 1\r\n---\r\n\r\nNEW\r\n\r\na\r\n", start("---\r\nx: 1\r\n---\r\na\r\n"))
        assertEquals("# Log\r\n\r\nNEW\r\n\r\n# Next\r\n", under("Log", "# Log\r\n\r\n# Next\r\n"))
        assertEquals(
            "| a |\r\n| - |\r\n| 1 |\r\n| 2 |\r\n| 3 |\r\n\r\nb",
            addRows("| a |\r\n| - |\r\n| 1 |\r\n\r\nb", NoteTable("", listOf("a")), "| 2 |\n| 3 |", top = false),
        )
    }

    @Test
    fun `new notes, their paths, and files that aren't text`() {
        assertEquals("# Log\n\nNEW\n", newNote("NEW", NotePlace.HEADING, "Log"))
        assertEquals("### Log\n\nNEW\n", newNote("NEW", NotePlace.HEADING, "### Log"))
        assertEquals("NEW\n", newNote("NEW", NotePlace.END, ""))
        assertEquals(listOf("Daily", "a.md"), notePath(" /Daily//a.md "))
        assertEquals(listOf("v1.2.md"), notePath("v1.2"))
        for (path in listOf("", "/", "../a.md")) assertFailsWith<LogException> { notePath(path) }
        assertEquals("\uFEFFñ", decodeNote("\uFEFFñ".toByteArray()))
        assertFailsWith<LogException> { decodeNote(byteArrayOf(-1, -2, 65)) }
    }

    // ---- tables ------------------------------------------------------------------

    /** Built like a real dashboard: a script that mentions tables, then two that differ only in their label. */
    private val dashboard = """
        ---
        created: 2026-11-19
        ---

        ```dataviewjs
        const cells = s => s.split("|").map(c => c.trim());
        // | Date | Content | Type | Amount | Minutes | Notes |
        // | ---- | ------- | ---- | ------ | ------- | ----- |
        | Date | Content | Type | Amount | Minutes | Notes |
        | ---- | ------- | ---- | ------ | ------- | ----- |
        ```

        ---
        ## Progress Log
        One row per activity.
        - `Type`: `pages` / `watching`

        **Interactive immersion**:

        | Date       | Content | Type  | Amount | Minutes | Notes            |
        | ---------- | ------- | ----- | ------ | ------- | ---------------- |
        | 2026-09-07 | HP3     | pages | 8      | 40      |                  |
        | 2026-10-25 | HP3     | pages | 72     | 360     | Finished; a \| b |

        **Free-flow immersion**:

        | Date       | Content    | Type     | Amount | Minutes | Notes |
        | ---------- | ---------- | -------- | ------ | ------- | ----- |
        | 2026-09-08 | Mad Max FR | watching | 45     | 45      |       |

        ---
        ## Related
        - [[Goals#A|Goals]]
    """.trimIndent()
    private val columns = listOf("Date", "Content", "Type", "Amount", "Minutes", "Notes")
    private val title = "Harry Potter y el prisionero de Azkaban"
    private val summary = summarize(
        LocalDate.of(2026, 12, 27), "Spanish",
        Tally(3_000_000, mapOf("b" to MaterialTally(title, 2_100_000, (112..118).toSet(), 1_200_000, setOf(119)))), ScreenOff.SEPARATE,
    )

    @Test
    fun `a row for the dashboard, with everything else unchanged`() {
        val tables = tablesIn(dashboard)
        assertEquals(listOf(NoteTable("Interactive immersion", columns), NoteTable("Free-flow immersion", columns)), tables)
        val target = LogTarget(
            toTable = true, table = TableTarget.of("dashboard.md", tables[0]),
            listeningApart = true, listeningTable = TableTarget.of("dashboard.md", tables[1]),
        )
        val rows = draftOf(Part.TABLE, target, summary, ScreenOff.SEPARATE)
        assertEquals("| 2026-12-27 | $title | pages | 7 | 35 |  |", rows)
        val heard = draftOf(Part.LISTENING_TABLE, target, summary, ScreenOff.SEPARATE)
        assertEquals("| 2026-12-27 | $title | pages | 1 | 20 |  |", heard)

        for (br in listOf("\n", "\r\n")) {
            val note = dashboard.replace("\n", br)
            fun check(table: NoteTable, row: String, top: Boolean, previous: String) {
                val changed = addRows(note, table, row, top)
                val at = changed.indexOf(row)
                assertEquals(note, changed.removeRange(at, at + row.length + br.length))
                assertTrue(changed.substring(0, at).endsWith(previous + br))
            }
            check(tables[0], rows, false, "| Finished; a \\| b |")
            check(tables[0], rows, true, "| ------- | ---------------- |")
            check(tables[1], heard, false, "| Mad Max FR | watching | 45     | 45      |       |")
        }
    }

    @Test
    fun `listening without a table of its own goes with the rest`() {
        val target = LogTarget(toTable = true, table = TableTarget.of("d.md", tablesIn(dashboard)[0]))
        assertEquals(2, draftOf(Part.TABLE, target, summary, ScreenOff.SEPARATE).lines().size)
        assertEquals(setOf(Part.NOTE, Part.TABLE), target.parts(ScreenOff.SEPARATE))
        assertEquals(setOf(Part.NOTE), LogTarget().parts(ScreenOff.SEPARATE))
    }

    @Test
    fun `a table that is gone, changed or not the only one is left alone`() {
        val table = tablesIn(dashboard)[0]
        fun problem(note: String) = assertFailsWith<LogException> { addRows(note, table, "| x |", false) }.message!!
        assertTrue("is gone" in problem(dashboard.replace("Interactive", "Active")))
        assertTrue("is gone" in problem(dashboard.replace("| Minutes |", "| Min     |")))
        assertTrue("2 tables" in problem(dashboard.replace("Free-flow", "Interactive")))
    }

    @Test
    fun `rows and cells`() {
        val long = "A | b\nc " + "muy largo ".repeat(50) + "fin"
        val item = LogItem(long, 5, listOf(1, 3), listOf("uno|dos"))
        val cells = listOf(CellValue.DATE, CellValue.TITLE, CellValue.PAGES, CellValue.ADDED, CellValue.BLANK).map { Cell(it) } + Cell(CellValue.TEXT, "{date:d/M} x")
        assertEquals("| 2026-12-27 | A \\| b c ${"muy largo ".repeat(50)}fin | 1, 3 | uno\\|dos |  | 27/12 x |", tableRows(listOf(item), summary, cells))
        val guesses = listOf("Date", "Content", "Type", "Amount", "Minutes", "Notes", "Words added", "# words").map { guessCell(it).value }
        assertEquals(
            listOf(CellValue.DATE, CellValue.TITLE, CellValue.UNIT, CellValue.PAGE_COUNT, CellValue.MINUTES, CellValue.BLANK, CellValue.ADDED, CellValue.ADDED_COUNT),
            guesses,
        )
    }

    @Test
    fun `tables of other shapes`() {
        val note = "# One\na | b\n:-- | --:\n1 | 2\ntext\n\n> [!note]\n> Mine:\n>\n> | c |\n> |---|"
        assertEquals(listOf(NoteTable("One", listOf("a", "b")), NoteTable("Mine", listOf("c"))), tablesIn(note))
        assertEquals("$note\n> | 1 |\n> | 2 |", addRows(note, NoteTable("Mine", listOf("c")), "| 1 |\n| 2 |\n", false))
        assertTrue("1 | 2\n| 3 | 4 |\ntext" in addRows(note, NoteTable("One", listOf("a", "b")), "| 3 | 4 |", false))
        assertTrue(tablesIn("a | b\nc | d\n\n    | a |\n    | - |\n").isEmpty())
        assertTrue(tablesIn("- ```\n  | a |\n  | - |\n  ```\n").isEmpty())
    }
}
