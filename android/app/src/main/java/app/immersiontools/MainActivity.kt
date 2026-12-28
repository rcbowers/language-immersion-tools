package app.immersiontools

import androidx.activity.result.contract.ActivityResultContracts.CreateDocument
import androidx.compose.material3.SnackbarResult
import app.immersiontools.core.languageName
import app.immersiontools.core.ENGLISH
import android.content.Intent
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
import androidx.activity.result.contract.ActivityResultContracts.OpenDocumentTree
import androidx.activity.result.contract.ActivityResultContracts.PickVisualMedia
import androidx.activity.viewModels
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Snackbar
import androidx.compose.material3.SnackbarDuration
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Surface
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.core.view.WindowCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix
import app.immersiontools.core.log.Material
import app.immersiontools.core.log.Place

class MainActivity : ComponentActivity() {
    private val model: MinerViewModel by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge(navigationBarStyle = SystemBarStyle.auto(Color.TRANSPARENT, Color.TRANSPARENT))
        if (savedInstanceState == null) sharedIn(intent)?.let { model.shared = it } // not again after rotating
        setContent { AppTheme { App(model) } }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        sharedIn(intent)?.let { model.shared = it }
    }
}

private enum class Screen { SETUP, HOME, CAMERA, PHOTO, TEXT, LIBRARY, BOOK, LOG, WORDS, SETTINGS }

private enum class Mode { HOME, PHOTO, READ, TEXT }

private enum class DeckChoice { CHANGE, THEN_ADD }

private val MARK_TYPES = arrayOf("text/*", "application/csv", "application/vnd.ms-excel", "application/octet-stream")

/** Some file managers don't know what an EPUB is. */
private val BOOK_TYPES = arrayOf("application/pdf", "application/epub+zip", "application/octet-stream")

/** Decides which screen is shown. Back goes settings > log > where it was opened; text > photo > camera > home, or book > library > home. */
@Composable
fun App(model: MinerViewModel) {
    val needsSetup by model.needsSetup.collectAsState()
    needsSetup?.let { Main(model, it) } ?: Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {}
}

