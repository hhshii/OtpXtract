// Zero-Foundation stateless 1 -> 0/1 Canonicalizer and streaming HTML email tokenizer.

enum StyleBits {
    static let bold: UInt8 = 1 << 0
    static let largeFont: UInt8 = 1 << 1
    static let centered: UInt8 = 1 << 2
    static let inLink: UInt8 = 1 << 3
    static let isolatedBlock: UInt8 = 1 << 4
    static let codeTag: UInt8 = 1 << 5
}

struct CanonDoc: Sendable {
    let cps: [UInt32]
    let classes: [UInt8]
    let digitScripts: [UInt8]
    let srcStart: [Int]       // Source Unicode scalar index
    let sourceStyles: [UInt8]?
    let prefixWidth: [Int]
    let sourceScalars: [Unicode.Scalar]
    let digitCount: Int
    let hasAt: Bool
    let hasHash: Bool

    // Every emitted scalar comes from exactly one source scalar.
    func sourceEnd(_ endCp: Int) -> Int { srcStart[endCp - 1] + 1 }
    func style(at index: Int) -> UInt8 { sourceStyles?[srcStart[index]] ?? 0 }

    func inLink(_ start: Int, _ end: Int) -> Bool {
        sourceStyles != nil && (start..<end).contains { style(at: $0) & StyleBits.inLink != 0 }
    }

    func sliceSource(_ s: Int, _ e: Int) -> String {
        guard s >= 0 && e >= s && e <= sourceScalars.count else { return "" }
        var sv = String.UnicodeScalarView()
        sv.reserveCapacity(e - s)
        for i in s..<e { sv.append(sourceScalars[i]) }
        return String(sv)
    }
}

func canonicalize(_ scalars: [Unicode.Scalar], cann: CannTables, perScalarStyles: [UInt8]? = nil) -> CanonDoc {
    let n = scalars.count
    var cps: [UInt32] = []
    var classes: [UInt8] = []
    var digitScripts: [UInt8] = []
    var srcStart: [Int] = []
    var prefixWidth = [0]
    cps.reserveCapacity(n)
    classes.reserveCapacity(n)
    digitScripts.reserveCapacity(n)
    srcStart.reserveCapacity(n)
    prefixWidth.reserveCapacity(n + 1)

    func removeWhitespace() {
        cps.removeLast()
        classes.removeLast()
        digitScripts.removeLast()
        srcStart.removeLast()
        prefixWidth.removeLast()
    }

    var digitCount = 0
    var hasAt = false
    var hasHash = false
    for i in scalars.indices {
        let cp = scalars[i].value
        let entry = cann.entry(cp)
        if cp == 13 {
            if i + 1 < n && scalars[i + 1] == "\n" { continue }
        } else if entry & CannTables.drop != 0 { continue }
        var folded = cp, cw = entry & 255
        var script: UInt8 = 0
        if cp == 13 || cp == 10 {
            folded = 10
            cw = (UInt32(ModelConstants.ccNewline) << 2) | 1
        } else if entry & CannTables.digit != 0 {
            script = UInt8((entry >> 16) & 255)
            folded = (entry >> 8) & 255
            cw = (UInt32(ModelConstants.ccDigit) << 2) | 1
        } else if cp == 9 || cp == 32 || cp == 0xA0 || cp == 0x1680 || (0x2000...0x200A).contains(cp) ||
                    cp == 0x202F || cp == 0x205F || cp == 0x3000 {
            cw = (UInt32(ModelConstants.ccSpace) << 2) | 1
        } else if entry >= 256 {
            folded = (entry >> 8) - 1
            cw = cann.entry(folded) & 255
        }
        let cc = UInt8(cw >> 2)
        var width = cw & 3
        if cc == ModelConstants.ccSpace {
            if classes.isEmpty || classes.last == ModelConstants.ccSpace || classes.last == ModelConstants.ccNewline { continue }
            folded = 32
            width = 1
        } else if cc == ModelConstants.ccNewline && cp < 128 {
            if classes.last == ModelConstants.ccSpace { removeWhitespace() }
            if classes.isEmpty { continue }
        }
        if script != 0 { digitCount += 1 }
        if folded == 64 { hasAt = true }
        if folded == 35 { hasHash = true }
        prefixWidth.append(prefixWidth[cps.count] + Int(width))
        cps.append(folded)
        classes.append(cc)
        digitScripts.append(script)
        srcStart.append(i)
    }
    while classes.last == ModelConstants.ccSpace || classes.last == ModelConstants.ccNewline {
        removeWhitespace()
    }
    return CanonDoc(
        cps: cps, classes: classes, digitScripts: digitScripts, srcStart: srcStart,
        sourceStyles: perScalarStyles, prefixWidth: prefixWidth,
        sourceScalars: scalars, digitCount: digitCount, hasAt: hasAt, hasHash: hasHash
    )
}

