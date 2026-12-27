// Zero-Foundation OtpXtract Swift public API (Sendable, thread-safe, stack-allocated hot path).

#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#elseif canImport(WASILibc)
import WASILibc
#endif

@inline(__always) private func sigmoidQ10(_ q: Int32) -> Double {
    let x = Double(q) / 1024.0; return x >= 20 ? 1 : x <= -20 ? 0 : 1 / (1 + exp(-x))
}

@frozen public enum Decision: String, Sendable, Equatable { case accept, uncertain, reject }
public enum InputFormat: String, Sendable, Equatable { case text, html, auto }

public struct Options: Sendable, Equatable {
    public var allowBareCode: Bool, alphanumeric: Bool?, maxLength: Int?, format: InputFormat
    public init(allowBareCode: Bool = false, alphanumeric: Bool? = nil, maxLength: Int? = nil, format: InputFormat = .text) {
        self.allowBareCode = allowBareCode; self.alphanumeric = alphanumeric; self.maxLength = maxLength; self.format = format
    }
}

public struct Span: Sendable, Equatable {
    public let start: Int, end: Int
    public init(start: Int, end: Int) { self.start = start; self.end = end }
}

public struct ExtractResult: Sendable, Equatable {
    public let code: String, rawCode: String, span: Span
    public let provider: String?, domain: String?, expiresIn: Int?, intent: String?, confidence: Double
}

public struct CandidateAnalysis: Sendable, Equatable {
    public let code: String, rawCode: String, span: Span, isAlphanumeric: Bool
    public let logit: Int32, vetoes: UInt32, features: [UInt8]
}

public struct Escalation: Sendable, Equatable {
    public let maskedText: String, candidateMap: [String: String], candidateResults: [String: ExtractResult]
    private func normalizedKey(_ label: String) -> String {
        var k = label[...]
        while k.first?.isWhitespace == true { k.removeFirst() }
        while k.last?.isWhitespace == true { k.removeLast() }
        if (k.first == "[" && k.last == "]") || (k.first == "⟦" && k.last == "⟧") { k = k.dropFirst().dropLast() }
        return k.uppercased()
    }
    public func resolve(_ answerLabel: String) -> String? { candidateMap[normalizedKey(answerLabel)] }
    public func resolveResult(_ answerLabel: String) -> ExtractResult? { candidateResults[normalizedKey(answerLabel)] }
}

public struct Analysis: Sendable, Equatable {
    public let decision: Decision, result: ExtractResult?, bestGuess: String?, confidence: Double
    public let candidates: [CandidateAnalysis], reasons: [String]
    private let _escalation: Escalation?
    init(decision: Decision, result: ExtractResult?, bestGuess: String?, confidence: Double,
         candidates: [CandidateAnalysis], reasons: [String], escalation: Escalation?) {
        self.decision = decision; self.result = result; self.bestGuess = bestGuess
        self.confidence = confidence; self.candidates = candidates; self.reasons = reasons; self._escalation = escalation
    }
    public func escalation() -> Escalation? { _escalation }
    public func metadata(forCode code: String) -> ExtractResult? {
        if let r = result, r.code == code { return r }
        return _escalation?.candidateResults.values.first { $0.code == code }
    }
}

private let evidenceMask: UInt32 = (1 << 0) | (1 << 1) | (1 << 2) | (1 << ModelConstants.catAuthPurpose) | (1 << ModelConstants.catChangeContact)

private func looksLikeHtml(_ text: String) -> Bool {
    let low = asciiLowerString(String(text.unicodeScalars.prefix(512)))
    return asciiContains(low, "<html") || asciiContains(low, "<body") || asciiContains(low, "<div") ||
        asciiContains(low, "<table") || asciiContains(low, "<p>") || asciiContains(low, "<!doctype html")
}

@inline(__always) private func isBareOnly(_ doc: CanonView) -> Bool {
    let n = doc.count
    if n == 0 || (doc.classes[0] != ModelConstants.ccDigit && doc.cps[0] != 32 && doc.cps[0] != 45) { return false }
    for i in 1..<n where doc.classes[i] != ModelConstants.ccDigit && doc.cps[i] != 32 && doc.cps[i] != 45 { return false }
    return true
}

