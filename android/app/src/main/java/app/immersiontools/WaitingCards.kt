package app.immersiontools

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import app.immersiontools.core.Fix
import app.immersiontools.core.WaitingCard

fun cardCount(count: Int) = if (count == 1) "1 card" else "$count cards"

/** The cards that aren't in Anki yet, and why. */
@Composable
fun WaitingDialog(cards: List<WaitingCard>, anki: AnkiLookup, onFix: (Fix) -> Unit, onSend: () -> Unit, onRemove: (WaitingCard) -> Unit, onDismiss: () -> Unit) {
    val problem = anki as? AnkiLookup.Problem
    val fix = problem?.let { fixLabel(it.fix) }
    AlertDialog(
        onDismiss, modifier = Modifier.noticeTouches(),
        confirmButton = { if (fix != null) TextButton({ onFix(problem.fix) }) { Text(fix) } else TextButton(onSend) { Text("Send now") } },
        dismissButton = { TextButton(onDismiss) { Text("Close") } },
        title = { Text("${cardCount(cards.size)} waiting for Anki") },
        text = {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(problem?.message ?: "They are sent when you open the app and AnkiDroid is ready.")
                LazyColumn {
                    items(cards, { it.id }) { item ->
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f).padding(vertical = 6.dp)) {
                                Text(item.card.word.ifEmpty { item.card.sentence }, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
                                if (item.problem.isNotEmpty()) Text(item.problem, color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodySmall)
                                else if (item.card.word.isNotEmpty()) Text(item.card.sentence, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
                            }
                            ActionIcon(R.drawable.ic_delete, "Remove ${item.card.word.ifEmpty { "sentence" }}", { onRemove(item) })
                        }
                    }
                }
            }
        },
    )
}
