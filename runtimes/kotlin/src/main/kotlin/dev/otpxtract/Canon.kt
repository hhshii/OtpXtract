package dev.otpxtract

internal object StyleBits {
    const val BOLD = 1 shl 0
    const val LARGE_FONT = 1 shl 1
    const val CENTERED = 1 shl 2
    const val IN_LINK = 1 shl 3
    const val ISOLATED_BLOCK = 1 shl 4
    const val CODE_TAG = 1 shl 5
}

internal class CanonDoc(
    val cps: IntArray,
    val classes: IntArray,
    val digitScripts: IntArray,
    val srcStart: IntArray,   // Unicode codepoint offsets
    val u16Start: IntArray,   // UTF-16 char offsets for String.substring
    private val sourceStyles: IntArray?,
    val prefixWidth: IntArray,
    val sourceText: String,
    val digitCount: Int,
    val hasAt: Boolean,
    val hasHash: Boolean,
) {
    // Canonicalization never expands a scalar. Derive ends only when slicing a match.
    fun sourceEnd(endCp: Int): Int = srcStart[endCp - 1] + 1
    fun utf16End(endCp: Int): Int {
        val last = u16Start[endCp - 1]
        return last + Character.charCount(sourceText.codePointAt(last))
    }
    fun inLink(start: Int, end: Int): Boolean =
        sourceStyles != null && (start until end).any { (styleAt(it) and StyleBits.IN_LINK) != 0 }
    fun styleAt(index: Int): Int = sourceStyles?.get(srcStart[index]) ?: 0
}

internal fun canonicalize(text: String, cann: CannTables, perCpStyles: IntArray? = null): CanonDoc {
    val n = text.length
    val cps = IntArray(n)
    val classes = IntArray(n)
    val prefixWidth = IntArray(n + 1)
    val digitScripts = IntArray(n)
    val srcStart = IntArray(n)
    val u16Start = IntArray(n)

    var len = 0
    var u16Idx = 0
    var cpIdx = 0
    var digitCount = 0
    var hasAt = false
    var hasHash = false

    while (u16Idx < n) {
        val start = u16Idx
        val cp = text.codePointAt(start)
        u16Idx += Character.charCount(cp)
        val source = cpIdx++
        val entry = cann.entry(cp)
        if (cp == 13) {
            if (u16Idx < n && text[u16Idx] == '\n') continue
        } else if ((entry and CannTables.DROP) != 0) continue
        var folded = cp
        var cw = entry and 255
        var script = 0
        if (cp == 13 || cp == 10) {
            folded = 10
            cw = (ModelConstants.CC_NEWLINE shl 2) or 1
        } else if ((entry and CannTables.DIGIT) != 0) {
            script = (entry ushr 16) and 255
            folded = (entry ushr 8) and 255
            cw = (ModelConstants.CC_DIGIT shl 2) or 1
        } else if (cp == 9 || cp == 32 || cp == 0xA0 || cp == 0x1680 || cp in 0x2000..0x200A ||
                   cp == 0x202F || cp == 0x205F || cp == 0x3000) {
            cw = (ModelConstants.CC_SPACE shl 2) or 1
        } else if (entry >= 256) {
            folded = (entry ushr 8) - 1
            cw = cann.entry(folded) and 255
        }
        val cc = cw ushr 2
        var width = cw and 3
        if (cc == ModelConstants.CC_SPACE) {
            if (len == 0 || classes[len - 1] == ModelConstants.CC_SPACE || classes[len - 1] == ModelConstants.CC_NEWLINE) continue
            folded = 32
            width = 1
        } else if (cc == ModelConstants.CC_NEWLINE && cp < 128) {
            if (len > 0 && classes[len - 1] == ModelConstants.CC_SPACE) len--
            if (len == 0) continue
        }
        if (script != 0) digitCount++
        if (folded == 64) hasAt = true
        if (folded == 35) hasHash = true
        cps[len] = folded
        classes[len] = cc
        digitScripts[len] = script
        srcStart[len] = source
        u16Start[len] = start
        prefixWidth[len + 1] = prefixWidth[len] + width
        len++
    }

    while (len > 0 && (classes[len - 1] == ModelConstants.CC_SPACE || classes[len - 1] == ModelConstants.CC_NEWLINE)) len--
    // Only cps and classes are iterated independently. Other columns use cps.indices.
    return CanonDoc(
        if (len == n) cps else cps.copyOf(len), if (len == n) classes else classes.copyOf(len),
        digitScripts, srcStart, u16Start, perCpStyles, prefixWidth, text,
        digitCount, hasAt, hasHash,
    )
}

