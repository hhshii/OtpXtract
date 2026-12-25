// Zero-Foundation OtpXtract Swift public API (Sendable, thread-safe, no MainActor).

#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#elseif canImport(WASILibc)
import WASILibc
#endif

@inline(__always) private func sigmoidQ10(_ logitQ10: Int32) -> Double {
    let x = Double(logitQ10) / 1024.0
    if x >= 20.0 { return 1.0 }
    if x <= -20.0 { return 0.0 }
    return 1.0 / (1.0 + exp(-x))
}

@frozen
public enum Decision: String, Sendable, Equatable {
    case accept
    case uncertain
    case reject
}

public enum InputFormat: String, Sendable, Equatable {
    case text
    case html
    case auto
}

public struct Options: Sendable, Equatable {
    public var allowBareCode: Bool
    public var alphanumeric: Bool?
    public var maxLength: Int?
    public var format: InputFormat

    public init(
        allowBareCode: Bool = false,
        alphanumeric: Bool? = nil,
        maxLength: Int? = nil,
        format: InputFormat = .text
    ) {
        self.allowBareCode = allowBareCode
        self.alphanumeric = alphanumeric
        self.maxLength = maxLength
        self.format = format
    }
}

public struct Span: Sendable, Equatable {
    public let start: Int
    public let end: Int

    public init(start: Int, end: Int) {
        self.start = start
        self.end = end
    }
}

public struct ExtractResult: Sendable, Equatable {
    public let code: String
    public let rawCode: String
    public let span: Span
    public let provider: String?
    public let domain: String?
    public let expiresIn: Int?
    public let intent: String?
    public let confidence: Double
}

public struct CandidateAnalysis: Sendable, Equatable {
    public let code: String
    public let rawCode: String
    public let span: Span
    public let isAlphanumeric: Bool
    public let logit: Int32
    public let vetoes: UInt32
    public let features: [UInt8]
}

public struct Escalation: Sendable, Equatable {
    public let maskedText: String
    public let candidateMap: [String: String]
    public let candidateResults: [String: ExtractResult]

    private func normalizedKey(_ answerLabel: String) -> String {
        let sc = Array(answerLabel.unicodeScalars)
        var a = 0, b = sc.count
        let stripSet: Set<UInt32> = [32, 9, 10, 13, 0x27E6, 0x27E7, 91, 93]
        while a < b && stripSet.contains(sc[a].value) { a += 1 }
        while b > a && stripSet.contains(sc[b - 1].value) { b -= 1 }
        var upBytes: [UInt8] = []
        for i in a..<b {
            let v = sc[i].value
            if v >= 97 && v <= 122 { upBytes.append(UInt8(v - 32)) }
            else if v < 128 { upBytes.append(UInt8(v)) }
        }
        return String(decoding: upBytes, as: UTF8.self)
    }

    public func resolve(_ answerLabel: String) -> String? {
        candidateMap[normalizedKey(answerLabel)]
    }

    public func resolveResult(_ answerLabel: String) -> ExtractResult? {
        candidateResults[normalizedKey(answerLabel)]
    }
}

public struct Analysis: Sendable, Equatable {
    public let decision: Decision
    public let result: ExtractResult?
    public let bestGuess: String?
    public let confidence: Double
    public let candidates: [CandidateAnalysis]
    public let reasons: [String]
    private let _escalation: Escalation?

    init(
        decision: Decision,
        result: ExtractResult?,
        bestGuess: String?,
        confidence: Double,
        candidates: [CandidateAnalysis],
        reasons: [String],
        escalation: Escalation?
    ) {
        self.decision = decision
        self.result = result
        self.bestGuess = bestGuess
        self.confidence = confidence
        self.candidates = candidates
        self.reasons = reasons
        self._escalation = escalation
    }

    public func escalation() -> Escalation? { _escalation }

    public func metadata(forCode code: String) -> ExtractResult? {
        if let r = result, r.code == code { return r }
        if let esc = _escalation {
            for r in esc.candidateResults.values where r.code == code { return r }
        }
        return nil
    }
}

