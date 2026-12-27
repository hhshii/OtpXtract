package dev.otpxtract

internal object VetoFlags {
    const val IN_URL = 1; const val DESTINATION = 2; const val CURRENCY = 4; const val REF_DIRECT = 8
    const val OTHER_PURPOSE = 16; const val DATE_PHONE = 32; const val LIST_MEMBER = 64
    const val ALPHANUM_NOISE = 128; const val WEBOTP_CONFLICT = 256
    val NAMES = listOf(
        IN_URL to "in_url", DESTINATION to "destination", CURRENCY to "currency", REF_DIRECT to "ref_direct",
        OTHER_PURPOSE to "other_purpose", DATE_PHONE to "date_phone", LIST_MEMBER to "list_member",
        ALPHANUM_NOISE to "alphanum_noise", WEBOTP_CONFLICT to "webotp_conflict",
    )
}

internal object FeatIdx {
    const val DIGIT_LEN = 0; const val IS_SIX_DIGITS = 1; const val IS_GROUPED = 2; const val CAND_COUNT = 3
    const val IS_REPEATED = 4; const val IS_WEBOTP = 5; const val HAS_BRAND_PREFIX = 6; const val IS_FIRST_CLAUSE = 7
    const val SAME_STRONG_L = 8; const val SAME_STRONG_R = 9; const val SAME_STRONG_LR = 10
    const val SAME_SHORT_L = 11; const val SAME_SHORT_R = 12; const val SAME_WEAK_L = 13; const val SAME_WEAK_R = 14
    const val SAME_AUTH_L = 15; const val SAME_AUTH_R = 16; const val SAME_CHANGE_CONTACT_L = 29
    const val CROSS_STRONG = 32; const val CROSS_AUTH = 33; const val HAS_BRACKET_LABEL_R = 38
    const val HAS_IMM_CONNECTOR_L = 39; const val CROSS_REF_LABEL_L = 40; const val IS_ALTERNATIVE = 41
    const val IS_VETOED = 42; const val IS_ALPHANUMERIC = 43; const val ALPHA_RANDOMNESS = 44
    const val HTML_PROMINENCE = 45; const val HTML_IN_LINK = 46; const val IS_SENDER_HEADER = 47
}

private val PROX_L = intArrayOf(8, 11, 13, 15, 17, 19, 21, 23, -1, 25, 26, 27, 28, -1, 31, -1, -1, 29, -1)
private val PROX_R = intArrayOf(9, 12, 14, 16, 18, 20, 22, -1, 24, 25, -1, 27, 28, -1, -1, -1, -1, -1, 30)
private val PROX_C = intArrayOf(32, -1, -1, 33, -1, 34, 35, -1, -1, 37, -1, 36, -1, -1, -1, -1, -1, -1, -1)

private const val VETO_CAT_MASK = (1 shl 7) or (1 shl 8) or (1 shl 13) or (1 shl 9)
private const val BLOCKER_CAT_MASK = (1 shl 7) or (1 shl 10) or (1 shl 9) or (1 shl 12) or (1 shl 6) or (1 shl 8) or (1 shl 13) or (1 shl 11)
private const val LEFT_BLOCK_MASK = (1 shl 7) or (1 shl 10) or (1 shl 9) or (1 shl 12)
private const val RIGHT_BLOCK_MASK = (1 shl 6) or (1 shl 12) or (1 shl 8) or (1 shl 9) or (1 shl 10) or (1 shl 13)
private const val BRACKET_BAD_MASK = (1 shl 6) or (1 shl 12) or (1 shl 9) or (1 shl 8) or (1 shl 10) or (1 shl 11)

internal class FeatureScratch {
    var leftStarts = IntArray(8)
    var rightEnds = IntArray(8)
    var vetoes = IntArray(8)
    var isRefVetoed = BooleanArray(8)
    var rowsFlat = IntArray(8 * ModelConstants.FEATURE_COUNT)
    var logits = IntArray(8)

