// Zero-Foundation, zero-regex scanners: AC lexicon hits, WebOTP lines, numeric & alphanumeric candidates.

struct LexiconHit: Sendable {
    let catId: Int
    let startCp: Int
    let endCp: Int
}

struct WebOtpMatch: Sendable {
    let code: String
    let domain: String
    let startCp: Int
    let endCp: Int
}

struct Candidate: Sendable {
    let code: String
    let rawCode: String
    let startCp: Int
    let endCp: Int
    let srcStart: Int
    let srcEnd: Int
    let isGrouped: Bool
    let isAlphanumeric: Bool
    let brandPrefix: String?
    let alphaRandomness: UInt8
    let isAlphaNoise: Bool
}

@inline(__always) private func isWordChar(_ cc: UInt8) -> Bool {
    cc == ModelConstants.ccAsciiLetter || cc == ModelConstants.ccOtherLetter || cc == ModelConstants.ccLetterCont
}

func scanLexicon(_ doc: CanonDoc, automaton: ACAutomaton) -> [LexiconHit] {
    let cps = doc.cps
    let classes = doc.classes
    let n = cps.count
    if n == 0 { return [] }

    var hits: [LexiconHit] = []
    hits.reserveCapacity(24)
    let rootNext = automaton.rootNext
    let outStart = automaton.outStart
    let outCatMask = automaton.outCatMask
    let outCpLen = automaton.outCpLen
    let outFlags = automaton.outFlags

    var state = 0
    for i in 0..<n {
        let cp = cps[i]
        if cp < 0x80 {
            state = state == 0 ? Int(rootNext[Int(cp)]) : automaton.step(state, UInt8(cp))
        } else if cp < 0x800 {
            let b0 = UInt8(0xC0 | (cp >> 6))
            state = state == 0 ? Int(rootNext[Int(b0)]) : automaton.step(state, b0)
            state = automaton.step(state, UInt8(0x80 | (cp & 0x3F)))
        } else if cp < 0x10000 {
            let b0 = UInt8(0xE0 | (cp >> 12))
            state = state == 0 ? Int(rootNext[Int(b0)]) : automaton.step(state, b0)
            state = automaton.step(state, UInt8(0x80 | ((cp >> 6) & 0x3F)))
            state = automaton.step(state, UInt8(0x80 | (cp & 0x3F)))
        } else {
            let b0 = UInt8(0xF0 | (cp >> 18))
            state = state == 0 ? Int(rootNext[Int(b0)]) : automaton.step(state, b0)
            state = automaton.step(state, UInt8(0x80 | ((cp >> 12) & 0x3F)))
            state = automaton.step(state, UInt8(0x80 | ((cp >> 6) & 0x3F)))
            state = automaton.step(state, UInt8(0x80 | (cp & 0x3F)))
        }

        let os = Int(outStart[state])
        let oe = Int(outStart[state + 1])
        if os < oe {
            let endCp = i + 1
            for o in os..<oe {
                let plen = Int(outCpLen[o])
                let startCp = endCp - plen
                if startCp < 0 { continue }
                if (outFlags[o] & 1) != 0 {
                    if startCp > 0 {
                        let pcc = classes[startCp - 1]
                        if isWordChar(pcc) || (classes[startCp] == ModelConstants.ccDigit && pcc == ModelConstants.ccDigit) {
                            continue
                        }
                    }
                    if endCp < n {
                        let ncc = classes[endCp]
                        if isWordChar(ncc) || (classes[endCp - 1] == ModelConstants.ccDigit && ncc == ModelConstants.ccDigit) {
                            continue
                        }
                    }
                }
                var mask = outCatMask[o]
                var catId = 0
                while mask != 0 {
                    if (mask & 1) != 0 {
                        hits.append(LexiconHit(catId: catId, startCp: startCp, endCp: endCp))
                    }
                    mask >>= 1
                    catId += 1
                }
            }
        }
    }
    return hits
}

