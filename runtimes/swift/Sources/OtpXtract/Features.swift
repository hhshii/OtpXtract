// Two-pass hard vetoes and 48-dim UInt8 feature extraction (Zero-Foundation, bit-exact mirror).

enum VetoFlags {
    static let inUrl: UInt32 = 1 << 0
    static let destination: UInt32 = 1 << 1
    static let currency: UInt32 = 1 << 2
    static let refDirect: UInt32 = 1 << 3
    static let otherPurpose: UInt32 = 1 << 4
    static let datePhone: UInt32 = 1 << 5
    static let listMember: UInt32 = 1 << 6
    static let alphanumNoise: UInt32 = 1 << 7
    static let webOtpConflict: UInt32 = 1 << 8

    static let names: [(UInt32, String)] = [
        (inUrl, "in_url"), (destination, "destination"), (currency, "currency"),
        (refDirect, "ref_direct"), (otherPurpose, "other_purpose"), (datePhone, "date_phone"),
        (listMember, "list_member"), (alphanumNoise, "alphanum_noise"), (webOtpConflict, "webotp_conflict"),
    ]
}

enum FeatIdx {
    static let digitLen = 0; static let isSixDigits = 1; static let isGrouped = 2; static let candCount = 3
    static let isRepeated = 4; static let isWebOtp = 5; static let hasBrandPrefix = 6; static let isFirstClause = 7
    static let sameStrongL = 8; static let sameStrongR = 9; static let sameStrongLR = 10
    static let sameShortL = 11; static let sameShortR = 12; static let sameWeakL = 13; static let sameWeakR = 14
    static let sameAuthL = 15; static let sameAuthR = 16; static let sameActionL = 17; static let sameActionR = 18
    static let sameExpiryL = 19; static let sameExpiryR = 20; static let sameSecrecyL = 21; static let sameSecrecyR = 22
    static let sameRefBeforeL = 23; static let sameRefAfterR = 24; static let sameOtherPurposeLR = 25
    static let sameDestinationL = 26; static let samePassiveLR = 27; static let sameDistractionLR = 28
    static let sameChangeContactL = 29; static let sameApprovalR = 30; static let sameCopulaL = 31
    static let crossStrong = 32; static let crossAuth = 33; static let crossExpiry = 34
    static let crossSecrecy = 35; static let crossPassive = 36; static let crossOtherPurpose = 37
    static let hasBracketLabelR = 38; static let hasImmConnectorL = 39; static let crossRefLabelL = 40
    static let isAlternative = 41; static let isVetoed = 42
    static let isAlphanumeric = 43; static let alphaRandomness = 44
    static let htmlProminence = 45; static let htmlInLink = 46; static let isSenderHeader = 47
}

@inline(__always) private func isPureSep(_ cp: UInt32) -> Bool {
    switch cp {
    case 32, 9, 10, 40, 91, 34, 39, 35, 61, 45, 58, 0x2014, 0x3010, 0x300C, 0x300E, 0xFF1A: return true
    default: return false
    }
}

@inline(__always) private func widthDist(_ doc: CanonDoc, _ a: Int, _ b: Int) -> Int {
    b <= a ? 0 : doc.prefixWidth[b] - doc.prefixWidth[a]
}

@inline(__always) private func closeness(_ wDist: Int, _ maxW: Int) -> UInt8 {
    if wDist < 0 || wDist > maxW { return 0 }
    return UInt8(255 - min(254, wDist))
}

private func allPureSep(_ doc: CanonDoc, _ s: Int, _ e: Int) -> Bool {
    for k in s..<e { if !isPureSep(doc.cps[k]) { return false } }
    return true
}

private func clauseDelimKind(_ doc: CanonDoc, _ pos: Int) -> Int {
    let cc = doc.classes[pos]
    if cc == ModelConstants.ccClauseHard { return 1 }
    if cc == ModelConstants.ccColon { return 2 }
    if cc == ModelConstants.ccNewline { return 3 }
    if doc.cps[pos] == 46 {
        if pos + 1 >= doc.cps.count { return 1 }
        switch doc.cps[pos + 1] {
        case 32, 0x0A, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F: return 1
        default: break
        }
    }
    return 0
}