    fun ensure(n: Int) {
        if (n > vetoes.size) {
            leftStarts = IntArray(n); rightEnds = IntArray(n); vetoes = IntArray(n)
            isRefVetoed = BooleanArray(n); rowsFlat = IntArray(n * ModelConstants.FEATURE_COUNT); logits = IntArray(n)
        }
    }
}

private fun isPureSep(cp: Int): Boolean = when (cp) {
    32, 9, 10, 40, 91, 34, 39, 35, 61, 45, 58, 0x2014, 0x3010, 0x300C, 0x300E, 0xFF1A -> true
    else -> false
}

private fun widthDist(doc: CanonDoc, a: Int, b: Int): Int =
    if (b <= a) 0 else if (doc.unitWidth) b - a else doc.prefixWidth[b] - doc.prefixWidth[a]
private fun closeness(wDist: Int, maxW: Int): Int = if (wDist < 0 || wDist > maxW) 0 else 255 - minOf(254, wDist)
private fun isTldHit(cps: IntArray, hs: Int): Boolean =
    hs >= 2 && cps[hs - 1] == 46 && (cps[hs - 2] in 97..122 || cps[hs - 2] in 48..57)
private fun hasDigitBetween(cps: IntArray, a: Int, b: Int): Boolean {
    for (k in a until b) if (cps[k] in 48..57) return true
    return false
}

private fun clauseDelimKind(doc: CanonDoc, pos: Int): Int {
    val cc = doc.classes[pos]
    if (cc == ModelConstants.CC_CLAUSE_HARD) return 1
    if (cc == ModelConstants.CC_COLON) return 2
    if (cc == ModelConstants.CC_NEWLINE) return 3
    if (doc.cps[pos] == 46) {
        if (pos + 1 >= doc.len) return 1
        when (doc.cps[pos + 1]) { 32, 10, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F -> return 1 }
    }
    return 0
}

private fun computeLeftClauseStart(doc: CanonDoc, prevBound: Int, candStart: Int, maxW: Int): Int {
    val unit = doc.unitWidth; val target = (if (unit) candStart else doc.prefixWidth[candStart]) - maxW
    var pos = candStart; var pure = true
    while (pos > prevBound && (if (unit) pos else doc.prefixWidth[pos]) > target) {
        pos--
        val kind = clauseDelimKind(doc, pos)
        if (kind == 1 || (kind != 0 && !pure)) return pos + 1
        if (kind == 3 && pos > prevBound && (if (unit) pos else doc.prefixWidth[pos]) > target &&
            doc.classes[pos - 1] == ModelConstants.CC_NEWLINE) return pos + 1
        if (pure && !isPureSep(doc.cps[pos])) pure = false
    }
    return pos
}

private fun computeRightClauseEnd(doc: CanonDoc, candEnd: Int, nextBound: Int, maxW: Int): Int {
    val unit = doc.unitWidth; val target = (if (unit) candEnd else doc.prefixWidth[candEnd]) + maxW
    var p = candEnd
    while (p < nextBound && (if (unit) p else doc.prefixWidth[p]) < target) {
        if (clauseDelimKind(doc, p) != 0) return p
        p++
    }
    return p
}

internal fun computeCrossLeftStart(doc: CanonDoc, prevBound: Int, candStart: Int, maxW: Int): Int {
    var left = if (doc.unitWidth) maxOf(prevBound, candStart - maxW) else candStart
    if (!doc.unitWidth) {
        val target = doc.prefixWidth[candStart] - maxW
        while (left > prevBound && doc.prefixWidth[left] > target) left--
    }
    var p = left
    while (p + 1 < candStart) {
        if (doc.classes[p] == ModelConstants.CC_NEWLINE && doc.classes[p + 1] == ModelConstants.CC_NEWLINE) { left = p + 2; p++ }
        p++
    }
    return left
}