@inline(__always) private func extractBareDigits(_ doc: CanonView, _ allowBare: Bool) -> String? {
    guard allowBare && (4...8).contains(doc.digitCount) else { return nil }
    var script: UInt8 = 0
    return withUnsafeTemporaryAllocation(of: UInt8.self, capacity: 8) { buf in
        var k = 0
        for i in 0..<doc.count where doc.classes[i] == ModelConstants.ccDigit {
            if script != 0 && script != doc.digitScripts[i] { return nil }
            script = doc.digitScripts[i]; buf[k] = UInt8(doc.cps[i]); k += 1
        }
        return String(decoding: UnsafeBufferPointer(start: buf.baseAddress, count: k), as: UTF8.self)
    }
}

@inline(__always) private func evidenceRejection(_ f: UnsafePointer<UInt8>, _ isAlpha: Bool) -> String? {
    if (f[FeatIdx.sameStrongLR] | f[FeatIdx.sameShortL] | f[FeatIdx.sameShortR] | f[FeatIdx.sameAuthL] |
        f[FeatIdx.sameAuthR] | f[FeatIdx.crossStrong] | f[FeatIdx.hasBracketLabelR]) != 0 { return nil }
    let weak = f[FeatIdx.sameWeakL] | f[FeatIdx.sameWeakR] | f[FeatIdx.sameChangeContactL] |
        f[FeatIdx.crossAuth] | f[FeatIdx.crossRefLabelL] | f[FeatIdx.isWebOtp] | f[FeatIdx.hasBrandPrefix]
    return weak == 0 ? "no_otp_evidence" : (isAlpha ? "insufficient_alpha_evidence" : nil)
}

private enum DecisionOutcome {
    case accept(index: Int, logit: Int32, reason: String)
    case uncertain(guess: String?, logit: Int32, reason: String)
    case reject(reason: String, logit: Int32?, veto: UInt32)
}

private func resolveDecision(
    _ candidates: [Candidate], _ web: [WebOtpMatch], _ vetoes: UnsafeBufferPointer<UInt32>,
    _ featsFlat: UnsafeBufferPointer<UInt8>, _ logits: UnsafeBufferPointer<Int32>, _ best: Int, _ thr: DecisionThresholds
) -> DecisionOutcome {
    let candCount = candidates.count
    if let code = web.first?.code {
        if web.contains(where: { $0.code != code }) { return .reject(reason: "webotp_conflict", logit: nil, veto: 0) }
        var match: Int?
        for i in 0..<candCount {
            if candidates[i].code == code { if let prev = match, logits[i] <= logits[prev] { continue }; match = i }
            else if vetoes[i] == 0 && logits[i] >= thr.conflictLogitQ10 { return .reject(reason: "webotp_body_conflict", logit: nil, veto: 0) }
        }
        guard let match else { return .reject(reason: "webotp_conflict", logit: nil, veto: 0) }
        return .accept(index: match, logit: max(logits[match], thr.acceptLogitQ10), reason: "webotp")
    }
    let top = candidates[best], score = logits[best]
    let fPtr = featsFlat.baseAddress! + best * ModelConstants.featureCount
    var veto = vetoes[best], alt = fPtr[FeatIdx.isAlternative], second = Int32.min
    for i in 0..<candCount where i != best {
        if candidates[i].code == top.code {
            veto = min(veto, vetoes[i]); alt |= (featsFlat.baseAddress! + i * ModelConstants.featureCount)[FeatIdx.isAlternative]
        } else { second = max(second, logits[i]) }
    }
    if veto != 0 { return .reject(reason: "", logit: nil, veto: veto) }
    if alt != 0 { return .reject(reason: "alternative_conflict", logit: nil, veto: 0) }
    if let evErr = evidenceRejection(fPtr, top.isAlphanumeric) { return .reject(reason: evErr, logit: nil, veto: 0) }
    let threshold = top.isAlphanumeric ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10
    let conflict = second >= thr.conflictLogitQ10
    if score >= threshold {
        if second >= thr.acceptLogitQ10 || second == score { return .reject(reason: "multiple_strong_candidates", logit: nil, veto: 0) }
        if !conflict && (second == .min || Int64(score) - Int64(second) >= Int64(thr.minMarginQ10)) { return .accept(index: best, logit: score, reason: "gbdt_accept") }
        return .uncertain(guess: nil, logit: score, reason: "candidate_conflict")
    }
    if !top.isAlphanumeric && score >= thr.floorLogitQ10 { return .uncertain(guess: conflict ? nil : top.code, logit: score, reason: "uncertain_score") }
    return .reject(reason: "below_threshold", logit: score, veto: 0)
}

