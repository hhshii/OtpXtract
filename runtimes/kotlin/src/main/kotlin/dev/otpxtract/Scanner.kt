package dev.otpxtract

internal data class LexiconHit(val catId: Int, val startCp: Int, val endCp: Int)
internal data class WebOtpMatch(val code: String, val domain: String, val startCp: Int, val endCp: Int)
internal data class Candidate(
    val code: String,
    val rawCode: String,
    val startCp: Int,
    val endCp: Int,
    val srcStart: Int,
    val srcEnd: Int,
    val u16Start: Int,
    val u16End: Int,
    val isGrouped: Boolean,
    val isAlphanumeric: Boolean,
    val brandPrefix: String?,
    val alphaRandomness: Int,
    val isAlphaNoise: Boolean,
)

private fun isWordChar(cc: Int): Boolean =
    cc == ModelConstants.CC_ASCII_LETTER || cc == ModelConstants.CC_OTHER_LETTER || cc == ModelConstants.CC_LETTER_CONT

internal fun scanLexicon(doc: CanonDoc, automaton: ACAutomaton): List<LexiconHit> {
    val cps = doc.cps; val classes = doc.classes; val n = cps.size
    if (n == 0) return emptyList()
    val hits = ArrayList<LexiconHit>(32)
    val outStart = automaton.outStart; val outCatMask = automaton.outCatMask
    val outCpLen = automaton.outCpLen; val outFlags = automaton.outFlags

    var state = 0
    for (i in 0 until n) {
        val cp = cps[i]
        state = when {
            cp < 0x80 -> automaton.step(state, cp)
            cp < 0x800 -> {
                var s = automaton.step(state, 0xC0 or (cp ushr 6))
                automaton.step(s, 0x80 or (cp and 0x3F))
            }
            cp < 0x10000 -> {
                var s = automaton.step(state, 0xE0 or (cp ushr 12))
                s = automaton.step(s, 0x80 or ((cp ushr 6) and 0x3F))
                automaton.step(s, 0x80 or (cp and 0x3F))
            }
            else -> {
                var s = automaton.step(state, 0xF0 or (cp ushr 18))
                s = automaton.step(s, 0x80 or ((cp ushr 12) and 0x3F))
                s = automaton.step(s, 0x80 or ((cp ushr 6) and 0x3F))
                automaton.step(s, 0x80 or (cp and 0x3F))
            }
        }
        val os = outStart[state]; val oe = outStart[state + 1]
        if (os < oe) {
            val endCp = i + 1
            for (o in os until oe) {
                val startCp = endCp - outCpLen[o]
                if (startCp < 0) continue
                if ((outFlags[o] and 1) != 0) {
                    if (startCp > 0) {
                        val pcc = classes[startCp - 1]
                        if (isWordChar(pcc) || (classes[startCp] == ModelConstants.CC_DIGIT && pcc == ModelConstants.CC_DIGIT)) continue
                    }
                    if (endCp < n) {
                        val ncc = classes[endCp]
                        if (isWordChar(ncc) || (classes[endCp - 1] == ModelConstants.CC_DIGIT && ncc == ModelConstants.CC_DIGIT)) continue
                    }
                }
                var mask = outCatMask[o]
                var catId = 0
                while (mask != 0) {
                    if ((mask and 1) != 0) hits.add(LexiconHit(catId, startCp, endCp))
                    mask = mask ushr 1
                    catId++
                }
            }
        }
    }
    return hits
}

private fun isHostChar(cp: Int): Boolean = (cp in 97..122) || (cp in 48..57) || cp == 45 || cp == 46

private fun isValidHost(cps: IntArray, s: Int, e: Int): Boolean {
    if (e - s < 3) return false
    var hasDot = false; var labelLen = 0
    for (k in s until e) {
        val c = cps[k]
        when {
            c == 46 -> { if (labelLen == 0 || cps[k - 1] == 45) return false; hasDot = true; labelLen = 0 }
            (c in 97..122) || (c in 48..57) -> labelLen++
            c == 45 -> { if (labelLen == 0) return false; labelLen++ }
            else -> return false
        }
    }
    return hasDot && labelLen >= 2 && cps[e - 1] != 45
}

