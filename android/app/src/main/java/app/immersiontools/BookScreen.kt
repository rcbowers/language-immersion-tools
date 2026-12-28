package app.immersiontools

import app.immersiontools.core.words.WordState
import app.immersiontools.core.LANGUAGES
import app.immersiontools.core.languageName
import android.graphics.Bitmap
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.exponentialDecay
import androidx.compose.animation.slideInVertically
import androidx.compose.animation.slideOutVertically
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.awaitHorizontalTouchSlopOrCancellation
import androidx.compose.foundation.gestures.awaitTouchSlopOrCancellation
import androidx.compose.foundation.gestures.drag
import androidx.compose.foundation.gestures.horizontalDrag
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilledTonalButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.ripple
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.input.pointer.util.addPointerInputChange
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFontFamilyResolver
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.onClick
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import app.immersiontools.core.book.Book
import app.immersiontools.core.Span
import app.immersiontools.core.book.Page
import app.immersiontools.core.book.Picked
import app.immersiontools.core.book.PictureBlock
import app.immersiontools.core.book.Position
import app.immersiontools.core.book.Slice
import app.immersiontools.core.book.Stage
import app.immersiontools.core.book.TextBlock
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlin.math.abs
import kotlin.math.roundToInt

private val MARGIN = 26.dp
private val HEADER = 28.dp
private val FOOTER = 40.dp
private val PLAY = 48.dp
private val CARET = 15.dp
private val CARET_REACH = 30.dp

private val White = Color(0xFFFFFFFF)
private val Ink = Color(0xFF1A1A1A)

@Composable
fun isDarkPage(look: ReadingLook) = when (look.color) {
    PageColor.AUTO -> isSystemInDarkTheme()
    PageColor.DARK -> true
    else -> false
}

private enum class Overlay { NONE, BARS, LOOK, PAGE, CONTENTS, SEARCH }

/** Those that show in the bars themselves. */
private val WITH_BARS = setOf(Overlay.BARS, Overlay.LOOK, Overlay.PAGE)

/** Where things on a page are, in its own coordinates. */
private class PageGeometry(val layout: BookLayout, val page: Page) {
    class Hit(val block: Int, val offset: Int)

    /** How far down the page the text of a slice is moved. */
    fun toText(slice: Slice) = slice.top - layout.text(slice.block).result.getLineTop(slice.first)

    /** The character at [point], if there is a word there. */
    fun characterAt(point: Offset, slack: Float): Hit? {
        val slice = page.slices.firstOrNull { point.y >= it.top && point.y < it.bottom && layout.book.blocks[it.block] is TextBlock } ?: return null
        val text = layout.text(slice.block)
        val content = text.result.layoutInput.text
        val near = text.characterAt(point.x, point.y - toText(slice)) ?: return null
        val box = text.box(near)
        if (point.x < box.left - slack || point.x > box.right + slack) return null
        // Punctuation counts for the word it touches.
        val word = listOf(near, near - 1, near + 1).firstOrNull { it in content.indices && content[it].isLetterOrDigit() } ?: return null
        return Hit(slice.block, word)
    }

    /** The character nearest to [point] within the part of a paragraph on this page. */
    fun nearestCharacter(block: Int, point: Offset): Int? {
        val slice = page.slices.firstOrNull { it.block == block } ?: return null
        return layout.text(block).characterAt(point.x, point.y.coerceIn(slice.top + 1, slice.bottom - 1) - toText(slice))
    }

    /** The line edge at the start or end of what is [picked]: x, top and bottom. Null if on another page. */
    fun edge(picked: Picked, start: Boolean): Rect? {
        val slice = page.slices.firstOrNull { it.block == picked.block } ?: return null
        val text = layout.text(picked.block)
        val character = if (start) picked.highlighted.start else picked.highlighted.end - 1
        if (text.result.getLineForOffset(character) !in slice.first until slice.last) return null
        val box = text.box(character)
        val x = if (start) box.left else box.right
        return Rect(x, box.top, x, box.bottom).translate(0f, toText(slice))
    }

