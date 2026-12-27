// Zero-Foundation, zero-regex scanners over CanonView: O(1) DFA lexicon, WebOTP, digit-anchored candidates.

struct LexiconHit: Sendable {
    let catId: UInt8
    let startCp: Int32
    let endCp: Int32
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
    let u8Start: Int
    let u8End: Int
    let isGrouped: Bool
    let isAlphanumeric: Bool
    let brandPrefix: String?
    let alphaRandomness: UInt8
    let isAlphaNoise: Bool
}

@inline(__always) private func isWordChar(_ cc: UInt8) -> Bool {
    cc >= ModelConstants.ccAsciiLetter && cc <= ModelConstants.ccLetterCont
}

@inline(__always) private func stepNonAscii(_ automaton: ACAutomaton, _ stIn: Int, _ cp: UInt32) -> Int {
    if cp < 0x800 {
        let s = automaton.step(stIn, UInt8(0xC0 | (cp >> 6)))
        return automaton.step(s, UInt8(0x80 | (cp & 0x3F)))
    } else if cp < 0x10000 {
        var s = automaton.step(stIn, UInt8(0xE0 | (cp >> 12)))
        s = automaton.step(s, UInt8(0x80 | ((cp >> 6) & 0x3F)))
        return automaton.step(s, UInt8(0x80 | (cp & 0x3F)))
    } else {
        var s = automaton.step(stIn, UInt8(0xF0 | (cp >> 18)))
        s = automaton.step(s, UInt8(0x80 | ((cp >> 12) & 0x3F)))
        s = automaton.step(s, UInt8(0x80 | ((cp >> 6) & 0x3F)))
        return automaton.step(s, UInt8(0x80 | (cp & 0x3F)))
    }
}

