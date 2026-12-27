package app.immersiontools.core.log

import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

/** A table that rows are added to. [cells] has one for each of its columns. */
data class TableTarget(val note: String, val table: NoteTable, val cells: List<Cell>, val top: Boolean = false) {
    companion object {
        fun of(note: String, table: NoteTable) = TableTarget(note, table, table.columns.map(::guessCell))
    }
}

/** Where a language's log goes. [note] is a path in the vault and may contain the date. */
data class LogTarget(
    val note: String = "Immersion log.md",
    val place: NotePlace = NotePlace.END,
    val heading: String = "",
    val template: String = DEFAULT_TEMPLATE,
    val toTable: Boolean = false,
    val table: TableTarget? = null,
    /** Listening with the screen off has a table of its own. */
    val listeningApart: Boolean = false,
    val listeningTable: TableTarget? = null,
) {
    /** What has to be written before activity counts as logged. */
    fun parts(screenOff: ScreenOff): Set<Part> = setOfNotNull(
        Part.NOTE,
        Part.TABLE.takeIf { toTable && table != null },
        Part.LISTENING_TABLE.takeIf { toTable && listeningApart && listeningTable != null && screenOff == ScreenOff.SEPARATE },
    )

    fun tableFor(part: Part) = when (part) {
        Part.NOTE -> null
        Part.TABLE -> table
        Part.LISTENING_TABLE -> listeningTable
    }

    fun toJson(): String = JSONObject().put("note", note).put("place", place.name).put("heading", heading).put("template", template)
        .put("toTable", toTable).putOpt("table", table?.let(::json))
        .put("listeningApart", listeningApart).putOpt("listeningTable", listeningTable?.let(::json)).toString()

    companion object {
        fun fromJson(text: String): LogTarget = try {
            val saved = JSONObject(text)
            val defaults = LogTarget()
            LogTarget(
                saved.optString("note", defaults.note),
                NotePlace.entries.firstOrNull { it.name == saved.optString("place") } ?: defaults.place,
                saved.optString("heading"),
                saved.optString("template", defaults.template),
                saved.optBoolean("toTable"), saved.optJSONObject("table")?.let(::table),
                saved.optBoolean("listeningApart"), saved.optJSONObject("listeningTable")?.let(::table),
            )
        } catch (_: JSONException) {
            LogTarget()
        }

        private fun json(target: TableTarget) = JSONObject().put("note", target.note).put("label", target.table.label)
            .put("columns", JSONArray(target.table.columns)).put("top", target.top)
            .put("cells", JSONArray(target.cells.map { JSONObject().put("value", it.value.name).put("text", it.text) }))

        private fun table(saved: JSONObject): TableTarget {
            val columns = saved.getJSONArray("columns").texts()
            val cells = saved.getJSONArray("cells").objects().map { cell ->
                Cell(CellValue.entries.firstOrNull { it.name == cell.getString("value") } ?: CellValue.BLANK, cell.getString("text"))
            }
            return TableTarget(saved.getString("note"), NoteTable(saved.getString("label"), columns), cells, saved.getBoolean("top"))
        }
    }
}

/** The text a part starts with; the user may change it. */
fun draftOf(part: Part, target: LogTarget, summary: Summary, screenOff: ScreenOff): String {
    val apart = Part.LISTENING_TABLE in target.parts(screenOff)
    return when (part) {
        Part.NOTE -> if (summary.isEmpty) "" else fillTemplate(target.template, summary)
        Part.TABLE -> tableRows(summary.books + listOfNotNull(summary.photos) + if (apart) emptyList() else summary.listening, summary, target.table?.cells.orEmpty())
        Part.LISTENING_TABLE -> tableRows(summary.listening, summary, target.listeningTable?.cells.orEmpty())
    }
}