internal fun scanWebOtp(doc: CanonDoc): List<WebOtpMatch> {
    val cps = doc.cps; val n = cps.size
    val matches = ArrayList<WebOtpMatch>()
    var pos = 0
    while (pos < n) {
        var lineEnd = pos
        while (lineEnd < n && cps[lineEnd] != 0x0A) lineEnd++
        if (pos < lineEnd && cps[pos] == 64) {
            val dStart = pos + 1
            var dEnd = dStart
            while (dEnd < lineEnd && isHostChar(cps[dEnd])) dEnd++
            if (isValidHost(cps, dStart, dEnd) && dEnd < lineEnd && cps[dEnd] == 32) {
                var q = dEnd
                while (q < lineEnd && cps[q] == 32) q++
                if (q < lineEnd && cps[q] == 35) {
                    val cStart = q + 1
                    var cEnd = cStart
                    val digits = StringBuilder()
                    while (cEnd < lineEnd && ((cps[cEnd] in 48..57) || cps[cEnd] == 32 || cps[cEnd] == 45)) {
                        if (cps[cEnd] == 32 || cps[cEnd] == 45) {
                            if (cEnd + 1 < lineEnd && cps[cEnd + 1] in 48..57) { cEnd++; continue }
                            break
                        }
                        digits.append(cps[cEnd].toChar())
                        cEnd++
                    }
                    var r = cEnd
                    while (r < lineEnd && cps[r] == 32) r++
                    var okTail = r == lineEnd
                    if (!okTail && cps[r] == 64) {
                        r++
                        while (r < lineEnd && isHostChar(cps[r])) r++
                        while (r < lineEnd && cps[r] == 32) r++
                        okTail = r == lineEnd
                    }
                    if (okTail && digits.length in 4..8) {
                        val dom = StringBuilder(dEnd - dStart)
                        for (k in dStart until dEnd) dom.append(cps[k].toChar())
                        matches.add(WebOtpMatch(digits.toString(), dom.toString(), cStart, cEnd))
                    }
                }
            }
        }
        pos = lineEnd + 1
    }
    return matches
}

private fun isDecimalJoiner(cp: Int): Boolean =
    cp == 46 || cp == 44 || cp == 0x060C || cp == 0x066B || cp == 0x066C || cp == 47 || cp == 45

private val BRAND_PREFIX_MAP = mapOf("g" to "Google", "fb" to "Facebook", "ig" to "Instagram", "wa" to "WhatsApp", "tw" to "X")
private val TECH_NOISE_TOKENS = setOf(
    "utf8", "utf16", "utf32", "sha1", "sha256", "sha512", "md5", "base64", "base32",
    "http2", "http3", "https2", "h264", "h265", "av1", "mp3", "mp4", "m3u8", "ipv4", "ipv6",
    "tls12", "tls13", "es2024", "es2025", "es2026", "ios18", "ios19", "ios26", "ios27",
    "macos15", "macos26", "win11", "4k60", "1080p", "2160p", "720p", "wifi6", "wifi7",
    "oauth2", "web3", "ec2", "s3", "k8s", "gpt4", "gpt5",
)
private val ALPHA_PREFIX_DENY = setOf(
    "ord", "sku", "inv", "tkt", "ref", "case", "pkg", "save", "vip", "deal", "off",
    "promo", "sale", "spring", "fall", "summer", "winter", "room", "gate", "seat",
    "ver", "ios", "rtx", "gtx", "m4", "a18", "s26", "tx", "id", "no", "num",
    "ca", "mu", "cz", "aa", "dl", "ba", "lh", "af", "nh", "sq", "ua",
)

private fun hasTrailingUnitTime(endCp: Int, doc: CanonDoc, unitStarts: Set<Int>): Boolean {
    val cps = doc.cps; val n = cps.size
    if (endCp >= n || cps[endCp] != 32) return false
    var p = endCp + 1; var dCnt = 0
    while (p < n && doc.classes[p] == ModelConstants.CC_DIGIT) { dCnt++; p++ }
    if (dCnt !in 1..3) return false
    while (p < n && cps[p] == 32) p++
    return p in unitStarts
}

private fun checkBrandPrefix(startCp: Int, doc: CanonDoc): String? {
    val cps = doc.cps; val classes = doc.classes
    if (startCp < 2 || cps[startCp - 1] != 45) return null
    for (plen in intArrayOf(2, 1)) {
        val ps = startCp - 1 - plen
        if (ps < 0) continue
        if (ps > 0 && (isWordChar(classes[ps - 1]) || classes[ps - 1] == ModelConstants.CC_DIGIT)) continue
        var ok = true
        val sb = StringBuilder(plen)
        for (k in ps until startCp - 1) {
            if (classes[k] != ModelConstants.CC_ASCII_LETTER) { ok = false; break }
            sb.append(cps[k].toChar())
        }
        if (ok) {
            val brand = BRAND_PREFIX_MAP[sb.toString()]
            if (brand != null) return brand
        }
    }
    return null
}

