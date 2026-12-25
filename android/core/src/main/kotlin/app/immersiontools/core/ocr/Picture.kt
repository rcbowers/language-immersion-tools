package app.immersiontools.core.ocr

import kotlin.math.ceil
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min

/** An image as 0xRRGGBB pixels, row by row. */
class Picture(val width: Int, val height: Int, val pixels: IntArray) {
    /** A model input: blue, green and red planes, each from -1 to 1. */
    class Planes(val width: Int, val height: Int) {
        val data = FloatArray(3 * width * height)
    }

    /** The whole image scaled down, each new pixel the average of the area it covers. */
    fun shrink(newWidth: Int, newHeight: Int): Planes {
        val out = Planes(newWidth, newHeight)
        val columns = areas(width, newWidth)
        val rows = areas(height, newHeight)
        val size = newWidth * newHeight
        for (y in 0 until newHeight) {
            val row = rows[y]
            for (x in 0 until newWidth) {
                val column = columns[x]
                var r = 0f; var g = 0f; var b = 0f; var total = 0f
                for (j in row.weights.indices) {
                    val line = (row.first + j) * width
                    for (i in column.weights.indices) {
                        val weight = row.weights[j] * column.weights[i]
                        val pixel = pixels[line + column.first + i]
                        r += weight * (pixel shr 16 and 255)
                        g += weight * (pixel shr 8 and 255)
                        b += weight * (pixel and 255)
                        total += weight
                    }
                }
                out.put(y * newWidth + x, size, r / total, g / total, b / total)
            }
        }
        return out
    }

    /**
     * A new image whose pixel (column, row) shows the point that [at] writes for it. With [samples]
     * above 1 each pixel averages that many points each way, so thin strokes are not skipped.
     */
    inline fun sample(newWidth: Int, newHeight: Int, samples: Int, at: (Float, Float, FloatArray) -> Unit): Planes {
        val out = Planes(newWidth, newHeight)
        val size = newWidth * newHeight
        val point = FloatArray(2)
        val color = FloatArray(3)
        for (y in 0 until newHeight) for (x in 0 until newWidth) {
            color.fill(0f)
            for (j in 0 until samples) for (i in 0 until samples) {
                at(x + (i + 0.5f) / samples, y + (j + 0.5f) / samples, point)
                addColor(point[0] - 0.5f, point[1] - 0.5f, color)
            }
            val n = samples * samples
            out.put(y * newWidth + x, size, color[0] / n, color[1] / n, color[2] / n)
        }
        return out
    }

    /** Adds the colour between the four pixels around a point; outside the image its edge continues. */
    fun addColor(px: Float, py: Float, color: FloatArray) {
        val x = px.coerceIn(0f, width - 1f)
        val y = py.coerceIn(0f, height - 1f)
        val x0 = x.toInt(); val y0 = y.toInt()
        val x1 = min(x0 + 1, width - 1); val y1 = min(y0 + 1, height - 1)
        val fx = x - x0; val fy = y - y0
        add(pixels[y0 * width + x0], (1 - fx) * (1 - fy), color)
        add(pixels[y0 * width + x1], fx * (1 - fy), color)
        add(pixels[y1 * width + x0], (1 - fx) * fy, color)
        add(pixels[y1 * width + x1], fx * fy, color)
    }

    private fun add(pixel: Int, weight: Float, color: FloatArray) {
        color[0] += weight * (pixel shr 16 and 255)
        color[1] += weight * (pixel shr 8 and 255)
        color[2] += weight * (pixel and 255)
    }

    private class Area(val first: Int, val weights: FloatArray)

    private fun areas(from: Int, to: Int): List<Area> {
        val scale = from.toFloat() / to
        return List(to) { i ->
            val start = i * scale
            val end = min(from.toFloat(), (i + 1) * scale)
            val first = min(floor(start).toInt(), from - 1)
            val last = max(first + 1, min(from, ceil(end).toInt()))
            Area(first, FloatArray(last - first) { max(1e-4f, min(end, first + it + 1f) - max(start, (first + it).toFloat())) })
        }
    }
}

/** Colours go in as 0..255, in the blue-green-red order the models were trained on. */
fun Picture.Planes.put(index: Int, size: Int, r: Float, g: Float, b: Float) {
    data[index] = b / 127.5f - 1
    data[size + index] = g / 127.5f - 1
    data[2 * size + index] = r / 127.5f - 1
}
