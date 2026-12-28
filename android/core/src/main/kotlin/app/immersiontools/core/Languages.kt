package app.immersiontools.core

const val SPANISH = "es"
const val FRENCH = "fr"
const val ITALIAN = "it"
const val ENGLISH = "en"
const val JAPANESE = "ja"
const val CHINESE = "zh"

/** The languages that can be learned and translated into, as on the desktop. */
val LANGUAGES = listOf(SPANISH, FRENCH, ITALIAN, ENGLISH, JAPANESE, CHINESE)

fun languageName(code: String) = when (code) {
    SPANISH -> "Spanish"
    FRENCH -> "French"
    ITALIAN -> "Italian"
    ENGLISH -> "English"
    JAPANESE -> "Japanese"
    CHINESE -> "Chinese"
    else -> code
}

/** Written without spaces between words. */
fun isUnspaced(language: String) = language == JAPANESE || language == CHINESE

/** What to translate [learning] into: what the user speaks, unless that is what they learn. */
fun translationLanguage(learning: String, spoken: String) = if (spoken != learning) spoken else if (learning == ENGLISH) SPANISH else ENGLISH

private val KANA = '\u3040'..'\u30FF'
private val HAN = '\u4E00'..'\u9FFF'

/** The language of a text by its letters; [other] if they are Latin or say nothing. */
fun languageOf(sample: String, other: String): String = when {
    sample.count { it in KANA } * 10 > sample.length -> JAPANESE
    sample.count { it in HAN } * 3 > sample.length -> CHINESE
    else -> other
}
