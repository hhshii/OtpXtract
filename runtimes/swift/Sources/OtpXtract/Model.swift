// Zero-Foundation .otpx binary model loader, CANN tables, CSR Aho-Corasick, and integer GBDT evaluator.

public enum OtpXtractError: Error, Sendable {
    case invalidModel(String)
}

enum ModelConstants {
    static let formatMajor: UInt16 = 1
    static let featureSetV1: UInt16 = 1
    static let featureCount: Int = 48
    static let flagDefaultAlphanumeric: UInt16 = 1 << 0

    static let ccOther: UInt8 = 0
    static let ccSpace: UInt8 = 1
    static let ccNewline: UInt8 = 2
    static let ccDigit: UInt8 = 3
    static let ccAsciiLetter: UInt8 = 4
    static let ccOtherLetter: UInt8 = 5
    static let ccLetterCont: UInt8 = 6
    static let ccCurrency: UInt8 = 7
    static let ccClauseHard: UInt8 = 8
    static let ccColon: UInt8 = 9
    static let ccOpenBracket: UInt8 = 10
    static let ccCloseBracket: UInt8 = 11

    static let catStrongLabel = 0
    static let catShortLabel = 1
    static let catWeakLabel = 2
    static let catAuthPurpose = 3
    static let catInputAction = 4
    static let catExpiry = 5
    static let catSecrecy = 6
    static let catRefBefore = 7
    static let catRefAfter = 8
    static let catOtherPurpose = 9
    static let catDestination = 10
    static let catPassiveStatus = 11
    static let catDistraction = 12
    static let catUnitTime = 13
    static let catCopula = 14
    static let catAlternative = 15
    static let catListIntro = 16
    static let catChangeContact = 17
    static let catApproval = 18
}

func decodeBase64(_ s: String) -> [UInt8] {
    var lut = [Int8](repeating: -1, count: 128)
    let alpha: [UInt8] = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/".utf8)
    for (i, b) in alpha.enumerated() { lut[Int(b)] = Int8(i) }

    var clean = 0
    var pad = 0
    for b in s.utf8 {
        if b == 61 { pad += 1 }
        else if b < 128 && lut[Int(b)] >= 0 { clean += 1 }
    }
    let outLen = ((clean + pad) >> 2) * 3 - pad
    var out = [UInt8]()
    out.reserveCapacity(max(0, outLen))
    var acc: UInt32 = 0
    var bits = 0
    for b in s.utf8 {
        if b == 61 { break }
        if b >= 128 { continue }
        let v = lut[Int(b)]
        if v < 0 { continue }
        acc = (acc << 6) | UInt32(v)
        bits += 6
        if bits >= 8 {
            bits -= 8
            if out.count < outLen {
                out.append(UInt8((acc >> UInt32(bits)) & 0xFF))
            }
        }
    }
    return out
}

func decompressLzss(_ data: [UInt8]) throws -> [UInt8] {
    guard data.count >= 4 else { throw OtpXtractError.invalidModel("LZSS truncated") }
    let outLen = Int(readU32(data, 0))
    guard outLen <= 9 * (data.count - 4) else { throw OtpXtractError.invalidModel("Invalid LZSS length") }
    var out = [UInt8](repeating: 0, count: outLen)
    var inp = 4
    var op = 0
    while op < outLen {
        guard inp < data.count else { throw OtpXtractError.invalidModel("LZSS flags truncated") }
        let flags = data[inp]; inp += 1
        var bit = 0
        while bit < 8 && op < outLen {
            if (flags & UInt8(1 << bit)) == 0 {
                guard inp < data.count else { throw OtpXtractError.invalidModel("LZSS literal truncated") }
                out[op] = data[inp]; inp += 1; op += 1
            } else {
                guard inp + 2 <= data.count else { throw OtpXtractError.invalidModel("LZSS match truncated") }
                let tok = Int(data[inp]) | (Int(data[inp + 1]) << 8)
                inp += 2
                let dist = (tok >> 4) + 1
                let mlen = (tok & 0x0F) + 3
                guard dist <= op, op + mlen <= outLen else { throw OtpXtractError.invalidModel("Invalid LZSS match") }
                let src = op - dist
                for k in 0..<mlen { out[op + k] = out[src + k] }
                op += mlen
            }
            bit += 1
        }
    }
    return out
}