private val NAMED_ENTITIES = mapOf(
    "amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\"", "apos" to "'",
    "nbsp" to " ", "ensp" to " ", "emsp" to " ", "thinsp" to " ",
    "ndash" to "-", "mdash" to "-", "minus" to "-",
    "copy" to "\u00A9", "reg" to "\u00AE", "trade" to "\u2122",
    "euro" to "\u20AC", "pound" to "\u00A3", "yen" to "\u00A5", "hellip" to "...",
    "auml" to "\u00E4", "ouml" to "\u00F6", "uuml" to "\u00FC",
    "Auml" to "\u00C4", "Ouml" to "\u00D6", "Uuml" to "\u00DC", "szlig" to "\u00DF",
    "eacute" to "\u00E9", "egrave" to "\u00E8", "ecirc" to "\u00EA",
    "aacute" to "\u00E1", "agrave" to "\u00E0", "acirc" to "\u00E2", "atilde" to "\u00E3", "Atilde" to "\u00C3",
    "oacute" to "\u00F3", "ograve" to "\u00F2", "ocirc" to "\u00F4", "otilde" to "\u00F5", "Otilde" to "\u00D5",
    "uacute" to "\u00FA", "ugrave" to "\u00F9", "ucirc" to "\u00FB", "iacute" to "\u00ED", "igrave" to "\u00EC",
    "icirc" to "\u00EE", "yacute" to "\u00FD", "oslash" to "\u00F8", "aring" to "\u00E5", "ntilde" to "\u00F1",
    "ccedil" to "\u00E7", "Eacute" to "\u00C9",
)

private val BLOCK_TAGS = setOf(
    "p", "div", "br", "tr", "td", "th", "li", "ul", "ol",
    "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
    "header", "footer", "table", "blockquote", "pre", "hr",
)

internal fun asciiLower(s: String): String {
    val sb = StringBuilder(s.length)
    for (i in s.indices) {
        val c = s[i].code
        sb.append(if (c in 65..90) (c + 32).toChar() else s[i])
    }
    return sb.toString()
}

private fun parseStyleAttr(attrsLower: String): Int {
    var bits = 0
    if ("font-weight:bold" in attrsLower || "font-weight: bold" in attrsLower ||
        "font-weight:700" in attrsLower || "font-weight: 700" in attrsLower ||
        "font-weight:600" in attrsLower || "font-weight: 600" in attrsLower) bits = bits or StyleBits.BOLD
    if ("text-align:center" in attrsLower || "text-align: center" in attrsLower ||
        "align=\"center\"" in attrsLower || "align='center'" in attrsLower ||
        "align=center" in attrsLower) bits = bits or StyleBits.CENTERED
    val pos = attrsLower.indexOf("font-size:")
    if (pos >= 0) {
        var p = pos + 10
        while (p < attrsLower.length && attrsLower[p] == ' ') p++
        var num = 0
        while (num < 20 && p < attrsLower.length && attrsLower[p] in '0'..'9') {
            num = num * 10 + (attrsLower[p++].code - 48)
        }
        if (num >= 20) bits = bits or StyleBits.LARGE_FONT
    }
    return bits
}

private val VOID_TAGS = "area base br col embed hr img input link meta param source track wbr".split(" ").toSet()
private val HIDDEN_TAGS = setOf("script", "style", "head", "title", "noscript")

private fun tagEnd(html: String, start: Int): Int {
    var quote: Char? = null
    for (i in start until html.length) {
        val c = html[i]
        if (quote != null) {
            if (quote == c) quote = null
        } else if (c == '>') return i
        else if (c == '\'' || c == '"') quote = c
    }
    return -1
}

private fun decodeEntity(ent: String): String? {
    if (!ent.startsWith("#")) return NAMED_ENTITIES[ent]
    val hex = ent.startsWith("#x") || ent.startsWith("#X")
    val alphabet = if (hex) "0123456789abcdefABCDEF" else "0123456789"
    val digits = ent.substring(if (hex) 2 else 1)
    if (digits.any { it !in alphabet }) return null
    val cp = digits.toIntOrNull(if (hex) 16 else 10) ?: return null
    return if (cp in 1..0x10FFFF && cp !in 0xD800..0xDFFF) String(Character.toChars(cp)) else null
}

