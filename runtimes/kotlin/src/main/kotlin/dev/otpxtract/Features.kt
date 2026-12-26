package dev.otpxtract

internal object VetoFlags {
    const val IN_URL = 1 shl 0
    const val DESTINATION = 1 shl 1
    const val CURRENCY = 1 shl 2
    const val REF_DIRECT = 1 shl 3
    const val OTHER_PURPOSE = 1 shl 4
    const val DATE_PHONE = 1 shl 5
    const val LIST_MEMBER = 1 shl 6
    const val ALPHANUM_NOISE = 1 shl 7
    const val WEBOTP_CONFLICT = 1 shl 8

    val NAMES = listOf(
        IN_URL to "in_url", DESTINATION to "destination", CURRENCY to "currency",
        REF_DIRECT to "ref_direct", OTHER_PURPOSE to "other_purpose", DATE_PHONE to "date_phone",
        LIST_MEMBER to "list_member", ALPHANUM_NOISE to "alphanum_noise", WEBOTP_CONFLICT to "webotp_conflict",
    )
}

internal object FeatIdx {
    const val DIGIT_LEN = 0; const val IS_SIX_DIGITS = 1; const val IS_GROUPED = 2; const val CAND_COUNT = 3
    const val IS_REPEATED = 4; const val IS_WEBOTP = 5; const val HAS_BRAND_PREFIX = 6; const val IS_FIRST_CLAUSE = 7
    const val SAME_STRONG_L = 8; const val SAME_STRONG_R = 9; const val SAME_STRONG_LR = 10
    const val SAME_SHORT_L = 11; const val SAME_SHORT_R = 12; const val SAME_WEAK_L = 13; const val SAME_WEAK_R = 14
    const val SAME_AUTH_L = 15; const val SAME_AUTH_R = 16; const val SAME_ACTION_L = 17; const val SAME_ACTION_R = 18
    const val SAME_EXPIRY_L = 19; const val SAME_EXPIRY_R = 20; const val SAME_SECRECY_L = 21; const val SAME_SECRECY_R = 22
    const val SAME_REF_BEFORE_L = 23; const val SAME_REF_AFTER_R = 24; const val SAME_OTHER_PURPOSE_LR = 25
    const val SAME_DESTINATION_L = 26; const val SAME_PASSIVE_LR = 27; const val SAME_DISTRACTION_LR = 28
    const val SAME_CHANGE_CONTACT_L = 29; const val SAME_APPROVAL_R = 30; const val SAME_COPULA_L = 31
    const val CROSS_STRONG = 32; const val CROSS_AUTH = 33; const val CROSS_EXPIRY = 34
    const val CROSS_SECRECY = 35; const val CROSS_PASSIVE = 36; const val CROSS_OTHER_PURPOSE = 37
    const val HAS_BRACKET_LABEL_R = 38; const val HAS_IMM_CONNECTOR_L = 39; const val CROSS_REF_LABEL_L = 40
    const val IS_ALTERNATIVE = 41; const val IS_VETOED = 42
    const val IS_ALPHANUMERIC = 43; const val ALPHA_RANDOMNESS = 44
    const val HTML_PROMINENCE = 45; const val HTML_IN_LINK = 46; const val IS_SENDER_HEADER = 47
}

private fun isPureSep(cp: Int): Boolean = when (cp) {
    32, 9, 10, 40, 91, 34, 39, 35, 61, 45, 58, 0x2014, 0x3010, 0x300C, 0x300E, 0xFF1A -> true
    else -> false
}

private class Proximity(val left: Int? = null, val right: Int? = null, val cross: Int? = null)

