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
    val targetPw = doc.prefixWidth[candStart] - maxW
    var minLeft = candStart
    while (minLeft > prevBound && doc.prefixWidth[minLeft] > targetPw) minLeft--
    var clauseStart = minLeft
    for (p in minLeft until candStart) {
        when (clauseDelimKind(doc, p)) {
            1 -> clauseStart = p + 1
            2 -> if (!allPureSep(doc, p + 1, candStart)) clauseStart = p + 1
            3 -> {
                val prevNl = p > minLeft && doc.classes[p - 1] == ModelConstants.CC_NEWLINE
                val nextNl = p + 1 < candStart && doc.classes[p + 1] == ModelConstants.CC_NEWLINE
                if (prevNl || nextNl || !allPureSep(doc, p + 1, candStart)) clauseStart = p + 1
            }
        }
    }
    return clauseStart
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
    val targetPw = doc.prefixWidth[candStart] - maxW
    var minLeft = candStart
    while (minLeft > prevBound && doc.prefixWidth[minLeft] > targetPw) minLeft--
    var crossStart = minLeft
    var p = minLeft
    while (p < candStart) {
        if (doc.classes[p] == ModelConstants.CC_NEWLINE) {
            var q = p + 1
            while (q < candStart && doc.classes[q] == ModelConstants.CC_SPACE) q++
            if (q < candStart && doc.classes[q] == ModelConstants.CC_NEWLINE) { crossStart = q + 1; p = q + 1; continue }
        }
        p++
    }
    return crossStart
}

private fun computeCrossRightEnd(doc: CanonDoc, candEnd: Int, nextBound: Int, maxW: Int): Int {
    val targetPw = doc.prefixWidth[candEnd] + maxW
    var p = candEnd
    while (p < nextBound && doc.prefixWidth[p] < targetPw) {
        if (doc.classes[p] == ModelConstants.CC_NEWLINE) {
            var q = p + 1
            while (q < nextBound && doc.classes[q] == ModelConstants.CC_SPACE) q++
            if (q < nextBound && doc.classes[q] == ModelConstants.CC_NEWLINE) return p
        }
        p++
    }
    return p
}

private fun isConnectorBetween(doc: CanonDoc, sIn: Int, eIn: Int, copulaSpans: List<Pair<Int, Int>>): Boolean {
    var s = sIn; var e = eIn
    while (s < e && isPureSep(doc.cps[s])) s++
    while (e > s && isPureSep(doc.cps[e - 1])) e--
    if (s >= e) return true
    for ((cs, ce) in copulaSpans) if (cs == s && ce == e) return true
    return false
}

private fun hasAssignmentCueLeft(doc: CanonDoc, leftLimit: Int, candStart: Int, copulaSpans: List<Pair<Int, Int>>): Boolean {
    var e = candStart
    while (e > leftLimit && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 10)) e--
    if (e <= leftLimit) return false
    val last = doc.cps[e - 1]
    if (last == 58 || last == 0xFF1A || last == 61 || last == 45 || last == 0x2014) return true
    for ((cs, ce) in copulaSpans) if (ce == e && cs >= leftLimit) return true
    return false
}

private fun isAlternativeBetween(doc: CanonDoc, sIn: Int, eIn: Int, altSpans: List<Pair<Int, Int>>): Boolean {
    if (sIn >= eIn || eIn - sIn > 20) return false
    var s = sIn; var e = eIn
    while (s < e && (doc.cps[s] == 32 || doc.cps[s] == 0x0A)) s++
    while (e > s && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 0x0A)) e--
    if (s >= e) return false
    if (e - s == 1 && (doc.cps[s] == 44 || doc.cps[s] == 0x3001 || doc.cps[s] == 47)) return true
    for ((aS, aE) in altSpans) if (aS == s && aE == e) return true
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

