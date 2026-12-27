// Zero-Foundation, zero-allocation UTF-8 Canonicalizer and streaming HTML email tokenizer.

enum StyleBits {
    static let bold: UInt8 = 1, largeFont: UInt8 = 2, centered: UInt8 = 4
    static let inLink: UInt8 = 8, isolatedBlock: UInt8 = 16, codeTag: UInt8 = 32
}

// Non-owning stack-friendly view of canonicalized document buffers.
struct CanonView {
    let cps: UnsafeBufferPointer<UInt32>
    let classes: UnsafeBufferPointer<UInt8>
    let digitScripts: UnsafeBufferPointer<UInt8>
    let srcStart: UnsafeBufferPointer<Int32>
    let u8Start: UnsafeBufferPointer<Int32>
    let prefixWidth: UnsafeBufferPointer<Int32>
    let sourceStyles: UnsafeBufferPointer<UInt8>
    let sourceUtf8: UnsafeBufferPointer<UInt8>
    let count: Int
    let digitCount: Int
    let hasAt: Bool
    let hasHash: Bool
    let unitWidth: Bool

    @inline(__always) func sourceEnd(_ endCp: Int) -> Int { Int(srcStart[endCp - 1]) + 1 }
    @inline(__always) func utf8End(_ endCp: Int) -> Int {
        let off = Int(u8Start[endCp - 1])
        let b = sourceUtf8[off]
        return off + (b < 0x80 ? 1 : b < 0xE0 ? 2 : b < 0xF0 ? 3 : 4)
    }
    @inline(__always) func style(at index: Int) -> UInt8 {
        sourceStyles.isEmpty ? 0 : sourceStyles[Int(srcStart[index])]
    }
    @inline(__always) func inLink(_ start: Int, _ end: Int) -> Bool {
        if sourceStyles.isEmpty { return false }
        for i in start..<end where (sourceStyles[Int(srcStart[i])] & StyleBits.inLink) != 0 { return true }
        return false
    }
    @inline(__always) func sliceUtf8(_ s: Int, _ e: Int) -> String {
        guard s >= 0 && e >= s && e <= sourceUtf8.count else { return "" }
        return String(decoding: sourceUtf8[s..<e], as: UTF8.self)
    }
    @inline(__always) func sourceScalarAt(_ canonIdx: Int) -> UInt32 {
        decodeUtf8Scalar(sourceUtf8, Int(u8Start[canonIdx])).0
    }
}

@inline(__always) func decodeUtf8Scalar(_ buf: UnsafeBufferPointer<UInt8>, _ i: Int) -> (UInt32, Int) {
    let b0 = buf[i]
    if b0 < 0x80 { return (UInt32(b0), 1) }
    if b0 < 0xE0 { return ((UInt32(b0 & 0x1F) << 6) | UInt32(buf[i + 1] & 0x3F), 2) }
    if b0 < 0xF0 { return ((UInt32(b0 & 0x0F) << 12) | (UInt32(buf[i + 1] & 0x3F) << 6) | UInt32(buf[i + 2] & 0x3F), 3) }
    return ((UInt32(b0 & 0x07) << 18) | (UInt32(buf[i + 1] & 0x3F) << 12) | (UInt32(buf[i + 2] & 0x3F) << 6) | UInt32(buf[i + 3] & 0x3F), 4)
}