internal fun streamHtmlToText(html: String): Pair<String, IntArray>? {
    val limit = 16384
    val outCps = IntArray(minOf(html.length, limit))
    val outStyles = IntArray(outCps.size)
    var total = 0
    // Track active flags separately so an unmatched close never scans the stack.
    val stylesByTag = HashMap<String, ArrayDeque<Int>>()
    val counts = IntArray(6)
    var curStyle = 0
    var skipTag: String? = null

    val n = html.length
    var i = 0
    while (i < n) {
        val ch = html[i]
        if (ch == '<') {
            if (html.startsWith("<!--", i)) {
                val endC = html.indexOf("-->", i + 4)
                i = if (endC < 0) n else endC + 3
                continue
            }
            if (skipTag != null && !html.startsWith("</", i)) { i++; continue }
            val gt = tagEnd(html, i + 1)
            if (gt < 0) break
            val tagRaw = html.substring(i + 1, gt).trim()
            i = gt + 1
            if (tagRaw.isEmpty() || tagRaw[0] == '!' || tagRaw[0] == '?') continue
            val isClose = tagRaw[0] == '/'
            var tagBody = if (isClose) tagRaw.substring(1).trim() else tagRaw
            val isSelfClose = tagBody.endsWith("/")
            if (isSelfClose) tagBody = tagBody.dropLast(1).trim()

            var sp = 0
            while (sp < tagBody.length && tagBody[sp] !in " \t\r\n/") sp++
            val tagName = asciiLower(tagBody.substring(0, sp))

            if (skipTag != null) {
                if (isClose && tagName == skipTag) skipTag = null
                continue
            }
            if (!isClose && tagName in HIDDEN_TAGS) {
                if (!isSelfClose) skipTag = tagName
                continue
            }
            if (tagName in BLOCK_TAGS && total > 0 && outCps[total - 1] != 10) {
                if (total == limit) return null
                outCps[total++] = 10
            }
            var bits: Int
            if (isClose) {
                bits = stylesByTag[tagName]?.removeLastOrNull() ?: continue
            } else if (!isSelfClose && tagName !in VOID_TAGS) {
                bits = if (sp < tagBody.length) parseStyleAttr(asciiLower(tagBody.substring(sp))) else 0
                if (tagName == "b" || tagName == "strong") bits = bits or StyleBits.BOLD
                else if (tagName == "h1" || tagName == "h2" || tagName == "h3") bits = bits or StyleBits.BOLD or StyleBits.LARGE_FONT
                else if (tagName == "a") bits = bits or StyleBits.IN_LINK
                else if (tagName == "code" || tagName == "kbd" || tagName == "pre") bits = bits or StyleBits.CODE_TAG
                if (bits != 0 || !stylesByTag[tagName].isNullOrEmpty()) {
                    stylesByTag.getOrPut(tagName) { ArrayDeque() }.addLast(bits)
                }
            } else continue
            while (bits != 0) {
                val bit = bits and -bits
                val pos = bit.countTrailingZeroBits()
                counts[pos] += if (isClose) -1 else 1
                curStyle = if (counts[pos] > 0) curStyle or bit else curStyle and bit.inv()
                bits = bits xor bit
            }
            continue
        }
        if (skipTag != null) { i++; continue }
        if (ch == '&') {
            var semi = i + 1
            val end = minOf(n, i + 12)
            while (semi < end && html[semi] != ';') semi++
            if (semi > i + 1 && semi < end) {
                val decoded = decodeEntity(html.substring(i + 1, semi))
                if (decoded != null) {
                    var k = 0
                    while (k < decoded.length) {
                        val cp = decoded.codePointAt(k)
                        if (total == limit) return null
                        outCps[total] = cp
                        outStyles[total++] = curStyle
                        k += Character.charCount(cp)
                    }
                    i = semi + 1
                    continue
                }
            }
        }
        val cp = html.codePointAt(i)
        if (total == limit) return null
        outCps[total] = cp
        outStyles[total++] = curStyle
        i += Character.charCount(cp)
    }

    var lineStart = 0
    while (lineStart < total) {
        var lineEnd = lineStart
        while (lineEnd < total && outCps[lineEnd] != 10) lineEnd++
        var nonWs = 0
        for (k in lineStart until lineEnd) {
            val c = outCps[k]
            if (c != 32 && c != 9 && c != 13) nonWs++
        }
        if (nonWs in 4..12) {
            for (k in lineStart until lineEnd) {
                val c = outCps[k]
                if (c != 32 && c != 9 && c != 13) outStyles[k] = outStyles[k] or StyleBits.ISOLATED_BLOCK
            }
        }
        lineStart = lineEnd + 1
    }

    return String(outCps, 0, total) to outStyles.copyOf(total)
}