internal fun computeCrossRightEnd(doc: CanonDoc, candEnd: Int, nextBound: Int, maxW: Int): Int {
    val unit = doc.unitWidth; val target = (if (unit) candEnd else doc.prefixWidth[candEnd]) + maxW
    var p = candEnd
    while (p < nextBound && (if (unit) p else doc.prefixWidth[p]) < target) {
        if (doc.classes[p] == ModelConstants.CC_NEWLINE && p + 1 < nextBound && doc.classes[p + 1] == ModelConstants.CC_NEWLINE) break
        p++
    }
    return p
}

private fun isConnectorBetween(doc: CanonDoc, sIn: Int, eIn: Int, hits: HitBuffer, hasCopula: Boolean): Boolean {
    var s = sIn; var e = eIn
    while (s < e && isPureSep(doc.cps[s])) s++
    while (e > s && isPureSep(doc.cps[e - 1])) e--
    if (s >= e) return true
    if (!hasCopula) return false
    val hc = hits.cat; val hs = hits.start; val he = hits.end
    for (k in 0 until hits.size) if (hc[k].toInt() == ModelConstants.CAT_COPULA && hs[k] == s && he[k] == e) return true
    return false
}

private fun hasAssignmentCueLeft(doc: CanonDoc, leftLimit: Int, candStart: Int, hits: HitBuffer, hasCopula: Boolean): Boolean {
    var e = candStart
    while (e > leftLimit && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 10)) e--
    if (e <= leftLimit) return false
    val last = doc.cps[e - 1]
    if (last == 58 || last == 0xFF1A || last == 61 || last == 45 || last == 0x2014) return true
    if (!hasCopula) return false
    val hc = hits.cat; val hs = hits.start; val he = hits.end
    for (k in 0 until hits.size) if (hc[k].toInt() == ModelConstants.CAT_COPULA && he[k] == e && hs[k] >= leftLimit) return true
    return false
}

private fun isAlternativeBetween(doc: CanonDoc, sIn: Int, eIn: Int, hits: HitBuffer, hasAlt: Boolean): Boolean {
    if (sIn >= eIn || eIn - sIn > 20) return false
    var s = sIn; var e = eIn
    while (s < e && (doc.cps[s] == 32 || doc.cps[s] == 10)) s++
    while (e > s && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 10)) e--
    if (s >= e) return false
    if (e - s == 1 && (doc.cps[s] == 44 || doc.cps[s] == 0x3001 || doc.cps[s] == 47)) return true
    if (!hasAlt) return false
    val hc = hits.cat; val hs = hits.start; val he = hits.end
    for (k in 0 until hits.size) if (hc[k].toInt() == ModelConstants.CAT_ALTERNATIVE && hs[k] == s && he[k] == e) return true
    return false
}

private fun hasBracketedLabelRight(doc: CanonDoc, candEnd: Int, nextBound: Int, hits: HitBuffer): Boolean {
    if ((hits.mask and (1 shl ModelConstants.CAT_STRONG_LABEL)) == 0) return false
    val cps = doc.cps; var p = candEnd
    while (p < nextBound && cps[p] == 32) p++
    if (p >= nextBound) return false
    val closeCp = when (cps[p]) { 40 -> 41; 91 -> 93; 0x3010 -> 0x3011; else -> -1 }
    if (closeCp < 0) return false
    val innerStart = p + 1; val limit = minOf(nextBound, innerStart + 40); var innerEnd = -1
    for (q in innerStart until limit) {
        if (cps[q] == closeCp) { innerEnd = q; break }
        if (clauseDelimKind(doc, q) != 0) return false
    }
    if (innerEnd <= innerStart) return false
    var hasStrong = false
    val hc = hits.cat; val hs = hits.start; val he = hits.end
    for (k in 0 until hits.size) {
        if (hs[k] < innerStart || he[k] > innerEnd) continue
        val cid = hc[k].toInt()
        if ((BRACKET_BAD_MASK and (1 shl cid)) != 0) return false
        if (cid == ModelConstants.CAT_STRONG_LABEL && innerEnd - he[k] <= 3) hasStrong = true
    }
    return hasStrong
}