func withCanonicalized<R>(
    utf8: UnsafeBufferPointer<UInt8>,
    cann: CannTables,
    styles: UnsafeBufferPointer<UInt8> = UnsafeBufferPointer(start: nil, count: 0),
    codeOnly: Bool = false,
    _ body: (CanonView) -> R
) -> R {
    let cap = utf8.count, trackSrc = !codeOnly
    return withUnsafeTemporaryAllocation(of: UInt32.self, capacity: max(1, cap)) { cpsBuf in
        withUnsafeTemporaryAllocation(of: UInt8.self, capacity: max(1, cap)) { clsBuf in
            withUnsafeTemporaryAllocation(of: UInt8.self, capacity: max(1, cap)) { scrBuf in
                withUnsafeTemporaryAllocation(of: Int32.self, capacity: trackSrc ? max(1, cap) : 0) { srcBuf in
                    withUnsafeTemporaryAllocation(of: Int32.self, capacity: trackSrc ? max(1, cap) : 0) { u8Buf in
                        withUnsafeTemporaryAllocation(of: Int32.self, capacity: cap + 1) { pwBuf in
                            let pOff = cann.pageOff, pData = cann.pageData, simple = cann.asciiSimple
                            var len = 0, cpIdx = 0, digitCount = 0, hasAt = false, hasHash = false, unitWidth = true
                            pOff.withUnsafeBufferPointer { offPtr in
                                pData.withUnsafeBufferPointer { dataPtr in
                                    let uPtr = utf8.baseAddress, dPtr = dataPtr.baseAddress!, oPtr = offPtr.baseAddress!
                                    let cPtr = cpsBuf.baseAddress!, clPtr = clsBuf.baseAddress!, scPtr = scrBuf.baseAddress!
                                    let sPtr = srcBuf.baseAddress, bPtr = u8Buf.baseAddress, wPtr = pwBuf.baseAddress!
                                    var i = 0
                                    while i < cap {
                                        let start = i
                                        let b0 = uPtr![i]
                                        // Ultra-hot branchless printable ASCII fast path.
                                        if simple && b0 >= 33 && b0 <= 126 {
                                            let e = dPtr[Int(b0)]
                                            let folded = e & 0x7F
                                            let script = UInt8((e >> 8) & 0x7F)
                                            if script != 0 { digitCount += 1 }
                                            else if folded == 64 { hasAt = true }
                                            else if folded == 35 { hasHash = true }
                                            cPtr[len] = folded; clPtr[len] = UInt8((e >> 21) & 15)
                                            scPtr[len] = script | UInt8((e >> 22) & 0x80)
                                            if trackSrc { sPtr![len] = Int32(cpIdx); bPtr![len] = Int32(start) }
                                            if !unitWidth { wPtr[len + 1] = wPtr[len] &+ 1 }
                                            len += 1; i += 1; cpIdx += 1
                                            continue
                                        }
                                        let (cp, step) = decodeUtf8Scalar(utf8, i)
                                        i += step
                                        let e = cp < 128 ? dPtr[Int(cp)] : dPtr[Int(oPtr[Int(cp >> 8)]) | Int(cp & 255)]
                                        let cc = UInt8((e >> 21) & 15)
                                        if cc == UInt8(CannTables.dropCC) { cpIdx += 1; continue }
                                        if (e & CannTables.isCR) != 0 && i < cap && uPtr![i] == 10 { cpIdx += 1; continue }
                                        if cc == ModelConstants.ccSpace {
                                            if len == 0 || clPtr[len - 1] == ModelConstants.ccSpace || clPtr[len - 1] == ModelConstants.ccNewline { cpIdx += 1; continue }
                                            cPtr[len] = 32; clPtr[len] = ModelConstants.ccSpace; scPtr[len] = 0
                                            if trackSrc { sPtr![len] = Int32(cpIdx); bPtr![len] = Int32(start) }
                                            if !unitWidth { wPtr[len + 1] = wPtr[len] &+ 1 }
                                            len += 1; cpIdx += 1; continue
                                        }
                                        if cc == ModelConstants.ccNewline && (e & CannTables.asciiNL) != 0 {
                                            if len > 0 && clPtr[len - 1] == ModelConstants.ccSpace { len -= 1 }
                                            if len == 0 { cpIdx += 1; continue }
                                        }
                                        let folded: UInt32, script: UInt8, width: Int32
                                        if cc == ModelConstants.ccDigit {
                                            folded = e & 0xFF; script = UInt8((e >> 8) & 0x7F); width = 1; digitCount += 1
                                        } else {
                                            let fRaw = e & 0x1F_FFFF
                                            folded = fRaw == 0 ? cp : fRaw
                                            script = UInt8((e >> 22) & 0x80)
                                            width = Int32((e >> 25) & 3)
                                            if width != 1 && unitWidth {
                                                unitWidth = false
                                                for k in 0...len { wPtr[k] = Int32(k) }
                                            }
                                            if folded == 64 { hasAt = true } else if folded == 35 { hasHash = true }
                                        }
                                        cPtr[len] = folded; clPtr[len] = cc; scPtr[len] = script
                                        if trackSrc { sPtr![len] = Int32(cpIdx); bPtr![len] = Int32(start) }
                                        if !unitWidth { wPtr[len + 1] = wPtr[len] &+ width }
                                        len += 1; cpIdx += 1
                                    }
                                    while len > 0 && (clPtr[len - 1] == ModelConstants.ccSpace || clPtr[len - 1] == ModelConstants.ccNewline) { len -= 1 }
                                }
                            }
                            let view = CanonView(
                                cps: UnsafeBufferPointer(start: cpsBuf.baseAddress, count: len),
                                classes: UnsafeBufferPointer(start: clsBuf.baseAddress, count: len),
                                digitScripts: UnsafeBufferPointer(start: scrBuf.baseAddress, count: len),
                                srcStart: UnsafeBufferPointer(start: srcBuf.baseAddress, count: trackSrc ? len : 0),
                                u8Start: UnsafeBufferPointer(start: u8Buf.baseAddress, count: trackSrc ? len : 0),
                                prefixWidth: UnsafeBufferPointer(start: pwBuf.baseAddress, count: unitWidth ? 0 : len + 1),
                                sourceStyles: styles, sourceUtf8: utf8,
                                count: len, digitCount: digitCount, hasAt: hasAt, hasHash: hasHash, unitWidth: unitWidth
                            )
                            return body(view)
                        }
                    }
                }
            }
        }
    }
}

