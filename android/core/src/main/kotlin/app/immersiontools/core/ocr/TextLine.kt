package app.immersiontools.core.ocr

import app.immersiontools.core.Point
import app.immersiontools.core.Quad
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * A line of text on the photo, which may be tilted or, on the page of an open book, curved.
 *
 * Places on it are given as `along` (pixels in reading direction) and `across` (pixels from the middle
 * of the line towards the next line). [direction] is the reading direction; [curve] is how far the
 * middle of the line lies from the straight line through [center].
 */
class TextLine internal constructor(
    val center: Point,
    val direction: Point,
    val start: Float,
    val end: Float,
    /** Full height, with a little room above and below the letters. */
    val height: Float,
    private val curve: Curve,
) {
    val length get() = end - start
    val vertical get() = abs(direction.y) > abs(direction.x)

    /** The same line read from the other end, for photos taken upside down. */
    fun reversed() = TextLine(center, Point(-direction.x, -direction.y), -end, -start, height, curve.reversed())

    fun pointAt(along: Float, across: Float): Point = FloatArray(2).let { write(along, across, it); Point(it[0], it[1]) }

    /** Where a point is on the line: along and across. */
    fun locate(p: Point): Pair<Float, Float> {
        val along = (p.x - center.x) * direction.x + (p.y - center.y) * direction.y
        return along to -(p.x - center.x) * direction.y + (p.y - center.y) * direction.x - curve.at(along)
    }

    fun quad(from: Float, to: Float, halfHeight: Float) = Quad(
        listOf(pointAt(from, -halfHeight), pointAt(to, -halfHeight), pointAt(to, halfHeight), pointAt(from, halfHeight))
    )

    /** The line straightened out, [STRIP_HEIGHT] pixels high. */
    fun straighten(photo: Picture): Picture.Planes {
        val scale = height / STRIP_HEIGHT
        val width = max(MIN_STRIP_WIDTH, (length / scale).roundToInt())
        return photo.sample(width, STRIP_HEIGHT, samples(scale)) { x, y, point ->
            write(start + x / width * length, (y - STRIP_HEIGHT / 2f) * scale, point)
        }
    }

    internal fun write(along: Float, across: Float, point: FloatArray) {
        val offset = curve.at(along)
        val slope = curve.slopeAt(along)
        val norm = sqrt(1 + slope * slope)
        val u = along - across * slope / norm
        val v = offset + across / norm
        point[0] = center.x + u * direction.x - v * direction.y
        point[1] = center.y + u * direction.y + v * direction.x
    }

    companion object {
        const val STRIP_HEIGHT = 48 // what the recognition models are trained on
        private const val MIN_STRIP_WIDTH = 16
        internal fun samples(scale: Float) = scale.roundToInt().coerceIn(1, 4)
    }
}

/** A polynomial through the middle of a line, continued straight beyond its ends. */
internal class Curve(private val from: Float, private val to: Float, private val coefficients: DoubleArray) {
    private val middle = (from + to) / 2
    private val half = max(1f, (to - from) / 2)

    fun at(along: Float): Float {
        val inside = along.coerceIn(from, to)
        val t = ((inside - middle) / half).toDouble()
        return coefficients.foldRight(0.0) { c, sum -> sum * t + c }.toFloat() + slopeAt(inside) * (along - inside)
    }

    fun slopeAt(along: Float): Float {
        val t = ((along.coerceIn(from, to) - middle) / half).toDouble()
        var sum = 0.0
        for (i in coefficients.lastIndex downTo 1) sum = sum * t + i * coefficients[i]
        return (sum / half).toFloat()
    }

    fun reversed() = Curve(-to, -from, DoubleArray(coefficients.size) { if (it % 2 == 0) -coefficients[it] else coefficients[it] })

    companion object {
        /** Weighted least squares. */
        fun fit(along: FloatArray, across: FloatArray, weights: FloatArray, degree: Int): Curve {
            val curve = Curve(along.first(), along.last(), DoubleArray(degree + 1))
            val n = degree + 1
            val m = Array(n) { DoubleArray(n + 1) }
            for (k in along.indices) {
                val t = ((along[k] - curve.middle) / curve.half).toDouble()
                val powers = DoubleArray(n).also { it[0] = 1.0; for (i in 1 until n) it[i] = it[i - 1] * t }
                for (i in 0 until n) {
                    for (j in 0 until n) m[i][j] += weights[k] * powers[i] * powers[j]
                    m[i][n] += weights[k] * powers[i] * across[k]
                }
            }
            for (i in 0 until n) m[i][i] += 1e-6 * m[0][0]
            for (i in 0 until n) {
                val pivot = (i until n).maxBy { abs(m[it][i]) }
                m[i] = m[pivot].also { m[pivot] = m[i] }
                for (r in 0 until n) if (r != i) {
                    val factor = m[r][i] / m[i][i]
                    for (c in i..n) m[r][c] -= factor * m[i][c]
                }
            }
            for (i in 0 until n) curve.coefficients[i] = m[i][n] / m[i][i]
            return curve
        }
    }
}

