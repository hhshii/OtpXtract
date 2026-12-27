package dev.otpxtract

import kotlin.math.exp

enum class Decision(val wireName: String) { ACCEPT("accept"), UNCERTAIN("uncertain"), REJECT("reject") }
enum class InputFormat { TEXT, HTML, AUTO }
data class Options(val allowBareCode: Boolean = false, val alphanumeric: Boolean? = null, val maxLength: Int? = null, val format: InputFormat = InputFormat.TEXT)
data class Span(val start: Int, val end: Int)
data class ExtractResult(val code: String, val rawCode: String, val span: Span, val provider: String?, val domain: String?, val expiresIn: Int?, val intent: String?, val confidence: Double)
data class CandidateAnalysis(val code: String, val rawCode: String, val span: Span, val isAlphanumeric: Boolean, val logit: Int, val vetoes: Int, val features: IntArray)

data class Escalation(val maskedText: String, val candidateMap: Map<String, String>, val candidateResults: Map<String, ExtractResult>) {
    private fun key(a: String): String {
        val k = a.trim()
        return (if (k.startsWith('[')) k.removeSurrounding("[", "]") else k.removeSurrounding("⟦", "⟧")).uppercase()
    }
    fun resolve(answerLabel: String): String? = candidateMap[key(answerLabel)]
    fun resolveResult(answerLabel: String): ExtractResult? = candidateResults[key(answerLabel)]
}

class Analysis(
    val decision: Decision, val result: ExtractResult?, val bestGuess: String?, val confidence: Double,
    val candidates: List<CandidateAnalysis>, val reasons: List<String>, private val esc: Escalation?,
) {
    fun escalation(): Escalation? = esc
    fun metadata(forCode: String): ExtractResult? =
        if (result != null && result.code == forCode) result else esc?.candidateResults?.values?.firstOrNull { it.code == forCode }
}

private const val EVIDENCE_MASK = (1 shl 0) or (1 shl 1) or (1 shl 2) or (1 shl ModelConstants.CAT_AUTH_PURPOSE) or (1 shl ModelConstants.CAT_CHANGE_CONTACT)

private fun sigmoidQ10(q: Int): Double {
    val x = q / 1024.0; return if (x >= 20.0) 1.0 else if (x <= -20.0) 0.0 else 1.0 / (1.0 + exp(-x))
}

private fun looksLikeHtml(text: String): Boolean {
    var end = 0; var cnt = 0
    while (end < text.length && cnt < 512) { end += Character.charCount(text.codePointAt(end)); cnt++ }
    val low = asciiLower(text.substring(0, end))
    return "<html" in low || "<body" in low || "<div" in low || "<table" in low || "<p>" in low || "<!doctype html" in low
}

private fun isBareOnly(doc: CanonDoc): Boolean {
    val n = doc.len
    if (n == 0 || (doc.classes[0] != ModelConstants.CC_DIGIT && doc.cps[0] != 32 && doc.cps[0] != 45)) return false
    for (i in 1 until n) if (doc.classes[i] != ModelConstants.CC_DIGIT && doc.cps[i] != 32 && doc.cps[i] != 45) return false
    return true
}

private fun extractBareDigits(doc: CanonDoc, allowBare: Boolean): String? {
    if (!allowBare || doc.digitCount !in 4..8) return null
    var script = 0; val dig = CharArray(8); var k = 0
    for (i in 0 until doc.len) if (doc.classes[i] == ModelConstants.CC_DIGIT) {
        if (script != 0 && script != doc.digitScripts[i]) return null
        script = doc.digitScripts[i]; dig[k++] = doc.cps[i].toChar()
    }
    return String(dig, 0, k)
}

private fun evidenceRejection(f: IntArray, fOff: Int, isAlpha: Boolean): String? {
    val strong = f[fOff + FeatIdx.SAME_STRONG_LR] or f[fOff + FeatIdx.SAME_SHORT_L] or f[fOff + FeatIdx.SAME_SHORT_R] or
        f[fOff + FeatIdx.SAME_AUTH_L] or f[fOff + FeatIdx.SAME_AUTH_R] or f[fOff + FeatIdx.CROSS_STRONG] or f[fOff + FeatIdx.HAS_BRACKET_LABEL_R]
    if (strong != 0) return null
    val weak = f[fOff + FeatIdx.SAME_WEAK_L] or f[fOff + FeatIdx.SAME_WEAK_R] or f[fOff + FeatIdx.SAME_CHANGE_CONTACT_L] or
        f[fOff + FeatIdx.CROSS_AUTH] or f[fOff + FeatIdx.CROSS_REF_LABEL_L] or f[fOff + FeatIdx.IS_WEBOTP] or f[fOff + FeatIdx.HAS_BRAND_PREFIX]
    return if (weak == 0) "no_otp_evidence" else if (isAlpha) "insufficient_alpha_evidence" else null
}