@Composable
private fun Main(model: MinerViewModel, needsSetup: Boolean) {
    val language by model.language.collectAsState()
    val photo by model.photo.collectAsState()
    val mining by model.session.state.collectAsState()
    val downloading by model.downloading.collectAsState()
    val anki by model.anki.collectAsState()
    val reader = model.reader
    val immersion = model.immersion
    val words = model.words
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

    val options by immersion.options.collectAsState(null)
    val spoken by model.spoken.collectAsState(ENGLISH)
    val logging = options?.enabled == true
    val waitingCards by model.waitingCards.collectAsState()
    var showingWaiting by rememberSaveable { mutableStateOf(false) }
    val context = LocalContext.current

    /** The book on the screen, to go on with it after Android has closed the app. */
    var openBook by rememberSaveable { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { openBook?.let { if (reader.open == null && reader.loading == null) reader.reopen(it) } }
    LaunchedEffect(reader.open?.info?.id, reader.loading == null) { if (reader.loading == null) openBook = reader.open?.info?.id }

    val ankiPermission = rememberPermission(ANKI_PERMISSION) { model.refreshAnki() } // which also sends the waiting cards
    val gallery = rememberLauncherForActivityResult(PickVisualMedia()) { it?.let(model::openFromGallery) }
    fun openGallery() = gallery.launch(PickVisualMediaRequest(PickVisualMedia.ImageOnly))
    val files = rememberLauncherForActivityResult(OpenDocument()) { it?.let(reader::add) }
    fun openSettings() {
        settingsLanguage = cardLanguage
        inSettings = true
    }
    fun add() {
        // Without AnkiDroid there are no decks to choose from; the card waits for both.
        if (target.deck.isEmpty() && anki !is AnkiLookup.Problem) choosingDeck = DeckChoice.THEN_ADD else session.addCard()
    }
    fun fix(what: Fix) = when (what) {
        Fix.GRANT_PERMISSION -> ankiPermission.ask()
        Fix.CHOOSE_DECK -> choosingDeck = DeckChoice.THEN_ADD
        Fix.OPEN_SETTINGS -> openSettings()
        Fix.INSTALL_ANKI, Fix.OPEN_ANKI -> openAnkiDroid(context)
        Fix.NONE -> Unit
    }
    fun fixCards(what: Fix) {
        if (what != Fix.OPEN_SETTINGS && what != Fix.CHOOSE_DECK) return fix(what)
        settingsLanguage = words.shown?.language ?: cardLanguage
        inSettings = true
    }
    fun openLog() {
        immersion.openLog(cardLanguage)
    }
    val vaultFolder = rememberLauncherForActivityResult(OpenDocumentTree()) { it?.let(immersion::chooseFolder) }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { model.refreshAnki(); immersion.checkVault() } // they may have changed meanwhile

    LaunchedEffect(model.shared, needsSetup) {
        val shared = model.shared?.takeIf { !needsSetup } ?: return@LaunchedEffect
        model.shared = null
        inSettings = false
        immersion.closeLog()
        words.close()
        if (shared !is Shared.Photo) model.closePhoto()
        reader.close()
        mode = when (shared) {
            is Shared.Text -> if (model.openText(shared.text)) Mode.TEXT else Mode.HOME
            is Shared.Photo -> Mode.PHOTO.also { model.openFromGallery(shared.uri) }
            is Shared.Book -> Mode.READ.also { reader.add(shared.uri) }
        }
    }
    // The text isn't kept when Android closes the app.
    LaunchedEffect(Unit) { if (mode == Mode.TEXT && mining.line.isEmpty()) mode = Mode.HOME }

    val screen = when {
        needsSetup -> Screen.SETUP
        inSettings -> Screen.SETTINGS
        immersion.log != null -> Screen.LOG
        words.shown != null -> Screen.WORDS
        mode == Mode.HOME -> Screen.HOME
        mode == Mode.TEXT -> Screen.TEXT
        reading -> Screen.BOOK
        mode == Mode.READ -> Screen.LIBRARY
        photo.photo == null -> Screen.CAMERA
        photo.showingText -> Screen.TEXT
        else -> Screen.PHOTO
    }
    val activity = LocalActivity.current
    LifecycleEventEffect(Lifecycle.Event.ON_START) { immersion.appShown() }
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) { immersion.appHidden(rotating = activity?.isChangingConfigurations == true) }
    val place = when (screen) {
        Screen.BOOK -> reader.place
        Screen.CAMERA, Screen.PHOTO, Screen.TEXT -> Place(language, Material.PHOTOS).takeIf { mode != Mode.TEXT }
        else -> null
    } ?: Place(language)
    LaunchedEffect(place) { immersion.tracker.goTo(place) }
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
    // The deck or the permission may have changed.
    LaunchedEffect(anki, inSettings) { if (!inSettings) words.shown?.let { words.readCards(it.language, onlyIfOld = true) } }
    fun back() = when (screen) {
        Screen.SETUP, Screen.HOME -> Unit
        Screen.SETTINGS -> {
            inSettings = false
            immersion.refreshLog()
        }
        Screen.LOG -> immersion.closeLog()
        Screen.WORDS -> words.close()
        Screen.TEXT -> if (mode == Mode.TEXT) {
            model.closePhoto()
            mode = Mode.HOME
        } else model.showText(false)
        Screen.PHOTO -> model.closePhoto()
        Screen.BOOK -> reader.close()
        Screen.CAMERA, Screen.LIBRARY -> {
            model.closePhoto()
            reader.cancel()
            reader.problem = null
            mode = Mode.HOME
        }
    }
    BackHandler(screen != Screen.HOME && screen != Screen.SETUP) { back() }

    val messages = remember { SnackbarHostState() }
    LaunchedEffect(immersion.message) {
        immersion.message?.let {
            messages.showSnackbar(it, duration = SnackbarDuration.Long)
            immersion.message = null
        }
    }
    LaunchedEffect(model.message) {
        model.message?.let {
            messages.showSnackbar(it, duration = SnackbarDuration.Long)
            model.message = null
        }
    }

    LaunchedEffect(words.message) {
        words.message?.let {
            val answer = messages.showSnackbar(it, "Undo".takeIf { words.undoable }, duration = SnackbarDuration.Short)
            if (answer == SnackbarResult.ActionPerformed) words.undo()
            words.message = null
        }
    }
    val markFile = rememberLauncherForActivityResult(OpenDocument()) { uri -> uri?.let { words.import(words.shown?.language ?: cardLanguage, it) } }
    val saveMarks = rememberLauncherForActivityResult(CreateDocument("text/csv")) { uri -> uri?.let { words.export(words.shown?.language ?: cardLanguage, it) } }

    CompositionLocalProvider(LocalOnTouch provides immersion.tracker::touch) {
        Surface(Modifier.fillMaxSize().noticeTouches(), color = MaterialTheme.colorScheme.background) {
            Box {
                AnimatedContent(screen, transitionSpec = { fadeIn() togetherWith fadeOut() }, label = "screen") { shown ->
                    when (shown) {
                        Screen.SETUP -> SetupScreen(
                            language, spoken, target, anki, model::setLanguage, model::setSpoken, { model.saveTarget(language, it) }, ::fix, model::finishSetup, Modifier.safeDrawingPadding(),
                        )
                        Screen.HOME -> HomeScreen(
                            language, reader.books.firstOrNull(), waitingCards.size, logging, immersion.waiting.collectAsState(null).value, model::setLanguage,
                            onContinue = { reader.open(it); mode = Mode.READ },
                            onPhoto = { mode = Mode.PHOTO },
                            onRead = { mode = Mode.READ },
                            onWaiting = { showingWaiting = true },
                            onLog = ::openLog,
                            onSettings = ::openSettings,
                            modifier = Modifier.safeDrawingPadding(),
                        )
                        Screen.LIBRARY -> LibraryScreen(
                            reader.books, words.percents, reader.loading, reader.problem, reader::open,
                            onAdd = { files.launch(BOOK_TYPES) },
                            reader::remove, words::open, reader::cancel, ::openSettings, ::back, Modifier.safeDrawingPadding(),
                        )
                        Screen.BOOK -> BookScreen(
                            reader, look, target.deck, downloading, ::add, { choosingDeck = DeckChoice.CHANGE }, ::fix, if (logging) ::openLog else null,
                            { words.marks[cardLanguage]?.get(it) }, { base, state -> words.markQuietly(cardLanguage, base, state) },
                            { reader.narrator.pause(); reader.open?.info?.let(words::open) }, ::openSettings, ::back,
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
                            if (mode == Mode.TEXT) MainBar(language, model::setLanguage, ::openSettings, ::back)
                            val bitmap = photo.photo
                            val page = photo.page
                            val picked = photo.picked
                            if (bitmap != null && page != null && picked != null) {
                                PhotoStrip(bitmap, page, picked, { model.showText(false) })
                            }
                        }
                        Screen.LOG -> LogScreen(
                            immersion, onChooseFolder = { vaultFolder.launch(null) },
                            onSettings = {
                                settingsLanguage = immersion.log?.shown?.language ?: cardLanguage
                                inSettings = true
                            },
                            ::back, Modifier.safeDrawingPadding(),
                        )
                        Screen.WORDS -> WordsScreen(
                            words, anki, ::fixCards, onImport = { markFile.launch(MARK_TYPES) },
                            onExport = { saveMarks.launch("My ${languageName(words.shown?.language ?: cardLanguage)} words.csv") },
                            ::back, Modifier.safeDrawingPadding(),
                        )
                        Screen.SETTINGS -> {
                            val shownTarget by remember(settingsLanguage) { model.target(settingsLanguage) }.collectAsState(CardTarget())
                            val fastGallery by model.fastGallery.collectAsState(false)
                            SettingsScreen(
                                settingsLanguage, spoken, shownTarget, anki, fastGallery, { settingsLanguage = it }, model::setSpoken, model::setFastGallery,
                                { model.saveTarget(settingsLanguage, it) }, ::fix, ::back,
                                Modifier.safeDrawingPadding(),
                            ) { LogSettings(immersion, settingsLanguage, onChooseFolder = { vaultFolder.launch(null) }) }
                        }
                    }
                }
                SnackbarHost(messages, Modifier.align(Alignment.BottomCenter).safeBottom()) {
                    Snackbar(it, containerColor = MaterialTheme.colorScheme.onSurface, contentColor = MaterialTheme.colorScheme.surface)
                }
            }
        }
        if (showingWaiting && waitingCards.isNotEmpty()) WaitingDialog(
            waitingCards, anki, ::fix, { model.sendWaiting(tell = true) }, model::removeWaiting, { showingWaiting = false },
        )
        choosingDeck?.let { choice ->
            DeckDialog(
                cardLanguage, target.deck, anki,
                onDeck = {
                    choosingDeck = null
                    model.chooseDeck(cardLanguage, it, session.takeIf { choice == DeckChoice.THEN_ADD })
                },
                onFix = ::fix,
                onDismiss = { choosingDeck = null },
            )
        }
    }
}
