package app.immersiontools.core.book

/** A laid-out line: its place within the block, and the character it starts with. */
data class LaidLine(val top: Float, val bottom: Float, val start: Int)

/** A block laid out for the width of the page. [keepWithNext] stops a heading from ending a page. */
class LaidBlock(val lines: List<LaidLine>, val spaceBefore: Float, val keepWithNext: Boolean = false)

/** The lines [first] until [last] of a block, with the first of them at [top] on the page. */
data class Slice(val block: Int, val first: Int, val last: Int, val top: Float, val bottom: Float)

/** [end] is the position after the page. */
data class Page(val start: Position, val end: Position, val slices: List<Slice>)

/** Fill pages of [height] with [blocks]. */
fun paginate(blocks: IntRange, height: Float, layOut: (Int) -> LaidBlock): List<Page> {
    class Placed(val slice: Slice, val start: Position, val keep: Boolean)

    val pages = mutableListOf<Page>()
    var placed = mutableListOf<Placed>()

    fun finish(next: Position) {
        if (placed.isEmpty()) return
        pages += Page(placed.first().start, next, placed.map { it.slice })
        placed = mutableListOf()
    }

    for (index in blocks) {
        val block = layOut(index)
        var line = 0
        while (line < block.lines.size) {
            fun top() = placed.lastOrNull()?.let { it.slice.bottom + if (line == 0) block.spaceBefore else 0f } ?: 0f
            val from = block.lines[line].top
            var last = line
            while (last < block.lines.size && top() + block.lines[last].bottom - from <= height) last++
            if (last == line) {
                if (placed.isNotEmpty()) {
                    // Headings move on together with the text they belong to.
                    val moving = placed.takeLastWhile { it.keep }.takeIf { line == 0 && it.size < placed.size }.orEmpty()
                    placed = placed.dropLast(moving.size).toMutableList()
                    finish(moving.firstOrNull()?.start ?: Position(index, block.lines[line].start))
                    for ((i, item) in moving.withIndex()) {
                        val slice = item.slice
                        val y = if (i == 0) 0f else placed.last().slice.bottom + slice.top - moving[i - 1].slice.bottom
                        placed += Placed(slice.copy(top = y, bottom = y + slice.bottom - slice.top), item.start, true)
                    }
                    continue
                }
                last++ // taller than the page: it is cut off rather than lost
            }
            val y = top()
            val slice = Slice(index, line, last, y, y + block.lines[last - 1].bottom - from)
            placed += Placed(slice, Position(index, block.lines[line].start), block.keepWithNext)
            line = last
            if (line < block.lines.size) finish(Position(index, block.lines[line].start))
        }
    }
    finish(Position(blocks.last + 1))
    return pages
}
