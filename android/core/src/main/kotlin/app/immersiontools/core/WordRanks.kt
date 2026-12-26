package app.immersiontools.core

import java.text.Normalizer

/** How common a word is: its place among the most used words, or null if it is not among the first [LISTED]. */
data class WordUse(val rank: Int?) {
    val description
        get() = when {
            rank == null -> "Rare · not in the top %,d words".format(LISTED)
            rank <= 1_000 -> "Very common"
            rank <= 5_000 -> "Common"
            rank <= 15_000 -> "Less common"
            else -> "Rare"
        } + if (rank != null) " · top %,d words".format(roundedUp(rank)) else ""

    /** To hundreds, or to thousands from 1,000 on. */
    private fun roundedUp(rank: Int) = (if (rank <= 1_000) 100 else 1_000).let { (rank + it - 1) / it * it }

    companion object {
        const val LISTED = 60_000
    }
}

/** Looks words up in the lists made by `android/tools/word_ranks.py`. */
object WordRanks {
    // One string each, because maps of this many words would take several times the memory.
    private val lists = mutableMapOf<String, String>()

    /** Null if [token] is not a word that could be in the list. Slow the first time: call off the main thread. */
    fun use(token: Token, language: String): WordUse? {
        val word = normal(token.text)
        if (word.none { it.isLetter() }) return null
        val list = list(language) ?: return null
        val rank = listOfNotNull(rank(list, word), token.lemma.ifEmpty { null }?.let { rank(list, normal(it)) }).minOrNull()
        // The lists have no compounds such as "franco-alemán", which doesn't make those rare.
        return if (rank == null && !word.all { it.isLetter() }) null else WordUse(rank)
    }

    private fun normal(word: String) = Normalizer.normalize(word, Normalizer.Form.NFC).lowercase()

    @Synchronized
    private fun list(language: String): String? = lists[language]
        ?: WordRanks::class.java.getResourceAsStream("/words/$language.txt")?.use { it.readBytes().decodeToString() }?.also { lists[language] = it }

    /** The lines are in order, so halve the text until the word is found. */
    private fun rank(list: String, word: String): Int? {
        var low = 0
        var high = list.length
        while (low < high) {
            val start = list.lastIndexOf('\n', (low + high) / 2 - 1) + 1
            val tab = list.indexOf('\t', start)
            val end = list.indexOf('\n', tab)
            val order = list.substring(start, tab).compareTo(word)
            when {
                order == 0 -> return list.substring(tab + 1, end).toInt()
                order < 0 -> low = end + 1
                else -> high = start
            }
        }
        return null
    }
}
