package app.immersiontools.core

import java.util.zip.GZIPInputStream
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class WordRanksTest {
    private fun use(word: String, language: String = SPANISH, lemma: String = "") = WordRanks.use(Token(0, word.length, word, lemma), language)

    /** Unpacks a list in the simplest way, to compare with. */
    private fun all(language: String) = buildList {
        var word = ""
        GZIPInputStream(WordRanks::class.java.getResourceAsStream("/words/$language.txt.gz")!!).bufferedReader().forEachLine { line ->
            val (shared, rest, cut, ending, rank) = line.split('\t')
            word = word.substring(0, word.offsetByCodePoints(0, shared.toInt())) + rest
            add(word to WordForm(word.substring(0, word.offsetByCodePoints(word.length, -cut.toInt())) + ending, rank.toIntOrNull(), true))
        }
    }

    @Test
    fun `every word in the lists is found`() {
        for (language in LANGUAGES) {
            val forms = WordForms.of(language)!!
            val lines = all(language).filter { (word) -> normal(word) == word && (language != CHINESE || ChineseSplitter.simplified(word) == word) }
            for ((word, form) in listOf(lines.first(), lines.last()) + lines.filterIndexed { i, _ -> i % 97 == 0 }) assertEquals(form, forms.lookUp(word), word)
        }
    }

    @Test
    fun `forms count as their dictionary word`() {
        assertEquals(use("respirar"), use("Respirase"))
        assertTrue(use("casa")!!.rank!! < use("náufrago")!!.rank!!)
        assertTrue(use("見", JAPANESE, "見る")!!.rank!! <= use("見る", JAPANESE)!!.rank!!)
    }

    @Test
    fun `what is not a word has no rank, and unknown words are rare`() {
        assertNull(use("1984"))
        assertNull(use("franco-xyz"))
        assertEquals(WordUse(null, "zzxqy"), use("zzxqy"))
        assertTrue(assertNotNull(use("casa")).description.startsWith("Very common"))
        assertEquals(listOf("Very common · top 100 words", "Very common · top 1,000 words", "Common · top 2,000 words", "Less common · top 11,000 words"),
            listOf(100, 901, 1001, 10_636).map { WordUse(it).description })
        assertTrue(WordUse(null).description.startsWith("Rare"))
    }
}
