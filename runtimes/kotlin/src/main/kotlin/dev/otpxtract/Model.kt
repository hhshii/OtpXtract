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
    val out = ByteArray(outLen)
    var inp = 4
    var op = 0
    while (op < outLen) {
        val flags = data[inp++].toInt() and 0xFF
        var bit = 0
        while (bit < 8 && op < outLen) {
            if ((flags and (1 shl bit)) == 0) {
                out[op++] = data[inp++]
            } else {
                val tok = (data[inp].toInt() and 0xFF) or ((data[inp + 1].toInt() and 0xFF) shl 8)
                inp += 2
                val dist = (tok ushr 4) + 1
                val mlen = (tok and 0x0F) + 3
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

internal class CannTables(payload: ByteArray) {
    private val classStarts: IntArray
    private val classEnds: IntArray
    private val classVals: IntArray
    private val classWidths: IntArray
    private val dropStarts: IntArray
    private val dropEnds: IntArray
    private val ndZeros: IntArray
    private val ndScripts: IntArray
    private val foldRunStarts: IntArray
    private val foldRunEnds: IntArray
    private val foldRunStrides: IntArray
    private val foldRunDeltas: IntArray
    private val foldSingleSrcs: IntArray
    private val foldSingleDsts: IntArray
    private val asciiClass = IntArray(128) { ModelConstants.CC_OTHER }
    private val asciiWidth = IntArray(128) { 1 }
    private val asciiFold = IntArray(128) { cp -> if (cp in 65..90) cp + 32 else cp }
    private val asciiDrop = BooleanArray(128)
    val asciiLut = IntArray(128)

    init {
        var off = 0
        fun readUleb(): Int {
            var v = 0; var sh = 0
            while (true) {
                val b = u8(payload, off++)
                v = v or ((b and 0x7F) shl sh)
                if ((b and 0x80) == 0) return v
                sh += 7
            }
        }
        fun readSleb(): Int {
            val u = readUleb()
            return (u ushr 1) xor -(u and 1)
        }

        val rangeCount = readUleb()
        classStarts = IntArray(rangeCount)
        classEnds = IntArray(rangeCount)
        classVals = IntArray(rangeCount)
        classWidths = IntArray(rangeCount)
        var prev = 0
        for (i in 0 until rangeCount) {
            val s = prev + readUleb()
            val e = s + readUleb()
            val cw = u8(payload, off++)
            classStarts[i] = s; classEnds[i] = e
            classVals[i] = cw ushr 2; classWidths[i] = cw and 3
            prev = e
        }

        val dropCount = readUleb()
        dropStarts = IntArray(dropCount)
        dropEnds = IntArray(dropCount)
        prev = 0
        for (i in 0 until dropCount) {
            val s = prev + readUleb()
            val e = s + readUleb()
            dropStarts[i] = s; dropEnds[i] = e
            prev = e
        }

        val ndCount = readUleb()
        ndZeros = IntArray(ndCount)
        ndScripts = IntArray(ndCount)
        prev = 0
        for (i in 0 until ndCount) {
            val z = prev + readUleb()
            ndZeros[i] = z; ndScripts[i] = u8(payload, off++)
            prev = z
        }

        val frCount = readUleb()
        foldRunStarts = IntArray(frCount)
        foldRunEnds = IntArray(frCount)
        foldRunStrides = IntArray(frCount)
        foldRunDeltas = IntArray(frCount)
        prev = 0
        for (i in 0 until frCount) {
            val s = prev + readUleb()
            val e = s + readUleb()
            foldRunStarts[i] = s; foldRunEnds[i] = e
            foldRunStrides[i] = u8(payload, off++)
            foldRunDeltas[i] = readSleb()
            prev = s
        }

        val fsCount = readUleb()
        foldSingleSrcs = IntArray(fsCount)
        foldSingleDsts = IntArray(fsCount)
        prev = 0
        for (i in 0 until fsCount) {
            val src = prev + readUleb()
            val dst = src + readSleb()
            foldSingleSrcs[i] = src; foldSingleDsts[i] = dst
            prev = src
        }

        for (i in 0 until dropCount) {
            if (dropStarts[i] >= 128) break
            val e = minOf(dropEnds[i], 127)
            for (cp in dropStarts[i]..e) asciiDrop[cp] = true
        }
        for (i in 0 until fsCount) {
            if (foldSingleSrcs[i] < 128) asciiFold[foldSingleSrcs[i]] = foldSingleDsts[i]
        }
        for (i in 0 until rangeCount) {
            if (classStarts[i] >= 128) break
            val e = minOf(classEnds[i], 127)
            for (cp in classStarts[i]..e) {
                asciiClass[cp] = classVals[i]
                asciiWidth[cp] = classWidths[i]
            }
        }
        for (cp in 0 until 128) {
            var kind = 0; var f = asciiFold[cp]; var cc = asciiClass[f]; var w = asciiWidth[f]
            val up = if (cp in 65..90) 1 else 0
            when {
                cp == 0x0D -> { kind = 4; f = 0x0A; cc = ModelConstants.CC_NEWLINE; w = 1 }
                asciiDrop[cp] -> { kind = 1 }
                cp == 0x20 || cp == 0x09 || cc == ModelConstants.CC_SPACE -> { kind = 2; f = 0x20; cc = ModelConstants.CC_SPACE; w = 1 }
                cp == 0x0A -> { kind = 3; f = 0x0A; cc = ModelConstants.CC_NEWLINE; w = 1 }
                cp in 48..57 -> { kind = 5; f = cp; cc = ModelConstants.CC_DIGIT; w = 1 }
            }
            asciiLut[cp] = (f and 0xFF) or ((cc and 0xFF) shl 8) or ((w and 3) shl 16) or (up shl 18) or (kind shl 20)
        }
    }

    fun isDrop(cp: Int): Boolean {
        if (cp < 128) return asciiDrop[cp]
        var lo = 0; var hi = dropStarts.size - 1
        while (lo <= hi) {
            val mid = (lo + hi) ushr 1
            if (cp < dropStarts[mid]) hi = mid - 1
            else if (cp > dropEnds[mid]) lo = mid + 1
            else return true
        }
        return false
    }

    fun ndDigitPacked(cp: Int): Int {
        if (cp in 48..57) return ((cp - 48) shl 8) or 1
        if (cp < 0x0660) return -1
        if (cp in 0xFF10..0xFF19) return ((cp - 0xFF10) shl 8) or 2
        var lo = 0; var hi = ndZeros.size - 1
        while (lo <= hi) {
            val mid = (lo + hi) ushr 1
            val z = ndZeros[mid]
            if (cp < z) hi = mid - 1
            else if (cp > z + 9) lo = mid + 1
            else return ((cp - z) shl 8) or ndScripts[mid]
        }
        return -1
    }

    fun foldCp(cp: Int): Int {
        if (cp < 128) return asciiFold[cp]
        var lo = 0; var hi = foldSingleSrcs.size - 1
        while (lo <= hi) {
            val mid = (lo + hi) ushr 1
            val s = foldSingleSrcs[mid]
            if (cp < s) hi = mid - 1
            else if (cp > s) lo = mid + 1
            else return foldSingleDsts[mid]
        }
        lo = 0; hi = foldRunStarts.size - 1
        while (lo <= hi) {
            val mid = (lo + hi) ushr 1
            if (cp < foldRunStarts[mid]) hi = mid - 1
            else if (cp > foldRunEnds[mid]) lo = mid + 1
            else {
                val stride = foldRunStrides[mid]
                return if ((cp - foldRunStarts[mid]) % stride == 0) cp + foldRunDeltas[mid] else cp
            }
        }
        return cp
    }

    fun classifyPacked(cp: Int): Int {
        if (cp < 128) return (asciiClass[cp] shl 8) or asciiWidth[cp]
        var lo = 0; var hi = classStarts.size - 1
        while (lo <= hi) {
            val mid = (lo + hi) ushr 1
            if (cp < classStarts[mid]) hi = mid - 1
            else if (cp > classEnds[mid]) lo = mid + 1
            else return (classVals[mid] shl 8) or classWidths[mid]
        }
        return (ModelConstants.CC_OTHER shl 8) or 1
    }
}

internal class ACAutomaton(payload: ByteArray) {
    val numStates: Int
    val rootNext = IntArray(256)
    val denseMap: IntArray
    val denseTables = ArrayList<IntArray>()
    val denseBase = ArrayList<Int>()
    val denseLen = ArrayList<Int>()
    val edgeStart: IntArray
    val edgeByte: IntArray
    val edgeNext: IntArray
    val fail: IntArray
    val outStart: IntArray
    val outCatMask: IntArray
    val outCpLen: IntArray
    val outFlags: IntArray

    init {
        var off = 0
        val entryCount = u32(payload, off + 2).toInt()
        off += 6

        val firstChild = ArrayList<Int>(12000).apply { add(-1) }
        val lastChild = ArrayList<Int>(12000).apply { add(-1) }
        val nextSib = ArrayList<Int>(12000).apply { add(-1) }
        val nodeByte = ArrayList<Int>(12000).apply { add(0) }
        val nodeOuts = ArrayList<ArrayList<LongArray>>(12000).apply { add(ArrayList()) }

        var prevTerm = ByteArray(0)
        for (e in 0 until entryCount) {
            val plen = u8(payload, off)
            val slen = u8(payload, off + 1)
            val meta = u8(payload, off + 2)
            off += 3
            val flags = if ((meta and 0x80) != 0) 1 else 0
            val catMask = if ((meta and 0x40) == 0) {
                1 shl (meta and 0x3F)
            } else {
                val m = u24(payload, off)
                off += 3
                m
            }
            val term = ByteArray(plen + slen)
            if (plen > 0) prevTerm.copyInto(term, 0, 0, plen)
            if (slen > 0) payload.copyInto(term, plen, off, off + slen)
            off += slen
            prevTerm = term
            var cpLen = 0
            for (rawB in term) if ((rawB.toInt() and 0xC0) != 0x80) cpLen++

            var state = 0
            for (rawB in term) {
                val b = rawB.toInt() and 0xFF
                val lc = lastChild[state]
                if (lc >= 0 && nodeByte[lc] == b) {
                    state = lc
                } else {
                    val nxt = firstChild.size
                    firstChild.add(-1); lastChild.add(-1); nextSib.add(-1); nodeByte.add(b)
                    nodeOuts.add(ArrayList())
                    if (lc >= 0) nextSib[lc] = nxt else firstChild[state] = nxt
                    lastChild[state] = nxt
                    state = nxt
                }
            }
            nodeOuts[state].add(longArrayOf(catMask.toLong() and 0xFFFFFFFFL, cpLen.toLong(), flags.toLong()))
        }

        numStates = firstChild.size
        edgeStart = IntArray(numStates + 1)
        val ebTmp = ArrayList<Int>(numStates)
        val enTmp = ArrayList<Int>(numStates)
        for (s in 0 until numStates) {
            edgeStart[s] = ebTmp.size
            var c = firstChild[s]
            while (c >= 0) {
                ebTmp.add(nodeByte[c])
                enTmp.add(c)
                c = nextSib[c]
            }
        }
        edgeStart[numStates] = ebTmp.size
        edgeByte = IntArray(ebTmp.size) { ebTmp[it] }
        edgeNext = IntArray(enTmp.size) { enTmp[it] }

        for (k in edgeStart[0] until edgeStart[1]) rootNext[edgeByte[k]] = edgeNext[k]

        denseMap = IntArray(numStates) { -1 }
        for (k in edgeStart[0] until edgeStart[1]) {
            val child = edgeNext[k]
            val lo = edgeStart[child]; val hi = edgeStart[child + 1]
            if (hi - lo >= 16) {
                val minB = edgeByte[lo]; val maxB = edgeByte[hi - 1]
                if (minB >= 0x80 && maxB <= 0xBF) {
                    val tbl = IntArray(64)
                    for (j in lo until hi) tbl[edgeByte[j] - 0x80] = edgeNext[j]
                    denseMap[child] = denseTables.size
                    denseTables.add(tbl); denseBase.add(0x80); denseLen.add(64)
                } else {
                    val tbl = IntArray(256)
                    for (j in lo until hi) tbl[edgeByte[j]] = edgeNext[j]
                    denseMap[child] = denseTables.size
                    denseTables.add(tbl); denseBase.add(0); denseLen.add(256)
                }
            }
        }

        fail = IntArray(numStates)
        val queue = IntArray(numStates)
        var qHead = 0; var qTail = 0
        for (k in edgeStart[0] until edgeStart[1]) {
            val v = edgeNext[k]
            fail[v] = 0
            queue[qTail++] = v
        }

        fun findEdge(st: Int, b: Int): Int {
            if (st == 0) return rootNext[b]
            var lo = edgeStart[st]; var hi = edgeStart[st + 1] - 1
            while (lo <= hi) {
                val mid = (lo + hi) ushr 1
                val mb = edgeByte[mid]
                if (mb == b) return edgeNext[mid]
                if (mb < b) lo = mid + 1 else hi = mid - 1
            }
            return 0
        }

        while (qHead < qTail) {
            val u = queue[qHead++]
            for (k in edgeStart[u] until edgeStart[u + 1]) {
                val b = edgeByte[k]
                val v = edgeNext[k]
                var f = fail[u]
                while (f != 0 && findEdge(f, b) == 0) f = fail[f]
                val fv = findEdge(f, b)
                fail[v] = fv
                if (nodeOuts[fv].isNotEmpty()) {
                    val dst = nodeOuts[v]
                    for (item in nodeOuts[fv]) {
                        var dup = false
                        for (ex in dst) {
                            if (ex[0] == item[0] && ex[1] == item[1] && ex[2] == item[2]) { dup = true; break }
                        }
                        if (!dup) dst.add(item)
                    }
                }
                queue[qTail++] = v
            }
        }

        outStart = IntArray(numStates + 1)
        val cmTmp = ArrayList<Int>()
        val clTmp = ArrayList<Int>()
        val flTmp = ArrayList<Int>()
        val cmp = Comparator<LongArray> { a, b ->
            val c1 = a[1].compareTo(b[1])
            if (c1 != 0) c1 else {
                val c2 = a[2].compareTo(b[2])
                if (c2 != 0) c2 else a[0].compareTo(b[0])
            }
        }
        for (s in 0 until numStates) {
            outStart[s] = cmTmp.size
            val arr = nodeOuts[s]
            arr.sortWith(cmp)
            for (it in arr) {
                cmTmp.add(it[0].toInt())
                clTmp.add(it[1].toInt())
                flTmp.add(it[2].toInt())
            }
        }
        outStart[numStates] = cmTmp.size
        outCatMask = IntArray(cmTmp.size) { cmTmp[it] }
        outCpLen = IntArray(clTmp.size) { clTmp[it] }
        outFlags = IntArray(flTmp.size) { flTmp[it] }
    }

    fun step(startState: Int, b: Int): Int {
        var state = startState
        while (true) {
            if (state == 0) return rootNext[b]
            val dIdx = denseMap[state]
            if (dIdx >= 0) {
                val rel = b - denseBase[dIdx]
                if (rel >= 0 && rel < denseLen[dIdx]) {
                    val nxt = denseTables[dIdx][rel]
                    if (nxt != 0) return nxt
                } else {
                    for (k in edgeStart[state] until edgeStart[state + 1]) {
                        if (edgeByte[k] == b) return edgeNext[k]
                    }
                }
                state = fail[state]
                continue
            }
            val lo = edgeStart[state]; val hi = edgeStart[state + 1]
            if (hi - lo <= 8) {
                for (k in lo until hi) if (edgeByte[k] == b) return edgeNext[k]
            } else {
                var l = lo; var r = hi - 1
                while (l <= r) {
                    val mid = (l + r) ushr 1
                    val mb = edgeByte[mid]
                    if (mb == b) return edgeNext[mid]
                    if (mb < b) l = mid + 1 else r = mid - 1
                }
            }
            state = fail[state]
        }
    }
}

internal class TreeHead(
    val treeCount: Int,
    val baseLogitQ10: Int,
    val treeOffsets: IntArray,
    val featIdx: IntArray,
    val threshold: IntArray,
    val rightOrLeaf: IntArray,
) {
    fun scoreQ10(features: IntArray): Int {
        var total = baseLogitQ10
        for (root in treeOffsets) {
            var node = root
            while (true) {
                val fi = featIdx[node]
                if (fi == 0xFF) {
                    total += rightOrLeaf[node]
                    break
                }
                node = if (features[fi] <= threshold[node]) node + 1 else root + rightOrLeaf[node]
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

            val dirEnd = 32 + secCount * 12
            require(dirEnd <= data.size) { "Section table truncated" }
            val sections = HashMap<String, ByteArray>()
            val knownCritical = setOf("CANN", "LEXI", "FEAT", "TREE", "DECI")
            for (i in 0 until secCount) {
                val sOff = 32 + i * 12
                val tag = String(data, sOff, 4, Charsets.US_ASCII)
                val off = u32(data, sOff + 4).toInt()
                val len = u32(data, sOff + 8).toInt()
                require(off >= dirEnd && off + len <= data.size) { "Section out of bounds" }
                val c0 = u8(data, sOff)
                if (c0 in 65..90 && tag !in knownCritical) throw IllegalArgumentException("Unknown critical section $tag")
                sections[tag] = data.copyOfRange(off, off + len)
            }

            val featBuf = sections["FEAT"] ?: error("Missing FEAT")
            val featCount = u16(featBuf, 0)
            val sameW = u16(featBuf, 2)
            val crossW = u16(featBuf, 4)
            require(featCount == ModelConstants.FEATURE_COUNT) { "Unexpected featureCount" }

            val cann = CannTables(sections["CANN"] ?: error("Missing CANN"))
            val ac = ACAutomaton(sections["LEXI"] ?: error("Missing LEXI"))

            val treeBuf = sections["TREE"] ?: error("Missing TREE")
            var toff = 0
            val headCount = u16(treeBuf, toff); toff += 2
            var head0: TreeHead? = null
            for (h in 0 until headCount) {
                val headId = u16(treeBuf, toff)
                val treeCount = u16(treeBuf, toff + 2)
                val baseLogit = i32(treeBuf, toff + 4)
                toff += 12
                val tOffsets = ArrayList<Int>(treeCount)
                val fIdx = ArrayList<Int>()
                val thr = ArrayList<Int>()
                val rol = ArrayList<Int>()
                for (t in 0 until treeCount) {
                    val nodeCount = u8(treeBuf, toff++)
                    tOffsets.add(fIdx.size)
                    for (li in 0 until nodeCount) {
                        val fi = u8(treeBuf, toff)
                        if (fi == 0xFF) {
                            fIdx.add(0xFF); thr.add(0); rol.add(i16(treeBuf, toff + 1))
                        } else {
                            fIdx.add(fi); thr.add(u8(treeBuf, toff + 1)); rol.add(u8(treeBuf, toff + 2))
                        }
                        toff += 3
                    }
                }
                if (headId == 0) {
                    head0 = TreeHead(
                        treeCount, baseLogit,
                        IntArray(tOffsets.size) { tOffsets[it] },
                        IntArray(fIdx.size) { fIdx[it] },
                        IntArray(thr.size) { thr[it] },
                        IntArray(rol.size) { rol[it] },
                    )
                }
            }
            val codeHead = head0 ?: error("Missing TREE head 0")
            val deciBuf = sections["DECI"] ?: error("Missing DECI")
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