private val proximity = arrayOfNulls<Proximity>(ModelConstants.CAT_APPROVAL + 1).apply {
    this[ModelConstants.CAT_STRONG_LABEL] = Proximity(left = FeatIdx.SAME_STRONG_L, right = FeatIdx.SAME_STRONG_R, cross = FeatIdx.CROSS_STRONG)
    this[ModelConstants.CAT_SHORT_LABEL] = Proximity(left = FeatIdx.SAME_SHORT_L, right = FeatIdx.SAME_SHORT_R)
    this[ModelConstants.CAT_WEAK_LABEL] = Proximity(left = FeatIdx.SAME_WEAK_L, right = FeatIdx.SAME_WEAK_R)
    this[ModelConstants.CAT_AUTH_PURPOSE] = Proximity(left = FeatIdx.SAME_AUTH_L, right = FeatIdx.SAME_AUTH_R, cross = FeatIdx.CROSS_AUTH)
    this[ModelConstants.CAT_INPUT_ACTION] = Proximity(left = FeatIdx.SAME_ACTION_L, right = FeatIdx.SAME_ACTION_R)
    this[ModelConstants.CAT_EXPIRY] = Proximity(left = FeatIdx.SAME_EXPIRY_L, right = FeatIdx.SAME_EXPIRY_R, cross = FeatIdx.CROSS_EXPIRY)
    this[ModelConstants.CAT_SECRECY] = Proximity(left = FeatIdx.SAME_SECRECY_L, right = FeatIdx.SAME_SECRECY_R, cross = FeatIdx.CROSS_SECRECY)
    this[ModelConstants.CAT_REF_BEFORE] = Proximity(left = FeatIdx.SAME_REF_BEFORE_L)
    this[ModelConstants.CAT_REF_AFTER] = Proximity(right = FeatIdx.SAME_REF_AFTER_R)
    this[ModelConstants.CAT_OTHER_PURPOSE] = Proximity(left = FeatIdx.SAME_OTHER_PURPOSE_LR, right = FeatIdx.SAME_OTHER_PURPOSE_LR, cross = FeatIdx.CROSS_OTHER_PURPOSE)
    this[ModelConstants.CAT_DESTINATION] = Proximity(left = FeatIdx.SAME_DESTINATION_L)
    this[ModelConstants.CAT_PASSIVE_STATUS] = Proximity(left = FeatIdx.SAME_PASSIVE_LR, right = FeatIdx.SAME_PASSIVE_LR, cross = FeatIdx.CROSS_PASSIVE)
    this[ModelConstants.CAT_DISTRACTION] = Proximity(left = FeatIdx.SAME_DISTRACTION_LR, right = FeatIdx.SAME_DISTRACTION_LR)
    this[ModelConstants.CAT_COPULA] = Proximity(left = FeatIdx.SAME_COPULA_L)
    this[ModelConstants.CAT_CHANGE_CONTACT] = Proximity(left = FeatIdx.SAME_CHANGE_CONTACT_L)
    this[ModelConstants.CAT_APPROVAL] = Proximity(right = FeatIdx.SAME_APPROVAL_R)
}

private fun widthDist(doc: CanonDoc, a: Int, b: Int): Int = if (b <= a) 0 else doc.prefixWidth[b] - doc.prefixWidth[a]
private fun closeness(wDist: Int, maxW: Int): Int = if (wDist < 0 || wDist > maxW) 0 else 255 - minOf(254, wDist)
private fun allPureSep(doc: CanonDoc, s: Int, e: Int): Boolean {
    for (k in s until e) if (!isPureSep(doc.cps[k])) return false
    return true
}

private fun clauseDelimKind(doc: CanonDoc, pos: Int): Int {
    val cc = doc.classes[pos]
    if (cc == ModelConstants.CC_CLAUSE_HARD) return 1
    if (cc == ModelConstants.CC_COLON) return 2
    if (cc == ModelConstants.CC_NEWLINE) return 3
    if (doc.cps[pos] == 46) {
        if (pos + 1 >= doc.cps.size) return 1
        when (doc.cps[pos + 1]) {
            32, 0x0A, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F -> return 1
        }
    }
    return 0
}

private fun computeLeftClauseStart(doc: CanonDoc, prevBound: Int, candStart: Int, maxW: Int): Int {
    val target = doc.prefixWidth[candStart] - maxW
    var pos = candStart
    var pure = true
    while (pos > prevBound && doc.prefixWidth[pos] > target) {
        pos--
        val kind = clauseDelimKind(doc, pos)
        if (kind == 1 || (kind != 0 && !pure)) return pos + 1
        if (kind == 3 && pos > prevBound && doc.prefixWidth[pos] > target &&
            doc.classes[pos - 1] == ModelConstants.CC_NEWLINE) return pos + 1
        if (pure && !isPureSep(doc.cps[pos])) pure = false
    }
    return pos
}

