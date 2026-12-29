package app.immersiontools.core.log

import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.LocalDate
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

/** Same fixture as the desktop's `tests/core/test_log_parity.py`: both write the same notes. */
class LogParityTest {
    private val fixture = JSONObject(File(System.getProperty("log.fixture")).readText())
    private fun cases(name: String) = fixture.getJSONArray(name).objects().also { check(it.isNotEmpty()) }
    private fun JSONArray.ints() = List(length()) { getInt(it) }
    private fun JSONObject.place() = NotePlace.valueOf(getString("place"))

    private fun check(case: JSONObject, work: () -> String) {
        if (!case.has("error")) return assertEquals(case.getString("result"), work())
        val problem = assertFailsWith<LogException> { work() }.message!!
        assertTrue(case.getString("error") in problem, problem)
    }

    @Test
    fun `text goes to the same place in a note`() {
        for (case in cases("add_to_note")) check(case) { addToNote(case.getString("note"), case.getString("text"), case.place(), case.getString("heading")) }
        for (case in cases("new_note")) check(case) { newNote(case.getString("text"), case.place(), case.getString("heading")) }
        for (case in cases("paths")) {
            if (case.has("error")) assertFailsWith<LogException> { notePath(case.getString("path")) }
            else assertEquals(case.getJSONArray("result").texts(), notePath(case.getString("path")))
        }
    }

    @Test
    fun `the same tables are found and get the same rows`() {
        fun table(of: JSONObject) = NoteTable(of.getString("label"), of.getJSONArray("columns").texts())
        for (case in cases("tables")) assertEquals(case.getJSONArray("tables").objects().map(::table), tablesIn(case.getString("note")))
        for (case in cases("add_rows")) check(case) { addRows(case.getString("note"), table(case), case.getString("rows"), case.getBoolean("top")) }
    }

    @Test
    fun `dates, templates and rows are filled in alike`() {
        val dates = fixture.getJSONObject("dates")
        for (pair in dates.getJSONArray("texts").map { it as JSONArray }) assertEquals(pair.getString(1), fillDate(pair.getString(0), LocalDate.parse(dates.getString("day"))))
        for (pair in fixture.getJSONArray("page_ranges").map { it as JSONArray }) assertEquals(pair.getString(1), pageRanges(pair.getJSONArray(0).ints()))
        for (case in cases("drafts")) {
            val materials = case.getJSONArray("materials").objects().associate {
                it.getString("title") to MaterialTally(
                    it.getString("title"), it.getLong("seconds") * 1000, it.getJSONArray("pages").ints().toSet(),
                    added = it.getJSONArray("added").texts(), translated = it.getJSONArray("translated").texts(),
                )
            }
            val summary = summarize(LocalDate.parse(case.getString("day")), case.getString("language"), Tally(materials.values.sumOf { it.time }, materials), ScreenOff.SEPARATE)
            for (pair in case.getJSONArray("templates").map { it as JSONArray }) assertEquals(pair.getString(1), fillTemplate(pair.getString(0), summary))
            assertEquals(case.getString("rows"), tableRows(summary.books, summary, case.getJSONArray("cells").texts().map { Cell(CellValue.valueOf(it)) }))
        }
    }
}