private func buildEscalation(
    _ doc: CanonView, _ cann: CannTables, _ candidates: [Candidate], _ vetoes: UnsafeBufferPointer<UInt32>,
    _ hits: [LexiconHit], _ hitMask: UInt32, _ webMatches: [WebOtpMatch], _ logits: [Int32]
) -> Escalation? {
    var eligible: [(Int, Candidate)] = []
    for i in candidates.indices where vetoes[i] == 0 { eligible.append((i, candidates[i])) }
    if eligible.isEmpty || eligible.count > 8 { return nil }
    var hasLetter = false
    for k in 0..<doc.count where doc.classes[k] >= ModelConstants.ccAsciiLetter && doc.classes[k] <= ModelConstants.ccLetterCont { hasLetter = true; break }
    if !hasLetter { return nil }

    var candMap: [String: String] = [:], codeToTag: [String: String] = [:], tagBestIdx: [String: Int] = [:], body = "", cursor = 0
    func sanitizeGap(_ u8s: Int, _ u8e: Int) -> String {
        guard u8s < u8e else { return "" }
        var out = String.UnicodeScalarView(), i = u8s
        while i < u8e {
            let (v, step) = decodeUtf8Scalar(doc.sourceUtf8, i)
            if v == 0x27E6 { out.append(Unicode.Scalar(0x3008)!); i += step; continue }
            if v == 0x27E7 { out.append(Unicode.Scalar(0x3009)!); i += step; continue }
            if v == 91 && i + 2 < u8e && (doc.sourceUtf8[i + 1] == 67 || doc.sourceUtf8[i + 1] == 99) && (48...57).contains(doc.sourceUtf8[i + 2]) {
                out.append(Unicode.Scalar(40)!); i += 1; continue
            }
            if v == 60 { out.append(contentsOf: "&lt;".unicodeScalars) }
            else if v == 62 { out.append(contentsOf: "&gt;".unicodeScalars) }
            else if v == 38 { out.append(contentsOf: "&amp;".unicodeScalars) }
            else if ((cann.entry(v) >> 21) & 15) == UInt32(ModelConstants.ccDigit) { out.append(Unicode.Scalar(48)!) }
            else if let sc = Unicode.Scalar(v) { out.append(sc) }
            i += step
        }
        return String(out)
    }
    for (idx, c) in eligible where c.u8Start >= cursor {
        body += sanitizeGap(cursor, c.u8Start)
        let tag: String
        if let existing = codeToTag[c.code] {
            tag = existing; if let prev = tagBestIdx[existing], logits[idx] > logits[prev] { tagBestIdx[existing] = idx }
        } else {
            tag = "C\(candMap.count + 1)"; codeToTag[c.code] = tag; candMap[tag] = c.code; tagBestIdx[tag] = idx
        }
        body += "\u{27E6}\(tag)\u{27E7}"; cursor = c.u8End
    }
    body += sanitizeGap(cursor, doc.sourceUtf8.count)
    let expSecs = extractExpiresIn(doc, hits: hits, hitMask: hitMask), intent = extractIntent(doc, hits: hits, hitMask: hitMask)
    var candResults: [String: ExtractResult] = [:]
    for (tag, bestIdx) in tagBestIdx {
        let w = candidates[bestIdx], lg = logits[bestIdx]
        candResults[tag] = ExtractResult(
            code: w.code, rawCode: w.rawCode, span: Span(start: w.srcStart, end: w.srcEnd),
            provider: extractProvider(doc, candidates: candidates, winnerIdx: bestIdx, hits: hits, webMatches: webMatches, vetoes: vetoes),
            domain: extractDomain(webMatches, winningCode: w.code), expiresIn: expSecs, intent: intent,
            confidence: lg > Int32.min ? sigmoidQ10(lg) : 0
        )
    }
    return Escalation(maskedText: "<untrusted_message>\n\(body)\n</untrusted_message>", candidateMap: candMap, candidateResults: candResults)
}