    /** Top and bottom of some words on this page. */
    fun extent(block: Int, words: Span): ClosedFloatingPointRange<Float>? {
        val slice = page.slices.firstOrNull { it.block == block } ?: return null
        val text = layout.text(block).result
        val first = text.getLineForOffset(words.start).coerceIn(slice.first, slice.last - 1)
        val last = text.getLineForOffset(words.end - 1).coerceIn(slice.first, slice.last - 1)
        return text.getLineTop(first) + toText(slice)..text.getLineBottom(last) + toText(slice)
    }

    fun describe() = page.slices.joinToString("\n") { slice ->
        when (val block = layout.book.blocks[slice.block]) {
            is PictureBlock -> "Picture"
            is TextBlock -> layout.text(slice.block).result.run { block.text.substring(getLineStart(slice.first), getLineEnd(slice.last - 1)) }
        }
    }
}

/** A book, one page at a time. */
@Composable
fun BookScreen(
    model: ReaderModel,
    look: ReadingLook,
    deck: String,
    downloading: Boolean,
    onAdd: () -> Unit,
    onChooseDeck: () -> Unit,
    onFix: (app.immersiontools.core.Fix) -> Unit,
    /** Null when immersion isn't logged. */
    onLog: (() -> Unit)?,
    /** How a word (its base form) is marked. */
    markOf: (String) -> WordState?,
    onMark: (String, WordState) -> Unit,
    onWords: () -> Unit,
    onSettings: () -> Unit,
    onBack: () -> Unit,
) {
    val open = model.open ?: return
    val picked by model.session.picked.collectAsState()
    var overlay by remember { mutableStateOf(Overlay.NONE) }
    BackHandler(overlay != Overlay.NONE) { overlay = if (overlay == Overlay.BARS) Overlay.NONE else Overlay.BARS }
    val narration by model.narrator.state.collectAsState()
    val stage = narration.stage
    /** The page on the screen, once it is laid out. */
    var page by remember { mutableStateOf<Page?>(null) }
    fun listenToPage() = page?.let(model::listenFrom) ?: model.listenFrom(model.position)
    BackHandler(stage != Stage.OFF && overlay == Overlay.NONE) {
        when (stage) {
            Stage.CHOOSING -> model.narrator.cancelChoosing()
            Stage.PLAYING -> model.narrator.pause()
            else -> model.narrator.stop()
        }
    }
    BackHandler(picked != null) { model.session.clear() }
    val view = LocalView.current
    DisposableEffect(view) {
        view.keepScreenOn = true
        onDispose { view.keepScreenOn = false }
    }

    AppTheme(isDarkPage(look)) {
        val white = look.color == PageColor.WHITE
        val paper = if (white) White else MaterialTheme.colorScheme.background
        val ink = if (white) Ink else MaterialTheme.colorScheme.onBackground
        Surface(Modifier.fillMaxSize(), color = paper, contentColor = ink) {
            BoxWithConstraints {
                val whole = maxHeight
                var panelHeight by remember { mutableIntStateOf(0) }
                var listenHeight by remember { mutableIntStateOf(0) }
                var promptHeight by remember { mutableIntStateOf(0) }
                val paused = stage == Stage.PAUSED && picked == null && overlay == Overlay.NONE
                var dragging by remember { mutableStateOf(false) } // then the panel makes way
                Pages(
                    model, open.book, look, open.info.language, picked, if (picked != null) panelHeight else if (paused) listenHeight else 0, ink,
                    barsOpen = overlay != Overlay.NONE,
                    covered = overlay == Overlay.CONTENTS || overlay == Overlay.SEARCH,
                    onBars = { overlay = if (overlay == Overlay.NONE) Overlay.BARS else Overlay.NONE },
                    onDragging = { dragging = it },
                    onPage = { page = it },
                )
                AnimatedVisibility(
                    picked != null && !dragging, Modifier.align(Alignment.BottomCenter),
                    enter = slideInVertically { it }, exit = slideOutVertically { it },
                ) {
                    val mining by model.session.mining.state.collectAsState()
                    // Keeps its last content while it slides away.
                    val shown = remember { mutableStateOf(picked to mining) }
                    if (picked != null) shown.value = picked to mining
                    shown.value.first?.let { now ->
                        TranslationPanel(
                            shown.value.second, now.whole, deck, downloading,
                            PanelActions(
                                { if (now.whole) model.session.pickWords() else model.session.pickSentence() },
                                { if (now.whole) model.session.mining.editTranslation(it) else model.session.mining.editGloss(it) },
                                onAdd, onChooseDeck, onFix,
                                { model.listenFrom(Position(now.block, now.highlighted.start)) },
                                model.session::clear,
                                markOf, onMark,
                            ),
                            whole,
                            open = picked != null,
                            Modifier.onSizeChanged { panelHeight = it.height },
                        )
                    }
                }
                AnimatedVisibility(paused, Modifier.align(Alignment.BottomCenter), enter = slideInVertically { it }, exit = slideOutVertically { it }) {
                    ListenPanel(model, narration, open.info.language, Modifier.heightIn(max = whole * 0.6f).onSizeChanged { listenHeight = it.height })
                }
                AnimatedVisibility(stage == Stage.CHOOSING, Modifier.align(Alignment.BottomCenter), enter = slideInVertically { it }, exit = slideOutVertically { it }) {
                    StartPrompt(::listenToPage, model.narrator::cancelChoosing, Modifier.onSizeChanged { promptHeight = it.height })
                }
                val below = when {
                    picked != null -> if (dragging) 0 else panelHeight
                    paused -> listenHeight
                    stage == Stage.CHOOSING -> promptHeight
                    else -> 0
                }
                PlayButton(stage == Stage.PLAYING, below, Modifier.align(Alignment.BottomEnd)) {
                    when (stage) {
                        Stage.PLAYING -> model.narrator.pause()
                        Stage.PAUSED -> model.resumeListening()
                        else -> listenToPage()
                    }
                }
                Bars(model, open, look, overlay, { overlay = it }, onLog, onWords, onSettings, onBack)
            }
        }
    }
}