@inline(__always) private func isHostChar(_ cp: UInt32) -> Bool {
    (cp >= 97 && cp <= 122) || (cp >= 48 && cp <= 57) || cp == 45 || cp == 46
}

private func isValidHost(_ cps: [UInt32], _ s: Int, _ e: Int) -> Bool {
    if e - s < 3 { return false }
    var hasDot = false
    var labelLen = 0
    for k in s..<e {
        let c = cps[k]
        if c == 46 {
            if labelLen == 0 || cps[k - 1] == 45 { return false }
            hasDot = true; labelLen = 0
        } else if (c >= 97 && c <= 122) || (c >= 48 && c <= 57) {
            labelLen += 1
        } else if c == 45 {
            if labelLen == 0 { return false }
            labelLen += 1
        } else {
            return false
        }
    }
    return hasDot && labelLen >= 2 && cps[e - 1] != 45
}

func scanWebOtp(_ doc: CanonDoc) -> [WebOtpMatch] {
    let cps = doc.cps
    let n = cps.count
    var matches: [WebOtpMatch] = []
    var pos = 0
    while pos < n {
        var lineEnd = pos
        while lineEnd < n && cps[lineEnd] != 0x0A { lineEnd += 1 }
        if pos < lineEnd && cps[pos] == 64 {
            let dStart = pos + 1
            var dEnd = dStart
            while dEnd < lineEnd && isHostChar(cps[dEnd]) { dEnd += 1 }
            if isValidHost(cps, dStart, dEnd) && dEnd < lineEnd && cps[dEnd] == 32 {
                var q = dEnd
                while q < lineEnd && cps[q] == 32 { q += 1 }
                if q < lineEnd && cps[q] == 35 {
                    let cStart = q + 1
                    var cEnd = cStart
                    var dBytes: [UInt8] = []
                    while cEnd < lineEnd && ((cps[cEnd] >= 48 && cps[cEnd] <= 57) || cps[cEnd] == 32 || cps[cEnd] == 45) {
                        if cps[cEnd] == 32 || cps[cEnd] == 45 {
                            if cEnd + 1 < lineEnd && cps[cEnd + 1] >= 48 && cps[cEnd + 1] <= 57 {
                                cEnd += 1; continue
                            }
                            break
                        }
                        dBytes.append(UInt8(cps[cEnd]))
                        cEnd += 1
                    }
                    var r = cEnd
                    while r < lineEnd && cps[r] == 32 { r += 1 }
                    var okTail = r == lineEnd
                    if !okTail && cps[r] == 64 {
                        r += 1
                        while r < lineEnd && isHostChar(cps[r]) { r += 1 }
                        while r < lineEnd && cps[r] == 32 { r += 1 }
                        okTail = r == lineEnd
                    }
                    if okTail && dBytes.count >= 4 && dBytes.count <= 8 {
                        var domBytes: [UInt8] = []
                        for k in dStart..<dEnd { domBytes.append(UInt8(cps[k])) }
                        matches.append(WebOtpMatch(
                            code: String(decoding: dBytes, as: UTF8.self),
                            domain: String(decoding: domBytes, as: UTF8.self),
                            startCp: cStart, endCp: cEnd
                        ))
                    }
                }
            }
        }
        pos = lineEnd + 1
    }
    return matches
}

@inline(__always) private func isDecimalJoiner(_ cp: UInt32) -> Bool {
    cp == 46 || cp == 44 || cp == 0x060C || cp == 0x066B || cp == 0x066C || cp == 47 || cp == 45
}

private let brandPrefixMap: [String: String] = [
    "g": "Google", "fb": "Facebook", "ig": "Instagram", "wa": "WhatsApp", "tw": "X",
]

private let techNoiseTokens: Set<String> = [
    "utf8", "utf16", "utf32", "sha1", "sha256", "sha512", "md5", "base64", "base32",
    "http2", "http3", "https2", "h264", "h265", "av1", "mp3", "mp4", "m3u8", "ipv4", "ipv6",
    "tls12", "tls13", "es2024", "es2025", "es2026", "ios18", "ios19", "ios26", "ios27",
    "macos15", "macos26", "win11", "4k60", "1080p", "2160p", "720p", "wifi6", "wifi7",
    "oauth2", "web3", "ec2", "s3", "k8s", "gpt4", "gpt5",
]

