package app.immersiontools.core

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNull

class PageTextTest {
    /** Lines of words laid out on a grid: 10 px per character, lines 20 px apart. */
    private fun block(vararg lines: String, x: Int = 0, y: Int = 0) = OcrBlock(lines.mapIndexed { row, line ->
        var left = x
        line.split(" ").map { word ->
            val right = left + word.length * 10
            val top = y + row * 20
            OcrWord(word, quad(left, top, right, top + 15)).also { left = right + 10 }
        }
    })

    private fun quad(l: Int, t: Int, r: Int, b: Int) =
        Quad(listOf(l to t, r to t, r to b, l to b).map { Point(it.first.toFloat(), it.second.toFloat()) })

    private fun PageText.sentence(word: Int) = textOf(sentenceAt(word))

    @Test
    fun `a tap picks the sentence across lines`() {
        val page = PageText.of(listOf(block("Hola. Voy a", "casa ya. Adiós.")), SPANISH)
        assertEquals("Hola. Voy a casa ya. Adiós.", page.text)
        val casa = page.wordAt(Point(15f, 25f), 0f)!!
        assertEquals("Voy a casa ya.", page.sentence(casa))
        val lit = page.words.filter { it.span.overlaps(page.sentenceAt(casa)) }
        assertEquals(listOf("Voy", "a", "casa", "ya."), lit.map { page.textOf(it.span) })
    }

    @Test
    fun `words hyphenated across lines are rejoined`() {
        val page = PageText.of(listOf(block("sin co-", "mer ni", "ex-", "Yugoslavia")), SPANISH)
        assertEquals("sin comer ni ex- Yugoslavia", page.text)
        assertEquals(listOf("sin", "co", "mer", "ni", "ex-", "Yugoslavia"), page.words.map { page.textOf(it.span) })
        assertEquals("sin comer", page.textOf(page.between(2, 0)))
    }

    @Test
    fun `a drag can cross blocks, which are put in reading order`() {
        val page = PageText.of(listOf(block("de un náufrago", y = 40), block("Relato", x = 50)), SPANISH)
        assertEquals("Relato de un náufrago", page.textOf(page.between(0, 3)))
        assertEquals("Relato", page.sentence(0))
    }

    @Test
    fun `columns are read one after the other`() {
        val left = block("uno", "dos", "tres")
        val rightTop = block("cuatro", x = 100, y = 5)
        val rightBottom = block("cinco", x = 100, y = 30)
        assertEquals("uno dos tres\ncuatro\ncinco", PageText.of(listOf(rightBottom, rightTop, left), SPANISH).text)
    }

    @Test
    fun `japanese characters join without spaces`() {
        val page = PageText.of(listOf(block("映 画 を", "見 た 。 次")), JAPANESE)
        assertEquals("映画を見た。次", page.text)
        assertEquals("映画を見た。", page.sentence(3))
    }

    @Test
    fun `taps far from text pick nothing, near misses pick the nearest word`() {
        val page = PageText.of(listOf(block("uno dos")), SPANISH)
        assertNull(page.wordAt(Point(300f, 300f), 24f))
        assertEquals(1, page.wordAt(Point(75f, 5f), 24f))
        assertNull(PageText.of(emptyList(), SPANISH).wordAt(Point(0f, 0f), 99f))
    }

    @Test
    fun `tilted words use their real outline`() {
        val diamond = Quad(listOf(Point(10f, 0f), Point(20f, 10f), Point(10f, 20f), Point(0f, 10f)))
        assertEquals(0f, diamond.distanceTo(Point(10f, 10f)))
        assertEquals(7.07f, diamond.distanceTo(Point(0f, 0f)), 0.01f)
    }
}
