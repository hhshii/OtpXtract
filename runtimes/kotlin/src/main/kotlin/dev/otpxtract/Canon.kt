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
    val widths: IntArray,
    val digitScripts: IntArray,
    val srcStart: IntArray,   // Unicode codepoint offsets
    val srcEnd: IntArray,
    val u16Start: IntArray,   // UTF-16 char offsets for String.substring
    val u16End: IntArray,
    val rawUpper: BooleanArray,
    val styleBits: IntArray,
    val prefixWidth: IntArray,
    val sourceText: String,
    val digitCount: Int,
    val hasAt: Boolean,
    val hasHash: Boolean,
)

internal fun canonicalize(text: String, cann: CannTables, perCpStyles: IntArray? = null): CanonDoc {
    val n = text.length
    val cps = IntArray(n)
    val classes = IntArray(n)
    val widths = IntArray(n)
    val digitScripts = IntArray(n)
    val srcStart = IntArray(n)
    val srcEnd = IntArray(n)
    val u16Start = IntArray(n)
    val u16End = IntArray(n)
    val rawUpper = BooleanArray(n)
    val styleBits = IntArray(n)

    val asciiLut = cann.asciiLut
    var len = 0
    var u16Idx = 0
    var cpIdx = 0
    var digitCount = 0
    var hasAt = false
    var hasHash = false

    while (u16Idx < n) {
        val c0 = text[u16Idx].code
        val st = if (perCpStyles != null && cpIdx < perCpStyles.size) perCpStyles[cpIdx] else 0

        if (c0 < 128) {
            val entry = asciiLut[c0]
            val kind = entry ushr 20
            val curCpIdx = cpIdx++
            val curU16 = u16Idx++
            when (kind) {
                0 -> {
                    val f = entry and 0xFF
                    if (f == 64) hasAt = true else if (f == 35) hasHash = true
                    cps[len] = f; classes[len] = (entry ushr 8) and 0xFF; widths[len] = (entry ushr 16) and 3
                    digitScripts[len] = 0; srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1
                    u16Start[len] = curU16; u16End[len] = curU16 + 1
                    rawUpper[len] = ((entry ushr 18) and 1) != 0; styleBits[len] = st
                    len++
                }
                5 -> {
                    digitCount++
                    cps[len] = c0; classes[len] = ModelConstants.CC_DIGIT; widths[len] = 1
                    digitScripts[len] = 1; srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1
                    u16Start[len] = curU16; u16End[len] = curU16 + 1
                    rawUpper[len] = false; styleBits[len] = st
                    len++
                }
                2 -> {
                    if (len > 0 && classes[len - 1] != ModelConstants.CC_SPACE && classes[len - 1] != ModelConstants.CC_NEWLINE) {
                        cps[len] = 0x20; classes[len] = ModelConstants.CC_SPACE; widths[len] = 1
                        digitScripts[len] = 0; srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1
                        u16Start[len] = curU16; u16End[len] = curU16 + 1
                        rawUpper[len] = false; styleBits[len] = st
                        len++
                    }
                }
                3, 4 -> {
                    if (kind == 4 && u16Idx < n && text[u16Idx].code == 0x0A) continue
                    if (len > 0 && classes[len - 1] == ModelConstants.CC_SPACE) len--
                    if (len > 0) {
                        cps[len] = 0x0A; classes[len] = ModelConstants.CC_NEWLINE; widths[len] = 1
                        digitScripts[len] = 0; srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1
                        u16Start[len] = curU16; u16End[len] = curU16 + 1
                        rawUpper[len] = false; styleBits[len] = st
                        len++
                    }
                }
            }
            continue
        }

        val origCp = text.codePointAt(u16Idx)
        val step = Character.charCount(origCp)
        val curCpIdx = cpIdx++
        val curU16S = u16Idx
        u16Idx += step

        if (cann.isDrop(origCp)) continue

        if (origCp == 0x00A0 || origCp == 0x1680 ||
            (origCp in 0x2000..0x200A) || origCp == 0x202F || origCp == 0x205F || origCp == 0x3000) {
            if (len == 0 || classes[len - 1] == ModelConstants.CC_SPACE || classes[len - 1] == ModelConstants.CC_NEWLINE) continue
            cps[len] = 0x20; classes[len] = ModelConstants.CC_SPACE; widths[len] = 1; digitScripts[len] = 0
            srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1; u16Start[len] = curU16S; u16End[len] = u16Idx
            rawUpper[len] = false; styleBits[len] = st; len++
            continue
        }

        val nd = cann.ndDigitPacked(origCp)
        if (nd >= 0) {
            digitCount++
            cps[len] = 48 + (nd ushr 8); classes[len] = ModelConstants.CC_DIGIT; widths[len] = 1; digitScripts[len] = nd and 0xFF
            srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1; u16Start[len] = curU16S; u16End[len] = u16Idx
            rawUpper[len] = false; styleBits[len] = st; len++
            continue
        }

        val isUp = origCp in 0xFF21..0xFF3A
        val folded = cann.foldCp(origCp)
        val packed = cann.classifyPacked(folded)
        val cc = packed ushr 8
        val w = packed and 0xFF
        if (cc == ModelConstants.CC_SPACE) {
            if (len == 0 || classes[len - 1] == ModelConstants.CC_SPACE || classes[len - 1] == ModelConstants.CC_NEWLINE) continue
            cps[len] = 0x20; classes[len] = ModelConstants.CC_SPACE; widths[len] = 1; digitScripts[len] = 0
            srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1; u16Start[len] = curU16S; u16End[len] = u16Idx
            rawUpper[len] = false; styleBits[len] = st; len++
            continue
        }

        if (folded == 64) hasAt = true else if (folded == 35) hasHash = true
        cps[len] = folded; classes[len] = cc; widths[len] = w; digitScripts[len] = 0
        srcStart[len] = curCpIdx; srcEnd[len] = curCpIdx + 1; u16Start[len] = curU16S; u16End[len] = u16Idx
        rawUpper[len] = isUp; styleBits[len] = st; len++
    }

    while (len > 0 && (classes[len - 1] == ModelConstants.CC_SPACE || classes[len - 1] == ModelConstants.CC_NEWLINE)) len--

    val pw = IntArray(len + 1)
    var acc = 0
    for (i in 0 until len) {
        acc += widths[i]
        pw[i + 1] = acc
    }
    return CanonDoc(
        cps.copyOf(len), classes.copyOf(len), widths.copyOf(len), digitScripts.copyOf(len),
        srcStart.copyOf(len), srcEnd.copyOf(len), u16Start.copyOf(len), u16End.copyOf(len),
        rawUpper.copyOf(len), styleBits.copyOf(len), pw, text,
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
        var num = 0; var hasD = false
        while (p < attrsLower.length && attrsLower[p] in '0'..'9') {
            num = num * 10 + (attrsLower[p].code - 48); hasD = true; p++
        }
        if (hasD && num >= 20) bits = bits or StyleBits.LARGE_FONT
    }
    return bits
}