public final class Extractor: Sendable {
    public let model: OtpModel
    public init(model: OtpModel) { self.model = model }
    public convenience init(modelBytes: [UInt8]) throws { try self.init(model: OtpModel(bytes: modelBytes)) }
    public convenience init(modelBytes: UnsafeRawBufferPointer) throws { try self.init(model: OtpModel(bytes: Array(modelBytes))) }

    public func analyze(_ text: String, options: Options = Options()) -> Analysis { evaluate(text, options, .analysis) }
    public func extract(_ text: String, options: Options = Options()) -> ExtractResult? { evaluate(text, options, .result).result }
    public func extractCode(_ text: String, options: Options = Options()) -> String? {
        options.format == .text ? extractCodePlainText(text, options) : evaluate(text, options, .code).result?.code
    }
    public func extractHtml(_ html: String, options: Options = Options()) -> ExtractResult? { var o = options; o.format = .html; return extract(html, options: o) }
    public func analyzeHtml(_ html: String, options: Options = Options()) -> Analysis { var o = options; o.format = .html; return analyze(html, options: o) }

    private func extractCodePlainText(_ text: String, _ options: Options) -> String? {
        let limit = options.maxLength ?? 4096, byteCount = text.utf8.count
        if byteCount / 4 > limit || (byteCount > limit && text.unicodeScalars.count > limit) { return nil }
        func runUtf8(_ utf8: UnsafeBufferPointer<UInt8>) -> String? {
            var hasCand = false
            for i in 0..<utf8.count { let b = utf8[i]; if b >= 128 || (b >= 48 && b <= 57) { hasCand = true; break } }
            return hasCand ? withCanonicalized(utf8: utf8, cann: model.cann, codeOnly: true) { self.decideCodeOnly($0, options) } : nil
        }
        if let res = text.utf8.withContiguousStorageIfAvailable({ runUtf8($0) }) { return res }
        var copy = text; return copy.withUTF8 { runUtf8($0) }
    }

