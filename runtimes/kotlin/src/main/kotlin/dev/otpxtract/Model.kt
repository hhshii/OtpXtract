package dev.otpxtract

internal object ModelConstants {
    const val FORMAT_MAJOR = 1
    const val FEATURE_SET_V1 = 1
    const val FEATURE_COUNT = 48
    const val FLAG_DEFAULT_ALPHANUMERIC = 1 shl 0

    const val CC_OTHER = 0
    const val CC_SPACE = 1
    const val CC_NEWLINE = 2
    const val CC_DIGIT = 3
    const val CC_ASCII_LETTER = 4
    const val CC_OTHER_LETTER = 5
    const val CC_LETTER_CONT = 6
    const val CC_CURRENCY = 7
    const val CC_CLAUSE_HARD = 8
    const val CC_COLON = 9
    const val CC_OPEN_BRACKET = 10
    const val CC_CLOSE_BRACKET = 11

    const val CAT_STRONG_LABEL = 0
    const val CAT_SHORT_LABEL = 1
    const val CAT_WEAK_LABEL = 2
    const val CAT_AUTH_PURPOSE = 3
    const val CAT_INPUT_ACTION = 4
    const val CAT_EXPIRY = 5
    const val CAT_SECRECY = 6
    const val CAT_REF_BEFORE = 7
    const val CAT_REF_AFTER = 8
    const val CAT_OTHER_PURPOSE = 9
    const val CAT_DESTINATION = 10
    const val CAT_PASSIVE_STATUS = 11
    const val CAT_DISTRACTION = 12
    const val CAT_UNIT_TIME = 13
    const val CAT_COPULA = 14
    const val CAT_ALTERNATIVE = 15
    const val CAT_LIST_INTRO = 16
    const val CAT_CHANGE_CONTACT = 17
    const val CAT_APPROVAL = 18
}

private val B64_LUT = IntArray(128) { -1 }.apply {
    val alpha = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    for (i in alpha.indices) this[alpha[i].code] = i
}

internal fun decodeBase64Chunks(chunks: Array<String>): ByteArray {
    var clean = 0
    var pad = 0
    for (s in chunks) {
        for (i in s.indices) {
            val c = s[i].code
            if (c == 61) pad++
            else if (c < 128 && B64_LUT[c] >= 0) clean++
        }
    }
    val outLen = ((clean + pad) shr 2) * 3 - pad
    val out = ByteArray(outLen)
    var oi = 0
    var acc = 0
    var bits = 0
    outer@ for (s in chunks) {
        for (i in s.indices) {
            val c = s[i].code
            if (c == 61) break@outer
            if (c >= 128) continue
            val v = B64_LUT[c]
            if (v < 0) continue
            acc = (acc shl 6) or v
            bits += 6
            if (bits >= 8) {
                bits -= 8
                if (oi < outLen) out[oi++] = ((acc shr bits) and 0xFF).toByte()
            }
        }
    }
    return out
}

internal fun decompressLzss(data: ByteArray): ByteArray {
    require(data.size >= 4) { "LZSS truncated" }
    val outLen = u32(data, 0).toInt()
    require(outLen >= 0 && outLen <= 9L * (data.size - 4)) { "Invalid LZSS length" }
    val out = ByteArray(outLen)
    var inp = 4
    var op = 0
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
                val dist = (tok ushr 4) + 1
                val mlen = (tok and 0x0F) + 3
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
    repeat(8) {
        c = if ((c and 1) != 0) (0xEDB88320.toInt() xor (c ushr 1)) else (c ushr 1)
    }
    c
}

private fun crc32(bytes: ByteArray, start: Int): Long {
    var c = -1
    for (i in start until bytes.size) {
        c = CRC_TABLE[(c xor (bytes[i].toInt() and 0xFF)) and 0xFF] xor (c ushr 8)
    }
    return (c xor -1).toLong() and 0xFFFFFFFFL
}

private fun u8(b: ByteArray, o: Int): Int = b[o].toInt() and 0xFF
private fun u16(b: ByteArray, o: Int): Int = u8(b, o) or (u8(b, o + 1) shl 8)
private fun i16(b: ByteArray, o: Int): Int = (u8(b, o) or (b[o + 1].toInt() shl 8))
private fun u24(b: ByteArray, o: Int): Int = u8(b, o) or (u8(b, o + 1) shl 8) or (u8(b, o + 2) shl 16)
private fun i32(b: ByteArray, o: Int): Int =
    u8(b, o) or (u8(b, o + 1) shl 8) or (u8(b, o + 2) shl 16) or (b[o + 3].toInt() shl 24)