private fun computeRightClauseEnd(doc: CanonDoc, candEnd: Int, nextBound: Int, maxW: Int): Int {
    val targetPw = doc.prefixWidth[candEnd] + maxW
    var p = candEnd
    while (p < nextBound && doc.prefixWidth[p] < targetPw) {
        if (clauseDelimKind(doc, p) != 0) return p
        p++
    }
    return p
}

private fun computeCrossLeftStart(doc: CanonDoc, prevBound: Int, candStart: Int, maxW: Int): Int {
    val target = doc.prefixWidth[candStart] - maxW
    var left = candStart
    while (left > prevBound && doc.prefixWidth[left] > target) left--
    // The canonicalizer removes any spaces between consecutive newlines.
    var p = left
    while (p + 1 < candStart) {
        if (doc.classes[p] == ModelConstants.CC_NEWLINE && doc.classes[p + 1] == ModelConstants.CC_NEWLINE) {
            left = p + 2
            p++
        }
        p++
    }
    return left
}

private fun computeCrossRightEnd(doc: CanonDoc, candEnd: Int, nextBound: Int, maxW: Int): Int {
    val target = doc.prefixWidth[candEnd] + maxW
    var p = candEnd
    while (p < nextBound && doc.prefixWidth[p] < target) {
        if (doc.classes[p] == ModelConstants.CC_NEWLINE && p + 1 < nextBound &&
            doc.classes[p + 1] == ModelConstants.CC_NEWLINE) break
        p++
    }
    return p
}

private fun isConnectorBetween(doc: CanonDoc, sIn: Int, eIn: Int, copulaSpans: List<LexiconHit>): Boolean {
    var s = sIn; var e = eIn
    while (s < e && isPureSep(doc.cps[s])) s++
    while (e > s && isPureSep(doc.cps[e - 1])) e--
    if (s >= e) return true
    for ((_, cs, ce) in copulaSpans) if (cs == s && ce == e) return true
    return false
}

private fun hasAssignmentCueLeft(doc: CanonDoc, leftLimit: Int, candStart: Int, copulaSpans: List<LexiconHit>): Boolean {
    var e = candStart
    while (e > leftLimit && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 10)) e--
    if (e <= leftLimit) return false
    val last = doc.cps[e - 1]
    if (last == 58 || last == 0xFF1A || last == 61 || last == 45 || last == 0x2014) return true
    for ((_, cs, ce) in copulaSpans) if (ce == e && cs >= leftLimit) return true
    return false
}

private fun isAlternativeBetween(doc: CanonDoc, sIn: Int, eIn: Int, altSpans: List<LexiconHit>): Boolean {
    if (sIn >= eIn || eIn - sIn > 20) return false
    var s = sIn; var e = eIn
    while (s < e && (doc.cps[s] == 32 || doc.cps[s] == 0x0A)) s++
    while (e > s && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 0x0A)) e--
    if (s >= e) return false
    if (e - s == 1 && (doc.cps[s] == 44 || doc.cps[s] == 0x3001 || doc.cps[s] == 47)) return true
    for ((_, aS, aE) in altSpans) if (aS == s && aE == e) return true
    return false
}

private fun hasBracketedLabelRight(doc: CanonDoc, candEnd: Int, nextBound: Int, hits: List<LexiconHit>): Boolean {
    val cps = doc.cps
    var p = candEnd
    while (p < nextBound && cps[p] == 32) p++
    if (p >= nextBound) return false
    val closeCp = when (cps[p]) { 40 -> 41; 91 -> 93; 0x3010 -> 0x3011; else -> -1 }
    if (closeCp < 0) return false
    val innerStart = p + 1
    val limit = minOf(nextBound, innerStart + 40)
    var innerEnd = -1
    for (q in innerStart until limit) {
        if (cps[q] == closeCp) { innerEnd = q; break }
        if (clauseDelimKind(doc, q) != 0) return false
    }
    if (innerEnd <= innerStart) return false
    var hasStrong = false
    for (h in hits) {
        if (h.startCp < innerStart || h.endCp > innerEnd) continue
        when (h.catId) {
            ModelConstants.CAT_SECRECY, ModelConstants.CAT_DISTRACTION, ModelConstants.CAT_OTHER_PURPOSE,
            ModelConstants.CAT_REF_AFTER, ModelConstants.CAT_DESTINATION, ModelConstants.CAT_PASSIVE_STATUS -> return false
            ModelConstants.CAT_STRONG_LABEL -> if (innerEnd - h.endCp <= 3) hasStrong = true
        }
    }
    return hasStrong
}

