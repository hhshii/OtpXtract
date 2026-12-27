package dev.otpxtract

internal object ModelConstants {
    const val FORMAT_MAJOR = 1; const val FEATURE_SET_V1 = 1; const val FEATURE_COUNT = 48
    const val FLAG_DEFAULT_ALPHANUMERIC = 1
    const val CC_OTHER = 0; const val CC_SPACE = 1; const val CC_NEWLINE = 2; const val CC_DIGIT = 3
    const val CC_ASCII_LETTER = 4; const val CC_OTHER_LETTER = 5; const val CC_LETTER_CONT = 6
    const val CC_CURRENCY = 7; const val CC_CLAUSE_HARD = 8; const val CC_COLON = 9
    const val CC_OPEN_BRACKET = 10; const val CC_CLOSE_BRACKET = 11
    const val CAT_STRONG_LABEL = 0; const val CAT_SHORT_LABEL = 1; const val CAT_WEAK_LABEL = 2
    const val CAT_AUTH_PURPOSE = 3; const val CAT_INPUT_ACTION = 4; const val CAT_EXPIRY = 5
    const val CAT_SECRECY = 6; const val CAT_REF_BEFORE = 7; const val CAT_REF_AFTER = 8
    const val CAT_OTHER_PURPOSE = 9; const val CAT_DESTINATION = 10; const val CAT_PASSIVE_STATUS = 11
    const val CAT_DISTRACTION = 12; const val CAT_UNIT_TIME = 13; const val CAT_COPULA = 14
    const val CAT_ALTERNATIVE = 15; const val CAT_LIST_INTRO = 16; const val CAT_CHANGE_CONTACT = 17
    const val CAT_APPROVAL = 18
}

private val B64_LUT = IntArray(128) { -1 }.apply {
    val a = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    for (i in a.indices) this[a[i].code] = i
}

internal fun decodeBase64Chunks(chunks: Array<String>): ByteArray {
    var clean = 0; var pad = 0
    for (s in chunks) for (i in s.indices) {
        val c = s[i].code
        if (c == 61) pad++ else if (c < 128 && B64_LUT[c] >= 0) clean++
    }
    val outLen = ((clean + pad) shr 2) * 3 - pad
    val out = ByteArray(outLen)
    var oi = 0; var acc = 0; var bits = 0
    outer@ for (s in chunks) for (i in s.indices) {
        val c = s[i].code
        if (c == 61) break@outer
        if (c >= 128) continue
        val v = B64_LUT[c]; if (v < 0) continue
        acc = (acc shl 6) or v; bits += 6
        if (bits >= 8) { bits -= 8; if (oi < outLen) out[oi++] = ((acc shr bits) and 0xFF).toByte() }
    }
    return out
}

internal fun decompressLzss(data: ByteArray): ByteArray {
    require(data.size >= 4) { "LZSS truncated" }
    val outLen = u32(data, 0).toInt()
    require(outLen >= 0 && outLen <= 9L * (data.size - 4)) { "Invalid LZSS length" }
    val out = ByteArray(outLen)
    var inp = 4; var op = 0
    while (op < outLen) {
        require(inp < data.size) { "LZSS flags truncated" }
        val flags = data[inp++].toInt() and 0xFF
        var bit = 0
        while (bit < 8 && op < outLen) {
            if ((flags and (1 shl bit)) == 0) {
                require(inp < data.size) { "LZSS literal truncated" }
                out[op++] = data[inp++]
            } else {
                require(inp <= data.size - 2) { "LZSS match truncated" }
                val tok = (data[inp].toInt() and 0xFF) or ((data[inp + 1].toInt() and 0xFF) shl 8)
                inp += 2
                val dist = (tok ushr 4) + 1; val mlen = (tok and 0x0F) + 3
                require(dist <= op && mlen <= outLen - op) { "Invalid LZSS match" }
                val src = op - dist
                for (k in 0 until mlen) out[op + k] = out[src + k]
                op += mlen
            }
            bit++
        }
    }
    return out
}

private val CRC_TABLE = IntArray(256) { i ->
    var c = i
    repeat(8) { c = if ((c and 1) != 0) (0xEDB88320.toInt() xor (c ushr 1)) else (c ushr 1) }
    c
}