func scanLexicon(
    _ doc: CanonView, automaton: ACAutomaton, startIdx: Int = 0, endIdx: Int? = nil,
    stack: UnsafeMutableBufferPointer<LexiconHit>, overflow: inout [LexiconHit]
) -> (count: Int, mask: UInt32) {
    overflow.removeAll(keepingCapacity: true)
    let n = doc.count, stop = min(endIdx ?? n, n)
    if n == 0 || startIdx >= stop { return (0, 0) }
    var hitMask: UInt32 = 0, count = 0
    let stackCap = stack.count, stackBase = stack.baseAddress
    let cps = doc.cps, classes = doc.classes

    automaton.byteToSym.withUnsafeBufferPointer { b2sB in
        automaton.rowOff.withUnsafeBufferPointer { rOffB in
            automaton.dfa.withUnsafeBufferPointer { dfaB in
                automaton.singleSym.withUnsafeBufferPointer { sSymB in
                    automaton.singleNext.withUnsafeBufferPointer { sNextB in
                        automaton.fail.withUnsafeBufferPointer { failB in
                            automaton.outStart.withUnsafeBufferPointer { osB in
                                automaton.outputs.withUnsafeBufferPointer { outB in
                                    let b2s = b2sB.baseAddress!, rOff = rOffB.baseAddress!, dfa = dfaB.baseAddress!
                                    let sSym = sSymB.baseAddress!, sNext = sNextB.baseAddress!, fail = failB.baseAddress!
                                    let outStart = osB.baseAddress!, outputs = outB.baseAddress!
                                    let cPtr = cps.baseAddress!, clPtr = classes.baseAddress!
                                    @inline(__always) func stepByteRaw(_ stIn: Int, _ b: Int) -> Int32 {
                                        let sym = Int(b2s[b])
                                        if sym == 0 { return 0 }
                                        var st = stIn, r = Int(rOff[st])
                                        if r >= 0 { return dfa[r | sym] }
                                        while true {
                                            if Int(sSym[st]) == sym { return sNext[st] }
                                            st = Int(fail[st]); r = Int(rOff[st])
                                            if r >= 0 { return dfa[r | sym] }
                                        }
                                    }
                                    var state = 0
                                    for i in startIdx..<stop {
                                        let cp = cPtr[i]
                                        let raw: Int32
                                        if cp < 0x80 {
                                            raw = stepByteRaw(state, Int(cp))
                                        } else if cp < 0x800 {
                                            let s1 = Int(stepByteRaw(state, Int(0xC0 | (cp >> 6))) & 0x7FFF_FFFF)
                                            raw = stepByteRaw(s1, Int(0x80 | (cp & 0x3F)))
                                        } else if cp < 0x10000 {
                                            let s1 = Int(stepByteRaw(state, Int(0xE0 | (cp >> 12))) & 0x7FFF_FFFF)
                                            let s2 = Int(stepByteRaw(s1, Int(0x80 | ((cp >> 6) & 0x3F))) & 0x7FFF_FFFF)
                                            raw = stepByteRaw(s2, Int(0x80 | (cp & 0x3F)))
                                        } else {
                                            let s1 = Int(stepByteRaw(state, Int(0xF0 | (cp >> 18))) & 0x7FFF_FFFF)
                                            let s2 = Int(stepByteRaw(s1, Int(0x80 | ((cp >> 12) & 0x3F))) & 0x7FFF_FFFF)
                                            let s3 = Int(stepByteRaw(s2, Int(0x80 | ((cp >> 6) & 0x3F))) & 0x7FFF_FFFF)
                                            raw = stepByteRaw(s3, Int(0x80 | (cp & 0x3F)))
                                        }
                                        state = Int(raw & 0x7FFF_FFFF)
                                        if raw < 0 {
                                            let os = Int(outStart[state]), oe = Int(outStart[state + 1])
                                            let endCp = i + 1
                                            for o in os..<oe {
                                                let m = outputs[o]
                                                let startCp = endCp - Int(m.length)
                                                if startCp < startIdx { continue }
                                                if (m.flags & 1) != 0 {
                                                    if startCp > 0 {
                                                        let pcc = clPtr[startCp - 1]
                                                        if isWordChar(pcc) || (clPtr[startCp] == ModelConstants.ccDigit && pcc == ModelConstants.ccDigit) { continue }
                                                    }
                                                    if endCp < n {
                                                        let ncc = clPtr[endCp]
                                                        if isWordChar(ncc) || (clPtr[endCp - 1] == ModelConstants.ccDigit && ncc == ModelConstants.ccDigit) { continue }
                                                    }
                                                }
                                                var mask = m.mask
                                                hitMask |= mask
                                                while mask != 0 {
                                                    let hit = LexiconHit(catId: UInt8(mask.trailingZeroBitCount), startCp: Int32(startCp), endCp: Int32(endCp))
                                                    if overflow.isEmpty && count < stackCap {
                                                        stackBase![count] = hit; count += 1
                                                    } else {
                                                        if overflow.isEmpty && count > 0 {
                                                            overflow.reserveCapacity(count + 16)
                                                            for k in 0..<count { overflow.append(stackBase![k]) }
                                                        }
                                                        overflow.append(hit)
                                                    }
                                                    mask &= mask - 1
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    return (overflow.isEmpty ? count : overflow.count, hitMask)
}

private func hasUnitTimeAt(_ doc: CanonView, _ pos: Int, _ automaton: ACAutomaton) -> Bool {
    let cps = doc.cps, classes = doc.classes, n = doc.count, lim = min(n, pos + 20)
    var state = 0
    for i in pos..<lim {
        let cp = cps[i]
        state = cp < 0x80 ? automaton.step(state, UInt8(cp)) : stepNonAscii(automaton, state, cp)
        if state == 0 { return false }
        let endCp = i + 1, want = UInt8(endCp - pos)
        for o in Int(automaton.outStart[state])..<Int(automaton.outStart[state + 1]) {
            let m = automaton.outputs[o]
            if m.length == want && (m.mask & (1 << ModelConstants.catUnitTime)) != 0 {
                if (m.flags & 1) != 0 {
                    if pos > 0 && (isWordChar(classes[pos - 1]) || (classes[pos] == ModelConstants.ccDigit && classes[pos - 1] == ModelConstants.ccDigit)) { continue }
                    if endCp < n && (isWordChar(classes[endCp]) || (classes[endCp - 1] == ModelConstants.ccDigit && classes[endCp] == ModelConstants.ccDigit)) { continue }
                }
                return true
            }
        }
    }
    return false
}

@inline(__always) private func isHostChar(_ cp: UInt32) -> Bool {
    (cp >= 97 && cp <= 122) || (cp >= 48 && cp <= 57) || cp == 45 || cp == 46
}

private func isValidHost(_ cps: UnsafeBufferPointer<UInt32>, _ s: Int, _ e: Int) -> Bool {
    if e - s < 3 { return false }
    var hasDot = false, labelLen = 0
    for k in s..<e {
        let c = cps[k]
        if c == 46 { if labelLen == 0 || cps[k - 1] == 45 { return false }; hasDot = true; labelLen = 0 }
        else if (c >= 97 && c <= 122) || (c >= 48 && c <= 57) { labelLen += 1 }
        else if c == 45 { if labelLen == 0 { return false }; labelLen += 1 }
        else { return false }
    }
    return hasDot && labelLen >= 2 && cps[e - 1] != 45
}

func scanWebOtp(_ doc: CanonView, _ candidates: [Candidate]) -> [WebOtpMatch] {
    let cps = doc.cps, n = doc.count
    var matches: [WebOtpMatch] = []
    for c in candidates where !c.isAlphanumeric {
        let start = c.startCp, end = c.endCp
        guard start >= 2, cps[start - 1] == 35, cps[start - 2] == 32 else { continue }
        let hostEnd = start - 2
        var host = hostEnd
        while host > 0 && isHostChar(cps[host - 1]) { host -= 1 }
        guard host > 0, cps[host - 1] == 64, host == 1 || cps[host - 2] == 10,
              isValidHost(cps, host, hostEnd), !doc.inLink(start, end) else { continue }
        if end < n && cps[end] != 10 {
            guard end + 1 < n, cps[end] == 32, cps[end + 1] == 64 else { continue }
            var tail = end + 2
            while tail < n && cps[tail] != 10 { tail += 1 }
            guard isValidHost(cps, end + 2, tail) else { continue }
        }
        var bytes = [UInt8](); bytes.reserveCapacity(hostEnd - host)
        for k in host..<hostEnd { bytes.append(UInt8(cps[k])) }
        matches.append(WebOtpMatch(code: c.code, domain: String(decoding: bytes, as: UTF8.self), startCp: start, endCp: end))
    }
    return matches
}

@inline(__always) private func isDecimalJoiner(_ cp: UInt32) -> Bool {
    cp == 46 || cp == 44 || cp == 47 || cp == 45 || cp == 0x060C || cp == 0x066B || cp == 0x066C
}
private let techNoiseTokens: Set<String> = Set("utf8 utf16 utf32 sha1 sha256 sha512 md5 base64 base32 http2 http3 https2 h264 h265 av1 mp3 mp4 m3u8 ipv4 ipv6 tls12 tls13 es2024 es2025 es2026 ios18 ios19 ios26 ios27 macos15 macos26 win11 4k60 1080p 2160p 720p wifi6 wifi7 oauth2 web3 ec2 s3 k8s gpt4 gpt5".split(separator: " ").map(String.init))
private let alphaPrefixDeny: Set<String> = Set("ord sku inv tkt ref case pkg save vip deal off promo sale spring fall summer winter room gate seat ver ios rtx gtx m4 a18 s26 tx id no num ca mu cz aa dl ba lh af nh sq ua".split(separator: " ").map(String.init))
private let urlMarkersBytes: [[UInt8]] = ["http://", "https://", "www.", "?code=", "&code=", "?otp=", "&otp=", "?pin=", "&pin="].map { Array($0.utf8) }

private func hasTrailingUnitTime(_ endCp: Int, _ doc: CanonView, _ hits: UnsafeBufferPointer<LexiconHit>?, _ hitMask: UInt32, _ automaton: ACAutomaton?) -> Bool {
    let cps = doc.cps, n = doc.count
    if endCp >= n || cps[endCp] != 32 { return false }
    var p = endCp + 1, dCnt = 0
    while p < n && dCnt < 4 && doc.classes[p] == ModelConstants.ccDigit { dCnt += 1; p += 1 }
    if dCnt < 1 || dCnt > 3 { return false }
    while p < n && cps[p] == 32 { p += 1 }
    if let hits {
        if (hitMask & (1 << ModelConstants.catUnitTime)) == 0 { return false }
        let p32 = Int32(p)
        for h in hits where h.catId == UInt8(ModelConstants.catUnitTime) && h.startCp == p32 { return true }
        return false
    }
    return automaton.map { hasUnitTimeAt(doc, p, $0) } ?? false
}

private func checkBrandPrefix(_ startCp: Int, _ doc: CanonView) -> String? {
    let cps = doc.cps, classes = doc.classes
    if startCp < 2 || cps[startCp - 1] != 45 { return nil }
    // Fast inline 1-2 char brand lookup without String allocation.
    let c1 = cps[startCp - 2]
    if classes[startCp - 2] != ModelConstants.ccAsciiLetter { return nil }
    if startCp >= 3 && classes[startCp - 3] == ModelConstants.ccAsciiLetter {
        let ps = startCp - 3
        if ps == 0 || (!isWordChar(classes[ps - 1]) && classes[ps - 1] != ModelConstants.ccDigit) {
            let key = (cps[ps] << 8) | c1
            switch key {
            case (102 << 8) | 98: return "Facebook"
            case (105 << 8) | 103: return "Instagram"
            case (119 << 8) | 97: return "WhatsApp"
            case (116 << 8) | 119: return "X"
            default: break
            }
        }
    }
    let ps = startCp - 2
    if c1 == 103 && (ps == 0 || (!isWordChar(classes[ps - 1]) && classes[ps - 1] != ModelConstants.ccDigit)) { return "Google" }
    return nil
}

func isInUrlOrEmailOrMustache(_ startCp: Int, _ endCp: Int, _ doc: CanonView) -> Bool {
    let cps = doc.cps, n = doc.count
    if startCp >= 2 {
        var p = startCp - 1
        let lim = max(0, startCp - 24)
        while p > lim && cps[p] != 32 && cps[p] != 10 && cps[p] != 125 {
            if p > 0 && cps[p] == 123 && cps[p - 1] == 123 { return true }
            p -= 1
        }
    }
    if (startCp > 0 && cps[startCp - 1] == 64) || (endCp < n && cps[endCp] == 64) { return true }
    var p = startCp
    let minP = max(0, startCp - 80)
    while p > minP {
        let b = cps[p - 1]
        if b == 32 || b == 10 || b == 60 || b == 62 || b == 40 || b == 41 || b == 91 || b == 93 || b == 34 || b == 39 { break }
        p -= 1
    }
    if p < startCp {
        // Check for URL markers directly on stack buffer.
        let len = startCp - p
        if len >= 2 {
            var hasDot = false, lastAscii: UInt8 = 0
            return withUnsafeTemporaryAllocation(of: UInt8.self, capacity: len) { buf in
                var cnt = 0
                for k in p..<startCp {
                    let c = cps[k]
                    if c < 128 {
                        let b = UInt8(c)
                        if b == 46 { hasDot = true }
                        lastAscii = b; buf[cnt] = b; cnt += 1
                    }
                }
                if hasDot && lastAscii == 47 { return true }
                if cnt >= 4 {
                    for m in urlMarkersBytes {
                        let ml = m.count
                        if cnt >= ml {
                            let first = m[0], lim = cnt - ml
                            for i in 0...lim where buf[i] == first {
                                var j = 1
                                while j < ml && buf[i + j] == m[j] { j += 1 }
                                if j == ml { return true }
                            }
                        }
                    }
                }
                return false
            }
        }
    }
    return false
}

private func scoreAlphanumericShape(_ doc: CanonView, _ startCp: Int, _ endCp: Int, _ compactLower: String) -> (UInt8, Bool) {
    let cps = doc.cps
    if (startCp > 0 && cps[startCp - 1] == 35) || isInUrlOrEmailOrMustache(startCp, endCp, doc) || techNoiseTokens.contains(compactLower) {
        return (0, true)
    }
    var nDigits = 0, nLetters = 0, transitions = 0, prevIsD = -1, firstDigitIdx = -1, lastLetterIdx = -1
    var hasUpper = false, hasLower = false
    for k in startCp..<endCp {
        let c = cps[k]
        if c == 45 { continue }
        let isD = (c >= 48 && c <= 57) ? 1 : 0
        if isD == 1 { nDigits += 1; if firstDigitIdx < 0 { firstDigitIdx = nDigits + nLetters - 1 } }
        else {
            nLetters += 1; lastLetterIdx = nDigits + nLetters - 1
            if (doc.digitScripts[k] & 0x80) != 0 { hasUpper = true } else { hasLower = true }
        }
        if prevIsD >= 0 && prevIsD != isD { transitions += 1 }
        prevIsD = isD
    }
    if nDigits == 0 || nLetters == 0 { return (0, true) }
    if transitions == 1 && lastLetterIdx < firstDigitIdx {
        let prefix = String(compactLower.prefix(firstDigitIdx))
        if alphaPrefixDeny.contains(prefix) || (prefix == "v" && !hasUpper) { return (0, true) }
        if prefix.utf8.count <= 2 && nDigits >= 3 { return (40, true) }
        if prefix.utf8.count >= 3 { return (30, true) }
    }
    if !hasUpper && transitions <= 1 { return (20, true) }
    if !hasUpper && transitions < 3 { return (50, true) }
    var score = 80 + min(transitions, 5) * 28
    if hasUpper && !hasLower { score += 35 } else if hasUpper && hasLower { score += 10 }
    if nDigits >= 2 && nDigits <= compactLower.utf8.count - 1 { score += 20 }
    return (UInt8(min(255, score)), false)
}

@inline(__always) private func sameSizeGroup(_ classes: UnsafeBufferPointer<UInt8>, _ scripts: UnsafeBufferPointer<UInt8>, _ n: Int, _ start: Int, _ len: Int, _ script0: UInt8) -> Bool {
    let end = start + len
    if end > n { return false }
    for k in start..<end where scripts[k] != script0 { return false }
    return end == n || (classes[end] != ModelConstants.ccDigit && classes[end] != ModelConstants.ccAsciiLetter)
}

private func tryAlphanum(_ doc: CanonView, _ i: Int, _ needRaw: Bool) -> (Candidate?, Int) {
    let cps = doc.cps, classes = doc.classes, scripts = doc.digitScripts, n = doc.count
    if i > 0 {
        let pcc = classes[i - 1], prev = cps[i - 1]
        if isWordChar(pcc) || pcc == ModelConstants.ccDigit || prev == 45 || prev == 95 || prev == 43 || prev == 47 { return (nil, i + 1) }
    }
    var p = i
    while p < n && (classes[p] == ModelConstants.ccAsciiLetter || (classes[p] == ModelConstants.ccDigit && scripts[p] == 1)) { p += 1 }
    let seg1Len = p - i
    var candEnd = p, isGrouped = false
    if (seg1Len == 3 || seg1Len == 4) && p + 1 < n && cps[p] == 45 {
        var q = p + 1
        while q < n && (classes[q] == ModelConstants.ccAsciiLetter || (classes[q] == ModelConstants.ccDigit && scripts[q] == 1)) { q += 1 }
        if (q - (p + 1) == 3 || q - (p + 1) == 4) && !(q < n && cps[q] == 45) { candEnd = q; isGrouped = true }
    }
    var rightOk = true
    if candEnd < n {
        let ncc = classes[candEnd], nc = cps[candEnd]
        if isWordChar(ncc) || ncc == ModelConstants.ccDigit || nc == 95 || nc == 43 || nc == 47 { rightOk = false }
        else if candEnd + 1 < n && nc == 45 && (classes[candEnd + 1] == ModelConstants.ccAsciiLetter || classes[candEnd + 1] == ModelConstants.ccDigit) { rightOk = false }
    }
    if rightOk && (5...8).contains(candEnd - i - (isGrouped ? 1 : 0)) {
        return withUnsafeTemporaryAllocation(of: UInt8.self, capacity: 16) { buf in
            var cnt = 0, hasL = false, hasD = false
            for k in i..<candEnd {
                let c = cps[k]
                if c == 45 { continue }
                let b = UInt8(c)
                if b >= 97 && b <= 122 { hasL = true; buf[cnt] = b; buf[8 + cnt] = b - 32; cnt += 1 }
                else if b >= 48 && b <= 57 { hasD = true; buf[cnt] = b; buf[8 + cnt] = b; cnt += 1 }
            }
            if hasL && hasD {
                let low = String(decoding: UnsafeBufferPointer(start: buf.baseAddress, count: cnt), as: UTF8.self)
                let up = String(decoding: UnsafeBufferPointer(start: buf.baseAddress! + 8, count: cnt), as: UTF8.self)
                let (randScore, isNoise) = scoreAlphanumericShape(doc, i, candEnd, low)
                let u8s = needRaw ? Int(doc.u8Start[i]) : 0, u8e = needRaw ? doc.utf8End(candEnd) : 0
                return (Candidate(
                    code: up, rawCode: needRaw ? doc.sliceUtf8(u8s, u8e) : "",
                    startCp: i, endCp: candEnd, srcStart: needRaw ? Int(doc.srcStart[i]) : 0, srcEnd: needRaw ? doc.sourceEnd(candEnd) : 0,
                    u8Start: u8s, u8End: u8e, isGrouped: isGrouped, isAlphanumeric: true, brandPrefix: nil,
                    alphaRandomness: isNoise ? 0 : randScore, isAlphaNoise: isNoise
                ), candEnd)
            }
            return (nil, max(i + 1, candEnd))
        }
    }
    return (nil, max(i + 1, candEnd))
}

func scanCandidates(
    _ doc: CanonView, lexHits: UnsafeBufferPointer<LexiconHit>?, hitMask: UInt32, allowAlphanumeric: Bool, limit: Int,
    automaton: ACAutomaton? = nil, needRaw: Bool = true
) -> [Candidate] {
    let cps = doc.cps, classes = doc.classes, scripts = doc.digitScripts, n = doc.count
    if n == 0 { return [] }
    var candidates: [Candidate] = []
    var pos = 0

    while pos < n && candidates.count <= limit {
        var d = pos
        while d < n && classes[d] != ModelConstants.ccDigit { d += 1 }
        if d == n { break }

        if allowAlphanumeric && scripts[d] == 1 {
            var segStart = d
            while segStart > pos && classes[segStart - 1] == ModelConstants.ccAsciiLetter { segStart -= 1 }
            var alphaStart = segStart
            if segStart >= 4 && cps[segStart - 1] == 45 {
                var p = segStart - 1
                while p > pos && (classes[p - 1] == ModelConstants.ccAsciiLetter || (classes[p - 1] == ModelConstants.ccDigit && scripts[p - 1] == 1)) { p -= 1 }
                if (segStart - 1) - p == 3 || (segStart - 1) - p == 4 { alphaStart = p }
            }
            if alphaStart < d {
                let (cand, nxt) = tryAlphanum(doc, alphaStart, needRaw)
                if let cand { candidates.append(cand); pos = nxt; continue }
                if segStart < d {
                    var endRun = d + 1
                    while endRun < n && (classes[endRun] == ModelConstants.ccAsciiLetter || (classes[endRun] == ModelConstants.ccDigit && scripts[endRun] == 1)) { endRun += 1 }
                    pos = max(nxt, endRun); continue
                }
            }
        }

        let brandPrefix = checkBrandPrefix(d, doc)
        var leftBad = false
        if d > 0 {
            let pcc = classes[d - 1]
            if pcc == ModelConstants.ccDigit || pcc == ModelConstants.ccAsciiLetter || pcc == ModelConstants.ccLetterCont { leftBad = true }
            else if brandPrefix == nil && d >= 2 && classes[d - 2] == ModelConstants.ccDigit && (isDecimalJoiner(cps[d - 1]) || cps[d - 1] == 32) { leftBad = true }
        }
        if leftBad {
            var p = d
            while p < n && (classes[p] == ModelConstants.ccDigit || classes[p] == ModelConstants.ccAsciiLetter) { p += 1 }
            pos = p; continue
        }

        let script0 = scripts[d]
        var r1End = d, mixed = false
        while r1End < n && classes[r1End] == ModelConstants.ccDigit { if scripts[r1End] != script0 { mixed = true }; r1End += 1 }
        let r1Len = r1End - d
        if mixed { pos = r1End; continue }

        var suffix = r1End
        if (r1Len == 3 || r1Len == 4) && suffix < n && cps[suffix] == 45 {
            suffix += 1; while suffix < n && suffix < r1End + 4 && classes[suffix] == ModelConstants.ccDigit { suffix += 1 }
        }
        if suffix < n && classes[suffix] == ModelConstants.ccAsciiLetter {
            if allowAlphanumeric && script0 == 1 {
                let (cand, nxt) = tryAlphanum(doc, d, needRaw)
                if let cand { candidates.append(cand) }
                pos = nxt
            } else {
                while r1End < n && (classes[r1End] == ModelConstants.ccDigit || classes[r1End] == ModelConstants.ccAsciiLetter) { r1End += 1 }
                pos = r1End
            }
            continue
        }

        var candEnd = (4...8).contains(r1Len) ? r1End : -1
        if (r1Len == 3 || r1Len == 4) && r1End < n && (cps[r1End] == 32 || cps[r1End] == 45) {
            if sameSizeGroup(classes, scripts, n, r1End + 1, r1Len, script0) { candEnd = r1End + 1 + r1Len }
        } else if r1Len == 1 || r1Len == 2 {
            let minimum = r1Len == 1 ? 4 : 3
            var p = r1End, groups = 1
            while groups < 8 / r1Len && p < n && cps[p] == 32 && sameSizeGroup(classes, scripts, n, p + 1, r1Len, script0) {
                if groups >= minimum && hasTrailingUnitTime(p, doc, lexHits, hitMask, automaton) { break }
                p += 1 + r1Len; groups += 1
            }
            if groups >= minimum { candEnd = p }
        }

        if candEnd > d {
            var rightBad = false
            if candEnd < n {
                let ncc = classes[candEnd]
                if ncc == ModelConstants.ccDigit || ncc == ModelConstants.ccAsciiLetter || ncc == ModelConstants.ccLetterCont { rightBad = true }
                else if candEnd + 1 < n && isDecimalJoiner(cps[candEnd]) && classes[candEnd + 1] == ModelConstants.ccDigit { rightBad = true }
                else if candEnd + 1 < n && cps[candEnd] == 32 && classes[candEnd + 1] == ModelConstants.ccDigit && !hasTrailingUnitTime(candEnd, doc, lexHits, hitMask, automaton) { rightBad = true }
            }
            if !rightBad {
                // 4..8 ASCII digits always fit in a Swift SmallString (zero heap allocation!).
                let code = withUnsafeTemporaryAllocation(of: UInt8.self, capacity: 8) { buf in
                    var kLen = 0
                    for k in d..<candEnd where classes[k] == ModelConstants.ccDigit { buf[kLen] = UInt8(cps[k]); kLen += 1 }
                    return String(decoding: UnsafeBufferPointer(start: buf.baseAddress, count: kLen), as: UTF8.self)
                }
                let u8s = needRaw ? Int(doc.u8Start[d]) : 0, u8e = needRaw ? doc.utf8End(candEnd) : 0
                candidates.append(Candidate(
                    code: code, rawCode: needRaw ? doc.sliceUtf8(u8s, u8e) : "",
                    startCp: d, endCp: candEnd, srcStart: needRaw ? Int(doc.srcStart[d]) : 0, srcEnd: needRaw ? doc.sourceEnd(candEnd) : 0,
                    u8Start: u8s, u8End: u8e, isGrouped: candEnd > r1End, isAlphanumeric: false, brandPrefix: brandPrefix,
                    alphaRandomness: 0, isAlphaNoise: false
                ))
                pos = candEnd; continue
            }
        }
        pos = max(d + 1, r1End)
    }
    return candidates
}