// ---- Streaming HTML Tokenizer (Zero-Foundation, Zero-Regex) ----

private let htmlNamedEntities: [String: String] = [
    "amp": "&", "lt": "<", "gt": ">", "quot": "\"", "apos": "'", "nbsp": " ", "ensp": " ", "emsp": " ", "thinsp": " ",
    "ndash": "-", "mdash": "-", "minus": "-", "copy": "\u{00A9}", "reg": "\u{00AE}", "trade": "\u{2122}",
    "euro": "\u{20AC}", "pound": "\u{00A3}", "yen": "\u{00A5}", "hellip": "...", "auml": "\u{00E4}", "ouml": "\u{00F6}",
    "uuml": "\u{00FC}", "Auml": "\u{00C4}", "Ouml": "\u{00D6}", "Uuml": "\u{00DC}", "szlig": "\u{00DF}",
    "eacute": "\u{00E9}", "egrave": "\u{00E8}", "ecirc": "\u{00EA}", "aacute": "\u{00E1}", "agrave": "\u{00E0}",
    "acirc": "\u{00E2}", "atilde": "\u{00E3}", "Atilde": "\u{00C3}", "oacute": "\u{00F3}", "ograve": "\u{00F2}",
    "ocirc": "\u{00F4}", "otilde": "\u{00F5}", "Otilde": "\u{00D5}", "uacute": "\u{00FA}", "ugrave": "\u{00F9}",
    "ucirc": "\u{00FB}", "iacute": "\u{00ED}", "igrave": "\u{00EC}", "icirc": "\u{00EE}", "yacute": "\u{00FD}",
    "oslash": "\u{00F8}", "aring": "\u{00E5}", "ntilde": "\u{00F1}", "ccedil": "\u{00E7}", "Eacute": "\u{00C9}",
]
private let htmlBlockTags: Set<String> = Set("p div br tr td th li ul ol h1 h2 h3 h4 h5 h6 section article header footer table blockquote pre hr".split(separator: " ").map(String.init))
private let htmlVoidTags: Set<String> = Set("area base br col embed hr img input link meta param source track wbr".split(separator: " ").map(String.init))
private let htmlSkipTags: Set<String> = ["script", "style", "head", "title", "noscript"]

func asciiLowerString(_ s: String) -> String {
    var out = [UInt8](); out.reserveCapacity(s.utf8.count)
    for b in s.utf8 { out.append((b >= 65 && b <= 90) ? (b + 32) : b) }
    return String(decoding: out, as: UTF8.self)
}

@inline(__always) func bytesContains(_ hb: [UInt8], _ nb: [UInt8]) -> Bool {
    let nLen = nb.count, hLen = hb.count
    if nLen == 0 { return true }
    if hLen < nLen { return false }
    let first = nb[0], limit = hLen - nLen
    var i = 0
    while i <= limit {
        if hb[i] == first {
            var j = 1
            while j < nLen && hb[i + j] == nb[j] { j += 1 }
            if j == nLen { return true }
        }
        i += 1
    }
    return false
}

func asciiContains(_ haystack: String, _ needle: String) -> Bool { bytesContains(Array(haystack.utf8), Array(needle.utf8)) }

