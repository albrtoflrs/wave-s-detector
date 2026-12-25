package dev.wavevision.sensor

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Handler
import android.os.HandlerThread
import android.os.IBinder
import android.os.PowerManager
import java.io.IOException

/**
 * Lee el RSSI de la conexión propia y lo entrega al servidor local.
 *
 * Mientras la detección esté apagada solo pregunta si debe empezar: no lee la señal.
 */
class SensorService : Service() {

    private lateinit var thread: HandlerThread
    private lateinit var handler: Handler
    private lateinit var wifi: WifiManager
    private lateinit var settings: Settings
    private lateinit var api: Api
    private lateinit var wake: PowerManager.WakeLock
    private lateinit var radio: WifiManager.WifiLock
    private var sent = 0
    private var measuring = false
    private val step = Runnable { cycle() }

    /** Android avisa cuando actualiza la señal: se lee en ese momento, sin esperar al siguiente ciclo. */
    private val updates = object : ConnectivityManager.NetworkCallback() {
        override fun onCapabilitiesChanged(network: Network, capabilities: NetworkCapabilities) {
            if (measuring) schedule(0)
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        settings = Settings(this)
        api = Api(Rules.server(settings.server) ?: "http://127.0.0.1:8080", settings.token)
        wifi = applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
        wake = (getSystemService(Context.POWER_SERVICE) as PowerManager).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "wavevision:sensor")
        @Suppress("DEPRECATION")
        radio = wifi.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "wavevision:radio")
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, getString(R.string.channel), NotificationManager.IMPORTANCE_LOW))
        startForeground(NOTIFICATION, notification(getString(R.string.status_waiting)))
        thread = HandlerThread("sensor").apply { start() }
        handler = Handler(thread.looper)
        val request = NetworkRequest.Builder().addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build()
        getSystemService(ConnectivityManager::class.java).registerNetworkCallback(request, updates, handler)
        running = true
        schedule(0)
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int = START_STICKY

    override fun onDestroy() {
        running = false
        getSystemService(ConnectivityManager::class.java).unregisterNetworkCallback(updates)
        handler.removeCallbacksAndMessages(null)
        thread.quitSafely()
        locks(false)
        status = getString(R.string.status_off)
        super.onDestroy()
    }

    private fun schedule(delay: Long) {
        handler.removeCallbacks(step)
        handler.postDelayed(step, delay)
    }

    private fun cycle() {
        if (!running) return
        var pause = IDLE_MS
        try {
            if (!measuring) {
                measuring = api.wanted()
                locks(measuring)
                if (measuring) sent = 0
            }
            if (measuring) {
                val reading = read()
                measuring = api.send(reading, settings.receiver)
                if (measuring) {
                    sent += 1
                    pause = ACTIVE_MS
                    show(if (reading.connected) getString(R.string.status_measuring, reading.rssi, sent) else getString(R.string.status_no_wifi))
                }
            }
            if (!measuring) {
                locks(false)
                show(getString(R.string.status_waiting))
            }
        } catch (error: Unauthorized) {
            measuring = false
            locks(false)
            show(getString(R.string.status_unpaired))
            pause = 30_000
        } catch (error: IOException) {
            measuring = false
            locks(false)
            show(getString(R.string.status_error))
            pause = 5_000
        }
        schedule(pause)
    }

    @Suppress("DEPRECATION") // Sigue siendo la vía pública para consultar el RSSI de la conexión activa.
    private fun read(): Reading {
        val info = wifi.connectionInfo
        val rx = if (Build.VERSION.SDK_INT >= 29) info.rxLinkSpeedMbps else 0
        return Reading(info.rssi, info.frequency, info.linkSpeed, rx)
    }

    private fun locks(on: Boolean) {
        if (on) {
            if (!wake.isHeld) wake.acquire(4 * 3600 * 1000L)
            if (!radio.isHeld) radio.acquire()
        } else {
            if (wake.isHeld) wake.release()
            if (radio.isHeld) radio.release()
        }
    }

    private var shownAt = 0L

    private fun show(text: String) {
        status = text
        val now = System.currentTimeMillis()
        if (measuring && now - shownAt < 5000) return // no refrescar el aviso dos veces por segundo
        shownAt = now
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION, notification(text))
    }

    private fun notification(text: String): Notification {
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat)
            .setContentTitle(getString(R.string.app_name))
            .setContentText(text)
            .setContentIntent(open)
            .setOngoing(true)
            .build()
    }

    companion object {
        private const val CHANNEL = "sensor"
        private const val NOTIFICATION = 1
        private const val ACTIVE_MS = 500L
        private const val IDLE_MS = 2_000L

        @Volatile var running = false
            private set

        @Volatile var status: String? = null
            private set
    }
}
