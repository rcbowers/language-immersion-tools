package app.immersiontools.core

/** How common a word is: its place among the most used words, or null if it is not among the first [WordForms.LISTED].
 * [base] is what all its forms share, by which it is marked as known; empty for several words in one, such as "veux-tu". */
data class WordUse(val rank: Int?, val base: String = "") {
    val description
        get() = when {
            rank == null -> "Rare · not in the top %,d words".format(WordForms.LISTED)
            rank <= 1_000 -> "Very common"
            rank <= 5_000 -> "Common"
            rank <= 15_000 -> "Less common"
            else -> "Rare"
        } + if (rank != null) " · top %,d words".format(roundedUp(rank)) else ""

    /** To hundreds, or to thousands from 1,000 on. */
    private fun roundedUp(rank: Int) = (if (rank <= 1_000) 100 else 1_000).let { (rank + it - 1) / it * it }
}

object WordRanks {
    /** Null if [token] is not a word that could be in the list. Slow the first time: call off the main thread. */
    fun use(token: Token, language: String): WordUse? {
        if (token.text.none { it.isLetter() }) return null
        val forms = WordForms.of(language) ?: return null
        val (base, rank) = forms.lookUp(token)
        // The lists have few compounds such as "franco-alemán", which doesn't make those rare.
        return if (rank == null && !normal(token.text).all { it.isLetter() }) null else WordUse(rank, if (forms.split(token).size == 1) base else "")
    }
}
