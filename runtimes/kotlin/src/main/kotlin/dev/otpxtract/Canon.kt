package dev.otpxtract

internal object StyleBits {
    const val BOLD = 1; const val LARGE_FONT = 2; const val CENTERED = 4
    const val IN_LINK = 8; const val ISOLATED_BLOCK = 16; const val CODE_TAG = 32
}

internal class CanonDoc(
    val cps: IntArray,
    val classes: IntArray,
    val digitScripts: IntArray,
    val srcStart: IntArray,
    val u16Start: IntArray,
    private val sourceStyles: IntArray?,
    val prefixWidth: IntArray,
    val sourceText: String,
    val len: Int,
    val digitCount: Int,
    val hasAt: Boolean,
    val hasHash: Boolean,
    val unitWidth: Boolean,
) {
    fun sourceEnd(endCp: Int): Int = srcStart[endCp - 1] + 1
    fun utf16End(endCp: Int): Int {
        val last = u16Start[endCp - 1]
        return last + if (Character.isHighSurrogate(sourceText[last]) && last + 1 < sourceText.length &&
            Character.isLowSurrogate(sourceText[last + 1])) 2 else 1
    }
    fun inLink(start: Int, end: Int): Boolean {
        val st = sourceStyles ?: return false
        for (i in start until end) if ((st[srcStart[i]] and StyleBits.IN_LINK) != 0) return true
        return false
    }
    fun styleAt(index: Int): Int = sourceStyles?.get(srcStart[index]) ?: 0
}

// Per-thread reusable scratch buffers for zero-GC short-message extraction.
internal class Scratch {
    val cps = IntArray(256); val classes = IntArray(256); val digitScripts = IntArray(256)
    val srcStart = IntArray(256); val u16Start = IntArray(256); val prefixWidth = IntArray(257)
    val hits = HitBuffer(64)
    val feat = FeatureScratch()
}

internal val THREAD_SCRATCH: ThreadLocal<Scratch> = ThreadLocal.withInitial { Scratch() }

internal fun canonicalize(
    text: String, cann: CannTables, perCpStyles: IntArray? = null, scratch: Scratch? = null, codeOnly: Boolean = false,
): CanonDoc {
    val n = text.length
    return if (scratch != null && n <= 256) {
        canonicalizeInto(text, cann, perCpStyles, codeOnly, scratch.cps, scratch.classes, scratch.digitScripts, scratch.srcStart, scratch.u16Start, scratch.prefixWidth)
    } else {
        val empty = IntArray(0)
        canonicalizeInto(text, cann, perCpStyles, codeOnly, IntArray(n), IntArray(n), IntArray(n),
            if (codeOnly) empty else IntArray(n), if (codeOnly) empty else IntArray(n), IntArray(n + 1))
    }
}

private fun canonicalizeInto(
    text: String, cann: CannTables, perCpStyles: IntArray?, codeOnly: Boolean,
    cps: IntArray, classes: IntArray, digitScripts: IntArray, srcStart: IntArray, u16Start: IntArray, prefixWidth: IntArray,
): CanonDoc {
    val n = text.length; val trackSrc = !codeOnly
    val pData = cann.pageData; val pOff = cann.pageOff; val simple = cann.asciiSimple
    var len = 0; var u16Idx = 0; var cpIdx = 0; var digitCount = 0
    var hasAt = false; var hasHash = false; var unitWidth = true

    while (u16Idx < n) {
        val start = u16Idx
        val ch = text[u16Idx]
        val c0 = ch.code
        // Ultra-hot branchless printable ASCII fast path.
        if (simple && c0 in 33..126) {
            val e = pData[c0]
            val folded = e and 0x7F
            val script = (e ushr 8) and 0x7F
            if (script != 0) digitCount++
            else if (folded == 64) hasAt = true
            else if (folded == 35) hasHash = true
            cps[len] = folded; classes[len] = (e ushr 21) and 15
            digitScripts[len] = script or ((e ushr 23) and 0x80)
            if (trackSrc) { srcStart[len] = cpIdx++; u16Start[len] = start }
            if (!unitWidth) prefixWidth[len + 1] = prefixWidth[len] + 1
            len++; u16Idx++
            continue
        }
        val cp: Int
        if (c0 in 0xD800..0xDBFF && u16Idx + 1 < n) {
            val c1 = text[u16Idx + 1].code
            if (c1 in 0xDC00..0xDFFF) { cp = Character.toCodePoint(ch, text[u16Idx + 1]); u16Idx += 2 }
            else { cp = c0; u16Idx++ }
        } else { cp = c0; u16Idx++ }

        val source = if (trackSrc) cpIdx++ else 0
        val e = if (cp < 128) pData[cp] else pData[pOff[cp ushr 8] or (cp and 255)]
        val cc = (e ushr 21) and 15
        if (cc == CannTables.DROP_CC) continue
        if ((e and CannTables.IS_CR) != 0 && u16Idx < n && text[u16Idx] == '\n') continue
        if (cc == ModelConstants.CC_SPACE) {
            if (len == 0 || classes[len - 1] == ModelConstants.CC_SPACE || classes[len - 1] == ModelConstants.CC_NEWLINE) continue
            cps[len] = 32; classes[len] = ModelConstants.CC_SPACE; digitScripts[len] = 0
            if (trackSrc) { srcStart[len] = source; u16Start[len] = start }
            if (!unitWidth) prefixWidth[len + 1] = prefixWidth[len] + 1
            len++; continue
        }
        if (cc == ModelConstants.CC_NEWLINE && (e and CannTables.ASCII_NL) != 0) {
            if (len > 0 && classes[len - 1] == ModelConstants.CC_SPACE) len--
            if (len == 0) continue
        }
        val folded: Int; val script: Int; val width: Int
        if (cc == ModelConstants.CC_DIGIT) {
            folded = e and 0xFF; script = (e ushr 8) and 0x7F; width = 1; digitCount++
        } else {
            val fRaw = e and 0x1FFFFF
            folded = if (fRaw == 0) cp else fRaw
            script = (e ushr 23) and 0x80
            width = (e ushr 25) and 3
            if (width != 1 && unitWidth) {
                unitWidth = false
                for (k in 0..len) prefixWidth[k] = k
            }
            if (folded == 64) hasAt = true else if (folded == 35) hasHash = true
        }
        cps[len] = folded; classes[len] = cc; digitScripts[len] = script
        if (trackSrc) { srcStart[len] = source; u16Start[len] = start }
        if (!unitWidth) prefixWidth[len + 1] = prefixWidth[len] + width
        len++
    }
    while (len > 0 && (classes[len - 1] == ModelConstants.CC_SPACE || classes[len - 1] == ModelConstants.CC_NEWLINE)) len--
    return CanonDoc(cps, classes, digitScripts, srcStart, u16Start, perCpStyles, prefixWidth, text, len, digitCount, hasAt, hasHash, unitWidth)
}