private let crcTable: [UInt32] = {
    var t = [UInt32](repeating: 0, count: 256)
    for i in 0..<256 {
        var c = UInt32(i)
        for _ in 0..<8 {
            c = (c & 1) != 0 ? (0xEDB88320 ^ (c >> 1)) : (c >> 1)
        }
        t[i] = c
    }
    return t
}()

private func crc32(_ bytes: [UInt8], start: Int) -> UInt32 {
    var c: UInt32 = 0xFFFFFFFF
    for i in start..<bytes.count {
        c = crcTable[Int((c ^ UInt32(bytes[i])) & 0xFF)] ^ (c >> 8)
    }
    return c ^ 0xFFFFFFFF
}

@inline(__always) private func readU16(_ b: [UInt8], _ o: Int) -> UInt16 {
    UInt16(b[o]) | (UInt16(b[o + 1]) << 8)
}

@inline(__always) private func readI16(_ b: [UInt8], _ o: Int) -> Int16 {
    Int16(bitPattern: readU16(b, o))
}

@inline(__always) private func readU24(_ b: [UInt8], _ o: Int) -> UInt32 {
    UInt32(b[o]) | (UInt32(b[o + 1]) << 8) | (UInt32(b[o + 2]) << 16)
}

@inline(__always) private func readU32(_ b: [UInt8], _ o: Int) -> UInt32 {
    UInt32(b[o]) | (UInt32(b[o + 1]) << 8) | (UInt32(b[o + 2]) << 16) | (UInt32(b[o + 3]) << 24)
}

@inline(__always) private func readI32(_ b: [UInt8], _ o: Int) -> Int32 {
    Int32(bitPattern: readU32(b, o))
}

// Low byte: original CANN class and width. Higher bits describe a
// replacement scalar (destination + 1), digit or drop.
final class CannTables: Sendable {
    static let drop: UInt32 = 1 << 30
    static let digit: UInt32 = 1 << 29
    private let pages: [[UInt32]]

