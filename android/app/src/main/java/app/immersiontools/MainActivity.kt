package app.immersiontools

import android.graphics.Color
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.SystemBarStyle
import androidx.activity.compose.BackHandler
import androidx.activity.compose.LocalActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts.OpenDocument
import androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia
import androidx.activity.viewModels
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.core.view.WindowCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix

class MainActivity : ComponentActivity() {
    private val model: MinerViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(navigationBarStyle = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT))
        setContent { AppTheme { App(model) } }
    }
}

private enum class Screen { HOME, CAMERA, PHOTO, TEXT, LIBRARY, BOOK, SETTINGS }

private enum class Mode { HOME, PHOTO, READ }

private enum class DeckChoice { CHANGE, THEN_ADD }

/** Some file managers don't know what an EPUB is. */
private val BOOK_TYPES = arrayOf("application/pdf", "application/epub+zip", "application/octet-stream")

/** Decides which screen is shown. Back goes settings > text > photo > camera > home, or book > library > home. */
@Composable
fun App(model: MinerViewModel) {
    val language by model.language.collectAsState()
    val photo by model.photo.collectAsState()
    val mining by model.session.state.collectAsState()
    val downloading by model.downloading.collectAsState()
    val anki by model.anki.collectAsState()
    val reader = model.reader
    val look by reader.look.collectAsState(ReadingLook())
    var mode by rememberSaveable { mutableStateOf(Mode.HOME) }
    val reading = mode == Mode.READ && reader.open != null
    /** What cards are made of now, and in which language. */
    val session = if (reading) reader.session.mining else model.session
    val cardLanguage = reader.open?.takeIf { reading }?.info?.language ?: language
    val target by remember(cardLanguage) { model.target(cardLanguage) }.collectAsState(CardTarget())
    var inSettings by rememberSaveable { mutableStateOf(false) }
    var settingsLanguage by rememberSaveable { mutableStateOf(language) }
    var choosingDeck by rememberSaveable { mutableStateOf<DeckChoice?>(null) }

    val ankiPermission = rememberPermission(ANKI_PERMISSION) { granted ->
        model.refreshAnki()
        if (granted && !inSettings && choosingDeck == null) session.addCard()
    }
    val gallery = rememberLauncherForActivityResult(PickVisualMedia()) { it?.let(model::openFromGallery) }
    fun openGallery() = gallery.launch(PickVisualMediaRequest(PickVisualMedia.ImageOnly))
    val files = rememberLauncherForActivityResult(OpenDocument()) { it?.let(reader::add) }
    fun openSettings() {
        settingsLanguage = cardLanguage
        inSettings = true
    }
    fun add() {
        if (target.deck.isEmpty()) choosingDeck = DeckChoice.THEN_ADD else session.addCard()
    }
    fun fix(what: Fix) = when (what) {
        Fix.GRANT_PERMISSION -> ankiPermission.ask()
        Fix.CHOOSE_DECK -> choosingDeck = DeckChoice.THEN_ADD
        Fix.OPEN_SETTINGS -> openSettings()
        Fix.NONE -> Unit
    }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { model.refreshAnki() } // it may have been set up meanwhile

    val screen = when {
        inSettings -> Screen.SETTINGS
        mode == Mode.HOME -> Screen.HOME
        reading -> Screen.BOOK
        mode == Mode.READ -> Screen.LIBRARY
        photo.photo == null -> Screen.CAMERA
        photo.showingText -> Screen.TEXT
        else -> Screen.PHOTO
    }
    val activity = LocalActivity.current
    val darkIcons = when (screen) {
        Screen.CAMERA -> false // always black
        Screen.BOOK -> !isDarkPage(look)
        else -> !isSystemInDarkTheme()
    }
    LaunchedEffect(darkIcons) {
        activity?.window?.let {
            WindowCompat.getInsetsController(it, it.decorView).apply {
                isAppearanceLightStatusBars = darkIcons
                isAppearanceLightNavigationBars = darkIcons
            }
        }
    }
    fun back() = when (screen) {
        Screen.HOME -> Unit
        Screen.SETTINGS -> inSettings = false
        Screen.TEXT -> model.showText(false)
        Screen.PHOTO -> model.closePhoto()
        Screen.BOOK -> reader.close()
        Screen.CAMERA, Screen.LIBRARY -> {
            model.closePhoto()
            reader.cancel()
            reader.problem = null
            mode = Mode.HOME
        }
    }
    BackHandler(screen != Screen.HOME) { back() }

    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        AnimatedContent(screen, transitionSpec = { fadeIn() togetherWith fadeOut() }, label = "screen") { shown ->
            when (shown) {
                Screen.HOME -> HomeScreen(
                    language, reader.books.firstOrNull(), model::setLanguage,
                    onContinue = { reader.open(it); mode = Mode.READ },
                    onPhoto = { mode = Mode.PHOTO },
                    onRead = { mode = Mode.READ },
                    onSettings = ::openSettings,
                    modifier = Modifier.safeDrawingPadding(),
                )
                Screen.LIBRARY -> LibraryScreen(
                    reader.books, reader.loading, reader.problem, reader::open,
                    onAdd = { files.launch(BOOK_TYPES) },
                    reader::remove, reader::cancel, ::openSettings, ::back, Modifier.safeDrawingPadding(),
                )
                Screen.BOOK -> BookScreen(
                    reader, look, target.deck, downloading, ::add, { choosingDeck = DeckChoice.CHANGE }, ::fix, ::openSettings, ::back,
                )
                Screen.CAMERA -> CameraScreen(
                    language, photo.error, photo.reading, model::setLanguage, { uri, fast -> model.open(uri, fast) }, ::openGallery, ::openSettings, ::back
                )
                Screen.PHOTO -> PhotoScreen(
                    photo, mining.line, language, model::setLanguage,
                    onTapWord = { model.pickSentence(it) },
                    onDragWords = { first, last -> model.pickWords(first, last) },
                    onReopen = { model.showText(true) },
                    onClear = model::unpick,
                    onRetake = model::closePhoto,
                    onGallery = ::openGallery,
                    onSettings = ::openSettings,
                    modifier = Modifier.safeDrawingPadding(),
                )
                Screen.TEXT -> TextPage(
                    mining, target.deck, downloading,
                    TextActions(
                        model.session::tap, model.session::extend, model.session::selectWords, model.session::clearSelection,
                        editLine = { model.session.setLine(it, mining.language) },
                        model.session::editTranslation, model.session::editGloss,
                        add = ::add,
                        chooseDeck = { choosingDeck = DeckChoice.CHANGE },
                        fix = ::fix,
                    ),
                    Modifier.safeDrawingPadding(),
                ) {
                    val bitmap = photo.photo
                    val page = photo.page
                    val picked = photo.picked
                    if (bitmap != null && page != null && picked != null) {
                        PhotoStrip(bitmap, page, picked, { model.showText(false) })
                    }
                }
                Screen.SETTINGS -> {
                    val shownTarget by remember(settingsLanguage) { model.target(settingsLanguage) }.collectAsState(CardTarget())
                    val fastGallery by model.fastGallery.collectAsState(false)
                    SettingsScreen(
                        settingsLanguage, shownTarget, anki, fastGallery, { settingsLanguage = it }, model::setFastGallery,
                        { model.saveTarget(settingsLanguage, it) }, ankiPermission::ask, { inSettings = false },
                        Modifier.safeDrawingPadding(),
                    )
                }
            }
        }
    }
    choosingDeck?.let { choice ->
        DeckDialog(
            cardLanguage, target.deck, anki,
            onDeck = {
                choosingDeck = null
                model.chooseDeck(cardLanguage, it, session.takeIf { choice == DeckChoice.THEN_ADD })
            },
            onAllow = ankiPermission::ask,
            onDismiss = { choosingDeck = null },
        )
    }
}