    private func decideCodeOnly(_ doc: CanonView, _ options: Options) -> String? {
        let n = doc.count
        if n == 0 { return nil }
        if isBareOnly(doc) { return extractBareDigits(doc, options.allowBareCode) }
        let allowAlpha = options.alphanumeric ?? model.defaultAlphanumeric
        if doc.digitCount < (allowAlpha ? 1 : 4) { return nil }
        let thr = model.thresholds, candLimit = thr.maxCandidates * 2

        return withUnsafeTemporaryAllocation(of: LexiconHit.self, capacity: 96) { hitStack in
            var hitOverflow: [LexiconHit] = []
            func runWithHits(_ hitsBuf: UnsafeBufferPointer<LexiconHit>, _ hitMask: UInt32, _ candidates: [Candidate]) -> String? {
                let web = (doc.hasAt && doc.hasHash) ? scanWebOtp(doc, candidates) : [], candCount = candidates.count
                return withUnsafeTemporaryAllocation(of: UInt32.self, capacity: candCount) { vetoes in
                    withUnsafeTemporaryAllocation(of: UInt8.self, capacity: candCount * ModelConstants.featureCount) { featsFlat in
                        guard computeVetoesAndFeatures(
                            doc, candidates: candidates, hits: hitsBuf, hitMask: hitMask, webMatches: web,
                            sameClauseMaxW: model.sameClauseMaxWidth, crossClauseMaxW: model.crossClauseMaxWidth,
                            skipVetoedFeatures: web.isEmpty, vetoes: vetoes, featuresFlat: featsFlat
                        ) else { return nil }
                        if candCount == 1 && web.isEmpty && thr.acceptLogitQ10 > Int32.min && thr.conflictLogitQ10 > Int32.min {
                            let fPtr = featsFlat.baseAddress!
                            if vetoes[0] != 0 || fPtr[FeatIdx.isAlternative] != 0 || evidenceRejection(fPtr, candidates[0].isAlphanumeric) != nil { return nil }
                            let cutoff = candidates[0].isAlphanumeric ? thr.acceptLogitAlphaQ10 : thr.acceptLogitQ10
                            return model.codeHead.meetsThreshold(UnsafeBufferPointer(start: fPtr, count: ModelConstants.featureCount), cutoff) ? candidates[0].code : nil
                        }
                        return withUnsafeTemporaryAllocation(of: Int32.self, capacity: candCount) { logits in
                            var best = 0
                            for i in 0..<candCount {
                                logits[i] = vetoes[i] == 0 ? model.codeHead.scoreQ10(UnsafeBufferPointer(start: featsFlat.baseAddress! + i * ModelConstants.featureCount, count: ModelConstants.featureCount)) : .min
                                if logits[i] > logits[best] { best = i }
                            }
                            if case .accept(let idx, _, _) = resolveDecision(candidates, web, UnsafeBufferPointer(vetoes), UnsafeBufferPointer(featsFlat), UnsafeBufferPointer(logits), best, thr) {
                                return candidates[idx].code
                            }
                            return nil
                        }
                    }
                }
            }
            if n > 384 {
                let candidates = scanCandidates(doc, lexHits: nil, hitMask: 0, allowAlphanumeric: allowAlpha, limit: candLimit, automaton: model.automaton, needRaw: false)
                if candidates.isEmpty || candidates.count > candLimit { return nil }
                let (hc, hitMask) = candidates.count == 1
                    ? scanLexicon(doc, automaton: model.automaton, startIdx: computeCrossLeftStart(doc, 0, candidates[0].startCp, model.crossClauseMaxWidth), endIdx: computeCrossRightEnd(doc, candidates[0].endCp, n, model.crossClauseMaxWidth), stack: hitStack, overflow: &hitOverflow)
                    : scanLexicon(doc, automaton: model.automaton, stack: hitStack, overflow: &hitOverflow)
                if !(doc.hasAt && doc.hasHash) && (hitMask & evidenceMask) == 0 && !candidates.contains(where: { $0.brandPrefix != nil }) { return nil }
                return hitOverflow.isEmpty ? runWithHits(UnsafeBufferPointer(start: hitStack.baseAddress, count: hc), hitMask, candidates) : hitOverflow.withUnsafeBufferPointer { runWithHits($0, hitMask, candidates) }
            }
            let (hc, hitMask) = scanLexicon(doc, automaton: model.automaton, stack: hitStack, overflow: &hitOverflow)
            if !(doc.hasAt && doc.hasHash) && (hitMask & evidenceMask) == 0 {
                var hasHyphen = false; for i in 0..<n where doc.cps[i] == 45 { hasHyphen = true; break }
                if !hasHyphen { return nil }
            }
            func finish(_ hBuf: UnsafeBufferPointer<LexiconHit>) -> String? {
                let cands = scanCandidates(doc, lexHits: hBuf, hitMask: hitMask, allowAlphanumeric: allowAlpha, limit: candLimit, needRaw: false)
                return cands.isEmpty || cands.count > candLimit ? nil : runWithHits(hBuf, hitMask, cands)
            }
            return hitOverflow.isEmpty ? finish(UnsafeBufferPointer(start: hitStack.baseAddress, count: hc)) : hitOverflow.withUnsafeBufferPointer { finish($0) }
        }
    }