/** In the corner of the page, in the colour of its text. A panel [below] it, in pixels, moves it up into the margin. */
@Composable
private fun PlayButton(playing: Boolean, below: Int, modifier: Modifier, onClick: () -> Unit) {
    val raised = below > 0
    val place = if (raised) Modifier.padding(bottom = with(LocalDensity.current) { below.toDp() }) else Modifier.safeBottom().padding(end = 4.dp)
    Box(
        modifier.then(place).size(if (raised) 36.dp else PLAY, PLAY).clickable(null, ripple(bounded = false, radius = 24.dp), role = Role.Button, onClick = onClick),
        if (raised) Alignment.CenterEnd else Alignment.Center,
    ) {
        Icon(painterResource(if (playing) R.drawable.ic_pause else R.drawable.ic_play), if (playing) "Pause" else "Play", Modifier.size(if (raised) 26.dp else 34.dp))
    }
}

@Composable
private fun Pages(
    model: ReaderModel, book: Book, look: ReadingLook, language: String, picked: Picked?, panelHeight: Int, ink: Color,
    barsOpen: Boolean, covered: Boolean, onBars: () -> Unit, onDragging: (Boolean) -> Unit, onPage: (Page) -> Unit,
) {
    val density = LocalDensity.current
    val fonts = LocalFontFamilyResolver.current
    // Not the keyboard's: it covers the page rather than laying it out again.
    BoxWithConstraints(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.systemBars.union(WindowInsets.displayCutout))) {
        val margin = with(density) { maxOf(MARGIN, (maxWidth - 680.dp) / 2).roundToPx() }
        val header = with(density) { HEADER.roundToPx() }
        val screenWidth = constraints.maxWidth
        val screenHeight = constraints.maxHeight
        val height = screenHeight - header - with(density) { FOOTER.roundToPx() }
        if (height <= 0 || screenWidth <= 2 * margin) return@BoxWithConstraints
        val layout = remember(book, look.textSize, look.serif, look.spacing, language, screenWidth, height, density, fonts) {
            BookLayout(book, look, language, screenWidth - 2 * margin, height, density, fonts)
        }
        val section = book.sectionOf(model.position.block)
        LaunchedEffect(layout, section) {
            for (near in listOf(section, section + 1, section - 1)) layout.prepare(near)
        }
        val spread = layout.around(model.position)
        val current = spread.current
        if (current == null) {
            CircularProgressIndicator(Modifier.align(Alignment.Center))
            return@BoxWithConstraints
        }

        val scope = rememberCoroutineScope()
        val turned = remember { Animatable(0f) }
        /** The highlight while one of its ends is dragged. */
        var dragged by remember { mutableStateOf<Picked?>(null) }
        val shown = dragged ?: picked
        val geometry = remember(layout, current) { PageGeometry(layout, current) }
        LaunchedEffect(current) { onPage(current) }
        val pages = book.pagesBetween(maxOf(model.position, current.start), current.end)
        LaunchedEffect(pages, covered) { model.showPages(pages.takeUnless { covered }) }
        val narration by model.narrator.state.collectAsState()
        val stage = narration.stage
        val spoken = narration.passage?.takeIf { stage == Stage.PLAYING || stage == Stage.PAUSED }

        // While the panel is open the page can be moved up, until its last line is above the panel.
        val caret = with(density) { CARET.toPx() }
        val bottomInset = WindowInsets.systemBars.union(WindowInsets.displayCutout).getBottom(density)
        val free = screenHeight + bottomInset - panelHeight - header - caret - with(density) { 10.dp.toPx() }
        val most = if (panelHeight == 0) 0f else maxOf(0f, current.slices.last().bottom - free)
        val lifted = remember(current) { Animatable(0f) }
        val shift = -lifted.value
        // Stays where the reader put it, unless the picked words would be out of sight.
        LaunchedEffect(lifted, picked, spoken, most) {
            val words = if (picked != null) geometry.extent(picked.block, picked.words) else spoken?.let { geometry.extent(it.block, it.highlighted) }
            val least = if (words == null || most == 0f) 0f else (words.endInclusive - free).coerceIn(0f, maxOf(0f, words.start))
            val highest = words?.start?.coerceIn(least, maxOf(least, most)) ?: most
            val to = lifted.value.coerceIn(least, highest)
            if (to != lifted.value) lifted.animateTo(to)
        }

        fun turn(forward: Boolean) {
            val to = (if (forward) spread.next else spread.previous) ?: return
            scope.launch {
                turned.animateTo(if (forward) -screenWidth.toFloat() else screenWidth.toFloat())
                model.goTo(to.start)
                turned.snapTo(0f)
            }
        }

        val latest by rememberUpdatedState(Gestures(
            onTap = tap@{ point ->
                val onPage = Offset(point.x - margin, point.y - header - shift)
                val hit = geometry.characterAt(onPage, with(density) { 8.dp.toPx() })
                when {
                    barsOpen -> onBars()
                    stage == Stage.PLAYING -> model.narrator.pause()
                    stage == Stage.CHOOSING -> if (hit != null) model.narrator.start(Position(hit.block, hit.offset))
                    hit != null -> model.session.tap(hit.block, hit.offset)
                    picked != null -> model.session.clear()
                    point.x < margin -> turn(false)
                    point.x > screenWidth - margin -> turn(true)
                    else -> onBars()
                }
            },
            caretAt = { point ->
                val centres = picked?.let { now ->
                    listOf(true, false).mapNotNull { start ->
                        geometry.edge(now, start)?.let { start to Offset(it.left + margin + (if (start) -caret else caret) / 3, it.bottom + header + shift + caret / 2) }
                    }
                }.orEmpty()
                centres.minByOrNull { (_, centre) -> (centre - point).getDistance() }
                    ?.takeIf { (_, centre) -> (centre - point).getDistance() < with(density) { CARET_REACH.toPx() } }?.first
            },
            onCaret = { start, moved ->
                picked?.let { from ->
                    val edge = geometry.edge(from, start)
                    val inside = if (start) 1f else -1f // just within the word at that end
                    edge?.let { geometry.nearestCharacter(from.block, Offset(it.left + inside, it.center.y) + moved) }
                        ?.let {
                            dragged = model.session.preview(from, start, it)
                            onDragging(true)
                        }
                }
            },
            onCaretDone = {
                dragged?.takeIf { it != picked }?.let(model.session::pick)
                dragged = null
                onDragging(false)
            },
            canScroll = most > 0f,
            onScroll = { delta -> scope.launch { lifted.snapTo((lifted.value - delta).coerceIn(0f, most)) } },
            onScrollDone = { velocity ->
                scope.launch {
                    lifted.updateBounds(0f, most)
                    try { lifted.animateDecay(-velocity, exponentialDecay()) } finally { lifted.updateBounds(null, null) }
                }
            },
            onSwipe = { delta ->
                val most = if (spread.previous == null) 0f else screenWidth.toFloat()
                val least = if (spread.next == null) 0f else -screenWidth.toFloat()
                scope.launch { turned.snapTo((turned.value + delta).coerceIn(least, most)) }
            },
            onSwipeDone = { velocity ->
                val far = turned.value + velocity * 0.15f
                when {
                    turned.value < 0 && far < -screenWidth / 3 -> turn(true)
                    turned.value > 0 && far > screenWidth / 3 -> turn(false)
                    else -> scope.launch { turned.animateTo(0f) }
                }
            },
        ))

        Box(
            Modifier.fillMaxSize().clipToBounds().testTag("page")
                .semantics {
                    contentDescription = geometry.describe()
                    customActions = listOf(
                        CustomAccessibilityAction("Next page") { turn(true); true },
                        CustomAccessibilityAction("Previous page") { turn(false); true },
                    )
                }
                .pointerInput(Unit) { readerGestures { latest } },
        ) {
            val colors = MaterialTheme.colorScheme
            for ((index, page) in listOf(-1 to spread.previous, 0 to current, 1 to spread.next)) {
                if (page == null || (index != 0 && turned.value == 0f)) continue
                PageView(
                    model, layout, page, ink, if (index == 0) shown else null,
                    if (shown != null) null else spoken?.let { Marked(it.block, it.highlighted) } ?: model.found?.let { Marked(it.block, it.span) }, colors.primaryContainer, colors.primary,
                    Modifier.fillMaxSize().graphicsLayer {
                        translationX = turned.value + index * screenWidth
                        translationY = if (index == 0) shift else 0f
                    }.padding(with(density) { margin.toDp() }, HEADER, with(density) { margin.toDp() }, 0.dp),
                )
            }
        }
        if (panelHeight == 0) {
            Row(
                // Beside the play button.
                Modifier.align(Alignment.BottomCenter).fillMaxWidth().padding(start = MARGIN, end = PLAY + 8.dp, top = 10.dp, bottom = 10.dp),
                Arrangement.spacedBy(16.dp),
            ) {
                val style = MaterialTheme.typography.labelMedium
                val faded = ink.copy(alpha = 0.65f)
                Text(book.chapterAt(current.slices.last().block)?.title.orEmpty(), Modifier.weight(1f), faded, style = style, maxLines = 1, overflow = TextOverflow.Ellipsis)
                Text("Page %,d · ".format(book.pageAt(model.position)) + percent(book.progress(current.end.takeIf { it.block < book.blocks.size } ?: Position(book.blocks.size - 1, book.blocks.last().length))), color = faded, style = style)
            }
        }
    }
}

