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
)

internal fun canonicalize(text: String, cann: CannTables, perCpStyles: IntArray? = null): CanonDoc {
    val n = text.length
    val cps = ArrayList<Int>(n)
    val classes = ArrayList<Int>(n)
    val widths = ArrayList<Int>(n)
    val digitScripts = ArrayList<Int>(n)
    val srcStart = ArrayList<Int>(n)
    val srcEnd = ArrayList<Int>(n)
    val u16Start = ArrayList<Int>(n)
    val u16End = ArrayList<Int>(n)
    val rawUpper = ArrayList<Boolean>(n)
    val styleBits = ArrayList<Int>(n)

    fun popLast() {
        val last = cps.size - 1
        cps.removeAt(last); classes.removeAt(last); widths.removeAt(last); digitScripts.removeAt(last)
        srcStart.removeAt(last); srcEnd.removeAt(last); u16Start.removeAt(last); u16End.removeAt(last)
        rawUpper.removeAt(last); styleBits.removeAt(last)
    }

    var u16Idx = 0
    var cpIdx = 0
    while (u16Idx < n) {
        var origCp = text.codePointAt(u16Idx)
        val step = Character.charCount(origCp)
        val curCpIdx = cpIdx
        val curU16S = u16Idx
        val curU16E = u16Idx + step
        val st = if (perCpStyles != null && curCpIdx < perCpStyles.size) perCpStyles[curCpIdx] else 0

        u16Idx += step
        cpIdx += 1

        if (origCp == 0x0D) {
            if (u16Idx < n && text[u16Idx].code == 0x0A) continue
            origCp = 0x0A
        }
        if (cann.isDrop(origCp)) continue

        if (origCp == 0x20 || origCp == 0x09 || origCp == 0x00A0 || origCp == 0x1680 ||
            (origCp in 0x2000..0x200A) || origCp == 0x202F || origCp == 0x205F || origCp == 0x3000) {
            if (classes.isEmpty() || classes[classes.size - 1] == ModelConstants.CC_SPACE || classes[classes.size - 1] == ModelConstants.CC_NEWLINE) {
                continue
            }
            cps.add(0x20); classes.add(ModelConstants.CC_SPACE); widths.add(1); digitScripts.add(0)
            srcStart.add(curCpIdx); srcEnd.add(curCpIdx + 1); u16Start.add(curU16S); u16End.add(curU16E)
            rawUpper.add(false); styleBits.add(st)
            continue
        }

        if (origCp == 0x0A) {
            if (classes.isNotEmpty() && classes[classes.size - 1] == ModelConstants.CC_SPACE) popLast()
            if (cps.isEmpty()) continue
            cps.add(0x0A); classes.add(ModelConstants.CC_NEWLINE); widths.add(1); digitScripts.add(0)
            srcStart.add(curCpIdx); srcEnd.add(curCpIdx + 1); u16Start.add(curU16S); u16End.add(curU16E)
            rawUpper.add(false); styleBits.add(st)
            continue
        }

        val nd = cann.ndDigitPacked(origCp)
        if (nd >= 0) {
            cps.add(48 + (nd ushr 8)); classes.add(ModelConstants.CC_DIGIT); widths.add(1); digitScripts.add(nd and 0xFF)
            srcStart.add(curCpIdx); srcEnd.add(curCpIdx + 1); u16Start.add(curU16S); u16End.add(curU16E)
            rawUpper.add(false); styleBits.add(st)
            continue
        }

        val isUp = (origCp in 65..90) || (origCp in 0xFF21..0xFF3A)
        val folded = cann.foldCp(origCp)
        val packed = cann.classifyPacked(folded)
        val cc = packed ushr 8
        val w = packed and 0xFF
        if (cc == ModelConstants.CC_SPACE) {
            if (classes.isEmpty() || classes[classes.size - 1] == ModelConstants.CC_SPACE || classes[classes.size - 1] == ModelConstants.CC_NEWLINE) {
                continue
            }
            cps.add(0x20); classes.add(ModelConstants.CC_SPACE); widths.add(1); digitScripts.add(0)
            srcStart.add(curCpIdx); srcEnd.add(curCpIdx + 1); u16Start.add(curU16S); u16End.add(curU16E)
            rawUpper.add(false); styleBits.add(st)
            continue
        }

        cps.add(folded); classes.add(cc); widths.add(w); digitScripts.add(0)
        srcStart.add(curCpIdx); srcEnd.add(curCpIdx + 1); u16Start.add(curU16S); u16End.add(curU16E)
        rawUpper.add(isUp); styleBits.add(st)
    }

    while (classes.isNotEmpty() && (classes[classes.size - 1] == ModelConstants.CC_SPACE || classes[classes.size - 1] == ModelConstants.CC_NEWLINE)) {
        popLast()
    }

    val sz = cps.size
    val pw = IntArray(sz + 1)
    var acc = 0
    for (i in 0 until sz) {
        acc += widths[i]
        pw[i + 1] = acc
    }
    return CanonDoc(
        IntArray(sz) { cps[it] },
        IntArray(sz) { classes[it] },
        IntArray(sz) { widths[it] },
        IntArray(sz) { digitScripts[it] },
        IntArray(sz) { srcStart[it] },
        IntArray(sz) { srcEnd[it] },
        IntArray(sz) { u16Start[it] },
        IntArray(sz) { u16End[it] },
        BooleanArray(sz) { rawUpper[it] },
        IntArray(sz) { styleBits[it] },
        pw,
        text,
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
    "aacute" to "\u00E1", "agrave" to "\u00E0", "oacute" to "\u00F3",
    "uacute" to "\u00FA", "iacute" to "\u00ED", "ntilde" to "\u00F1",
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