// ---- Streaming HTML Tokenizer (Zero-Foundation, Zero-Regex) ----

private let htmlNamedEntities: [String: String] = [
    "amp": "&", "lt": "<", "gt": ">", "quot": "\"", "apos": "'",
    "nbsp": " ", "ensp": " ", "emsp": " ", "thinsp": " ",
    "ndash": "-", "mdash": "-", "minus": "-",
    "copy": "\u{00A9}", "reg": "\u{00AE}", "trade": "\u{2122}",
    "euro": "\u{20AC}", "pound": "\u{00A3}", "yen": "\u{00A5}", "hellip": "...",
    "auml": "\u{00E4}", "ouml": "\u{00F6}", "uuml": "\u{00FC}",
    "Auml": "\u{00C4}", "Ouml": "\u{00D6}", "Uuml": "\u{00DC}", "szlig": "\u{00DF}",
    "eacute": "\u{00E9}", "egrave": "\u{00E8}", "ecirc": "\u{00EA}",
    "aacute": "\u{00E1}", "agrave": "\u{00E0}", "acirc": "\u{00E2}", "atilde": "\u{00E3}", "Atilde": "\u{00C3}",
    "oacute": "\u{00F3}", "ograve": "\u{00F2}", "ocirc": "\u{00F4}", "otilde": "\u{00F5}", "Otilde": "\u{00D5}",
    "uacute": "\u{00FA}", "ugrave": "\u{00F9}", "ucirc": "\u{00FB}", "iacute": "\u{00ED}", "igrave": "\u{00EC}",
    "icirc": "\u{00EE}", "yacute": "\u{00FD}", "oslash": "\u{00F8}", "aring": "\u{00E5}", "ntilde": "\u{00F1}",
    "ccedil": "\u{00E7}", "Eacute": "\u{00C9}",
]

private let htmlBlockTags: Set<String> = [
    "p", "div", "br", "tr", "td", "th", "li", "ul", "ol",
    "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
    "header", "footer", "table", "blockquote", "pre", "hr",
]

func asciiLowerString(_ s: String) -> String {
    var out = [UInt8]()
    out.reserveCapacity(s.utf8.count)
    for b in s.utf8 {
        out.append((b >= 65 && b <= 90) ? (b + 32) : b)
    }
    return String(decoding: out, as: UTF8.self)
}