private func parseStyleAttr(_ attrsLower: String) -> UInt8 {
    let ab = Array(attrsLower.utf8)
    var bits: UInt8 = 0
    for k in ["font-weight:bold", "font-weight: bold", "font-weight:700", "font-weight: 700", "font-weight:600", "font-weight: 600"] {
        if bytesContains(ab, Array(k.utf8)) { bits |= StyleBits.bold; break }
    }
    for k in ["text-align:center", "text-align: center", "align=\"center\"", "align='center'", "align=center"] {
        if bytesContains(ab, Array(k.utf8)) { bits |= StyleBits.centered; break }
    }
    let key = Array("font-size:".utf8)
    if ab.count >= key.count {
        for i in 0...(ab.count - key.count) {
            var ok = true
            for j in 0..<key.count { if ab[i + j] != key[j] { ok = false; break } }
            if ok {
                var p = i + key.count, num = 0
                while p < ab.count && ab[p] == 32 { p += 1 }
                while num < 20 && p < ab.count && ab[p] >= 48 && ab[p] <= 57 { num = num * 10 + Int(ab[p] - 48); p += 1 }
                if num >= 20 { bits |= StyleBits.largeFont }
                break
            }
        }
    }
    return bits
}

private func trimASCIIBytes(_ b: ArraySlice<UInt8>) -> String {
    var l = b.startIndex, r = b.endIndex
    while l < r && (b[l] == 32 || b[l] == 9 || b[l] == 10 || b[l] == 13) { l += 1 }
    while r > l && (b[r - 1] == 32 || b[r - 1] == 9 || b[r - 1] == 10 || b[r - 1] == 13) { r -= 1 }
    return String(decoding: b[l..<r], as: UTF8.self)
}

private func decodeEntity(_ entity: String) -> String? {
    guard entity.hasPrefix("#") else { return htmlNamedEntities[entity] }
    let hex = entity.hasPrefix("#x") || entity.hasPrefix("#X")
    let digits = entity.dropFirst(hex ? 2 : 1)
    guard digits.first != "+", let value = UInt32(digits, radix: hex ? 16 : 10), value > 0, let scalar = Unicode.Scalar(value) else { return nil }
    return String(scalar)
}