private fun u32(b: ByteArray, o: Int): Long = i32(b, o).toLong() and 0xFFFFFFFFL

// The low byte keeps the original CANN class and width. Higher bits
// describe a replacement scalar (destination + 1), digit or drop.
internal class CannTables(payload: ByteArray) {
    companion object {
        const val DROP = 1 shl 30
        const val DIGIT = 1 shl 29
    }

    private val pages: Array<IntArray>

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
        fun readCount(): Int = readUleb().also {
            require(it <= (payload.size - off) / 2) { "Invalid CANN count" }
        }
        fun readSleb(): Int {
            val u = readUleb()
            return (u ushr 1) xor -(u and 1)
        }

        fun readByte(): Int {
            require(off < payload.size) { "CANN truncated" }
            return u8(payload, off++)
        }

        // Share uniform pages until the first exception is written.
        val uniform = arrayOfNulls<IntArray>(256)
        fun shared(cw: Int): IntArray = uniform[cw] ?: IntArray(256) { cw }.also { uniform[cw] = it }
        val defaultPage = shared(1)
        pages = Array(0x1100) { defaultPage }
        fun writable(page: Int): IntArray {
            val row = pages[page]
            if (row[0] < 256 && row === uniform[row[0]]) pages[page] = row.copyOf()
            return pages[page]
        }
        fun set(cp: Int, action: Int) {
            val row = writable(cp ushr 8)
            val i = cp and 255
            if ((row[i] and DIGIT) == 0) row[i] = action or (row[i] and (DROP or 255))
        }
        fun fold(cp: Int, dst: Int) = set(cp, (dst + 1) shl 8)
        fun digits(zero: Int, script: Int) {
            for (i in 0..9) set(zero + i, DIGIT or (script shl 16) or ((48 + i) shl 8))
        }

        var prev = 0
        repeat(readCount()) { i ->
            val start = prev + readUleb()
            val end = start + readUleb()
            val cw = readByte()
            require(end <= 0x10FFFF && (i == 0 || start > prev)) { "Invalid CANN class" }
            for (page in (start ushr 8)..(end ushr 8)) {
                val lo = maxOf(0, start - page * 256)
                val hi = minOf(256, end + 1 - page * 256)
                if (lo == 0 && hi == 256) pages[page] = shared(cw)
                else writable(page).fill(cw, lo, hi)
            }
            prev = end
        }
        prev = 0
        repeat(readCount()) { i ->
            val start = prev + readUleb()
            val end = start + readUleb()
            require(end <= 0x10FFFF && (i == 0 || start > prev)) { "Invalid CANN drop" }
            for (cp in start..end) set(cp, DROP)
            prev = end
        }

        digits(48, 1)
        digits(0xFF10, 2)
        prev = 0
        repeat(readCount()) { i ->
            val zero = prev + readUleb()
            val script = readByte()
            require(script > 0 && zero + 9 <= 0x10FFFF && (i == 0 || zero > prev)) { "Invalid CANN digit" }
            if (zero >= 0x660) digits(zero, script)
            prev = zero
        }

        for (cp in 65..90) fold(cp, cp + 32)
        prev = 0
        repeat(readCount()) { i ->
            val start = prev + readUleb()
            val end = start + readUleb()
            val stride = readByte()
            val delta = readSleb()
            require(stride > 0 && end <= 0x10FFFF && (i == 0 || start > prev) &&
                    start + delta >= 0 && end + delta <= 0x10FFFF) { "Invalid CANN fold run" }
            for (cp in start..end step stride) if (cp >= 128) fold(cp, cp + delta)
            prev = start
        }
        prev = 0
        repeat(readCount()) { i ->
            val src = prev + readUleb()
            val dst = src + readSleb()
            require(src <= 0x10FFFF && (i == 0 || src > prev) && dst in 0..0x10FFFF &&
                    (src >= 128 || dst < 128)) { "Invalid CANN fold" }
            fold(src, dst)
            prev = src
        }
    }

    fun entry(cp: Int): Int = pages[cp ushr 8][cp and 255]
}

internal class ACAutomaton(payload: ByteArray) {
    val rootNext = IntArray(256)
    private val labels: ByteArray
    private val starts: IntArray
    private val fail: IntArray
    private val dense = arrayOfNulls<IntArray>(257)
    val outStart: IntArray
    val outCatMask: IntArray
    val outCpLen: IntArray
    val outFlags: IntArray