internal fun computeVetoesAndFeatures(
    doc: CanonDoc,
    candidates: List<Candidate>,
    hits: List<LexiconHit>,
    webMatches: List<WebOtpMatch>,
    sameClauseMaxW: Int = 80,
    crossClauseMaxW: Int = 160,
): Pair<IntArray, Array<IntArray>> {
    val candCount = candidates.size
    if (candCount == 0) return IntArray(0) to emptyArray()
    val n = doc.cps.size
    val copulaSpans = ArrayList<Pair<Int, Int>>()
    val altSpans = ArrayList<Pair<Int, Int>>()
    for (h in hits) {
        if (h.catId == ModelConstants.CAT_COPULA) copulaSpans.add(h.startCp to h.endCp)
        else if (h.catId == ModelConstants.CAT_ALTERNATIVE) altSpans.add(h.startCp to h.endCp)
    }
    val webCodes = webMatches.map { it.code }.toHashSet()

    val leftStarts = IntArray(candCount)
    val rightEnds = IntArray(candCount)
    val crossLefts = IntArray(candCount)
    val crossRights = IntArray(candCount)
    for (idx in 0 until candCount) {
        val c = candidates[idx]
        val pb = if (idx > 0) candidates[idx - 1].endCp else 0
        val nb = if (idx + 1 < candCount) candidates[idx + 1].startCp else n
        leftStarts[idx] = computeLeftClauseStart(doc, pb, c.startCp, sameClauseMaxW)
        rightEnds[idx] = computeRightClauseEnd(doc, c.endCp, nb, sameClauseMaxW)
        crossLefts[idx] = computeCrossLeftStart(doc, pb, c.startCp, crossClauseMaxW)
        crossRights[idx] = computeCrossRightEnd(doc, c.endCp, nb, crossClauseMaxW)
    }

    val vetoes = IntArray(candCount)
    val isRefVetoed = BooleanArray(candCount)
    for (idx in 0 until candCount) {
        val cand = candidates[idx]
        var v = 0
        if (cand.isAlphaNoise) v = v or VetoFlags.ALPHANUM_NOISE
        if (isInUrlOrEmailOrMustache(cand.startCp, cand.endCp, doc)) v = v or VetoFlags.IN_URL

        var p = cand.startCp - 1
        while (p >= leftStarts[idx] && doc.classes[p] == ModelConstants.CC_SPACE) p--
        if (p >= leftStarts[idx] && doc.classes[p] == ModelConstants.CC_CURRENCY) { v = v or VetoFlags.CURRENCY; isRefVetoed[idx] = true }

        if (hasTextDestinationPattern(doc, leftStarts[idx], cand.startCp, cand.endCp, rightEnds[idx], hits)) {
            v = v or VetoFlags.DESTINATION; isRefVetoed[idx] = true
        }

        for (h in hits) {
            if (h.catId == ModelConstants.CAT_REF_BEFORE && h.startCp >= leftStarts[idx] && h.endCp <= cand.startCp) {
                val gw = widthDist(doc, h.endCp, cand.startCp)
                if (gw <= 6 && allPureSep(doc, h.endCp, cand.startCp)) { v = v or VetoFlags.REF_DIRECT; isRefVetoed[idx] = true }
                else if (gw <= 8 && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) { v = v or VetoFlags.REF_DIRECT; isRefVetoed[idx] = true }
            } else if ((h.catId == ModelConstants.CAT_REF_AFTER || h.catId == ModelConstants.CAT_UNIT_TIME) && h.startCp >= cand.endCp && h.endCp <= rightEnds[idx]) {
                val gw = widthDist(doc, cand.endCp, h.startCp)
                if (gw <= 4 && allPureSep(doc, cand.endCp, h.startCp)) { v = v or VetoFlags.REF_DIRECT; isRefVetoed[idx] = true }
            } else if (h.catId == ModelConstants.CAT_OTHER_PURPOSE && h.startCp >= leftStarts[idx] && h.endCp <= rightEnds[idx]) {
                v = v or VetoFlags.OTHER_PURPOSE; isRefVetoed[idx] = true
            }
        }

        if (cand.endCp < rightEnds[idx] && doc.cps[cand.endCp] == 37) {
            v = v or VetoFlags.DATE_PHONE; isRefVetoed[idx] = true
        } else {
            for (k in cand.endCp until rightEnds[idx]) {
                if (doc.cps[k] == 37) { v = v or VetoFlags.OTHER_PURPOSE; isRefVetoed[idx] = true; break }
            }
        }
        if (isSenderHeaderCandidate(doc, cand, candidates)) { v = v or VetoFlags.REF_DIRECT; isRefVetoed[idx] = true }
        if ((doc.styleBits[cand.startCp] and StyleBits.IN_LINK) != 0) v = v or VetoFlags.IN_URL
        vetoes[idx] = v
    }

    var runStart = 0
    while (runStart < candCount) {
        var runEnd = runStart
        while (runEnd + 1 < candCount && isAlternativeBetween(doc, candidates[runEnd].endCp, candidates[runEnd + 1].startCp, altSpans)) runEnd++
        val runLen = runEnd - runStart + 1
        if (runLen >= 3) {
            val distinct = HashSet<String>()
            for (k in runStart..runEnd) distinct.add(candidates[k].code)
            if (distinct.size >= 3) for (k in runStart..runEnd) vetoes[k] = vetoes[k] or VetoFlags.LIST_MEMBER
        } else if (runLen == 2) {
            if (isRefVetoed[runStart] && candidates[runStart].isAlphanumeric == candidates[runEnd].isAlphanumeric) {
                val c2 = candidates[runEnd]; val r2End = rightEnds[runEnd]
                var hasOwn = hasBracketedLabelRight(doc, c2.endCp, if (runEnd + 1 < candCount) candidates[runEnd + 1].startCp else n, hits)
                if (!hasOwn) {
                    for (h in hits) {
                        if ((h.catId == ModelConstants.CAT_STRONG_LABEL || h.catId == ModelConstants.CAT_SHORT_LABEL) && h.startCp >= c2.endCp && h.endCp <= r2End) {
                            hasOwn = true; break
                        }
                    }
                }
                if (!hasOwn) { vetoes[runEnd] = vetoes[runEnd] or VetoFlags.LIST_MEMBER; isRefVetoed[runEnd] = true }
            }
        }
        runStart = runEnd + 1
    }

    if (hits.any { it.catId == ModelConstants.CAT_LIST_INTRO }) {
        if (candidates.map { it.code }.toHashSet().size >= 2) {
            for (idx in 0 until candCount) vetoes[idx] = vetoes[idx] or VetoFlags.LIST_MEMBER
        }
    }

    val valueCounts = HashMap<String, Int>()
    for (c in candidates) valueCounts[c.code] = (valueCounts[c.code] ?: 0) + 1

    fun isTldHit(h: LexiconHit): Boolean =
        h.startCp >= 2 && doc.cps[h.startCp - 1] == 46 && (doc.cps[h.startCp - 2] in 97..122 || doc.cps[h.startCp - 2] in 48..57)

    fun hasDigitBetween(a: Int, b: Int): Boolean {
        for (k in a until b) if (doc.cps[k] in 48..57) return true
        return false
    }

    val allFeatures = Array(candCount) { IntArray(ModelConstants.FEATURE_COUNT) }
    for (idx in 0 until candCount) {
        val cand = candidates[idx]; val f = allFeatures[idx]
        val ls = leftStarts[idx]; val re = rightEnds[idx]; val cls = crossLefts[idx]; val cre = crossRights[idx]

        f[FeatIdx.DIGIT_LEN] = minOf(255, cand.code.length)
        f[FeatIdx.IS_SIX_DIGITS] = if (!cand.isAlphanumeric && cand.code.length == 6) 1 else 0
        f[FeatIdx.IS_GROUPED] = if (cand.isGrouped) 1 else 0
        f[FeatIdx.CAND_COUNT] = minOf(8, candCount)
        f[FeatIdx.IS_REPEATED] = if ((valueCounts[cand.code] ?: 0) > 1) 1 else 0
        f[FeatIdx.IS_WEBOTP] = if (cand.code in webCodes) 1 else 0
        f[FeatIdx.HAS_BRAND_PREFIX] = if (cand.brandPrefix != null) 1 else 0
        f[FeatIdx.IS_FIRST_CLAUSE] = if (ls == 0) 1 else 0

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
            if (cat == ModelConstants.CAT_DISTRACTION && isTldHit(h)) continue
            if (h.startCp >= ls && h.endCp <= cand.startCp) {
                val cl = closeness(widthDist(doc, h.endCp, cand.startCp), sameClauseMaxW)
                when (cat) {
                    ModelConstants.CAT_STRONG_LABEL -> if (h.endCp > maxLeftBlockerEnd) {
                        if (cl > f[FeatIdx.SAME_STRONG_L]) f[FeatIdx.SAME_STRONG_L] = cl
                        if (!hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) hasImmConn = true
                    }
                    ModelConstants.CAT_SHORT_LABEL -> if (h.endCp > maxLeftBlockerEnd) {
                        if (cl > f[FeatIdx.SAME_SHORT_L]) f[FeatIdx.SAME_SHORT_L] = cl
                        if (!hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) hasImmConn = true
                    }
                    ModelConstants.CAT_WEAK_LABEL -> if (h.endCp > maxLeftBlockerEnd) {
                        if (cl > f[FeatIdx.SAME_WEAK_L]) f[FeatIdx.SAME_WEAK_L] = cl
                        if (!hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans)) hasImmConn = true
                    }
                    ModelConstants.CAT_AUTH_PURPOSE -> if (h.endCp > maxLeftBlockerEnd && cl > f[FeatIdx.SAME_AUTH_L]) f[FeatIdx.SAME_AUTH_L] = cl
                    ModelConstants.CAT_INPUT_ACTION -> if (cl > f[FeatIdx.SAME_ACTION_L]) f[FeatIdx.SAME_ACTION_L] = cl
                    ModelConstants.CAT_EXPIRY -> if (cl > f[FeatIdx.SAME_EXPIRY_L]) f[FeatIdx.SAME_EXPIRY_L] = cl
                    ModelConstants.CAT_SECRECY -> if (cl > f[FeatIdx.SAME_SECRECY_L]) f[FeatIdx.SAME_SECRECY_L] = cl
                    ModelConstants.CAT_REF_BEFORE -> if (cl > f[FeatIdx.SAME_REF_BEFORE_L]) f[FeatIdx.SAME_REF_BEFORE_L] = cl
                    ModelConstants.CAT_OTHER_PURPOSE -> if (cl > f[FeatIdx.SAME_OTHER_PURPOSE_LR]) f[FeatIdx.SAME_OTHER_PURPOSE_LR] = cl
                    ModelConstants.CAT_DESTINATION -> if (cl > f[FeatIdx.SAME_DESTINATION_L]) f[FeatIdx.SAME_DESTINATION_L] = cl
                    ModelConstants.CAT_PASSIVE_STATUS -> if (cl > f[FeatIdx.SAME_PASSIVE_LR]) f[FeatIdx.SAME_PASSIVE_LR] = cl
                    ModelConstants.CAT_DISTRACTION -> if (cl > f[FeatIdx.SAME_DISTRACTION_LR]) f[FeatIdx.SAME_DISTRACTION_LR] = cl
                    ModelConstants.CAT_CHANGE_CONTACT -> if (cl > f[FeatIdx.SAME_CHANGE_CONTACT_L]) f[FeatIdx.SAME_CHANGE_CONTACT_L] = cl
                    ModelConstants.CAT_COPULA -> if (cl > f[FeatIdx.SAME_COPULA_L]) f[FeatIdx.SAME_COPULA_L] = cl
                }
            } else if (h.startCp >= cand.endCp && h.endCp <= re) {
                val wd = widthDist(doc, cand.endCp, h.startCp)
                val cl = closeness(wd, sameClauseMaxW)
                when (cat) {
                    ModelConstants.CAT_STRONG_LABEL -> if (h.endCp <= minRightBlockerStart && cl > f[FeatIdx.SAME_STRONG_R]) f[FeatIdx.SAME_STRONG_R] = cl
                    ModelConstants.CAT_SHORT_LABEL -> if (h.endCp <= minRightBlockerStart && cl > f[FeatIdx.SAME_SHORT_R]) f[FeatIdx.SAME_SHORT_R] = cl
                    ModelConstants.CAT_WEAK_LABEL -> if (h.endCp <= minRightBlockerStart && cl > f[FeatIdx.SAME_WEAK_R]) f[FeatIdx.SAME_WEAK_R] = cl
                    ModelConstants.CAT_AUTH_PURPOSE -> if (h.endCp <= minRightBlockerStart && cl > f[FeatIdx.SAME_AUTH_R]) f[FeatIdx.SAME_AUTH_R] = cl
                    ModelConstants.CAT_INPUT_ACTION -> if (cl > f[FeatIdx.SAME_ACTION_R]) f[FeatIdx.SAME_ACTION_R] = cl
                    ModelConstants.CAT_EXPIRY -> if (cl > f[FeatIdx.SAME_EXPIRY_R]) f[FeatIdx.SAME_EXPIRY_R] = cl
                    ModelConstants.CAT_SECRECY -> if (cl > f[FeatIdx.SAME_SECRECY_R]) f[FeatIdx.SAME_SECRECY_R] = cl
                    ModelConstants.CAT_REF_AFTER -> if (wd <= 4 && !hasDigitBetween(cand.endCp, h.startCp) && cl > f[FeatIdx.SAME_REF_AFTER_R]) f[FeatIdx.SAME_REF_AFTER_R] = cl
                    ModelConstants.CAT_OTHER_PURPOSE -> if (cl > f[FeatIdx.SAME_OTHER_PURPOSE_LR]) f[FeatIdx.SAME_OTHER_PURPOSE_LR] = cl
                    ModelConstants.CAT_PASSIVE_STATUS -> if (cl > f[FeatIdx.SAME_PASSIVE_LR]) f[FeatIdx.SAME_PASSIVE_LR] = cl
                    ModelConstants.CAT_DISTRACTION -> if (!hasDigitBetween(cand.endCp, h.startCp) && cl > f[FeatIdx.SAME_DISTRACTION_LR]) f[FeatIdx.SAME_DISTRACTION_LR] = cl
                    ModelConstants.CAT_APPROVAL -> if (cl > f[FeatIdx.SAME_APPROVAL_R]) f[FeatIdx.SAME_APPROVAL_R] = cl
                }
            } else if (h.startCp >= cls && h.endCp <= ls) {
                val cl = closeness(widthDist(doc, h.endCp, cand.startCp), crossClauseMaxW)
                when (cat) {
                    ModelConstants.CAT_STRONG_LABEL -> if (cl > f[FeatIdx.CROSS_STRONG]) f[FeatIdx.CROSS_STRONG] = cl
                    ModelConstants.CAT_AUTH_PURPOSE -> if (!hasCrossLeftPassive && cl > f[FeatIdx.CROSS_AUTH]) f[FeatIdx.CROSS_AUTH] = cl
                    ModelConstants.CAT_EXPIRY -> if (cl > f[FeatIdx.CROSS_EXPIRY]) f[FeatIdx.CROSS_EXPIRY] = cl
                    ModelConstants.CAT_SECRECY -> if (cl > f[FeatIdx.CROSS_SECRECY]) f[FeatIdx.CROSS_SECRECY] = cl
                    ModelConstants.CAT_PASSIVE_STATUS -> if (cl > f[FeatIdx.CROSS_PASSIVE]) f[FeatIdx.CROSS_PASSIVE] = cl
                    ModelConstants.CAT_OTHER_PURPOSE -> if (cl > f[FeatIdx.CROSS_OTHER_PURPOSE]) f[FeatIdx.CROSS_OTHER_PURPOSE] = cl
                }
            } else if (h.startCp >= re && h.endCp <= cre) {
                val cl = closeness(widthDist(doc, cand.endCp, h.startCp), crossClauseMaxW)
                when (cat) {
                    ModelConstants.CAT_STRONG_LABEL -> if (cl > f[FeatIdx.CROSS_STRONG]) f[FeatIdx.CROSS_STRONG] = cl
                    ModelConstants.CAT_AUTH_PURPOSE -> if (cl > f[FeatIdx.CROSS_AUTH]) f[FeatIdx.CROSS_AUTH] = cl
                    ModelConstants.CAT_EXPIRY -> if (cl > f[FeatIdx.CROSS_EXPIRY]) f[FeatIdx.CROSS_EXPIRY] = cl
                    ModelConstants.CAT_SECRECY -> if (cl > f[FeatIdx.CROSS_SECRECY]) f[FeatIdx.CROSS_SECRECY] = cl
                    ModelConstants.CAT_PASSIVE_STATUS -> if (cl > f[FeatIdx.CROSS_PASSIVE]) f[FeatIdx.CROSS_PASSIVE] = cl
                    ModelConstants.CAT_OTHER_PURPOSE -> if (cl > f[FeatIdx.CROSS_OTHER_PURPOSE]) f[FeatIdx.CROSS_OTHER_PURPOSE] = cl
                }
            }
        }

        f[FeatIdx.SAME_STRONG_LR] = maxOf(f[FeatIdx.SAME_STRONG_L], f[FeatIdx.SAME_STRONG_R])
        val nb = if (idx + 1 < candCount) candidates[idx + 1].startCp else n
        f[FeatIdx.HAS_BRACKET_LABEL_R] = if (hasBracketedLabelRight(doc, cand.endCp, nb, hits)) 1 else 0
        f[FeatIdx.HAS_IMM_CONNECTOR_L] = if (hasImmConn) 1 else 0

        if (idx > 0 && vetoes[idx] == 0 && isRefVetoed[idx - 1] && hasAssignmentCueLeft(doc, candidates[idx - 1].endCp, cand.startCp, copulaSpans)) {
            var noHard = true
            for (k in candidates[idx - 1].endCp until cand.startCp) if (clauseDelimKind(doc, k) == 1) { noHard = false; break }
            if (noHard) {
                val pp = if (idx >= 2) candidates[idx - 2].endCp else 0
                val extLs = computeLeftClauseStart(doc, pp, candidates[idx - 1].startCp, sameClauseMaxW)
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

        val stBits = doc.styleBits[cand.startCp]
        var prom = 0
        if ((stBits and StyleBits.BOLD) != 0) prom += 40
        if ((stBits and StyleBits.LARGE_FONT) != 0) prom += 60
        if ((stBits and StyleBits.CENTERED) != 0) prom += 40
        if ((stBits and StyleBits.ISOLATED_BLOCK) != 0) prom += 50
        if ((stBits and StyleBits.CODE_TAG) != 0) prom += 40
        f[FeatIdx.HTML_PROMINENCE] = minOf(255, prom)
        f[FeatIdx.HTML_IN_LINK] = if ((stBits and StyleBits.IN_LINK) != 0) 1 else 0
        f[FeatIdx.IS_SENDER_HEADER] = if (isSenderHeaderCandidate(doc, cand, candidates)) 1 else 0
    }
    return vetoes to allFeatures
}
