package dev.wavevision.sensor

/** Una lectura real del sistema. Nunca incluye SSID, BSSID ni direcciones. */
data class Reading(val rssi: Int, val freq: Int, val linkMbps: Int, val rxMbps: Int) {

    /** Android usa -127 dBm cuando no hay conexión. */
    val connected: Boolean get() = rssi > -127 && rssi < 0

    fun toJson(receiver: String): String {
        val parts = mutableListOf("\"receiver\":\"$receiver\"", "\"source\":\"app\"", "\"rssi\":$rssi", "\"connected\":$connected")
        if (freq in 2000..7200) parts += "\"freq\":$freq"
        if (linkMbps > 0) parts += "\"link_mbps\":$linkMbps"
        if (rxMbps > 0) parts += "\"rx_mbps\":$rxMbps"
        return parts.joinToString(",", "{", "}")
    }
}

object Rules {
    private val receiver = Regex("^[a-z0-9_-]{1,24}$")
    private val address = Regex("^(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})\\.(\\d{1,3})(?::(\\d{2,5}))?$")

    fun validReceiver(name: String) = receiver.matches(name)

    /** Solo direcciones privadas: la app no puede enviar datos a Internet. */
    fun server(text: String): String? {
        val match = address.matchEntire(text.trim()) ?: return null
        val (a, b, c, d) = (1..4).map { match.groupValues[it].toInt() }
        if (listOf(a, b, c, d).any { it > 255 }) return null
        val local = a == 127 || a == 10 || (a == 192 && b == 168) || (a == 172 && b in 16..31)
        val port = match.groupValues[5].ifEmpty { "8080" }.toInt()
        return if (local && port in 1024..65535) "http://$a.$b.$c.$d:$port" else null
    }
}