    init(payload: [UInt8]) throws {
        var off = 0
        let plen = payload.count
        func readUleb() throws -> UInt32 {
            var v: UInt32 = 0
            var sh: UInt32 = 0
            while true {
                guard off < plen, sh <= 21 else { throw OtpXtractError.invalidModel("Invalid CANN integer") }
                let b = payload[off]; off += 1
                v |= UInt32(b & 0x7F) << sh
                if (b & 0x80) == 0 { return v }
                sh += 7
            }
        }
        func readCount() throws -> Int {
            let count = Int(try readUleb())
            guard count <= (plen - off) / 2 else { throw OtpXtractError.invalidModel("Invalid CANN count") }
            return count
        }
        func readSleb() throws -> Int32 {
            let u = try readUleb()
            return Int32(bitPattern: (u >> 1) ^ (0 &- (u & 1)))
        }

        func readByte() throws -> UInt32 {
            guard off < plen else { throw OtpXtractError.invalidModel("CANN truncated") }
            defer { off += 1 }
            return UInt32(payload[off])
        }

        // Swift arrays share uniform pages until a partial write splits one.
        var uniform = [[UInt32]](repeating: [], count: 256)
        func shared(_ cw: UInt32) -> [UInt32] {
            if uniform[Int(cw)].isEmpty { uniform[Int(cw)] = Array(repeating: cw, count: 256) }
            return uniform[Int(cw)]
        }
        var pages = Array(repeating: shared(1), count: 0x1100)
        func set(_ cp: UInt32, _ action: UInt32) {
            let page = Int(cp >> 8), index = Int(cp & 255)
            let old = pages[page][index]
            if old & Self.digit == 0 { pages[page][index] = action | (old & (Self.drop | 255)) }
        }
        func fold(_ cp: UInt32, _ dst: UInt32) { set(cp, (dst + 1) << 8) }
        func digits(_ zero: UInt32, _ script: UInt32) {
            for i in UInt32(0)...9 {
                set(zero + i, Self.digit | (script << 16) | ((48 + i) << 8))
            }
        }

        var prev: UInt32 = 0
        for i in 0..<(try readCount()) {
            let start = prev + (try readUleb()), end = start + (try readUleb())
            let cw = try readByte()
            guard end <= 0x10FFFF, i == 0 || start > prev else { throw OtpXtractError.invalidModel("Invalid CANN class") }
            for page in Int(start >> 8)...Int(end >> 8) {
                let lo = max(0, Int(start) - page * 256)
                let hi = min(256, Int(end) + 1 - page * 256)
                if lo == 0 && hi == 256 { pages[page] = shared(cw) }
                else { for k in lo..<hi { pages[page][k] = cw } }
            }
            prev = end
        }
        prev = 0
        for i in 0..<(try readCount()) {
            let start = prev + (try readUleb()), end = start + (try readUleb())
            guard end <= 0x10FFFF, i == 0 || start > prev else { throw OtpXtractError.invalidModel("Invalid CANN drop") }
            for cp in start...end { set(cp, Self.drop) }
            prev = end
        }

        digits(48, 1)
        digits(0xFF10, 2)
        prev = 0
        for i in 0..<(try readCount()) {
            let zero = prev + (try readUleb()), script = try readByte()
            guard zero + 9 <= 0x10FFFF, i == 0 || zero > prev, script != 0 else {
                throw OtpXtractError.invalidModel("Invalid CANN digit")
            }
            if zero >= 0x660 { digits(zero, script) }
            prev = zero
        }

        for cp in UInt32(65)...90 { fold(cp, cp + 32) }
        prev = 0
        for i in 0..<(try readCount()) {
            let start = prev + (try readUleb()), end = start + (try readUleb())
            let step = try readByte(), delta = Int(try readSleb())
            guard step > 0, end <= 0x10FFFF, i == 0 || start > prev,
                  Int(start) + delta >= 0, Int(end) + delta <= 0x10FFFF else {
                throw OtpXtractError.invalidModel("Invalid CANN fold run")
            }
            for cp in stride(from: start, through: end, by: Int(step)) where cp >= 128 {
                fold(cp, UInt32(Int(cp) + delta))
            }
            prev = start
        }
        prev = 0
        for i in 0..<(try readCount()) {
            let src = prev + (try readUleb())
            let dst = Int(src) + Int(try readSleb())
            guard src <= 0x10FFFF, i == 0 || src > prev, (0...0x10FFFF).contains(dst),
                  src >= 128 || dst < 128 else { throw OtpXtractError.invalidModel("Invalid CANN fold") }
            fold(src, UInt32(dst))
            prev = src
        }
        self.pages = pages
    }

    @inline(__always) func entry(_ cp: UInt32) -> UInt32 {
        pages[Int(cp >> 8)][Int(cp & 255)]
    }
}

struct ACAutomaton: Sendable {
    struct Match: Sendable {
        let mask: UInt32
        let length: UInt8
        let flags: UInt8
    }

    private(set) var rootNext = [Int32](repeating: 0, count: 256)
    private var labels: [UInt8] = [0]
    private var starts: [Int32] = [1]
    private var fail: [Int32] = [0]
    private var dense = [[Int32]](repeating: [], count: 257)
    private(set) var outStart: [Int32] = [0]
    private(set) var outputs: [Match] = []