private fun crc32(b: ByteArray, start: Int): Long {
    var c = -1
    for (i in start until b.size) c = CRC_TABLE[(c xor (b[i].toInt() and 0xFF)) and 0xFF] xor (c ushr 8)
    return (c xor -1).toLong() and 0xFFFFFFFFL
}

private fun u8(b: ByteArray, o: Int): Int = b[o].toInt() and 0xFF
private fun u16(b: ByteArray, o: Int): Int = u8(b, o) or (u8(b, o + 1) shl 8)
private fun i16(b: ByteArray, o: Int): Int = u8(b, o) or (b[o + 1].toInt() shl 8)
private fun u24(b: ByteArray, o: Int): Int = u8(b, o) or (u8(b, o + 1) shl 8) or (u8(b, o + 2) shl 16)
private fun i32(b: ByteArray, o: Int): Int = u8(b, o) or (u8(b, o + 1) shl 8) or (u8(b, o + 2) shl 16) or (b[o + 3].toInt() shl 24)
private fun u32(b: ByteArray, o: Int): Long = i32(b, o).toLong() and 0xFFFFFFFFL

// Pre-resolved flat paged CANN lookup table (page 0 at offset 0 for direct ASCII indexing).
// Bit layout: [0..20]=folded (or 0=identity; digits: [0..7]=ascii digit, [8..14]=script),
// [21..24]=cc (15=DROP), [25..26]=width, [27]=IS_CR, [28]=ASCII_NL, [29]=IS_DIGIT.
internal class CannTables(payload: ByteArray) {
    companion object {
        const val DROP_CC = 15
        const val IS_CR = 1 shl 27
        const val ASCII_NL = 1 shl 28
        const val IS_DIGIT = 1 shl 29
        private const val RAW_DROP = 1 shl 30
        private const val RAW_DIGIT = 1 shl 29
    }

    val pageOff = IntArray(0x1100)
    val pageData: IntArray
    val asciiSimple: Boolean

