package app.immersiontools

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.core.content.IntentCompat

/** What another app sent with its Share or Open menu. */
sealed interface Shared {
    data class Text(val text: String) : Shared
    data class Photo(val uri: Uri) : Shared
    data class Book(val uri: Uri) : Shared
}

fun sharedIn(intent: Intent?): Shared? {
    if (intent == null || intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY != 0) return null // opened before
    val type = intent.type.orEmpty()
    val uri = when (intent.action) {
        Intent.ACTION_SEND -> IntentCompat.getParcelableExtra(intent, Intent.EXTRA_STREAM, Uri::class.java)
        Intent.ACTION_VIEW -> intent.data
        else -> return null
    }
    return when {
        uri != null && type.startsWith("image/") -> Shared.Photo(uri)
        uri != null && !type.startsWith("text/") -> Shared.Book(uri)
        else -> intent.getStringExtra(Intent.EXTRA_TEXT)?.let(Shared::Text)
    }
}

const val ANKI_PACKAGE = "com.ichi2.anki"

/** Open AnkiDroid, or the page it can be installed from. */
fun openAnkiDroid(context: Context) {
    val app = context.packageManager.getLaunchIntentForPackage(ANKI_PACKAGE)
    val pages = listOf("market://details?id=$ANKI_PACKAGE", "https://play.google.com/store/apps/details?id=$ANKI_PACKAGE")
    for (intent in listOfNotNull(app) + pages.map { Intent(Intent.ACTION_VIEW, Uri.parse(it)) }) {
        try {
            return context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: ActivityNotFoundException) {
            // Without the Play Store, its web page.
        }
    }
}