internal fun streamHtmlToText(html: String): Pair<String, IntArray> {
    val outCps = ArrayList<Int>(html.length / 2 + 16)
    val outStyles = ArrayList<Int>(html.length / 2 + 16)
    val styleStack = ArrayList<Pair<String, Int>>()
    var curStyle = 0
    var skipTag: String? = null

    fun recompute(): Int {
        var s = 0
        for (p in styleStack) s = s or p.second
        return s
    }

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
            val gt = html.indexOf('>', i + 1)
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
            val attrsLower = asciiLower(tagBody.substring(sp))

            if (skipTag != null) {
                if (isClose && tagName == skipTag) skipTag = null
                continue
            }
            if (!isClose && tagName in setOf("script", "style", "head", "title", "noscript")) {
                if (!isSelfClose) skipTag = tagName
                continue
            }
            if (tagName in BLOCK_TAGS) {
                if (outCps.isNotEmpty() && outCps[outCps.size - 1] != 10) {
                    outCps.add(10); outStyles.add(0)
                }
            }
            if (isClose) {
                for (idx in styleStack.size - 1 downTo 0) {
                    if (styleStack[idx].first == tagName) { styleStack.removeAt(idx); break }
                }
                curStyle = recompute()
            } else if (!isSelfClose) {
                var add = parseStyleAttr(attrsLower)
                if (tagName == "b" || tagName == "strong") add = add or StyleBits.BOLD
                else if (tagName == "h1" || tagName == "h2" || tagName == "h3") add = add or StyleBits.BOLD or StyleBits.LARGE_FONT
                else if (tagName == "a") add = add or StyleBits.IN_LINK
                else if (tagName == "code" || tagName == "kbd" || tagName == "pre") add = add or StyleBits.CODE_TAG
                if (add != 0) {
                    styleStack.add(tagName to add)
                    curStyle = curStyle or add
                }
            }
            continue
        }
        if (skipTag != null) { i++; continue }
        if (ch == '&') {
            val semi = html.indexOf(';', i + 1)
            if (semi > i + 1 && semi <= i + 11) {
                val ent = html.substring(i + 1, semi)
                var decoded: String? = null
                if (ent.startsWith("#x") || ent.startsWith("#X")) {
                    val v = ent.substring(2).toIntOrNull(16)
                    if (v != null && v > 0 && v <= 0x10FFFF && v !in 0xD800..0xDFFF) decoded = String(Character.toChars(v))
                } else if (ent.startsWith("#")) {
                    val v = ent.substring(1).toIntOrNull(10)
                    if (v != null && v > 0 && v <= 0x10FFFF && v !in 0xD800..0xDFFF) decoded = String(Character.toChars(v))
                } else {
                    decoded = NAMED_ENTITIES[ent]
                }
                if (decoded != null) {
                    var k = 0
                    while (k < decoded.length) {
                        val cp = decoded.codePointAt(k)
                        outCps.add(cp); outStyles.add(curStyle)
                        k += Character.charCount(cp)
                    }
                    i = semi + 1
                    continue
                }
            }
        }
        val cp = html.codePointAt(i)
        outCps.add(cp); outStyles.add(curStyle)
        i += Character.charCount(cp)
    }

    var lineStart = 0
    val total = outCps.size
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

    val sb = StringBuilder(outCps.size)
    for (cp in outCps) sb.appendCodePoint(cp)
    return sb.toString() to IntArray(outStyles.size) { outStyles[it] }
}
