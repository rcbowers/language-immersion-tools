package app.immersiontools.core.ocr

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

private const val SIDE = TextLine.STRIP_HEIGHT
private const val SMALL = "っゃゅょッャュョぁぃぅぇぉァィゥェォ「」『』（）！？"
private const val MIN_CONTRAST = 0.25f

/**
 * The reading model takes vertical text lying on its side. It knows the characters that way, but skips
 * small ones: 、。 and っ. Japanese is printed on an even grid, so those show up as cells that have ink
 * but no character. 、 and 。 are told by their shape, the others by reading the line set upright.
 */
internal fun fillGaps(photo: Picture, line: TextLine, letters: List<Letter>, read: (Picture.Planes) -> List<Letter>): List<Letter> {
    val places = letters.map { it.at * line.length }
    val pitch = pitch(places) ?: return letters
    var x = 0.0
    var y = 0.0
    for (place in places) { x += cos(2 * PI * place / pitch); y += sin(2 * PI * place / pitch) }
    val phase = (atan2(y, x) / (2 * PI) * pitch).toFloat()
    val middles = generateSequence(phase - pitch * (phase / pitch).toInt() - pitch) { it + pitch }
        .takeWhile { it < line.length }.filter { it > 0 }.toList()
    if (middles.isEmpty()) return letters
    val taken = places.map { place -> middles.indices.minBy { abs(middles[it] - place) } }.toSet()
    val cells = middles.map { Cell.cut(photo, line, line.start + it, pitch) }
    val gaps = cells.indices.filter { it !in taken && cells[it].hasInk }
    if (gaps.isEmpty()) return letters

    val found = mutableListOf<Letter>()
    fun add(cell: Int, text: String) { found += Letter(text, middles[cell] / line.length, 1f) }
    val (marks, others) = gaps.partition { cells[it].isMark }
    for (cell in marks) add(cell, if (cells[cell].isRing) "。" else "、")
    if (others.isNotEmpty()) {
        for (letter in read(Cell.row(cells))) {
            val cell = min(cells.lastIndex, (letter.at * cells.size).toInt())
            if (cell in others && letter.text in SMALL && found.none { it.at == middles[cell] / line.length }) add(cell, letter.text)
        }
    }
    return (letters + found).sortedBy { it.at }
}

/** The distance from one character to the next, or null if there are too few to tell. */
private fun pitch(places: List<Float>): Float? {
    val steps = places.zipWithNext { a, b -> b - a }.filter { it > 0 }.sorted()
    if (steps.size < 3) return null
    val usual = steps[steps.size / 2]
    // Steps over a gap count too, as two or three.
    val whole = steps.filter { it > 0.6f * usual }
    return whole.sum() / whole.sumOf { (it / usual).roundToInt() }
}

/** One place of the grid, turned upright. */
private class Cell(val image: Picture.Planes) {
    private val levels = FloatArray(SIDE * SIDE) { image.data[SIDE * SIDE + it] } // green
    private val paper = levels.sorted()[SIDE * SIDE * 7 / 10]
    private val darkest = levels.min()
    private val isInk = BooleanArray(levels.size) { levels[it] < (paper + darkest) / 2 }
    // Neighbours may reach into the rim of the cell.
    private val ink = isInk.indices.filter { isInk[it] && it % SIDE in 3 until SIDE - 3 && it / SIDE in 3 until SIDE - 3 }
    val hasInk = paper - darkest > MIN_CONTRAST && ink.size > 12
    private val left = ink.minOfOrNull { it % SIDE } ?: 0
    private val right = ink.maxOfOrNull { it % SIDE } ?: 0
    private val top = ink.minOfOrNull { it / SIDE } ?: 0
    private val bottom = ink.maxOfOrNull { it / SIDE } ?: 0

    /** 、 and 。 are small and in the upper right. */
    val isMark = hasInk && max(right - left, bottom - top) < 0.45f * SIDE &&
        (left + right) / 2f > 0.5f * SIDE && (top + bottom) / 2f < 0.5f * SIDE

    /** 。 is as wide as it is high, 、 is a slanted stroke. */
    val isRing: Boolean
        get() {
            var total = 0.0; var mx = 0.0; var my = 0.0; var xx = 0.0; var xy = 0.0; var yy = 0.0
            for (y in max(0, top - 2)..min(SIDE - 1, bottom + 2)) for (x in max(0, left - 2)..min(SIDE - 1, right + 2)) {
                val dark = max(0f, paper - levels[y * SIDE + x] - 0.2f * (paper - darkest)).toDouble()
                total += dark; mx += dark * x; my += dark * y
                xx += dark * x * x; xy += dark * x * y; yy += dark * y * y
            }
            mx /= total; my /= total
            xx = xx / total - mx * mx; xy = xy / total - mx * my; yy = yy / total - my * my
            val spread = sqrt((xx - yy) * (xx - yy) + 4 * xy * xy)
            return xx + yy + spread < 2.2 * (xx + yy - spread)
        }

    companion object {
        fun cut(photo: Picture, line: TextLine, middle: Float, pitch: Float): Cell {
            val scale = pitch / SIDE
            // The line runs down the page, with the next one to its left.
            return Cell(photo.sample(SIDE, SIDE, TextLine.samples(scale)) { x, y, point ->
                line.write(middle + (y - SIDE / 2f) * scale, (SIDE / 2f - x) * scale, point)
            })
        }

        /** The cells side by side, as a horizontal line. */
        fun row(cells: List<Cell>): Picture.Planes {
            val row = Picture.Planes(SIDE * cells.size, SIDE)
            for (plane in 0 until 3) for ((i, cell) in cells.withIndex()) for (y in 0 until SIDE) {
                cell.image.data.copyInto(
                    row.data, (plane * SIDE + y) * row.width + i * SIDE,
                    (plane * SIDE + y) * SIDE, (plane * SIDE + y + 1) * SIDE,
                )
            }
            return row
        }
    }
}