    init {
        var off = 0
        fun readUleb(): Int {
            var v = 0; var sh = 0
            while (true) {
                require(off < payload.size && sh <= 21) { "Invalid CANN integer" }
                val b = u8(payload, off++)
                v = v or ((b and 0x7F) shl sh)
                if ((b and 0x80) == 0) return v
                sh += 7
            }
        }
        fun readCount(): Int = readUleb().also { require(it <= (payload.size - off) / 2) { "Invalid CANN count" } }
        fun readSleb(): Int { val u = readUleb(); return (u ushr 1) xor -(u and 1) }
        fun readByte(): Int { require(off < payload.size) { "CANN truncated" }; return u8(payload, off++) }

        val uniform = arrayOfNulls<IntArray>(256)
        fun shared(cw: Int): IntArray = uniform[cw] ?: IntArray(256) { cw }.also { uniform[cw] = it }
        val rawPages = Array(0x1100) { shared(1) }
        fun writable(page: Int): IntArray {
            val row = rawPages[page]
            if (row[0] < 256 && row === uniform[row[0]]) rawPages[page] = row.copyOf()
            return rawPages[page]
        }
        fun set(cp: Int, action: Int) {
            val row = writable(cp ushr 8); val i = cp and 255
            if ((row[i] and RAW_DIGIT) == 0) row[i] = action or (row[i] and (RAW_DROP or 255))
        }
        fun fold(cp: Int, dst: Int) = set(cp, (dst + 1) shl 8)
        fun digits(zero: Int, script: Int) {
            for (i in 0..9) set(zero + i, RAW_DIGIT or (script shl 16) or ((48 + i) shl 8))
        }

        var prev = 0
        repeat(readCount()) { i ->
            val start = prev + readUleb(); val end = start + readUleb(); val cw = readByte()
            require(end <= 0x10FFFF && (i == 0 || start > prev)) { "Invalid CANN class" }
            for (p in (start ushr 8)..(end ushr 8)) {
                val lo = maxOf(0, start - p * 256); val hi = minOf(256, end + 1 - p * 256)
                if (lo == 0 && hi == 256) rawPages[p] = shared(cw) else writable(p).fill(cw, lo, hi)
            }
            prev = end
        }
        prev = 0
        repeat(readCount()) { i ->
            val start = prev + readUleb(); val end = start + readUleb()
            require(end <= 0x10FFFF && (i == 0 || start > prev)) { "Invalid CANN drop" }
            for (cp in start..end) set(cp, RAW_DROP)
            prev = end
        }
        digits(48, 1); digits(0xFF10, 2)
        prev = 0
        repeat(readCount()) { i ->
            val zero = prev + readUleb(); val script = readByte()
            require(script > 0 && zero + 9 <= 0x10FFFF && (i == 0 || zero > prev)) { "Invalid CANN digit" }
            if (zero >= 0x660) digits(zero, script)
            prev = zero
        }
        for (cp in 65..90) fold(cp, cp + 32)
        prev = 0
        repeat(readCount()) { i ->
            val start = prev + readUleb(); val end = start + readUleb(); val stride = readByte(); val delta = readSleb()
            require(stride > 0 && end <= 0x10FFFF && (i == 0 || start > prev) &&
                start + delta >= 0 && end + delta <= 0x10FFFF) { "Invalid CANN fold run" }
            for (cp in start..end step stride) if (cp >= 128) fold(cp, cp + delta)
            prev = start
        }
        prev = 0
        repeat(readCount()) { i ->
            val src = prev + readUleb(); val dst = src + readSleb()
            require(src <= 0x10FFFF && (i == 0 || src > prev) && dst in 0..0x10FFFF && (src >= 128 || dst < 128)) { "Invalid CANN fold" }
            fold(src, dst)
            prev = src
        }

        // Pre-resolve every raw entry into flat deduplicated pages with page 0 at offset 0.
        fun rawAt(cp: Int): Int = rawPages[cp ushr 8][cp and 255]
        fun resolve(cp: Int, raw: Int): Int {
            if (cp == 13) return IS_CR or ASCII_NL or (1 shl 25) or (ModelConstants.CC_NEWLINE shl 21) or 10
            if ((raw and RAW_DROP) != 0) return DROP_CC shl 21
            if (cp == 10) return ASCII_NL or (1 shl 25) or (ModelConstants.CC_NEWLINE shl 21) or 10
            if ((raw and RAW_DIGIT) != 0) {
                val script = (raw ushr 16) and 0x7F; val digit = (raw ushr 8) and 0xFF
                return IS_DIGIT or (1 shl 25) or (ModelConstants.CC_DIGIT shl 21) or (script shl 8) or digit
            }
            if (cp == 9 || cp == 32 || cp == 0xA0 || cp == 0x1680 || cp in 0x2000..0x200A ||
                cp == 0x202F || cp == 0x205F || cp == 0x3000) {
                return (1 shl 25) or (ModelConstants.CC_SPACE shl 21) or 32
            }
            var folded = 0; var cw = raw and 255
            if (raw >= 256) {
                folded = (raw ushr 8) - 1
                cw = rawAt(folded) and 255
            }
            val cc = cw ushr 2; val width = cw and 3
            val nlBit = if (cc == ModelConstants.CC_NEWLINE && cp < 128) ASCII_NL else 0
            val upperBit = if (cp in 65..90 || cp in 0xFF21..0xFF3A) (1 shl 30) else 0
            return upperBit or nlBit or (width shl 25) or (cc shl 21) or folded
        }

        val page0 = IntArray(256) { resolve(it, rawAt(it)) }
        var simple = true
        for (cp in 33..126) {
            val e = page0[cp]; val cc = (e ushr 21) and 15; val w = (e ushr 25) and 3
            if (cc == DROP_CC || cc == ModelConstants.CC_SPACE || cc == ModelConstants.CC_NEWLINE ||
                w != 1 || (e and (IS_CR or ASCII_NL)) != 0) { simple = false; break }
            if (cc != ModelConstants.CC_DIGIT) {
                val f = e and 0x1FFFFF
                val target = if (f == 0) cp else f
                if (target !in 1..127) { simple = false; break }
                page0[cp] = (e and 0x1FFFFF.inv()) or target
            }
        }
        asciiSimple = simple

        val chunks = ArrayList<IntArray>(64).apply { add(page0) }
        val uniformOff = IntArray(256) { -1 }
        pageOff[0] = 0
        for (p in 1 until 0x1100) {
            val row = rawPages[p]
            val isUnif = row[0] < 256 && row === uniform[row[0]] && p != 0x20 && p != 0x16 && p != 0x30
            if (isUnif) {
                val cw = row[0]
                var uOff = uniformOff[cw]
                if (uOff < 0) {
                    uOff = chunks.size shl 8
                    uniformOff[cw] = uOff
                    val resolved = ((cw and 3) shl 25) or ((cw ushr 2) shl 21)
                    chunks.add(IntArray(256) { resolved })
                }
                pageOff[p] = uOff
            } else {
                pageOff[p] = chunks.size shl 8
                val base = p shl 8
                chunks.add(IntArray(256) { resolve(base or it, row[it]) })
            }
        }
        pageData = IntArray(chunks.size shl 8)
        for (i in chunks.indices) chunks[i].copyInto(pageData, i shl 8)
    }

