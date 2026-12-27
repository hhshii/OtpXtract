// Two-pass hard vetoes and 48-dim UInt8 feature extraction over CanonView (zero-Foundation, zero-alloc hot path).

enum VetoFlags {
    static let inUrl: UInt32 = 1, destination: UInt32 = 2, currency: UInt32 = 4, refDirect: UInt32 = 8
    static let otherPurpose: UInt32 = 16, datePhone: UInt32 = 32, listMember: UInt32 = 64
    static let alphanumNoise: UInt32 = 128, webOtpConflict: UInt32 = 256
    static let names: [(UInt32, String)] = [
        (inUrl, "in_url"), (destination, "destination"), (currency, "currency"), (refDirect, "ref_direct"),
        (otherPurpose, "other_purpose"), (datePhone, "date_phone"), (listMember, "list_member"),
        (alphanumNoise, "alphanum_noise"), (webOtpConflict, "webotp_conflict"),
    ]
}

enum FeatIdx {
    static let digitLen = 0, isSixDigits = 1, isGrouped = 2, candCount = 3
    static let isRepeated = 4, isWebOtp = 5, hasBrandPrefix = 6, isFirstClause = 7
    static let sameStrongL = 8, sameStrongR = 9, sameStrongLR = 10
    static let sameShortL = 11, sameShortR = 12, sameWeakL = 13, sameWeakR = 14
    static let sameAuthL = 15, sameAuthR = 16, sameChangeContactL = 29
    static let crossStrong = 32, crossAuth = 33, hasBracketLabelR = 38, hasImmConnectorL = 39
    static let crossRefLabelL = 40, isAlternative = 41, isVetoed = 42, isAlphanumeric = 43
    static let alphaRandomness = 44, htmlProminence = 45, htmlInLink = 46, isSenderHeader = 47
}

private let proxL: [Int8] = [8, 11, 13, 15, 17, 19, 21, 23, -1, 25, 26, 27, 28, -1, 31, -1, -1, 29, -1]
private let proxR: [Int8] = [9, 12, 14, 16, 18, 20, 22, -1, 24, 25, -1, 27, 28, -1, -1, -1, -1, -1, 30]
private let proxC: [Int8] = [32, -1, -1, 33, -1, 34, 35, -1, -1, 37, -1, 36, -1, -1, -1, -1, -1, -1, -1]

private let vetoCatMask: UInt32 = (1 << 7) | (1 << 8) | (1 << 13) | (1 << 9)
private let blockerCatMask: UInt32 = (1 << 7) | (1 << 10) | (1 << 9) | (1 << 12) | (1 << 6) | (1 << 8) | (1 << 13) | (1 << 11)
private let leftBlockMask: UInt32 = (1 << 7) | (1 << 10) | (1 << 9) | (1 << 12)
private let rightBlockMask: UInt32 = (1 << 6) | (1 << 12) | (1 << 8) | (1 << 9) | (1 << 10) | (1 << 13)
private let bracketBadMask: UInt32 = (1 << 6) | (1 << 12) | (1 << 9) | (1 << 8) | (1 << 10) | (1 << 11)

@inline(__always) private func isPureSep(_ cp: UInt32) -> Bool {
    switch cp {
    case 32, 9, 10, 40, 91, 34, 39, 35, 61, 45, 58, 0x2014, 0x3010, 0x300C, 0x300E, 0xFF1A: return true
    default: return false
    }
}
@inline(__always) private func widthDist(_ doc: CanonView, _ a: Int, _ b: Int) -> Int {
    b <= a ? 0 : (doc.unitWidth ? b - a : Int(doc.prefixWidth[b] &- doc.prefixWidth[a]))
}
@inline(__always) private func closeness(_ wDist: Int, _ maxW: Int) -> UInt8 {
    wDist < 0 || wDist > maxW ? 0 : UInt8(255 - min(254, wDist))
}
@inline(__always) private func isTldHit(_ cps: UnsafeBufferPointer<UInt32>, _ hs: Int) -> Bool {
    hs >= 2 && cps[hs - 1] == 46 && ((cps[hs - 2] >= 97 && cps[hs - 2] <= 122) || (cps[hs - 2] >= 48 && cps[hs - 2] <= 57))
}
@inline(__always) private func hasDigitBetween(_ cps: UnsafeBufferPointer<UInt32>, _ a: Int, _ b: Int) -> Bool {
    if a >= b { return false }
    for k in a..<b where cps[k] >= 48 && cps[k] <= 57 { return true }
    return false
}

