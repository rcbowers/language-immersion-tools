package app.immersiontools

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.drawable.Icon
import android.media.MediaMetadata
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Build
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch

/** What the lock screen and headphones can do. */
class ListeningControls(val play: () -> Unit, val pause: () -> Unit, val stop: () -> Unit)

data class Listening(val title: String, val chapter: String, val playing: Boolean, val controls: ListeningControls)

/** Keeps the app going while a book is read aloud with the screen off, and shows it on the lock screen. */
class ListeningService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private lateinit var session: MediaSession
    private var closing: Job? = null

    override fun onBind(intent: Intent?) = null

    override fun onCreate() {
        super.onCreate()
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(CHANNEL, "Listening", NotificationManager.IMPORTANCE_LOW))
        session = MediaSession(this, "listening").apply {
            setPlaybackToLocal(SPEECH_AUDIO)
            setCallback(object : MediaSession.Callback() {
                override fun onPlay() { now.value?.controls?.play?.invoke() }
                override fun onPause() { now.value?.controls?.pause?.invoke() }
                override fun onStop() { now.value?.controls?.stop?.invoke() }
            })
            isActive = true
        }
        scope.launch { now.collect(::show) }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        // Android insists on this after every start, even if there is nothing to play any more.
        val listening = now.value
        present(listening)
        when {
            listening == null -> stopSelf()
            intent?.action == TOGGLE -> if (listening.playing) listening.controls.pause() else listening.controls.play()
        }
        return START_NOT_STICKY
    }

    /** The app was swiped away. */
    override fun onTaskRemoved(rootIntent: Intent?) {
        now.value?.controls?.stop?.invoke()
        stopSelf()
    }

    override fun onDestroy() {
        scope.cancel()
        session.release()
    }

    private fun show(listening: Listening?) {
        closing?.cancel()
        if (listening == null) return stopSelf()
        session.setMetadata(
            MediaMetadata.Builder().putString(MediaMetadata.METADATA_KEY_TITLE, listening.title)
                .putString(MediaMetadata.METADATA_KEY_ARTIST, listening.chapter).build()
        )
        session.setPlaybackState(
            PlaybackState.Builder()
                .setActions(PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE or PlaybackState.ACTION_PLAY_PAUSE or PlaybackState.ACTION_STOP)
                .setState(if (listening.playing) PlaybackState.STATE_PLAYING else PlaybackState.STATE_PAUSED, PlaybackState.PLAYBACK_POSITION_UNKNOWN, 1f)
                .build()
        )
        present(listening)
        // The book stays paused in the app; pressing play there starts this again.
        if (!listening.playing) closing = scope.launch {
            delay(PAUSED_FOR_MS)
            stopSelf()
        }
    }

    /** Show the notification, or change it. */
    private fun present(listening: Listening?) {
        val notification = notification(listening)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) startForeground(ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK)
        else startForeground(ID, notification)
    }

    private fun notification(listening: Listening?): Notification {
        val playing = listening?.playing == true
        val open = packageManager.getLaunchIntentForPackage(packageName)
            ?.let { PendingIntent.getActivity(this, 0, it, PendingIntent.FLAG_IMMUTABLE) }
        val toggle = PendingIntent.getService(this, 0, Intent(this, ListeningService::class.java).setAction(TOGGLE), PendingIntent.FLAG_IMMUTABLE)
        val icon = Icon.createWithResource(this, if (playing) R.drawable.ic_pause else R.drawable.ic_play)
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_book)
            .setContentTitle(listening?.title).setContentText(listening?.chapter)
            .setContentIntent(open)
            .setOngoing(playing)
            .setVisibility(Notification.VISIBILITY_PUBLIC)
            .addAction(Notification.Action.Builder(icon, if (playing) "Pause" else "Play", toggle).build())
            .setStyle(Notification.MediaStyle().setMediaSession(session.sessionToken).setShowActionsInCompactView(0))
            .build()
    }

    companion object {
        private const val CHANNEL = "listening"
        private const val ID = 1
        private const val TOGGLE = "app.immersiontools.TOGGLE"
        private const val PAUSED_FOR_MS = 10 * 60_000L
        private val now = MutableStateFlow<Listening?>(null)

        /** Show what is being listened to; null when it is over. */
        fun show(context: Context, listening: Listening?) {
            val starts = listening?.playing == true && now.value?.playing != true
            now.value = listening
            if (starts) try {
                ContextCompat.startForegroundService(context, Intent(context, ListeningService::class.java))
            } catch (_: IllegalStateException) {
                // Not allowed from the background; it still plays for as long as Android lets it.
            }
        }
    }
}