    fun entry(cp: Int): Int = if (cp < 128) pageData[cp] else pageData[pageOff[cp ushr 8] or (cp and 255)]
}

// Compact hybrid O(1) DFA Aho-Corasick automaton:
// Unused bytes map to symbol 0 (instant state 0 reset). Root and multi-child states get dense
// fail-merged DFA rows; leaves inherit their fail ancestor; single-child states match inline.
internal class ACAutomaton(payload: ByteArray) {
    val byteToSym = IntArray(256)
    val rowOff: IntArray
    val dfa: IntArray
    val singleSym: IntArray
    val singleNext: IntArray
    val fail: IntArray
    val outStart: IntArray
    val outCatMask: IntArray
    val outCpLen: IntArray
    val outFlags: IntArray

    init {
        var off = 0
        require(payload.size >= 6) { "LEXI truncated" }
        val categories = u16(payload, 0)
        require(categories <= 32) { "Invalid LEXI category count" }
        val entryCount = u32(payload, 2).toInt()
        require(entryCount in 0..(payload.size - 6) / 3) { "Invalid LEXI count" }
        off += 6

        val terms = ArrayList<ByteArray>(entryCount)
        val masks = IntArray(entryCount); val lengths = IntArray(entryCount); val boundaries = IntArray(entryCount)
        val seenByte = BooleanArray(256)
        var prevTerm = ByteArray(0)
        for (e in 0 until entryCount) {
            require(off <= payload.size - 3) { "LEXI truncated" }
            val plen = u8(payload, off); val slen = u8(payload, off + 1); val meta = u8(payload, off + 2)
            off += 3
            val flags = if ((meta and 0x80) != 0) 1 else 0
            val catMask = if ((meta and 0x40) == 0) {
                require((meta and 0x3F) < categories) { "Invalid LEXI category" }
                1 shl (meta and 0x3F)
            } else {
                require(off <= payload.size - 3) { "LEXI mask truncated" }
                u24(payload, off).also { off += 3 }
            }
            require(plen <= prevTerm.size && plen + slen <= 255 && off <= payload.size - slen) { "Invalid LEXI term" }
            val term = ByteArray(plen + slen)
            if (plen > 0) prevTerm.copyInto(term, 0, 0, plen)
            if (slen > 0) payload.copyInto(term, plen, off, off + slen)
            off += slen
            var k = plen
            while (k < prevTerm.size && k < term.size && prevTerm[k] == term[k]) k++
            require(k < term.size && (k == prevTerm.size || u8(term, k) > u8(prevTerm, k))) { "Invalid LEXI order" }
            prevTerm = term
            var cpLen = 0
            for (rawB in term) {
                val ub = rawB.toInt() and 0xFF
                seenByte[ub] = true
                if ((ub and 0xC0) != 0x80) cpLen++
            }
            terms.add(term); masks[e] = catMask; lengths[e] = cpLen; boundaries[e] = flags
        }

        var nextSym = 1
        for (b in 0..255) if (seenByte[b]) byteToSym[b] = nextSym++
        var shift = 1; while ((1 shl shift) < nextSym) shift++
        val stride = 1 shl shift

        val capacity = 1 + payload.size - 6 - 3 * entryCount
        val labels = ByteArray(capacity); val starts = IntArray(capacity + 1)
        val rawFail = IntArray(capacity); val rootNext = IntArray(256)
        val rawOutStart = IntArray(capacity + 1)
        val first = IntArray(capacity); val stop = IntArray(capacity)
        val entries = ArrayList<Int>(entryCount)
        stop[0] = entryCount
        var count = 1; var state = 0; var depth = 0

        fun trieStep(stIn: Int, b: Int): Int {
            var st = stIn
            while (st != 0) {
                for (k in starts[st] until starts[st + 1]) if (u8(labels, k) == b) return k
                st = rawFail[st]
            }
            return rootNext[b]
        }

        while (state < count) {
            val levelEnd = count
            while (state < levelEnd) {
                val suffix = rawFail[state]
                for (j in rawOutStart[suffix] until rawOutStart[suffix + 1]) entries.add(entries[j])
                var i = first[state]
                if (i < stop[state] && terms[i].size == depth) entries.add(i++)
                rawOutStart[state + 1] = entries.size
                starts[state] = count
                while (i < stop[state]) {
                    val b = u8(terms[i], depth)
                    first[count] = i++
                    while (i < stop[state] && u8(terms[i], depth) == b) i++
                    stop[count] = i; labels[count] = b.toByte()
                    if (state == 0) rootNext[b] = count else rawFail[count] = trieStep(suffix, b)
                    count++
                }
                starts[state + 1] = count
                state++
            }
            depth++
        }

        var denseCount = 1
        for (s in 1 until count) if (starts[s + 1] - starts[s] >= 2) denseCount++
        rowOff = IntArray(count) { -1 }
        dfa = IntArray(denseCount * stride)
        singleSym = IntArray(count); singleNext = IntArray(count); fail = IntArray(count)
        fun tag(st: Int): Int = if (rawOutStart[st] < rawOutStart[st + 1]) (st or Int.MIN_VALUE) else st
        rowOff[0] = 0
        for (b in 0..255) { val sym = byteToSym[b]; if (sym != 0) dfa[sym] = tag(rootNext[b]) }

        fun stepResolved(stIn: Int, sym: Int): Int {
            var st = stIn
            while (true) {
                val r = rowOff[st]
                if (r >= 0) return dfa[r or sym]
                if (singleSym[st] == sym) return singleNext[st]
                st = fail[st]
            }
        }

        var dOff = stride
        for (s in 1 until count) {
            val lo = starts[s]; val hi = starts[s + 1]; val deg = hi - lo; val f = rawFail[s]
            if (deg >= 2) {
                rowOff[s] = dOff
                val fOff = rowOff[f]
                if (fOff >= 0) dfa.copyInto(dfa, dOff, fOff, fOff + nextSym)
                else for (sym in 1 until nextSym) dfa[dOff or sym] = stepResolved(f, sym)
                for (k in lo until hi) dfa[dOff or byteToSym[u8(labels, k)]] = tag(k)
                dOff += stride
            } else if (deg == 1) {
                singleSym[s] = byteToSym[u8(labels, lo)]
                singleNext[s] = tag(lo)
                fail[s] = f
            } else {
                rowOff[s] = rowOff[f]; singleSym[s] = singleSym[f]
                singleNext[s] = singleNext[f]; fail[s] = fail[f]
            }
        }

        outStart = rawOutStart.copyOf(count + 1)
        outCatMask = IntArray(entries.size) { masks[entries[it]] }
        outCpLen = IntArray(entries.size) { lengths[entries[it]] }
        outFlags = IntArray(entries.size) { boundaries[entries[it]] }
    }