private func computeLeftClauseStart(_ doc: CanonDoc, _ prevBound: Int, _ candStart: Int, _ maxW: Int) -> Int {
    let targetPw = doc.prefixWidth[candStart] - maxW
    var minLeft = candStart
    while minLeft > prevBound && doc.prefixWidth[minLeft] > targetPw { minLeft -= 1 }
    var clauseStart = minLeft
    var p = minLeft
    while p < candStart {
        let kind = clauseDelimKind(doc, p)
        if kind == 1 { clauseStart = p + 1 }
        else if kind == 2 {
            if !allPureSep(doc, p + 1, candStart) { clauseStart = p + 1 }
        } else if kind == 3 {
            let prevNl = p > minLeft && doc.classes[p - 1] == ModelConstants.ccNewline
            let nextNl = p + 1 < candStart && doc.classes[p + 1] == ModelConstants.ccNewline
            if prevNl || nextNl || !allPureSep(doc, p + 1, candStart) { clauseStart = p + 1 }
        }
        p += 1
    }
    return clauseStart
}

private func computeRightClauseEnd(_ doc: CanonDoc, _ candEnd: Int, _ nextBound: Int, _ maxW: Int) -> Int {
    let targetPw = doc.prefixWidth[candEnd] + maxW
    var p = candEnd
    while p < nextBound && doc.prefixWidth[p] < targetPw {
        if clauseDelimKind(doc, p) != 0 { return p }
        p += 1
    }
    return p
}

private func computeCrossLeftStart(_ doc: CanonDoc, _ prevBound: Int, _ candStart: Int, _ maxW: Int) -> Int {
    let targetPw = doc.prefixWidth[candStart] - maxW
    var minLeft = candStart
    while minLeft > prevBound && doc.prefixWidth[minLeft] > targetPw { minLeft -= 1 }
    var crossStart = minLeft
    var p = minLeft
    while p < candStart {
        if doc.classes[p] == ModelConstants.ccNewline {
            var q = p + 1
            while q < candStart && doc.classes[q] == ModelConstants.ccSpace { q += 1 }
            if q < candStart && doc.classes[q] == ModelConstants.ccNewline {
                crossStart = q + 1; p = q + 1; continue
            }
        }
        p += 1
    }
    return crossStart
}

private func computeCrossRightEnd(_ doc: CanonDoc, _ candEnd: Int, _ nextBound: Int, _ maxW: Int) -> Int {
    let targetPw = doc.prefixWidth[candEnd] + maxW
    var p = candEnd
    while p < nextBound && doc.prefixWidth[p] < targetPw {
        if doc.classes[p] == ModelConstants.ccNewline {
            var q = p + 1
            while q < nextBound && doc.classes[q] == ModelConstants.ccSpace { q += 1 }
            if q < nextBound && doc.classes[q] == ModelConstants.ccNewline { return p }
        }
        p += 1
    }
    return p
}

private func isConnectorBetween(_ doc: CanonDoc, _ sIn: Int, _ eIn: Int, _ copulaSpans: [(Int, Int)]) -> Bool {
    var s = sIn, e = eIn
    while s < e && isPureSep(doc.cps[s]) { s += 1 }
    while e > s && isPureSep(doc.cps[e - 1]) { e -= 1 }
    if s >= e { return true }
    for (cs, ce) in copulaSpans { if cs == s && ce == e { return true } }
    return false
}

private func hasAssignmentCueLeft(_ doc: CanonDoc, _ leftLimit: Int, _ candStart: Int, _ copulaSpans: [(Int, Int)]) -> Bool {
    var e = candStart
    while e > leftLimit && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 10) { e -= 1 }
    if e <= leftLimit { return false }
    let last = doc.cps[e - 1]
    if last == 58 || last == 0xFF1A || last == 61 || last == 45 || last == 0x2014 { return true }
    for (cs, ce) in copulaSpans { if ce == e && cs >= leftLimit { return true } }
    return false
}