private const val TEXT_PROBABILITY = 0.3f
private const val MIN_MEAN_PROBABILITY = 0.5f
private const val MIN_PIXELS = 12

/**
 * The lines in the detector's output: for each pixel, how likely it is the core of a line of text.
 * Each connected patch is one line. The detector draws them thinner than the text so that neighbours
 * stay apart; following the patch, rather than putting a box around it, keeps that true on curved pages.
 */
internal fun findLines(probability: FloatArray, width: Int, height: Int, scaleX: Float, scaleY: Float): List<TextLine> {
    val seen = BooleanArray(width * height)
    val queue = IntArray(width * height)
    val lines = mutableListOf<TextLine>()
    for (first in probability.indices) {
        if (seen[first] || probability[first] <= TEXT_PROBABILITY) continue
        var size = 0
        queue[size++] = first
        seen[first] = true
        var next = 0
        var total = 0f
        while (next < size) {
            val at = queue[next++]
            total += probability[at]
            val x = at % width
            val y = at / width
            for (ny in max(0, y - 1)..min(height - 1, y + 1)) for (nx in max(0, x - 1)..min(width - 1, x + 1)) {
                val neighbour = ny * width + nx
                if (!seen[neighbour] && probability[neighbour] > TEXT_PROBABILITY) {
                    seen[neighbour] = true
                    queue[size++] = neighbour
                }
            }
        }
        if (size < MIN_PIXELS || total / size < MIN_MEAN_PROBABILITY) continue
        lines += followPatch(
            FloatArray(size) { (queue[it] % width + 0.5f) * scaleX },
            FloatArray(size) { (queue[it] / width + 0.5f) * scaleY },
            scaleX, scaleY,
        )
    }
    return lines
}

private fun followPatch(xs: FloatArray, ys: FloatArray, scaleX: Float, scaleY: Float): TextLine {
    val center = Point(xs.average().toFloat(), ys.average().toFloat())
    var xx = 0.0; var xy = 0.0; var yy = 0.0
    for (i in xs.indices) {
        val dx = (xs[i] - center.x).toDouble()
        val dy = (ys[i] - center.y).toDouble()
        xx += dx * dx; xy += dx * dy; yy += dy * dy
    }
    // The long axis of the patch, unless it is too square to have one.
    val spread = sqrt((xx - yy) * (xx - yy) + 4 * xy * xy)
    val longest = (xx + yy + spread) / 2
    val shortest = max(1e-6, (xx + yy - spread) / 2)
    var angle = atan2(2 * xy, xx - yy) / 2
    if (longest < 2.5 * shortest) angle = 0.0
    var direction = Point(cos(angle).toFloat(), sin(angle).toFloat())
    val down = abs(direction.y) > abs(direction.x)
    if ((if (down) direction.y else direction.x) < 0) direction = Point(-direction.x, -direction.y)

    val along = FloatArray(xs.size) { (xs[it] - center.x) * direction.x + (ys[it] - center.y) * direction.y }
    val across = FloatArray(xs.size) { -(xs[it] - center.x) * direction.y + (ys[it] - center.y) * direction.x }
    val first = along.min()
    val step = if (down) scaleY else scaleX
    val pixel = if (down) scaleX else scaleY
    val counts = IntArray(((along.max() - first) / step).toInt() + 1)
    val sums = FloatArray(counts.size)
    for (i in along.indices) {
        val slot = ((along[i] - first) / step).toInt()
        counts[slot]++
        sums[slot] += across[i]
    }
    val slots = counts.indices.filter { counts[it] > 0 }
    val typical = slots.map { counts[it] }.sorted()[slots.size / 2]
    val thickness = typical * pixel
    val length = along.max() - first
    val degree = when {
        length < 3 * thickness -> 0
        length < 8 * thickness -> 1
        length < 20 * thickness -> 3
        else -> 5
    }
    val curve = Curve.fit(
        FloatArray(slots.size) { first + (slots[it] + 0.5f) * step },
        FloatArray(slots.size) { sums[slots[it]] / counts[slots[it]] },
        FloatArray(slots.size) { min(counts[slots[it]], typical).toFloat() },
        min(degree, slots.size - 1),
    )
    // Undo the thinning: the patch is about 40% of the line's height, and as much shorter at its ends.
    val margin = 0.8f * thickness
    return TextLine(center, direction, first - margin, along.max() + margin, 2.5f * thickness, curve)
}