private let alphaPrefixDeny: Set<String> = [
    "ord", "sku", "inv", "tkt", "ref", "case", "pkg", "save", "vip", "deal", "off",
    "promo", "sale", "spring", "fall", "summer", "winter", "room", "gate", "seat",
    "ver", "ios", "rtx", "gtx", "m4", "a18", "s26", "tx", "id", "no", "num",
    "ca", "mu", "cz", "aa", "dl", "ba", "lh", "af", "nh", "sq", "ua",
]

private func hasTrailingUnitTime(_ endCp: Int, _ doc: CanonDoc, _ unitStarts: [Int]) -> Bool {
    let cps = doc.cps
    let n = cps.count
    if endCp >= n || cps[endCp] != 32 { return false }
    var p = endCp + 1
    var dCnt = 0
    while p < n && doc.classes[p] == ModelConstants.ccDigit { dCnt += 1; p += 1 }
    if dCnt < 1 || dCnt > 3 { return false }
    while p < n && cps[p] == 32 { p += 1 }
    return unitStarts.contains(p)
}

private func checkBrandPrefix(_ startCp: Int, _ doc: CanonDoc) -> String? {
    let cps = doc.cps
    let classes = doc.classes
    if startCp < 2 || cps[startCp - 1] != 45 { return nil }
    for plen in [2, 1] {
        let ps = startCp - 1 - plen
        if ps < 0 { continue }
        if ps > 0 && (isWordChar(classes[ps - 1]) || classes[ps - 1] == ModelConstants.ccDigit) { continue }
        var ok = true
        var bytes: [UInt8] = []
        for k in ps..<(startCp - 1) {
            if classes[k] != ModelConstants.ccAsciiLetter { ok = false; break }
            bytes.append(UInt8(cps[k]))
        }
        if ok {
            let key = String(decoding: bytes, as: UTF8.self)
            if let brand = brandPrefixMap[key] { return brand }
        }
    }
    return nil
}

private let urlMarkersBytes: [[UInt8]] = [
    Array("http://".utf8), Array("https://".utf8), Array("www.".utf8),
    Array("?code=".utf8), Array("&code=".utf8), Array("?otp=".utf8),
    Array("&otp=".utf8), Array("?pin=".utf8), Array("&pin=".utf8),
]

func isInUrlOrEmailOrMustache(_ startCp: Int, _ endCp: Int, _ doc: CanonDoc) -> Bool {
    let cps = doc.cps
    let n = cps.count
    if startCp >= 2 {
        var p = startCp - 1
        let lim = max(0, startCp - 24)
        while p > lim && cps[p] != 32 && cps[p] != 0x0A && cps[p] != 125 {
            if p > 0 && cps[p] == 123 && cps[p - 1] == 123 { return true }
            p -= 1
        }
    }
    if startCp > 0 && cps[startCp - 1] == 64 { return true }
    if endCp < n && cps[endCp] == 64 { return true }
    var p = startCp
    let minP = max(0, startCp - 80)
    while p > minP {
        let b = cps[p - 1]
        if b == 32 || b == 0x0A || b == 60 || b == 62 || b == 40 || b == 41 || b == 91 || b == 93 || b == 34 || b == 39 { break }
        p -= 1
    }
    if p < startCp {
        var bytes: [UInt8] = []
        bytes.reserveCapacity(startCp - p)
        var hasDot = false
        for k in p..<startCp {
            let c = cps[k]
            if c < 128 {
                let b = UInt8(c)
                if b == 46 { hasDot = true }
                bytes.append(b)
            }
        }
        if bytes.count >= 4 {
            for m in urlMarkersBytes {
                if bytesContains(bytes, m) { return true }
            }
        }
        if hasDot && bytes.last == 47 { return true }
    }
    return false
}

