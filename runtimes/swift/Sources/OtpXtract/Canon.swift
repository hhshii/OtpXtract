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
    let widths: [UInt8]
    let digitScripts: [UInt8]
    let srcStart: [Int]       // Source Unicode scalar index
    let srcEnd: [Int]
    let rawUpper: [Bool]
    let styleBits: [UInt8]
    let prefixWidth: [Int]
    let sourceScalars: [Unicode.Scalar]
    let digitCount: Int
    let hasAt: Bool
    let hasHash: Bool

    func sliceSource(_ s: Int, _ e: Int) -> String {
        guard s >= 0 && e >= s && e <= sourceScalars.count else { return "" }
        var sv = String.UnicodeScalarView()
        sv.reserveCapacity(e - s)
        for i in s..<e { sv.append(sourceScalars[i]) }
        return String(sv)
    }
}

func canonicalize(_ text: String, cann: CannTables, perScalarStyles: [UInt8]? = nil) -> CanonDoc {
    let scalars = Array(text.unicodeScalars)
    let n = scalars.count
    var cps: [UInt32] = []; cps.reserveCapacity(n)
    var classes: [UInt8] = []; classes.reserveCapacity(n)
    var widths: [UInt8] = []; widths.reserveCapacity(n)
    var digitScripts: [UInt8] = []; digitScripts.reserveCapacity(n)
    var srcStart: [Int] = []; srcStart.reserveCapacity(n)
    var srcEnd: [Int] = []; srcEnd.reserveCapacity(n)
    var rawUpper: [Bool] = []; rawUpper.reserveCapacity(n)
    var styleBits: [UInt8] = []; styleBits.reserveCapacity(n)

    let asciiLut = cann.asciiLut
    let hasStyles = perScalarStyles != nil
    var digitCount = 0
    var hasAt = false
    var hasHash = false

    for i in 0..<n {
        let origCp = scalars[i].value
        let st: UInt8 = hasStyles ? perScalarStyles![i] : 0

        if origCp < 128 {
            let entry = asciiLut[Int(origCp)]
            let kind = entry >> 20
            if kind == 0 {
                let f = entry & 0xFF
                if f == 64 { hasAt = true }
                else if f == 35 { hasHash = true }
                cps.append(f); classes.append(UInt8((entry >> 8) & 0xFF)); widths.append(UInt8((entry >> 16) & 3))
                digitScripts.append(0); srcStart.append(i); srcEnd.append(i + 1)
                rawUpper.append(((entry >> 18) & 1) != 0); styleBits.append(st)
            } else if kind == 5 {
                digitCount += 1
                cps.append(origCp); classes.append(ModelConstants.ccDigit); widths.append(1)
                digitScripts.append(1); srcStart.append(i); srcEnd.append(i + 1)
                rawUpper.append(false); styleBits.append(st)
            } else if kind == 2 {
                if !classes.isEmpty && classes[classes.count - 1] != ModelConstants.ccSpace && classes[classes.count - 1] != ModelConstants.ccNewline {
                    cps.append(0x20); classes.append(ModelConstants.ccSpace); widths.append(1)
                    digitScripts.append(0); srcStart.append(i); srcEnd.append(i + 1)
                    rawUpper.append(false); styleBits.append(st)
                }
            } else if kind == 3 || (kind == 4 && !(i + 1 < n && scalars[i + 1].value == 0x0A)) {
                if !classes.isEmpty && classes[classes.count - 1] == ModelConstants.ccSpace {
                    cps.removeLast(); classes.removeLast(); widths.removeLast(); digitScripts.removeLast()
                    srcStart.removeLast(); srcEnd.removeLast(); rawUpper.removeLast(); styleBits.removeLast()
                }
                if !cps.isEmpty {
                    cps.append(0x0A); classes.append(ModelConstants.ccNewline); widths.append(1)
                    digitScripts.append(0); srcStart.append(i); srcEnd.append(i + 1)
                    rawUpper.append(false); styleBits.append(st)
                }
            }
            continue
        }

        if cann.isDrop(origCp) { continue }

        if origCp == 0x00A0 || origCp == 0x1680 ||
            (origCp >= 0x2000 && origCp <= 0x200A) || origCp == 0x202F || origCp == 0x205F || origCp == 0x3000 {
            if classes.isEmpty || classes[classes.count - 1] == ModelConstants.ccSpace || classes[classes.count - 1] == ModelConstants.ccNewline {
                continue
            }
            cps.append(0x20); classes.append(ModelConstants.ccSpace); widths.append(1); digitScripts.append(0)
            srcStart.append(i); srcEnd.append(i + 1); rawUpper.append(false); styleBits.append(st)
            continue
        }

        let (dVal, dScript) = cann.ndDigit(origCp)
        if dVal >= 0 {
            digitCount += 1
            cps.append(UInt32(48 + dVal)); classes.append(ModelConstants.ccDigit); widths.append(1); digitScripts.append(dScript)
            srcStart.append(i); srcEnd.append(i + 1); rawUpper.append(false); styleBits.append(st)
            continue
        }

        let isUp = origCp >= 0xFF21 && origCp <= 0xFF3A
        let folded = cann.foldCp(origCp)
        let (cc, w) = cann.classify(folded)
        if cc == ModelConstants.ccSpace {
            if classes.isEmpty || classes[classes.count - 1] == ModelConstants.ccSpace || classes[classes.count - 1] == ModelConstants.ccNewline {
                continue
            }
            cps.append(0x20); classes.append(ModelConstants.ccSpace); widths.append(1); digitScripts.append(0)
            srcStart.append(i); srcEnd.append(i + 1); rawUpper.append(false); styleBits.append(st)
            continue
        }

        if folded == 64 { hasAt = true }
        else if folded == 35 { hasHash = true }
        cps.append(folded); classes.append(cc); widths.append(w); digitScripts.append(0)
        srcStart.append(i); srcEnd.append(i + 1); rawUpper.append(isUp); styleBits.append(st)
    }

    while !classes.isEmpty && (classes[classes.count - 1] == ModelConstants.ccSpace || classes[classes.count - 1] == ModelConstants.ccNewline) {
        cps.removeLast(); classes.removeLast(); widths.removeLast(); digitScripts.removeLast()
        srcStart.removeLast(); srcEnd.removeLast(); rawUpper.removeLast(); styleBits.removeLast()
    }

    var pw = [Int](repeating: 0, count: widths.count + 1)
    var acc = 0
    for i in 0..<widths.count {
        acc += Int(widths[i])
        pw[i + 1] = acc
    }

    return CanonDoc(
        cps: cps, classes: classes, widths: widths, digitScripts: digitScripts,
        srcStart: srcStart, srcEnd: srcEnd, rawUpper: rawUpper, styleBits: styleBits,
        prefixWidth: pw, sourceScalars: scalars,
        digitCount: digitCount, hasAt: hasAt, hasHash: hasHash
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
                var hasD = false
                while p < ab.count && ab[p] >= 48 && ab[p] <= 57 {
                    num = num * 10 + Int(ab[p] - 48); hasD = true; p += 1
                }
                if hasD && num >= 20 { bits |= StyleBits.largeFont }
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

func streamHtmlToText(_ html: String) -> (String, [UInt8]) {
    let sc = Array(html.unicodeScalars)
    let n = sc.count
    var outScalars: [Unicode.Scalar] = []
    var outStyles: [UInt8] = []
    outScalars.reserveCapacity(n / 2 + 16)
    outStyles.reserveCapacity(n / 2 + 16)

    var styleStack: [(String, UInt8)] = []
    var curStyle: UInt8 = 0
    var skipTag: String? = nil

    func recomputeStyle() -> UInt8 {
        var s: UInt8 = 0
        for (_, b) in styleStack { s |= b }
        return s
    }

    var i = 0
    while i < n {
        let v = sc[i].value
        if v == 60 { // '<'
            if i + 3 < n && sc[i + 1].value == 33 && sc[i + 2].value == 45 && sc[i + 3].value == 45 {
                let endC = findASCII(sc, from: i + 4, needle: [45, 45, 62])
                i = endC < 0 ? n : endC + 3
                continue
            }
            let gt = findASCII(sc, from: i + 1, needle: [62])
            if gt < 0 { break }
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
            var atView = String.UnicodeScalarView(); for k in sp..<tbSc.count { atView.append(tbSc[k]) }
            let tagName = asciiLowerString(String(tnView))
            let attrsLower = asciiLowerString(String(atView))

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

            if isClose {
                var idx = styleStack.count - 1
                while idx >= 0 {
                    if styleStack[idx].0 == tagName { styleStack.remove(at: idx); break }
                    idx -= 1
                }
                curStyle = recomputeStyle()
            } else if !isSelfClose {
                var add = parseStyleAttr(attrsLower)
                if tagName == "b" || tagName == "strong" { add |= StyleBits.bold }
                else if tagName == "h1" || tagName == "h2" || tagName == "h3" { add |= StyleBits.bold | StyleBits.largeFont }
                else if tagName == "a" { add |= StyleBits.inLink }
                else if tagName == "code" || tagName == "kbd" || tagName == "pre" { add |= StyleBits.codeTag }
                if add != 0 {
                    styleStack.append((tagName, add))
                    curStyle |= add
                }
            }
            continue
        }

        if skipTag != nil { i += 1; continue }

        if v == 38 { // '&'
            let semi = findASCII(sc, from: i + 1, needle: [59], limit: min(n, i + 12))
            if semi > i + 1 {
                var ev = String.UnicodeScalarView()
                for k in (i + 1)..<semi { ev.append(sc[k]) }
                let ent = String(ev)
                var decoded: String? = nil
                if ent.hasPrefix("#x") || ent.hasPrefix("#X") {
                    if let val = UInt32(ent.dropFirst(2), radix: 16), let u = Unicode.Scalar(val), val > 0 {
                        decoded = String(u)
                    }
                } else if ent.hasPrefix("#") {
                    if let val = UInt32(ent.dropFirst(1), radix: 10), let u = Unicode.Scalar(val), val > 0 {
                        decoded = String(u)
                    }
                } else {
                    decoded = htmlNamedEntities[ent]
                }
                if let dec = decoded {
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

    var sv = String.UnicodeScalarView()
    sv.reserveCapacity(outScalars.count)
    for s in outScalars { sv.append(s) }
    return (String(sv), outStyles)
}
