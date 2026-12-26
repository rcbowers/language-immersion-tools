package app.immersiontools

import app.immersiontools.core.book.Speaker
import app.immersiontools.core.book.SpeakerListener
import app.immersiontools.core.book.SpeechException
import app.immersiontools.core.book.SpeechStyle
import app.immersiontools.core.book.SpeechVoice

/** Says nothing by itself: the test decides how far it is. */
class FakeSpeaker : Speaker {
    override var listener: SpeakerListener? = null
    val waiting = mutableListOf<Pair<String, String>>()
    var style: SpeechStyle? = null
    var problem: SpeechException? = null

    override suspend fun prepare(language: String, style: SpeechStyle) {
        problem?.let { throw it }
        this.style = style
    }
    override fun say(id: String, text: String) { waiting += id to text }
    override fun stop() = waiting.clear()
    override suspend fun voices(language: String) = listOf(SpeechVoice("a", "Mexico 1"), SpeechVoice("b", "Spain 1"))

    /** Start the sentence that is next, up to [word] in it. */
    fun begin(word: String? = null) {
        val (id, text) = waiting.first()
        listener!!.onStart(id)
        if (word != null) text.indexOf(word).let { listener!!.onWord(id, it, it + word.length) }
    }
    fun finish() = listener!!.onDone(waiting.removeAt(0).first)
}