    init(payload: [UInt8]) throws {
        guard payload.count >= 6 else { throw OtpXtractError.invalidModel("LEXI truncated") }
        let categories = readU16(payload, 0)
        let entryCount = Int(readU32(payload, 2))
        guard categories <= 32, entryCount <= (payload.count - 6) / 3 else {
            throw OtpXtractError.invalidModel("Invalid LEXI counts")
        }
        var off = 6
        var terms: [[UInt8]] = []
        var matches: [Match] = []
        terms.reserveCapacity(entryCount)
        matches.reserveCapacity(entryCount)
        var prevTerm: [UInt8] = []
        for _ in 0..<entryCount {
            guard off + 3 <= payload.count else { throw OtpXtractError.invalidModel("LEXI entry truncated") }
            let plen = Int(payload[off])
            let slen = Int(payload[off + 1])
            let meta = payload[off + 2]
            off += 3
            let flags: UInt8 = (meta & 0x80) != 0 ? 1 : 0
            let catMask: UInt32
            if (meta & 0x40) == 0 {
                guard (meta & 0x3F) < categories else { throw OtpXtractError.invalidModel("Invalid LEXI category") }
                catMask = UInt32(1) << UInt32(meta & 0x3F)
            } else {
                guard off + 3 <= payload.count else { throw OtpXtractError.invalidModel("LEXI mask truncated") }
                catMask = readU24(payload, off)
                off += 3
            }
            guard plen <= prevTerm.count, plen + slen <= 255, off + slen <= payload.count else {
                throw OtpXtractError.invalidModel("LEXI term bounds")
            }
            var term = [UInt8]()
            term.reserveCapacity(plen + slen)
            if plen > 0 { term.append(contentsOf: prevTerm[0..<plen]) }
            if slen > 0 { term.append(contentsOf: payload[off..<(off + slen)]) }
            off += slen
            guard prevTerm.lexicographicallyPrecedes(term) else { throw OtpXtractError.invalidModel("Invalid LEXI order") }
            prevTerm = term
            var cpLen: UInt8 = 0
            for b in term { if (b & 0xC0) != 0x80 { cpLen &+= 1 } }
            terms.append(term)
            matches.append(Match(mask: catMask, length: cpLen, flags: flags))
        }

        // Each prefix covers a contiguous range of sorted terms. Numbering
        // states breadth-first makes a child's edge index its state ID.
        var queue = [0..<entryCount]
        let capacity = 1 + payload.count - 6 - 3 * entryCount
        queue.reserveCapacity(capacity)
        labels.reserveCapacity(capacity)
        fail.reserveCapacity(capacity)
        starts.reserveCapacity(capacity + 1)
        outStart.reserveCapacity(capacity + 1)
        var state = 0
        var depth = 0
        while state < queue.count {
            let levelEnd = queue.count
            while state < levelEnd {
                let suffix = Int(fail[state])
                if suffix > 0 {
                    // Shorter suffix matches already appear in increasing length order.
                    for j in Int(outStart[suffix])..<Int(outStart[suffix + 1]) {
                        outputs.append(outputs[j])
                    }
                }
                let range = queue[state]
                var i = range.lowerBound
                if i < range.upperBound && terms[i].count == depth {
                    outputs.append(matches[i])
                    i += 1
                }
                outStart.append(Int32(outputs.count))

                let firstChild = queue.count
                while i < range.upperBound {
                    let first = i
                    let byte = terms[i][depth]
                    i += 1
                    while i < range.upperBound && terms[i][depth] == byte { i += 1 }
                    if state == 0 { rootNext[Int(byte)] = Int32(queue.count) }
                    let fallback = state == 0 ? 0 : step(suffix, byte)
                    fail.append(Int32(fallback))
                    labels.append(byte)
                    queue.append(first..<i)
                }
                starts.append(Int32(queue.count))
                if depth == 1 && queue.count - firstChild >= 16 &&
                    labels[firstChild] >= 0x80 && labels[queue.count - 1] <= 0xBF {
                    var table = [Int32](repeating: 0, count: 64)
                    for k in firstChild..<queue.count { table[Int(labels[k]) - 0x80] = Int32(k) }
                    dense[state] = table
                }
                state += 1
            }
            depth += 1
        }
    }