private class Outcome(val kind: Int, val idx: Int, val logit: Int, val reason: String, val guess: String? = null, val veto: Int = 0) {
    companion object { const val ACCEPT = 0; const val UNCERTAIN = 1; const val REJECT = 2 }
}

private fun resolveDecision(candidates: List<Candidate>, web: List<WebOtpMatch>, sc: FeatureScratch, best: Int, thr: DecisionThresholds): Outcome {
    val candCount = candidates.size
    if (web.isNotEmpty()) {
        val code = web[0].code
        if (web.any { it.code != code }) return Outcome(Outcome.REJECT, -1, 0, "webotp_conflict")
        var match = -1
        for (i in 0 until candCount) {
            if (candidates[i].code == code) { if (match < 0 || sc.logits[i] > sc.logits[match]) match = i }
            else if (sc.vetoes[i] == 0 && sc.logits[i] >= thr.conflictLogitQ10) return Outcome(Outcome.REJECT, -1, 0, "webotp_body_conflict")
        }
        return if (match < 0) Outcome(Outcome.REJECT, -1, 0, "webotp_conflict")
        else Outcome(Outcome.ACCEPT, match, maxOf(sc.logits[match], thr.acceptLogitQ10), "webotp")
    }
    val top = candidates[best]; val score = sc.logits[best]; val bestOff = best * ModelConstants.FEATURE_COUNT
    var veto = sc.vetoes[best]; var alt = sc.rowsFlat[bestOff + FeatIdx.IS_ALTERNATIVE]; var second = Int.MIN_VALUE
    for (i in 0 until candCount) {
        if (i == best) continue
        if (candidates[i].code == top.code) {
            veto = minOf(veto, sc.vetoes[i]); alt = alt or sc.rowsFlat[i * ModelConstants.FEATURE_COUNT + FeatIdx.IS_ALTERNATIVE]
        } else second = maxOf(second, sc.logits[i])
    }
    if (veto != 0) return Outcome(Outcome.REJECT, -1, 0, "", veto = veto)
    if (alt != 0) return Outcome(Outcome.REJECT, -1, 0, "alternative_conflict")
    evidenceRejection(sc.rowsFlat, bestOff, top.isAlphanumeric)?.let { return Outcome(Outcome.REJECT, -1, 0, it) }
    val threshold = if (top.isAlphanumeric) thr.acceptLogitAlphaQ10 else thr.acceptLogitQ10
    val conflict = second >= thr.conflictLogitQ10
    if (score >= threshold) {
        if (second >= thr.acceptLogitQ10 || second == score) return Outcome(Outcome.REJECT, -1, 0, "multiple_strong_candidates")
        if (!conflict && (second == Int.MIN_VALUE || score.toLong() - second >= thr.minMarginQ10)) return Outcome(Outcome.ACCEPT, best, score, "gbdt_accept")
        return Outcome(Outcome.UNCERTAIN, -1, score, "candidate_conflict", null)
    }
    if (!top.isAlphanumeric && score >= thr.floorLogitQ10) return Outcome(Outcome.UNCERTAIN, -1, score, "uncertain_score", if (conflict) null else top.code)
    return Outcome(Outcome.REJECT, -1, score, "below_threshold")
}