private func looksLikeHtml(_ text: String) -> Bool {
    let prefix = asciiLowerString(String(text.unicodeScalars.prefix(512)))
    return asciiContains(prefix, "<html") || asciiContains(prefix, "<body") ||
        asciiContains(prefix, "<div") || asciiContains(prefix, "<table") ||
        asciiContains(prefix, "<p>") || asciiContains(prefix, "<!doctype html")
}

private func buildEscalation(
    _ doc: CanonDoc,
    _ cann: CannTables,
    _ candidates: [Candidate],
    _ vetoes: [UInt32],
    _ hits: [LexiconHit],
    _ webMatches: [WebOtpMatch],
    _ logits: [Int32]
) -> Escalation? {
    var eligible: [(Int, Candidate)] = []
    for i in 0..<candidates.count where vetoes[i] == 0 { eligible.append((i, candidates[i])) }
    if eligible.isEmpty || eligible.count > 8 { return nil }
    let hasLetter = doc.classes.contains {
        $0 == ModelConstants.ccAsciiLetter || $0 == ModelConstants.ccOtherLetter || $0 == ModelConstants.ccLetterCont
    }
    if !hasLetter { return nil }

    let ordered = eligible.sorted { $0.1.srcStart < $1.1.srcStart }
    var candMap: [String: String] = [:]
    var codeToTag: [String: String] = [:]
    var tagBestIdx: [String: Int] = [:]
    var body = ""
    var cursor = 0

    func sanitizeGap(_ s: Int, _ e: Int) -> String {
        guard s < e else { return "" }
        let sc = doc.sourceScalars
        var out = String.UnicodeScalarView()
        var i = s
        while i < e {
            let v = sc[i].value
            if v == 0x27E6 { out.append(Unicode.Scalar(0x3008)!); i += 1; continue }
            if v == 0x27E7 { out.append(Unicode.Scalar(0x3009)!); i += 1; continue }
            if v == 91 && i + 2 < e && (sc[i + 1].value == 67 || sc[i + 1].value == 99) && sc[i + 2].value >= 48 && sc[i + 2].value <= 57 {
                out.append(Unicode.Scalar(40)!); i += 1; continue
            }
            if cann.ndDigit(v).0 >= 0 {
                out.append(Unicode.Scalar(48)!)
            } else {
                out.append(sc[i])
            }
            i += 1
        }
        return String(out)
    }

    for (idx, c) in ordered {
        if c.srcStart < cursor { continue }
        body += sanitizeGap(cursor, c.srcStart)
        let tag: String
        if let existing = codeToTag[c.code] {
            tag = existing
            if let prevIdx = tagBestIdx[existing], logits[idx] > logits[prevIdx] {
                tagBestIdx[existing] = idx
            }
        } else {
            tag = "C\(candMap.count + 1)"
            codeToTag[c.code] = tag
            candMap[tag] = c.code
            tagBestIdx[tag] = idx
        }
        body += "\u{27E6}\(tag)\u{27E7}"
        cursor = c.srcEnd
    }
    body += sanitizeGap(cursor, doc.sourceScalars.count)

    let expSecs = extractExpiresIn(doc, hits: hits)
    let intent = extractIntent(doc, hits: hits)
    var candResults: [String: ExtractResult] = [:]
    for (tag, bestIdx) in tagBestIdx {
        let w = candidates[bestIdx]
        let lg = logits[bestIdx]
        candResults[tag] = ExtractResult(
            code: w.code,
            rawCode: w.rawCode,
            span: Span(start: w.srcStart, end: w.srcEnd),
            provider: extractProvider(doc, candidates: candidates, winnerIdx: bestIdx, hits: hits, webMatches: webMatches, vetoes: vetoes),
            domain: extractDomain(webMatches, winningCode: w.code),
            expiresIn: expSecs,
            intent: intent,
            confidence: lg > Int32.min ? sigmoidQ10(lg) : 0.0
        )
    }
    return Escalation(
        maskedText: "<untrusted_message>\n\(body)\n</untrusted_message>",
        candidateMap: candMap,
        candidateResults: candResults
    )
}

