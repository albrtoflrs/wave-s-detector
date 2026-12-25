package dev.wavevision.sensor

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class RulesTest {
    @Test fun soloAceptaDireccionesPrivadas() {
        assertEquals("http://127.0.0.1:8080", Rules.server(" 127.0.0.1 "))
        assertEquals("http://192.168.1.20:9000", Rules.server("192.168.1.20:9000"))
        for (bad in listOf("8.8.8.8", "example.com", "192.168.1.300", "172.32.0.1", "10.0.0.1:80", "", "127.0.0.1:8080/x")) {
            assertNull(bad, Rules.server(bad))
        }
    }

    @Test fun validaNombres() {
        assertTrue(Rules.validReceiver("movil-2"))
        for (bad in listOf("", "Móvil", "a\"b", "x".repeat(25))) assertFalse(Rules.validReceiver(bad))
    }

    @Test fun omiteLoQueAndroidNoSabe() {
        assertEquals("""{"receiver":"xiaomi","source":"app","rssi":-50,"connected":true,"freq":5180,"link_mbps":433}""",
            Reading(-50, 5180, 433, -1).toJson("xiaomi"))
        assertFalse(Reading(-127, -1, -1, -1).connected)
    }
}
