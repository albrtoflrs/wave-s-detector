package dev.wavevision.sensor

import android.content.Context
import org.json.JSONObject
import java.io.IOException
import java.net.HttpURLConnection
import java.net.URL

class Unauthorized : IOException("401")

/** Cliente mínimo del servidor local. */
class Api(private val base: String, private val token: String?) {

    private fun call(method: String, path: String, body: String?): JSONObject {
        val link = URL("$base/api/$path").openConnection() as HttpURLConnection
        try {
            link.requestMethod = method
            link.connectTimeout = 3000
            link.readTimeout = 4000
            link.useCaches = false
            token?.let { link.setRequestProperty("Authorization", "Bearer $it") }
            if (body != null) {
                link.doOutput = true
                link.setRequestProperty("Content-Type", "application/json")
                link.outputStream.use { it.write(body.toByteArray()) }
            }
            val status = link.responseCode
            if (status == 401 || status == 403) throw Unauthorized()
            if (status !in 200..299) throw IOException("HTTP $status")
            return JSONObject(link.inputStream.bufferedReader().use { it.readText() })
        } finally {
            // Se cierra solo el cuerpo: así la conexión con el servidor se reutiliza.
            (link.errorStream ?: runCatching { link.inputStream }.getOrNull())?.runCatching { close() }
        }
    }

    fun pair(code: String, label: String): String =
        call("POST", "pair", JSONObject().put("code", code).put("label", label).put("bearer", true).toString()).getString("token")

    fun wanted(): Boolean = call("GET", "ingest", null).getBoolean("active")

    fun send(reading: Reading, receiver: String): Boolean = call("POST", "ingest", reading.toJson(receiver)).getBoolean("active")
}

/** Ajustes privados de la app. */
class Settings(context: Context) {
    private val store = context.getSharedPreferences("sensor", Context.MODE_PRIVATE)
    var server: String
        get() = store.getString("server", "127.0.0.1:8080")!!
        set(value) = store.edit().putString("server", value).apply()
    var receiver: String
        get() = store.getString("receiver", "xiaomi")!!
        set(value) = store.edit().putString("receiver", value).apply()
    var token: String?
        get() = store.getString("token", null)
        set(value) = store.edit().putString("token", value).apply()
}
