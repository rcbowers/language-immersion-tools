package app.immersiontools.core

import kotlin.test.Test
import kotlin.test.assertEquals

class LanguagesTest {
    @Test
    fun `translations never go into the language being learned`() {
        assertEquals(listOf("en", "fr", "es"), listOf("es" to "en", "zh" to "fr", "en" to "en").map { (learning, spoken) -> translationLanguage(learning, spoken) })
        assertEquals("en", translationLanguage("fr", "fr"))
    }

    @Test
    fun `a text's letters tell its language`() {
        assertEquals("ja", languageOf("昨日、友達と映画を見ました。", "es"))
        assertEquals("zh", languageOf("我昨天和朋友一起去看电影。", "es"))
        assertEquals("fr", languageOf("L'école est fermée.", "fr"))
    }
}