@inline(__always) func bytesContains(_ hb: [UInt8], _ nb: [UInt8]) -> Bool {
    let nLen = nb.count
    if nLen == 0 { return true }
    let hLen = hb.count
    if hLen < nLen { return false }
    let first = nb[0]
    let limit = hLen - nLen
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

func asciiContains(_ haystack: String, _ needle: String) -> Bool {
    bytesContains(Array(haystack.utf8), Array(needle.utf8))
}

private func findASCII(_ hay: [Unicode.Scalar], from start: Int, needle: [UInt32], limit: Int? = nil) -> Int {
    let end = min(hay.count, limit ?? hay.count)
    let nLen = needle.count
    if nLen == 0 || end - start < nLen { return -1 }
    let maxI = end - nLen
    var i = start
    while i <= maxI {
        var ok = true
        for j in 0..<nLen {
            if hay[i + j].value != needle[j] { ok = false; break }
        }
        if ok { return i }
        i += 1
    }
    return -1
}

private func parseStyleAttr(_ attrsLower: String) -> UInt8 {
    var bits: UInt8 = 0
    if asciiContains(attrsLower, "font-weight:bold") || asciiContains(attrsLower, "font-weight: bold") ||
        asciiContains(attrsLower, "font-weight:700") || asciiContains(attrsLower, "font-weight: 700") ||
        asciiContains(attrsLower, "font-weight:600") || asciiContains(attrsLower, "font-weight: 600") {
        bits |= StyleBits.bold
    }
    if asciiContains(attrsLower, "text-align:center") || asciiContains(attrsLower, "text-align: center") ||
        asciiContains(attrsLower, "align=\"center\"") || asciiContains(attrsLower, "align='center'") ||
        asciiContains(attrsLower, "align=center") {
        bits |= StyleBits.centered
    }
    let ab = Array(attrsLower.utf8)
    let key: [UInt8] = Array("font-size:".utf8)
    if ab.count >= key.count {
        for i in 0...(ab.count - key.count) {
            var ok = true
            for j in 0..<key.count { if ab[i + j] != key[j] { ok = false; break } }
            if ok {
                var p = i + key.count
                while p < ab.count && ab[p] == 32 { p += 1 }
                var num = 0
                while num < 20 && p < ab.count && ab[p] >= 48 && ab[p] <= 57 {
                    num = num * 10 + Int(ab[p] - 48)
                    p += 1
                }
                if num >= 20 { bits |= StyleBits.largeFont }
                break
            }
        }
    }
    return bits
}

private func trimASCIIWS(_ s: String) -> String {
    let sc = Array(s.unicodeScalars)
    var a = 0, b = sc.count
    while a < b && (sc[a].value == 32 || sc[a].value == 9 || sc[a].value == 10 || sc[a].value == 13) { a += 1 }
    while b > a && (sc[b - 1].value == 32 || sc[b - 1].value == 9 || sc[b - 1].value == 10 || sc[b - 1].value == 13) { b -= 1 }
    var sv = String.UnicodeScalarView()
    for i in a..<b { sv.append(sc[i]) }
    return String(sv)
}

private let htmlVoidTags: Set<String> = [
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"
]

private func tagEnd(_ scalars: [Unicode.Scalar], from start: Int) -> Int? {
    var quote: Unicode.Scalar?
    for i in start..<scalars.count {
        let c = scalars[i]
        if quote != nil {
            if quote == c { quote = nil }
        } else if c == ">" {
            return i
        } else if c == "'" || c == "\"" {
            quote = c
        }
    }
    return nil
}

private func decodeEntity(_ entity: String) -> String? {
    guard entity.hasPrefix("#") else { return htmlNamedEntities[entity] }
    let hex = entity.hasPrefix("#x") || entity.hasPrefix("#X")
    let digits = entity.dropFirst(hex ? 2 : 1)
    guard digits.first != "+", let value = UInt32(digits, radix: hex ? 16 : 10),
          value > 0, let scalar = Unicode.Scalar(value) else { return nil }
    return String(scalar)
}

func streamHtmlToText(_ html: String) -> ([Unicode.Scalar], [UInt8])? {
    let limit = 16_384
    let sc = Array(html.unicodeScalars)
    let n = sc.count
    var outScalars: [Unicode.Scalar] = []
    var outStyles: [UInt8] = []
    outScalars.reserveCapacity(min(n / 2 + 16, limit))
    outStyles.reserveCapacity(min(n / 2 + 16, limit))

    // Per-tag stacks and flag counts allow overlapping styles and crossed close tags.
    var stylesByTag: [String: [UInt8]] = [:]
    var counts = [Int](repeating: 0, count: 6)
    var curStyle: UInt8 = 0
    var skipTag: String?

    var i = 0
    while i < n && outScalars.count <= limit {
        let v = sc[i].value
        if v == 60 { // '<'
            if i + 3 < n && sc[i + 1].value == 33 && sc[i + 2].value == 45 && sc[i + 3].value == 45 {
                let endC = findASCII(sc, from: i + 4, needle: [45, 45, 62])
                i = endC < 0 ? n : endC + 3
                continue
            }
            if skipTag != nil && (i + 1 == n || sc[i + 1] != "/") { i += 1; continue }
            guard let gt = tagEnd(sc, from: i + 1) else { break }
            var rawView = String.UnicodeScalarView()
            for k in (i + 1)..<gt { rawView.append(sc[k]) }
            let tagRaw = trimASCIIWS(String(rawView))
            i = gt + 1
            if tagRaw.isEmpty { continue }
            let firstB = tagRaw.utf8.first!
            if firstB == 33 || firstB == 63 { continue }

            let isClose = firstB == 47 // '/'
            var tagBody = isClose ? trimASCIIWS(String(tagRaw.unicodeScalars.dropFirst())) : tagRaw
            let isSelfClose = tagBody.utf8.last == 47
            if isSelfClose { tagBody = trimASCIIWS(String(tagBody.unicodeScalars.dropLast())) }

            let tbSc = Array(tagBody.unicodeScalars)
            var sp = 0
            while sp < tbSc.count {
                let tv = tbSc[sp].value
                if tv == 32 || tv == 9 || tv == 13 || tv == 10 || tv == 47 { break }
                sp += 1
            }
            var tnView = String.UnicodeScalarView(); for k in 0..<sp { tnView.append(tbSc[k]) }
            let tagName = asciiLowerString(String(tnView))

            if let sk = skipTag {
                if isClose && tagName == sk { skipTag = nil }
                continue
            }
            if !isClose && (tagName == "script" || tagName == "style" || tagName == "head" || tagName == "title" || tagName == "noscript") {
                if !isSelfClose { skipTag = tagName }
                continue
            }

            if htmlBlockTags.contains(tagName) {
                if !outScalars.isEmpty && outScalars[outScalars.count - 1].value != 10 {
                    outScalars.append(Unicode.Scalar(10)!)
                    outStyles.append(0)
                }
            }

            var bits: UInt8
            if isClose {
                guard let previous = stylesByTag[tagName]?.popLast() else { continue }
                bits = previous
            } else if !isSelfClose && !htmlVoidTags.contains(tagName) {
                let attrs = String(String.UnicodeScalarView(tbSc[sp...]))
                bits = attrs.isEmpty ? 0 : parseStyleAttr(asciiLowerString(attrs))
                if tagName == "b" || tagName == "strong" { bits |= StyleBits.bold }
                else if tagName == "h1" || tagName == "h2" || tagName == "h3" { bits |= StyleBits.bold | StyleBits.largeFont }
                else if tagName == "a" { bits |= StyleBits.inLink }
                else if tagName == "code" || tagName == "kbd" || tagName == "pre" { bits |= StyleBits.codeTag }
                if bits != 0 || stylesByTag[tagName]?.isEmpty == false {
                    stylesByTag[tagName, default: []].append(bits)
                }
            } else {
                continue
            }
            while bits != 0 {
                let pos = bits.trailingZeroBitCount
                let bit: UInt8 = 1 << pos
                counts[pos] += isClose ? -1 : 1
                if counts[pos] > 0 { curStyle |= bit } else { curStyle &= ~bit }
                bits ^= bit
            }
            continue
        }

        if skipTag != nil { i += 1; continue }

        if v == 38 { // '&'
            let semi = findASCII(sc, from: i + 1, needle: [59], limit: min(n, i + 12))
            if semi > i + 1 {
                var ev = String.UnicodeScalarView()
                for k in (i + 1)..<semi { ev.append(sc[k]) }
                if let dec = decodeEntity(String(ev)) {
                    for dsc in dec.unicodeScalars {
                        outScalars.append(dsc)
                        outStyles.append(curStyle)
                    }
                    i = semi + 1
                    continue
                }
            }
        }

        outScalars.append(sc[i])
        outStyles.append(curStyle)
        i += 1
    }

    guard outScalars.count <= limit else { return nil }
    // Mark short isolated single-line tokens (4..12 non-ws scalars)
    var lineStart = 0
    let total = outScalars.count
    while lineStart < total {
        var lineEnd = lineStart
        while lineEnd < total && outScalars[lineEnd].value != 10 { lineEnd += 1 }
        var nonWs = 0
        for k in lineStart..<lineEnd {
            let cv = outScalars[k].value
            if cv != 32 && cv != 9 && cv != 13 { nonWs += 1 }
        }
        if nonWs >= 4 && nonWs <= 12 {
            for k in lineStart..<lineEnd {
                let cv = outScalars[k].value
                if cv != 32 && cv != 9 && cv != 13 { outStyles[k] |= StyleBits.isolatedBlock }
            }
        }
        lineStart = lineEnd + 1
    }

    return (outScalars, outStyles)
}