private class Gestures(
    val onTap: (Offset) -> Unit,
    /** Which caret is at a point: true for the start, false for the end. */
    val caretAt: (Offset) -> Boolean?,
    /** A caret has moved this far since it was touched. */
    val onCaret: (start: Boolean, moved: Offset) -> Unit,
    val onCaretDone: () -> Unit,
    /** Whether part of the page is behind the panel, so that it moves up and down. */
    val canScroll: Boolean,
    val onScroll: (Float) -> Unit,
    val onScrollDone: (velocity: Float) -> Unit,
    val onSwipe: (Float) -> Unit,
    val onSwipeDone: (velocity: Float) -> Unit,
)

private suspend fun androidx.compose.ui.input.pointer.PointerInputScope.readerGestures(act: () -> Gestures) = awaitEachGesture {
    val down = awaitFirstDown()
    val caret = act().caretAt(down.position)
    if (caret != null) {
        var last = down.position
        var moved = false
        drag(down.id) {
            it.consume()
            last = it.position
            moved = moved || (last - down.position).getDistance() > viewConfiguration.touchSlop / 2
            if (moved) act().onCaret(caret, last - down.position)
        }
        if (moved) act().onCaretDone() else act().onTap(down.position)
        return@awaitEachGesture
    }
    val velocity = VelocityTracker()
    velocity.addPointerInputChange(down)
    var scrolling = false
    val swipe = if (act().canScroll) {
        act().onScroll(0f) // a touch stops a page that is still moving
        awaitTouchSlopOrCancellation(down.id) { change, over ->
            change.consume()
            velocity.addPointerInputChange(change)
            scrolling = abs(over.y) > abs(over.x)
            if (scrolling) act().onScroll(over.y) else act().onSwipe(over.x)
        }
    } else awaitHorizontalTouchSlopOrCancellation(down.id) { change, over ->
        change.consume()
        velocity.addPointerInputChange(change)
        act().onSwipe(over)
    }
    if (swipe == null) {
        val end = currentEvent.changes.firstOrNull { it.id == down.id } ?: return@awaitEachGesture
        if (!end.pressed && !end.isConsumed && (end.position - down.position).getDistance() < viewConfiguration.touchSlop) act().onTap(down.position)
        return@awaitEachGesture
    }
    if (scrolling) {
        drag(swipe.id) {
            velocity.addPointerInputChange(it)
            act().onScroll(it.position.y - it.previousPosition.y)
            it.consume()
        }
        act().onScrollDone(velocity.calculateVelocity().y)
        return@awaitEachGesture
    }
    horizontalDrag(swipe.id) {
        velocity.addPointerInputChange(it)
        act().onSwipe(it.position.x - it.previousPosition.x)
        it.consume()
    }
    act().onSwipeDone(velocity.calculateVelocity().x)
}