private fun hasTextDestinationPattern(
    doc: CanonDoc, clauseStart: Int, candStart: Int, candEnd: Int, rightClauseEnd: Int, hits: HitBuffer,
): Boolean {
    val cps = doc.cps; val hc = hits.cat; val hs = hits.start; val he = hits.end
    for (i in 0 until hits.size) {
        if (hc[i].toInt() != ModelConstants.CAT_DESTINATION || hs[i] < clauseStart || he[i] > candStart) continue
        val gapW = widthDist(doc, he[i], candStart)
        if (gapW <= 2) return true
        val tailS = maxOf(he[i], candStart - 10)
        if (gapW <= 36) {
            val seg = IntArray(10); var cnt = 0
            for (k in tailS until candStart) if (cps[k] < 128) seg[cnt++] = cps[k]
            var a = 0; var b = cnt
            while (a < b && (seg[a] == 32 || seg[a] == 9 || seg[a] == 10 || seg[a] == 13)) a++
            while (b > a && (seg[b - 1] == 32 || seg[b - 1] == 9 || seg[b - 1] == 10 || seg[b - 1] == 13)) b--
            val sl = b - a
            if (sl > 0 && (seg[b - 1] == 58 || (sl == 2 && seg[a] == 116 && seg[a + 1] == 111) ||
                (sl >= 3 && seg[b - 3] == 32 && seg[b - 2] == 116 && seg[b - 1] == 111))) return true
        }
        if (gapW <= 4 && candEnd < rightClauseEnd) {
            val rseg = IntArray(8); var cnt = 0
            for (k in candEnd until minOf(rightClauseEnd, candEnd + 8)) if (cps[k] < 128) rseg[cnt++] = cps[k]
            var a = 0
            while (a < cnt && (rseg[a] == 32 || rseg[a] == 9 || rseg[a] == 10 || rseg[a] == 13)) a++
            val rl = cnt - a
            if (rl >= 2 && rseg[a] == 116 && rseg[a + 1] == 111 && (rl == 2 || rseg[a + 2] == 32)) return true
        }
    }
    return false
}

private fun isSenderHeaderCandidate(doc: CanonDoc, cand: Candidate, candCount: Int): Boolean {
    if (candCount < 2 || cand.isAlphanumeric || cand.startCp > 2 || cand.code.length !in 4..6) return false
    var p = cand.endCp
    while (p < doc.len && doc.classes[p] == ModelConstants.CC_SPACE) p++
    return p + 1 < doc.len && doc.classes[p] == ModelConstants.CC_NEWLINE && doc.classes[p + 1] == ModelConstants.CC_NEWLINE
}