@inline(__always) private func clauseDelimKind(_ doc: CanonView, _ pos: Int) -> Int {
    let cc = doc.classes[pos]
    if cc == ModelConstants.ccClauseHard { return 1 }
    if cc == ModelConstants.ccColon { return 2 }
    if cc == ModelConstants.ccNewline { return 3 }
    if doc.cps[pos] == 46 {
        if pos + 1 >= doc.count { return 1 }
        switch doc.cps[pos + 1] {
        case 32, 10, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F: return 1
        default: break
        }
    }
    return 0
}

private func computeLeftClauseStart(_ doc: CanonView, _ prevBound: Int, _ candStart: Int, _ maxW: Int) -> Int {
    let unit = doc.unitWidth, target = unit ? candStart - maxW : Int(doc.prefixWidth[candStart]) - maxW
    var pos = candStart, pure = true
    while pos > prevBound && (unit ? pos : Int(doc.prefixWidth[pos])) > target {
        pos -= 1
        let kind = clauseDelimKind(doc, pos)
        if kind == 1 || (kind != 0 && !pure) { return pos + 1 }
        if kind == 3 && pos > prevBound && (unit ? pos : Int(doc.prefixWidth[pos])) > target && doc.classes[pos - 1] == ModelConstants.ccNewline { return pos + 1 }
        if pure && !isPureSep(doc.cps[pos]) { pure = false }
    }
    return pos
}

private func computeRightClauseEnd(_ doc: CanonView, _ candEnd: Int, _ nextBound: Int, _ maxW: Int) -> Int {
    let unit = doc.unitWidth, target = unit ? candEnd + maxW : Int(doc.prefixWidth[candEnd]) + maxW
    var p = candEnd
    while p < nextBound && (unit ? p : Int(doc.prefixWidth[p])) < target {
        if clauseDelimKind(doc, p) != 0 { return p }
        p += 1
    }
    return p
}

func computeCrossLeftStart(_ doc: CanonView, _ prevBound: Int, _ candStart: Int, _ maxW: Int) -> Int {
    var left = doc.unitWidth ? max(prevBound, candStart - maxW) : candStart
    if !doc.unitWidth {
        let target = Int(doc.prefixWidth[candStart]) - maxW
        while left > prevBound && Int(doc.prefixWidth[left]) > target { left -= 1 }
    }
    var p = left
    while p + 1 < candStart {
        if doc.classes[p] == ModelConstants.ccNewline && doc.classes[p + 1] == ModelConstants.ccNewline { left = p + 2; p += 1 }
        p += 1
    }
    return left
}

func computeCrossRightEnd(_ doc: CanonView, _ candEnd: Int, _ nextBound: Int, _ maxW: Int) -> Int {
    let unit = doc.unitWidth, target = unit ? candEnd + maxW : Int(doc.prefixWidth[candEnd]) + maxW
    var p = candEnd
    while p < nextBound && (unit ? p : Int(doc.prefixWidth[p])) < target {
        if doc.classes[p] == ModelConstants.ccNewline && p + 1 < nextBound && doc.classes[p + 1] == ModelConstants.ccNewline { break }
        p += 1
    }
    return p
}

private func isConnectorBetween(_ doc: CanonView, _ sIn: Int, _ eIn: Int, _ hits: UnsafeBufferPointer<LexiconHit>, _ hasCopula: Bool) -> Bool {
    var s = sIn, e = eIn
    while s < e && isPureSep(doc.cps[s]) { s += 1 }
    while e > s && isPureSep(doc.cps[e - 1]) { e -= 1 }
    if s >= e { return true }
    if !hasCopula { return false }
    let s32 = Int32(s), e32 = Int32(e)
    for h in hits where h.catId == UInt8(ModelConstants.catCopula) && h.startCp == s32 && h.endCp == e32 { return true }
    return false
}