/** Words to show without carets: found, or being read aloud. */
private class Marked(val block: Int, val span: Span)

@Composable
private fun PageView(
    model: ReaderModel, layout: BookLayout, page: Page, ink: Color, picked: Picked?, marked: Marked?, marker: Color, caret: Color, modifier: Modifier,
) {
    val pictures = remember(layout, page) { mutableStateMapOf<Int, Bitmap>() }
    LaunchedEffect(layout, page) {
        for (slice in page.slices) {
            val block = layout.book.blocks[slice.block] as? PictureBlock ?: continue
            val file = model.picture(block.name) ?: continue
            withContext(Dispatchers.IO) { loadPicture(file, layout.width) }?.let { pictures[slice.block] = it }
        }
    }
    val geometry = remember(layout, page) { PageGeometry(layout, page) }
    Canvas(modifier) {
        for (slice in page.slices) when (val block = layout.book.blocks[slice.block]) {
            is PictureBlock -> pictures[slice.block]?.let { picture ->
                val (width, height) = layout.size(block)
                drawImage(
                    picture.asImageBitmap(),
                    dstOffset = IntOffset(((layout.width - width) / 2).roundToInt(), slice.top.roundToInt()),
                    dstSize = IntSize(width.roundToInt(), height.roundToInt()),
                )
            }
            is TextBlock -> {
                val text = layout.text(slice.block)
                clipRect(-size.width, slice.top, size.width * 2, slice.bottom) {
                    translate(0f, geometry.toText(slice)) {
                        val span = picked?.takeIf { it.block == slice.block }?.highlighted ?: marked?.takeIf { it.block == slice.block }?.span
                        if (span != null) for (box in text.boxes(span.start, span.end)) drawRect(marker, box.topLeft, box.size)
                        drawText(text.result, ink)
                    }
                }
            }
        }
        if (picked != null) for (start in listOf(true, false)) geometry.edge(picked, start)?.let { drawCaret(it, start, caret) }
    }
}