// Keep veto marking, list detection, and feature proximity in separate methods for HotSpot C2.
internal fun computeVetoesAndFeatures(
    doc: CanonDoc, candidates: List<Candidate>, hits: HitBuffer, webMatches: List<WebOtpMatch>,
    sameW: Int, crossW: Int, skipVetoedFeatures: Boolean, sc: FeatureScratch,
): Boolean {
    val candCount = candidates.size
    if (candCount == 0) return false
    sc.ensure(candCount)
    val n = doc.len; val hitMask = hits.mask
    val hasCopula = (hitMask and (1 shl ModelConstants.CAT_COPULA)) != 0
    val hasDest = (hitMask and (1 shl ModelConstants.CAT_DESTINATION)) != 0
    val hasVetoHits = (hitMask and VETO_CAT_MASK) != 0

    for (idx in 0 until candCount) {
        val c = candidates[idx]
        val ls = computeLeftClauseStart(doc, if (idx > 0) candidates[idx - 1].endCp else 0, c.startCp, sameW)
        val re = computeRightClauseEnd(doc, c.endCp, if (idx + 1 < candCount) candidates[idx + 1].startCp else n, sameW)
        sc.leftStarts[idx] = ls; sc.rightEnds[idx] = re
        val v = markVeto(doc, c, candCount, ls, re, hits, hasCopula, hasDest, hasVetoHits)
        sc.isRefVetoed[idx] = (v and 0x7E) != 0
        sc.vetoes[idx] = v
    }
    if (candCount > 1) markLists(doc, candidates, hits, sc)
    if (skipVetoedFeatures) {
        var anyOk = false
        for (i in 0 until candCount) if (sc.vetoes[i] == 0) { anyOk = true; break }
        if (!anyOk) return false
    }
    var oneParagraph = true
    for (k in 0 until n) if (doc.classes[k] == ModelConstants.CC_NEWLINE) { oneParagraph = false; break }
    val hasAlt = candCount > 1 && (hitMask and (1 shl ModelConstants.CAT_ALTERNATIVE)) != 0
    val hasBlockers = (hitMask and BLOCKER_CAT_MASK) != 0
    for (idx in 0 until candCount) {
        val fOff = idx * ModelConstants.FEATURE_COUNT
        sc.rowsFlat.fill(0, fOff, fOff + ModelConstants.FEATURE_COUNT)
        if (skipVetoedFeatures && sc.vetoes[idx] != 0 && candCount == 1) continue
        fillFeatureRow(doc, candidates, idx, hits, webMatches, sameW, crossW, oneParagraph, hasCopula, hasAlt, hasBlockers, sc, fOff)
    }
    return true
}

private fun markVeto(
    doc: CanonDoc, c: Candidate, candCount: Int, ls: Int, re: Int, hits: HitBuffer,
    hasCopula: Boolean, hasDest: Boolean, hasVetoHits: Boolean,
): Int {
    val cps = doc.cps; val classes = doc.classes
    var v = 0
    var p = c.startCp - 1
    while (p >= ls && classes[p] == ModelConstants.CC_SPACE) p--
    if (p >= ls && classes[p] == ModelConstants.CC_CURRENCY) v = v or VetoFlags.CURRENCY
    if (hasDest && hasTextDestinationPattern(doc, ls, c.startCp, c.endCp, re, hits)) v = v or VetoFlags.DESTINATION
    if (hasVetoHits) {
        val hc = hits.cat; val hs = hits.start; val he = hits.end
        for (k in 0 until hits.size) {
            val cid = hc[k].toInt(); val s = hs[k]; val e = he[k]
            if (cid == ModelConstants.CAT_REF_BEFORE && s >= ls && e <= c.startCp) {
                if (widthDist(doc, e, c.startCp) <= 8 && isConnectorBetween(doc, e, c.startCp, hits, hasCopula)) v = v or VetoFlags.REF_DIRECT
            } else if ((cid == ModelConstants.CAT_REF_AFTER || cid == ModelConstants.CAT_UNIT_TIME) && s >= c.endCp && e <= re) {
                if (widthDist(doc, c.endCp, s) <= 4) {
                    var pure = true; for (q in c.endCp until s) if (!isPureSep(cps[q])) { pure = false; break }
                    if (pure) v = v or VetoFlags.REF_DIRECT
                }
            } else if (cid == ModelConstants.CAT_OTHER_PURPOSE && s >= ls && e <= re) v = v or VetoFlags.OTHER_PURPOSE
        }
    }
    for (k in c.endCp until re) if (cps[k] == 37) { v = v or (if (k == c.endCp) VetoFlags.DATE_PHONE else VetoFlags.OTHER_PURPOSE); break }
    if (isSenderHeaderCandidate(doc, c, candCount)) v = v or VetoFlags.REF_DIRECT
    if (c.isAlphaNoise) v = v or VetoFlags.ALPHANUM_NOISE
    if (doc.inLink(c.startCp, c.endCp) || isInUrlOrEmailOrMustache(c.startCp, c.endCp, doc)) v = v or VetoFlags.IN_URL
    return v
}