private func isAlternativeBetween(_ doc: CanonDoc, _ sIn: Int, _ eIn: Int, _ altSpans: [(Int, Int)]) -> Bool {
    if sIn >= eIn || eIn - sIn > 20 { return false }
    var s = sIn, e = eIn
    while s < e && (doc.cps[s] == 32 || doc.cps[s] == 0x0A) { s += 1 }
    while e > s && (doc.cps[e - 1] == 32 || doc.cps[e - 1] == 0x0A) { e -= 1 }
    if s >= e { return false }
    if e - s == 1 && (doc.cps[s] == 44 || doc.cps[s] == 0x3001 || doc.cps[s] == 47) { return true }
    for (aS, aE) in altSpans { if aS == s && aE == e { return true } }
    return false
}

private func hasBracketedLabelRight(_ doc: CanonDoc, _ candEnd: Int, _ nextBound: Int, _ hits: [LexiconHit]) -> Bool {
    let cps = doc.cps
    var p = candEnd
    while p < nextBound && cps[p] == 32 { p += 1 }
    if p >= nextBound { return false }
    let closeCp: UInt32
    switch cps[p] {
    case 40: closeCp = 41
    case 91: closeCp = 93
    case 0x3010: closeCp = 0x3011
    default: return false
    }
    let innerStart = p + 1
    let limit = min(nextBound, innerStart + 40)
    var innerEnd = -1
    for q in innerStart..<limit {
        if cps[q] == closeCp { innerEnd = q; break }
        if clauseDelimKind(doc, q) != 0 { return false }
    }
    if innerEnd <= innerStart { return false }
    var hasStrong = false
    for h in hits {
        if h.startCp < innerStart || h.endCp > innerEnd { continue }
        switch h.catId {
        case ModelConstants.catSecrecy, ModelConstants.catDistraction, ModelConstants.catOtherPurpose,
             ModelConstants.catRefAfter, ModelConstants.catDestination, ModelConstants.catPassiveStatus:
            return false
        case ModelConstants.catStrongLabel:
            if innerEnd - h.endCp <= 3 { hasStrong = true }
        default: break
        }
    }
    return hasStrong
}

private func hasTextDestinationPattern(
    _ doc: CanonDoc, _ clauseStart: Int, _ candStart: Int, _ candEnd: Int, _ rightClauseEnd: Int, _ hits: [LexiconHit]
) -> Bool {
    let cps = doc.cps
    for h in hits where h.catId == ModelConstants.catDestination {
        if h.startCp >= clauseStart && h.endCp <= candStart {
            let gapW = widthDist(doc, h.endCp, candStart)
            if gapW <= 2 { return true }
            let tailS = max(h.endCp, candStart - 10)
            var segBytes: [UInt8] = []
            for k in tailS..<candStart { if cps[k] < 128 { segBytes.append(UInt8(cps[k])) } }
            let seg = trimSpace(String(decoding: segBytes, as: UTF8.self))
            if (seg == "to" || seg.hasSuffix(" to") || seg.hasSuffix(":")) && gapW <= 36 { return true }
            if gapW <= 4 && candEnd < rightClauseEnd {
                var rBytes: [UInt8] = []
                for k in candEnd..<min(rightClauseEnd, candEnd + 8) { if cps[k] < 128 { rBytes.append(UInt8(cps[k])) } }
                let rseg = trimLeadingSpace(String(decoding: rBytes, as: UTF8.self))
                if rseg.hasPrefix("to ") || rseg == "to" { return true }
            }
        }
    }
    return false
}

private func trimSpace(_ s: String) -> String {
    let b = Array(s.utf8)
    var l = 0, r = b.count
    while l < r && (b[l] == 32 || b[l] == 9 || b[l] == 10 || b[l] == 13) { l += 1 }
    while r > l && (b[r - 1] == 32 || b[r - 1] == 9 || b[r - 1] == 10 || b[r - 1] == 13) { r -= 1 }
    return String(decoding: b[l..<r], as: UTF8.self)
}

private func trimLeadingSpace(_ s: String) -> String {
    let b = Array(s.utf8)
    var l = 0
    while l < b.count && (b[l] == 32 || b[l] == 9 || b[l] == 10 || b[l] == 13) { l += 1 }
    return String(decoding: b[l..<b.count], as: UTF8.self)
}