private fun buildEscalation(
    doc: CanonDoc, cann: CannTables, candidates: List<Candidate>, vetoes: IntArray,
    hits: HitBuffer, webMatches: List<WebOtpMatch>, logits: IntArray,
): Escalation? {
    val eligible = ArrayList<Pair<Int, Candidate>>()
    for (i in candidates.indices) if (vetoes[i] == 0) eligible.add(i to candidates[i])
    if (eligible.isEmpty() || eligible.size > 8) return null
    var hasLetter = false
    for (i in 0 until doc.len) if (doc.classes[i] in ModelConstants.CC_ASCII_LETTER..ModelConstants.CC_LETTER_CONT) { hasLetter = true; break }
    if (!hasLetter) return null

    val candMap = LinkedHashMap<String, String>(); val codeToTag = HashMap<String, String>()
    val tagBestIdx = LinkedHashMap<String, Int>(); val body = StringBuilder(); var cursor = 0; val src = doc.sourceText
    fun sanitizeGap(frag: String): String {
        val clean = frag.replace('⟦', '〈').replace('⟧', '〉')
        val out = StringBuilder(clean.length); var i = 0
        while (i < clean.length) {
            val cp = clean.codePointAt(i); val step = Character.charCount(cp)
            if (cp == 91 && i + 2 < clean.length && (clean[i + 1] == 'C' || clean[i + 1] == 'c') && clean[i + 2] in '0'..'9') { out.append('('); i++; continue }
            when {
                cp == 60 -> out.append("&lt;"); cp == 62 -> out.append("&gt;"); cp == 38 -> out.append("&amp;")
                (cann.entry(cp) and CannTables.IS_DIGIT) != 0 -> out.append('0')
                else -> out.appendCodePoint(cp)
            }
            i += step
        }
        return out.toString()
    }
    for ((idx, c) in eligible) {
        if (c.u16Start < cursor) continue
        body.append(sanitizeGap(src.substring(cursor, c.u16Start)))
        val existing = codeToTag[c.code]
        val tag = if (existing != null) {
            tagBestIdx[existing]?.let { if (logits[idx] > logits[it]) tagBestIdx[existing] = idx }; existing
        } else "C${candMap.size + 1}".also { codeToTag[c.code] = it; candMap[it] = c.code; tagBestIdx[it] = idx }
        body.append("⟦").append(tag).append("⟧"); cursor = c.u16End
    }
    body.append(sanitizeGap(src.substring(cursor)))
    val expSecs = extractExpiresIn(doc, hits); val intent = extractIntent(doc, hits)
    val candResults = LinkedHashMap<String, ExtractResult>()
    for ((tag, bestIdx) in tagBestIdx) {
        val w = candidates[bestIdx]; val lg = logits[bestIdx]
        candResults[tag] = ExtractResult(w.code, w.rawCode, Span(w.srcStart, w.srcEnd),
            extractProvider(doc, candidates, bestIdx, hits, webMatches, vetoes), extractDomain(webMatches, w.code),
            expSecs, intent, if (lg > Int.MIN_VALUE) sigmoidQ10(lg) else 0.0)
    }
    return Escalation("<untrusted_message>\n$body\n</untrusted_message>", candMap, candResults)
}

class Extractor(val model: OtpModel) {
    companion object { fun fromBytes(data: ByteArray): Extractor = Extractor(OtpModel.load(data)) }
    fun analyze(text: String, options: Options = Options()): Analysis = evaluate(text, options, Output.ANALYSIS)
    fun extract(text: String, options: Options = Options()): ExtractResult? = evaluate(text, options, Output.RESULT).result
    fun extractCode(text: String, options: Options = Options()): String? =
        if (options.format == InputFormat.TEXT) extractCodePlainText(text, options) else evaluate(text, options, Output.CODE).result?.code
    fun extractHtml(html: String, options: Options = Options()): ExtractResult? = extract(html, options.copy(format = InputFormat.HTML))
    fun analyzeHtml(html: String, options: Options = Options()): Analysis = analyze(html, options.copy(format = InputFormat.HTML))

    private enum class Output { CODE, RESULT, ANALYSIS }

    private fun extractCodePlainText(text: String, options: Options): String? {
        val limit = options.maxLength ?: 4096; val n0 = text.length
        if (n0 / 2 > limit || (n0 > limit && text.codePointCount(0, n0) > limit) || !hasCandChar(text)) return null
        val scratch = THREAD_SCRATCH.get()
        val doc = canonicalize(text, model.cann, null, scratch, true)
        val res = decideCodePlain(doc, scratch, options)
        if (n0 <= 256 && doc.len > 0) scratch.cps.fill(0, 0, doc.len)
        return res
    }

    private fun hasCandChar(text: String): Boolean {
        for (i in 0 until text.length) { val c = text[i].code; if (c >= 128 || c in 48..57) return true }
        return false
    }

    private fun decideCodeLong(doc: CanonDoc, scratch: Scratch, allowAlpha: Boolean, candLimit: Int): List<Candidate>? {
        val candidates = scanCandidates(doc, null, allowAlpha, candLimit, model.automaton, false)
        if (candidates.isEmpty() || candidates.size > candLimit) return null
        val hitMask = if (candidates.size == 1) {
            val c0 = candidates[0]
            scanLexicon(doc, model.automaton, scratch.hits,
                computeCrossLeftStart(doc, 0, c0.startCp, model.crossClauseMaxWidth),
                computeCrossRightEnd(doc, c0.endCp, doc.len, model.crossClauseMaxWidth))
        } else scanLexicon(doc, model.automaton, scratch.hits)
        if (!(doc.hasAt && doc.hasHash) && (hitMask and EVIDENCE_MASK) == 0 && candidates.none { it.brandPrefix != null }) return null
        return candidates
    }

