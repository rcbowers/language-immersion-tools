package app.immersiontools.core.words

import app.immersiontools.core.WordForms
import app.immersiontools.core.log.objects
import app.immersiontools.core.log.texts
import app.immersiontools.core.tokenize
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFalse
import kotlin.test.assertTrue

/** Same fixture as the desktop's `tests/core/test_counting_parity.py`. */
class CountingParityTest {
    private val fixture = JSONObject(File(System.getProperty("counting.fixture")).readText())
    private fun cases(name: String) = fixture.getJSONArray(name).objects().also { check(it.isNotEmpty()) }

    @Test
    fun `words are split and counted alike`() {
        for (case in cases("counts")) {
            val language = case.getString("language")
            val texts = case.getJSONArray("text").texts()
            assertEquals(case.getJSONArray("tokens").map { (it as JSONArray).texts() }, texts.map { text -> tokenize(text, language).map { it.text } })
            val counter = WordCounter(language, WordForms.of(language)!!).apply { texts.forEach(::add) }
            val expected = case.getJSONArray("words").map { it as JSONArray }.map { Triple(it.getString(0), if (it.isNull(1)) null else it.getInt(1), it.getBoolean(2)) }
            assertEquals(expected.toSet(), counter.counted.map { Triple(it.base, it.rank, it.isName) }.toSet(), language)
        }
    }

    @Test
    fun `cards are read alike`() {
        for (case in cases("card_fields")) {
            assertEquals(case.getString("word") to case.getString("text"), case.getString("field").let { minedWord(it) to plainText(it) })
        }
        for (case in cases("card_targets")) {
            val language = case.getString("language")
            assertEquals(case.getJSONArray("expected").texts().toSet(), targetBases(case.getString("text"), language, WordForms.of(language)!!))
        }
    }

    @Test
    fun `what counts as known`() {
        val cards = CardWords(mapOf("casa" to CardLevel.REVIEWED, "mar" to CardLevel.ANY), mapOf("casa" to CardLevel.REVIEWED, "sal" to CardLevel.MATURE))
        val marks = mapOf("sol" to WordState.IGNORED, "casa" to WordState.LEARNING)
        fun state(base: String, rank: Int? = null, choices: KnownChoices = KnownChoices()) = wordState(base, rank, choices, cards, marks)
        assertEquals(listOf(WordState.LEARNING, WordState.LEARNING, WordState.KNOWN, WordState.IGNORED, WordState.NEW), listOf("casa", "mar", "sal", "sol", "pez").map { state(it) })
        assertEquals(WordState.KNOWN, state("pez", 1_000, KnownChoices(commonLimit = 1_000)))
        assertEquals(WordState.NEW, state("sal", choices = KnownChoices(sentenceWords = false)))
        assertEquals(WordState.KNOWN, state("mar", choices = KnownChoices(cards = CardLevel.ANY)))
    }

    @Test
    fun `the summary leaves out ignored words and rounds down`() {
        val summary = summarise(listOf(1 to WordState.KNOWN, 1_000 to WordState.KNOWN, 1_001 to WordState.NEW, null to WordState.IGNORED))
        assertEquals(Triple(3, 2, 66), Triple(summary.total, summary.known, summary.percent))
        assertEquals(1, summary.bands[1][WordState.NEW])
        assertEquals(listOf("Top 1,000", "1,000–2,000", "Rarer than 20,000"), listOf(0, 1, 5).map(::bandName))
    }

    @Test
    fun `another language is noticed`() {
        val forms = WordForms.of("es")!!
        val german = "Der alte Fischer saß jeden Morgen schweigend am Ufer und schaute auf die grauen Wellen hinaus während seine Tochter " +
            "im kleinen Haus hinter den Dünen das Frühstück vorbereitete obwohl niemand wusste wann das nächste Schiff kommen würde " +
            "denn seit dem letzten Winter hatten sie keine Nachricht mehr bekommen weder Briefe noch Zeitungen und langsam gingen ihre Vorräte zur Neige weshalb beide beschlossen gemeinsam aufzubrechen bevor Schnee fiel"
        assertTrue(looksLikeAnotherLanguage(WordCounter("es", forms).apply { add(german.lowercase() + " und die alte frau wartete schweigend neben dem ofen bis endlich jemand klopfte") }.counted))
        assertFalse(looksLikeAnotherLanguage(WordCounter("es", forms).apply { add("La casa grande estaba cerca del mar.") }.counted))
    }
}