private func hasAssignmentCueLeft(_ doc: CanonView, _ leftLimit: Int, _ candStart: Int, _ hits: UnsafeBufferPointer<LexiconHit>, _ hasCopula: Bool) -> Bool {
    var e = candStart
    while e > leftLimit && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 10) { e -= 1 }
    if e <= leftLimit { return false }
    let last = doc.cps[e - 1]
    if last == 58 || last == 0xFF1A || last == 61 || last == 45 || last == 0x2014 { return true }
    if !hasCopula { return false }
    let e32 = Int32(e), l32 = Int32(leftLimit)
    for h in hits where h.catId == UInt8(ModelConstants.catCopula) && h.endCp == e32 && h.startCp >= l32 { return true }
    return false
}

private func isAlternativeBetween(_ doc: CanonView, _ sIn: Int, _ eIn: Int, _ hits: UnsafeBufferPointer<LexiconHit>, _ hasAlt: Bool) -> Bool {
    if sIn >= eIn || eIn - sIn > 20 { return false }
    var s = sIn, e = eIn
    while s < e && (doc.cps[s] == 32 || doc.cps[s] == 10) { s += 1 }
    while e > s && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 10) { e -= 1 }
    if s >= e { return false }
    if e - s == 1 && (doc.cps[s] == 44 || doc.cps[s] == 0x3001 || doc.cps[s] == 47) { return true }
    if !hasAlt { return false }
    let s32 = Int32(s), e32 = Int32(e)
    for h in hits where h.catId == UInt8(ModelConstants.catAlternative) && h.startCp == s32 && h.endCp == e32 { return true }
    return false
}

private func hasBracketedLabelRight(_ doc: CanonView, _ candEnd: Int, _ nextBound: Int, _ hits: UnsafeBufferPointer<LexiconHit>, _ hitMask: UInt32) -> Bool {
    if (hitMask & (1 << ModelConstants.catStrongLabel)) == 0 { return false }
    let cps = doc.cps
    var p = candEnd
    while p < nextBound && cps[p] == 32 { p += 1 }
    if p >= nextBound { return false }
    let closeCp: UInt32
    switch cps[p] {
    case 40: closeCp = 41; case 91: closeCp = 93; case 0x3010: closeCp = 0x3011; default: return false
    }
    let innerStart = p + 1, limit = min(nextBound, innerStart + 40)
    var innerEnd = -1
    for q in innerStart..<limit {
        if cps[q] == closeCp { innerEnd = q; break }
        if clauseDelimKind(doc, q) != 0 { return false }
    }
    if innerEnd <= innerStart { return false }
    var hasStrong = false
    for h in hits {
        let hs = Int(h.startCp), he = Int(h.endCp)
        if hs < innerStart || he > innerEnd { continue }
        if (bracketBadMask & (1 << UInt32(h.catId))) != 0 { return false }
        if h.catId == UInt8(ModelConstants.catStrongLabel) && innerEnd - he <= 3 { hasStrong = true }
    }
    return hasStrong
}