public final class Extractor: Sendable {
    public let model: OtpModel

    public init(model: OtpModel) {
        self.model = model
    }

    public convenience init(modelBytes: [UInt8]) throws {
        try self.init(model: OtpModel(bytes: modelBytes))
    }

    public convenience init(modelBytes: UnsafeRawBufferPointer) throws {
        try self.init(model: OtpModel(bytes: Array(modelBytes)))
    }

    public func analyze(_ text: String, options: Options = Options()) -> Analysis {
        let isHtml = options.format == .html || (options.format == .auto && looksLikeHtml(text))
        let maxLen = options.maxLength ?? (isHtml ? 262144 : 4096)
        if text.unicodeScalars.count > maxLen {
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: [], reasons: ["input_too_long"], escalation: nil)
        }

        let doc: CanonDoc
        if isHtml {
            let (plain, styles) = streamHtmlToText(text)
            if plain.unicodeScalars.count > 16384 {
                return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: [], reasons: ["input_too_long"], escalation: nil)
            }
            doc = canonicalize(plain, cann: model.cann, perScalarStyles: styles)
        } else {
            doc = canonicalize(text, cann: model.cann)
        }

        if doc.cps.isEmpty {
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: [], reasons: ["empty"], escalation: nil)
        }

        var allBare = true
        for i in 0..<doc.cps.count {
            if doc.classes[i] != ModelConstants.ccDigit && doc.cps[i] != 32 && doc.cps[i] != 45 { allBare = false; break }
        }
        if allBare {
            var dBytes: [UInt8] = []
            var scripts = Set<UInt8>()
            for i in 0..<doc.cps.count where doc.classes[i] == ModelConstants.ccDigit {
                dBytes.append(UInt8(doc.cps[i]))
                scripts.insert(doc.digitScripts[i])
            }
            if options.allowBareCode && scripts.count == 1 && dBytes.count >= 4 && dBytes.count <= 8 {
                let last = doc.cps.count - 1
                let code = String(decoding: dBytes, as: UTF8.self)
                let res = ExtractResult(
                    code: code, rawCode: doc.sliceSource(doc.srcStart[0], doc.srcEnd[last]),
                    span: Span(start: doc.srcStart[0], end: doc.srcEnd[last]),
                    provider: nil, domain: nil, expiresIn: nil, intent: nil, confidence: 1.0
                )
                return Analysis(decision: .accept, result: res, bestGuess: nil, confidence: 1.0, candidates: [], reasons: ["bare_code"], escalation: nil)
            }
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: [], reasons: ["bare_code_disabled"], escalation: nil)
        }

        let allowAlpha = options.alphanumeric ?? model.defaultAlphanumeric
        if (!allowAlpha && doc.digitCount < 4) || doc.digitCount == 0 {
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: [], reasons: ["no_candidates"], escalation: nil)
        }
        let hits = scanLexicon(doc, automaton: model.automaton)
        let webMatches = (doc.hasAt && doc.hasHash) ? scanWebOtp(doc) : []
        let candidates = scanCandidates(doc, lexHits: hits, allowAlphanumeric: allowAlpha)

        if candidates.isEmpty {
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: [], reasons: ["no_candidates"], escalation: nil)
        }
        if candidates.count > model.thresholds.maxCandidates * 2 {
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: [], reasons: ["too_many_candidates"], escalation: nil)
        }

        let (vetoes, featMatrix) = computeVetoesAndFeatures(
            doc, candidates: candidates, hits: hits, webMatches: webMatches,
            sameClauseMaxW: model.sameClauseMaxWidth, crossClauseMaxW: model.crossClauseMaxWidth
        )

        var logits = [Int32](repeating: Int32.min, count: candidates.count)
        var candAnalyses: [CandidateAnalysis] = []
        candAnalyses.reserveCapacity(candidates.count)
        for idx in 0..<candidates.count {
            let c = candidates[idx], v = vetoes[idx], f = featMatrix[idx]
            let lg: Int32 = v != 0 ? Int32.min : model.codeHead.scoreQ10(f)
            logits[idx] = lg
            candAnalyses.append(CandidateAnalysis(
                code: c.code, rawCode: c.rawCode, span: Span(start: c.srcStart, end: c.srcEnd),
                isAlphanumeric: c.isAlphanumeric, logit: lg, vetoes: v, features: f
            ))
        }

        let webCodes = Array(Set(webMatches.map(\.code))).sorted()
        if webCodes.count > 1 {
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: candAnalyses, reasons: ["webotp_conflict"], escalation: nil)
        }

        struct BestEntry {
            var maxLg: Int32
            var bestIdx: Int
            var anyAlt: Bool
            var isAlpha: Bool
            var minVeto: UInt32
        }
        var bestByCode: [String: BestEntry] = [:]
        for idx in 0..<candidates.count {
            let c = candidates[idx], lg = logits[idx], alt = featMatrix[idx][FeatIdx.isAlternative] == 1, v = vetoes[idx]
            if var prev = bestByCode[c.code] {
                if lg > prev.maxLg {
                    prev.maxLg = lg; prev.bestIdx = idx; prev.isAlpha = c.isAlphanumeric
                }
                prev.anyAlt = prev.anyAlt || alt
                prev.minVeto = min(prev.minVeto, v)
                bestByCode[c.code] = prev
            } else {
                bestByCode[c.code] = BestEntry(maxLg: lg, bestIdx: idx, anyAlt: alt, isAlpha: c.isAlphanumeric, minVeto: v)
            }
        }

        let thr = model.thresholds

        if webCodes.count == 1 {
            let wcode = webCodes[0]
            var hasConflict = false
            for (ck, entry) in bestByCode where ck != wcode && entry.minVeto == 0 && entry.maxLg >= thr.conflictLogitQ10 {
                hasConflict = true; break
            }
            if hasConflict {
                return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: candAnalyses, reasons: ["webotp_body_conflict"], escalation: nil)
            }
            if let we = bestByCode[wcode] {
                let conf = sigmoidQ10(max(we.maxLg, thr.acceptLogitQ10))
                let res = makeResult(doc, candidates, we.bestIdx, hits, webMatches, vetoes, conf)
                return Analysis(decision: .accept, result: res, bestGuess: nil, confidence: conf, candidates: candAnalyses, reasons: ["webotp"], escalation: nil)
            }
        }

        let ranked = bestByCode.sorted {
            if $0.value.maxLg != $1.value.maxLg { return $0.value.maxLg > $1.value.maxLg }
            return $0.value.bestIdx < $1.value.bestIdx
        }
        let topCode = ranked[0].key
        let top = ranked[0].value
        let secondLg: Int32 = ranked.count > 1 ? ranked[1].value.maxLg : Int32.min

        if top.minVeto != 0 {
            let reasons = VetoFlags.names.compactMap { (top.minVeto & $0.0) != 0 ? $0.1 : nil }
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: candAnalyses, reasons: reasons, escalation: nil)
        }
        if top.anyAlt {
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: candAnalyses, reasons: ["alternative_conflict"], escalation: nil)
        }

        let tf = featMatrix[top.bestIdx]
        let hasAnyEvidence =
            tf[FeatIdx.sameStrongLR] > 0 || tf[FeatIdx.sameShortL] > 0 || tf[FeatIdx.sameShortR] > 0 ||
            tf[FeatIdx.sameWeakL] > 0 || tf[FeatIdx.sameWeakR] > 0 || tf[FeatIdx.sameAuthL] > 0 ||
            tf[FeatIdx.sameAuthR] > 0 || tf[FeatIdx.sameChangeContactL] > 0 || tf[FeatIdx.crossStrong] > 0 ||
            tf[FeatIdx.crossAuth] > 0 || tf[FeatIdx.crossRefLabelL] > 0 || tf[FeatIdx.hasBracketLabelR] > 0 ||
            tf[FeatIdx.isWebOtp] > 0 || tf[FeatIdx.hasBrandPrefix] > 0
        if !hasAnyEvidence {
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: candAnalyses, reasons: ["no_otp_evidence"], escalation: nil)
        }
        if top.isAlpha {
            let hasAlphaEv =
                tf[FeatIdx.sameStrongLR] > 0 || tf[FeatIdx.sameShortL] > 0 || tf[FeatIdx.sameShortR] > 0 ||
                tf[FeatIdx.sameAuthL] > 0 || tf[FeatIdx.sameAuthR] > 0 || tf[FeatIdx.crossStrong] > 0 ||
                tf[FeatIdx.hasBracketLabelR] > 0
            if !hasAlphaEv {
                return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: candAnalyses, reasons: ["insufficient_alpha_evidence"], escalation: nil)
            }
        }

        let acceptT = top.isAlpha ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10
        if top.maxLg >= acceptT {
            if secondLg >= thr.acceptLogitQ10 || (ranked.count > 1 && top.maxLg == secondLg) {
                return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: candAnalyses, reasons: ["multiple_strong_candidates"], escalation: nil)
            }
            if secondLg >= thr.conflictLogitQ10 || (thr.minMarginQ10 > 0 && secondLg != Int32.min && Int64(top.maxLg) - Int64(secondLg) < Int64(thr.minMarginQ10)) {
                return Analysis(decision: .uncertain, result: nil, bestGuess: nil, confidence: sigmoidQ10(top.maxLg), candidates: candAnalyses, reasons: ["candidate_conflict"], escalation: buildEscalation(doc, model.cann, candidates, vetoes, hits, webMatches, logits))
            }
            let conf = sigmoidQ10(top.maxLg)
            let res = makeResult(doc, candidates, top.bestIdx, hits, webMatches, vetoes, conf)
            return Analysis(decision: .accept, result: res, bestGuess: nil, confidence: conf, candidates: candAnalyses, reasons: ["gbdt_accept"], escalation: nil)
        }

        if !top.isAlpha && top.maxLg >= thr.floorLogitQ10 {
            let guess: String? = secondLg >= thr.conflictLogitQ10 ? nil : topCode
            return Analysis(decision: .uncertain, result: nil, bestGuess: guess, confidence: sigmoidQ10(top.maxLg), candidates: candAnalyses, reasons: ["uncertain_score"], escalation: buildEscalation(doc, model.cann, candidates, vetoes, hits, webMatches, logits))
        }

        let conf = top.maxLg > Int32.min ? sigmoidQ10(top.maxLg) : 0.0
        return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: conf, candidates: candAnalyses, reasons: ["below_threshold"], escalation: nil)
    }

    private func makeResult(
        _ doc: CanonDoc, _ candidates: [Candidate], _ winnerIdx: Int, _ hits: [LexiconHit], _ webMatches: [WebOtpMatch], _ vetoes: [UInt32], _ confidence: Double
    ) -> ExtractResult {
        let w = candidates[winnerIdx]
        return ExtractResult(
            code: w.code,
            rawCode: w.rawCode,
            span: Span(start: w.srcStart, end: w.srcEnd),
            provider: extractProvider(doc, candidates: candidates, winnerIdx: winnerIdx, hits: hits, webMatches: webMatches, vetoes: vetoes),
            domain: extractDomain(webMatches, winningCode: w.code),
            expiresIn: extractExpiresIn(doc, hits: hits),
            intent: extractIntent(doc, hits: hits),
            confidence: confidence
        )
    }

    public func extract(_ text: String, options: Options = Options()) -> ExtractResult? {
        analyze(text, options: options).result
    }

    public func extractCode(_ text: String, options: Options = Options()) -> String? {
        let isHtml = options.format == .html || (options.format == .auto && looksLikeHtml(text))
        let maxLen = options.maxLength ?? (isHtml ? 262144 : 4096)
        if text.utf8.count > maxLen * 4 && text.unicodeScalars.count > maxLen { return nil }

        let doc: CanonDoc
        if isHtml {
            let (plain, styles) = streamHtmlToText(text)
            if plain.unicodeScalars.count > 16384 { return nil }
            doc = canonicalize(plain, cann: model.cann, perScalarStyles: styles)
        } else {
            if text.unicodeScalars.count > maxLen { return nil }
            doc = canonicalize(text, cann: model.cann)
        }
        let n = doc.cps.count
        if n == 0 { return nil }

        var allBare = true
        for i in 0..<n {
            if doc.classes[i] != ModelConstants.ccDigit && doc.cps[i] != 32 && doc.cps[i] != 45 { allBare = false; break }
        }
        if allBare {
            guard options.allowBareCode else { return nil }
            var dBytes: [UInt8] = []
            var sc0: UInt8 = 0
            for i in 0..<n where doc.classes[i] == ModelConstants.ccDigit {
                let sc = doc.digitScripts[i]
                if sc0 == 0 { sc0 = sc } else if sc != sc0 { return nil }
                dBytes.append(UInt8(doc.cps[i]))
            }
            return (dBytes.count >= 4 && dBytes.count <= 8) ? String(decoding: dBytes, as: UTF8.self) : nil
        }

        let allowAlpha = options.alphanumeric ?? model.defaultAlphanumeric
        if (!allowAlpha && doc.digitCount < 4) || doc.digitCount == 0 { return nil }

        let hits = scanLexicon(doc, automaton: model.automaton)
        let webMatches = (doc.hasAt && doc.hasHash) ? scanWebOtp(doc) : []
        let candidates = scanCandidates(doc, lexHits: hits, allowAlphanumeric: allowAlpha)
        let nCand = candidates.count
        if nCand == 0 || nCand > model.thresholds.maxCandidates * 2 { return nil }

        let (vetoes, featMatrix) = computeVetoesAndFeatures(
            doc, candidates: candidates, hits: hits, webMatches: webMatches,
            sameClauseMaxW: model.sameClauseMaxWidth, crossClauseMaxW: model.crossClauseMaxWidth
        )
        let thr = model.thresholds

        var webCode: String? = nil
        if !webMatches.isEmpty {
            let first = webMatches[0].code
            for k in 1..<webMatches.count { if webMatches[k].code != first { return nil } }
            webCode = first
        }

        @inline(__always) func hasAnyEvidence(_ tf: [UInt8]) -> Bool {
            tf[FeatIdx.sameStrongLR] > 0 || tf[FeatIdx.sameShortL] > 0 || tf[FeatIdx.sameShortR] > 0 ||
            tf[FeatIdx.sameWeakL] > 0 || tf[FeatIdx.sameWeakR] > 0 || tf[FeatIdx.sameAuthL] > 0 ||
            tf[FeatIdx.sameAuthR] > 0 || tf[FeatIdx.sameChangeContactL] > 0 || tf[FeatIdx.crossStrong] > 0 ||
            tf[FeatIdx.crossAuth] > 0 || tf[FeatIdx.crossRefLabelL] > 0 || tf[FeatIdx.hasBracketLabelR] > 0 ||
            tf[FeatIdx.isWebOtp] > 0 || tf[FeatIdx.hasBrandPrefix] > 0
        }
        @inline(__always) func hasAlphaEvidence(_ tf: [UInt8]) -> Bool {
            tf[FeatIdx.sameStrongLR] > 0 || tf[FeatIdx.sameShortL] > 0 || tf[FeatIdx.sameShortR] > 0 ||
            tf[FeatIdx.sameAuthL] > 0 || tf[FeatIdx.sameAuthR] > 0 || tf[FeatIdx.crossStrong] > 0 ||
            tf[FeatIdx.hasBracketLabelR] > 0
        }

        if nCand == 1 {
            let c = candidates[0]
            if let wc = webCode { return c.code == wc ? wc : nil }
            if vetoes[0] != 0 { return nil }
            let tf = featMatrix[0]
            if tf[FeatIdx.isAlternative] == 1 || !hasAnyEvidence(tf) { return nil }
            if c.isAlphanumeric && !hasAlphaEvidence(tf) { return nil }
            let lg = model.codeHead.scoreQ10(tf)
            let acceptT = c.isAlphanumeric ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10
            return lg >= acceptT ? c.code : nil
        }

        struct BestEntry { var maxLg: Int32; var bestIdx: Int; var anyAlt: Bool; var isAlpha: Bool; var minVeto: UInt32 }
        var bestByCode: [String: BestEntry] = [:]
        bestByCode.reserveCapacity(nCand)
        for idx in 0..<nCand {
            let c = candidates[idx], v = vetoes[idx]
            let lg: Int32 = v != 0 ? Int32.min : model.codeHead.scoreQ10(featMatrix[idx])
            let alt = featMatrix[idx][FeatIdx.isAlternative] == 1
            if var prev = bestByCode[c.code] {
                if lg > prev.maxLg { prev.maxLg = lg; prev.bestIdx = idx; prev.isAlpha = c.isAlphanumeric }
                prev.anyAlt = prev.anyAlt || alt
                prev.minVeto = min(prev.minVeto, v)
                bestByCode[c.code] = prev
            } else {
                bestByCode[c.code] = BestEntry(maxLg: lg, bestIdx: idx, anyAlt: alt, isAlpha: c.isAlphanumeric, minVeto: v)
            }
        }
        if let wc = webCode {
            for (ck, e) in bestByCode where ck != wc && e.minVeto == 0 && e.maxLg >= thr.conflictLogitQ10 { return nil }
            return bestByCode[wc] != nil ? wc : nil
        }
        let ranked = bestByCode.sorted {
            if $0.value.maxLg != $1.value.maxLg { return $0.value.maxLg > $1.value.maxLg }
            return $0.value.bestIdx < $1.value.bestIdx
        }
        let topCode = ranked[0].key, top = ranked[0].value
        let secondLg: Int32 = ranked.count > 1 ? ranked[1].value.maxLg : Int32.min
        if top.minVeto != 0 || top.anyAlt { return nil }
        let tf = featMatrix[top.bestIdx]
        if !hasAnyEvidence(tf) { return nil }
        if top.isAlpha && !hasAlphaEvidence(tf) { return nil }
        let acceptT = top.isAlpha ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10
        if top.maxLg < acceptT { return nil }
        if secondLg >= thr.acceptLogitQ10 || (ranked.count > 1 && top.maxLg == secondLg) { return nil }
        if secondLg >= thr.conflictLogitQ10 || (thr.minMarginQ10 > 0 && secondLg != Int32.min && Int64(top.maxLg) - Int64(secondLg) < Int64(thr.minMarginQ10)) { return nil }
        return topCode
    }

    public func extractHtml(_ html: String, options: Options = Options()) -> ExtractResult? {
        var o = options; o.format = .html
        return extract(html, options: o)
    }

    public func analyzeHtml(_ html: String, options: Options = Options()) -> Analysis {
        var o = options; o.format = .html
        return analyze(html, options: o)
    }
}

public enum OTPX {
    public static let shared: Extractor = {
        do {
            let bytes = try decompressLzss(decodeBase64(EmbeddedModel.lzBase64))
            return try Extractor(modelBytes: bytes)
        } catch {
            fatalError("Failed to load embedded OtpXtract model: \(error)")
        }
    }()

    public static func extractCode(_ text: String, options: Options = Options()) -> String? {
        shared.extractCode(text, options: options)
    }

    public static func extract(_ text: String, options: Options = Options()) -> ExtractResult? {
        shared.extract(text, options: options)
    }

    public static func analyze(_ text: String, options: Options = Options()) -> Analysis {
        shared.analyze(text, options: options)
    }

    public static func extractHtml(_ html: String, options: Options = Options()) -> ExtractResult? {
        shared.extractHtml(html, options: options)
    }

    public static func analyzeHtml(_ html: String, options: Options = Options()) -> Analysis {
        shared.analyzeHtml(html, options: options)
    }
}