internal fun isInUrlOrEmailOrMustache(startCp: Int, endCp: Int, doc: CanonDoc): Boolean {
    val cps = doc.cps; val n = cps.size
    if (startCp >= 2) {
        var p = startCp - 1; val lim = maxOf(0, startCp - 24)
        while (p > lim && cps[p] != 32 && cps[p] != 0x0A && cps[p] != 125) {
            if (p > 0 && cps[p] == 123 && cps[p - 1] == 123) return true
            p--
        }
    }
    if (startCp > 0 && cps[startCp - 1] == 64) return true
    if (endCp < n && cps[endCp] == 64) return true
    var p = startCp; val minP = maxOf(0, startCp - 80)
    while (p > minP) {
        val b = cps[p - 1]
        if (b == 32 || b == 0x0A || b == 60 || b == 62 || b == 40 || b == 41 || b == 91 || b == 93 || b == 34 || b == 39) break
        p--
    }
    if (p < startCp) {
        val sb = StringBuilder()
        for (k in p until startCp) if (cps[k] < 128) sb.append(cps[k].toChar())
        val tok = sb.toString()
        if ("http://" in tok || "https://" in tok || "www." in tok ||
            "?code=" in tok || "&code=" in tok || "?otp=" in tok ||
            "&otp=" in tok || "?pin=" in tok || "&pin=" in tok) return true
        if ('.' in tok && tok.endsWith("/")) return true
    }
    return false
}

private fun scoreAlphanumericShape(doc: CanonDoc, startCp: Int, endCp: Int, compactLower: String): Pair<Int, Boolean> {
    val cps = doc.cps
    if (startCp > 0 && cps[startCp - 1] == 35) return 0 to true
    if (isInUrlOrEmailOrMustache(startCp, endCp, doc)) return 0 to true
    if (compactLower in TECH_NOISE_TOKENS) return 0 to true

    val n = compactLower.length
    var nDigits = 0; var nLetters = 0; var transitions = 0
    var prevIsD = -1; var firstDigitIdx = -1; var lastLetterIdx = -1
    var hasUpper = false; var hasLower = false

    for (k in startCp until endCp) {
        val c = cps[k]
        if (c == 45) continue
        val isD = if (c in 48..57) 1 else 0
        if (isD == 1) {
            nDigits++
            if (firstDigitIdx < 0) firstDigitIdx = nDigits + nLetters - 1
        } else {
            nLetters++
            lastLetterIdx = nDigits + nLetters - 1
            if (doc.rawUpper[k]) hasUpper = true else hasLower = true
        }
        if (prevIsD >= 0 && prevIsD != isD) transitions++
        prevIsD = isD
    }
    if (nDigits == 0 || nLetters == 0) return 0 to true
    if (transitions == 1 && lastLetterIdx < firstDigitIdx) {
        val prefix = compactLower.substring(0, firstDigitIdx)
        if (prefix in ALPHA_PREFIX_DENY) return 0 to true
        if (prefix == "v" && !hasUpper) return 0 to true
        if (prefix.length <= 2 && nDigits >= 3) return 40 to true
        if (prefix.length >= 3) return 30 to true
    }
    if (!hasUpper && transitions <= 1) return 20 to true
    if (!hasUpper && transitions < 3) return 50 to true
    var score = 80 + minOf(transitions, 5) * 28
    if (hasUpper && !hasLower) score += 35 else if (hasUpper && hasLower) score += 10
    if (nDigits in 2 until n) score += 20
    return minOf(255, score) to false
}

