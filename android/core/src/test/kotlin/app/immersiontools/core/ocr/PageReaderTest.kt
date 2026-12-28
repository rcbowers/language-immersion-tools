package app.immersiontools.core.ocr

import app.immersiontools.core.JAPANESE
import app.immersiontools.core.PageText
import app.immersiontools.core.SPANISH
import kotlinx.coroutines.runBlocking
import java.io.File
import javax.imageio.ImageIO
import kotlin.test.AfterTest
import kotlin.test.Test
import kotlin.test.assertContains
import kotlin.test.assertEquals

/** Runs the real models on drawn pages that were bent, turned and unevenly lit like photos. */
class PageReaderTest {
    private val reader = PageReader { File(System.getProperty("ocr.models"), it).readBytes() }

    @AfterTest
    fun close() = reader.close()

    private fun read(name: String, language: String): PageText {
        val image = javaClass.getResourceAsStream("/photos/$name.jpg").use(ImageIO::read)
        val photo = Picture(image.width, image.height, image.getRGB(0, 0, image.width, image.height, null, 0, image.width))
        return PageText.of(runBlocking { reader.read(photo, language) }, language)
    }

    private val sun = "El sol caía despacio sobre la bahía cuando Inés cerró la última ventana de la casa. Había prometido volver " +
        "antes del otoño, pero ningún barco salía ya hacia el norte, y las cartas de su hermano llegaban con semanas de retraso."
    private val bus = "—¿Quién te dijo que mañana habría un autobús? —preguntó el señor Ibáñez, sin levantar los ojos del periódico—. " +
        "¡Aquí no pasa nada desde hace años!"
    private val girl = "La niña recogió el paraguas, contó las monedas (eran veintitrés) y echó a correr por la calle empedrada. " +
        "Detrás de ella, el perro ladraba a las gaviotas; más allá, el pingüino de cartón de la heladería giraba con el viento."
    private val shame = "Después comprendió que la vergüenza también envejece, y que nadie recordaba ya aquella discusión sobre el dueño del jardín."

    @Test
    fun `a curved page keeps its lines, accents and hyphenated words`() =
        assertEquals(listOf(sun, bus, girl, shame), read("spanish-curved", SPANISH).text.lines())

    @Test
    fun `a photo taken sideways is read the right way`() =
        assertEquals(listOf(sun, bus, girl, shame), read("spanish-sideways", SPANISH).text.lines())

    @Test
    fun `columns under a headline are read one after the other`() {
        val text = read("spanish-columns", SPANISH).text
        assertEquals(listOf("La bahía se queda sin barcos", "Los vecinos piden una solución antes del invierno"), text.lines().take(2))
        assertEquals(listOf(sun, bus, girl, girl, shame, sun).joinToString(" "), text.lines().drop(2).joinToString(" "))
    }

    @Test
    fun `french accents and ligatures on a curved page`() = assertEquals(
        "Le garçon ouvrit la fenêtre et regarda la forêt. « Où êtes-vous allés cet été ? » demanda-t-il à sa sœur.\n" +
            "Après le dîner, elle répondit que l'hôtel était fermé depuis Noël, mais que la mer restait très belle.",
        read("french-curved", "fr").text,
    )

    @Test
    fun `chinese on a curved page`() = assertEquals(
        "昨天晚上，我和朋友一起去看电影。电影院在火车站旁边，走路只要十分钟。\n外面下着大雨，可是我们都很高兴。回家以后，妈妈给我们做了热汤面。",
        read("chinese-curved", "zh").text,
    )

    @Test
    fun `japanese on a curved page`() = assertContains(
        read("japanese-curved", JAPANESE).text,
        "「今日は誰も来ないかもしれないね」と彼女は言った。けれども、雨の日ほど客は長く残るものだ。",
    )

    @Test
    fun `vertical japanese without its furigana`() = assertEquals(
        "夕方になると、港の近くの小さな店に明かりがつく。店の主人は毎日同じ時間に戸を開けて、古いラジオの音を少しだけ大きくする。\n" +
            "駅まで歩いて十五分、急げば十分もかからない。私は傘を忘れたことに気づいて、もう一度部屋へ戻った。",
        read("japanese-vertical", JAPANESE).text,
    )
}
