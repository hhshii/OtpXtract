package dev.otpxtract

import kotlin.math.exp

enum class Decision(val wireName: String) {
    ACCEPT("accept"),
    UNCERTAIN("uncertain"),
    REJECT("reject"),
}

enum class InputFormat { TEXT, HTML, AUTO }

data class Options(
    val allowBareCode: Boolean = false,
    val alphanumeric: Boolean? = null,
    val maxLength: Int? = null,
    val format: InputFormat = InputFormat.TEXT,
)

data class Span(val start: Int, val end: Int)

data class ExtractResult(
    val code: String,
    val rawCode: String,
    val span: Span,
    val provider: String?,
    val domain: String?,
    val expiresIn: Int?,
    val intent: String?,
    val confidence: Double,
)

data class CandidateAnalysis(
    val code: String,
    val rawCode: String,
    val span: Span,
    val isAlphanumeric: Boolean,
    val logit: Int,
    val vetoes: Int,
    val features: IntArray,
)

data class Escalation(
    val maskedText: String,
    val candidateMap: Map<String, String>,
    val candidateResults: Map<String, ExtractResult>,
) {
    private fun normalizeKey(answerLabel: String): String {
        val key = answerLabel.trim()
        return when {
            key.startsWith('[') -> key.removeSurrounding("[", "]")
            else -> key.removeSurrounding("⟦", "⟧")
        }.uppercase()
    }

    fun resolve(answerLabel: String): String? = candidateMap[normalizeKey(answerLabel)]

    fun resolveResult(answerLabel: String): ExtractResult? = candidateResults[normalizeKey(answerLabel)]
}

class Analysis(
    val decision: Decision,
    val result: ExtractResult?,
    val bestGuess: String?,
    val confidence: Double,
    val candidates: List<CandidateAnalysis>,
    val reasons: List<String>,
    private val esc: Escalation?,
) {
    fun escalation(): Escalation? = esc

    fun metadata(forCode: String): ExtractResult? {
        if (result != null && result.code == forCode) return result
        if (esc != null) {
            for (r in esc.candidateResults.values) if (r.code == forCode) return r
        }
        return null
    }
}

private fun sigmoidQ10(logitQ10: Int): Double {
    val x = logitQ10 / 1024.0
    if (x >= 20.0) return 1.0
    if (x <= -20.0) return 0.0
    return 1.0 / (1.0 + exp(-x))
}

private fun looksLikeHtml(text: String): Boolean {
    var end = 0
    var count = 0
    while (end < text.length && count < 512) {
        end += Character.charCount(text.codePointAt(end))
        count++
    }
    val low = asciiLower(text.substring(0, end))
    return "<html" in low || "<body" in low || "<div" in low || "<table" in low || "<p>" in low || "<!doctype html" in low
}

