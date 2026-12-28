package app.immersiontools

import app.immersiontools.core.CHINESE
import app.immersiontools.core.languageName
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import android.speech.tts.Voice
import androidx.core.content.ContextCompat
import app.immersiontools.core.book.Speaker
import app.immersiontools.core.book.SpeakerListener
import app.immersiontools.core.book.SpeechException
import app.immersiontools.core.book.SpeechStyle
import app.immersiontools.core.book.SpeechVoice
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull
import java.util.Locale

private val MANDARIN = setOf("zh", "cmn") // engines differ in the name
val SPEECH_AUDIO: AudioAttributes = AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()

/** The phone's own speech engine, with only the voices that are installed on it. */
class PhoneSpeaker(private val context: Context) : Speaker, AutoCloseable {
    override var listener: SpeakerListener? = null
    private val main = Handler(Looper.getMainLooper())
    private val sound = context.getSystemService(AudioManager::class.java)
    private var starting: CompletableDeferred<Boolean>? = null
    private var engine: TextToSpeech? = null

    private suspend fun engine(): TextToSpeech {
        val started = starting ?: CompletableDeferred<Boolean>().also { answer ->
            starting = answer
            engine = TextToSpeech(context) { answer.complete(it == TextToSpeech.SUCCESS) }
        }
        val ready = withTimeoutOrNull(START_TIMEOUT_MS) { started.await() } == true
        return engine?.takeIf { ready } ?: run {
            forget()
            throw SpeechException("The phone's text-to-speech isn't available. Check it in the phone's settings.", needsVoice = true)
        }
    }

    private fun forget() {
        engine?.shutdown()
        engine = null
        starting = null
    }

    /** The best ones first. */
    private fun installed(engine: TextToSpeech, language: String): List<Voice> = try {
        engine.voices.orEmpty()
    } catch (_: RuntimeException) { // some engines fail when they have none
        emptyList()
    }.filter {
        it.locale.language in (if (language == CHINESE) MANDARIN else setOf(Locale.forLanguageTag(language).language)) && !it.isNetworkConnectionRequired &&
            TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED !in it.features.orEmpty()
    }.sortedWith(compareByDescending<Voice> { it.quality }.thenBy { it.name })

    override suspend fun voices(language: String): List<SpeechVoice> {
        val counts = mutableMapOf<String, Int>()
        return installed(engine(), language).map {
            val country = it.locale.getDisplayCountry(Locale.ENGLISH).ifEmpty { languageName(language) }
            val number = counts.merge(country, 1, Int::plus)
            SpeechVoice(it.name, "$country $number")
        }
    }

    override suspend fun prepare(language: String, style: SpeechStyle) {
        val engine = engine()
        val voices = installed(engine, language)
        val usual = try { engine.defaultVoice?.name } catch (_: RuntimeException) { null }
        val voice = voices.firstOrNull { it.name == style.voice } ?: voices.firstOrNull { it.name == usual } ?: voices.firstOrNull()
            ?: throw SpeechException("There is no ${languageName(language)} voice on this phone. Install one in the text-to-speech settings.", needsVoice = true)
        engine.setAudioAttributes(SPEECH_AUDIO)
        engine.setSpeechRate(style.speed / 100f)
        engine.setOnUtteranceProgressListener(progress)
        if (engine.setVoice(voice) != TextToSpeech.SUCCESS) {
            forget()
            throw SpeechException("The voice could not be started. Try again, or choose another voice.")
        }
        if (sound.requestAudioFocus(focus) != AudioManager.AUDIOFOCUS_REQUEST_GRANTED) {
            throw SpeechException("Another app is using the sound. Try again when it is done.")
        }
        if (!holding) {
            holding = true
            ContextCompat.registerReceiver(context, unplugged, IntentFilter(AudioManager.ACTION_AUDIO_BECOMING_NOISY), ContextCompat.RECEIVER_NOT_EXPORTED)
            silence = quietTrack()
        }
    }

    override fun say(id: String, text: String) {
        if (engine?.speak(text, TextToSpeech.QUEUE_ADD, Bundle.EMPTY, id) != TextToSpeech.SUCCESS) {
            forget() // it is started again next time
            main.post { listener?.onError(id) }
        }
    }

    override fun stop() {
        engine?.stop()
        if (!holding) return
        holding = false
        context.unregisterReceiver(unplugged)
        sound.abandonAudioFocusRequest(focus)
        silence?.release()
        silence = null
    }

    override fun close() {
        stop()
        forget()
    }

    private val progress = object : UtteranceProgressListener() { // called on other threads
        override fun onStart(id: String) = tell { onStart(id) }
        override fun onRangeStart(id: String, start: Int, end: Int, frame: Int) = tell { onWord(id, start, end) }
        override fun onDone(id: String) = tell { onDone(id) }
        @Deprecated("Deprecated in Java")
        override fun onError(id: String) = tell { onError(id) }
        private fun tell(what: SpeakerListener.() -> Unit) { main.post { listener?.what() } }
    }

    // ---- sharing the sound with the rest of the phone ----

    /** Whether the sound is ours now. */
    private var holding = false
    private var silence: AudioTrack? = null
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN).setAudioAttributes(SPEECH_AUDIO).setOnAudioFocusChangeListener({ change ->
        // Goes on during the short sound of a notification.
        if (change == AudioManager.AUDIOFOCUS_LOSS || change == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT) listener?.onInterrupted()
    }, main).build()
    private val unplugged = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) { listener?.onInterrupted() }
    }

    /**
     * Endless silence. The voice is played by the speech engine's app, and Android gives the buttons of
     * headphones to the app that plays sound, so this one has to play something too.
     */
    private fun quietTrack(): AudioTrack? = try {
        val rate = 8_000
        AudioTrack.Builder().setAudioAttributes(SPEECH_AUDIO)
            .setAudioFormat(AudioFormat.Builder().setSampleRate(rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
            .setTransferMode(AudioTrack.MODE_STATIC).setBufferSizeInBytes(rate * 2).build().apply {
                write(ShortArray(rate), 0, rate)
                setLoopPoints(0, rate, -1)
                play()
            }
    } catch (_: RuntimeException) {
        null // only the headphone buttons depend on it
    }

    private companion object {
        const val START_TIMEOUT_MS = 10_000L
    }
}
