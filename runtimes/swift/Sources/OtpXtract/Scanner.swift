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
    let outputs = automaton.outputs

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
                let plen = Int(outputs[o].length)
                let startCp = endCp - plen
                if startCp < 0 { continue }
                if (outputs[o].flags & 1) != 0 {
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
                var mask = outputs[o].mask
                while mask != 0 {
                    hits.append(LexiconHit(catId: mask.trailingZeroBitCount, startCp: startCp, endCp: endCp))
                    mask &= mask - 1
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

// Reuse numeric candidates so grouped digits and script checks match the body scanner.
func scanWebOtp(_ doc: CanonDoc, _ candidates: [Candidate]) -> [WebOtpMatch] {
    let cps = doc.cps
    var matches: [WebOtpMatch] = []
    for c in candidates where !c.isAlphanumeric {
        let start = c.startCp, end = c.endCp
        guard start >= 2, cps[start - 1] == 35, cps[start - 2] == 32 else { continue }
        let hostEnd = start - 2
        var host = hostEnd
        while host > 0 && isHostChar(cps[host - 1]) { host -= 1 }
        guard host > 0, cps[host - 1] == 64, host == 1 || cps[host - 2] == 10,
              isValidHost(cps, host, hostEnd), !doc.inLink(start, end) else { continue }
        if end < cps.count && cps[end] != 10 {
            guard end + 1 < cps.count, cps[end] == 32, cps[end + 1] == 64 else { continue }
            var tail = end + 2
            while tail < cps.count && cps[tail] != 10 { tail += 1 }
            guard isValidHost(cps, end + 2, tail) else { continue }
        }
        let domain = String(decoding: cps[host..<hostEnd].map { UInt8($0) }, as: UTF8.self)
        matches.append(WebOtpMatch(code: c.code, domain: domain, startCp: start, endCp: end))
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

private func hasTrailingUnitTime(_ endCp: Int, _ doc: CanonDoc, _ hits: [LexiconHit]) -> Bool {
    let cps = doc.cps
    let n = cps.count
    if endCp >= n || cps[endCp] != 32 { return false }
    var p = endCp + 1
    var dCnt = 0
    while p < n && dCnt < 4 && doc.classes[p] == ModelConstants.ccDigit { dCnt += 1; p += 1 }
    if dCnt < 1 || dCnt > 3 { return false }
    while p < n && cps[p] == 32 { p += 1 }
    return hits.contains { $0.catId == ModelConstants.catUnitTime && $0.startCp == p }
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
            let raw = doc.sourceScalars[doc.srcStart[k]].value
            if (65...90).contains(raw) || (0xFF21...0xFF3A).contains(raw) { hasUpper = true }
            else { hasLower = true }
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

func scanCandidates(_ doc: CanonDoc, lexHits: [LexiconHit], allowAlphanumeric: Bool, limit: Int) -> [Candidate] {
    let cps = doc.cps
    let classes = doc.classes
    let scripts = doc.digitScripts
    let n = cps.count
    if n == 0 { return [] }

    var candidates: [Candidate] = []
    var i = 0

    while i < n && candidates.count <= limit {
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

            // A numeric first group can belong to a mixed token such as 1234-1A2B.
            var suffix = r1End
            if (3...4).contains(r1Len) && suffix < n && cps[suffix] == 45 {
                suffix += 1
                while suffix < n && suffix < r1End + 4 && classes[suffix] == ModelConstants.ccDigit { suffix += 1 }
            }
            if suffix < n && classes[suffix] == ModelConstants.ccAsciiLetter {
                if !(allowAlphanumeric && script0 == 1) {
                    while r1End < n && (classes[r1End] == ModelConstants.ccDigit || classes[r1End] == ModelConstants.ccAsciiLetter) { r1End += 1 }
                    i = r1End
                    continue
                }
            } else {
                func sameSizeGroup(at start: Int) -> Bool {
                    let end = start + r1Len
                    guard end <= n else { return false }
                    for k in start..<end where scripts[k] != script0 { return false }
                    return end == n || (classes[end] != ModelConstants.ccDigit && classes[end] != ModelConstants.ccAsciiLetter)
                }

                var candEnd = (4...8).contains(r1Len) ? r1End : -1
                if (r1Len == 3 || r1Len == 4) && r1End < n && (cps[r1End] == 32 || cps[r1End] == 45) {
                    if sameSizeGroup(at: r1End + 1) { candEnd = r1End + 1 + r1Len }
                } else if r1Len == 1 || r1Len == 2 {
                    let minimum = r1Len == 1 ? 4 : 3
                    var p = r1End, groups = 1
                    while groups < 8 / r1Len && p < n && cps[p] == 32 && sameSizeGroup(at: p + 1) {
                        if groups >= minimum && hasTrailingUnitTime(p, doc, lexHits) { break }
                        p += 1 + r1Len
                        groups += 1
                    }
                    if groups >= minimum { candEnd = p }
                }
                let isGrouped = candEnd > r1End

                if candEnd > i {
                    var rightBad = false
                    if candEnd < n {
                        let ncc = classes[candEnd]
                        if ncc == ModelConstants.ccDigit || ncc == ModelConstants.ccAsciiLetter || ncc == ModelConstants.ccLetterCont {
                            rightBad = true
                        } else if candEnd + 1 < n && isDecimalJoiner(cps[candEnd]) && classes[candEnd + 1] == ModelConstants.ccDigit {
                            rightBad = true
                        } else if candEnd + 1 < n && cps[candEnd] == 32 && classes[candEnd + 1] == ModelConstants.ccDigit {
                            if !hasTrailingUnitTime(candEnd, doc, lexHits) { rightBad = true }
                        }
                    }
                    if !rightBad {
                        var codeBytes: [UInt8] = []
                        for k in i..<candEnd where classes[k] == ModelConstants.ccDigit { codeBytes.append(UInt8(cps[k])) }
                        let sSrc = doc.srcStart[i], eSrc = doc.sourceEnd(candEnd)
                        candidates.append(Candidate(
                            code: String(decoding: codeBytes, as: UTF8.self),
                            rawCode: doc.sliceSource(sSrc, eSrc),
                            startCp: i, endCp: candEnd, srcStart: sSrc, srcEnd: eSrc,
                            isGrouped: isGrouped, isAlphanumeric: false, brandPrefix: brandPrefix,
                            alphaRandomness: 0, isAlphaNoise: false
                        ))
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
            if rightOk && (5...8).contains(candEnd - i - (isGrouped ? 1 : 0)) {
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
                if hasL && hasD {
                    let compactL = String(decoding: lowBytes, as: UTF8.self)
                    let (randScore, isNoise) = scoreAlphanumericShape(doc, i, candEnd, compactL)
                    let sSrc = doc.srcStart[i], eSrc = doc.sourceEnd(candEnd)
                    candidates.append(Candidate(
                        code: String(decoding: upBytes, as: UTF8.self),
                        rawCode: doc.sliceSource(sSrc, eSrc),
                        startCp: i, endCp: candEnd, srcStart: sSrc, srcEnd: eSrc,
                        isGrouped: isGrouped, isAlphanumeric: true, brandPrefix: nil,
                        alphaRandomness: isNoise ? 0 : randScore, isAlphaNoise: isNoise
                    ))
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