private val NAMED_ENTITIES = mapOf(
    "amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\"", "apos" to "'",
    "nbsp" to " ", "ensp" to " ", "emsp" to " ", "thinsp" to " ", "ndash" to "-", "mdash" to "-", "minus" to "-",
    "copy" to "\u00A9", "reg" to "\u00AE", "trade" to "\u2122", "euro" to "\u20AC", "pound" to "\u00A3", "yen" to "\u00A5", "hellip" to "...",
    "auml" to "\u00E4", "ouml" to "\u00F6", "uuml" to "\u00FC", "Auml" to "\u00C4", "Ouml" to "\u00D6", "Uuml" to "\u00DC", "szlig" to "\u00DF",
    "eacute" to "\u00E9", "egrave" to "\u00E8", "ecirc" to "\u00EA", "aacute" to "\u00E1", "agrave" to "\u00E0", "acirc" to "\u00E2",
    "atilde" to "\u00E3", "Atilde" to "\u00C3", "oacute" to "\u00F3", "ograve" to "\u00F2", "ocirc" to "\u00F4", "otilde" to "\u00F5",
    "Otilde" to "\u00D5", "uacute" to "\u00FA", "ugrave" to "\u00F9", "ucirc" to "\u00FB", "iacute" to "\u00ED", "igrave" to "\u00EC",
    "icirc" to "\u00EE", "yacute" to "\u00FD", "oslash" to "\u00F8", "aring" to "\u00E5", "ntilde" to "\u00F1", "ccedil" to "\u00E7", "Eacute" to "\u00C9",
)
private val BLOCK_TAGS = "p div br tr td th li ul ol h1 h2 h3 h4 h5 h6 section article header footer table blockquote pre hr".split(' ').toHashSet()
private val VOID_TAGS = "area base br col embed hr img input link meta param source track wbr".split(' ').toHashSet()
private val HIDDEN_TAGS = "script style head title noscript".split(' ').toHashSet()

internal fun asciiLower(s: String): String {
    val sb = StringBuilder(s.length)
    for (i in s.indices) { val c = s[i].code; sb.append(if (c in 65..90) (c + 32).toChar() else s[i]) }
    return sb.toString()
}

private fun parseStyleAttr(a: String): Int {
    var bits = 0
    if ("font-weight:bold" in a || "font-weight: bold" in a || "font-weight:700" in a ||
        "font-weight: 700" in a || "font-weight:600" in a || "font-weight: 600" in a) bits = bits or StyleBits.BOLD
    if ("text-align:center" in a || "text-align: center" in a ||
        "align=\"center\"" in a || "align='center'" in a || "align=center" in a) bits = bits or StyleBits.CENTERED
    val pos = a.indexOf("font-size:")
    if (pos >= 0) {
        var p = pos + 10; while (p < a.length && a[p] == ' ') p++
        var num = 0; while (num < 20 && p < a.length && a[p] in '0'..'9') num = num * 10 + (a[p++].code - 48)
        if (num >= 20) bits = bits or StyleBits.LARGE_FONT
    }
    return bits
}

private fun tagEnd(html: String, start: Int): Int {
    var quote = '\u0000'
    for (i in start until html.length) {
        val c = html[i]
        if (quote != '\u0000') { if (quote == c) quote = '\u0000' }
        else if (c == '>') return i
        else if (c == '\'' || c == '"') quote = c
    }
    return -1
}