    private fun decideCodePlain(doc: CanonDoc, scratch: Scratch, options: Options): String? {
        val n = doc.len
        if (n == 0) return null
        if (isBareOnly(doc)) return extractBareDigits(doc, options.allowBareCode)
        val allowAlpha = options.alphanumeric ?: model.defaultAlphanumeric
        if (doc.digitCount < (if (allowAlpha) 1 else 4)) return null
        val thr = model.thresholds; val candLimit = thr.maxCandidates * 2; val hits = scratch.hits
        val candidates = if (n > 384) decideCodeLong(doc, scratch, allowAlpha, candLimit) ?: return null else {
            val hitMask = scanLexicon(doc, model.automaton, hits)
            if (!(doc.hasAt && doc.hasHash) && (hitMask and EVIDENCE_MASK) == 0) {
                var hasHyphen = false; for (i in 0 until n) if (doc.cps[i] == 45) { hasHyphen = true; break }
                if (!hasHyphen) return null
            }
            scanCandidates(doc, hits, allowAlpha, candLimit, null, false)
        }
        if (candidates.isEmpty() || candidates.size > candLimit) return null
        val web = if (doc.hasAt && doc.hasHash) scanWebOtp(doc, candidates) else emptyList()
        val sc = scratch.feat
        if (!computeVetoesAndFeatures(doc, candidates, hits, web, model.sameClauseMaxWidth, model.crossClauseMaxWidth, web.isEmpty(), sc)) return null
        if (candidates.size == 1 && web.isEmpty() && thr.acceptLogitQ10 > Int.MIN_VALUE && thr.conflictLogitQ10 > Int.MIN_VALUE) {
            if (sc.vetoes[0] != 0 || sc.rowsFlat[FeatIdx.IS_ALTERNATIVE] != 0 || evidenceRejection(sc.rowsFlat, 0, candidates[0].isAlphanumeric) != null) return null
            val cutoff = if (candidates[0].isAlphanumeric) thr.acceptLogitAlphaQ10 else thr.acceptLogitQ10
            return if (model.codeHead.meetsThreshold(sc.rowsFlat, 0, cutoff)) candidates[0].code else null
        }
        return decideCodeMulti(candidates, web, sc, thr)
    }

    private fun decideCodeMulti(candidates: List<Candidate>, web: List<WebOtpMatch>, sc: FeatureScratch, thr: DecisionThresholds): String? {
        var best = 0
        for (i in candidates.indices) {
            sc.logits[i] = if (sc.vetoes[i] == 0) model.codeHead.scoreQ10(sc.rowsFlat, i * ModelConstants.FEATURE_COUNT) else Int.MIN_VALUE
            if (sc.logits[i] > sc.logits[best]) best = i
        }
        val o = resolveDecision(candidates, web, sc, best, thr)
        return if (o.kind == Outcome.ACCEPT) candidates[o.idx].code else null
    }