    @inline(__always) func step(_ startState: Int, _ byte: UInt8) -> Int {
        var state = startState
        while state != 0 {
            if state < dense.count && !dense[state].isEmpty {
                // Only depth-one states have a dense table. Their fallback is the root.
                guard (0x80...0xBF).contains(byte) else { return Int(rootNext[Int(byte)]) }
                return Int(dense[state][Int(byte) - 0x80])
            }
            for k in Int(starts[state])..<Int(starts[state + 1]) where labels[k] == byte { return k }
            state = Int(fail[state])
        }
        return Int(rootNext[Int(byte)])
    }
}

struct TreeHead: Sendable {
    struct Node: Sendable {
        let feature: UInt8
        let threshold: UInt8
        let rightOrLeaf: Int16
    }
    let baseLogitQ10: Int32
    let roots: [Int]
    let nodes: [Node]

    func scoreQ10(_ features: [UInt8]) -> Int32 {
        var total = baseLogitQ10
        for root in roots {
            var index = root
            while true {
                let node = nodes[index]
                if node.feature == 0xFF {
                    total &+= Int32(node.rightOrLeaf)
                    break
                }
                index = features[Int(node.feature)] <= node.threshold ? index + 1 : root + Int(node.rightOrLeaf)
            }
        }
        return total
    }
}

struct DecisionThresholds: Sendable {
    let acceptLogitQ10: Int32
    let acceptLogitAlphaQ10: Int32
    let conflictLogitQ10: Int32
    let floorLogitQ10: Int32
    let minMarginQ10: Int32
    let maxCandidates: Int
}

public final class OtpModel: Sendable {
    public let formatMajor: UInt16
    public let formatMinor: UInt16
    public let featureSet: UInt16
    public let flags: UInt16
    public let modelVersion: UInt32
    public let unicodeVersion: UInt32
    let sameClauseMaxWidth: Int
    let crossClauseMaxWidth: Int
    let featureCount: Int
    let defaultAlphanumeric: Bool
    let cann: CannTables
    let automaton: ACAutomaton
    let codeHead: TreeHead
    let thresholds: DecisionThresholds