private func hasTextDestinationPattern(_ doc: CanonView, _ clauseStart: Int, _ candStart: Int, _ candEnd: Int, _ rightClauseEnd: Int, _ hits: UnsafeBufferPointer<LexiconHit>) -> Bool {
    let cps = doc.cps
    for h in hits where h.catId == UInt8(ModelConstants.catDestination) {
        let hs = Int(h.startCp), he = Int(h.endCp)
        guard hs >= clauseStart && he <= candStart else { continue }
        let gapW = widthDist(doc, he, candStart)
        if gapW <= 2 { return true }
        let tailS = max(he, candStart - 10)
        if gapW <= 36 {
            let hit = withUnsafeTemporaryAllocation(of: UInt8.self, capacity: 10) { seg -> Bool in
                var cnt = 0
                for k in tailS..<candStart where cps[k] < 128 { seg[cnt] = UInt8(cps[k]); cnt += 1 }
                var a = 0, b = cnt
                while a < b && (seg[a] == 32 || seg[a] == 9 || seg[a] == 10 || seg[a] == 13) { a += 1 }
                while b > a && (seg[b - 1] == 32 || seg[b - 1] == 9 || seg[b - 1] == 10 || seg[b - 1] == 13) { b -= 1 }
                let sl = b - a
                return sl > 0 && (seg[b - 1] == 58 || (sl == 2 && seg[a] == 116 && seg[a + 1] == 111) || (sl >= 3 && seg[b - 3] == 32 && seg[b - 2] == 116 && seg[b - 1] == 111))
            }
            if hit { return true }
        }
        if gapW <= 4 && candEnd < rightClauseEnd {
            let hit = withUnsafeTemporaryAllocation(of: UInt8.self, capacity: 8) { rseg -> Bool in
                var cnt = 0
                for k in candEnd..<min(rightClauseEnd, candEnd + 8) where cps[k] < 128 { rseg[cnt] = UInt8(cps[k]); cnt += 1 }
                var a = 0
                while a < cnt && (rseg[a] == 32 || rseg[a] == 9 || rseg[a] == 10 || rseg[a] == 13) { a += 1 }
                let rl = cnt - a
                return rl >= 2 && rseg[a] == 116 && rseg[a + 1] == 111 && (rl == 2 || rseg[a + 2] == 32)
            }
            if hit { return true }
        }
    }
    return false
}

@inline(__always) private func isSenderHeaderCandidate(_ doc: CanonView, _ cand: Candidate, _ candCount: Int) -> Bool {
    if candCount < 2 || cand.isAlphanumeric || cand.startCp > 2 || cand.code.utf8.count < 4 || cand.code.utf8.count > 6 { return false }
    var p = cand.endCp
    while p < doc.count && doc.classes[p] == ModelConstants.ccSpace { p += 1 }
    return p + 1 < doc.count && doc.classes[p] == ModelConstants.ccNewline && doc.classes[p + 1] == ModelConstants.ccNewline
}

