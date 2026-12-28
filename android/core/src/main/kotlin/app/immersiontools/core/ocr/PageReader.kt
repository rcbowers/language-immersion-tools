package app.immersiontools.core.ocr

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import app.immersiontools.core.isUnspaced
import app.immersiontools.core.OcrBlock
import app.immersiontools.core.OcrWord
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import java.nio.FloatBuffer
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/** A character and where its middle is, from 0 at the start of the line to 1 at the end. */
internal data class Letter(val text: String, val at: Float, val confidence: Float)

/**
 * Reads the text on a photo with the PaddleOCR models: one finds the lines, another reads them.
 * [model] opens a model file by name. Blocking work; call it off the main thread, one page at a time.
 */
class PageReader(private val model: (String) -> ByteArray) : AutoCloseable {
    private val environment = OrtEnvironment.getEnvironment()
    private val detector = lazy { open(DETECTOR) }
    private var recognizer: Pair<String, Recognizer>? = null

    suspend fun read(photo: Picture, language: String, onProgress: (Float) -> Unit = {}): List<OcrBlock> {
        val found = detect(photo)
        onProgress(DETECTION_SHARE)
        val recognizer = recognizerFor(language)
        val lines = if (isUpsideDown(photo, found, recognizer)) found.map { it.reversed() } else found
        val read = lines.mapIndexedNotNull { index, line ->
            currentCoroutineContext().ensureActive()
            readLine(photo, line, language, recognizer).also {
                onProgress(DETECTION_SHARE + (1 - DETECTION_SHARE) * (index + 1) / lines.size)
            }
        }
        return paragraphs(read, language)
    }

    private fun detect(photo: Picture): List<TextLine> {
        val scale = min(1f, DETECTION_SIDE / max(photo.width, photo.height))
        val width = max(1, (photo.width * scale / 32).roundToInt()) * 32
        val height = max(1, (photo.height * scale / 32).roundToInt()) * 32
        val probability = run(detector.value, photo.shrink(width, height)) { output, _ -> FloatArray(output.remaining()).also(output::get) }
        return findLines(probability, width, height, photo.width.toFloat() / width, photo.height.toFloat() / height)
    }

    /** Reads the longest lines both ways, unless they are clearly right as they are. */
    private fun isUpsideDown(photo: Picture, lines: List<TextLine>, recognizer: Recognizer): Boolean {
        var votes = 0f
        for (line in lines.sortedByDescending { it.length }.take(3)) {
            val asIs = confidence(recognizer.read(line.straighten(photo)))
            if (asIs > SURE) return false
            votes += confidence(recognizer.read(line.reversed().straighten(photo))) - asIs
        }
        return votes > 0
    }

    private fun readLine(photo: Picture, line: TextLine, language: String, recognizer: Recognizer): ReadLine? {
        var letters = recognizer.read(line.straighten(photo))
        if (confidence(letters) < MIN_CONFIDENCE) return null
        if (isUnspaced(language) && line.vertical) letters = fillGaps(photo, line, letters, recognizer::read)
        return ReadLine(line, if (isUnspaced(language)) characters(line, letters) else words(line, letters))
    }

    private fun recognizerFor(language: String): Recognizer {
        val name = if (isUnspaced(language)) EAST_ASIAN_READER else LATIN_READER
        recognizer?.let { (loaded, it) -> if (loaded == name) return it else it.session.close() }
        recognizer = null
        return Recognizer(open(name)).also { recognizer = name to it }
    }

    private fun open(name: String): OrtSession = OrtSession.SessionOptions().use {
        it.setIntraOpNumThreads(min(4, Runtime.getRuntime().availableProcessors()))
        environment.createSession(model(name), it)
    }

    private fun <T> run(session: OrtSession, input: Picture.Planes, use: (FloatBuffer, LongArray) -> T): T {
        val shape = longArrayOf(1, 3, input.height.toLong(), input.width.toLong())
        return OnnxTensor.createTensor(environment, FloatBuffer.wrap(input.data), shape).use { tensor ->
            session.run(mapOf(session.inputNames.first() to tensor)).use { result ->
                val output = result[0] as OnnxTensor
                use(output.floatBuffer, output.info.shape)
            }
        }
    }

    private inner class Recognizer(val session: OrtSession) {
        private val alphabet = session.metadata.customMetadata.getValue("character").split("\n")

        /** The model gives one guess per step along the line; repeats and blanks (0) are dropped. */
        fun read(strip: Picture.Planes): List<Letter> = run(session, strip) { output, shape ->
            val steps = shape[1].toInt()
            val classes = shape[2].toInt()
            val scores = FloatArray(classes)
            val letters = mutableListOf<Letter>()
            var previous = 0
            for (step in 0 until steps) {
                output.get(scores)
                var best = 0
                for (i in 1 until classes) if (scores[i] > scores[best]) best = i
                if (best != 0 && best != previous) {
                    // Past the end of the alphabet is the space.
                    val text = alphabet.getOrNull(best - 1).orEmpty().ifEmpty { " " }
                    letters += Letter(LOOKALIKES[text] ?: text, (step + 0.5f) / steps, scores[best])
                }
                previous = best
            }
            letters
        }
    }

    override fun close() {
        if (detector.isInitialized()) detector.value.close()
        recognizer?.second?.session?.close()
    }

    companion object {
        const val DETECTOR = "PP-OCRv6_det_small.onnx"
        const val EAST_ASIAN_READER = "PP-OCRv6_rec_small.onnx"
        const val LATIN_READER = "latin_PP-OCRv5_rec_mobile.onnx"
        private const val DETECTION_SIDE = 1280f
        private const val DETECTION_SHARE = 0.2f
        private const val MIN_CONFIDENCE = 0.5f
        private const val SURE = 0.9f
        /** The Latin model also knows Greek. */
        private val LOOKALIKES = mapOf("κ" to "k", "α" to "a", "ο" to "o")
    }
}

private fun confidence(letters: List<Letter>) =
    if (letters.isEmpty()) 0f else letters.map { it.confidence }.average().toFloat()

/** Splits a line at its spaces. */
internal fun words(line: TextLine, letters: List<Letter>): List<OcrWord> {
    val words = mutableListOf<OcrWord>()
    var from = 0f
    var text = ""
    fun finish(to: Float) {
        if (text.isNotEmpty()) {
            val inset = 0.12f * line.height
            val start = line.start + from * line.length + inset
            val end = max(start + inset, line.start + to * line.length - inset)
            words += OcrWord(text, line.quad(start, end, 0.4f * line.height))
        }
        text = ""
        from = to
    }
    for (letter in letters) if (letter.text.isBlank()) finish(letter.at) else text += letter.text
    finish(1f)
    return words
}

/** Japanese and Chinese have no spaces to go by, so each character can be picked. */
internal fun characters(line: TextLine, letters: List<Letter>): List<OcrWord> {
    val shown = letters.filter { it.text.isNotBlank() }
    val reach = 0.45f * line.height
    return shown.mapIndexed { i, letter ->
        val middle = line.start + letter.at * line.length
        val before = shown.getOrNull(i - 1)?.let { line.start + (it.at + letter.at) / 2 * line.length } ?: -Float.MAX_VALUE
        val after = shown.getOrNull(i + 1)?.let { line.start + (it.at + letter.at) / 2 * line.length } ?: Float.MAX_VALUE
        OcrWord(letter.text, line.quad(max(before, middle - reach), min(after, middle + reach), 0.4f * line.height))
    }
}