    public init(bytes data: [UInt8]) throws {
        guard data.count >= 32 else { throw OtpXtractError.invalidModel("Model too short") }
        guard data[0] == 0x4F && data[1] == 0x54 && data[2] == 0x50 && data[3] == 0x58 else {
            throw OtpXtractError.invalidModel("Invalid OTPX magic")
        }
        let fmtMaj = readU16(data, 4)
        let fmtMin = readU16(data, 6)
        let featSet = readU16(data, 8)
        let flg = readU16(data, 10)
        let modVer = readU32(data, 12)
        let uniVer = readU32(data, 16)
        let expectedCrc = readU32(data, 20)
        let secCount = Int(readU32(data, 24))

        guard fmtMaj == ModelConstants.formatMajor else { throw OtpXtractError.invalidModel("Unsupported formatMajor") }
        guard featSet == ModelConstants.featureSetV1 else { throw OtpXtractError.invalidModel("Unsupported featureSet") }
        guard crc32(data, start: 32) == expectedCrc else { throw OtpXtractError.invalidModel("CRC32 mismatch") }
        let dirEnd = 32 + secCount * 12
        guard dirEnd <= data.count else { throw OtpXtractError.invalidModel("Section table truncated") }

        var sections: [String: [UInt8]] = [:]
        for i in 0..<secCount {
            let sOff = 32 + i * 12
            let tag = String(decoding: data[sOff..<(sOff + 4)], as: UTF8.self)
            let off = Int(readU32(data, sOff + 4))
            let len = Int(readU32(data, sOff + 8))
            guard off >= dirEnd && off + len <= data.count else {
                throw OtpXtractError.invalidModel("Section out of bounds")
            }
            if data[sOff] >= 65 && data[sOff] <= 90 && !["CANN", "LEXI", "FEAT", "TREE", "DECI"].contains(tag) {
                throw OtpXtractError.invalidModel("Unknown critical section \(tag)")
            }
            sections[tag] = Array(data[off..<(off + len)])
        }

        guard let featBuf = sections["FEAT"], featBuf.count >= 8 + 2 * ModelConstants.featureCount,
              let cannBuf = sections["CANN"],
              let lexiBuf = sections["LEXI"],
              let treeBuf = sections["TREE"], treeBuf.count >= 2,
              let deciBuf = sections["DECI"], deciBuf.count >= 24 else {
            throw OtpXtractError.invalidModel("Missing required sections")
        }

        let featCount = Int(readU16(featBuf, 0))
        let sameW = Int(readU16(featBuf, 2))
        let crossW = Int(readU16(featBuf, 4))
        guard featCount == ModelConstants.featureCount else { throw OtpXtractError.invalidModel("Unexpected featureCount") }

        for i in 0..<featCount where readU16(featBuf, 8 + 2 * i) != i {
            throw OtpXtractError.invalidModel("Unexpected FEAT ordering")
        }
        let cannTables = try CannTables(payload: cannBuf)
        let ac = try ACAutomaton(payload: lexiBuf)

        var toff = 2
        var head0: TreeHead?
        for _ in 0..<readU16(treeBuf, 0) {
            guard toff + 12 <= treeBuf.count, readU32(treeBuf, toff + 8) <= Int32.max else {
                throw OtpXtractError.invalidModel("Invalid TREE head")
            }
            let headId = readU16(treeBuf, toff)
            let treeCount = Int(readU16(treeBuf, toff + 2))
            let baseLogit = readI32(treeBuf, toff + 4)
            toff += 12
            var roots: [Int] = []
            var nodes: [TreeHead.Node] = []
            for _ in 0..<treeCount {
                guard toff < treeBuf.count else { throw OtpXtractError.invalidModel("TREE truncated") }
                let count = Int(treeBuf[toff])
                toff += 1
                guard count > 0, toff + count * 3 <= treeBuf.count else {
                    throw OtpXtractError.invalidModel("Invalid TREE length")
                }
                roots.append(nodes.count)
                for i in 0..<count {
                    let feature = treeBuf[toff]
                    let right = Int(treeBuf[toff + 2])
                    if feature != 0xFF && (feature >= featCount || right <= i || right >= count) {
                        throw OtpXtractError.invalidModel("Invalid TREE split")
                    }
                    let value = feature == 0xFF ? readI16(treeBuf, toff + 1) : Int16(right)
                    nodes.append(.init(feature: feature, threshold: treeBuf[toff + 1], rightOrLeaf: value))
                    toff += 3
                }
            }
            if headId == 0 { head0 = TreeHead(baseLogitQ10: baseLogit, roots: roots, nodes: nodes) }
        }
        guard let codeH = head0 else { throw OtpXtractError.invalidModel("Missing TREE head 0") }

        self.formatMajor = fmtMaj
        self.formatMinor = fmtMin
        self.featureSet = featSet
        self.flags = flg
        self.modelVersion = modVer
        self.unicodeVersion = uniVer
        self.sameClauseMaxWidth = sameW
        self.crossClauseMaxWidth = crossW
        self.featureCount = featCount
        self.defaultAlphanumeric = (flg & ModelConstants.flagDefaultAlphanumeric) != 0
        self.cann = cannTables
        self.automaton = ac
        self.codeHead = codeH
        self.thresholds = DecisionThresholds(
            acceptLogitQ10: readI32(deciBuf, 0),
            acceptLogitAlphaQ10: readI32(deciBuf, 4),
            conflictLogitQ10: readI32(deciBuf, 8),
            floorLogitQ10: readI32(deciBuf, 12),
            minMarginQ10: readI32(deciBuf, 16),
            maxCandidates: Int(readU16(deciBuf, 20))
        )
    }
}
