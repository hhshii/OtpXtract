// Zero-Foundation .otpx binary model loader, flat pre-resolved CANN, O(1) compact DFA AC, and packed GBDT.

public enum OtpXtractError: Error, Sendable { case invalidModel(String) }

enum ModelConstants {
    static let formatMajor: UInt16 = 1, featureSetV1: UInt16 = 1, featureCount = 48, flagDefaultAlphanumeric: UInt16 = 1
    static let ccOther: UInt8 = 0, ccSpace: UInt8 = 1, ccNewline: UInt8 = 2, ccDigit: UInt8 = 3
    static let ccAsciiLetter: UInt8 = 4, ccOtherLetter: UInt8 = 5, ccLetterCont: UInt8 = 6
    static let ccCurrency: UInt8 = 7, ccClauseHard: UInt8 = 8, ccColon: UInt8 = 9
    static let catStrongLabel = 0, catShortLabel = 1, catWeakLabel = 2, catAuthPurpose = 3
    static let catInputAction = 4, catExpiry = 5, catSecrecy = 6, catRefBefore = 7
    static let catRefAfter = 8, catOtherPurpose = 9, catDestination = 10, catPassiveStatus = 11
    static let catDistraction = 12, catUnitTime = 13, catCopula = 14, catAlternative = 15
    static let catListIntro = 16, catChangeContact = 17, catApproval = 18
}

func decodeBase64(_ s: String) -> [UInt8] {
    var lut = [Int8](repeating: -1, count: 128)
    for (i, b) in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".utf8.enumerated() { lut[Int(b)] = Int8(i) }
    var clean = 0, pad = 0
    for b in s.utf8 { if b == 61 { pad += 1 } else if b < 128 && lut[Int(b)] >= 0 { clean += 1 } }
    let outLen = ((clean + pad) >> 2) * 3 - pad
    var out = [UInt8](); out.reserveCapacity(max(0, outLen))
    var acc: UInt32 = 0, bits = 0
    for b in s.utf8 {
        if b == 61 { break }
        guard b < 128, lut[Int(b)] >= 0 else { continue }
        acc = (acc << 6) | UInt32(lut[Int(b)]); bits += 6
        if bits >= 8 { bits -= 8; if out.count < outLen { out.append(UInt8((acc >> UInt32(bits)) & 0xFF)) } }
    }
    return out
}

func decompressLzss(_ data: [UInt8]) throws -> [UInt8] {
    guard data.count >= 4 else { throw OtpXtractError.invalidModel("LZSS truncated") }
    let outLen = Int(readU32(data, 0))
    guard outLen <= 9 * (data.count - 4) else { throw OtpXtractError.invalidModel("Invalid LZSS length") }
    var out = [UInt8](repeating: 0, count: outLen), inp = 4, op = 0
    while op < outLen {
        guard inp < data.count else { throw OtpXtractError.invalidModel("LZSS truncated") }
        let flags = data[inp]; inp += 1
        for bit in 0..<8 where op < outLen {
            if (flags & UInt8(1 << bit)) == 0 {
                guard inp < data.count else { throw OtpXtractError.invalidModel("LZSS truncated") }
                out[op] = data[inp]; inp += 1; op += 1
            } else {
                guard inp + 2 <= data.count else { throw OtpXtractError.invalidModel("LZSS truncated") }
                let tok = Int(data[inp]) | (Int(data[inp + 1]) << 8); inp += 2
                let dist = (tok >> 4) + 1, mlen = (tok & 0x0F) + 3
                guard dist <= op, op + mlen <= outLen else { throw OtpXtractError.invalidModel("Invalid LZSS match") }
                for k in 0..<mlen { out[op + k] = out[op - dist + k] }
                op += mlen
            }
        }
    }
    return out
}