private fun hasTextDestinationPattern(
    doc: CanonDoc, clauseStart: Int, candStart: Int, candEnd: Int, rightClauseEnd: Int, hits: List<LexiconHit>,
): Boolean {
    val cps = doc.cps
    for (h in hits) {
        if (h.catId != ModelConstants.CAT_DESTINATION) continue
        if (h.startCp >= clauseStart && h.endCp <= candStart) {
            val gapW = widthDist(doc, h.endCp, candStart)
            if (gapW <= 2) return true
            val tailS = maxOf(h.endCp, candStart - 10)
            val segSb = StringBuilder()
            for (k in tailS until candStart) if (cps[k] < 128) segSb.append(cps[k].toChar())
            val seg = segSb.toString().trim()
            if ((seg == "to" || seg.endsWith(" to") || seg.endsWith(":")) && gapW <= 36) return true
            if (gapW <= 4 && candEnd < rightClauseEnd) {
                val rSb = StringBuilder()
                for (k in candEnd until minOf(rightClauseEnd, candEnd + 8)) if (cps[k] < 128) rSb.append(cps[k].toChar())
                val rseg = rSb.toString().trimStart()
                if (rseg.startsWith("to ") || rseg == "to") return true
            }
        }
    }
    return false
}

private fun isSenderHeaderCandidate(doc: CanonDoc, cand: Candidate, allCands: List<Candidate>): Boolean {
    if (allCands.size < 2 || cand.isAlphanumeric || cand.startCp > 2) return false
    if (cand.code.length !in 4..6) return false
    val n = doc.cps.size
    var p = cand.endCp
    while (p < n && doc.classes[p] == ModelConstants.CC_SPACE) p++
    return p + 1 < n && doc.classes[p] == ModelConstants.CC_NEWLINE && doc.classes[p + 1] == ModelConstants.CC_NEWLINE
}

