package app.immersiontools

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix

/** Where the cards of the current language go. [refresh] changes when AnkiDroid should be asked again. */
@Composable
fun SettingsScreen(model: MinerViewModel, language: String, refresh: Int, onAllow: () -> Unit, onDone: () -> Unit, modifier: Modifier) {
    BackHandler(onBack = onDone)
    val target by remember(language) { model.settings.target(language) }.collectAsState(CardTarget())
    val problem = remember(refresh) { model.anki.problem() }
    val choices by produceState<Result<AnkiChoices?>?>(null, refresh) { value = runCatching { model.anki.choices() } }
    fun save(changed: CardTarget) = model.saveTarget(language, changed)

    Column(
        modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("Cards for ${languageName(language)}", style = MaterialTheme.typography.titleLarge)
        val found = choices?.getOrNull()
        when {
            problem != null -> {
                Text(problem.message)
                if (problem.fix == Fix.GRANT_PERMISSION) Button(onAllow) { Text("Allow") }
            }
            choices == null -> Text("Asking AnkiDroid…")
            found == null -> Text("AnkiDroid isn't responding. Open it once, then come back.")
            else -> {
                val fields = found.noteTypes[target.noteType].orEmpty()
                Choice("Deck", target.deck, found.decks) { save(target.copy(deck = it)) }
                Choice("Note type", target.noteType, found.noteTypes.keys.toList()) { type ->
                    // Keep the fields if the new type has them, otherwise take its first two.
                    val names = found.noteTypes[type].orEmpty()
                    val kept = target.sentenceField in names && target.translationField in names
                    save(
                        if (kept) target.copy(noteType = type)
                        else CardTarget(target.deck, type, names.getOrElse(0) { "" }, names.getOrElse(1) { "" })
                    )
                }
                Choice("Sentence goes in", target.sentenceField, fields) { save(target.copy(sentenceField = it)) }
                Choice("Translation goes in", target.translationField, fields) { save(target.copy(translationField = it)) }
                Text(
                    "Use the same deck, note type and fields as on your computer. AnkiWeb sync brings the cards together.",
                    style = MaterialTheme.typography.bodySmall,
                )
            }
        }
        Button(onDone) { Text("Done") }
    }
}

@Composable
private fun Choice(label: String, value: String, options: List<String>, onChoose: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    Column {
        Text(label, style = MaterialTheme.typography.labelLarge)
        Box {
            OutlinedButton({ open = true }, Modifier.fillMaxWidth()) { Text(value.ifEmpty { "Choose…" }) }
            DropdownMenu(open, { open = false }) {
                for (option in options) DropdownMenuItem({ Text(option) }, { open = false; onChoose(option) })
            }
        }
    }
}