private let crcTable: [UInt32] = (0..<256).map { i in
    var c = UInt32(i); for _ in 0..<8 { c = (c & 1) != 0 ? (0xEDB88320 ^ (c >> 1)) : (c >> 1) }; return c
}
@inline(__always) private func readU16(_ b: [UInt8], _ o: Int) -> UInt16 { UInt16(b[o]) | (UInt16(b[o + 1]) << 8) }
@inline(__always) private func readI16(_ b: [UInt8], _ o: Int) -> Int16 { Int16(bitPattern: readU16(b, o)) }
@inline(__always) private func readU24(_ b: [UInt8], _ o: Int) -> UInt32 { UInt32(b[o]) | (UInt32(b[o + 1]) << 8) | (UInt32(b[o + 2]) << 16) }
@inline(__always) private func readU32(_ b: [UInt8], _ o: Int) -> UInt32 {
    UInt32(b[o]) | (UInt32(b[o + 1]) << 8) | (UInt32(b[o + 2]) << 16) | (UInt32(b[o + 3]) << 24)
}
@inline(__always) private func readI32(_ b: [UInt8], _ o: Int) -> Int32 { Int32(bitPattern: readU32(b, o)) }

final class CannTables: Sendable {
    static let dropCC: UInt32 = 15, asciiNL: UInt32 = 1 << 27, isCR: UInt32 = 1 << 28
    private static let rawDrop: UInt32 = 1 << 30, rawDigit: UInt32 = 1 << 29
    let pageOff: [Int32], pageData: [UInt32], asciiSimple: Bool