    private fun evaluate(text: String, options: Options, output: Output): Analysis {
        val full = output == Output.ANALYSIS
        val details = if (full) ArrayList<CandidateAnalysis>() else null
        fun reject(reason: String, confidence: Double = 0.0) =
            Analysis(Decision.REJECT, null, null, confidence, details.orEmpty(), if (full) listOf(reason) else emptyList(), null)

        val html = options.format == InputFormat.HTML || (options.format == InputFormat.AUTO && looksLikeHtml(text))
        val limit = options.maxLength ?: if (html) 262144 else 4096
        if (text.length / 2 > limit || (text.length > limit && text.codePointCount(0, text.length) > limit)) return reject("input_too_long")
        val doc = if (html) {
            val (plain, styles) = streamHtmlToText(text) ?: return reject("input_too_long")
            canonicalize(plain, model.cann, styles)
        } else {
            if (!full && !hasCandChar(text)) return reject("no_candidates")
            canonicalize(text, model.cann)
        }
        val n = doc.len; if (n == 0) return reject("empty")
        if (isBareOnly(doc)) {
            val code = extractBareDigits(doc, options.allowBareCode) ?: return reject("bare_code_disabled")
            val res = ExtractResult(code, doc.sourceText.substring(doc.u16Start[0], doc.utf16End(n)), Span(doc.srcStart[0], doc.sourceEnd(n)), null, null, null, null, 1.0)
            return Analysis(Decision.ACCEPT, res, null, 1.0, emptyList(), listOf("bare_code"), null)
        }
        val allowAlpha = options.alphanumeric ?: model.defaultAlphanumeric
        if (doc.digitCount < (if (allowAlpha) 1 else 4)) return reject("no_candidates")
        val hits = HitBuffer(64); val hitMask = scanLexicon(doc, model.automaton, hits)
        if (!full && !(doc.hasAt && doc.hasHash) && (hitMask and EVIDENCE_MASK) == 0) {
            var hasHyphen = false; for (i in 0 until n) if (doc.cps[i] == 45) { hasHyphen = true; break }
            if (!hasHyphen) return reject("no_otp_evidence")
        }
        val thr = model.thresholds; val candidates = scanCandidates(doc, hits, allowAlpha, thr.maxCandidates * 2)
        if (candidates.isEmpty()) return reject("no_candidates")
        if (candidates.size > thr.maxCandidates * 2) return reject("too_many_candidates")

        val web = if (doc.hasAt && doc.hasHash) scanWebOtp(doc, candidates) else emptyList()
        val sc = FeatureScratch()
        computeVetoesAndFeatures(doc, candidates, hits, web, model.sameClauseMaxWidth, model.crossClauseMaxWidth, false, sc)
        var best = 0
        for (i in candidates.indices) {
            val fOff = i * ModelConstants.FEATURE_COUNT
            sc.logits[i] = if (sc.vetoes[i] == 0) model.codeHead.scoreQ10(sc.rowsFlat, fOff) else Int.MIN_VALUE
            if (sc.logits[i] > sc.logits[best]) best = i
            if (full) {
                val c = candidates[i]
                details!!.add(CandidateAnalysis(c.code, c.rawCode, Span(c.srcStart, c.srcEnd), c.isAlphanumeric, sc.logits[i], sc.vetoes[i], sc.rowsFlat.copyOfRange(fOff, fOff + ModelConstants.FEATURE_COUNT)))
            }
        }
        val o = resolveDecision(candidates, web, sc, best, thr)
        return when (o.kind) {
            Outcome.ACCEPT -> {
                val c = candidates[o.idx]; val meta = output != Output.CODE; val conf = if (meta) sigmoidQ10(o.logit) else 0.0
                val res = ExtractResult(c.code, c.rawCode, Span(c.srcStart, c.srcEnd),
                    if (meta) extractProvider(doc, candidates, o.idx, hits, web, sc.vetoes) else null,
                    if (meta) extractDomain(web, c.code) else null,
                    if (meta) extractExpiresIn(doc, hits) else null, if (meta) extractIntent(doc, hits) else null, conf)
                Analysis(Decision.ACCEPT, res, null, conf, details.orEmpty(), if (full) listOf(o.reason) else emptyList(), null)
            }
            Outcome.UNCERTAIN -> if (!full) reject(o.reason) else Analysis(Decision.UNCERTAIN, null, o.guess, sigmoidQ10(o.logit), details.orEmpty(), listOf(o.reason),
                buildEscalation(doc, model.cann, candidates, sc.vetoes, hits, web, sc.logits))
            else -> if (o.veto != 0) Analysis(Decision.REJECT, null, null, 0.0, details.orEmpty(),
                if (full) VetoFlags.NAMES.filter { (o.veto and it.first) != 0 }.map { it.second } else emptyList(), null)
            else reject(o.reason, if (full && o.reason == "below_threshold") sigmoidQ10(o.logit) else 0.0)
        }
    }
}

object OtpXtract {
    val shared: Extractor by lazy { Extractor.fromBytes(decompressLzss(decodeBase64Chunks(EmbeddedModel.lzBase64Chunks))) }
    fun extractCode(text: String, options: Options = Options()): String? = shared.extractCode(text, options)
    fun extract(text: String, options: Options = Options()): ExtractResult? = shared.extract(text, options)
    fun analyze(text: String, options: Options = Options()): Analysis = shared.analyze(text, options)
    fun extractHtml(html: String, options: Options = Options()): ExtractResult? = shared.extractHtml(html, options)
    fun analyzeHtml(html: String, options: Options = Options()): Analysis = shared.analyzeHtml(html, options)
}