private func scoreAlphanumericShape(_ doc: CanonDoc, _ startCp: Int, _ endCp: Int, _ compactLower: String) -> (UInt8, Bool) {
    let cps = doc.cps
    if startCp > 0 && cps[startCp - 1] == 35 { return (0, true) }
    if isInUrlOrEmailOrMustache(startCp, endCp, doc) { return (0, true) }
    if techNoiseTokens.contains(compactLower) { return (0, true) }

    let n = compactLower.utf8.count
    var nDigits = 0, nLetters = 0, transitions = 0
    var prevIsD = -1
    var firstDigitIdx = -1, lastLetterIdx = -1
    var hasUpper = false, hasLower = false

    for k in startCp..<endCp {
        let c = cps[k]
        if c == 45 { continue }
        let isD = (c >= 48 && c <= 57) ? 1 : 0
        if isD == 1 {
            nDigits += 1
            if firstDigitIdx < 0 { firstDigitIdx = nDigits + nLetters - 1 }
        } else {
            nLetters += 1
            lastLetterIdx = nDigits + nLetters - 1
            if doc.rawUpper[k] { hasUpper = true } else { hasLower = true }
        }
        if prevIsD >= 0 && prevIsD != isD { transitions += 1 }
        prevIsD = isD
    }

    if nDigits == 0 || nLetters == 0 { return (0, true) }

    let isPrefixLettersOnly = transitions == 1 && lastLetterIdx < firstDigitIdx
    if isPrefixLettersOnly {
        let prefix = String(compactLower.prefix(firstDigitIdx))
        if alphaPrefixDeny.contains(prefix) { return (0, true) }
        if prefix == "v" && !hasUpper { return (0, true) }
        if prefix.utf8.count <= 2 && nDigits >= 3 { return (40, true) }
        if prefix.utf8.count >= 3 { return (30, true) }
    }
    if !hasUpper && transitions <= 1 { return (20, true) }
    if !hasUpper && transitions < 3 { return (50, true) }

    var score = 80 + min(transitions, 5) * 28
    if hasUpper && !hasLower { score += 35 }
    else if hasUpper && hasLower { score += 10 }
    if nDigits >= 2 && nDigits <= n - 1 { score += 20 }
    return (UInt8(min(255, score)), false)
}