private fun buildEscalation(
    doc: CanonDoc,
    cann: CannTables,
    candidates: List<Candidate>,
    vetoes: IntArray,
    hits: List<LexiconHit>,
    webMatches: List<WebOtpMatch>,
    logits: IntArray,
): Escalation? {
    val eligible = ArrayList<Pair<Int, Candidate>>()
    for (i in candidates.indices) if (vetoes[i] == 0) eligible.add(i to candidates[i])
    if (eligible.isEmpty() || eligible.size > 8) return null
    val hasLetter = doc.classes.any {
        it == ModelConstants.CC_ASCII_LETTER || it == ModelConstants.CC_OTHER_LETTER || it == ModelConstants.CC_LETTER_CONT
    }
    if (!hasLetter) return null

    val candMap = LinkedHashMap<String, String>()
    val codeToTag = HashMap<String, String>()
    val tagBestIdx = LinkedHashMap<String, Int>()
    val body = StringBuilder()
    var cursor = 0
    val src = doc.sourceText

    fun sanitizeGap(frag: String): String {
        val clean = frag.replace('⟦', '〈').replace('⟧', '〉')
        val out = StringBuilder(clean.length)
        var i = 0
        while (i < clean.length) {
            val cp = clean.codePointAt(i)
            val step = Character.charCount(cp)
            if (cp == 91 && i + 2 < clean.length && (clean[i + 1] == 'C' || clean[i + 1] == 'c') && clean[i + 2] in '0'..'9') {
                out.append('('); i += 1; continue
            }
            when {
                cp == 60 -> out.append("&lt;")
                cp == 62 -> out.append("&gt;")
                cp == 38 -> out.append("&amp;")
                (cann.entry(cp) and CannTables.DIGIT) != 0 -> out.append('0')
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
            val prevIdx = tagBestIdx[existing]
            if (prevIdx != null && logits[idx] > logits[prevIdx]) tagBestIdx[existing] = idx
            existing
        } else {
            val t = "C${candMap.size + 1}"
            codeToTag[c.code] = t
            candMap[t] = c.code
            tagBestIdx[t] = idx
            t
        }
        body.append("⟦").append(tag).append("⟧")
        cursor = c.u16End
    }
    body.append(sanitizeGap(src.substring(cursor)))

    val expSecs = extractExpiresIn(doc, hits)
    val intent = extractIntent(doc, hits)
    val candResults = LinkedHashMap<String, ExtractResult>()
    for ((tag, bestIdx) in tagBestIdx) {
        val w = candidates[bestIdx]
        val lg = logits[bestIdx]
        candResults[tag] = ExtractResult(
            code = w.code,
            rawCode = w.rawCode,
            span = Span(w.srcStart, w.srcEnd),
            provider = extractProvider(doc, candidates, bestIdx, hits, webMatches, vetoes),
            domain = extractDomain(webMatches, w.code),
            expiresIn = expSecs,
            intent = intent,
            confidence = if (lg > Int.MIN_VALUE) sigmoidQ10(lg) else 0.0,
        )
    }
    return Escalation("<untrusted_message>\n$body\n</untrusted_message>", candMap, candResults)
}

class Extractor(val model: OtpModel) {
    companion object {
        fun fromBytes(data: ByteArray): Extractor = Extractor(OtpModel.load(data))
    }

    fun analyze(text: String, options: Options = Options()): Analysis = evaluate(text, options, Output.ANALYSIS)
    fun extract(text: String, options: Options = Options()): ExtractResult? = evaluate(text, options, Output.RESULT).result
    fun extractCode(text: String, options: Options = Options()): String? = evaluate(text, options, Output.CODE).result?.code

    private enum class Output { CODE, RESULT, ANALYSIS }

    private fun evaluate(text: String, options: Options, output: Output): Analysis {
        val full = output == Output.ANALYSIS
        val details = if (full) ArrayList<CandidateAnalysis>() else null
        fun reject(reason: String, confidence: Double = 0.0): Analysis =
            Analysis(Decision.REJECT, null, null, confidence, details.orEmpty(), if (full) listOf(reason) else emptyList(), null)

        val html = options.format == InputFormat.HTML || (options.format == InputFormat.AUTO && looksLikeHtml(text))
        val limit = options.maxLength ?: if (html) 262144 else 4096
        if (text.length / 2 > limit || (text.length > limit && text.codePointCount(0, text.length) > limit)) {
            return reject("input_too_long")
        }

        val doc = if (html) {
            val (plain, styles) = streamHtmlToText(text) ?: return reject("input_too_long")
            canonicalize(plain, model.cann, styles)
        } else {
            if (!full && text.none { it.code >= 128 || it in '0'..'9' }) return reject("no_candidates")
            canonicalize(text, model.cann)
        }
        if (doc.cps.isEmpty()) return reject("empty")
        if (doc.cps.indices.all { doc.classes[it] == ModelConstants.CC_DIGIT || doc.cps[it] == 32 || doc.cps[it] == 45 }) {
            if (!options.allowBareCode || doc.digitCount !in 4..8) return reject("bare_code_disabled")
            var script = 0
            val digits = StringBuilder(doc.digitCount)
            for (i in doc.cps.indices) {
                if (doc.classes[i] != ModelConstants.CC_DIGIT) continue
                if (script != 0 && script != doc.digitScripts[i]) return reject("bare_code_disabled")
                script = doc.digitScripts[i]
                digits.append(doc.cps[i].toChar())
            }
            val end = doc.cps.size
            val result = ExtractResult(
                digits.toString(), doc.sourceText.substring(doc.u16Start[0], doc.utf16End(end)),
                Span(doc.srcStart[0], doc.sourceEnd(end)), null, null, null, null, 1.0,
            )
            return Analysis(Decision.ACCEPT, result, null, 1.0, emptyList(), listOf("bare_code"), null)
        }

        val allowAlpha = options.alphanumeric ?: model.defaultAlphanumeric
        if (doc.digitCount < (if (allowAlpha) 1 else 4)) return reject("no_candidates")
        val hits = scanLexicon(doc, model.automaton)
        // Keep WebOTP and hyphenated brand codes even in the absence of lexicon cues.
        if (!full && !(doc.hasAt && doc.hasHash) &&
            hits.none { it.catId <= ModelConstants.CAT_AUTH_PURPOSE || it.catId == ModelConstants.CAT_CHANGE_CONTACT } &&
            45 !in doc.cps) return reject("no_otp_evidence")
        val thr = model.thresholds
        val candidates = scanCandidates(doc, hits, allowAlpha, thr.maxCandidates * 2)
        if (candidates.isEmpty()) return reject("no_candidates")
        if (candidates.size > thr.maxCandidates * 2) return reject("too_many_candidates")

        val web = if (doc.hasAt && doc.hasHash) scanWebOtp(doc, candidates) else emptyList()
        val scored = CandidateFeatures(doc, candidates, hits, web, model.sameClauseMaxWidth, model.crossClauseMaxWidth)
        val vetoes = scored.vetoes
        val features = scored.rows
        val logits = IntArray(candidates.size)
        var best = 0
        for (i in candidates.indices) {
            val c = candidates[i]
            logits[i] = if (vetoes[i] == 0) model.codeHead.scoreQ10(features[i]) else Int.MIN_VALUE
            if (logits[i] > logits[best]) best = i
            details?.add(CandidateAnalysis(c.code, c.rawCode, Span(c.srcStart, c.srcEnd),
                c.isAlphanumeric, logits[i], vetoes[i], features[i]))
        }

        fun accept(index: Int, logit: Int, reason: String): Analysis {
            val c = candidates[index]
            val metadata = output != Output.CODE
            val confidence = if (metadata) sigmoidQ10(logit) else 0.0
            val result = ExtractResult(
                c.code, c.rawCode, Span(c.srcStart, c.srcEnd),
                provider = if (metadata) extractProvider(doc, candidates, index, hits, web, vetoes) else null,
                domain = if (metadata) extractDomain(web, c.code) else null,
                expiresIn = if (metadata) extractExpiresIn(doc, hits) else null,
                intent = if (metadata) extractIntent(doc, hits) else null,
                confidence = confidence,
            )
            return Analysis(Decision.ACCEPT, result, null, confidence, details.orEmpty(), if (full) listOf(reason) else emptyList(), null)
        }

        if (web.isNotEmpty()) {
            val code = web.first().code
            if (web.any { it.code != code }) return reject("webotp_conflict")
            var match = -1
            for (i in candidates.indices) {
                if (candidates[i].code == code) {
                    if (match < 0 || logits[i] > logits[match]) match = i
                } else if (vetoes[i] == 0 && logits[i] >= thr.conflictLogitQ10) {
                    return reject("webotp_body_conflict")
                }
            }
            if (match < 0) return reject("webotp_conflict")
            return accept(match, maxOf(logits[match], thr.acceptLogitQ10), "webotp")
        }

        // Merge flags for the winning value and find the best distinct competitor.
        val top = candidates[best]
        val score = logits[best]
        val f = features[best]
        var veto = vetoes[best]
        var alternative = f[FeatIdx.IS_ALTERNATIVE]
        var second = Int.MIN_VALUE
        for (i in candidates.indices) {
            if (i == best) continue
            if (candidates[i].code == top.code) {
                veto = minOf(veto, vetoes[i])
                alternative = alternative or features[i][FeatIdx.IS_ALTERNATIVE]
            } else {
                second = maxOf(second, logits[i])
            }
        }
        if (veto != 0) {
            val reasons = if (full) VetoFlags.NAMES.filter { (veto and it.first) != 0 }.map { it.second } else emptyList()
            return Analysis(Decision.REJECT, null, null, 0.0, details.orEmpty(), reasons, null)
        }
        if (alternative != 0) return reject("alternative_conflict")
        val strong = f[FeatIdx.SAME_STRONG_LR] > 0 || f[FeatIdx.SAME_SHORT_L] > 0 || f[FeatIdx.SAME_SHORT_R] > 0 ||
            f[FeatIdx.SAME_AUTH_L] > 0 || f[FeatIdx.SAME_AUTH_R] > 0 || f[FeatIdx.CROSS_STRONG] > 0 || f[FeatIdx.HAS_BRACKET_LABEL_R] > 0
        if (!strong) {
            val weak = f[FeatIdx.SAME_WEAK_L] > 0 || f[FeatIdx.SAME_WEAK_R] > 0 || f[FeatIdx.SAME_CHANGE_CONTACT_L] > 0 ||
                f[FeatIdx.CROSS_AUTH] > 0 || f[FeatIdx.CROSS_REF_LABEL_L] > 0 || f[FeatIdx.IS_WEBOTP] > 0 || f[FeatIdx.HAS_BRAND_PREFIX] > 0
            if (!weak) return reject("no_otp_evidence")
            if (top.isAlphanumeric) return reject("insufficient_alpha_evidence")
        }

        val threshold = if (top.isAlphanumeric) thr.acceptLogitAlphaQ10 else thr.acceptLogitQ10
        val conflict = second >= thr.conflictLogitQ10
        val reason: String
        val guess: String?
        if (score >= threshold) {
            if (second >= thr.acceptLogitQ10 || second == score) return reject("multiple_strong_candidates")
            if (!conflict && (second == Int.MIN_VALUE || score.toLong() - second >= thr.minMarginQ10)) {
                return accept(best, score, "gbdt_accept")
            }
            reason = "candidate_conflict"
            guess = null
        } else if (!top.isAlphanumeric && score >= thr.floorLogitQ10) {
            reason = "uncertain_score"
            guess = if (conflict) null else top.code
        } else {
            return reject("below_threshold", if (full) sigmoidQ10(score) else 0.0)
        }
        if (!full) return reject(reason)
        val escalation = buildEscalation(doc, model.cann, candidates, vetoes, hits, web, logits)
        return Analysis(Decision.UNCERTAIN, null, guess, sigmoidQ10(score), details.orEmpty(), listOf(reason), escalation)
    }

    fun extractHtml(html: String, options: Options = Options()): ExtractResult? = extract(html, options.copy(format = InputFormat.HTML))
    fun analyzeHtml(html: String, options: Options = Options()): Analysis = analyze(html, options.copy(format = InputFormat.HTML))
}

object OtpXtract {
    val shared: Extractor by lazy {
        Extractor.fromBytes(decompressLzss(decodeBase64Chunks(EmbeddedModel.lzBase64Chunks)))
    }

    fun extractCode(text: String, options: Options = Options()): String? = shared.extractCode(text, options)
    fun extract(text: String, options: Options = Options()): ExtractResult? = shared.extract(text, options)
    fun analyze(text: String, options: Options = Options()): Analysis = shared.analyze(text, options)
    fun extractHtml(html: String, options: Options = Options()): ExtractResult? = shared.extractHtml(html, options)
    fun analyzeHtml(html: String, options: Options = Options()): Analysis = shared.analyzeHtml(html, options)
}
