package app.immersiontools

import app.immersiontools.core.CHINESE
import app.immersiontools.core.isUnspaced
import com.google.mlkit.vision.text.chinese.ChineseTextRecognizerOptions
import android.content.Context
import android.graphics.Bitmap
import android.graphics.ImageDecoder
import android.net.Uri
import android.os.Build
import android.os.SystemClock
import android.util.Log
import ai.onnxruntime.OrtException
import android.graphics.BitmapFactory
import android.graphics.Matrix
import app.immersiontools.core.JAPANESE
import app.immersiontools.core.OcrBlock
import app.immersiontools.core.OcrWord
import app.immersiontools.core.PageText
import app.immersiontools.core.Point
import app.immersiontools.core.Quad
import app.immersiontools.core.ocr.PageReader
import app.immersiontools.core.ocr.Picture
import androidx.exifinterface.media.ExifInterface
import com.google.mlkit.vision.common.InputImage
import com.google.mlkit.vision.text.TextRecognition
import com.google.mlkit.vision.text.japanese.JapaneseTextRecognizerOptions
import com.google.mlkit.vision.text.latin.TextRecognizerOptions
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.tasks.await
import kotlinx.coroutines.withContext

private const val MAX_SIDE = 3000

/** The photo upright and small enough to handle, whatever the camera's rotation flag says. */
fun loadPhoto(context: Context, uri: Uri): Bitmap {
    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
        val source = ImageDecoder.createSource(context.contentResolver, uri)
        return ImageDecoder.decodeBitmap(source) { decoder, info, _ ->
            decoder.allocator = ImageDecoder.ALLOCATOR_SOFTWARE
            val scale = MAX_SIDE.toFloat() / maxOf(info.size.width, info.size.height)
            if (scale < 1f) {
                decoder.setTargetSize((info.size.width * scale).toInt(), (info.size.height * scale).toInt())
            }
        }
    }
    val resolver = context.contentResolver
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    resolver.openInputStream(uri).use { BitmapFactory.decodeStream(it, null, bounds) }
    var sample = 1
    while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= MAX_SIDE) sample *= 2
    val options = BitmapFactory.Options().apply { inSampleSize = sample }
    val bitmap = resolver.openInputStream(uri).use { BitmapFactory.decodeStream(it, null, options) }
        ?: error("Could not open that photo.")
    val degrees = resolver.openInputStream(uri)!!.use { ExifInterface(it).rotationDegrees }
    if (degrees == 0) return bitmap
    val matrix = Matrix().apply { postRotate(degrees.toFloat()) }
    return Bitmap.createBitmap(bitmap, 0, 0, bitmap.width, bitmap.height, matrix, true)
}

/** Reads with the PaddleOCR models, which cope with curved, blurred and dim pages. Takes a few seconds. */
class AccurateReader(private val context: Context) : AutoCloseable {
    private val reader = PageReader { name -> context.assets.open("ocr/$name").use { it.readBytes() } }
    private val scope = CoroutineScope(Dispatchers.Default)
    private val oneAtATime = Mutex()

    suspend fun read(photo: Bitmap, language: String, onProgress: (Float) -> Unit): PageText = oneAtATime.withLock {
        try {
            withContext(Dispatchers.Default) {
                val started = SystemClock.elapsedRealtime()
                val pixels = IntArray(photo.width * photo.height)
                photo.getPixels(pixels, 0, photo.width, 0, 0, photo.width, photo.height)
                val blocks = reader.read(Picture(photo.width, photo.height, pixels), language, onProgress)
                Log.i("PhotoReader", "Read ${blocks.sumOf { it.lines.size }} lines in ${SystemClock.elapsedRealtime() - started} ms")
                PageText.of(blocks, language)
            }
        } catch (e: OrtException) {
            Log.e("PhotoReader", "Falling back to ML Kit", e)
            readFast(photo, language)
        }
    }

    /** The models can only go once the page being read is done with them. */
    override fun close() {
        scope.launch { oneAtATime.withLock { reader.close() } }
    }
}

/** Reads with ML Kit: at once, but with more mistakes. */
suspend fun readFast(photo: Bitmap, language: String): PageText {
    val recognizer = TextRecognition.getClient(
        when (language) {
            JAPANESE -> JapaneseTextRecognizerOptions.Builder().build()
            CHINESE -> ChineseTextRecognizerOptions.Builder().build()
            else -> TextRecognizerOptions.DEFAULT_OPTIONS
        }
    )
    val found = try {
        recognizer.process(InputImage.fromBitmap(photo, 0)).await()
    } finally {
        recognizer.close()
    }
    val blocks = found.textBlocks.map { block ->
        OcrBlock(block.lines.map { line ->
            // Japanese and Chinese have no spaces to go by, so there each character can be picked.
            if (isUnspaced(language)) line.elements.flatMap { it.symbols }.mapNotNull { word(it.text, it.cornerPoints) }
            else line.elements.mapNotNull { word(it.text, it.cornerPoints) }
        })
    }
    return withContext(Dispatchers.Default) { PageText.of(blocks, language) }
}

private fun word(text: String, corners: Array<android.graphics.Point>?): OcrWord? {
    if (text.isBlank() || corners == null || corners.size < 3) return null
    return OcrWord(text.trim(), Quad(corners.map { Point(it.x.toFloat(), it.y.toFloat()) }))
}