func scanCandidates(_ doc: CanonDoc, lexHits: [LexiconHit], allowAlphanumeric: Bool = true) -> [Candidate] {
    let cps = doc.cps
    let classes = doc.classes
    let scripts = doc.digitScripts
    let n = cps.count
    if n == 0 { return [] }

    var unitStarts: [Int] = []
    for h in lexHits where h.catId == ModelConstants.catUnitTime { unitStarts.append(h.startCp) }

    var candidates: [Candidate] = []
    var claimedUntil = 0
    var i = 0

    while i < n {
        if i < claimedUntil { i += 1; continue }
        let cc = classes[i]

        if cc == ModelConstants.ccDigit {
            let brandPrefix = checkBrandPrefix(i, doc)
            var leftBad = false
            if i > 0 {
                let pcc = classes[i - 1]
                if pcc == ModelConstants.ccDigit || pcc == ModelConstants.ccAsciiLetter || pcc == ModelConstants.ccLetterCont {
                    leftBad = true
                } else if brandPrefix == nil && i >= 2 && classes[i - 2] == ModelConstants.ccDigit && (isDecimalJoiner(cps[i - 1]) || cps[i - 1] == 32) {
                    leftBad = true
                }
            }
            if leftBad {
                while i < n && (classes[i] == ModelConstants.ccDigit || classes[i] == ModelConstants.ccAsciiLetter) { i += 1 }
                continue
            }

            let script0 = scripts[i]
            var r1End = i
            var mixedScript = false
            while r1End < n && classes[r1End] == ModelConstants.ccDigit {
                if scripts[r1End] != script0 { mixedScript = true }
                r1End += 1
            }
            let r1Len = r1End - i
            if mixedScript { i = r1End; continue }

            if r1End < n && classes[r1End] == ModelConstants.ccAsciiLetter {
                if !(allowAlphanumeric && script0 == 1) {
                    while r1End < n && (classes[r1End] == ModelConstants.ccDigit || classes[r1End] == ModelConstants.ccAsciiLetter) { r1End += 1 }
                    i = r1End
                    continue
                }
            } else {
                func digitRunLen(_ pos: Int) -> Int {
                    var p = pos
                    while p < n && classes[p] == ModelConstants.ccDigit && scripts[p] == script0 { p += 1 }
                    if p < n && (classes[p] == ModelConstants.ccDigit || classes[p] == ModelConstants.ccAsciiLetter) { return -1 }
                    return p - pos
                }

                var candEnd = -1
                var isGrouped = false

                if r1Len == 4 && r1End + 1 < n && (cps[r1End] == 32 || cps[r1End] == 45) {
                    let sep = cps[r1End]
                    if digitRunLen(r1End + 1) == 4 {
                        let e2 = r1End + 5
                        if !(e2 + 1 < n && cps[e2] == sep && classes[e2 + 1] == ModelConstants.ccDigit) {
                            candEnd = e2; isGrouped = true
                        }
                    }
                }
                if candEnd < 0 && r1Len == 3 && r1End + 1 < n && (cps[r1End] == 32 || cps[r1End] == 45) {
                    let sep = cps[r1End]
                    if digitRunLen(r1End + 1) == 3 {
                        let e2 = r1End + 4
                        if !(e2 + 1 < n && cps[e2] == sep && classes[e2 + 1] == ModelConstants.ccDigit) {
                            candEnd = e2; isGrouped = true
                        }
                    }
                }
                if candEnd < 0 && r1Len == 2 && r1End + 1 < n && cps[r1End] == 32 {
                    var p = r1End, groups = 1
                    while groups < 4 && p + 1 < n && cps[p] == 32 {
                        if digitRunLen(p + 1) == 2 { p += 3; groups += 1 } else { break }
                    }
                    if groups == 3 || groups == 4 { candEnd = p; isGrouped = true }
                }
                if candEnd < 0 && r1Len == 1 && r1End + 1 < n && cps[r1End] == 32 {
                    var p = r1End, groups = 1
                    while groups < 8 && p + 1 < n && cps[p] == 32 {
                        if digitRunLen(p + 1) == 1 { p += 2; groups += 1 } else { break }
                    }
                    if groups >= 4 && groups <= 8 { candEnd = p; isGrouped = true }
                }
                if candEnd < 0 && r1Len >= 4 && r1Len <= 8 {
                    candEnd = r1End; isGrouped = false
                }

                if candEnd > i {
                    var rightBad = false
                    if candEnd < n {
                        let ncc = classes[candEnd]
                        if ncc == ModelConstants.ccDigit || ncc == ModelConstants.ccAsciiLetter || ncc == ModelConstants.ccLetterCont {
                            rightBad = true
                        } else if candEnd + 1 < n && isDecimalJoiner(cps[candEnd]) && classes[candEnd + 1] == ModelConstants.ccDigit {
                            rightBad = true
                        } else if candEnd + 1 < n && cps[candEnd] == 32 && classes[candEnd + 1] == ModelConstants.ccDigit {
                            if !hasTrailingUnitTime(candEnd, doc, unitStarts) { rightBad = true }
                        }
                    }
                    if !rightBad {
                        var codeBytes: [UInt8] = []
                        for k in i..<candEnd where classes[k] == ModelConstants.ccDigit { codeBytes.append(UInt8(cps[k])) }
                        let sSrc = doc.srcStart[i], eSrc = doc.srcEnd[candEnd - 1]
                        candidates.append(Candidate(
                            code: String(decoding: codeBytes, as: UTF8.self),
                            rawCode: doc.sliceSource(sSrc, eSrc),
                            startCp: i, endCp: candEnd, srcStart: sSrc, srcEnd: eSrc,
                            isGrouped: isGrouped, isAlphanumeric: false, brandPrefix: brandPrefix,
                            alphaRandomness: 0, isAlphaNoise: false
                        ))
                        claimedUntil = candEnd
                        i = candEnd
                        continue
                    }
                }
                i = max(i + 1, r1End)
                continue
            }
        }

        if allowAlphanumeric && (cc == ModelConstants.ccAsciiLetter || (cc == ModelConstants.ccDigit && scripts[i] == 1)) {
            if i > 0 {
                let pcc = classes[i - 1]
                if pcc == ModelConstants.ccAsciiLetter || pcc == ModelConstants.ccOtherLetter || pcc == ModelConstants.ccDigit || pcc == ModelConstants.ccLetterCont {
                    i += 1; continue
                }
                let prev = cps[i - 1]
                if prev == 45 || prev == 95 || prev == 43 || prev == 47 { i += 1; continue }
            }
            var p = i
            while p < n && (classes[p] == ModelConstants.ccAsciiLetter || (classes[p] == ModelConstants.ccDigit && scripts[p] == 1)) { p += 1 }
            let seg1Len = p - i
            var candEnd = p
            var isGrouped = false
            if (seg1Len == 3 || seg1Len == 4) && p + 1 < n && cps[p] == 45 {
                var q = p + 1
                while q < n && (classes[q] == ModelConstants.ccAsciiLetter || (classes[q] == ModelConstants.ccDigit && scripts[q] == 1)) { q += 1 }
                let seg2Len = q - (p + 1)
                if (seg2Len == 3 || seg2Len == 4) && !(q < n && cps[q] == 45) {
                    candEnd = q; isGrouped = true
                }
            }
            var rightOk = true
            if candEnd < n {
                let ncc = classes[candEnd]
                let nc = cps[candEnd]
                if ncc == ModelConstants.ccAsciiLetter || ncc == ModelConstants.ccOtherLetter || ncc == ModelConstants.ccDigit || ncc == ModelConstants.ccLetterCont || nc == 95 || nc == 43 || nc == 47 {
                    rightOk = false
                } else if candEnd + 1 < n && nc == 45 && (classes[candEnd + 1] == ModelConstants.ccAsciiLetter || classes[candEnd + 1] == ModelConstants.ccDigit) {
                    rightOk = false
                }
            }
            if rightOk {
                var lowBytes: [UInt8] = []
                var upBytes: [UInt8] = []
                var hasL = false, hasD = false
                for k in i..<candEnd {
                    let c = cps[k]
                    if c == 45 { continue }
                    let b = UInt8(c)
                    if b >= 97 && b <= 122 { hasL = true; lowBytes.append(b); upBytes.append(b - 32) }
                    else if b >= 48 && b <= 57 { hasD = true; lowBytes.append(b); upBytes.append(b) }
                }
                if lowBytes.count >= 5 && lowBytes.count <= 8 && hasL && hasD {
                    let compactL = String(decoding: lowBytes, as: UTF8.self)
                    let (randScore, isNoise) = scoreAlphanumericShape(doc, i, candEnd, compactL)
                    let sSrc = doc.srcStart[i], eSrc = doc.srcEnd[candEnd - 1]
                    candidates.append(Candidate(
                        code: String(decoding: upBytes, as: UTF8.self),
                        rawCode: doc.sliceSource(sSrc, eSrc),
                        startCp: i, endCp: candEnd, srcStart: sSrc, srcEnd: eSrc,
                        isGrouped: isGrouped, isAlphanumeric: true, brandPrefix: nil,
                        alphaRandomness: isNoise ? 0 : randScore, isAlphaNoise: isNoise
                    ))
                    claimedUntil = candEnd
                    i = candEnd
                    continue
                }
            }
            i = max(i + 1, candEnd)
            continue
        }

        i += 1
    }
    return candidates
}
