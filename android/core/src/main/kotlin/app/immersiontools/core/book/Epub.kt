package app.immersiontools.core.book

import app.immersiontools.core.isUnspaced
import app.immersiontools.core.Span
import org.jsoup.Jsoup
import org.jsoup.nodes.Document
import org.jsoup.nodes.Element
import org.jsoup.nodes.Node
import org.jsoup.nodes.TextNode
import org.jsoup.parser.Parser
import java.io.File
import java.io.IOException
import java.net.URLDecoder
import java.util.zip.ZipFile

private val BLOCKS = setOf(
    "p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "li", "dl", "dt", "dd", "table", "tbody", "thead", "tr", "td", "th",
    "blockquote", "section", "article", "aside", "header", "footer", "main", "figure", "figcaption", "pre", "hr", "body", "center",
)
private val SKIPPED = setOf("script", "style", "head", "nav", "rt", "rp", "audio", "video", "math", "template")
private val FONTS = listOf(".otf", ".ttf", ".woff", ".woff2")
private val SPACES = Regex("""[\s\u00A0]+""")

/** Reads the text of an EPUB: what it says and how it is divided, but not the publisher's fonts and layout. */
fun readEpub(file: File, name: String, pictures: PictureStore, onProgress: (Float) -> Unit = {}): Book {
    val zip = try {
        ZipFile(file)
    } catch (_: IOException) {
        throw BookException("This file isn't a valid EPUB.")
    }
    return zip.use { EpubReader(it, name, pictures).read(onProgress) }
}

private class EpubReader(private val zip: ZipFile, private val name: String, private val pictures: PictureStore) {
    private val blocks = mutableListOf<Block>()
    private val sections = mutableListOf<Int>()
    /** Where each file, and each id in it, begins. */
    private val anchors = mutableMapOf<String, Int>()
    private val saved = mutableMapOf<String, PictureBlock?>()
    private var japanese = false

    fun read(onProgress: (Float) -> Unit): Book {
        if (isProtected()) throw BookException("This book is copy-protected (DRM), so its text can't be read.")
        val packagePath = xml("META-INF/container.xml")?.selectFirst("rootfile[full-path]")?.attr("full-path")
        val content = packagePath?.let(::xml) ?: throw BookException("This file isn't a valid EPUB.")
        val items = content.getElementsByTag("item").associateBy { it.id() }
        val language = tag(content, "dc:language")?.take(2)?.lowercase()
        japanese = language != null && isUnspaced(language)
        val spine = content.getElementsByTag("itemref").mapNotNull { items[it.attr("idref")] }
        val nav = items.values.firstOrNull { "nav" in it.attr("properties").split(" ") }
        for ((index, item) in spine.withIndex()) {
            onProgress(index.toFloat() / spine.size)
            if (item === nav) continue
            val path = resolve(packagePath, item.attr("href"))
            val body = bytes(path)?.let { Jsoup.parse(it.inputStream(), null, "").body() } ?: continue
            val first = blocks.size
            anchors[path] = first
            Chapter(path).read(body)
            if (blocks.size > first) sections += first
        }
        if (blocks.none { it is TextBlock }) throw BookException("No text was found in this book.")
        val ncx = items.values.firstOrNull { it.attr("media-type") == "application/x-dtbncx+xml" }
        val contents = nav?.let { fromNav(resolve(packagePath, it.attr("href"))) }.orEmpty()
            .ifEmpty { ncx?.let { fromNcx(resolve(packagePath, it.attr("href"))) }.orEmpty() }
        return Book(tag(content, "dc:title") ?: name, blocks, contents, sections, language)
    }

    /** True for DRM. Scrambled fonts are listed in the same file but don't affect the text. */
    private fun isProtected(): Boolean {
        val listed = xml("META-INF/encryption.xml")?.allElements.orEmpty().filter { it.tagName().substringAfter(':') == "CipherReference" }
        return listed.any { item -> FONTS.none { item.attr("URI").lowercase().endsWith(it) } }
    }

    private fun tag(document: Document, name: String) = document.getElementsByTag(name).firstOrNull()?.text()?.trim()?.ifEmpty { null }
    private fun bytes(path: String) = zip.getEntry(path)?.let { entry -> zip.getInputStream(entry).use { it.readBytes() } }
    private fun xml(path: String) = bytes(path)?.let { Jsoup.parse(it.inputStream(), null, "", Parser.xmlParser()) }

    /** The file that [link] in the file [from] points to. */
    private fun resolve(from: String, link: String): String {
        val target = try {
            URLDecoder.decode(link.substringBefore('#').replace("+", "%2B"), "UTF-8")
        } catch (_: IllegalArgumentException) {
            link.substringBefore('#')
        }
        if (target.isEmpty()) return from
        val parts = ArrayDeque(if (target.startsWith("/")) emptyList() else from.split("/").dropLast(1))
        for (part in target.split("/")) when (part) {
            "", "." -> Unit
            ".." -> parts.removeLastOrNull()
            else -> parts += part
        }
        return parts.joinToString("/")
    }

