package app.immersiontools

import android.graphics.Bitmap
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateCentroid
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.geometry.isSpecified
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.withTransform
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.toSize
import app.immersiontools.core.PageText
import app.immersiontools.core.Point
import app.immersiontools.core.Quad
import app.immersiontools.core.Span
import kotlin.math.max
import kotlin.math.min

private enum class Gesture { UNDECIDED, SELECT, MOVE }

/** How the photo is placed on the screen: photo pixels * [scale] + [offset]. */
private class Placement(private val photo: Size) {
    var scale by mutableFloatStateOf(0f)
    var offset by mutableStateOf(Offset.Zero)
    private var fit = 0f
    private var view = Size.Zero

    fun resize(size: Size) {
        val first = view == Size.Zero
        view = size
        if (size.minDimension <= 0f) return
        if (first) {
            fit = min(size.width / photo.width, size.height / photo.height)
            scale = fit
            offset = Offset((size.width - photo.width * fit) / 2, (size.height - photo.height * fit) / 2)
        } else {
            move(Offset.Zero) // the photo stays put when the sheet opens
        }
    }

    fun toPhoto(p: Offset) = Point((p.x - offset.x) / scale, (p.y - offset.y) / scale)

    fun move(pan: Offset) {
        fun clamp(value: Float, room: Float) = value.coerceIn(min(0f, room), max(0f, room))
        offset = Offset(
            clamp(offset.x + pan.x, view.width - photo.width * scale),
            clamp(offset.y + pan.y, view.height - photo.height * scale),
        )
    }

    fun zoom(factor: Float, around: Offset) {
        val next = (scale * factor).coerceIn(fit, fit * 10)
        offset = around - (around - offset) * (next / scale)
        scale = next
        move(Offset.Zero)
    }

    /** Scroll up just enough that the picked words are not below the visible part. */
    fun reveal(quads: List<Quad>, margin: Float) {
        if (quads.isEmpty() || scale == 0f) return
        val top = quads.minOf { it.top } * scale + offset.y
        val bottom = quads.maxOf { it.bottom } * scale + offset.y
        val hidden = bottom + margin - view.height
        if (hidden > 0) move(Offset(0f, -min(hidden, max(0f, top - margin))))
        else if (top < 0) move(Offset(0f, margin - top))
    }
}

/**
 * The photo with its words marked. Tap: a sentence. Drag from a word: exactly those words.
 * Two fingers, or a drag from an empty spot: zoom and move.
 */
@Composable
fun PhotoView(
    photo: Bitmap,
    page: PageText?,
    picked: Span?,
    onTapWord: (Int) -> Unit,
    onDragWords: (Int, Int) -> Unit,
    onTapEmpty: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val image = remember(photo) { photo.asImageBitmap() }
    val placement = remember(photo) { Placement(Size(photo.width.toFloat(), photo.height.toFloat())) }
    val outlines = remember(page) { page?.words.orEmpty().map { it.quad.toPath() } }
    var dragged by remember(page) { mutableStateOf<Span?>(null) }
    var viewSize by remember { mutableStateOf(Size.Zero) }
    val tapWord by rememberUpdatedState(onTapWord)
    val dragWords by rememberUpdatedState(onDragWords)
    val tapEmpty by rememberUpdatedState(onTapEmpty)
    val margin = with(androidx.compose.ui.platform.LocalDensity.current) { 24.dp.toPx() }

    LaunchedEffect(placement, viewSize) { placement.resize(viewSize) }
    LaunchedEffect(page, picked, viewSize) {
        if (page != null && picked != null) {
            placement.reveal(page.words.filter { it.span.overlaps(picked) }.map { it.quad }, margin)
        }
    }

    Canvas(
        modifier
            .fillMaxSize()
            .clipToBounds()
            .onSizeChanged { viewSize = it.toSize() }
            .semantics { contentDescription = "Photo. Tap text to pick a sentence." }
            .pointerInput(photo, page) {
                val reach = 24.dp.toPx()
                awaitEachGesture {
                    val down = awaitFirstDown()
                    val first = page?.wordAt(placement.toPhoto(down.position), reach / placement.scale)
                    var last = first
                    var gesture = Gesture.UNDECIDED
                    while (true) {
                        val event = awaitPointerEvent()
                        val fingers = event.changes.count { it.pressed }
                        if (fingers == 0) break
                        val finger = event.changes.firstOrNull { it.id == down.id }
                        if (fingers > 1 && gesture != Gesture.MOVE) {
                            gesture = Gesture.MOVE
                            dragged = null
                        }
                        if (gesture == Gesture.UNDECIDED && finger != null &&
                            (finger.position - down.position).getDistance() > viewConfiguration.touchSlop
                        ) {
                            gesture = if (first != null) Gesture.SELECT else Gesture.MOVE
                        }
                        if (gesture == Gesture.SELECT && finger != null && page != null && first != null) {
                            last = page.wordAt(placement.toPhoto(finger.position), Float.MAX_VALUE)
                            dragged = page.between(first, last ?: first)
                        }
                        if (gesture == Gesture.MOVE) {
                            val centre = event.calculateCentroid(useCurrent = false)
                            if (centre.isSpecified) placement.zoom(event.calculateZoom(), centre)
                            placement.move(event.calculatePan())
                        }
                        event.changes.forEach { it.consume() }
                    }
                    dragged = null
                    when {
                        gesture == Gesture.SELECT && first != null -> dragWords(first, last ?: first)
                        gesture == Gesture.UNDECIDED && first != null -> tapWord(first)
                        gesture == Gesture.UNDECIDED -> tapEmpty()
                    }
                }
            }
    ) {
        if (placement.scale == 0f) return@Canvas
        val active = dragged ?: picked
        withTransform({
            translate(placement.offset.x, placement.offset.y)
            scale(placement.scale, placement.scale, Offset.Zero)
        }) {
            drawImage(image)
            outlines.forEachIndexed { i, path ->
                val on = active != null && page != null && page.words[i].span.overlaps(active)
                drawPath(path, if (on) Colors.PickedWord else Colors.FoundWord)
            }
        }
    }
}

private fun Quad.toPath() = Path().apply {
    corners.forEachIndexed { i, p -> if (i == 0) moveTo(p.x, p.y) else lineTo(p.x, p.y) }
    close()
}