private fun markLists(doc: CanonDoc, candidates: List<Candidate>, hits: HitBuffer, sc: FeatureScratch) {
    val candCount = candidates.size; val n = doc.len
    val hasAlt = (hits.mask and (1 shl ModelConstants.CAT_ALTERNATIVE)) != 0
    var runStart = 0
    while (runStart < candCount) {
        var runEnd = runStart
        while (runEnd + 1 < candCount && isAlternativeBetween(doc, candidates[runEnd].endCp, candidates[runEnd + 1].startCp, hits, hasAlt)) runEnd++
        val runLen = runEnd - runStart + 1
        if (runLen >= 3) {
            val distinct = HashSet<String>(runLen)
            for (k in runStart..runEnd) distinct.add(candidates[k].code)
            if (distinct.size >= 3) for (k in runStart..runEnd) sc.vetoes[k] = sc.vetoes[k] or VetoFlags.LIST_MEMBER
        } else if (runLen == 2 && sc.isRefVetoed[runStart] && candidates[runStart].isAlphanumeric == candidates[runEnd].isAlphanumeric) {
            val c2 = candidates[runEnd]; val r2End = sc.rightEnds[runEnd]
            var hasOwn = hasBracketedLabelRight(doc, c2.endCp, if (runEnd + 1 < candCount) candidates[runEnd + 1].startCp else n, hits)
            if (!hasOwn) {
                val hc = hits.cat; val hs = hits.start; val he = hits.end
                for (k in 0 until hits.size) {
                    val cid = hc[k].toInt()
                    if ((cid == ModelConstants.CAT_STRONG_LABEL || cid == ModelConstants.CAT_SHORT_LABEL) && hs[k] >= c2.endCp && he[k] <= r2End) {
                        hasOwn = true; break
                    }
                }
            }
            if (!hasOwn) { sc.vetoes[runEnd] = sc.vetoes[runEnd] or VetoFlags.LIST_MEMBER; sc.isRefVetoed[runEnd] = true }
        }
        runStart = runEnd + 1
    }
    if ((hits.mask and (1 shl ModelConstants.CAT_LIST_INTRO)) != 0) {
        val c0 = candidates[0].code
        var multi = false; for (i in 1 until candCount) if (candidates[i].code != c0) { multi = true; break }
        if (multi) for (i in 0 until candCount) sc.vetoes[i] = sc.vetoes[i] or VetoFlags.LIST_MEMBER
    }
}