    fun stepRaw(stIn: Int, b: Int): Int {
        val sym = byteToSym[b]
        if (sym == 0) return 0
        var st = stIn; var r = rowOff[st]
        if (r >= 0) return dfa[r or sym]
        while (true) {
            if (singleSym[st] == sym) return singleNext[st]
            st = fail[st]; r = rowOff[st]
            if (r >= 0) return dfa[r or sym]
        }
    }

    fun step(stIn: Int, b: Int): Int = stepRaw(stIn, b) and 0x7FFFFFFF
}

// Single-Int packed GBDT head: leaf < 0 (signed 16-bit Q10 in low 16 bits),
// split >= 0: [24..30]=feature, [16..23]=threshold, [0..7]=rightDelta.
internal class TreeHead(
    private val baseLogitQ10: Int,
    private val roots: IntArray,
    private val nodes: IntArray,
    private val tailMax: IntArray,
    private val tailMin: IntArray,
) {
    fun scoreQ10(features: IntArray, fOff: Int = 0): Int {
        var total = baseLogitQ10
        val nd = nodes
        for (root in roots) {
            var idx = root
            while (true) {
                val node = nd[idx]
                if (node < 0) { total += (node shl 16) shr 16; break }
                idx = if (features[fOff + (node ushr 24)] <= ((node ushr 16) and 0xFF)) idx + 1 else idx + (node and 0xFF)
            }
        }
        return total
    }

    fun meetsThreshold(features: IntArray, fOff: Int, cutoff: Int): Boolean {
        var total = baseLogitQ10
        val nd = nodes; val rts = roots; val n = rts.size
        var t = 0
        while (t < n) {
            val end = minOf(t + 4, n)
            while (t < end) {
                var idx = rts[t++]
                while (true) {
                    val node = nd[idx]
                    if (node < 0) { total += (node shl 16) shr 16; break }
                    idx = if (features[fOff + (node ushr 24)] <= ((node ushr 16) and 0xFF)) idx + 1 else idx + (node and 0xFF)
                }
            }
            if (total + tailMax[t] < cutoff) return false
            if (total + tailMin[t] >= cutoff) return true
        }
        return total >= cutoff
    }
}