// Compute vetoes and flat features (candCount * 48 bytes) directly into caller-provided stack buffers!
func computeVetoesAndFeatures(
    _ doc: CanonView,
    candidates: [Candidate],
    hits: UnsafeBufferPointer<LexiconHit>,
    hitMask: UInt32,
    webMatches: [WebOtpMatch],
    sameClauseMaxW: Int,
    crossClauseMaxW: Int,
    skipVetoedFeatures: Bool,
    vetoes: UnsafeMutableBufferPointer<UInt32>,
    featuresFlat: UnsafeMutableBufferPointer<UInt8>
) -> Bool {
    let candCount = candidates.count
    if candCount == 0 { return false }
    let n = doc.count, cps = doc.cps, classes = doc.classes
    let hasCopula = (hitMask & (1 << ModelConstants.catCopula)) != 0
    let hasAlt = candCount > 1 && (hitMask & (1 << ModelConstants.catAlternative)) != 0
    let hasDest = (hitMask & (1 << ModelConstants.catDestination)) != 0
    let hasVetoHits = (hitMask & vetoCatMask) != 0

    return withUnsafeTemporaryAllocation(of: Int.self, capacity: candCount * 2) { bounds in
        withUnsafeTemporaryAllocation(of: UInt8.self, capacity: candCount) { isRefVetoed in
            let leftStarts = bounds.baseAddress!
            let rightEnds = bounds.baseAddress! + candCount

            for idx in 0..<candCount {
                let c = candidates[idx]
                let ls = computeLeftClauseStart(doc, idx > 0 ? candidates[idx - 1].endCp : 0, c.startCp, sameClauseMaxW)
                let re = computeRightClauseEnd(doc, c.endCp, idx + 1 < candCount ? candidates[idx + 1].startCp : n, sameClauseMaxW)
                leftStarts[idx] = ls; rightEnds[idx] = re
                var v: UInt32 = 0
                var p = c.startCp - 1
                while p >= ls && classes[p] == ModelConstants.ccSpace { p -= 1 }
                if p >= ls && classes[p] == ModelConstants.ccCurrency { v |= VetoFlags.currency }
                if hasDest && hasTextDestinationPattern(doc, ls, c.startCp, c.endCp, re, hits) { v |= VetoFlags.destination }
                if hasVetoHits {
                    for h in hits {
                        let cid = Int(h.catId), hs = Int(h.startCp), he = Int(h.endCp)
                        if cid == ModelConstants.catRefBefore && hs >= ls && he <= c.startCp {
                            if widthDist(doc, he, c.startCp) <= 8 && isConnectorBetween(doc, he, c.startCp, hits, hasCopula) { v |= VetoFlags.refDirect }
                        } else if (cid == ModelConstants.catRefAfter || cid == ModelConstants.catUnitTime) && hs >= c.endCp && he <= re {
                            if widthDist(doc, c.endCp, hs) <= 4 {
                                var pure = true
                                for k in c.endCp..<hs where !isPureSep(cps[k]) { pure = false; break }
                                if pure { v |= VetoFlags.refDirect }
                            }
                        } else if cid == ModelConstants.catOtherPurpose && hs >= ls && he <= re { v |= VetoFlags.otherPurpose }
                    }
                }
                for k in c.endCp..<re where cps[k] == 37 {
                    v |= (k == c.endCp ? VetoFlags.datePhone : VetoFlags.otherPurpose); break
                }
                if isSenderHeaderCandidate(doc, c, candCount) { v |= VetoFlags.refDirect }
                isRefVetoed[idx] = v != 0 ? 1 : 0
                if c.isAlphaNoise { v |= VetoFlags.alphanumNoise }
                if doc.inLink(c.startCp, c.endCp) || isInUrlOrEmailOrMustache(c.startCp, c.endCp, doc) { v |= VetoFlags.inUrl }
                vetoes[idx] = v
            }

            if candCount > 1 {
                var runStart = 0
                while runStart < candCount {
                    var runEnd = runStart
                    while runEnd + 1 < candCount && isAlternativeBetween(doc, candidates[runEnd].endCp, candidates[runEnd + 1].startCp, hits, hasAlt) { runEnd += 1 }
                    let runLen = runEnd - runStart + 1
                    if runLen >= 3 {
                        var distinct = Set<String>()
                        for k in runStart...runEnd { distinct.insert(candidates[k].code) }
                        if distinct.count >= 3 { for k in runStart...runEnd { vetoes[k] |= VetoFlags.listMember } }
                    } else if runLen == 2 && isRefVetoed[runStart] != 0 && candidates[runStart].isAlphanumeric == candidates[runEnd].isAlphanumeric {
                        let c2 = candidates[runEnd], r2End = rightEnds[runEnd]
                        var hasOwn = hasBracketedLabelRight(doc, c2.endCp, runEnd + 1 < candCount ? candidates[runEnd + 1].startCp : n, hits, hitMask)
                        if !hasOwn {
                            for h in hits where (h.catId == UInt8(ModelConstants.catStrongLabel) || h.catId == UInt8(ModelConstants.catShortLabel)) && Int(h.startCp) >= c2.endCp && Int(h.endCp) <= r2End {
                                hasOwn = true; break
                            }
                        }
                        if !hasOwn { vetoes[runEnd] |= VetoFlags.listMember; isRefVetoed[runEnd] = 1 }
                    }
                    runStart = runEnd + 1
                }
                if (hitMask & (1 << ModelConstants.catListIntro)) != 0 {
                    let firstCode = candidates[0].code
                    if candidates.contains(where: { $0.code != firstCode }) {
                        for i in 0..<candCount { vetoes[i] |= VetoFlags.listMember }
                    }
                }
            }

            if skipVetoedFeatures {
                var anyOk = false
                for i in 0..<candCount where vetoes[i] == 0 { anyOk = true; break }
                if !anyOk { return false }
            }

            var oneParagraph = true
            for k in 0..<n where classes[k] == ModelConstants.ccNewline { oneParagraph = false; break }
            let hasBlockers = (hitMask & blockerCatMask) != 0

            for idx in 0..<candCount {
                let cand = candidates[idx]
                let f = featuresFlat.baseAddress! + idx * ModelConstants.featureCount
                for k in 0..<ModelConstants.featureCount { f[k] = 0 }
                if skipVetoedFeatures && vetoes[idx] != 0 && candCount == 1 { continue }
                let ls = leftStarts[idx], re = rightEnds[idx]
                let pb = idx > 0 ? candidates[idx - 1].endCp : 0
                let nb = idx + 1 < candCount ? candidates[idx + 1].startCp : n
                let within = oneParagraph && widthDist(doc, pb, nb) < crossClauseMaxW
                let cls = within ? pb : computeCrossLeftStart(doc, pb, cand.startCp, crossClauseMaxW)
                let cre = within ? nb : computeCrossRightEnd(doc, cand.endCp, nb, crossClauseMaxW)

                f[FeatIdx.digitLen] = UInt8(min(255, cand.code.utf8.count))
                f[FeatIdx.isSixDigits] = (!cand.isAlphanumeric && cand.code.utf8.count == 6) ? 1 : 0
                f[FeatIdx.isGrouped] = cand.isGrouped ? 1 : 0
                f[FeatIdx.candCount] = UInt8(min(8, candCount))
                if candCount > 1 {
                    var rep: UInt8 = 0
                    for j in 0..<candCount where j != idx && candidates[j].code == cand.code { rep = 1; break }
                    f[FeatIdx.isRepeated] = rep
                }
                if !webMatches.isEmpty && webMatches.contains(where: { $0.code == cand.code }) { f[FeatIdx.isWebOtp] = 1 }
                f[FeatIdx.hasBrandPrefix] = cand.brandPrefix != nil ? 1 : 0
                f[FeatIdx.isFirstClause] = ls == 0 ? 1 : 0

                var maxLeftBlockerEnd = -1, minRightBlockerStart = n + 1, hasCrossLeftPassive = false
                if hasBlockers {
                    for h in hits {
                        let cid = Int(h.catId), hs = Int(h.startCp), he = Int(h.endCp)
                        if cid == ModelConstants.catDistraction && isTldHit(cps, hs) { continue }
                        let bit: UInt32 = 1 << UInt32(cid)
                        if hs >= ls && he <= cand.startCp {
                            if (leftBlockMask & bit) != 0 && he > maxLeftBlockerEnd { maxLeftBlockerEnd = he }
                        } else if hs >= cand.endCp && he <= re {
                            if (rightBlockMask & bit) != 0 {
                                if (cid == ModelConstants.catRefAfter || cid == ModelConstants.catDistraction || cid == ModelConstants.catUnitTime) && hasDigitBetween(cps, cand.endCp, hs) { continue }
                                if hs < minRightBlockerStart { minRightBlockerStart = hs }
                            }
                        } else if hs >= cls && he <= ls && cid == ModelConstants.catPassiveStatus { hasCrossLeftPassive = true }
                    }
                }

                var hasImmConn = false
                for h in hits {
                    let cid = Int(h.catId), hs = Int(h.startCp), he = Int(h.endCp)
                    if cid == ModelConstants.catDistraction && isTldHit(cps, hs) { continue }
                    var slot: Int8 = -1, dist = 0, win = sameClauseMaxW
                    if hs >= ls && he <= cand.startCp {
                        if cid <= ModelConstants.catAuthPurpose && he <= maxLeftBlockerEnd { continue }
                        if cid <= ModelConstants.catWeakLabel && !hasImmConn { hasImmConn = isConnectorBetween(doc, he, cand.startCp, hits, hasCopula) }
                        slot = proxL[cid]; dist = widthDist(doc, he, cand.startCp)
                    } else if hs >= cand.endCp && he <= re {
                        if cid <= ModelConstants.catAuthPurpose && he > minRightBlockerStart { continue }
                        slot = proxR[cid]; if slot < 0 { continue }
                        dist = widthDist(doc, cand.endCp, hs)
                        if cid == ModelConstants.catRefAfter && dist > 4 { continue }
                        if (cid == ModelConstants.catRefAfter || cid == ModelConstants.catDistraction) && hasDigitBetween(cps, cand.endCp, hs) { continue }
                    } else if hs >= cls && he <= ls {
                        if cid == ModelConstants.catAuthPurpose && hasCrossLeftPassive { continue }
                        slot = proxC[cid]; dist = widthDist(doc, he, cand.startCp); win = crossClauseMaxW
                    } else if hs >= re && he <= cre {
                        slot = proxC[cid]; dist = widthDist(doc, cand.endCp, hs); win = crossClauseMaxW
                    }
                    if slot >= 0 {
                        let cl = closeness(dist, win)
                        let si = Int(slot)
                        if cl > f[si] { f[si] = cl }
                    }
                }

                f[FeatIdx.sameStrongLR] = max(f[FeatIdx.sameStrongL], f[FeatIdx.sameStrongR])
                f[FeatIdx.hasBracketLabelR] = hasBracketedLabelRight(doc, cand.endCp, nb, hits, hitMask) ? 1 : 0
                f[FeatIdx.hasImmConnectorL] = hasImmConn ? 1 : 0

                if idx > 0 && vetoes[idx] == 0 && isRefVetoed[idx - 1] != 0 && hasAssignmentCueLeft(doc, candidates[idx - 1].endCp, cand.startCp, hits, hasCopula) {
                    var noHard = true
                    for k in candidates[idx - 1].endCp..<cand.startCp where clauseDelimKind(doc, k) == 1 { noHard = false; break }
                    if noHard {
                        let extLs = leftStarts[idx - 1], prevS = candidates[idx - 1].startCp
                        var bestCr: UInt8 = 0
                        for h in hits where h.catId == UInt8(ModelConstants.catStrongLabel) && Int(h.startCp) >= extLs && Int(h.endCp) <= prevS {
                            let cl = closeness(widthDist(doc, Int(h.endCp), cand.startCp), sameClauseMaxW)
                            if cl > bestCr { bestCr = cl }
                        }
                        f[FeatIdx.crossRefLabelL] = bestCr
                        if bestCr > f[FeatIdx.sameStrongLR] { f[FeatIdx.sameStrongLR] = bestCr }
                    }
                }

                var isAlt = false
                if idx > 0 && isRefVetoed[idx - 1] == 0 && candidates[idx - 1].code != cand.code {
                    isAlt = isAlternativeBetween(doc, candidates[idx - 1].endCp, cand.startCp, hits, hasAlt)
                }
                if !isAlt && idx + 1 < candCount && isRefVetoed[idx + 1] == 0 && candidates[idx + 1].code != cand.code {
                    isAlt = isAlternativeBetween(doc, cand.endCp, candidates[idx + 1].startCp, hits, hasAlt)
                }
                f[FeatIdx.isAlternative] = isAlt ? 1 : 0
                f[FeatIdx.isVetoed] = vetoes[idx] != 0 ? 1 : 0
                f[FeatIdx.isAlphanumeric] = cand.isAlphanumeric ? 1 : 0
                f[FeatIdx.alphaRandomness] = cand.alphaRandomness

                if !doc.sourceStyles.isEmpty {
                    let st = doc.style(at: cand.startCp)
                    let prom = ((st & StyleBits.bold) != 0 ? 40 : 0) + ((st & StyleBits.largeFont) != 0 ? 60 : 0) +
                        ((st & StyleBits.centered) != 0 ? 40 : 0) + ((st & StyleBits.isolatedBlock) != 0 ? 50 : 0) + ((st & StyleBits.codeTag) != 0 ? 40 : 0)
                    f[FeatIdx.htmlProminence] = UInt8(min(255, prom))
                    f[FeatIdx.htmlInLink] = doc.inLink(cand.startCp, cand.endCp) ? 1 : 0
                }
                f[FeatIdx.isSenderHeader] = isSenderHeaderCandidate(doc, cand, candCount) ? 1 : 0
            }
            return true
        }
    }
}
