package app.immersiontools.core

import com.sun.net.httpserver.HttpServer
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.test.runTest
import java.io.IOException
import java.net.InetSocketAddress
import java.net.URLDecoder
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith

class TranslatorsTest {
    /** What [GoogleTranslator] makes of an answer, and what it asked. */
    private suspend fun google(code: Int, answer: String): Pair<Result<String>, String> {
        var asked = ""
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { exchange ->
            asked = exchange.requestURI.query + " " + URLDecoder.decode(exchange.requestBody.readBytes().decodeToString(), "UTF-8")
            val bytes = answer.toByteArray()
            exchange.sendResponseHeaders(code, bytes.size.toLong())
            exchange.responseBody.use { it.write(bytes) }
        }
        server.start()
        try {
            return runCatching { GoogleTranslator(address = "http://127.0.0.1:${server.address.port}/t").translate("¿Sí & no?", SPANISH) } to asked
        } finally {
            server.stop(0)
        }
    }

    @Test
    fun `google's sentences are joined`() = runTest {
        val (result, asked) = google(200, """[[["The sea rose. ","El mar subía. ",null],["It \"slept\".","Dormía."],[null,null,"x"]],null,"es"]""")
        assertEquals("The sea rose. It \"slept\".", result.getOrThrow())
        assertEquals("client=gtx&sl=es&tl=en&dt=t q=¿Sí & no?", asked)
    }

    @Test
    fun `other answers are errors`() = runTest {
        assertFailsWith<IOException> { google(429, "[[[\"a\"]]]").first.getOrThrow() }
        assertFailsWith<IOException> { google(200, "<html>").first.getOrThrow() }
    }

    @Test
    fun `the phone translates when google can't`() = runTest {
        var now = 0L
        var online: () -> String = { "google" }
        var asked = 0
        val used = mutableListOf<String>()
        val both = OnlineFirst({ _, _ -> asked++; online() }, { _, _ -> "phone" }, used::add) { now }
        assertEquals("google", both.translate("a", SPANISH))
        assertEquals(listOf(SPANISH), used)
        online = { throw IOException() }
        assertEquals("phone", both.translate("a", SPANISH))
        online = { "google" }
        assertEquals("phone", both.translate("a", SPANISH)) // not asked again right away
        assertEquals(2, asked)
        now = 30_000
        assertEquals("google", both.translate("a", SPANISH))
        online = { "" }
        assertEquals("phone", both.translate("a", SPANISH))
        online = { throw CancellationException() }
        assertFailsWith<CancellationException> { both.translate("a", SPANISH) }
    }
}
