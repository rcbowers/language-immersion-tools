package app.immersiontools.core

import app.immersiontools.core.book.splitProse
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals

/** Same fixture as the desktop's `tests/core/test_mining_parity.py`. */
class ParityTest {
    private val fixture = JSONObject(File(System.getProperty("parity.fixture")).readText())

    private fun cases(name: String) = fixture.getJSONArray(name).map { it as JSONObject }.also { check(it.isNotEmpty()) }
    private fun JSONArray.strings() = map { it as String }
    private fun JSONObject.pair(name: String) = optJSONArray(name)?.let { it.getInt(0) to it.getInt(1) }

    @Test
    fun `text is joined and split alike`() {
        for (c in cases("join_lines")) assertEquals(c.getString("expected"), joinLines(c.getString("text"), c.getString("language")))
        for (c in cases("split_sentences")) {
            val text = c.getString("text")
            assertEquals(c.getJSONArray("expected").strings(), splitSentences(text).map { text.substring(it.start, it.end) })
        }
        for (c in cases("prose_sentences")) {
            val text = c.getString("text")
            assertEquals(c.getJSONArray("expected").strings(), splitProse(text).map { text.substring(it.start, it.end) })
        }
        for (c in cases("spanish_words")) {
            assertEquals(c.getJSONArray("expected").strings(), tokenize(c.getString("text"), SPANISH).map { it.text })
        }
    }

    @Test
    fun `cards are alike`() {
        for (c in cases("cards")) {
            val line = c.getString("line")
            val selection = c.pair("selection")?.let { it.first..it.second }
            val card = buildCard(line, tokenize(line, SPANISH), selection, SPANISH, c.getString("translation"), c.getString("gloss"))
            assertEquals(c.getString("front"), card.frontHtml())
            assertEquals(c.getString("back"), card.translation)
        }
        for (c in cases("highlight")) {
            val span = c.pair("span")?.let { Span(it.first, it.second) }
            assertEquals(c.getString("expected"), highlightWord(c.getString("sentence"), c.getString("word"), span))
        }
    }
}