    init(payload: [UInt8]) throws {
        var off = 0; let plen = payload.count
        func readUleb() throws -> UInt32 {
            var v: UInt32 = 0, sh: UInt32 = 0
            while true {
                guard off < plen, sh <= 21 else { throw OtpXtractError.invalidModel("Invalid CANN int") }
                let b = payload[off]; off += 1; v |= UInt32(b & 0x7F) << sh
                if (b & 0x80) == 0 { return v }; sh += 7
            }
        }
        func readCount() throws -> Int { let c = Int(try readUleb()); guard c <= (plen - off) / 2 else { throw OtpXtractError.invalidModel("Invalid CANN count") }; return c }
        func readSleb() throws -> Int32 { let u = try readUleb(); return Int32(bitPattern: (u >> 1) ^ (0 &- (u & 1))) }
        func readByte() throws -> UInt32 { guard off < plen else { throw OtpXtractError.invalidModel("CANN truncated") }; defer { off += 1 }; return UInt32(payload[off]) }

        var uniform = [[UInt32]](repeating: [], count: 256)
        func shared(_ cw: UInt32) -> [UInt32] { if uniform[Int(cw)].isEmpty { uniform[Int(cw)] = [UInt32](repeating: cw, count: 256) }; return uniform[Int(cw)] }
        var rawPages = Array(repeating: shared(1), count: 0x1100), isUniform = [Bool](repeating: true, count: 0x1100)
        func setRaw(_ cp: UInt32, _ action: UInt32) {
            let p = Int(cp >> 8), i = Int(cp & 255); isUniform[p] = false
            let old = rawPages[p][i]; if old & Self.rawDigit == 0 { rawPages[p][i] = action | (old & (Self.rawDrop | 255)) }
        }
        func fold(_ cp: UInt32, _ dst: UInt32) { setRaw(cp, (dst + 1) << 8) }
        func digits(_ zero: UInt32, _ script: UInt32) { for i in UInt32(0)...9 { setRaw(zero + i, Self.rawDigit | (script << 16) | ((48 + i) << 8)) } }

        var prev: UInt32 = 0
        for i in 0..<(try readCount()) {
            let start = prev + (try readUleb()), end = start + (try readUleb()), cw = try readByte()
            guard end <= 0x10FFFF, i == 0 || start > prev else { throw OtpXtractError.invalidModel("Invalid CANN class") }
            for page in Int(start >> 8)...Int(end >> 8) {
                let lo = max(0, Int(start) - page * 256), hi = min(256, Int(end) + 1 - page * 256)
                if lo == 0 && hi == 256 { rawPages[page] = shared(cw); isUniform[page] = true }
                else { isUniform[page] = false; for k in lo..<hi { rawPages[page][k] = cw } }
            }
            prev = end
        }
        prev = 0
        for i in 0..<(try readCount()) {
            let start = prev + (try readUleb()), end = start + (try readUleb())
            guard end <= 0x10FFFF, i == 0 || start > prev else { throw OtpXtractError.invalidModel("Invalid CANN drop") }
            for cp in start...end { setRaw(cp, Self.rawDrop) }; prev = end
        }
        digits(48, 1); digits(0xFF10, 2); prev = 0
        for i in 0..<(try readCount()) {
            let zero = prev + (try readUleb()), script = try readByte()
            guard zero + 9 <= 0x10FFFF, i == 0 || zero > prev, script != 0 else { throw OtpXtractError.invalidModel("Invalid CANN digit") }
            if zero >= 0x660 { digits(zero, script) }; prev = zero
        }
        for cp in UInt32(65)...90 { fold(cp, cp + 32) }
        prev = 0
        for i in 0..<(try readCount()) {
            let start = prev + (try readUleb()), end = start + (try readUleb()), step = try readByte(), delta = Int(try readSleb())
            guard step > 0, end <= 0x10FFFF, i == 0 || start > prev, Int(start) + delta >= 0, Int(end) + delta <= 0x10FFFF else { throw OtpXtractError.invalidModel("Invalid CANN fold run") }
            for cp in stride(from: start, through: end, by: Int(step)) where cp >= 128 { fold(cp, UInt32(Int(cp) + delta)) }; prev = start
        }
        prev = 0
        for i in 0..<(try readCount()) {
            let src = prev + (try readUleb()), dst = Int(src) + Int(try readSleb())
            guard src <= 0x10FFFF, i == 0 || src > prev, (0...0x10FFFF).contains(dst), src >= 128 || dst < 128 else { throw OtpXtractError.invalidModel("Invalid CANN fold") }
            fold(src, UInt32(dst)); prev = src
        }

        var pOff = [Int32](repeating: 0, count: 0x1100), pData = [UInt32](), uniformOff = [Int32](repeating: -1, count: 256)
        pData.reserveCapacity(64 * 256)
        let spVal: UInt32 = 32 | (UInt32(ModelConstants.ccSpace) << 21) | (1 << 25)
        let nlVal: UInt32 = 10 | (UInt32(ModelConstants.ccNewline) << 21) | (1 << 25) | Self.asciiNL
        for page in 0..<0x1100 {
            if page != 0 && page != 0x16 && page != 0x20 && page != 0x30 && isUniform[page] {
                let cw = Int(rawPages[page][0])
                if uniformOff[cw] < 0 {
                    uniformOff[cw] = Int32(pData.count)
                    let cc = UInt32(cw >> 2), w = UInt32(cw & 3)
                    pData.append(contentsOf: repeatElement(cc == UInt32(ModelConstants.ccSpace) ? spVal : ((cc << 21) | (w << 25)), count: 256))
                }
                pOff[page] = uniformOff[cw]; continue
            }
            pOff[page] = Int32(pData.count)
            let base = UInt32(page << 8), row = rawPages[page]
            for i in 0..<256 {
                let cp = base | UInt32(i), raw = row[i]
                if cp == 13 { pData.append(nlVal | Self.isCR) }
                else if raw & Self.rawDrop != 0 { pData.append(Self.dropCC << 21) }
                else if cp == 10 { pData.append(nlVal) }
                else if raw & Self.rawDigit != 0 { pData.append(((raw >> 8) & 255) | (((raw >> 16) & 255) << 8) | (UInt32(ModelConstants.ccDigit) << 21) | (1 << 25)) }
                else if cp == 9 || cp == 32 || cp == 0xA0 || cp == 0x1680 || (0x2000...0x200A).contains(cp) || cp == 0x202F || cp == 0x205F || cp == 0x3000 { pData.append(spVal) }
                else {
                    let folded = raw >= 256 ? (raw >> 8) - 1 : cp
                    let cw = rawPages[Int(folded >> 8)][Int(folded & 255)] & 255, cc = cw >> 2, w = cw & 3
                    let upperBit: UInt32 = ((65...90).contains(cp) || (0xFF21...0xFF3A).contains(cp)) ? (1 << 29) : 0
                    pData.append(cc == UInt32(ModelConstants.ccSpace) ? spVal : ((folded == cp && cp >= 128 ? 0 : folded) | (cc << 21) | (w << 25) | upperBit))
                }
            }
        }
        var simple = true
        for cp in 0..<128 {
            let e = pData[cp], cc = (e >> 21) & 15, w = (e >> 25) & 3
            if cc == Self.dropCC || w != 1 || (cc == UInt32(ModelConstants.ccSpace) && cp != 9 && cp != 32) || (cc == UInt32(ModelConstants.ccNewline) && cp != 10 && cp != 13) { simple = false; break }
        }
        self.pageOff = pOff; self.pageData = pData; self.asciiSimple = simple
    }

