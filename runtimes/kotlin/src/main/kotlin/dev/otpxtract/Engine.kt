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
    private fun normalizeKey(answerLabel: String): String =
        answerLabel.trim().trim('⟦', '⟧', '[', ']').uppercase()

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
    val low = asciiLower(text.substring(0, minOf(512, text.length)))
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

    val ordered = eligible.sortedBy { it.second.u16Start }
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
            if (cann.ndDigitPacked(cp) >= 0) {
                out.append('0')
            } else {
                out.appendCodePoint(cp)
            }
            i += step
        }
        return out.toString()
    }

    for ((idx, c) in ordered) {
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

    fun analyze(text: String, options: Options = Options()): Analysis {
        val isHtml = options.format == InputFormat.HTML || (options.format == InputFormat.AUTO && looksLikeHtml(text))
        val maxLen = options.maxLength ?: if (isHtml) 262144 else 4096
        if (text.codePointCount(0, text.length) > maxLen) {
            return Analysis(Decision.REJECT, null, null, 0.0, emptyList(), listOf("input_too_long"), null)
        }

        val doc = if (isHtml) {
            val (plain, styles) = streamHtmlToText(text)
            if (plain.codePointCount(0, plain.length) > 16384) {
                return Analysis(Decision.REJECT, null, null, 0.0, emptyList(), listOf("input_too_long"), null)
            }
            canonicalize(plain, model.cann, styles)
        } else {
            canonicalize(text, model.cann)
        }

        if (doc.cps.isEmpty()) {
            return Analysis(Decision.REJECT, null, null, 0.0, emptyList(), listOf("empty"), null)
        }

        var allBare = true
        for (i in doc.cps.indices) {
            if (doc.classes[i] != ModelConstants.CC_DIGIT && doc.cps[i] != 32 && doc.cps[i] != 45) { allBare = false; break }
        }
        if (allBare) {
            val digits = StringBuilder()
            val scripts = HashSet<Int>()
            for (i in doc.cps.indices) {
                if (doc.classes[i] == ModelConstants.CC_DIGIT) {
                    digits.append(doc.cps[i].toChar()); scripts.add(doc.digitScripts[i])
                }
            }
            if (options.allowBareCode && scripts.size == 1 && digits.length in 4..8) {
                val last = doc.cps.size - 1
                val res = ExtractResult(
                    digits.toString(), doc.sourceText.substring(doc.u16Start[0], doc.u16End[last]),
                    Span(doc.srcStart[0], doc.srcEnd[last]), null, null, null, null, 1.0,
                )
                return Analysis(Decision.ACCEPT, res, null, 1.0, emptyList(), listOf("bare_code"), null)
            }
            return Analysis(Decision.REJECT, null, null, 0.0, emptyList(), listOf("bare_code_disabled"), null)
        }

        val allowAlpha = options.alphanumeric ?: model.defaultAlphanumeric
        if ((!allowAlpha && doc.digitCount < 4) || doc.digitCount == 0) {
            return Analysis(Decision.REJECT, null, null, 0.0, emptyList(), listOf("no_candidates"), null)
        }
        val hits = scanLexicon(doc, model.automaton)
        val webMatches = if (doc.hasAt && doc.hasHash) scanWebOtp(doc) else emptyList()
        val candidates = scanCandidates(doc, hits, allowAlpha)

        if (candidates.isEmpty()) {
            return Analysis(Decision.REJECT, null, null, 0.0, emptyList(), listOf("no_candidates"), null)
        }
        if (candidates.size > model.thresholds.maxCandidates * 2) {
            return Analysis(Decision.REJECT, null, null, 0.0, emptyList(), listOf("too_many_candidates"), null)
        }

        val (vetoes, featMatrix) = computeVetoesAndFeatures(
            doc, candidates, hits, webMatches, model.sameClauseMaxWidth, model.crossClauseMaxWidth,
        )

        val logits = IntArray(candidates.size)
        val candAnalyses = ArrayList<CandidateAnalysis>(candidates.size)
        for (idx in candidates.indices) {
            val c = candidates[idx]; val v = vetoes[idx]; val f = featMatrix[idx]
            val lg = if (v != 0) Int.MIN_VALUE else model.codeHead.scoreQ10(f)
            logits[idx] = lg
            candAnalyses.add(CandidateAnalysis(c.code, c.rawCode, Span(c.srcStart, c.srcEnd), c.isAlphanumeric, lg, v, f))
        }

        val webCodes = webMatches.map { it.code }.toSortedSet().toList()
        if (webCodes.size > 1) {
            return Analysis(Decision.REJECT, null, null, 0.0, candAnalyses, listOf("webotp_conflict"), null)
        }

        data class BestEntry(var maxLg: Int, var bestIdx: Int, var anyAlt: Boolean, var isAlpha: Boolean, var minVeto: Int)
        val bestByCode = LinkedHashMap<String, BestEntry>()
        for (idx in candidates.indices) {
            val c = candidates[idx]; val lg = logits[idx]; val alt = featMatrix[idx][FeatIdx.IS_ALTERNATIVE] == 1; val v = vetoes[idx]
            val prev = bestByCode[c.code]
            if (prev == null) {
                bestByCode[c.code] = BestEntry(lg, idx, alt, c.isAlphanumeric, v)
            } else {
                if (lg > prev.maxLg) { prev.maxLg = lg; prev.bestIdx = idx; prev.isAlpha = c.isAlphanumeric }
                prev.anyAlt = prev.anyAlt || alt
                prev.minVeto = minOf(prev.minVeto, v)
            }
        }

        val thr = model.thresholds
        if (webCodes.size == 1) {
            val wcode = webCodes[0]
            val hasConflict = bestByCode.entries.any { (ck, e) -> ck != wcode && e.minVeto == 0 && e.maxLg >= thr.conflictLogitQ10 }
            if (hasConflict) return Analysis(Decision.REJECT, null, null, 0.0, candAnalyses, listOf("webotp_body_conflict"), null)
            val we = bestByCode[wcode]
            if (we != null) {
                val conf = sigmoidQ10(maxOf(we.maxLg, thr.acceptLogitQ10))
                val res = makeResult(doc, candidates, we.bestIdx, hits, webMatches, vetoes, conf)
                return Analysis(Decision.ACCEPT, res, null, conf, candAnalyses, listOf("webotp"), null)
            }
        }

        val ranked = bestByCode.entries.sortedWith(compareByDescending<Map.Entry<String, BestEntry>> { it.value.maxLg }.thenBy { it.value.bestIdx })
        val topCode = ranked[0].key; val top = ranked[0].value
        val secondLg = if (ranked.size > 1) ranked[1].value.maxLg else Int.MIN_VALUE

        if (top.minVeto != 0) {
            val reasons = VetoFlags.NAMES.filter { (top.minVeto and it.first) != 0 }.map { it.second }
            return Analysis(Decision.REJECT, null, null, 0.0, candAnalyses, reasons, null)
        }
        if (top.anyAlt) return Analysis(Decision.REJECT, null, null, 0.0, candAnalyses, listOf("alternative_conflict"), null)

        val tf = featMatrix[top.bestIdx]
        val hasAnyEvidence =
            tf[FeatIdx.SAME_STRONG_LR] > 0 || tf[FeatIdx.SAME_SHORT_L] > 0 || tf[FeatIdx.SAME_SHORT_R] > 0 ||
                tf[FeatIdx.SAME_WEAK_L] > 0 || tf[FeatIdx.SAME_WEAK_R] > 0 || tf[FeatIdx.SAME_AUTH_L] > 0 ||
                tf[FeatIdx.SAME_AUTH_R] > 0 || tf[FeatIdx.SAME_CHANGE_CONTACT_L] > 0 || tf[FeatIdx.CROSS_STRONG] > 0 ||
                tf[FeatIdx.CROSS_AUTH] > 0 || tf[FeatIdx.CROSS_REF_LABEL_L] > 0 || tf[FeatIdx.HAS_BRACKET_LABEL_R] > 0 ||
                tf[FeatIdx.IS_WEBOTP] > 0 || tf[FeatIdx.HAS_BRAND_PREFIX] > 0
        if (!hasAnyEvidence) return Analysis(Decision.REJECT, null, null, 0.0, candAnalyses, listOf("no_otp_evidence"), null)

        if (top.isAlpha) {
            val hasAlphaEv =
                tf[FeatIdx.SAME_STRONG_LR] > 0 || tf[FeatIdx.SAME_SHORT_L] > 0 || tf[FeatIdx.SAME_SHORT_R] > 0 ||
                    tf[FeatIdx.SAME_AUTH_L] > 0 || tf[FeatIdx.SAME_AUTH_R] > 0 || tf[FeatIdx.CROSS_STRONG] > 0 ||
                    tf[FeatIdx.HAS_BRACKET_LABEL_R] > 0
            if (!hasAlphaEv) return Analysis(Decision.REJECT, null, null, 0.0, candAnalyses, listOf("insufficient_alpha_evidence"), null)
        }

        val acceptT = if (top.isAlpha) thr.acceptLogitAlphaQ10 else thr.acceptLogitQ10
        if (top.maxLg >= acceptT) {
            if (secondLg >= thr.acceptLogitQ10 || (ranked.size > 1 && top.maxLg == secondLg)) {
                return Analysis(Decision.REJECT, null, null, 0.0, candAnalyses, listOf("multiple_strong_candidates"), null)
            }
            if (secondLg >= thr.conflictLogitQ10 || (thr.minMarginQ10 > 0 && secondLg != Int.MIN_VALUE && top.maxLg.toLong() - secondLg.toLong() < thr.minMarginQ10.toLong())) {
                return Analysis(Decision.UNCERTAIN, null, null, sigmoidQ10(top.maxLg), candAnalyses, listOf("candidate_conflict"), buildEscalation(doc, model.cann, candidates, vetoes, hits, webMatches, logits))
            }
            val conf = sigmoidQ10(top.maxLg)
            val res = makeResult(doc, candidates, top.bestIdx, hits, webMatches, vetoes, conf)
            return Analysis(Decision.ACCEPT, res, null, conf, candAnalyses, listOf("gbdt_accept"), null)
        }

        if (!top.isAlpha && top.maxLg >= thr.floorLogitQ10) {
            val guess = if (secondLg >= thr.conflictLogitQ10) null else topCode
            return Analysis(Decision.UNCERTAIN, null, guess, sigmoidQ10(top.maxLg), candAnalyses, listOf("uncertain_score"), buildEscalation(doc, model.cann, candidates, vetoes, hits, webMatches, logits))
        }

        val conf = if (top.maxLg > Int.MIN_VALUE) sigmoidQ10(top.maxLg) else 0.0
        return Analysis(Decision.REJECT, null, null, conf, candAnalyses, listOf("below_threshold"), null)
    }

    private fun makeResult(
        doc: CanonDoc, candidates: List<Candidate>, winnerIdx: Int, hits: List<LexiconHit>, webMatches: List<WebOtpMatch>, vetoes: IntArray, confidence: Double,
    ): ExtractResult {
        val w = candidates[winnerIdx]
        return ExtractResult(
            code = w.code,
            rawCode = w.rawCode,
            span = Span(w.srcStart, w.srcEnd),
            provider = extractProvider(doc, candidates, winnerIdx, hits, webMatches, vetoes),
            domain = extractDomain(webMatches, w.code),
            expiresIn = extractExpiresIn(doc, hits),
            intent = extractIntent(doc, hits),
            confidence = confidence,
        )
    }

    fun extract(text: String, options: Options = Options()): ExtractResult? = analyze(text, options).result
    fun extractCode(text: String, options: Options = Options()): String? {
        val isHtml = options.format == InputFormat.HTML || (options.format == InputFormat.AUTO && looksLikeHtml(text))
        val maxLen = options.maxLength ?: if (isHtml) 262144 else 4096
        if (text.codePointCount(0, text.length) > maxLen) return null
        val doc = if (isHtml) {
            val (plain, styles) = streamHtmlToText(text)
            if (plain.codePointCount(0, plain.length) > 16384) return null
            canonicalize(plain, model.cann, styles)
        } else {
            canonicalize(text, model.cann)
        }
        if (doc.cps.isEmpty()) return null
        var allBare = true
        for (i in doc.cps.indices) {
            if (doc.classes[i] != ModelConstants.CC_DIGIT && doc.cps[i] != 32 && doc.cps[i] != 45) { allBare = false; break }
        }
        if (allBare) {
            if (!options.allowBareCode) return null
            val digits = StringBuilder()
            var sc0 = 0
            for (i in doc.cps.indices) {
                if (doc.classes[i] == ModelConstants.CC_DIGIT) {
                    val sc = doc.digitScripts[i]
                    if (sc0 == 0) sc0 = sc else if (sc != sc0) return null
                    digits.append(doc.cps[i].toChar())
                }
            }
            return if (digits.length in 4..8) digits.toString() else null
        }

        val allowAlpha = options.alphanumeric ?: model.defaultAlphanumeric
        if ((!allowAlpha && doc.digitCount < 4) || doc.digitCount == 0) return null

        val hits = scanLexicon(doc, model.automaton)
        val webMatches = if (doc.hasAt && doc.hasHash) scanWebOtp(doc) else emptyList()
        val candidates = scanCandidates(doc, hits, allowAlpha)
        val nCand = candidates.size
        if (nCand == 0 || nCand > model.thresholds.maxCandidates * 2) return null

        val (vetoes, featMatrix) = computeVetoesAndFeatures(
            doc, candidates, hits, webMatches, model.sameClauseMaxWidth, model.crossClauseMaxWidth,
        )
        val thr = model.thresholds
        var webCode: String? = null
        if (webMatches.isNotEmpty()) {
            val first = webMatches[0].code
            for (k in 1 until webMatches.size) if (webMatches[k].code != first) return null
            webCode = first
        }
        fun hasAny(tf: IntArray): Boolean =
            tf[FeatIdx.SAME_STRONG_LR] > 0 || tf[FeatIdx.SAME_SHORT_L] > 0 || tf[FeatIdx.SAME_SHORT_R] > 0 ||
                tf[FeatIdx.SAME_WEAK_L] > 0 || tf[FeatIdx.SAME_WEAK_R] > 0 || tf[FeatIdx.SAME_AUTH_L] > 0 ||
                tf[FeatIdx.SAME_AUTH_R] > 0 || tf[FeatIdx.SAME_CHANGE_CONTACT_L] > 0 || tf[FeatIdx.CROSS_STRONG] > 0 ||
                tf[FeatIdx.CROSS_AUTH] > 0 || tf[FeatIdx.CROSS_REF_LABEL_L] > 0 || tf[FeatIdx.HAS_BRACKET_LABEL_R] > 0 ||
                tf[FeatIdx.IS_WEBOTP] > 0 || tf[FeatIdx.HAS_BRAND_PREFIX] > 0
        fun hasAlpha(tf: IntArray): Boolean =
            tf[FeatIdx.SAME_STRONG_LR] > 0 || tf[FeatIdx.SAME_SHORT_L] > 0 || tf[FeatIdx.SAME_SHORT_R] > 0 ||
                tf[FeatIdx.SAME_AUTH_L] > 0 || tf[FeatIdx.SAME_AUTH_R] > 0 || tf[FeatIdx.CROSS_STRONG] > 0 ||
                tf[FeatIdx.HAS_BRACKET_LABEL_R] > 0

        if (nCand == 1) {
            val c = candidates[0]
            if (webCode != null) return if (c.code == webCode) webCode else null
            if (vetoes[0] != 0) return null
            val tf = featMatrix[0]
            if (tf[FeatIdx.IS_ALTERNATIVE] == 1 || !hasAny(tf)) return null
            if (c.isAlphanumeric && !hasAlpha(tf)) return null
            val lg = model.codeHead.scoreQ10(tf)
            val acceptT = if (c.isAlphanumeric) thr.acceptLogitAlphaQ10 else thr.acceptLogitQ10
            return if (lg >= acceptT) c.code else null
        }

        data class BestEntry(var maxLg: Int, var bestIdx: Int, var anyAlt: Boolean, var isAlpha: Boolean, var minVeto: Int)
        val bestByCode = LinkedHashMap<String, BestEntry>(nCand)
        for (idx in 0 until nCand) {
            val c = candidates[idx]; val v = vetoes[idx]
            val lg = if (v != 0) Int.MIN_VALUE else model.codeHead.scoreQ10(featMatrix[idx])
            val alt = featMatrix[idx][FeatIdx.IS_ALTERNATIVE] == 1
            val prev = bestByCode[c.code]
            if (prev == null) bestByCode[c.code] = BestEntry(lg, idx, alt, c.isAlphanumeric, v)
            else {
                if (lg > prev.maxLg) { prev.maxLg = lg; prev.bestIdx = idx; prev.isAlpha = c.isAlphanumeric }
                prev.anyAlt = prev.anyAlt || alt
                prev.minVeto = minOf(prev.minVeto, v)
            }
        }
        if (webCode != null) {
            if (bestByCode.entries.any { (ck, e) -> ck != webCode && e.minVeto == 0 && e.maxLg >= thr.conflictLogitQ10 }) return null
            return if (bestByCode.containsKey(webCode)) webCode else null
        }
        val ranked = bestByCode.entries.sortedWith(compareByDescending<Map.Entry<String, BestEntry>> { it.value.maxLg }.thenBy { it.value.bestIdx })
        val topCode = ranked[0].key; val top = ranked[0].value
        val secondLg = if (ranked.size > 1) ranked[1].value.maxLg else Int.MIN_VALUE
        if (top.minVeto != 0 || top.anyAlt) return null
        val tf = featMatrix[top.bestIdx]
        if (!hasAny(tf)) return null
        if (top.isAlpha && !hasAlpha(tf)) return null
        val acceptT = if (top.isAlpha) thr.acceptLogitAlphaQ10 else thr.acceptLogitQ10
        if (top.maxLg < acceptT) return null
        if (secondLg >= thr.acceptLogitQ10 || (ranked.size > 1 && top.maxLg == secondLg)) return null
        if (secondLg >= thr.conflictLogitQ10 || (thr.minMarginQ10 > 0 && secondLg != Int.MIN_VALUE && top.maxLg.toLong() - secondLg.toLong() < thr.minMarginQ10.toLong())) return null
        return topCode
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
