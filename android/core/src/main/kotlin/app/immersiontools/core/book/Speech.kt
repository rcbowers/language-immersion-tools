package app.immersiontools.core.book

import app.immersiontools.core.Span
import java.io.IOException

/** How to speak. A null [voice] leaves the choice to the phone; [speed] is in percent. */
data class SpeechStyle(val voice: String? = null, val speed: Int = 100) {
    companion object {
        val SPEEDS = 50..200
        const val STEP = 10
    }
}

data class SpeechVoice(val id: String, val label: String)

/** A problem to show as it is. With [needsVoice] the phone's speech settings can solve it. */
class SpeechException(message: String, val needsVoice: Boolean = false) : IOException(message)

/** A speech engine on the phone. Everything is called, and answers, on the main thread. */
interface Speaker {
    var listener: SpeakerListener?

    /** Get ready to speak; throws a [SpeechException]. */
    suspend fun prepare(language: String, style: SpeechStyle)

    /** Say [text] after everything that is waiting to be said. */
    fun say(id: String, text: String)

    /** Be quiet, and forget what was waiting. */
    fun stop()

    /** The voices that work without a connection. */
    suspend fun voices(language: String): List<SpeechVoice>
}

interface SpeakerListener {
    fun onStart(id: String)
    /** The characters of the text that are being said now. Not every voice tells. */
    fun onWord(id: String, start: Int, end: Int)
    fun onDone(id: String)
    fun onError(id: String)
    /** A phone call, another player, or the headphones were unplugged. */
    fun onInterrupted()
}

/** Part of a paragraph to be said in one go. [text] is as long as [span], so that places in it can be found in the book. */
data class Utterance(val block: Int, val span: Span, val text: String) {
    val next get() = Position(block, span.end)
}

// Footnote numbers: "intacto.[3]" and "intacto.3".
private val NOTES = Regex("""\[\d{1,3}\]|(?<=\p{L}[.!?…,;]["'»”’)]{0,2})\d{1,3}(?=\s|$)""")

/** Android refuses more than 4000 characters; shorter ones also start sooner. */
internal const val LONGEST = 800

/** Divides a book into what is said, sentence by sentence. Pictures and ornaments are passed over. */
class Script(private val book: Book) {
    private class Paragraph(val block: Int, val spoken: String, val sentences: List<Span>)

    private var paragraph: Paragraph? = null

    private fun paragraph(block: Int): Paragraph? {
        paragraph?.takeIf { it.block == block }?.let { return it }
        val text = (book.blocks[block] as? TextBlock)?.text ?: return null
        val spoken = NOTES.replace(text.replace('\n', ' ')) { " ".repeat(it.value.length) }
        return Paragraph(block, spoken, splitProse(text)).also { paragraph = it }
    }

    /** Where the sentence at [place] starts. */
    fun sentenceStart(place: Position): Position {
        val sentences = book.blocks.indices.takeIf { place.block in it }?.let { paragraph(place.block) }?.sentences.orEmpty()
        return place.copy(offset = sentences.lastOrNull { it.start <= place.offset }?.start ?: return place)
    }

    /** The first sentence that starts between two places, such as on a page; or else the one going on at [from]. */
    fun firstBetween(from: Position, until: Position): Position {
        for (block in from.block..minOf(until.block, book.blocks.size - 1)) {
            for (sentence in paragraph(block)?.sentences.orEmpty()) {
                val start = Position(block, sentence.start)
                if (start >= from && start < until) return start
            }
        }
        return sentenceStart(from)
    }

    /** What to say at [place]: the rest of the sentence there, or else the next one. Null at the end of the book. */
    fun at(place: Position): Utterance? {
        for (block in place.block until book.blocks.size) {
            val from = paragraph(block) ?: continue
            val offset = if (block == place.block) place.offset else 0
            for (sentence in from.sentences) {
                if (sentence.end <= offset) continue
                val start = maxOf(sentence.start, offset)
                val end = cut(from.spoken, start, sentence.end)
                val text = from.spoken.substring(start, end)
                if (text.any { it.isLetterOrDigit() }) return Utterance(block, Span(start, end), text)
            }
        }
        return null
    }

    private fun cut(text: String, start: Int, end: Int): Int {
        if (end - start <= LONGEST) return end
        val part = text.substring(start, start + LONGEST)
        val pause = part.indexOfLast { it in ",;:、" }.takeIf { it > LONGEST / 2 } ?: part.lastIndexOf(' ')
        return if (pause > 0) start + pause + 1 else start + LONGEST
    }
}
