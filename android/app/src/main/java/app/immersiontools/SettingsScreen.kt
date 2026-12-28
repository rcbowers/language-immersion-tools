package app.immersiontools

import androidx.compose.ui.platform.LocalContext
import app.immersiontools.core.translationLanguage
import app.immersiontools.core.LANGUAGES
import app.immersiontools.core.languageName
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.ExposedDropdownMenu
import androidx.compose.material3.ExposedDropdownMenuAnchorType
import androidx.compose.material3.ExposedDropdownMenuBox
import androidx.compose.material3.ExposedDropdownMenuDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix

/** Where each language's cards go, how photos from the gallery are read, and what [log] adds about logging. */
@Composable
fun SettingsScreen(
    language: String,
    spoken: String,
    target: CardTarget,
    anki: AnkiLookup,
    fastGallery: Boolean,
    onLanguage: (String) -> Unit,
    onSpoken: (String) -> Unit,
    onFastGallery: (Boolean) -> Unit,
    onTarget: (CardTarget) -> Unit,
    onFix: (Fix) -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    log: @Composable () -> Unit,
) {
    Column(modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        TopBar(onBack) { Text("Settings", Modifier.padding(start = 8.dp), style = MaterialTheme.typography.titleLarge) }
        Column(
            Modifier.widthIn(max = 640.dp).verticalScroll(rememberScrollState()).padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            Group("Language") {
                LanguageChoice("Settings for", language, LANGUAGES, onLanguage)
                Hint("Each language keeps its own Anki and Obsidian settings.")
                LanguageChoice("Translate into", translationLanguage(language, spoken), LANGUAGES - language, onSpoken)
            }
            Group("Anki") {
                when (anki) {
                    AnkiLookup.Loading -> Text("Asking AnkiDroid…")
                    is AnkiLookup.Problem -> MessageBox(
                        anki.message, MaterialTheme.colorScheme.errorContainer, MaterialTheme.colorScheme.onErrorContainer,
                        action = fixLabel(anki.fix), onAction = { onFix(anki.fix) },
                    )
                    is AnkiLookup.Found -> AnkiFields(target, anki.choices, onTarget)
                }
            }
            Group("Photos from the gallery") {
                Choice("Text recognition", if (fastGallery) FAST else ACCURATE, listOf(ACCURATE, FAST)) { onFastGallery(it == FAST) }
                Hint(
                    "Accurate takes a few seconds and copes with curved pages, blur and poor light. Fast is instant but makes more mistakes. " +
                        "For new photos, choose with the camera button."
                )
            }
            log()
            val context = LocalContext.current
            Hint("Version ${remember { context.packageManager.getPackageInfo(context.packageName, 0).versionName }}")
        }
    }
}

private const val ACCURATE = "Accurate"
private const val FAST = "Fast"

@Composable
private fun AnkiFields(target: CardTarget, choices: AnkiChoices, onTarget: (CardTarget) -> Unit) {
    val fields = choices.noteTypes[target.noteType].orEmpty()
    Choice("Deck", target.deck, choices.decks) { onTarget(target.copy(deck = it)) }
    Choice("Note type", target.noteType, choices.noteTypes.keys.toList()) { type ->
        // Keep the fields if the new type has them, otherwise take its first two.
        val names = choices.noteTypes[type].orEmpty()
        val kept = target.sentenceField in names && target.translationField in names
        onTarget(
            if (kept) target.copy(noteType = type)
            else CardTarget(target.deck, type, names.getOrElse(0) { "" }, names.getOrElse(1) { "" })
        )
    }
    Choice("Sentence goes in", target.sentenceField, fields) { onTarget(target.copy(sentenceField = it)) }
    Choice("Translation goes in", target.translationField, fields) { onTarget(target.copy(translationField = it)) }
    Hint("Use the same choices as on your computer, and AnkiWeb sync brings the cards together.")
}

@Composable
internal fun Hint(text: String, modifier: Modifier = Modifier) =
    Text(text, modifier, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)

@Composable
internal fun Group(title: String, content: @Composable () -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(title, Modifier.padding(start = 4.dp), MaterialTheme.colorScheme.primary, style = MaterialTheme.typography.titleSmall)
        Surface(Modifier.fillMaxWidth(), MaterialTheme.shapes.medium) {
            Column(Modifier.padding(16.dp), Arrangement.spacedBy(16.dp)) { content() }
        }
    }
}

@Composable
internal fun LanguageChoice(label: String, value: String, options: List<String>, onChoose: (String) -> Unit) =
    Choice(label, languageName(value), options.map(::languageName)) { name -> onChoose(options.first { languageName(it) == name }) }

@OptIn(ExperimentalMaterial3Api::class)
@Composable
internal fun Choice(label: String, value: String, options: List<String>, onChoose: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    ExposedDropdownMenuBox(open, { open = it }) {
        OutlinedTextField(
            value.ifEmpty { "Choose…" }, {},
            Modifier.fillMaxWidth().menuAnchor(ExposedDropdownMenuAnchorType.PrimaryNotEditable),
            readOnly = true,
            singleLine = true,
            label = { Text(label) },
            trailingIcon = { ExposedDropdownMenuDefaults.TrailingIcon(open) },
        )
        ExposedDropdownMenu(open, { open = false }, Modifier.noticeTouches()) {
            for (option in options) DropdownMenuItem({ Text(option) }, { open = false; onChoose(option) })
        }
    }
}