private func isSenderHeaderCandidate(_ doc: CanonDoc, _ cand: Candidate, _ allCands: [Candidate]) -> Bool {
    if allCands.count < 2 || cand.isAlphanumeric || cand.startCp > 2 { return false }
    if cand.code.utf8.count < 4 || cand.code.utf8.count > 6 { return false }
    let n = doc.cps.count
    var p = cand.endCp
    while p < n && doc.classes[p] == ModelConstants.ccSpace { p += 1 }
    return p + 1 < n && doc.classes[p] == ModelConstants.ccNewline && doc.classes[p + 1] == ModelConstants.ccNewline
}

func computeVetoesAndFeatures(
    _ doc: CanonDoc,
    candidates: [Candidate],
    hits: [LexiconHit],
    webMatches: [WebOtpMatch],
    sameClauseMaxW: Int = 80,
    crossClauseMaxW: Int = 160
) -> ([UInt32], [[UInt8]]) {
    let candCount = candidates.count
    if candCount == 0 { return ([], []) }

    let n = doc.cps.count
    var copulaSpans: [(Int, Int)] = []
    var altSpans: [(Int, Int)] = []
    for h in hits {
        if h.catId == ModelConstants.catCopula { copulaSpans.append((h.startCp, h.endCp)) }
        else if h.catId == ModelConstants.catAlternative { altSpans.append((h.startCp, h.endCp)) }
    }
    let webCodes: Set<String> = webMatches.isEmpty ? [] : Set(webMatches.map(\.code))

    var leftStarts = [Int](repeating: 0, count: candCount)
    var rightEnds = [Int](repeating: 0, count: candCount)
    var crossLefts = [Int](repeating: 0, count: candCount)
    var crossRights = [Int](repeating: 0, count: candCount)

    for idx in 0..<candCount {
        let c = candidates[idx]
        let pb = idx > 0 ? candidates[idx - 1].endCp : 0
        let nb = idx + 1 < candCount ? candidates[idx + 1].startCp : n
        leftStarts[idx] = computeLeftClauseStart(doc, pb, c.startCp, sameClauseMaxW)
        rightEnds[idx] = computeRightClauseEnd(doc, c.endCp, nb, sameClauseMaxW)
        crossLefts[idx] = computeCrossLeftStart(doc, pb, c.startCp, crossClauseMaxW)
        crossRights[idx] = computeCrossRightEnd(doc, c.endCp, nb, crossClauseMaxW)
    }

    var vetoes = [UInt32](repeating: 0, count: candCount)
    var isRefVetoed = [Bool](repeating: false, count: candCount)

    for idx in 0..<candCount {
        let cand = candidates[idx]
        var v: UInt32 = 0
        if cand.isAlphaNoise { v |= VetoFlags.alphanumNoise }
        if isInUrlOrEmailOrMustache(cand.startCp, cand.endCp, doc) { v |= VetoFlags.inUrl }

        var p = cand.startCp - 1
        while p >= leftStarts[idx] && doc.classes[p] == ModelConstants.ccSpace { p -= 1 }
        if p >= leftStarts[idx] && doc.classes[p] == ModelConstants.ccCurrency {
            v |= VetoFlags.currency; isRefVetoed[idx] = true
        }

        if hasTextDestinationPattern(doc, leftStarts[idx], cand.startCp, cand.endCp, rightEnds[idx], hits) {
            v |= VetoFlags.destination; isRefVetoed[idx] = true
        }

        for h in hits {
            if h.catId == ModelConstants.catRefBefore && h.startCp >= leftStarts[idx] && h.endCp <= cand.startCp {
                let gw = widthDist(doc, h.endCp, cand.startCp)
                if gw <= 6 && allPureSep(doc, h.endCp, cand.startCp) {
                    v |= VetoFlags.refDirect; isRefVetoed[idx] = true
                } else if gw <= 8 && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans) {
                    v |= VetoFlags.refDirect; isRefVetoed[idx] = true
                }
            } else if (h.catId == ModelConstants.catRefAfter || h.catId == ModelConstants.catUnitTime) && h.startCp >= cand.endCp && h.endCp <= rightEnds[idx] {
                let gw = widthDist(doc, cand.endCp, h.startCp)
                if gw <= 4 && allPureSep(doc, cand.endCp, h.startCp) {
                    v |= VetoFlags.refDirect; isRefVetoed[idx] = true
                }
            } else if h.catId == ModelConstants.catOtherPurpose && h.startCp >= leftStarts[idx] && h.endCp <= rightEnds[idx] {
                v |= VetoFlags.otherPurpose; isRefVetoed[idx] = true
            }
        }

        if cand.endCp < rightEnds[idx] && doc.cps[cand.endCp] == 37 {
            v |= VetoFlags.datePhone; isRefVetoed[idx] = true
        } else {
            for k in cand.endCp..<rightEnds[idx] {
                if doc.cps[k] == 37 { v |= VetoFlags.otherPurpose; isRefVetoed[idx] = true; break }
            }
        }

        if isSenderHeaderCandidate(doc, cand, candidates) {
            v |= VetoFlags.refDirect; isRefVetoed[idx] = true
        }
        if (doc.styleBits[cand.startCp] & StyleBits.inLink) != 0 {
            v |= VetoFlags.inUrl
        }
        vetoes[idx] = v
    }

    var runStart = 0
    while runStart < candCount {
        var runEnd = runStart
        while runEnd + 1 < candCount && isAlternativeBetween(doc, candidates[runEnd].endCp, candidates[runEnd + 1].startCp, altSpans) {
            runEnd += 1
        }
        let runLen = runEnd - runStart + 1
        if runLen >= 3 {
            var distinct = Set<String>()
            for k in runStart...runEnd { distinct.insert(candidates[k].code) }
            if distinct.count >= 3 {
                for k in runStart...runEnd { vetoes[k] |= VetoFlags.listMember }
            }
        } else if runLen == 2 {
            if isRefVetoed[runStart] && candidates[runStart].isAlphanumeric == candidates[runEnd].isAlphanumeric {
                let c2 = candidates[runEnd]
                let r2End = rightEnds[runEnd]
                var hasOwn = hasBracketedLabelRight(doc, c2.endCp, runEnd + 1 < candCount ? candidates[runEnd + 1].startCp : n, hits)
                if !hasOwn {
                    for h in hits where (h.catId == ModelConstants.catStrongLabel || h.catId == ModelConstants.catShortLabel) && h.startCp >= c2.endCp && h.endCp <= r2End {
                        hasOwn = true; break
                    }
                }
                if !hasOwn {
                    vetoes[runEnd] |= VetoFlags.listMember
                    isRefVetoed[runEnd] = true
                }
            }
        }
        runStart = runEnd + 1
    }

    if hits.contains(where: { $0.catId == ModelConstants.catListIntro }) {
        if Set(candidates.map(\.code)).count >= 2 {
            for idx in 0..<candCount { vetoes[idx] |= VetoFlags.listMember }
        }
    }

    var valueCounts: [String: Int] = [:]
    for c in candidates { valueCounts[c.code, default: 0] += 1 }

    @inline(__always) func isTldHit(_ h: LexiconHit) -> Bool {
        h.startCp >= 2 && doc.cps[h.startCp - 1] == 46 &&
            ((doc.cps[h.startCp - 2] >= 97 && doc.cps[h.startCp - 2] <= 122) || (doc.cps[h.startCp - 2] >= 48 && doc.cps[h.startCp - 2] <= 57))
    }

    @inline(__always) func hasDigitBetween(_ a: Int, _ b: Int) -> Bool {
        if a >= b { return false }
        for k in a..<b { if doc.cps[k] >= 48 && doc.cps[k] <= 57 { return true } }
        return false
    }

    var allFeatures: [[UInt8]] = []
    allFeatures.reserveCapacity(candCount)

    for idx in 0..<candCount {
        let cand = candidates[idx]
        var f = [UInt8](repeating: 0, count: ModelConstants.featureCount)
        let ls = leftStarts[idx], re = rightEnds[idx], cls = crossLefts[idx], cre = crossRights[idx]

        f[FeatIdx.digitLen] = UInt8(min(255, cand.code.utf8.count))
        f[FeatIdx.isSixDigits] = (!cand.isAlphanumeric && cand.code.utf8.count == 6) ? 1 : 0
        f[FeatIdx.isGrouped] = cand.isGrouped ? 1 : 0
        f[FeatIdx.candCount] = UInt8(min(8, candCount))
        f[FeatIdx.isRepeated] = (valueCounts[cand.code] ?? 0) > 1 ? 1 : 0
        f[FeatIdx.isWebOtp] = webCodes.contains(cand.code) ? 1 : 0
        f[FeatIdx.hasBrandPrefix] = cand.brandPrefix != nil ? 1 : 0
        f[FeatIdx.isFirstClause] = ls == 0 ? 1 : 0

        var maxLeftBlockerEnd = -1
        var minRightBlockerStart = n + 1
        var hasCrossLeftPassive = false

        for h in hits {
            if h.catId == ModelConstants.catDistraction && isTldHit(h) { continue }
            if h.startCp >= ls && h.endCp <= cand.startCp {
                switch h.catId {
                case ModelConstants.catRefBefore, ModelConstants.catDestination, ModelConstants.catOtherPurpose, ModelConstants.catDistraction:
                    if h.endCp > maxLeftBlockerEnd { maxLeftBlockerEnd = h.endCp }
                default: break
                }
            } else if h.startCp >= cand.endCp && h.endCp <= re {
                switch h.catId {
                case ModelConstants.catSecrecy, ModelConstants.catDistraction, ModelConstants.catRefAfter,
                     ModelConstants.catOtherPurpose, ModelConstants.catDestination, ModelConstants.catUnitTime:
                    if (h.catId == ModelConstants.catRefAfter || h.catId == ModelConstants.catDistraction || h.catId == ModelConstants.catUnitTime) && hasDigitBetween(cand.endCp, h.startCp) {
                        continue
                    }
                    if h.startCp < minRightBlockerStart { minRightBlockerStart = h.startCp }
                default: break
                }
            } else if h.startCp >= cls && h.endCp <= ls {
                if h.catId == ModelConstants.catPassiveStatus { hasCrossLeftPassive = true }
            }
        }

        var hasImmConn = false

        for h in hits {
            let cat = h.catId
            if cat == ModelConstants.catDistraction && isTldHit(h) { continue }

            if h.startCp >= ls && h.endCp <= cand.startCp {
                let cl = closeness(widthDist(doc, h.endCp, cand.startCp), sameClauseMaxW)
                switch cat {
                case ModelConstants.catStrongLabel:
                    if h.endCp > maxLeftBlockerEnd {
                        if cl > f[FeatIdx.sameStrongL] { f[FeatIdx.sameStrongL] = cl }
                        if !hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans) { hasImmConn = true }
                    }
                case ModelConstants.catShortLabel:
                    if h.endCp > maxLeftBlockerEnd {
                        if cl > f[FeatIdx.sameShortL] { f[FeatIdx.sameShortL] = cl }
                        if !hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans) { hasImmConn = true }
                    }
                case ModelConstants.catWeakLabel:
                    if h.endCp > maxLeftBlockerEnd {
                        if cl > f[FeatIdx.sameWeakL] { f[FeatIdx.sameWeakL] = cl }
                        if !hasImmConn && isConnectorBetween(doc, h.endCp, cand.startCp, copulaSpans) { hasImmConn = true }
                    }
                case ModelConstants.catAuthPurpose:
                    if h.endCp > maxLeftBlockerEnd && cl > f[FeatIdx.sameAuthL] { f[FeatIdx.sameAuthL] = cl }
                case ModelConstants.catInputAction:
                    if cl > f[FeatIdx.sameActionL] { f[FeatIdx.sameActionL] = cl }
                case ModelConstants.catExpiry:
                    if cl > f[FeatIdx.sameExpiryL] { f[FeatIdx.sameExpiryL] = cl }
                case ModelConstants.catSecrecy:
                    if cl > f[FeatIdx.sameSecrecyL] { f[FeatIdx.sameSecrecyL] = cl }
                case ModelConstants.catRefBefore:
                    if cl > f[FeatIdx.sameRefBeforeL] { f[FeatIdx.sameRefBeforeL] = cl }
                case ModelConstants.catOtherPurpose:
                    if cl > f[FeatIdx.sameOtherPurposeLR] { f[FeatIdx.sameOtherPurposeLR] = cl }
                case ModelConstants.catDestination:
                    if cl > f[FeatIdx.sameDestinationL] { f[FeatIdx.sameDestinationL] = cl }
                case ModelConstants.catPassiveStatus:
                    if cl > f[FeatIdx.samePassiveLR] { f[FeatIdx.samePassiveLR] = cl }
                case ModelConstants.catDistraction:
                    if cl > f[FeatIdx.sameDistractionLR] { f[FeatIdx.sameDistractionLR] = cl }
                case ModelConstants.catChangeContact:
                    if cl > f[FeatIdx.sameChangeContactL] { f[FeatIdx.sameChangeContactL] = cl }
                case ModelConstants.catCopula:
                    if cl > f[FeatIdx.sameCopulaL] { f[FeatIdx.sameCopulaL] = cl }
                default: break
                }
            } else if h.startCp >= cand.endCp && h.endCp <= re {
                let wd = widthDist(doc, cand.endCp, h.startCp)
                let cl = closeness(wd, sameClauseMaxW)
                switch cat {
                case ModelConstants.catStrongLabel:
                    if h.endCp <= minRightBlockerStart && cl > f[FeatIdx.sameStrongR] { f[FeatIdx.sameStrongR] = cl }
                case ModelConstants.catShortLabel:
                    if h.endCp <= minRightBlockerStart && cl > f[FeatIdx.sameShortR] { f[FeatIdx.sameShortR] = cl }
                case ModelConstants.catWeakLabel:
                    if h.endCp <= minRightBlockerStart && cl > f[FeatIdx.sameWeakR] { f[FeatIdx.sameWeakR] = cl }
                case ModelConstants.catAuthPurpose:
                    if h.endCp <= minRightBlockerStart && cl > f[FeatIdx.sameAuthR] { f[FeatIdx.sameAuthR] = cl }
                case ModelConstants.catInputAction:
                    if cl > f[FeatIdx.sameActionR] { f[FeatIdx.sameActionR] = cl }
                case ModelConstants.catExpiry:
                    if cl > f[FeatIdx.sameExpiryR] { f[FeatIdx.sameExpiryR] = cl }
                case ModelConstants.catSecrecy:
                    if cl > f[FeatIdx.sameSecrecyR] { f[FeatIdx.sameSecrecyR] = cl }
                case ModelConstants.catRefAfter:
                    if wd <= 4 && !hasDigitBetween(cand.endCp, h.startCp) && cl > f[FeatIdx.sameRefAfterR] { f[FeatIdx.sameRefAfterR] = cl }
                case ModelConstants.catOtherPurpose:
                    if cl > f[FeatIdx.sameOtherPurposeLR] { f[FeatIdx.sameOtherPurposeLR] = cl }
                case ModelConstants.catPassiveStatus:
                    if cl > f[FeatIdx.samePassiveLR] { f[FeatIdx.samePassiveLR] = cl }
                case ModelConstants.catDistraction:
                    if !hasDigitBetween(cand.endCp, h.startCp) && cl > f[FeatIdx.sameDistractionLR] { f[FeatIdx.sameDistractionLR] = cl }
                case ModelConstants.catApproval:
                    if cl > f[FeatIdx.sameApprovalR] { f[FeatIdx.sameApprovalR] = cl }
                default: break
                }
            } else if h.startCp >= cls && h.endCp <= ls {
                let cl = closeness(widthDist(doc, h.endCp, cand.startCp), crossClauseMaxW)
                switch cat {
                case ModelConstants.catStrongLabel: if cl > f[FeatIdx.crossStrong] { f[FeatIdx.crossStrong] = cl }
                case ModelConstants.catAuthPurpose: if !hasCrossLeftPassive && cl > f[FeatIdx.crossAuth] { f[FeatIdx.crossAuth] = cl }
                case ModelConstants.catExpiry: if cl > f[FeatIdx.crossExpiry] { f[FeatIdx.crossExpiry] = cl }
                case ModelConstants.catSecrecy: if cl > f[FeatIdx.crossSecrecy] { f[FeatIdx.crossSecrecy] = cl }
                case ModelConstants.catPassiveStatus: if cl > f[FeatIdx.crossPassive] { f[FeatIdx.crossPassive] = cl }
                case ModelConstants.catOtherPurpose: if cl > f[FeatIdx.crossOtherPurpose] { f[FeatIdx.crossOtherPurpose] = cl }
                default: break
                }
            } else if h.startCp >= re && h.endCp <= cre {
                let cl = closeness(widthDist(doc, cand.endCp, h.startCp), crossClauseMaxW)
                switch cat {
                case ModelConstants.catStrongLabel: if cl > f[FeatIdx.crossStrong] { f[FeatIdx.crossStrong] = cl }
                case ModelConstants.catAuthPurpose: if cl > f[FeatIdx.crossAuth] { f[FeatIdx.crossAuth] = cl }
                case ModelConstants.catExpiry: if cl > f[FeatIdx.crossExpiry] { f[FeatIdx.crossExpiry] = cl }
                case ModelConstants.catSecrecy: if cl > f[FeatIdx.crossSecrecy] { f[FeatIdx.crossSecrecy] = cl }
                case ModelConstants.catPassiveStatus: if cl > f[FeatIdx.crossPassive] { f[FeatIdx.crossPassive] = cl }
                case ModelConstants.catOtherPurpose: if cl > f[FeatIdx.crossOtherPurpose] { f[FeatIdx.crossOtherPurpose] = cl }
                default: break
                }
            }
        }

        f[FeatIdx.sameStrongLR] = max(f[FeatIdx.sameStrongL], f[FeatIdx.sameStrongR])

        let nb = idx + 1 < candCount ? candidates[idx + 1].startCp : n
        f[FeatIdx.hasBracketLabelR] = hasBracketedLabelRight(doc, cand.endCp, nb, hits) ? 1 : 0
        f[FeatIdx.hasImmConnectorL] = hasImmConn ? 1 : 0

        if idx > 0 && vetoes[idx] == 0 && isRefVetoed[idx - 1] &&
            hasAssignmentCueLeft(doc, candidates[idx - 1].endCp, cand.startCp, copulaSpans) {
            var noHard = true
            for k in candidates[idx - 1].endCp..<cand.startCp {
                if clauseDelimKind(doc, k) == 1 { noHard = false; break }
            }
            if noHard {
                let pp = idx >= 2 ? candidates[idx - 2].endCp : 0
                let extLs = computeLeftClauseStart(doc, pp, candidates[idx - 1].startCp, sameClauseMaxW)
                var bestCr: UInt8 = 0
                for h in hits where h.catId == ModelConstants.catStrongLabel && h.startCp >= extLs && h.endCp <= candidates[idx - 1].startCp {
                    let cl = closeness(widthDist(doc, h.endCp, cand.startCp), sameClauseMaxW)
                    if cl > bestCr { bestCr = cl }
                }
                f[FeatIdx.crossRefLabelL] = bestCr
                if bestCr > f[FeatIdx.sameStrongLR] { f[FeatIdx.sameStrongLR] = bestCr }
            }
        }

        var isAlt = false
        if idx > 0 && !isRefVetoed[idx - 1] && candidates[idx - 1].code != cand.code {
            if isAlternativeBetween(doc, candidates[idx - 1].endCp, cand.startCp, altSpans) { isAlt = true }
        }
        if !isAlt && idx + 1 < candCount && !isRefVetoed[idx + 1] && candidates[idx + 1].code != cand.code {
            if isAlternativeBetween(doc, cand.endCp, candidates[idx + 1].startCp, altSpans) { isAlt = true }
        }
        f[FeatIdx.isAlternative] = isAlt ? 1 : 0
        f[FeatIdx.isVetoed] = vetoes[idx] != 0 ? 1 : 0

        f[FeatIdx.isAlphanumeric] = cand.isAlphanumeric ? 1 : 0
        f[FeatIdx.alphaRandomness] = cand.alphaRandomness

        let stBits = doc.styleBits[cand.startCp]
        var prom = 0
        if (stBits & StyleBits.bold) != 0 { prom += 40 }
        if (stBits & StyleBits.largeFont) != 0 { prom += 60 }
        if (stBits & StyleBits.centered) != 0 { prom += 40 }
        if (stBits & StyleBits.isolatedBlock) != 0 { prom += 50 }
        if (stBits & StyleBits.codeTag) != 0 { prom += 40 }
        f[FeatIdx.htmlProminence] = UInt8(min(255, prom))
        f[FeatIdx.htmlInLink] = (stBits & StyleBits.inLink) != 0 ? 1 : 0
        f[FeatIdx.isSenderHeader] = isSenderHeaderCandidate(doc, cand, candidates) ? 1 : 0

        allFeatures.append(f)
    }

    return (vetoes, allFeatures)
}