func streamHtmlToText(_ html: String) -> ([UInt8], [UInt8])? {
    let limit = 16_384
    let bytes = Array(html.utf8), n = bytes.count
    var outUtf8: [UInt8] = [], outStyles: [UInt8] = []
    outUtf8.reserveCapacity(min(n / 2 + 16, limit))
    outStyles.reserveCapacity(min(n / 2 + 16, limit))
    var stylesByTag: [String: [UInt8]] = [:], counts = [Int](repeating: 0, count: 6)
    var curStyle: UInt8 = 0, skipTag: String?, i = 0, scalarCount = 0

    func appendScalar(_ bSlice: ArraySlice<UInt8>, _ st: UInt8) {
        outUtf8.append(contentsOf: bSlice); outStyles.append(st); scalarCount += 1
    }

    while i < n && scalarCount <= limit {
        let b = bytes[i]
        if b == 60 { // '<'
            if i + 3 < n && bytes[i + 1] == 33 && bytes[i + 2] == 45 && bytes[i + 3] == 45 {
                var k = i + 4
                while k + 2 < n && !(bytes[k] == 45 && bytes[k + 1] == 45 && bytes[k + 2] == 62) { k += 1 }
                i = k + 2 < n ? k + 3 : n; continue
            }
            if skipTag != nil && (i + 1 == n || bytes[i + 1] != 47) { i += 1; continue }
            var gt = -1, quote: UInt8 = 0
            for k in (i + 1)..<n {
                let c = bytes[k]
                if quote != 0 { if c == quote { quote = 0 } }
                else if c == 62 { gt = k; break }
                else if c == 39 || c == 34 { quote = c }
            }
            if gt < 0 { break }
            let tagRaw = trimASCIIBytes(bytes[(i + 1)..<gt])
            i = gt + 1
            if tagRaw.isEmpty { continue }
            let firstB = tagRaw.utf8.first!
            if firstB == 33 || firstB == 63 { continue }
            let isClose = firstB == 47
            var tbBytes = Array((isClose ? tagRaw.dropFirst() : tagRaw[...]).utf8)
            var tb = trimASCIIBytes(tbBytes[...])
            let isSelf = tb.utf8.last == 47
            if isSelf { tbBytes = Array(tb.utf8.dropLast()); tb = trimASCIIBytes(tbBytes[...]) }
            let tbU = Array(tb.utf8)
            var sp = 0
            while sp < tbU.count && tbU[sp] != 32 && tbU[sp] != 9 && tbU[sp] != 13 && tbU[sp] != 10 && tbU[sp] != 47 { sp += 1 }
            let tagName = asciiLowerString(String(decoding: tbU[0..<sp], as: UTF8.self))
            if let sk = skipTag { if isClose && tagName == sk { skipTag = nil }; continue }
            if !isClose && htmlSkipTags.contains(tagName) { if !isSelf { skipTag = tagName }; continue }
            if htmlBlockTags.contains(tagName) && scalarCount > 0 && outUtf8.last != 10 {
                outUtf8.append(10); outStyles.append(0); scalarCount += 1
            }
            var bits: UInt8
            if isClose { guard let prev = stylesByTag[tagName]?.popLast() else { continue }; bits = prev }
            else if !isSelf && !htmlVoidTags.contains(tagName) {
                bits = sp < tbU.count ? parseStyleAttr(asciiLowerString(String(decoding: tbU[sp...], as: UTF8.self))) : 0
                if tagName == "b" || tagName == "strong" { bits |= StyleBits.bold }
                else if tagName == "h1" || tagName == "h2" || tagName == "h3" { bits |= StyleBits.bold | StyleBits.largeFont }
                else if tagName == "a" { bits |= StyleBits.inLink }
                else if tagName == "code" || tagName == "kbd" || tagName == "pre" { bits |= StyleBits.codeTag }
                if bits != 0 || stylesByTag[tagName]?.isEmpty == false { stylesByTag[tagName, default: []].append(bits) }
            } else { continue }
            while bits != 0 {
                let pos = bits.trailingZeroBitCount, bit: UInt8 = 1 << pos
                counts[pos] += isClose ? -1 : 1
                curStyle = counts[pos] > 0 ? (curStyle | bit) : (curStyle & ~bit)
                bits ^= bit
            }
            continue
        }
        if skipTag != nil { i += 1; continue }
        if b == 38 {
            var semi = i + 1
            let lim = min(n, i + 12)
            while semi < lim && bytes[semi] != 59 { semi += 1 }
            if semi > i + 1 && semi < lim, let dec = decodeEntity(String(decoding: bytes[(i + 1)..<semi], as: UTF8.self)) {
                let du = Array(dec.utf8)
                var k = 0
                while k < du.count {
                    let sLen = du[k] < 0x80 ? 1 : du[k] < 0xE0 ? 2 : du[k] < 0xF0 ? 3 : 4
                    appendScalar(du[k..<(k + sLen)], curStyle); k += sLen
                }
                i = semi + 1; continue
            }
        }
        let sLen = b < 0x80 ? 1 : b < 0xE0 ? 2 : b < 0xF0 ? 3 : 4
        appendScalar(bytes[i..<min(n, i + sLen)], curStyle)
        i += sLen
    }

    guard scalarCount <= limit else { return nil }
    // Mark short isolated single-line tokens (4..12 non-ws scalars).
    var u = 0, scIdx = 0
    while scIdx < scalarCount {
        let lineScStart = scIdx, lineUStart = u
        var nonWs = 0
        while scIdx < scalarCount && outUtf8[u] != 10 {
            let b = outUtf8[u]
            if b != 32 && b != 9 && b != 13 { nonWs += 1 }
            u += b < 0x80 ? 1 : b < 0xE0 ? 2 : b < 0xF0 ? 3 : 4
            scIdx += 1
        }
        if nonWs >= 4 && nonWs <= 12 {
            var ku = lineUStart
            for ks in lineScStart..<scIdx {
                let b = outUtf8[ku]
                if b != 32 && b != 9 && b != 13 { outStyles[ks] |= StyleBits.isolatedBlock }
                ku += b < 0x80 ? 1 : b < 0xE0 ? 2 : b < 0xF0 ? 3 : 4
            }
        }
        if scIdx < scalarCount { u += 1; scIdx += 1 }
    }
    return (outUtf8, outStyles)
}