    init {
        var off = 0
        require(payload.size >= 6) { "LEXI truncated" }
        val categories = u16(payload, 0)
        require(categories <= 32) { "Invalid LEXI category count" }
        val entryCount = u32(payload, off + 2).toInt()
        require(entryCount in 0..(payload.size - 6) / 3) { "Invalid LEXI count" }
        off += 6

        val terms = ArrayList<ByteArray>(entryCount)
        val masks = IntArray(entryCount)
        val lengths = IntArray(entryCount)
        val boundaries = IntArray(entryCount)
        var prevTerm = ByteArray(0)
        for (e in 0 until entryCount) {
            require(off <= payload.size - 3) { "LEXI truncated" }
            val plen = u8(payload, off)
            val slen = u8(payload, off + 1)
            val meta = u8(payload, off + 2)
            off += 3
            val flags = if ((meta and 0x80) != 0) 1 else 0
            val catMask = if ((meta and 0x40) == 0) {
                require((meta and 0x3F) < categories) { "Invalid LEXI category" }
                1 shl (meta and 0x3F)
            } else {
                require(off <= payload.size - 3) { "LEXI mask truncated" }
                val m = u24(payload, off)
                off += 3
                m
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
            for (rawB in term) if ((rawB.toInt() and 0xC0) != 0x80) cpLen++
            terms.add(term)
            masks[e] = catMask
            lengths[e] = cpLen
            boundaries[e] = flags
        }

        // Sorted terms with the same prefix form a range. Each child consumes
        // a suffix byte, and BFS numbering makes its edge index its state ID.
        val capacity = 1 + payload.size - 6 - 3 * entryCount
        labels = ByteArray(capacity)
        starts = IntArray(capacity + 1)
        fail = IntArray(capacity)
        outStart = IntArray(capacity + 1)
        val first = IntArray(capacity)
        val stop = IntArray(capacity)
        val entries = ArrayList<Int>(entryCount)
        stop[0] = entryCount
        var count = 1
        var state = 0
        var depth = 0
        while (state < count) {
            val levelEnd = count
            while (state < levelEnd) {
                val suffix = fail[state]
                for (j in outStart[suffix] until outStart[suffix + 1]) entries.add(entries[j])
                var i = first[state]
                if (i < stop[state] && terms[i].size == depth) entries.add(i++)
                outStart[state + 1] = entries.size

                starts[state] = count
                while (i < stop[state]) {
                    val byte = u8(terms[i], depth)
                    first[count] = i++
                    while (i < stop[state] && u8(terms[i], depth) == byte) i++
                    stop[count] = i
                    labels[count] = byte.toByte()
                    if (state == 0) rootNext[byte] = count else fail[count] = step(suffix, byte)
                    count++
                }
                starts[state + 1] = count
                if (depth == 1 && count - starts[state] >= 16 &&
                    u8(labels, starts[state]) >= 0x80 && u8(labels, count - 1) <= 0xBF) {
                    val table = IntArray(64)
                    for (k in starts[state] until count) table[u8(labels, k) - 0x80] = k
                    dense[state] = table
                }
                state++
            }
            depth++
        }
        outCatMask = IntArray(entries.size) { masks[entries[it]] }
        outCpLen = IntArray(entries.size) { lengths[entries[it]] }
        outFlags = IntArray(entries.size) { boundaries[entries[it]] }
    }

    fun step(startState: Int, byte: Int): Int {
        var state = startState
        while (state != 0) {
            val table = dense.getOrNull(state)
            if (table != null) return if (byte in 0x80..0xBF) table[byte - 0x80] else rootNext[byte]
            for (k in starts[state] until starts[state + 1]) if (u8(labels, k) == byte) return k
            state = fail[state]
        }
        return rootNext[byte]
    }
}

internal class TreeHead(
    private val baseLogitQ10: Int,
    private val roots: IntArray,
    private val nodes: ByteArray,
) {
    // Each node is three bytes. Read the validated section directly without boxed node lists.
    fun scoreQ10(features: IntArray): Int {
        var total = baseLogitQ10
        for (root in roots) {
            var offset = root
            while (true) {
                val feature = u8(nodes, offset)
                if (feature == 0xFF) {
                    total += i16(nodes, offset + 1)
                    break
                }
                offset = if (features[feature] <= u8(nodes, offset + 1)) offset + 3 else root + 3 * u8(nodes, offset + 2)
            }
        }
        return total
    }
}

internal data class DecisionThresholds(
    val acceptLogitQ10: Int,
    val acceptLogitAlphaQ10: Int,
    val conflictLogitQ10: Int,
    val floorLogitQ10: Int,
    val minMarginQ10: Int,
    val maxCandidates: Int,
)

class OtpModel private constructor(
    val formatMajor: Int,
    val formatMinor: Int,
    val featureSet: Int,
    val flags: Int,
    val modelVersion: Long,
    val unicodeVersion: Long,
    internal val sameClauseMaxWidth: Int,
    internal val crossClauseMaxWidth: Int,
    internal val featureCount: Int,
    internal val defaultAlphanumeric: Boolean,
    internal val cann: CannTables,
    internal val automaton: ACAutomaton,
    internal val codeHead: TreeHead,
    internal val thresholds: DecisionThresholds,
) {
    companion object {
        fun load(data: ByteArray): OtpModel {
            require(data.size >= 32) { "Model too short" }
            require(data[0] == 0x4F.toByte() && data[1] == 0x54.toByte() && data[2] == 0x50.toByte() && data[3] == 0x58.toByte()) {
                "Invalid OTPX magic"
            }
            val fmtMaj = u16(data, 4)
            val fmtMin = u16(data, 6)
            val featSet = u16(data, 8)
            val flg = u16(data, 10)
            val modVer = u32(data, 12)
            val uniVer = u32(data, 16)
            val expectedCrc = u32(data, 20)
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
                val off = u32(data, sOff + 4).toInt()
                val len = u32(data, sOff + 8).toInt()
                require(off >= dirEnd && len in 0..(data.size - off)) { "Section out of bounds" }
                val c0 = u8(data, sOff)
                if (c0 in 65..90 && tag !in knownCritical) throw IllegalArgumentException("Unknown critical section $tag")
                sections[tag] = data.copyOfRange(off, off + len)
            }

            val featBuf = sections["FEAT"] ?: error("Missing FEAT")
            require(featBuf.size >= 8 + 2 * ModelConstants.FEATURE_COUNT) { "FEAT truncated" }
            val featCount = u16(featBuf, 0)
            val sameW = u16(featBuf, 2)
            val crossW = u16(featBuf, 4)
            require(featCount == ModelConstants.FEATURE_COUNT) { "Unexpected featureCount" }

            require((0 until featCount).all { u16(featBuf, 8 + it * 2) == it }) { "Unexpected FEAT ordering" }
            val cann = CannTables(sections["CANN"] ?: error("Missing CANN"))
            val ac = ACAutomaton(sections["LEXI"] ?: error("Missing LEXI"))

            val treeBuf = sections["TREE"] ?: error("Missing TREE")
            require(treeBuf.size >= 2) { "TREE truncated" }
            var toff = 2
            var head0: TreeHead? = null
            repeat(u16(treeBuf, 0)) {
                require(toff <= treeBuf.size - 12 && i32(treeBuf, toff + 8) >= 0) { "Invalid TREE head" }
                val headId = u16(treeBuf, toff)
                val treeCount = u16(treeBuf, toff + 2)
                val baseLogit = i32(treeBuf, toff + 4)
                toff += 12
                val roots = IntArray(treeCount)
                for (t in roots.indices) {
                    require(toff < treeBuf.size) { "TREE truncated" }
                    val count = u8(treeBuf, toff++)
                    require(count > 0 && toff <= treeBuf.size - 3 * count) { "Invalid TREE length" }
                    roots[t] = toff
                    for (i in 0 until count) {
                        val feature = u8(treeBuf, toff)
                        val right = u8(treeBuf, toff + 2)
                        require(feature == 0xFF || (feature < featCount && right > i && right < count)) { "Invalid TREE split" }
                        toff += 3
                    }
                }
                if (headId == 0) head0 = TreeHead(baseLogit, roots, treeBuf)
            }
            val codeHead = head0 ?: error("Missing TREE head 0")
            val deciBuf = sections["DECI"] ?: error("Missing DECI")
            require(deciBuf.size >= 24) { "DECI truncated" }
            val thresholds = DecisionThresholds(
                acceptLogitQ10 = i32(deciBuf, 0),
                acceptLogitAlphaQ10 = i32(deciBuf, 4),
                conflictLogitQ10 = i32(deciBuf, 8),
                floorLogitQ10 = i32(deciBuf, 12),
                minMarginQ10 = i32(deciBuf, 16),
                maxCandidates = u16(deciBuf, 20),
            )
            return OtpModel(
                fmtMaj, fmtMin, featSet, flg, modVer, uniVer,
                sameW, crossW, featCount, (flg and ModelConstants.FLAG_DEFAULT_ALPHANUMERIC) != 0,
                cann, ac, codeHead, thresholds,
            )
        }
    }
}