/** A caret under one end of the highlight, with a line up along the text. */
private fun DrawScope.drawCaret(edge: Rect, start: Boolean, color: Color) {
    val size = CARET.toPx()
    val x = edge.left
    drawRect(color, Offset(x - 1.dp.toPx(), edge.top), Size(2.dp.toPx(), edge.height))
    val side = if (start) -1 else 1
    drawPath(
        Path().apply {
            moveTo(x, edge.bottom - 1)
            lineTo(x + side * size, edge.bottom + size * 0.9f)
            lineTo(x - side * size * 0.35f, edge.bottom + size * 0.9f)
            close()
        },
        color,
    )
}

// ---- bars ---------------------------------------------------------------------------

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun androidx.compose.foundation.layout.BoxScope.Bars(
    model: ReaderModel, open: OpenBook, look: ReadingLook, overlay: Overlay, onOverlay: (Overlay) -> Unit, onLog: (() -> Unit)?, onWords: () -> Unit, onSettings: () -> Unit, onBack: () -> Unit,
) {
    val book = open.book
    val search = rememberSaveable(open.info.id, saver = SearchState.Saver) { SearchState() }
    AnimatedVisibility(overlay in WITH_BARS, Modifier.align(Alignment.TopCenter), enter = slideInVertically { -it }, exit = slideOutVertically { -it }) {
        Surface(Modifier.fillMaxWidth(), shadowElevation = 8.dp) {
            Column(Modifier.safeTop()) {
                TopBar(onBack) {
                    Text(open.info.title, Modifier.weight(1f).padding(start = 4.dp, end = 16.dp), style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
                }
                FlowRow(Modifier.fillMaxWidth().padding(start = 4.dp, end = 4.dp, bottom = 4.dp), if (onLog == null) Arrangement.End else Arrangement.SpaceBetween, Arrangement.Center) {
                    if (onLog != null) FilledTonalButton(onLog, Modifier.padding(start = 8.dp), contentPadding = PaddingValues(start = 12.dp, end = 16.dp)) {
                        Icon(painterResource(R.drawable.ic_log), null, Modifier.padding(end = 6.dp).size(20.dp))
                        Text("Log immersion", maxLines = 1)
                    }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        if (book.contents.isNotEmpty()) ActionIcon(R.drawable.ic_list, "Contents", { onOverlay(Overlay.CONTENTS) })
                        TextButton(
                            { onOverlay(if (overlay == Overlay.LOOK) Overlay.BARS else Overlay.LOOK) },
                            Modifier.widthIn(max = 48.dp).semantics { contentDescription = "Text and page" }, contentPadding = PaddingValues(0.dp),
                        ) {
                            Text("Aa", style = MaterialTheme.typography.titleLarge)
                        }
                        ActionIcon(R.drawable.ic_words, "Words of this book", onWords)
                        ActionIcon(R.drawable.ic_search, "Search", { onOverlay(Overlay.SEARCH) })
                        ActionIcon(R.drawable.ic_settings, "Settings", onSettings)
                    }
                }
            }
        }
    }
    AnimatedVisibility(overlay in WITH_BARS, Modifier.align(Alignment.BottomCenter), enter = slideInVertically { it }, exit = slideOutVertically { it }) {
        Surface(Modifier.fillMaxWidth().pointerInput(Unit) {}, shadowElevation = 12.dp) {
            Column(Modifier.safeBottom().imePadding().padding(horizontal = 20.dp, vertical = 12.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                if (overlay == Overlay.LOOK) LookOptions(look, open.info.language, model::setLook, model::setLanguage)
                else if (overlay == Overlay.PAGE) PageField(book, model.position) {
                    model.goTo(book.startOf(it))
                    onOverlay(Overlay.NONE)
                }
                else ProgressSlider(book, model.position, model::goTo) { onOverlay(Overlay.PAGE) }
            }
        }
    }
    if (overlay == Overlay.SEARCH) SearchScreen(book, search, { onOverlay(Overlay.BARS) }) {
        model.goTo(it)
        onOverlay(Overlay.NONE)
    }
    if (overlay == Overlay.CONTENTS) {
        Surface(Modifier.fillMaxSize()) {
            Column(Modifier.windowInsetsPadding(WindowInsets.safeDrawing.only(WindowInsetsSides.Vertical + WindowInsetsSides.Horizontal))) {
                TopBar({ onOverlay(Overlay.BARS) }) { Text("Contents", Modifier.padding(start = 8.dp), style = MaterialTheme.typography.titleLarge) }
                val here = book.contents.indexOf(book.chapterAt(model.position.block))
                LazyColumn(state = rememberLazyListState(maxOf(0, here - 3))) {
                    itemsIndexed(book.contents) { index, entry ->
                        Text(
                            entry.title,
                            Modifier.fillMaxWidth().clickable { model.goTo(Position(entry.block)); onOverlay(Overlay.NONE) }.heightIn(min = 48.dp)
                                .padding(start = 20.dp + 20.dp * minOf(entry.depth, 4), end = 20.dp, top = 12.dp, bottom = 12.dp),
                            if (index == here) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                            style = MaterialTheme.typography.bodyLarge,
                            fontWeight = if (index == here) FontWeight.SemiBold else null,
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun ProgressSlider(book: Book, position: Position, onGo: (Position) -> Unit, onChoosePage: () -> Unit) {
    var sliding by remember { mutableStateOf<Float?>(null) }
    val shown = sliding ?: book.progress(position)
    val place = book.positionAt((shown * book.length).roundToInt())
    Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp), Alignment.CenterVertically) {
        Text(book.chapterAt(place.block)?.title.orEmpty(), Modifier.weight(1f), style = MaterialTheme.typography.bodyMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Text(percent(shown), style = MaterialTheme.typography.bodyMedium)
        OutlinedButton(onChoosePage, Modifier.semantics { onClick("Go to a page", null) }) {
            Text("Page %,d of %,d".format(book.pageAt(place), book.pageCount))
        }
    }
    Slider(
        shown, { sliding = it },
        Modifier.semantics { contentDescription = "Place in the book" },
        onValueChangeFinished = {
            sliding?.let { onGo(book.positionAt((it * book.length).roundToInt())) }
            sliding = null
        },
    )
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LookOptions(look: ReadingLook, language: String, onLook: (ReadingLook) -> Unit, onLanguage: (String) -> Unit) {
    @Composable
    fun <T> Choices(title: String, options: List<T>, chosen: T, label: (T) -> String, onChoose: (T) -> Unit) {
        Text(title, Modifier.fillMaxWidth().padding(top = 8.dp), MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.labelLarge)
        FlowRow(Modifier.fillMaxWidth(), Arrangement.spacedBy(8.dp)) {
            for (option in options) FilterChip(option == chosen, { onChoose(option) }, { Text(label(option)) })
        }
    }
    Row(Modifier.fillMaxWidth(), Arrangement.spacedBy(12.dp), Alignment.CenterVertically) {
        Text("Text size", Modifier.weight(1f), MaterialTheme.colorScheme.onSurfaceVariant, style = MaterialTheme.typography.labelLarge)
        OutlinedButton({ onLook(look.copy(textSize = look.textSize - 1)) }, Modifier.semantics { contentDescription = "Smaller text" }, enabled = look.textSize > ReadingLook.SIZES.first) { Text("A−") }
        Text("${look.textSize}", style = MaterialTheme.typography.titleMedium)
        OutlinedButton({ onLook(look.copy(textSize = look.textSize + 1)) }, Modifier.semantics { contentDescription = "Larger text" }, enabled = look.textSize < ReadingLook.SIZES.last) { Text("A+") }
    }
    Choices("Font", listOf(true, false), look.serif, { if (it) "Serif" else "Sans" }) { onLook(look.copy(serif = it)) }
    Choices("Line spacing", Spacing.entries, look.spacing, { it.label }) { onLook(look.copy(spacing = it)) }
    Choices("Page", PageColor.entries, look.color, { it.label }) { onLook(look.copy(color = it)) }
    Choices("Book language", LANGUAGES, language, ::languageName, onLanguage)
}