    @inline(__always) func entry(_ cp: UInt32) -> UInt32 { pageData[Int(pageOff[Int(cp >> 8)]) | Int(cp & 255)] }
}

struct ACAutomaton: Sendable {
    struct Match: Sendable { let mask: UInt32; let length: UInt8; let flags: UInt8 }
    let byteToSym: [UInt8], rowOff: [Int32], dfa: [Int32], singleSym: [UInt8], singleNext: [Int32], fail: [Int32], outStart: [Int32], outputs: [Match]

    init(payload: [UInt8]) throws {
        guard payload.count >= 6 else { throw OtpXtractError.invalidModel("LEXI truncated") }
        let categories = readU16(payload, 0), entryCount = Int(readU32(payload, 2))
        guard categories <= 32, entryCount <= (payload.count - 6) / 3 else { throw OtpXtractError.invalidModel("Invalid LEXI counts") }
        var off = 6, terms: [[UInt8]] = [], matches: [Match] = [], prevTerm: [UInt8] = [], b2s = [UInt8](repeating: 0, count: 256), symCount = 1
        terms.reserveCapacity(entryCount); matches.reserveCapacity(entryCount)
        for _ in 0..<entryCount {
            guard off + 3 <= payload.count else { throw OtpXtractError.invalidModel("LEXI truncated") }
            let plen = Int(payload[off]), slen = Int(payload[off + 1]), meta = payload[off + 2]; off += 3
            let catMask: UInt32
            if (meta & 0x40) == 0 {
                guard (meta & 0x3F) < categories else { throw OtpXtractError.invalidModel("Invalid LEXI category") }
                catMask = UInt32(1) << UInt32(meta & 0x3F)
            } else {
                guard off + 3 <= payload.count else { throw OtpXtractError.invalidModel("LEXI mask truncated") }
                catMask = readU24(payload, off); off += 3
            }
            guard plen <= prevTerm.count, plen + slen <= 255, off + slen <= payload.count else { throw OtpXtractError.invalidModel("LEXI bounds") }
            var term = [UInt8](); term.reserveCapacity(plen + slen)
            if plen > 0 { term.append(contentsOf: prevTerm[0..<plen]) }
            if slen > 0 { term.append(contentsOf: payload[off..<(off + slen)]) }; off += slen
            guard prevTerm.lexicographicallyPrecedes(term) else { throw OtpXtractError.invalidModel("Invalid LEXI order") }
            prevTerm = term
            var cpLen: UInt8 = 0
            for b in term { if (b & 0xC0) != 0x80 { cpLen &+= 1 }; if b2s[Int(b)] == 0 { b2s[Int(b)] = UInt8(symCount); symCount += 1 } }
            terms.append(term); matches.append(Match(mask: catMask, length: cpLen, flags: (meta & 0x80) != 0 ? 1 : 0))
        }

        let cap = 1 + payload.count - 6 - 3 * entryCount
        var queue = [0..<entryCount], labels: [UInt8] = [0], starts: [Int32] = [1], failArr: [Int32] = [0], outS: [Int32] = [0], outs: [Match] = []
        queue.reserveCapacity(cap); labels.reserveCapacity(cap); starts.reserveCapacity(cap + 1); failArr.reserveCapacity(cap); outS.reserveCapacity(cap + 1)
        var rootNext = [Int32](repeating: 0, count: 256)
        func rawStep(_ sIn: Int, _ byte: UInt8) -> Int {
            var s = sIn
            while s != 0 { for k in Int(starts[s])..<Int(starts[s + 1]) where labels[k] == byte { return k }; s = Int(failArr[s]) }
            return Int(rootNext[Int(byte)])
        }
        var state = 0, depth = 0
        while state < queue.count {
            let levelEnd = queue.count
            while state < levelEnd {
                let suffix = Int(failArr[state])
                if suffix > 0 { for j in Int(outS[suffix])..<Int(outS[suffix + 1]) { outs.append(outs[j]) } }
                let range = queue[state]; var i = range.lowerBound
                if i < range.upperBound && terms[i].count == depth { outs.append(matches[i]); i += 1 }
                outS.append(Int32(outs.count))
                while i < range.upperBound {
                    let first = i, byte = terms[i][depth]; i += 1
                    while i < range.upperBound && terms[i][depth] == byte { i += 1 }
                    if state == 0 { rootNext[Int(byte)] = Int32(queue.count) }
                    failArr.append(Int32(state == 0 ? 0 : rawStep(suffix, byte))); labels.append(byte); queue.append(first..<i)
                }
                starts.append(Int32(queue.count)); state += 1
            }
            depth += 1
        }
        let count = queue.count; var stride = 1; while stride < symCount { stride <<= 1 }
        var denseCount = 1; for s in 1..<count where Int(starts[s + 1] - starts[s]) >= 2 { denseCount += 1 }
        var dfaArr = [Int32](repeating: 0, count: denseCount * stride), rOff = [Int32](repeating: -1, count: count)
        var sSym = [UInt8](repeating: 0, count: count), sNext = [Int32](repeating: 0, count: count), chain: [Int] = []
        @inline(__always) func tag(_ st: Int32) -> Int32 {
            outS[Int(st)] < outS[Int(st) + 1] ? (st | Int32(bitPattern: 0x8000_0000)) : st
        }
        rOff[0] = 0; for b in 0..<256 { let sym = Int(b2s[b]); if sym != 0 { dfaArr[sym] = tag(rootNext[b]) } }
        var nextRow = stride
        for s in 1..<count {
            let lo = Int(starts[s]), hi = Int(starts[s + 1]), deg = hi - lo
            if deg == 0 { rOff[s] = rOff[Int(failArr[s])] }
            else if deg == 1 { sSym[s] = b2s[Int(labels[lo])]; sNext[s] = tag(Int32(lo)) }
            else {
                let base = nextRow; nextRow += stride; rOff[s] = Int32(base)
                var f = Int(failArr[s]); chain.removeAll(keepingCapacity: true)
                while rOff[f] < 0 { chain.append(f); f = Int(failArr[f]) }
                let fBase = Int(rOff[f])
                for c in 0..<stride { dfaArr[base | c] = dfaArr[fBase | c] }
                for cf in chain.reversed() { dfaArr[base | Int(sSym[cf])] = sNext[cf] }
                for k in lo..<hi { dfaArr[base | Int(b2s[Int(labels[k])])] = tag(Int32(k)) }
            }
        }
        self.byteToSym = b2s; self.rowOff = rOff; self.dfa = dfaArr; self.singleSym = sSym
        self.singleNext = sNext; self.fail = failArr; self.outStart = outS; self.outputs = outs
    }

