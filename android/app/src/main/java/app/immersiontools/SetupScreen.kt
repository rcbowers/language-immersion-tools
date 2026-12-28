package app.immersiontools

import app.immersiontools.core.translationLanguage
import app.immersiontools.core.LANGUAGES
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.unit.dp
import app.immersiontools.core.CardTarget
import app.immersiontools.core.Fix

/** Shown once, to someone new: what they learn, and where their cards go. */
@Composable
fun SetupScreen(
    language: String,
    spoken: String,
    target: CardTarget,
    anki: AnkiLookup,
    onLanguage: (String) -> Unit,
    onSpoken: (String) -> Unit,
    onTarget: (CardTarget) -> Unit,
    onFix: (Fix) -> Unit,
    onDone: () -> Unit,
    modifier: Modifier = Modifier,
) {
    Column(modifier.fillMaxSize(), horizontalAlignment = Alignment.CenterHorizontally) {
        Column(
            Modifier.weight(1f).widthIn(max = 640.dp).fillMaxWidth().verticalScroll(rememberScrollState()).padding(20.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp),
        ) {
            Column(Modifier.padding(top = 24.dp, bottom = 4.dp), Arrangement.spacedBy(8.dp)) {
                Text("Welcome to Immersion Tools", style = MaterialTheme.typography.headlineSmall)
                Text(
                    "Tap words in photos and books to translate them, and turn them into Anki cards.",
                    style = MaterialTheme.typography.bodyLarge, color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            Group("1. What are you learning?") {
                LanguageChoice("Language", language, LANGUAGES, onLanguage)
                LanguageChoice("Translate into", translationLanguage(language, spoken), LANGUAGES - language, onSpoken)
            }
            Group("2. Connect AnkiDroid") {
                when (anki) {
                    AnkiLookup.Loading -> Text("Asking AnkiDroid…")
                    is AnkiLookup.Problem -> {
                        Text(anki.message, style = MaterialTheme.typography.bodyLarge)
                        fixLabel(anki.fix)?.let { OutlinedButton({ onFix(anki.fix) }) { Text(it) } }
                    }
                    is AnkiLookup.Found -> Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Icon(painterResource(R.drawable.ic_check), null, tint = LocalExtraColors.current.success)
                        Text("Connected", style = MaterialTheme.typography.bodyLarge)
                    }
                }
            }
            if (anki is AnkiLookup.Found) Group("3. Where should your cards go?") {
                Choice("Deck", target.deck, anki.choices.decks) { onTarget(target.copy(deck = it)) }
            }
        }
        Column(Modifier.widthIn(max = 640.dp).fillMaxWidth().padding(20.dp), Arrangement.spacedBy(8.dp), Alignment.CenterHorizontally) {
            Hint(if (anki is AnkiLookup.Problem) "You can start without AnkiDroid. Your cards wait here until it is ready." else "You can change all of this in Settings.")
            Button(onDone, Modifier.fillMaxWidth().heightIn(min = 52.dp)) { Text("Start", style = MaterialTheme.typography.titleMedium) }
        }
    }
}