private fun fillFeatureRow(
    doc: CanonDoc, candidates: List<Candidate>, idx: Int, hits: HitBuffer, webMatches: List<WebOtpMatch>,
    sameW: Int, crossW: Int, oneParagraph: Boolean, hasCopula: Boolean, hasAlt: Boolean, hasBlockers: Boolean,
    sc: FeatureScratch, fOff: Int,
) {
    val f = sc.rowsFlat; val cand = candidates[idx]; val candCount = candidates.size; val n = doc.len
    val ls = sc.leftStarts[idx]; val re = sc.rightEnds[idx]
    val pb = if (idx > 0) candidates[idx - 1].endCp else 0
    val nb = if (idx + 1 < candCount) candidates[idx + 1].startCp else n
    val within = oneParagraph && widthDist(doc, pb, nb) < crossW
    val cls = if (within) pb else computeCrossLeftStart(doc, pb, cand.startCp, crossW)
    val cre = if (within) nb else computeCrossRightEnd(doc, cand.endCp, nb, crossW)

    f[fOff + FeatIdx.DIGIT_LEN] = minOf(255, cand.code.length)
    f[fOff + FeatIdx.IS_SIX_DIGITS] = if (!cand.isAlphanumeric && cand.code.length == 6) 1 else 0
    f[fOff + FeatIdx.IS_GROUPED] = if (cand.isGrouped) 1 else 0
    f[fOff + FeatIdx.CAND_COUNT] = minOf(8, candCount)
    if (candCount > 1) {
        for (j in 0 until candCount) if (j != idx && candidates[j].code == cand.code) { f[fOff + FeatIdx.IS_REPEATED] = 1; break }
    }
    if (webMatches.isNotEmpty()) {
        for (w in webMatches) if (w.code == cand.code) { f[fOff + FeatIdx.IS_WEBOTP] = 1; break }
    }
    f[fOff + FeatIdx.HAS_BRAND_PREFIX] = if (cand.brandPrefix != null) 1 else 0
    f[fOff + FeatIdx.IS_FIRST_CLAUSE] = if (ls == 0) 1 else 0

    addProximity(doc, cand, ls, re, nb, cls, cre, hits, sameW, crossW, hasCopula, hasBlockers, f, fOff)
    f[fOff + FeatIdx.SAME_STRONG_LR] = maxOf(f[fOff + FeatIdx.SAME_STRONG_L], f[fOff + FeatIdx.SAME_STRONG_R])

    if (idx > 0 && sc.vetoes[idx] == 0 && sc.isRefVetoed[idx - 1] &&
        hasAssignmentCueLeft(doc, candidates[idx - 1].endCp, cand.startCp, hits, hasCopula)) {
        var noHard = true
        for (k in candidates[idx - 1].endCp until cand.startCp) if (clauseDelimKind(doc, k) == 1) { noHard = false; break }
        if (noHard) {
            val extLs = sc.leftStarts[idx - 1]; val prevS = candidates[idx - 1].startCp
            var bestCr = 0; val hc = hits.cat; val hs = hits.start; val he = hits.end
            for (k in 0 until hits.size) {
                if (hc[k].toInt() == ModelConstants.CAT_STRONG_LABEL && hs[k] >= extLs && he[k] <= prevS) {
                    val cl = closeness(widthDist(doc, he[k], cand.startCp), sameW)
                    if (cl > bestCr) bestCr = cl
                }
            }
            f[fOff + FeatIdx.CROSS_REF_LABEL_L] = bestCr
            if (bestCr > f[fOff + FeatIdx.SAME_STRONG_LR]) f[fOff + FeatIdx.SAME_STRONG_LR] = bestCr
        }
    }

    var isAlt = false
    if (idx > 0 && !sc.isRefVetoed[idx - 1] && candidates[idx - 1].code != cand.code) {
        isAlt = isAlternativeBetween(doc, candidates[idx - 1].endCp, cand.startCp, hits, hasAlt)
    }
    if (!isAlt && idx + 1 < candCount && !sc.isRefVetoed[idx + 1] && candidates[idx + 1].code != cand.code) {
        isAlt = isAlternativeBetween(doc, cand.endCp, candidates[idx + 1].startCp, hits, hasAlt)
    }
    f[fOff + FeatIdx.IS_ALTERNATIVE] = if (isAlt) 1 else 0
    f[fOff + FeatIdx.IS_VETOED] = if (sc.vetoes[idx] != 0) 1 else 0
    f[fOff + FeatIdx.IS_ALPHANUMERIC] = if (cand.isAlphanumeric) 1 else 0
    f[fOff + FeatIdx.ALPHA_RANDOMNESS] = cand.alphaRandomness
    val st = doc.styleAt(cand.startCp)
    if (st != 0) {
        val prom = (if ((st and StyleBits.BOLD) != 0) 40 else 0) + (if ((st and StyleBits.LARGE_FONT) != 0) 60 else 0) +
            (if ((st and StyleBits.CENTERED) != 0) 40 else 0) + (if ((st and StyleBits.ISOLATED_BLOCK) != 0) 50 else 0) +
            (if ((st and StyleBits.CODE_TAG) != 0) 40 else 0)
        f[fOff + FeatIdx.HTML_PROMINENCE] = minOf(255, prom)
    }
    f[fOff + FeatIdx.HTML_IN_LINK] = if (doc.inLink(cand.startCp, cand.endCp)) 1 else 0
    f[fOff + FeatIdx.IS_SENDER_HEADER] = if (isSenderHeaderCandidate(doc, cand, candCount)) 1 else 0
}