    @inline(__always) func step(_ stateIn: Int, _ byte: UInt8) -> Int {
        let sym = Int(byteToSym[Int(byte)]); if sym == 0 { return 0 }
        var st = stateIn, r = Int(rowOff[st])
        while r < 0 { if Int(singleSym[st]) == sym { return Int(singleNext[st] & 0x7FFF_FFFF) }; st = Int(fail[st]); r = Int(rowOff[st]) }
        return Int(dfa[r | sym] & 0x7FFF_FFFF)
    }
}

struct TreeHead: Sendable {
    let baseLogitQ10: Int32, roots: [Int32], nodes: [UInt32], remMin: [Int32], remMax: [Int32]

    @inline(__always) private func eval(_ features: UnsafeBufferPointer<UInt8>, _ cutoff: Int32?) -> Int32 {
        var total = baseLogitQ10
        return nodes.withUnsafeBufferPointer { nb in
            roots.withUnsafeBufferPointer { rb in
                remMin.withUnsafeBufferPointer { loB in
                    remMax.withUnsafeBufferPointer { hiB in
                        let fPtr = features.baseAddress!, nPtr = nb.baseAddress!, rPtr = rb.baseAddress!
                        let loPtr = loB.baseAddress!, hiPtr = hiB.baseAddress!
                        for t in 0..<rb.count {
                            var idx = Int(rPtr[t])
                            while true {
                                let v = nPtr[idx]
                                if (v & 0x8000_0000) != 0 { total &+= Int32(Int16(bitPattern: UInt16(truncatingIfNeeded: v))); break }
                                idx = fPtr[Int(v >> 24)] <= UInt8(truncatingIfNeeded: v >> 16) ? idx + 1 : Int(v & 0xFFFF)
                            }
                            if let c = cutoff, (t & 3) == 3 {
                                if total &+ loPtr[t] >= c { return total &+ loPtr[t] }
                                if total &+ hiPtr[t] < c { return total &+ hiPtr[t] }
                            }
                        }
                        return total
                    }
                }
            }
        }
    }
    func scoreQ10(_ features: UnsafeBufferPointer<UInt8>) -> Int32 { eval(features, nil) }
    func meetsThreshold(_ features: UnsafeBufferPointer<UInt8>, _ cutoff: Int32) -> Bool { eval(features, cutoff) >= cutoff }
}