    // ---- contents list ----------------------------------------------------------
    private fun entry(title: String, from: String, link: String, depth: Int): ContentsEntry? {
        val path = resolve(from, link)
        val id = link.substringAfter('#', "")
        val block = anchors["$path#$id"] ?: anchors[path] ?: return null
        return ContentsEntry(title.trim().ifEmpty { return null }, block.coerceAtMost(blocks.lastIndex), depth)
    }

    private fun fromNav(path: String): List<ContentsEntry> {
        val document = bytes(path)?.let { Jsoup.parse(it.inputStream(), null, "") } ?: return emptyList()
        val list = document.getElementsByTag("nav").let { all -> all.firstOrNull { it.attr("epub:type") == "toc" } ?: all.firstOrNull() }
        return list?.select("a[href]").orEmpty().mapNotNull { link ->
            val depth = link.parents().takeWhile { it !== list }.count { it.tagName() == "ol" || it.tagName() == "ul" } - 1
            entry(link.text(), path, link.attr("href"), depth.coerceAtLeast(0))
        }
    }

    private fun fromNcx(path: String): List<ContentsEntry> = xml(path)?.getElementsByTag("navPoint").orEmpty().mapNotNull { point ->
        val title = point.children().firstOrNull { it.tagName() == "navLabel" }?.text().orEmpty()
        val link = point.children().firstOrNull { it.tagName() == "content" }?.attr("src").orEmpty()
        entry(title, path, link, point.parents().count { it.tagName() == "navPoint" })
    }

    // ---- text -------------------------------------------------------------------
    /** Turns the elements of one file into blocks. */
    private inner class Chapter(private val path: String) {
        private val text = StringBuilder()
        private val styles = mutableListOf<Emphasised>()
        private var kind = TextKind.PARAGRAPH

        fun read(body: Element) {
            walk(body)
            close()
        }

        private fun walk(node: Node) {
            when (node) {
                is TextNode -> append(node.wholeText)
                is Element -> element(node)
            }
        }

        private fun element(element: Element) {
            val tag = element.normalName()
            if (tag in SKIPPED || element.hasAttr("hidden")) return
            val block = tag in BLOCKS
            if (block) close()
            for (id in listOf(element.id(), if (tag == "a") element.attr("name") else "")) {
                if (id.isNotEmpty()) anchors.putIfAbsent("$path#$id", blocks.size)
            }
            when {
                tag == "br" -> if (japanese) close() else lineBreak()
                tag == "img" || tag == "image" -> picture(element)
                tag == "hr" -> mark()
                // Sentences of a spaced copy, made by the desktop app: its steps are lines of one sentence.
                element.hasClass("spaced-sentence") -> {
                    for ((index, step) in element.getElementsByTag("p").withIndex()) {
                        if (index > 0 && !japanese) lineBreak()
                        step.childNodes().forEach(::walk)
                    }
                    close()
                }
                element.hasClass("spaced-mark") -> mark()
                else -> {
                    val outer = kind
                    if (tag.length == 2 && tag[0] == 'h' && tag[1].isDigit()) kind = TextKind.HEADING
                    if (tag == "blockquote") kind = TextKind.QUOTE
                    if (tag == "li") append("• ")
                    val start = text.length
                    element.childNodes().forEach(::walk)
                    val emphasis = when (tag) {
                        "i", "em", "cite" -> Emphasis.ITALIC
                        "b", "strong" -> Emphasis.BOLD
                        else -> null
                    }
                    if (emphasis != null && text.length > start) styles += Emphasised(Span(start, text.length), emphasis)
                    if (block) close()
                    kind = outer
                }
            }
        }

        private fun append(raw: String) {
            val clean = raw.replace("\u00AD", "").replace(SPACES, " ")
            text.append(if (text.isEmpty() || text.last().isWhitespace()) clean.trimStart() else clean)
        }

        private fun lineBreak() {
            while (text.endsWith(" ")) text.setLength(text.length - 1)
            if (text.isNotEmpty()) text.append('\n')
        }

        private fun mark() {
            close()
            if ((blocks.lastOrNull() as? TextBlock)?.kind != TextKind.MARK) blocks += TextBlock("· · ·", TextKind.MARK)
        }

        private fun picture(element: Element) {
            val link = listOf("src", "xlink:href", "href").map { element.attr(it) }.firstOrNull { it.isNotEmpty() } ?: return
            if (link.startsWith("data:")) return
            val target = resolve(path, link)
            val picture = saved.getOrPut(target) { bytes(target)?.let(pictures::save) } ?: return
            close()
            blocks += picture
        }

        private fun close() {
            val clean = text.toString().trimEnd()
            if (clean.any { it.isLetterOrDigit() }) {
                blocks += TextBlock(clean, kind, styles.filter { it.span.start < clean.length }.map { style ->
                    style.copy(span = Span(style.span.start, minOf(style.span.end, clean.length)))
                })
            } else if (clean.isNotEmpty() && clean != "•") {
                blocks += TextBlock(clean, TextKind.MARK) // "* * *"
            }
            text.clear()
            styles.clear()
        }
    }
}
