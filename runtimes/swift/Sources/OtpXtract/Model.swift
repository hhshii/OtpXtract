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
    var out = [UInt8](repeating: 0, count: outLen)
    var inp = 4
    var op = 0
    while op < outLen {
        guard inp < data.count else { throw OtpXtractError.invalidModel("LZSS flags truncated") }
        let flags = data[inp]; inp += 1
        var bit = 0
        while bit < 8 && op < outLen {
            if (flags & UInt8(1 << bit)) == 0 {
                out[op] = data[inp]; inp += 1; op += 1
            } else {
                let tok = Int(data[inp]) | (Int(data[inp + 1]) << 8)
                inp += 2
                let dist = (tok >> 4) + 1
                let mlen = (tok & 0x0F) + 3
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

final class CannTables: Sendable {
    let classStarts: [UInt32]
    let classEnds: [UInt32]
    let classVals: [UInt8]
    let classWidths: [UInt8]
    let dropStarts: [UInt32]
    let dropEnds: [UInt32]
    let ndZeros: [UInt32]
    let ndScripts: [UInt8]
    let foldRunStarts: [UInt32]
    let foldRunEnds: [UInt32]
    let foldRunStrides: [UInt8]
    let foldRunDeltas: [Int32]
    let foldSingleSrcs: [UInt32]
    let foldSingleDsts: [UInt32]
    let asciiClass: [UInt8]
    let asciiWidth: [UInt8]
    let asciiFold: [UInt32]
    let asciiDrop: [Bool]
    let asciiLut: [UInt32]

    init(payload: [UInt8]) throws {
        var off = 0
        let plen = payload.count
        func readUleb() throws -> UInt32 {
            var v: UInt32 = 0
            var sh: UInt32 = 0
            while true {
                guard off < plen else { throw OtpXtractError.invalidModel("CANN ULEB truncated") }
                let b = payload[off]; off += 1
                v |= UInt32(b & 0x7F) << sh
                if (b & 0x80) == 0 { return v }
                sh += 7
            }
        }
        func readSleb() throws -> Int32 {
            let u = try readUleb()
            return Int32(bitPattern: (u >> 1) ^ (0 &- (u & 1)))
        }

        let rangeCount = Int(try readUleb())
        var cs = [UInt32](); cs.reserveCapacity(rangeCount)
        var ce = [UInt32](); ce.reserveCapacity(rangeCount)
        var cv = [UInt8](); cv.reserveCapacity(rangeCount)
        var cw = [UInt8](); cw.reserveCapacity(rangeCount)
        var prev: UInt32 = 0
        for _ in 0..<rangeCount {
            let s = prev + (try readUleb())
            let e = s + (try readUleb())
            guard off < plen else { throw OtpXtractError.invalidModel("CANN class truncated") }
            let packed = payload[off]; off += 1
            cs.append(s); ce.append(e)
            cv.append(packed >> 2); cw.append(packed & 3)
            prev = e
        }

        let dropCount = Int(try readUleb())
        var ds = [UInt32](); ds.reserveCapacity(dropCount)
        var de = [UInt32](); de.reserveCapacity(dropCount)
        prev = 0
        for _ in 0..<dropCount {
            let s = prev + (try readUleb())
            let e = s + (try readUleb())
            ds.append(s); de.append(e)
            prev = e
        }

        let ndCount = Int(try readUleb())
        var nz = [UInt32](); nz.reserveCapacity(ndCount)
        var ns = [UInt8](); ns.reserveCapacity(ndCount)
        prev = 0
        for _ in 0..<ndCount {
            let z = prev + (try readUleb())
            guard off < plen else { throw OtpXtractError.invalidModel("CANN nd truncated") }
            let sid = payload[off]; off += 1
            nz.append(z); ns.append(sid)
            prev = z
        }

        let frCount = Int(try readUleb())
        var frs = [UInt32](); frs.reserveCapacity(frCount)
        var fre = [UInt32](); fre.reserveCapacity(frCount)
        var frst = [UInt8](); frst.reserveCapacity(frCount)
        var frd = [Int32](); frd.reserveCapacity(frCount)
        prev = 0
        for _ in 0..<frCount {
            let s = prev + (try readUleb())
            let e = s + (try readUleb())
            guard off < plen else { throw OtpXtractError.invalidModel("CANN foldRun truncated") }
            let st = payload[off]; off += 1
            let d = try readSleb()
            frs.append(s); fre.append(e); frst.append(st); frd.append(d)
            prev = s
        }

        let fsCount = Int(try readUleb())
        var fss = [UInt32](); fss.reserveCapacity(fsCount)
        var fsd = [UInt32](); fsd.reserveCapacity(fsCount)
        prev = 0
        for _ in 0..<fsCount {
            let src = prev + (try readUleb())
            let dd = try readSleb()
            let dst = UInt32(Int64(src) + Int64(dd))
            fss.append(src); fsd.append(dst)
            prev = src
        }

        var aClass = [UInt8](repeating: ModelConstants.ccOther, count: 128)
        var aWidth = [UInt8](repeating: 1, count: 128)
        var aFold = [UInt32](repeating: 0, count: 128)
        var aDrop = [Bool](repeating: false, count: 128)
        for cp in 0..<128 {
            aFold[cp] = (cp >= 65 && cp <= 90) ? UInt32(cp + 32) : UInt32(cp)
        }
        for i in 0..<dropCount {
            if ds[i] >= 128 { break }
            let e = min(Int(de[i]), 127)
            for cp in Int(ds[i])...e { aDrop[cp] = true }
        }
        for i in 0..<fsCount {
            if fss[i] < 128 { aFold[Int(fss[i])] = fsd[i] }
        }
        for i in 0..<rangeCount {
            if cs[i] >= 128 { break }
            let e = min(Int(ce[i]), 127)
            for cp in Int(cs[i])...e {
                aClass[cp] = cv[i]
                aWidth[cp] = cw[i]
            }
        }
        var aLut = [UInt32](repeating: 0, count: 128)
        for cp in 0..<128 {
            var kind: UInt32 = 0
            var f = aFold[cp]
            var cc = aClass[Int(f)]
            var w = aWidth[Int(f)]
            let up: UInt32 = (cp >= 65 && cp <= 90) ? 1 : 0
            if cp == 0x0D { kind = 4; f = 0x0A; cc = ModelConstants.ccNewline; w = 1 }
            else if aDrop[cp] { kind = 1 }
            else if cp == 0x20 || cp == 0x09 || cc == ModelConstants.ccSpace { kind = 2; f = 0x20; cc = ModelConstants.ccSpace; w = 1 }
            else if cp == 0x0A { kind = 3; f = 0x0A; cc = ModelConstants.ccNewline; w = 1 }
            else if cp >= 48 && cp <= 57 { kind = 5; f = UInt32(cp); cc = ModelConstants.ccDigit; w = 1 }
            aLut[cp] = (f & 0xFF) | (UInt32(cc) << 8) | (UInt32(w & 3) << 16) | (up << 18) | (kind << 20)
        }

        self.classStarts = cs; self.classEnds = ce; self.classVals = cv; self.classWidths = cw
        self.dropStarts = ds; self.dropEnds = de
        self.ndZeros = nz; self.ndScripts = ns
        self.foldRunStarts = frs; self.foldRunEnds = fre; self.foldRunStrides = frst; self.foldRunDeltas = frd
        self.foldSingleSrcs = fss; self.foldSingleDsts = fsd
        self.asciiClass = aClass; self.asciiWidth = aWidth; self.asciiFold = aFold; self.asciiDrop = aDrop
        self.asciiLut = aLut
    }

    @inline(__always) func isDrop(_ cp: UInt32) -> Bool {
        if cp < 128 { return asciiDrop[Int(cp)] }
        var lo = 0, hi = dropStarts.count - 1
        while lo <= hi {
            let mid = (lo + hi) >> 1
            if cp < dropStarts[mid] { hi = mid - 1 }
            else if cp > dropEnds[mid] { lo = mid + 1 }
            else { return true }
        }
        return false
    }

    @inline(__always) func ndDigit(_ cp: UInt32) -> (Int, UInt8) {
        if cp >= 48 && cp <= 57 { return (Int(cp - 48), 1) }
        if cp < 0x0660 { return (-1, 0) }
        if cp >= 0xFF10 && cp <= 0xFF19 { return (Int(cp - 0xFF10), 2) }
        var lo = 0, hi = ndZeros.count - 1
        while lo <= hi {
            let mid = (lo + hi) >> 1
            let z = ndZeros[mid]
            if cp < z { hi = mid - 1 }
            else if cp > z + 9 { lo = mid + 1 }
            else { return (Int(cp - z), ndScripts[mid]) }
        }
        return (-1, 0)
    }

    @inline(__always) func foldCp(_ cp: UInt32) -> UInt32 {
        if cp < 128 { return asciiFold[Int(cp)] }
        var lo = 0, hi = foldSingleSrcs.count - 1
        while lo <= hi {
            let mid = (lo + hi) >> 1
            let s = foldSingleSrcs[mid]
            if cp < s { hi = mid - 1 }
            else if cp > s { lo = mid + 1 }
            else { return foldSingleDsts[mid] }
        }
        lo = 0; hi = foldRunStarts.count - 1
        while lo <= hi {
            let mid = (lo + hi) >> 1
            if cp < foldRunStarts[mid] { hi = mid - 1 }
            else if cp > foldRunEnds[mid] { lo = mid + 1 }
            else {
                let stride = UInt32(foldRunStrides[mid])
                if (cp - foldRunStarts[mid]) % stride == 0 {
                    return UInt32(Int64(cp) + Int64(foldRunDeltas[mid]))
                }
                return cp
            }
        }
        return cp
    }

    @inline(__always) func classify(_ cp: UInt32) -> (UInt8, UInt8) {
        if cp < 128 { return (asciiClass[Int(cp)], asciiWidth[Int(cp)]) }
        var lo = 0, hi = classStarts.count - 1
        while lo <= hi {
            let mid = (lo + hi) >> 1
            if cp < classStarts[mid] { hi = mid - 1 }
            else if cp > classEnds[mid] { lo = mid + 1 }
            else { return (classVals[mid], classWidths[mid]) }
        }
        return (ModelConstants.ccOther, 1)
    }
}

final class ACAutomaton: Sendable {
    let numStates: Int
    let rootNext: [Int32]
    let denseMap: [Int32]
    let denseTables: [[Int32]]
    let denseBase: [Int]
    let denseLen: [Int]
    let edgeStart: [Int32]
    let edgeByte: [UInt8]
    let edgeNext: [Int32]
    let fail: [Int32]
    let outStart: [Int32]
    let outCatMask: [UInt32]
    let outCpLen: [UInt8]
    let outFlags: [UInt8]

    init(payload: [UInt8]) throws {
        guard payload.count >= 6 else { throw OtpXtractError.invalidModel("LEXI truncated") }
        let entryCount = Int(readU32(payload, 2))
        var off = 6

        var firstChild: [Int32] = [-1]
        var lastChild: [Int32] = [-1]
        var nextSib: [Int32] = [-1]
        var nodeByte: [UInt8] = [0]
        var nodeOuts: [[(UInt32, UInt8, UInt8)]] = [[]]
        firstChild.reserveCapacity(12000)
        lastChild.reserveCapacity(12000)
        nextSib.reserveCapacity(12000)
        nodeByte.reserveCapacity(12000)
        nodeOuts.reserveCapacity(12000)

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
                catMask = UInt32(1) << UInt32(meta & 0x3F)
            } else {
                guard off + 3 <= payload.count else { throw OtpXtractError.invalidModel("LEXI mask truncated") }
                catMask = readU24(payload, off)
                off += 3
            }
            guard plen <= prevTerm.count && off + slen <= payload.count else {
                throw OtpXtractError.invalidModel("LEXI term bounds")
            }
            var term = [UInt8]()
            term.reserveCapacity(plen + slen)
            if plen > 0 { term.append(contentsOf: prevTerm[0..<plen]) }
            if slen > 0 { term.append(contentsOf: payload[off..<(off + slen)]) }
            off += slen
            prevTerm = term
            var cpLen: UInt8 = 0
            for b in term { if (b & 0xC0) != 0x80 { cpLen &+= 1 } }

            var state = 0
            for b in term {
                let lc = Int(lastChild[state])
                if lc >= 0 && nodeByte[lc] == b {
                    state = lc
                } else {
                    let nxt = firstChild.count
                    firstChild.append(-1)
                    lastChild.append(-1)
                    nextSib.append(-1)
                    nodeByte.append(b)
                    nodeOuts.append([])
                    if lc >= 0 { nextSib[lc] = Int32(nxt) }
                    else { firstChild[state] = Int32(nxt) }
                    lastChild[state] = Int32(nxt)
                    state = nxt
                }
            }
            nodeOuts[state].append((catMask, cpLen, flags))
        }

        let nStates = firstChild.count
        var eStart = [Int32](repeating: 0, count: nStates + 1)
        var eByte = [UInt8](); eByte.reserveCapacity(nStates)
        var eNext = [Int32](); eNext.reserveCapacity(nStates)
        for s in 0..<nStates {
            eStart[s] = Int32(eByte.count)
            var c = Int(firstChild[s])
            while c >= 0 {
                eByte.append(nodeByte[c])
                eNext.append(Int32(c))
                c = Int(nextSib[c])
            }
        }
        eStart[nStates] = Int32(eByte.count)

        var rNext = [Int32](repeating: 0, count: 256)
        for k in Int(eStart[0])..<Int(eStart[1]) {
            rNext[Int(eByte[k])] = eNext[k]
        }

        var dMap = [Int32](repeating: -1, count: nStates)
        var dTables: [[Int32]] = []
        var dBase: [Int] = []
        var dLen: [Int] = []
        for k in Int(eStart[0])..<Int(eStart[1]) {
            let child = Int(eNext[k])
            let lo = Int(eStart[child])
            let hi = Int(eStart[child + 1])
            if hi - lo >= 16 {
                let minB = Int(eByte[lo])
                let maxB = Int(eByte[hi - 1])
                if minB >= 0x80 && maxB <= 0xBF {
                    var tbl = [Int32](repeating: 0, count: 64)
                    for j in lo..<hi { tbl[Int(eByte[j]) - 0x80] = eNext[j] }
                    dMap[child] = Int32(dTables.count)
                    dTables.append(tbl); dBase.append(0x80); dLen.append(64)
                } else {
                    var tbl = [Int32](repeating: 0, count: 256)
                    for j in lo..<hi { tbl[Int(eByte[j])] = eNext[j] }
                    dMap[child] = Int32(dTables.count)
                    dTables.append(tbl); dBase.append(0); dLen.append(256)
                }
            }
        }

        var fLink = [Int32](repeating: 0, count: nStates)
        var queue = [Int32](repeating: 0, count: nStates)
        var qHead = 0, qTail = 0
        for k in Int(eStart[0])..<Int(eStart[1]) {
            let v = eNext[k]
            fLink[Int(v)] = 0
            queue[qTail] = v; qTail += 1
        }

        @inline(__always) func findEdge(_ st: Int, _ b: UInt8) -> Int32 {
            if st == 0 { return rNext[Int(b)] }
            var lo = Int(eStart[st]), hi = Int(eStart[st + 1]) - 1
            while lo <= hi {
                let mid = (lo + hi) >> 1
                let mb = eByte[mid]
                if mb == b { return eNext[mid] }
                if mb < b { lo = mid + 1 } else { hi = mid - 1 }
            }
            return 0
        }

        while qHead < qTail {
            let u = Int(queue[qHead]); qHead += 1
            for k in Int(eStart[u])..<Int(eStart[u + 1]) {
                let b = eByte[k]
                let v = Int(eNext[k])
                var f = Int(fLink[u])
                while f != 0 && findEdge(f, b) == 0 { f = Int(fLink[f]) }
                let fv = Int(findEdge(f, b))
                fLink[v] = Int32(fv)
                if !nodeOuts[fv].isEmpty {
                    for item in nodeOuts[fv] {
                        if !nodeOuts[v].contains(where: { $0.0 == item.0 && $0.1 == item.1 && $0.2 == item.2 }) {
                            nodeOuts[v].append(item)
                        }
                    }
                }
                queue[qTail] = Int32(v); qTail += 1
            }
        }

        var oStart = [Int32](repeating: 0, count: nStates + 1)
        var oMask: [UInt32] = []
        var oLen: [UInt8] = []
        var oFlags: [UInt8] = []
        for s in 0..<nStates {
            oStart[s] = Int32(oMask.count)
            let sorted = nodeOuts[s].sorted {
                if $0.1 != $1.1 { return $0.1 < $1.1 }
                if $0.2 != $1.2 { return $0.2 < $1.2 }
                return $0.0 < $1.0
            }
            for (cm, cl, fl) in sorted {
                oMask.append(cm); oLen.append(cl); oFlags.append(fl)
            }
        }
        oStart[nStates] = Int32(oMask.count)

        self.numStates = nStates
        self.rootNext = rNext
        self.denseMap = dMap
        self.denseTables = dTables
        self.denseBase = dBase
        self.denseLen = dLen
        self.edgeStart = eStart
        self.edgeByte = eByte
        self.edgeNext = eNext
        self.fail = fLink
        self.outStart = oStart
        self.outCatMask = oMask
        self.outCpLen = oLen
        self.outFlags = oFlags
    }

    @inline(__always) func step(_ startState: Int, _ b: UInt8) -> Int {
        var state = startState
        while true {
            if state == 0 { return Int(rootNext[Int(b)]) }
            let dIdx = Int(denseMap[state])
            if dIdx >= 0 {
                let rel = Int(b) - denseBase[dIdx]
                if rel >= 0 && rel < denseLen[dIdx] {
                    let nxt = Int(denseTables[dIdx][rel])
                    if nxt != 0 { return nxt }
                } else {
                    for k in Int(edgeStart[state])..<Int(edgeStart[state + 1]) {
                        if edgeByte[k] == b { return Int(edgeNext[k]) }
                    }
                }
                state = Int(fail[state])
                continue
            }
            let lo = Int(edgeStart[state])
            let hi = Int(edgeStart[state + 1])
            if hi - lo <= 8 {
                for k in lo..<hi {
                    if edgeByte[k] == b { return Int(edgeNext[k]) }
                }
            } else {
                var l = lo, r = hi - 1
                while l <= r {
                    let mid = (l + r) >> 1
                    let mb = edgeByte[mid]
                    if mb == b { return Int(edgeNext[mid]) }
                    if mb < b { l = mid + 1 } else { r = mid - 1 }
                }
            }
            state = Int(fail[state])
        }
    }
}

final class TreeHead: Sendable {
    let treeCount: Int
    let baseLogitQ10: Int32
    let treeOffsets: [Int32]
    let featIdx: [UInt8]
    let threshold: [UInt8]
    let rightOrLeaf: [Int32]

    init(treeCount: Int, baseLogitQ10: Int32, treeOffsets: [Int32], featIdx: [UInt8], threshold: [UInt8], rightOrLeaf: [Int32]) {
        self.treeCount = treeCount
        self.baseLogitQ10 = baseLogitQ10
        self.treeOffsets = treeOffsets
        self.featIdx = featIdx
        self.threshold = threshold
        self.rightOrLeaf = rightOrLeaf
    }

    func scoreQ10(_ features: [UInt8]) -> Int32 {
        var total = baseLogitQ10
        features.withUnsafeBufferPointer { fBuf in
            featIdx.withUnsafeBufferPointer { fiBuf in
                threshold.withUnsafeBufferPointer { thBuf in
                    rightOrLeaf.withUnsafeBufferPointer { rolBuf in
                        for root32 in treeOffsets {
                            let root = Int(root32)
                            var node = root
                            while true {
                                let fi = fiBuf[node]
                                if fi == 0xFF {
                                    total &+= rolBuf[node]
                                    break
                                }
                                if fBuf[Int(fi)] <= thBuf[node] {
                                    node &+= 1
                                } else {
                                    node = root &+ Int(rolBuf[node])
                                }
                            }
                        }
                    }
                }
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

        guard let featBuf = sections["FEAT"], featBuf.count >= 8,
              let cannBuf = sections["CANN"],
              let lexiBuf = sections["LEXI"],
              let treeBuf = sections["TREE"],
              let deciBuf = sections["DECI"], deciBuf.count >= 24 else {
            throw OtpXtractError.invalidModel("Missing required sections")
        }

        let featCount = Int(readU16(featBuf, 0))
        let sameW = Int(readU16(featBuf, 2))
        let crossW = Int(readU16(featBuf, 4))
        guard featCount == ModelConstants.featureCount else { throw OtpXtractError.invalidModel("Unexpected featureCount") }

        let cannTables = try CannTables(payload: cannBuf)
        let ac = try ACAutomaton(payload: lexiBuf)

        var toff = 0
        let headCount = Int(readU16(treeBuf, toff)); toff += 2
        var head0: TreeHead? = nil
        for _ in 0..<headCount {
            let headId = Int(readU16(treeBuf, toff))
            let treeCount = Int(readU16(treeBuf, toff + 2))
            let baseLogit = readI32(treeBuf, toff + 4)
            toff += 12
            var tOffsets: [Int32] = []
            var fIdx: [UInt8] = []
            var thr: [UInt8] = []
            var rol: [Int32] = []
            for _ in 0..<treeCount {
                let nodeCount = Int(treeBuf[toff]); toff += 1
                tOffsets.append(Int32(fIdx.count))
                for _ in 0..<nodeCount {
                    let fi = treeBuf[toff]
                    if fi == 0xFF {
                        fIdx.append(0xFF); thr.append(0); rol.append(Int32(readI16(treeBuf, toff + 1)))
                    } else {
                        fIdx.append(fi); thr.append(treeBuf[toff + 1]); rol.append(Int32(treeBuf[toff + 2]))
                    }
                    toff += 3
                }
            }
            if headId == 0 {
                head0 = TreeHead(treeCount: treeCount, baseLogitQ10: baseLogit, treeOffsets: tOffsets, featIdx: fIdx, threshold: thr, rightOrLeaf: rol)
            }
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