struct DecisionThresholds: Sendable {
    let acceptLogitQ10: Int32, acceptLogitAlphaQ10: Int32, conflictLogitQ10: Int32, floorLogitQ10: Int32, minMarginQ10: Int32, maxCandidates: Int
}

public final class OtpModel: Sendable {
    public let formatMajor: UInt16, formatMinor: UInt16, featureSet: UInt16, flags: UInt16, modelVersion: UInt32, unicodeVersion: UInt32
    let sameClauseMaxWidth: Int, crossClauseMaxWidth: Int, featureCount: Int, defaultAlphanumeric: Bool
    let cann: CannTables, automaton: ACAutomaton, codeHead: TreeHead, thresholds: DecisionThresholds

    public init(bytes data: [UInt8]) throws {
        guard data.count >= 32, data[0] == 79, data[1] == 84, data[2] == 80, data[3] == 88 else { throw OtpXtractError.invalidModel("Invalid OTPX magic") }
        let fmtMaj = readU16(data, 4), fmtMin = readU16(data, 6), featSet = readU16(data, 8), flg = readU16(data, 10)
        let modVer = readU32(data, 12), uniVer = readU32(data, 16), expectedCrc = readU32(data, 20), secCount = Int(readU32(data, 24))
        guard fmtMaj == ModelConstants.formatMajor, featSet == ModelConstants.featureSetV1 else { throw OtpXtractError.invalidModel("Unsupported model version") }
        var crc: UInt32 = 0xFFFF_FFFF; for i in 32..<data.count { crc = crcTable[Int((crc ^ UInt32(data[i])) & 0xFF)] ^ (crc >> 8) }
        guard (crc ^ 0xFFFF_FFFF) == expectedCrc else { throw OtpXtractError.invalidModel("CRC32 mismatch") }
        let dirEnd = 32 + secCount * 12; guard dirEnd <= data.count else { throw OtpXtractError.invalidModel("Section table truncated") }
        var sections: [String: [UInt8]] = [:]
        for i in 0..<secCount {
            let sOff = 32 + i * 12, tag = String(decoding: data[sOff..<(sOff + 4)], as: UTF8.self)
            let off = Int(readU32(data, sOff + 4)), len = Int(readU32(data, sOff + 8))
            guard off >= dirEnd && off + len <= data.count else { throw OtpXtractError.invalidModel("Section out of bounds") }
            if data[sOff] >= 65 && data[sOff] <= 90 && !["CANN", "LEXI", "FEAT", "TREE", "DECI"].contains(tag) { throw OtpXtractError.invalidModel("Unknown critical section \(tag)") }
            sections[tag] = Array(data[off..<(off + len)])
        }
        guard let featBuf = sections["FEAT"], featBuf.count >= 8 + 2 * ModelConstants.featureCount,
              let cannBuf = sections["CANN"], let lexiBuf = sections["LEXI"],
              let treeBuf = sections["TREE"], treeBuf.count >= 2, let deciBuf = sections["DECI"], deciBuf.count >= 24 else { throw OtpXtractError.invalidModel("Missing required sections") }
        let featCount = Int(readU16(featBuf, 0)), sameW = Int(readU16(featBuf, 2)), crossW = Int(readU16(featBuf, 4))
        guard featCount == ModelConstants.featureCount else { throw OtpXtractError.invalidModel("Unexpected featureCount") }
        for i in 0..<featCount where readU16(featBuf, 8 + 2 * i) != i { throw OtpXtractError.invalidModel("Unexpected FEAT ordering") }
        let cannTables = try CannTables(payload: cannBuf), ac = try ACAutomaton(payload: lexiBuf)
        var toff = 2, head0: TreeHead?
        for _ in 0..<readU16(treeBuf, 0) {
            guard toff + 12 <= treeBuf.count, readU32(treeBuf, toff + 8) <= Int32.max else { throw OtpXtractError.invalidModel("Invalid TREE head") }
            let headId = readU16(treeBuf, toff), treeCount = Int(readU16(treeBuf, toff + 2)), baseLogit = readI32(treeBuf, toff + 4); toff += 12
            var roots = [Int32](), nodes = [UInt32](), tMin = [Int32](repeating: 0, count: treeCount), tMax = [Int32](repeating: 0, count: treeCount)
            roots.reserveCapacity(treeCount)
            for t in 0..<treeCount {
                guard toff < treeBuf.count else { throw OtpXtractError.invalidModel("TREE truncated") }
                let count = Int(treeBuf[toff]); toff += 1
                guard count > 0, toff + count * 3 <= treeBuf.count else { throw OtpXtractError.invalidModel("Invalid TREE length") }
                let rootIdx = nodes.count; roots.append(Int32(rootIdx)); var lo: Int32 = .max, hi: Int32 = .min
                for i in 0..<count {
                    let feature = treeBuf[toff]
                    if feature == 0xFF {
                        let val = Int32(readI16(treeBuf, toff + 1)); if val < lo { lo = val }; if val > hi { hi = val }
                        nodes.append(0x8000_0000 | UInt32(UInt16(bitPattern: Int16(val))))
                    } else {
                        let right = Int(treeBuf[toff + 2])
                        guard feature < featCount, right > i, right < count else { throw OtpXtractError.invalidModel("Invalid TREE split") }
                        nodes.append((UInt32(feature) << 24) | (UInt32(treeBuf[toff + 1]) << 16) | UInt32(rootIdx + right))
                    }
                    toff += 3
                }
                tMin[t] = lo; tMax[t] = hi
            }
            if headId == 0 {
                var rMin = [Int32](repeating: 0, count: treeCount), rMax = [Int32](repeating: 0, count: treeCount), lo: Int32 = 0, hi: Int32 = 0
                for t in stride(from: treeCount - 1, through: 0, by: -1) { rMin[t] = lo; rMax[t] = hi; lo &+= tMin[t]; hi &+= tMax[t] }
                head0 = TreeHead(baseLogitQ10: baseLogit, roots: roots, nodes: nodes, remMin: rMin, remMax: rMax)
            }
        }
        guard let codeH = head0 else { throw OtpXtractError.invalidModel("Missing TREE head 0") }
        self.formatMajor = fmtMaj; self.formatMinor = fmtMin; self.featureSet = featSet; self.flags = flg
        self.modelVersion = modVer; self.unicodeVersion = uniVer; self.sameClauseMaxWidth = sameW; self.crossClauseMaxWidth = crossW
        self.featureCount = featCount; self.defaultAlphanumeric = (flg & ModelConstants.flagDefaultAlphanumeric) != 0
        self.cann = cannTables; self.automaton = ac; self.codeHead = codeH
        self.thresholds = DecisionThresholds(
            acceptLogitQ10: readI32(deciBuf, 0), acceptLogitAlphaQ10: readI32(deciBuf, 4), conflictLogitQ10: readI32(deciBuf, 8),
            floorLogitQ10: readI32(deciBuf, 12), minMarginQ10: readI32(deciBuf, 16), maxCandidates: Int(readU16(deciBuf, 20))
        )
    }
}