private fun decodeEntity(ent: String): String? {
    if (!ent.startsWith("#")) return NAMED_ENTITIES[ent]
    val hex = ent.startsWith("#x") || ent.startsWith("#X")
    val digits = ent.substring(if (hex) 2 else 1)
    if (digits.isEmpty() || digits.any { c -> if (hex) !(c in '0'..'9' || c in 'a'..'f' || c in 'A'..'F') else c !in '0'..'9' }) return null
    val cp = digits.toIntOrNull(if (hex) 16 else 10) ?: return null
    return if (cp in 1..0x10FFFF && cp !in 0xD800..0xDFFF) String(Character.toChars(cp)) else null
}

internal fun streamHtmlToText(html: String): Pair<String, IntArray>? {
    val limit = 16384
    val outCps = IntArray(minOf(html.length, limit))
    val outStyles = IntArray(outCps.size)
    var total = 0
    val stylesByTag = HashMap<String, ArrayDeque<Int>>()
    val counts = IntArray(6); var curStyle = 0; var skipTag: String? = null
    val n = html.length; var i = 0
    while (i < n) {
        val ch = html[i]
        if (ch == '<') {
            if (html.startsWith("<!--", i)) { val e = html.indexOf("-->", i + 4); i = if (e < 0) n else e + 3; continue }
            if (skipTag != null && !html.startsWith("</", i)) { i++; continue }
            val gt = tagEnd(html, i + 1); if (gt < 0) break
            val tagRaw = html.substring(i + 1, gt).trim(); i = gt + 1
            if (tagRaw.isEmpty() || tagRaw[0] == '!' || tagRaw[0] == '?') continue
            val isClose = tagRaw[0] == '/'
            var body = if (isClose) tagRaw.substring(1).trim() else tagRaw
            val selfClose = body.endsWith("/")
            if (selfClose) body = body.dropLast(1).trim()
            var sp = 0; while (sp < body.length && body[sp] !in " \t\r\n/") sp++
            val tag = asciiLower(body.substring(0, sp))
            if (skipTag != null) { if (isClose && tag == skipTag) skipTag = null; continue }
            if (!isClose && tag in HIDDEN_TAGS) { if (!selfClose) skipTag = tag; continue }
            if (tag in BLOCK_TAGS && total > 0 && outCps[total - 1] != 10) {
                if (total == limit) return null
                outCps[total++] = 10
            }
            var bits: Int
            if (isClose) {
                bits = stylesByTag[tag]?.removeLastOrNull() ?: continue
            } else if (!selfClose && tag !in VOID_TAGS) {
                bits = if (sp < body.length) parseStyleAttr(asciiLower(body.substring(sp))) else 0
                when (tag) {
                    "b", "strong" -> bits = bits or StyleBits.BOLD
                    "h1", "h2", "h3" -> bits = bits or StyleBits.BOLD or StyleBits.LARGE_FONT
                    "a" -> bits = bits or StyleBits.IN_LINK
                    "code", "kbd", "pre" -> bits = bits or StyleBits.CODE_TAG
                }
                if (bits != 0 || !stylesByTag[tag].isNullOrEmpty()) stylesByTag.getOrPut(tag) { ArrayDeque() }.addLast(bits)
            } else continue
            while (bits != 0) {
                val bit = bits and -bits; val pos = bit.countTrailingZeroBits()
                counts[pos] += if (isClose) -1 else 1
                curStyle = if (counts[pos] > 0) curStyle or bit else curStyle and bit.inv()
                bits = bits xor bit
            }
            continue
        }
        if (skipTag != null) { i++; continue }
        if (ch == '&') {
            var semi = i + 1; val end = minOf(n, i + 12)
            while (semi < end && html[semi] != ';') semi++
            if (semi > i + 1 && semi < end) {
                val dec = decodeEntity(html.substring(i + 1, semi))
                if (dec != null) {
                    var k = 0
                    while (k < dec.length) {
                        val cp = dec.codePointAt(k)
                        if (total == limit) return null
                        outCps[total] = cp; outStyles[total++] = curStyle
                        k += Character.charCount(cp)
                    }
                    i = semi + 1; continue
                }
            }
        }
        val cp = html.codePointAt(i)
        if (total == limit) return null
        outCps[total] = cp; outStyles[total++] = curStyle
        i += Character.charCount(cp)
    }
    var lineStart = 0
    while (lineStart < total) {
        var lineEnd = lineStart; while (lineEnd < total && outCps[lineEnd] != 10) lineEnd++
        var nonWs = 0
        for (k in lineStart until lineEnd) { val c = outCps[k]; if (c != 32 && c != 9 && c != 13) nonWs++ }
        if (nonWs in 4..12) {
            for (k in lineStart until lineEnd) {
                val c = outCps[k]; if (c != 32 && c != 9 && c != 13) outStyles[k] = outStyles[k] or StyleBits.ISOLATED_BLOCK
            }
        }
        lineStart = lineEnd + 1
    }
    return String(outCps, 0, total) to outStyles.copyOf(total)
}
