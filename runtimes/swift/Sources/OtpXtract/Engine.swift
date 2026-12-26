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
        var key = answerLabel[...]
        while key.first?.isWhitespace == true { key.removeFirst() }
        while key.last?.isWhitespace == true { key.removeLast() }
        if (key.first == "[" && key.last == "]") || (key.first == "⟦" && key.last == "⟧") {
            key = key.dropFirst().dropLast()
        }
        return key.uppercased()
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
            if v == 60 {
                out.append(contentsOf: "&lt;".unicodeScalars)
            } else if v == 62 {
                out.append(contentsOf: "&gt;".unicodeScalars)
            } else if v == 38 {
                out.append(contentsOf: "&amp;".unicodeScalars)
            } else if cann.entry(v) & CannTables.digit != 0 {
                out.append(Unicode.Scalar(48)!)
            } else {
                out.append(sc[i])
            }
            i += 1
        }
        return String(out)
    }

    for (idx, c) in eligible {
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
        evaluate(text, options, .analysis)
    }

    public func extract(_ text: String, options: Options = Options()) -> ExtractResult? {
        evaluate(text, options, .result).result
    }

    public func extractCode(_ text: String, options: Options = Options()) -> String? {
        evaluate(text, options, .code).result?.code
    }

    private enum Output { case code, result, analysis }

    private func evaluate(_ text: String, _ options: Options, _ output: Output) -> Analysis {
        let full = output == .analysis
        var details: [CandidateAnalysis] = []
        func reject(_ reason: String, confidence: Double = 0) -> Analysis {
            Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: confidence,
                     candidates: details, reasons: full ? [reason] : [], escalation: nil)
        }

        let html = options.format == .html || (options.format == .auto && looksLikeHtml(text))
        let limit = options.maxLength ?? (html ? 262144 : 4096)
        let byteCount = text.utf8.count
        if byteCount / 4 > limit || (byteCount > limit && text.unicodeScalars.count > limit) {
            return reject("input_too_long")
        }
        let doc: CanonDoc
        if html {
            guard let (plain, styles) = streamHtmlToText(text) else { return reject("input_too_long") }
            doc = canonicalize(plain, cann: model.cann, perScalarStyles: styles)
        } else {
            if !full && !text.utf8.contains(where: { $0 >= 128 || (48...57).contains($0) }) {
                return reject("no_candidates")
            }
            doc = canonicalize(Array(text.unicodeScalars), cann: model.cann)
        }
        guard !doc.cps.isEmpty else { return reject("empty") }
        if doc.cps.indices.allSatisfy({ doc.classes[$0] == ModelConstants.ccDigit || doc.cps[$0] == 32 || doc.cps[$0] == 45 }) {
            guard options.allowBareCode && (4...8).contains(doc.digitCount) else { return reject("bare_code_disabled") }
            var digits: [UInt8] = []
            var script: UInt8 = 0
            for i in doc.cps.indices where doc.classes[i] == ModelConstants.ccDigit {
                if script != 0 && script != doc.digitScripts[i] { return reject("bare_code_disabled") }
                script = doc.digitScripts[i]
                digits.append(UInt8(doc.cps[i]))
            }
            let span = Span(start: doc.srcStart[0], end: doc.sourceEnd(doc.cps.count))
            let result = ExtractResult(
                code: String(decoding: digits, as: UTF8.self), rawCode: doc.sliceSource(span.start, span.end),
                span: span, provider: nil, domain: nil, expiresIn: nil, intent: nil, confidence: 1
            )
            return Analysis(decision: .accept, result: result, bestGuess: nil, confidence: 1,
                            candidates: [], reasons: full ? ["bare_code"] : [], escalation: nil)
        }

        let allowAlpha = options.alphanumeric ?? model.defaultAlphanumeric
        guard doc.digitCount >= (allowAlpha ? 1 : 4) else { return reject("no_candidates") }
        let hits = scanLexicon(doc, automaton: model.automaton)
        // An acceptance needs a label, auth or contact cue, WebOTP, or a hyphenated brand.
        if !full && !(doc.hasAt && doc.hasHash) &&
            !hits.contains(where: { $0.catId <= ModelConstants.catAuthPurpose || $0.catId == ModelConstants.catChangeContact }) &&
            !doc.cps.contains(45) {
            return reject("no_otp_evidence")
        }
        let thr = model.thresholds
        let candidates = scanCandidates(doc, lexHits: hits, allowAlphanumeric: allowAlpha, limit: thr.maxCandidates * 2)
        guard !candidates.isEmpty else { return reject("no_candidates") }
        guard candidates.count <= thr.maxCandidates * 2 else { return reject("too_many_candidates") }

        let web = doc.hasAt && doc.hasHash ? scanWebOtp(doc, candidates) : []
        let (vetoes, features) = computeVetoesAndFeatures(
            doc, candidates: candidates, hits: hits, webMatches: web,
            sameClauseMaxW: model.sameClauseMaxWidth, crossClauseMaxW: model.crossClauseMaxWidth
        )
        var logits = [Int32](repeating: .min, count: candidates.count)
        var best = 0
        if full { details.reserveCapacity(candidates.count) }
        for i in candidates.indices {
            if vetoes[i] == 0 { logits[i] = model.codeHead.scoreQ10(features[i]) }
            if logits[i] > logits[best] { best = i }
            if full {
                let c = candidates[i]
                details.append(CandidateAnalysis(
                    code: c.code, rawCode: c.rawCode, span: Span(start: c.srcStart, end: c.srcEnd),
                    isAlphanumeric: c.isAlphanumeric, logit: logits[i], vetoes: vetoes[i], features: features[i]
                ))
            }
        }

        func accept(_ index: Int, _ logit: Int32, _ reason: String) -> Analysis {
            let c = candidates[index]
            let metadata = output != .code
            let confidence = metadata ? sigmoidQ10(logit) : 0
            let result = ExtractResult(
                code: c.code, rawCode: c.rawCode, span: Span(start: c.srcStart, end: c.srcEnd),
                provider: metadata ? extractProvider(doc, candidates: candidates, winnerIdx: index, hits: hits, webMatches: web, vetoes: vetoes) : nil,
                domain: metadata ? extractDomain(web, winningCode: c.code) : nil,
                expiresIn: metadata ? extractExpiresIn(doc, hits: hits) : nil,
                intent: metadata ? extractIntent(doc, hits: hits) : nil,
                confidence: confidence
            )
            return Analysis(decision: .accept, result: result, bestGuess: nil, confidence: confidence,
                            candidates: details, reasons: full ? [reason] : [], escalation: nil)
        }

        if let code = web.first?.code {
            if web.contains(where: { $0.code != code }) { return reject("webotp_conflict") }
            var match: Int?
            for i in candidates.indices {
                if candidates[i].code == code {
                    if let previous = match, logits[i] <= logits[previous] { continue }
                    match = i
                } else if vetoes[i] == 0 && logits[i] >= thr.conflictLogitQ10 {
                    return reject("webotp_body_conflict")
                }
            }
            guard let match else { return reject("webotp_conflict") }
            return accept(match, max(logits[match], thr.acceptLogitQ10), "webotp")
        }

        // Repeated values share veto and alternative flags. Only a different code can compete.
        let top = candidates[best]
        let score = logits[best]
        let f = features[best]
        var veto = vetoes[best]
        var alternative = f[FeatIdx.isAlternative]
        var second = Int32.min
        for i in candidates.indices where i != best {
            if candidates[i].code == top.code {
                veto = min(veto, vetoes[i])
                alternative |= features[i][FeatIdx.isAlternative]
            } else {
                second = max(second, logits[i])
            }
        }
        if veto != 0 {
            let reasons = full ? VetoFlags.names.compactMap { veto & $0.0 != 0 ? $0.1 : nil } : []
            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0,
                            candidates: details, reasons: reasons, escalation: nil)
        }
        if alternative != 0 { return reject("alternative_conflict") }
        let strong = f[FeatIdx.sameStrongLR] | f[FeatIdx.sameShortL] | f[FeatIdx.sameShortR] |
            f[FeatIdx.sameAuthL] | f[FeatIdx.sameAuthR] | f[FeatIdx.crossStrong] | f[FeatIdx.hasBracketLabelR]
        if strong == 0 {
            let weak = f[FeatIdx.sameWeakL] | f[FeatIdx.sameWeakR] | f[FeatIdx.sameChangeContactL] |
                f[FeatIdx.crossAuth] | f[FeatIdx.crossRefLabelL] | f[FeatIdx.isWebOtp] | f[FeatIdx.hasBrandPrefix]
            if weak == 0 { return reject("no_otp_evidence") }
            if top.isAlphanumeric { return reject("insufficient_alpha_evidence") }
        }

        let threshold = top.isAlphanumeric ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10
        let conflict = second >= thr.conflictLogitQ10
        let reason: String
        let guess: String?
        if score >= threshold {
            if second >= thr.acceptLogitQ10 || second == score { return reject("multiple_strong_candidates") }
            if !conflict && (second == .min || Int64(score) - Int64(second) >= Int64(thr.minMarginQ10)) {
                return accept(best, score, "gbdt_accept")
            }
            reason = "candidate_conflict"
            guess = nil
        } else if !top.isAlphanumeric && score >= thr.floorLogitQ10 {
            reason = "uncertain_score"
            guess = conflict ? nil : top.code
        } else {
            return reject("below_threshold", confidence: full ? sigmoidQ10(score) : 0)
        }
        guard full else { return reject(reason) }
        let escalation = buildEscalation(doc, model.cann, candidates, vetoes, hits, web, logits)
        return Analysis(decision: .uncertain, result: nil, bestGuess: guess, confidence: sigmoidQ10(score),
                        candidates: details, reasons: [reason], escalation: escalation)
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