internal class CandidateFeatures(
    private val doc: CanonDoc,
    private val candidates: List<Candidate>,
    private val hits: List<LexiconHit>,
    private val webMatches: List<WebOtpMatch>,
    private val sameClauseMaxW: Int,
    private val crossClauseMaxW: Int,
) {
    private val n = doc.cps.size
    private val candCount = candidates.size
    private val oneParagraph = ModelConstants.CC_NEWLINE !in doc.classes
    private val leftStarts = IntArray(candCount)
    private val rightEnds = IntArray(candCount)
    private val isRefVetoed = BooleanArray(candCount)
    private val copulaSpans = hits.filter { it.catId == ModelConstants.CAT_COPULA }
    private val altSpans = if (candCount == 1) emptyList() else hits.filter { it.catId == ModelConstants.CAT_ALTERNATIVE }
    private val valueCounts = if (candCount > 1) HashMap<String, Int>() else null

    val vetoes = IntArray(candCount)
    val rows = Array(candCount) { IntArray(ModelConstants.FEATURE_COUNT) }

    init {
        for (idx in candidates.indices) {
            val cand = candidates[idx]
            val prev = if (idx > 0) candidates[idx - 1].endCp else 0
            val next = if (idx + 1 < candCount) candidates[idx + 1].startCp else n
            leftStarts[idx] = computeLeftClauseStart(doc, prev, cand.startCp, sameClauseMaxW)
            rightEnds[idx] = computeRightClauseEnd(doc, cand.endCp, next, sameClauseMaxW)
            markVetoes(idx, cand, leftStarts[idx], rightEnds[idx])
        }
        if (valueCounts != null) {
            markLists()
            for (c in candidates) valueCounts[c.code] = (valueCounts[c.code] ?: 0) + 1
            if (valueCounts.size > 1 && hits.any { it.catId == ModelConstants.CAT_LIST_INTRO }) {
                for (idx in candidates.indices) vetoes[idx] = vetoes[idx] or VetoFlags.LIST_MEMBER
            }
        }
        for (idx in candidates.indices) fillRow(idx, candidates[idx], rows[idx])
    }

    private fun markVetoes(idx: Int, cand: Candidate, left: Int, right: Int) {
        var v = 0

        var p = cand.startCp - 1
        while (p >= left && doc.classes[p] == ModelConstants.CC_SPACE) p--
        if (p >= left && doc.classes[p] == ModelConstants.CC_CURRENCY) { v = v or VetoFlags.CURRENCY }

        if (hasTextDestinationPattern(doc, left, cand.startCp, cand.endCp, right, hits)) {
            v = v or VetoFlags.DESTINATION
        }

        for (h in hits) {
            if (h.catId == ModelConstants.CAT_REF_BEFORE && h.startCp >= left && h.endCp <= cand.startCp) {
                val gw = widthDist(doc, h.endCp, cand.startCp)
                if (gw <= 8 && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) v = v or VetoFlags.REF_DIRECT
            } else if ((h.catId == ModelConstants.CAT_REF_AFTER || h.catId == ModelConstants.CAT_UNIT_TIME) && h.startCp >= cand.endCp && h.endCp <= right) {
                val gw = widthDist(doc, cand.endCp, h.startCp)
                if (gw <= 4 && allPureSep(doc, cand.endCp, h.startCp)) { v = v or VetoFlags.REF_DIRECT }
            } else if (h.catId == ModelConstants.CAT_OTHER_PURPOSE && h.startCp >= left && h.endCp <= right) {
                v = v or VetoFlags.OTHER_PURPOSE
            }
        }

        for (k in cand.endCp until right) {
            if (doc.cps[k] == 37) {
                v = v or (if (k == cand.endCp) VetoFlags.DATE_PHONE else VetoFlags.OTHER_PURPOSE)
                break
            }
        }
        if (isSenderHeaderCandidate(doc, cand, candidates)) v = v or VetoFlags.REF_DIRECT
        isRefVetoed[idx] = v != 0
        if (cand.isAlphaNoise) v = v or VetoFlags.ALPHANUM_NOISE
        if (doc.inLink(cand.startCp, cand.endCp) || isInUrlOrEmailOrMustache(cand.startCp, cand.endCp, doc)) {
            v = v or VetoFlags.IN_URL
        }
        vetoes[idx] = v
    }

    private fun markLists() {
        var runStart = 0
        while (runStart < candCount) {
            var runEnd = runStart
            while (runEnd + 1 < candCount && isAlternativeBetween(doc, candidates[runEnd].endCp, candidates[runEnd + 1].startCp, altSpans)) runEnd++
            val runLen = runEnd - runStart + 1
            if (runLen >= 3) {
                val distinct = HashSet<String>()
                for (k in runStart..runEnd) distinct.add(candidates[k].code)
                if (distinct.size >= 3) for (k in runStart..runEnd) vetoes[k] = vetoes[k] or VetoFlags.LIST_MEMBER
            } else if (runLen == 2 && isRefVetoed[runStart] && candidates[runStart].isAlphanumeric == candidates[runEnd].isAlphanumeric) {
                val c2 = candidates[runEnd]
                val next = if (runEnd + 1 < candCount) candidates[runEnd + 1].startCp else n
                val hasOwn = hasBracketedLabelRight(doc, c2.endCp, next, hits) || hits.any {
                    (it.catId == ModelConstants.CAT_STRONG_LABEL || it.catId == ModelConstants.CAT_SHORT_LABEL) &&
                        it.startCp >= c2.endCp && it.endCp <= rightEnds[runEnd]
                }
                if (!hasOwn) {
                    vetoes[runEnd] = vetoes[runEnd] or VetoFlags.LIST_MEMBER
                    isRefVetoed[runEnd] = true
                }
            }
            runStart = runEnd + 1
        }
    }

    private fun isTldHit(h: LexiconHit): Boolean =
        h.startCp >= 2 && doc.cps[h.startCp - 1] == 46 && (doc.cps[h.startCp - 2] in 97..122 || doc.cps[h.startCp - 2] in 48..57)

    private fun hasDigitBetween(a: Int, b: Int): Boolean {
        for (k in a until b) if (doc.cps[k] in 48..57) return true
        return false
    }

    private fun addProximity(idx: Int, cand: Candidate, f: IntArray) {
        val ls = leftStarts[idx]
        val re = rightEnds[idx]
        val pb = if (idx > 0) candidates[idx - 1].endCp else 0
        val nb = if (idx + 1 < candCount) candidates[idx + 1].startCp else n
        val withinBounds = oneParagraph && doc.prefixWidth[nb] - doc.prefixWidth[pb] < crossClauseMaxW
        val cls = if (withinBounds) pb else computeCrossLeftStart(doc, pb, cand.startCp, crossClauseMaxW)
        val cre = if (withinBounds) nb else computeCrossRightEnd(doc, cand.endCp, nb, crossClauseMaxW)

        var maxLeftBlockerEnd = -1; var minRightBlockerStart = n + 1; var hasCrossLeftPassive = false
        for (h in hits) {
            if (h.catId == ModelConstants.CAT_DISTRACTION && isTldHit(h)) continue
            if (h.startCp >= ls && h.endCp <= cand.startCp) {
                when (h.catId) {
                    ModelConstants.CAT_REF_BEFORE, ModelConstants.CAT_DESTINATION, ModelConstants.CAT_OTHER_PURPOSE, ModelConstants.CAT_DISTRACTION ->
                        if (h.endCp > maxLeftBlockerEnd) maxLeftBlockerEnd = h.endCp
                }
            } else if (h.startCp >= cand.endCp && h.endCp <= re) {
                when (h.catId) {
                    ModelConstants.CAT_SECRECY, ModelConstants.CAT_DISTRACTION, ModelConstants.CAT_REF_AFTER,
                    ModelConstants.CAT_OTHER_PURPOSE, ModelConstants.CAT_DESTINATION, ModelConstants.CAT_UNIT_TIME -> {
                        if ((h.catId == ModelConstants.CAT_REF_AFTER || h.catId == ModelConstants.CAT_DISTRACTION || h.catId == ModelConstants.CAT_UNIT_TIME) && hasDigitBetween(cand.endCp, h.startCp)) continue
                        if (h.startCp < minRightBlockerStart) minRightBlockerStart = h.startCp
                    }
                }
            } else if (h.startCp >= cls && h.endCp <= ls) {
                if (h.catId == ModelConstants.CAT_PASSIVE_STATUS) hasCrossLeftPassive = true
            }
        }

        var hasImmConn = false
        for (h in hits) {
            val cat = h.catId
            val slots = proximity.getOrNull(cat) ?: continue
            if (cat == ModelConstants.CAT_DISTRACTION && isTldHit(h)) continue
            val label = cat == ModelConstants.CAT_STRONG_LABEL || cat == ModelConstants.CAT_SHORT_LABEL || cat == ModelConstants.CAT_WEAK_LABEL
            val slot: Int
            val distance: Int
            var window = sameClauseMaxW
            if (h.startCp >= ls && h.endCp <= cand.startCp) {
                if ((label || cat == ModelConstants.CAT_AUTH_PURPOSE) && h.endCp <= maxLeftBlockerEnd) continue
                if (label && !hasImmConn) hasImmConn = isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)
                slot = slots.left ?: continue
                distance = widthDist(doc, h.endCp, cand.startCp)
            } else if (h.startCp >= cand.endCp && h.endCp <= re) {
                if ((label || cat == ModelConstants.CAT_AUTH_PURPOSE) && h.endCp > minRightBlockerStart) continue
                slot = slots.right ?: continue
                distance = widthDist(doc, cand.endCp, h.startCp)
                if (cat == ModelConstants.CAT_REF_AFTER && distance > 4) continue
                if ((cat == ModelConstants.CAT_REF_AFTER || cat == ModelConstants.CAT_DISTRACTION) && hasDigitBetween(cand.endCp, h.startCp)) continue
            } else if (h.startCp >= cls && h.endCp <= ls) {
                if (cat == ModelConstants.CAT_AUTH_PURPOSE && hasCrossLeftPassive) continue
                slot = slots.cross ?: continue
                distance = widthDist(doc, h.endCp, cand.startCp)
                window = crossClauseMaxW
            } else if (h.startCp >= re && h.endCp <= cre) {
                slot = slots.cross ?: continue
                distance = widthDist(doc, cand.endCp, h.startCp)
                window = crossClauseMaxW
            } else continue
            f[slot] = maxOf(f[slot], closeness(distance, window))
        }

        f[FeatIdx.HAS_BRACKET_LABEL_R] = if (hasBracketedLabelRight(doc, cand.endCp, nb, hits)) 1 else 0
        f[FeatIdx.HAS_IMM_CONNECTOR_L] = if (hasImmConn) 1 else 0
    }

    private fun fillRow(idx: Int, cand: Candidate, f: IntArray) {
        f[FeatIdx.DIGIT_LEN] = minOf(255, cand.code.length)
        f[FeatIdx.IS_SIX_DIGITS] = if (!cand.isAlphanumeric && cand.code.length == 6) 1 else 0
        f[FeatIdx.IS_GROUPED] = if (cand.isGrouped) 1 else 0
        f[FeatIdx.CAND_COUNT] = minOf(8, candCount)
        f[FeatIdx.IS_REPEATED] = if ((valueCounts?.get(cand.code) ?: 0) > 1) 1 else 0
        f[FeatIdx.IS_WEBOTP] = if (webMatches.any { it.code == cand.code }) 1 else 0
        f[FeatIdx.HAS_BRAND_PREFIX] = if (cand.brandPrefix != null) 1 else 0
        f[FeatIdx.IS_FIRST_CLAUSE] = if (leftStarts[idx] == 0) 1 else 0

        addProximity(idx, cand, f)
        f[FeatIdx.SAME_STRONG_LR] = maxOf(f[FeatIdx.SAME_STRONG_L], f[FeatIdx.SAME_STRONG_R])
        if (idx > 0 && vetoes[idx] == 0 && isRefVetoed[idx - 1] && hasAssignmentCueLeft(doc, candidates[idx - 1].endCp, cand.startCp, copulaSpans)) {
            var noHard = true
            for (k in candidates[idx - 1].endCp until cand.startCp) if (clauseDelimKind(doc, k) == 1) { noHard = false; break }
            if (noHard) {
                val extLs = leftStarts[idx - 1]
                var bestCr = 0
                for (h in hits) {
                    if (h.catId == ModelConstants.CAT_STRONG_LABEL && h.startCp >= extLs && h.endCp <= candidates[idx - 1].startCp) {
                        val cl = closeness(widthDist(doc, h.endCp, cand.startCp), sameClauseMaxW)
                        if (cl > bestCr) bestCr = cl
                    }
                }
                f[FeatIdx.CROSS_REF_LABEL_L] = bestCr
                if (bestCr > f[FeatIdx.SAME_STRONG_LR]) f[FeatIdx.SAME_STRONG_LR] = bestCr
            }
        }

        var isAlt = false
        if (idx > 0 && !isRefVetoed[idx - 1] && candidates[idx - 1].code != cand.code) {
            if (isAlternativeBetween(doc, candidates[idx - 1].endCp, cand.startCp, altSpans)) isAlt = true
        }
        if (!isAlt && idx + 1 < candCount && !isRefVetoed[idx + 1] && candidates[idx + 1].code != cand.code) {
            if (isAlternativeBetween(doc, cand.endCp, candidates[idx + 1].startCp, altSpans)) isAlt = true
        }
        f[FeatIdx.IS_ALTERNATIVE] = if (isAlt) 1 else 0
        f[FeatIdx.IS_VETOED] = if (vetoes[idx] != 0) 1 else 0
        f[FeatIdx.IS_ALPHANUMERIC] = if (cand.isAlphanumeric) 1 else 0
        f[FeatIdx.ALPHA_RANDOMNESS] = cand.alphaRandomness

        val stBits = doc.styleAt(cand.startCp)
        var prom = 0
        if ((stBits and StyleBits.BOLD) != 0) prom += 40
        if ((stBits and StyleBits.LARGE_FONT) != 0) prom += 60
        if ((stBits and StyleBits.CENTERED) != 0) prom += 40
        if ((stBits and StyleBits.ISOLATED_BLOCK) != 0) prom += 50
        if ((stBits and StyleBits.CODE_TAG) != 0) prom += 40
        f[FeatIdx.HTML_PROMINENCE] = minOf(255, prom)
        f[FeatIdx.HTML_IN_LINK] = if (doc.inLink(cand.startCp, cand.endCp)) 1 else 0
        f[FeatIdx.IS_SENDER_HEADER] = if (isSenderHeaderCandidate(doc, cand, candidates)) 1 else 0
    }
}