internal data class DecisionThresholds(
    val acceptLogitQ10: Int, val acceptLogitAlphaQ10: Int, val conflictLogitQ10: Int,
    val floorLogitQ10: Int, val minMarginQ10: Int, val maxCandidates: Int,
)

class OtpModel private constructor(
    val formatMajor: Int, val formatMinor: Int, val featureSet: Int, val flags: Int,
    val modelVersion: Long, val unicodeVersion: Long,
    internal val sameClauseMaxWidth: Int, internal val crossClauseMaxWidth: Int,
    internal val featureCount: Int, internal val defaultAlphanumeric: Boolean,
    internal val cann: CannTables, internal val automaton: ACAutomaton,
    internal val codeHead: TreeHead, internal val thresholds: DecisionThresholds,
) {
    companion object {
        fun load(data: ByteArray): OtpModel {
            require(data.size >= 32) { "Model too short" }
            require(data[0] == 0x4F.toByte() && data[1] == 0x54.toByte() && data[2] == 0x50.toByte() && data[3] == 0x58.toByte()) { "Invalid OTPX magic" }
            val fmtMaj = u16(data, 4); val fmtMin = u16(data, 6); val featSet = u16(data, 8); val flg = u16(data, 10)
            val modVer = u32(data, 12); val uniVer = u32(data, 16); val expectedCrc = u32(data, 20)
            val secCount = u32(data, 24).toInt()
            require(fmtMaj == ModelConstants.FORMAT_MAJOR) { "Unsupported formatMajor" }
            require(featSet == ModelConstants.FEATURE_SET_V1) { "Unsupported featureSet" }
            require(crc32(data, 32) == expectedCrc) { "CRC32 mismatch" }
            require(secCount in 0..(data.size - 32) / 12) { "Section table truncated" }
            val dirEnd = 32 + secCount * 12
            val sections = HashMap<String, ByteArray>()
            val knownCritical = setOf("CANN", "LEXI", "FEAT", "TREE", "DECI")
            for (i in 0 until secCount) {
                val sOff = 32 + i * 12
                val tag = String(data, sOff, 4, Charsets.US_ASCII)
                val off = u32(data, sOff + 4).toInt(); val len = u32(data, sOff + 8).toInt()
                require(off >= dirEnd && len in 0..(data.size - off)) { "Section out of bounds" }
                if (u8(data, sOff) in 65..90 && tag !in knownCritical) throw IllegalArgumentException("Unknown critical section $tag")
                sections[tag] = data.copyOfRange(off, off + len)
            }
            val featBuf = sections["FEAT"] ?: error("Missing FEAT")
            require(featBuf.size >= 8 + 2 * ModelConstants.FEATURE_COUNT) { "FEAT truncated" }
            val featCount = u16(featBuf, 0); val sameW = u16(featBuf, 2); val crossW = u16(featBuf, 4)
            require(featCount == ModelConstants.FEATURE_COUNT) { "Unexpected featureCount" }
            require((0 until featCount).all { u16(featBuf, 8 + it * 2) == it }) { "Unexpected FEAT ordering" }
            val cann = CannTables(sections["CANN"] ?: error("Missing CANN"))
            val ac = ACAutomaton(sections["LEXI"] ?: error("Missing LEXI"))
            val treeBuf = sections["TREE"] ?: error("Missing TREE")
            require(treeBuf.size >= 2) { "TREE truncated" }
            var toff = 2; var head0: TreeHead? = null
            repeat(u16(treeBuf, 0)) {
                require(toff <= treeBuf.size - 12 && i32(treeBuf, toff + 8) >= 0) { "Invalid TREE head" }
                val headId = u16(treeBuf, toff); val treeCount = u16(treeBuf, toff + 2); val baseLogit = i32(treeBuf, toff + 4)
                toff += 12
                val roots = IntArray(treeCount)
                val tMin = IntArray(treeCount); val tMax = IntArray(treeCount)
                val packed = IntArray((treeBuf.size - toff) / 3 + 1)
                var nCount = 0
                for (t in 0 until treeCount) {
                    require(toff < treeBuf.size) { "TREE truncated" }
                    val count = u8(treeBuf, toff++)
                    require(count > 0 && toff <= treeBuf.size - 3 * count) { "Invalid TREE length" }
                    roots[t] = nCount
                    var mn = Int.MAX_VALUE; var mx = Int.MIN_VALUE
                    for (i in 0 until count) {
                        val feat = u8(treeBuf, toff); val b1 = u8(treeBuf, toff + 1); val right = u8(treeBuf, toff + 2)
                        if (feat == 0xFF) {
                            val lv = i16(treeBuf, toff + 1)
                            if (lv < mn) mn = lv; if (lv > mx) mx = lv
                            packed[nCount++] = 0x80000000.toInt() or (lv and 0xFFFF)
                        } else {
                            require(feat < featCount && right > i && right < count) { "Invalid TREE split" }
                            packed[nCount++] = (feat shl 24) or (b1 shl 16) or (right - i)
                        }
                        toff += 3
                    }
                    tMin[t] = if (mn <= mx) mn else 0; tMax[t] = if (mn <= mx) mx else 0
                }
                if (headId == 0) {
                    val tailMax = IntArray(treeCount + 1); val tailMin = IntArray(treeCount + 1)
                    for (t in treeCount - 1 downTo 0) { tailMax[t] = tailMax[t + 1] + tMax[t]; tailMin[t] = tailMin[t + 1] + tMin[t] }
                    head0 = TreeHead(baseLogit, roots, packed.copyOf(nCount), tailMax, tailMin)
                }
            }
            val codeHead = head0 ?: error("Missing TREE head 0")
            val deciBuf = sections["DECI"] ?: error("Missing DECI")
            require(deciBuf.size >= 24) { "DECI truncated" }
            val thr = DecisionThresholds(
                i32(deciBuf, 0), i32(deciBuf, 4), i32(deciBuf, 8),
                i32(deciBuf, 12), i32(deciBuf, 16), u16(deciBuf, 20),
            )
            return OtpModel(fmtMaj, fmtMin, featSet, flg, modVer, uniVer, sameW, crossW, featCount,
                (flg and ModelConstants.FLAG_DEFAULT_ALPHANUMERIC) != 0, cann, ac, codeHead, thr)
        }
    }
}
