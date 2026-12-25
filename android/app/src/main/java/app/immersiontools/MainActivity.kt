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

private enum class Screen { CAMERA, PHOTO, TEXT, SETTINGS }

private enum class DeckChoice { CHANGE, THEN_ADD }

/** Decides which screen is shown. Back goes settings > text > photo > camera. */
@Composable
fun App(model: MinerViewModel) {
    val language by model.language.collectAsState()
    val photo by model.photo.collectAsState()
    val mining by model.session.state.collectAsState()
    val downloading by model.downloading.collectAsState()
    val anki by model.anki.collectAsState()
    val target by remember(language) { model.target(language) }.collectAsState(CardTarget())
    var inSettings by rememberSaveable { mutableStateOf(false) }
    var settingsLanguage by rememberSaveable { mutableStateOf(language) }
    var choosingDeck by rememberSaveable { mutableStateOf<DeckChoice?>(null) }

    val ankiPermission = rememberPermission(ANKI_PERMISSION) { granted ->
        model.refreshAnki()
        if (granted && !inSettings && choosingDeck == null) model.session.addCard()
    }
    val gallery = rememberLauncherForActivityResult(PickVisualMedia()) { it?.let(model::openFromGallery) }
    fun openGallery() = gallery.launch(PickVisualMediaRequest(PickVisualMedia.ImageOnly))
    fun openSettings() {
        settingsLanguage = language
        inSettings = true
    }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { model.refreshAnki() } // it may have been set up meanwhile

    val screen = when {
        inSettings -> Screen.SETTINGS
        photo.photo == null -> Screen.CAMERA
        photo.showingText -> Screen.TEXT
        else -> Screen.PHOTO
    }
    val activity = LocalActivity.current
    val darkIcons = screen != Screen.CAMERA && !isSystemInDarkTheme() // the camera is always black
    LaunchedEffect(darkIcons) {
        activity?.window?.let {
            WindowCompat.getInsetsController(it, it.decorView).apply {
                isAppearanceLightStatusBars = darkIcons
                isAppearanceLightNavigationBars = darkIcons
            }
        }
    }
    BackHandler(screen != Screen.CAMERA) {
        when (screen) {
            Screen.SETTINGS -> inSettings = false
            Screen.TEXT -> model.showText(false)
            else -> model.closePhoto()
        }
    }

    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
        AnimatedContent(screen, transitionSpec = { fadeIn() togetherWith fadeOut() }, label = "screen") { shown ->
            when (shown) {
                Screen.CAMERA -> CameraScreen(
                    language, photo.error, photo.reading, model::setLanguage, { uri, fast -> model.open(uri, fast) }, ::openGallery, ::openSettings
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
                        add = { if (target.deck.isEmpty()) choosingDeck = DeckChoice.THEN_ADD else model.session.addCard() },
                        chooseDeck = { choosingDeck = DeckChoice.CHANGE },
                        fix = {
                            when (it) {
                                Fix.GRANT_PERMISSION -> ankiPermission.ask()
                                Fix.CHOOSE_DECK -> choosingDeck = DeckChoice.THEN_ADD
                                Fix.OPEN_SETTINGS -> openSettings()
                                Fix.NONE -> Unit
                            }
                        },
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
            language, target.deck, anki,
            onDeck = {
                choosingDeck = null
                model.chooseDeck(language, it, thenAdd = choice == DeckChoice.THEN_ADD)
            },
            onAllow = ankiPermission::ask,
            onDismiss = { choosingDeck = null },
        )
    }
}