internal fun scanCandidates(doc: CanonDoc, lexHits: List<LexiconHit>, allowAlphanumeric: Boolean = true): List<Candidate> {
    val cps = doc.cps; val classes = doc.classes; val scripts = doc.digitScripts; val n = cps.size
    if (n == 0) return emptyList()
    val unitStarts = HashSet<Int>()
    for (h in lexHits) if (h.catId == ModelConstants.CAT_UNIT_TIME) unitStarts.add(h.startCp)

    val candidates = ArrayList<Candidate>()
    var claimedUntil = 0
    var i = 0
    while (i < n) {
        if (i < claimedUntil) { i++; continue }
        val cc = classes[i]

        if (cc == ModelConstants.CC_DIGIT) {
            val brandPrefix = checkBrandPrefix(i, doc)
            var leftBad = false
            if (i > 0) {
                val pcc = classes[i - 1]
                if (pcc == ModelConstants.CC_DIGIT || pcc == ModelConstants.CC_ASCII_LETTER || pcc == ModelConstants.CC_LETTER_CONT) leftBad = true
                else if (brandPrefix == null && i >= 2 && classes[i - 2] == ModelConstants.CC_DIGIT && (isDecimalJoiner(cps[i - 1]) || cps[i - 1] == 32)) leftBad = true
            }
            if (leftBad) {
                while (i < n && (classes[i] == ModelConstants.CC_DIGIT || classes[i] == ModelConstants.CC_ASCII_LETTER)) i++
                continue
            }
            val script0 = scripts[i]
            var r1End = i; var mixedScript = false
            while (r1End < n && classes[r1End] == ModelConstants.CC_DIGIT) {
                if (scripts[r1End] != script0) mixedScript = true
                r1End++
            }
            val r1Len = r1End - i
            if (mixedScript) { i = r1End; continue }

            if (r1End < n && classes[r1End] == ModelConstants.CC_ASCII_LETTER) {
                if (!(allowAlphanumeric && script0 == 1)) {
                    while (r1End < n && (classes[r1End] == ModelConstants.CC_DIGIT || classes[r1End] == ModelConstants.CC_ASCII_LETTER)) r1End++
                    i = r1End; continue
                }
            } else {
                fun digitRunLen(pos: Int): Int {
                    var p = pos
                    while (p < n && classes[p] == ModelConstants.CC_DIGIT && scripts[p] == script0) p++
                    if (p < n && (classes[p] == ModelConstants.CC_DIGIT || classes[p] == ModelConstants.CC_ASCII_LETTER)) return -1
                    return p - pos
                }

                var candEnd = -1; var isGrouped = false
                if (r1Len == 4 && r1End + 1 < n && (cps[r1End] == 32 || cps[r1End] == 45)) {
                    val sep = cps[r1End]
                    if (digitRunLen(r1End + 1) == 4) {
                        val e2 = r1End + 5
                        if (!(e2 + 1 < n && cps[e2] == sep && classes[e2 + 1] == ModelConstants.CC_DIGIT)) { candEnd = e2; isGrouped = true }
                    }
                }
                if (candEnd < 0 && r1Len == 3 && r1End + 1 < n && (cps[r1End] == 32 || cps[r1End] == 45)) {
                    val sep = cps[r1End]
                    if (digitRunLen(r1End + 1) == 3) {
                        val e2 = r1End + 4
                        if (!(e2 + 1 < n && cps[e2] == sep && classes[e2 + 1] == ModelConstants.CC_DIGIT)) { candEnd = e2; isGrouped = true }
                    }
                }
                if (candEnd < 0 && r1Len == 2 && r1End + 1 < n && cps[r1End] == 32) {
                    var p = r1End; var groups = 1
                    while (groups < 4 && p + 1 < n && cps[p] == 32) {
                        if (digitRunLen(p + 1) == 2) { p += 3; groups++ } else break
                    }
                    if (groups == 3 || groups == 4) { candEnd = p; isGrouped = true }
                }
                if (candEnd < 0 && r1Len == 1 && r1End + 1 < n && cps[r1End] == 32) {
                    var p = r1End; var groups = 1
                    while (groups < 8 && p + 1 < n && cps[p] == 32) {
                        if (digitRunLen(p + 1) == 1) { p += 2; groups++ } else break
                    }
                    if (groups in 4..8) { candEnd = p; isGrouped = true }
                }
                if (candEnd < 0 && r1Len in 4..8) { candEnd = r1End; isGrouped = false }

                if (candEnd > i) {
                    var rightBad = false
                    if (candEnd < n) {
                        val ncc = classes[candEnd]
                        if (ncc == ModelConstants.CC_DIGIT || ncc == ModelConstants.CC_ASCII_LETTER || ncc == ModelConstants.CC_LETTER_CONT) rightBad = true
                        else if (candEnd + 1 < n && isDecimalJoiner(cps[candEnd]) && classes[candEnd + 1] == ModelConstants.CC_DIGIT) rightBad = true
                        else if (candEnd + 1 < n && cps[candEnd] == 32 && classes[candEnd + 1] == ModelConstants.CC_DIGIT) {
                            if (!hasTrailingUnitTime(candEnd, doc, unitStarts)) rightBad = true
                        }
                    }
                    if (!rightBad) {
                        val sb = StringBuilder()
                        for (k in i until candEnd) if (classes[k] == ModelConstants.CC_DIGIT) sb.append(cps[k].toChar())
                        val u16s = doc.u16Start[i]; val u16e = doc.u16End[candEnd - 1]
                        candidates.add(Candidate(
                            sb.toString(), doc.sourceText.substring(u16s, u16e),
                            i, candEnd, doc.srcStart[i], doc.srcEnd[candEnd - 1], u16s, u16e,
                            isGrouped, false, brandPrefix, 0, false,
                        ))
                        claimedUntil = candEnd; i = candEnd; continue
                    }
                }
                i = maxOf(i + 1, r1End); continue
            }
        }

        if (allowAlphanumeric && (cc == ModelConstants.CC_ASCII_LETTER || (cc == ModelConstants.CC_DIGIT && scripts[i] == 1))) {
            if (i > 0) {
                val pcc = classes[i - 1]
                if (pcc == ModelConstants.CC_ASCII_LETTER || pcc == ModelConstants.CC_OTHER_LETTER || pcc == ModelConstants.CC_DIGIT || pcc == ModelConstants.CC_LETTER_CONT) {
                    i++; continue
                }
                val prev = cps[i - 1]
                if (prev == 45 || prev == 95 || prev == 43 || prev == 47) { i++; continue }
            }
            var p = i
            while (p < n && (classes[p] == ModelConstants.CC_ASCII_LETTER || (classes[p] == ModelConstants.CC_DIGIT && scripts[p] == 1))) p++
            val seg1Len = p - i
            var candEnd = p; var isGrouped = false
            if ((seg1Len == 3 || seg1Len == 4) && p + 1 < n && cps[p] == 45) {
                var q = p + 1
                while (q < n && (classes[q] == ModelConstants.CC_ASCII_LETTER || (classes[q] == ModelConstants.CC_DIGIT && scripts[q] == 1))) q++
                val seg2Len = q - (p + 1)
                if ((seg2Len == 3 || seg2Len == 4) && !(q < n && cps[q] == 45)) { candEnd = q; isGrouped = true }
            }
            var rightOk = true
            if (candEnd < n) {
                val ncc = classes[candEnd]; val nc = cps[candEnd]
                if (ncc == ModelConstants.CC_ASCII_LETTER || ncc == ModelConstants.CC_OTHER_LETTER || ncc == ModelConstants.CC_DIGIT || ncc == ModelConstants.CC_LETTER_CONT || nc == 95 || nc == 43 || nc == 47) {
                    rightOk = false
                } else if (candEnd + 1 < n && nc == 45 && (classes[candEnd + 1] == ModelConstants.CC_ASCII_LETTER || classes[candEnd + 1] == ModelConstants.CC_DIGIT)) {
                    rightOk = false
                }
            }
            if (rightOk) {
                val lowSb = StringBuilder(); val upSb = StringBuilder()
                var hasL = false; var hasD = false
                for (k in i until candEnd) {
                    val c = cps[k]
                    if (c == 45) continue
                    if (c in 97..122) { hasL = true; lowSb.append(c.toChar()); upSb.append((c - 32).toChar()) }
                    else if (c in 48..57) { hasD = true; lowSb.append(c.toChar()); upSb.append(c.toChar()) }
                }
                if (lowSb.length in 5..8 && hasL && hasD) {
                    val (randScore, isNoise) = scoreAlphanumericShape(doc, i, candEnd, lowSb.toString())
                    val u16s = doc.u16Start[i]; val u16e = doc.u16End[candEnd - 1]
                    candidates.add(Candidate(
                        upSb.toString(), doc.sourceText.substring(u16s, u16e),
                        i, candEnd, doc.srcStart[i], doc.srcEnd[candEnd - 1], u16s, u16e,
                        isGrouped, true, null, if (isNoise) 0 else randScore, isNoise,
                    ))
                    claimedUntil = candEnd; i = candEnd; continue
                }
            }
            i = maxOf(i + 1, candEnd); continue
        }

        i++
    }
    return candidates
}