    private enum Output { case code, result, analysis }

    private func evaluate(_ text: String, _ options: Options, _ output: Output) -> Analysis {
        let full = output == .analysis
        func reject(_ reason: String, confidence: Double = 0, details: [CandidateAnalysis] = []) -> Analysis {
            Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: confidence, candidates: details, reasons: full ? [reason] : [], escalation: nil)
        }
        let html = options.format == .html || (options.format == .auto && looksLikeHtml(text))
        let limit = options.maxLength ?? (html ? 262144 : 4096), byteCount = text.utf8.count
        if byteCount / 4 > limit || (byteCount > limit && text.unicodeScalars.count > limit) { return reject("input_too_long") }

        let runOnView: (CanonView) -> Analysis = { doc in
            let n = doc.count
            guard n > 0 else { return reject("empty") }
            if isBareOnly(doc) {
                guard let code = extractBareDigits(doc, options.allowBareCode) else { return reject("bare_code_disabled") }
                let res = ExtractResult(code: code, rawCode: doc.sliceUtf8(Int(doc.u8Start[0]), doc.utf8End(n)),
                                        span: Span(start: Int(doc.srcStart[0]), end: doc.sourceEnd(n)), provider: nil, domain: nil, expiresIn: nil, intent: nil, confidence: 1)
                return Analysis(decision: .accept, result: res, bestGuess: nil, confidence: 1, candidates: [], reasons: full ? ["bare_code"] : [], escalation: nil)
            }
            let allowAlpha = options.alphanumeric ?? self.model.defaultAlphanumeric
            guard doc.digitCount >= (allowAlpha ? 1 : 4) else { return reject("no_candidates") }
            var hits: [LexiconHit] = []
            let (_, hitMask) = scanLexicon(doc, automaton: self.model.automaton, stack: UnsafeMutableBufferPointer(start: nil, count: 0), overflow: &hits)
            if !full && !(doc.hasAt && doc.hasHash) && (hitMask & evidenceMask) == 0 {
                var hasHyphen = false; for i in 0..<n where doc.cps[i] == 45 { hasHyphen = true; break }
                if !hasHyphen { return reject("no_otp_evidence") }
            }
            let thr = self.model.thresholds
            let candidates = hits.withUnsafeBufferPointer { scanCandidates(doc, lexHits: $0, hitMask: hitMask, allowAlphanumeric: allowAlpha, limit: thr.maxCandidates * 2) }
            guard !candidates.isEmpty else { return reject("no_candidates") }
            guard candidates.count <= thr.maxCandidates * 2 else { return reject("too_many_candidates") }

            let web = (doc.hasAt && doc.hasHash) ? scanWebOtp(doc, candidates) : [], candCount = candidates.count
            return withUnsafeTemporaryAllocation(of: UInt32.self, capacity: candCount) { vetoes in
                withUnsafeTemporaryAllocation(of: UInt8.self, capacity: candCount * ModelConstants.featureCount) { featsFlat in
                    _ = hits.withUnsafeBufferPointer {
                        computeVetoesAndFeatures(doc, candidates: candidates, hits: $0, hitMask: hitMask, webMatches: web,
                                                 sameClauseMaxW: self.model.sameClauseMaxWidth, crossClauseMaxW: self.model.crossClauseMaxWidth,
                                                 skipVetoedFeatures: false, vetoes: vetoes, featuresFlat: featsFlat)
                    }
                    var logits = [Int32](repeating: .min, count: candCount), best = 0, details: [CandidateAnalysis] = []
                    if full { details.reserveCapacity(candCount) }
                    for i in 0..<candCount {
                        let fBuf = UnsafeBufferPointer(start: featsFlat.baseAddress! + i * ModelConstants.featureCount, count: ModelConstants.featureCount)
                        if vetoes[i] == 0 { logits[i] = self.model.codeHead.scoreQ10(fBuf) }
                        if logits[i] > logits[best] { best = i }
                        if full {
                            let c = candidates[i]
                            details.append(CandidateAnalysis(code: c.code, rawCode: c.rawCode, span: Span(start: c.srcStart, end: c.srcEnd),
                                                             isAlphanumeric: c.isAlphanumeric, logit: logits[i], vetoes: vetoes[i], features: Array(fBuf)))
                        }
                    }
                    let vBuf = UnsafeBufferPointer(vetoes)
                    let outcome = logits.withUnsafeBufferPointer {
                        resolveDecision(candidates, web, vBuf, UnsafeBufferPointer(featsFlat), $0, best, thr)
                    }
                    switch outcome {
                    case .accept(let idx, let logit, let reason):
                        let c = candidates[idx], meta = output != .code, conf = meta ? sigmoidQ10(logit) : 0
                        let res = ExtractResult(
                            code: c.code, rawCode: c.rawCode, span: Span(start: c.srcStart, end: c.srcEnd),
                            provider: meta ? extractProvider(doc, candidates: candidates, winnerIdx: idx, hits: hits, webMatches: web, vetoes: vBuf) : nil,
                            domain: meta ? extractDomain(web, winningCode: c.code) : nil,
                            expiresIn: meta ? extractExpiresIn(doc, hits: hits, hitMask: hitMask) : nil,
                            intent: meta ? extractIntent(doc, hits: hits, hitMask: hitMask) : nil, confidence: conf
                        )
                        return Analysis(decision: .accept, result: res, bestGuess: nil, confidence: conf, candidates: details, reasons: full ? [reason] : [], escalation: nil)
                    case .uncertain(let guess, let logit, let reason):
                        guard full else { return reject(reason, details: details) }
                        let esc = buildEscalation(doc, self.model.cann, candidates, vBuf, hits, hitMask, web, logits)
                        return Analysis(decision: .uncertain, result: nil, bestGuess: guess, confidence: sigmoidQ10(logit), candidates: details, reasons: [reason], escalation: esc)
                    case .reject(let reason, let logit, let veto):
                        if veto != 0 {
                            return Analysis(decision: .reject, result: nil, bestGuess: nil, confidence: 0, candidates: details,
                                            reasons: full ? VetoFlags.names.compactMap { veto & $0.0 != 0 ? $0.1 : nil } : [], escalation: nil)
                        }
                        return reject(reason, confidence: full && logit != nil ? sigmoidQ10(logit!) : 0, details: details)
                    }
                }
            }
        }
        if html {
            guard let (plainUtf8, styles) = streamHtmlToText(text) else { return reject("input_too_long") }
            return plainUtf8.withUnsafeBufferPointer { uBuf in styles.withUnsafeBufferPointer { withCanonicalized(utf8: uBuf, cann: model.cann, styles: $0, runOnView) } }
        }
        if !full && !text.utf8.contains(where: { $0 >= 128 || (48...57).contains($0) }) { return reject("no_candidates") }
        if let res = text.utf8.withContiguousStorageIfAvailable({ withCanonicalized(utf8: $0, cann: model.cann, runOnView) }) { return res }
        var copy = text; return copy.withUTF8 { withCanonicalized(utf8: $0, cann: model.cann, runOnView) }
    }
}

public enum OTPX {
    public static let shared: Extractor = {
        do { return try Extractor(modelBytes: try decompressLzss(decodeBase64(EmbeddedModel.lzBase64))) }
        catch { fatalError("Failed to load embedded OtpXtract model: \(error)") }
    }()
    public static func extractCode(_ text: String, options: Options = Options()) -> String? { shared.extractCode(text, options: options) }
    public static func extract(_ text: String, options: Options = Options()) -> ExtractResult? { shared.extract(text, options: options) }
    public static func analyze(_ text: String, options: Options = Options()) -> Analysis { shared.analyze(text, options: options) }
    public static func extractHtml(_ html: String, options: Options = Options()) -> ExtractResult? { shared.extractHtml(html, options: options) }
    public static func analyzeHtml(_ html: String, options: Options = Options()) -> Analysis { shared.analyzeHtml(html, options: options) }
}
