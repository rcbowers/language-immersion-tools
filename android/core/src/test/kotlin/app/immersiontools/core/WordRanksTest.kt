package app.immersiontools.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull
import kotlin.test.assertTrue

class WordRanksTest {
    private fun use(word: String, language: String = SPANISH, lemma: String = "") = WordRanks.use(Token(0, word.length, word, lemma), language)

    @Test
    fun `every word in the lists is found`() {
        for (language in listOf(SPANISH, JAPANESE)) {
            val lines = WordRanks::class.java.getResource("/words/$language.txt")!!.readText().trimEnd().lines()
            for (line in listOf(lines.first(), lines.last()) + lines.filterIndexed { i, _ -> i % 97 == 0 }) {
                val (word, rank) = line.split('\t')
                assertEquals(rank.toInt(), use(word, language)?.rank, word)
            }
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
        assertEquals(WordUse(null), use("zzxqy"))
        assertTrue(assertNotNull(use("casa")).description.startsWith("Very common"))
        assertEquals(listOf("Very common · top 100 words", "Very common · top 1,000 words", "Common · top 2,000 words", "Less common · top 11,000 words"),
            listOf(100, 901, 1001, 10_636).map { WordUse(it).description })
        assertTrue(WordUse(null).description.startsWith("Rare"))
    }
}