private fun addProximity(
    doc: CanonDoc, cand: Candidate, ls: Int, re: Int, nb: Int, cls: Int, cre: Int,
    hits: HitBuffer, sameW: Int, crossW: Int, hasCopula: Boolean, hasBlockers: Boolean, f: IntArray, fOff: Int,
) {
    val cps = doc.cps; val hc = hits.cat; val hs = hits.start; val he = hits.end; val sz = hits.size
    var maxLeftBlockerEnd = -1; var minRightBlockerStart = doc.len + 1; var hasCrossLeftPassive = false
    if (hasBlockers) {
        for (k in 0 until sz) {
            val cid = hc[k].toInt(); val s = hs[k]; val e = he[k]
            if (cid == ModelConstants.CAT_DISTRACTION && isTldHit(cps, s)) continue
            val bit = 1 shl cid
            if (s >= ls && e <= cand.startCp) {
                if ((LEFT_BLOCK_MASK and bit) != 0 && e > maxLeftBlockerEnd) maxLeftBlockerEnd = e
            } else if (s >= cand.endCp && e <= re) {
                if ((RIGHT_BLOCK_MASK and bit) != 0) {
                    if ((cid == ModelConstants.CAT_REF_AFTER || cid == ModelConstants.CAT_DISTRACTION || cid == ModelConstants.CAT_UNIT_TIME) && hasDigitBetween(cps, cand.endCp, s)) continue
                    if (s < minRightBlockerStart) minRightBlockerStart = s
                }
            } else if (s >= cls && e <= ls && cid == ModelConstants.CAT_PASSIVE_STATUS) hasCrossLeftPassive = true
        }
    }
    var hasImmConn = false
    for (k in 0 until sz) {
        val cid = hc[k].toInt(); val s = hs[k]; val e = he[k]
        if (cid == ModelConstants.CAT_DISTRACTION && isTldHit(cps, s)) continue
        var slot = -1; var dist = 0; var win = sameW
        if (s >= ls && e <= cand.startCp) {
            if (cid <= ModelConstants.CAT_AUTH_PURPOSE && e <= maxLeftBlockerEnd) continue
            if (cid <= ModelConstants.CAT_WEAK_LABEL && !hasImmConn) hasImmConn = isConnectorBetween(doc, e, cand.startCp, hits, hasCopula)
            slot = PROX_L[cid]; dist = widthDist(doc, e, cand.startCp)
        } else if (s >= cand.endCp && e <= re) {
            if (cid <= ModelConstants.CAT_AUTH_PURPOSE && e > minRightBlockerStart) continue
            slot = PROX_R[cid]; if (slot < 0) continue
            dist = widthDist(doc, cand.endCp, s)
            if (cid == ModelConstants.CAT_REF_AFTER && dist > 4) continue
            if ((cid == ModelConstants.CAT_REF_AFTER || cid == ModelConstants.CAT_DISTRACTION) && hasDigitBetween(cps, cand.endCp, s)) continue
        } else if (s >= cls && e <= ls) {
            if (cid == ModelConstants.CAT_AUTH_PURPOSE && hasCrossLeftPassive) continue
            slot = PROX_C[cid]; dist = widthDist(doc, e, cand.startCp); win = crossW
        } else if (s >= re && e <= cre) {
            slot = PROX_C[cid]; dist = widthDist(doc, cand.endCp, s); win = crossW
        }
        if (slot >= 0) {
            val cl = closeness(dist, win)
            val idxSlot = fOff + slot
            if (cl > f[idxSlot]) f[idxSlot] = cl
        }
    }
    f[fOff + FeatIdx.HAS_BRACKET_LABEL_R] = if (hasBracketedLabelRight(doc, cand.endCp, nb, hits)) 1 else 0
    f[fOff + FeatIdx.HAS_IMM_CONNECTOR_L] = if (hasImmConn) 1 else 0
}
