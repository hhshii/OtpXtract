package dev.otpxtract

// Flat parallel typed arrays for zero-allocation lexicon hits.
internal class HitBuffer(cap: Int = 64) {
    var cat = ByteArray(cap)
    var start = IntArray(cap)
    var end = IntArray(cap)
    var size = 0
    var mask = 0

    fun reset() { size = 0; mask = 0 }
    fun add(catId: Int, s: Int, e: Int) {
        val i = size
        if (i == cat.size) {
            val nc = i shl 1
            cat = cat.copyOf(nc); start = start.copyOf(nc); end = end.copyOf(nc)
        }
        cat[i] = catId.toByte(); start[i] = s; end[i] = e; size = i + 1
    }
}

internal class WebOtpMatch(val code: String, val domain: String, val startCp: Int, val endCp: Int)

internal class Candidate(
    val code: String, val rawCode: String,
    val startCp: Int, val endCp: Int,
    val srcStart: Int, val srcEnd: Int,
    val u16Start: Int, val u16End: Int,
    val isGrouped: Boolean, val isAlphanumeric: Boolean,
    val brandPrefix: String?, val alphaRandomness: Int, val isAlphaNoise: Boolean,
)

private fun isWordChar(cc: Int): Boolean = cc in ModelConstants.CC_ASCII_LETTER..ModelConstants.CC_LETTER_CONT

private fun stepNonAsciiRaw(ac: ACAutomaton, stIn: Int, cp: Int): Int = when {
    cp < 0x800 -> ac.stepRaw(ac.step(stIn, 0xC0 or (cp ushr 6)), 0x80 or (cp and 0x3F))
    cp < 0x10000 -> ac.stepRaw(ac.step(ac.step(stIn, 0xE0 or (cp ushr 12)), 0x80 or ((cp ushr 6) and 0x3F)), 0x80 or (cp and 0x3F))
    else -> ac.stepRaw(ac.step(ac.step(ac.step(stIn, 0xF0 or (cp ushr 18)), 0x80 or ((cp ushr 12) and 0x3F)), 0x80 or ((cp ushr 6) and 0x3F)), 0x80 or (cp and 0x3F))
}

internal fun scanLexicon(
    doc: CanonDoc, automaton: ACAutomaton, out: HitBuffer, startIdx: Int = 0, endIdx: Int = doc.len,
): Int {
    out.reset()
    val n = doc.len; val stop = minOf(endIdx, n)
    if (n == 0 || startIdx >= stop) return 0
    val cps = doc.cps; val classes = doc.classes
    val b2s = automaton.byteToSym; val rowOff = automaton.rowOff; val dfa = automaton.dfa
    val sSym = automaton.singleSym; val sNext = automaton.singleNext; val fail = automaton.fail
    val outStart = automaton.outStart; val outCatMask = automaton.outCatMask
    val outCpLen = automaton.outCpLen; val outFlags = automaton.outFlags

    var state = 0; var hitMask = 0
    for (i in startIdx until stop) {
        val cp = cps[i]
        val raw: Int
        if (cp < 0x80) {
            val sym = b2s[cp]
            if (sym == 0) { state = 0; continue }
            var r = rowOff[state]
            if (r >= 0) {
                raw = dfa[r or sym]
            } else {
                var cur = state
                while (true) {
                    if (sSym[cur] == sym) { raw = sNext[cur]; break }
                    cur = fail[cur]; r = rowOff[cur]
                    if (r >= 0) { raw = dfa[r or sym]; break }
                }
            }
        } else {
            raw = stepNonAsciiRaw(automaton, state, cp)
        }
        state = raw and 0x7FFFFFFF
        if (raw < 0) {
            val os = outStart[state]; val oe = outStart[state + 1]
            val endCp = i + 1
            for (o in os until oe) {
                val startCp = endCp - outCpLen[o]
                if (startCp < startIdx) continue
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
                hitMask = hitMask or mask
                while (mask != 0) {
                    out.add(mask.countTrailingZeroBits(), startCp, endCp)
                    mask = mask and (mask - 1)
                }
            }
        }
    }
    out.mask = hitMask
    return hitMask
}

private fun hasUnitTimeAt(doc: CanonDoc, pos: Int, automaton: ACAutomaton): Boolean {
    val cps = doc.cps; val classes = doc.classes; val n = doc.len; val lim = minOf(n, pos + 20)
    val outStart = automaton.outStart; val outCatMask = automaton.outCatMask
    val outCpLen = automaton.outCpLen; val outFlags = automaton.outFlags
    var state = 0
    for (i in pos until lim) {
        val cp = cps[i]
        state = if (cp < 0x80) automaton.step(state, cp) else (stepNonAsciiRaw(automaton, state, cp) and 0x7FFFFFFF)
        if (state == 0) return false
        val endCp = i + 1; val want = endCp - pos
        for (o in outStart[state] until outStart[state + 1]) {
            if (outCpLen[o] == want && (outCatMask[o] and (1 shl ModelConstants.CAT_UNIT_TIME)) != 0) {
                if ((outFlags[o] and 1) != 0) {
                    if (pos > 0 && (isWordChar(classes[pos - 1]) || (classes[pos] == ModelConstants.CC_DIGIT && classes[pos - 1] == ModelConstants.CC_DIGIT))) continue
                    if (endCp < n && (isWordChar(classes[endCp]) || (classes[endCp - 1] == ModelConstants.CC_DIGIT && classes[endCp] == ModelConstants.CC_DIGIT))) continue
                }
                return true
            }
        }
    }
    return false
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

internal fun scanWebOtp(doc: CanonDoc, candidates: List<Candidate>): List<WebOtpMatch> {
    val cps = doc.cps; val n = doc.len
    val matches = ArrayList<WebOtpMatch>(2)
    for (c in candidates) {
        val start = c.startCp; val end = c.endCp
        if (c.isAlphanumeric || start < 2 || cps[start - 1] != 35 || cps[start - 2] != 32) continue
        val hostEnd = start - 2; var host = hostEnd
        while (host > 0 && isHostChar(cps[host - 1])) host--
        if (host == 0 || cps[host - 1] != 64 || (host > 1 && cps[host - 2] != 10)) continue
        if (!isValidHost(cps, host, hostEnd) || doc.inLink(start, end)) continue
        if (end < n && cps[end] != 10) {
            if (end + 1 >= n || cps[end] != 32 || cps[end + 1] != 64) continue
            var tail = end + 2; while (tail < n && cps[tail] != 10) tail++
            if (!isValidHost(cps, end + 2, tail)) continue
        }
        matches.add(WebOtpMatch(c.code, String(cps, host, hostEnd - host), start, end))
    }
    return matches
}

private fun isDecimalJoiner(cp: Int): Boolean =
    cp == 46 || cp == 44 || cp == 47 || cp == 45 || cp == 0x060C || cp == 0x066B || cp == 0x066C

private val TECH_NOISE_TOKENS = "utf8 utf16 utf32 sha1 sha256 sha512 md5 base64 base32 http2 http3 https2 h264 h265 av1 mp3 mp4 m3u8 ipv4 ipv6 tls12 tls13 es2024 es2025 es2026 ios18 ios19 ios26 ios27 macos15 macos26 win11 4k60 1080p 2160p 720p wifi6 wifi7 oauth2 web3 ec2 s3 k8s gpt4 gpt5".split(' ').toHashSet()
private val ALPHA_PREFIX_DENY = "ord sku inv tkt ref case pkg save vip deal off promo sale spring fall summer winter room gate seat ver ios rtx gtx m4 a18 s26 tx id no num ca mu cz aa dl ba lh af nh sq ua".split(' ').toHashSet()
private val URL_MARKERS = arrayOf("http://", "https://", "www.", "?code=", "&code=", "?otp=", "&otp=", "?pin=", "&pin=")

private fun hasTrailingUnitTime(endCp: Int, doc: CanonDoc, hits: HitBuffer?, automaton: ACAutomaton?): Boolean {
    val cps = doc.cps; val n = doc.len
    if (endCp >= n || cps[endCp] != 32) return false
    var p = endCp + 1; var dCnt = 0
    while (p < n && dCnt < 4 && doc.classes[p] == ModelConstants.CC_DIGIT) { dCnt++; p++ }
    if (dCnt !in 1..3) return false
    while (p < n && cps[p] == 32) p++
    if (hits != null) {
        if ((hits.mask and (1 shl ModelConstants.CAT_UNIT_TIME)) == 0) return false
        val hc = hits.cat; val hs = hits.start
        for (k in 0 until hits.size) if (hc[k].toInt() == ModelConstants.CAT_UNIT_TIME && hs[k] == p) return true
        return false
    }
    return automaton != null && hasUnitTimeAt(doc, p, automaton)
}

private fun checkBrandPrefix(startCp: Int, doc: CanonDoc): String? {
    val cps = doc.cps; val classes = doc.classes
    if (startCp < 2 || cps[startCp - 1] != 45 || classes[startCp - 2] != ModelConstants.CC_ASCII_LETTER) return null
    val c1 = cps[startCp - 2]
    if (startCp >= 3 && classes[startCp - 3] == ModelConstants.CC_ASCII_LETTER) {
        val ps = startCp - 3
        if (ps == 0 || (!isWordChar(classes[ps - 1]) && classes[ps - 1] != ModelConstants.CC_DIGIT)) {
            when ((cps[ps] shl 8) or c1) {
                (102 shl 8) or 98 -> return "Facebook"
                (105 shl 8) or 103 -> return "Instagram"
                (119 shl 8) or 97 -> return "WhatsApp"
                (116 shl 8) or 119 -> return "X"
            }
        }
    }
    val ps = startCp - 2
    if (c1 == 103 && (ps == 0 || (!isWordChar(classes[ps - 1]) && classes[ps - 1] != ModelConstants.CC_DIGIT))) return "Google"
    return null
}

internal fun isInUrlOrEmailOrMustache(startCp: Int, endCp: Int, doc: CanonDoc): Boolean {
    val cps = doc.cps; val n = doc.len
    if (startCp >= 2) {
        var p = startCp - 1; val lim = maxOf(0, startCp - 24)
        while (p > lim && cps[p] != 32 && cps[p] != 10 && cps[p] != 125) {
            if (p > 0 && cps[p] == 123 && cps[p - 1] == 123) return true
            p--
        }
    }
    if ((startCp > 0 && cps[startCp - 1] == 64) || (endCp < n && cps[endCp] == 64)) return true
    var p = startCp; val minP = maxOf(0, startCp - 80)
    while (p > minP) {
        val b = cps[p - 1]
        if (b == 32 || b == 10 || b == 60 || b == 62 || b == 40 || b == 41 || b == 91 || b == 93 || b == 34 || b == 39) break
        p--
    }
    if (p < startCp) {
        val len = startCp - p
        if (len >= 2) {
            var hasDot = false; var lastAscii = 0; val buf = CharArray(len); var cnt = 0
            for (k in p until startCp) {
                val c = cps[k]
                if (c < 128) { if (c == 46) hasDot = true; lastAscii = c; buf[cnt++] = c.toChar() }
            }
            if (hasDot && lastAscii == 47) return true
            if (cnt >= 4) {
                for (m in URL_MARKERS) {
                    val ml = m.length
                    if (cnt >= ml) {
                        val f = m[0]; val lim = cnt - ml
                        for (i in 0..lim) if (buf[i] == f) {
                            var j = 1; while (j < ml && buf[i + j] == m[j]) j++
                            if (j == ml) return true
                        }
                    }
                }
            }
        }
    }
    return false
}

private fun scoreAlphanumericShape(doc: CanonDoc, startCp: Int, endCp: Int, compactLower: String): Int {
    val cps = doc.cps
    if ((startCp > 0 && cps[startCp - 1] == 35) || isInUrlOrEmailOrMustache(startCp, endCp, doc) || compactLower in TECH_NOISE_TOKENS) return -1
    var nDigits = 0; var nLetters = 0; var transitions = 0; var prevIsD = -1; var firstDigitIdx = -1; var lastLetterIdx = -1
    var hasUpper = false; var hasLower = false
    for (k in startCp until endCp) {
        val c = cps[k]; if (c == 45) continue
        val isD = if (c in 48..57) 1 else 0
        if (isD == 1) { nDigits++; if (firstDigitIdx < 0) firstDigitIdx = nDigits + nLetters - 1 }
        else {
            nLetters++; lastLetterIdx = nDigits + nLetters - 1
            if ((doc.digitScripts[k] and 0x80) != 0) hasUpper = true else hasLower = true
        }
        if (prevIsD >= 0 && prevIsD != isD) transitions++
        prevIsD = isD
    }
    if (nDigits == 0 || nLetters == 0) return -1
    if (transitions == 1 && lastLetterIdx < firstDigitIdx) {
        val prefix = compactLower.substring(0, firstDigitIdx)
        if (prefix in ALPHA_PREFIX_DENY || (prefix == "v" && !hasUpper)) return -1
        if (prefix.length <= 2 && nDigits >= 3) return -41
        if (prefix.length >= 3) return -31
    }
    if (!hasUpper && transitions <= 1) return -21
    if (!hasUpper && transitions < 3) return -51
    var score = 80 + minOf(transitions, 5) * 28
    if (hasUpper && !hasLower) score += 35 else if (hasUpper && hasLower) score += 10
    if (nDigits in 2 until compactLower.length) score += 20
    return minOf(255, score)
}

private fun sameSizeGroup(classes: IntArray, scripts: IntArray, n: Int, start: Int, len: Int, script0: Int): Boolean {
    val end = start + len
    if (end > n) return false
    for (k in start until end) if (scripts[k] != script0) return false
    return end == n || (classes[end] != ModelConstants.CC_DIGIT && classes[end] != ModelConstants.CC_ASCII_LETTER)
}

private fun tryAlphanum(doc: CanonDoc, i: Int, needRaw: Boolean, out: ArrayList<Candidate>): Int {
    val cps = doc.cps; val classes = doc.classes; val scripts = doc.digitScripts; val n = doc.len
    if (i > 0) {
        val pcc = classes[i - 1]; val prev = cps[i - 1]
        if (isWordChar(pcc) || pcc == ModelConstants.CC_DIGIT || prev == 45 || prev == 95 || prev == 43 || prev == 47) return i + 1
    }
    var p = i
    while (p < n && (classes[p] == ModelConstants.CC_ASCII_LETTER || (classes[p] == ModelConstants.CC_DIGIT && scripts[p] == 1))) p++
    val seg1Len = p - i; var candEnd = p; var isGrouped = false
    if ((seg1Len == 3 || seg1Len == 4) && p + 1 < n && cps[p] == 45) {
        var q = p + 1
        while (q < n && (classes[q] == ModelConstants.CC_ASCII_LETTER || (classes[q] == ModelConstants.CC_DIGIT && scripts[q] == 1))) q++
        if ((q - (p + 1) == 3 || q - (p + 1) == 4) && !(q < n && cps[q] == 45)) { candEnd = q; isGrouped = true }
    }
    var rightOk = true
    if (candEnd < n) {
        val ncc = classes[candEnd]; val nc = cps[candEnd]
        if (isWordChar(ncc) || ncc == ModelConstants.CC_DIGIT || nc == 95 || nc == 43 || nc == 47) rightOk = false
        else if (candEnd + 1 < n && nc == 45 && (classes[candEnd + 1] == ModelConstants.CC_ASCII_LETTER || classes[candEnd + 1] == ModelConstants.CC_DIGIT)) rightOk = false
    }
    val pureLen = candEnd - i - (if (isGrouped) 1 else 0)
    if (rightOk && pureLen in 5..8) {
        val low = CharArray(pureLen); val up = CharArray(pureLen); var cnt = 0; var hasL = false; var hasD = false
        for (k in i until candEnd) {
            val c = cps[k]; if (c == 45) continue
            if (c in 97..122) { hasL = true; low[cnt] = c.toChar(); up[cnt++] = (c - 32).toChar() }
            else if (c in 48..57) { hasD = true; low[cnt] = c.toChar(); up[cnt++] = c.toChar() }
        }
        if (hasL && hasD) {
            val sc = scoreAlphanumericShape(doc, i, candEnd, String(low, 0, cnt))
            val isNoise = sc < 0
            val u16s = if (needRaw) doc.u16Start[i] else 0; val u16e = if (needRaw) doc.utf16End(candEnd) else 0
            out.add(Candidate(
                String(up, 0, cnt), if (needRaw) doc.sourceText.substring(u16s, u16e) else "",
                i, candEnd, if (needRaw) doc.srcStart[i] else 0, if (needRaw) doc.sourceEnd(candEnd) else 0, u16s, u16e,
                isGrouped, true, null, if (isNoise) 0 else sc, isNoise,
            ))
            return candEnd
        }
    }
    return maxOf(i + 1, candEnd)
}

internal fun scanCandidates(
    doc: CanonDoc, lexHits: HitBuffer?, allowAlphanumeric: Boolean, limit: Int,
    automaton: ACAutomaton? = null, needRaw: Boolean = true,
): List<Candidate> {
    val cps = doc.cps; val classes = doc.classes; val scripts = doc.digitScripts; val n = doc.len
    if (n == 0) return emptyList()
    val candidates = ArrayList<Candidate>(4)
    var pos = 0
    while (pos < n && candidates.size <= limit) {
        var d = pos
        while (d < n && classes[d] != ModelConstants.CC_DIGIT) d++
        if (d == n) break

        if (allowAlphanumeric && scripts[d] == 1) {
            var segStart = d
            while (segStart > pos && classes[segStart - 1] == ModelConstants.CC_ASCII_LETTER) segStart--
            var alphaStart = segStart
            if (segStart >= 4 && cps[segStart - 1] == 45) {
                var p = segStart - 1
                while (p > pos && (classes[p - 1] == ModelConstants.CC_ASCII_LETTER || (classes[p - 1] == ModelConstants.CC_DIGIT && scripts[p - 1] == 1))) p--
                if ((segStart - 1) - p == 3 || (segStart - 1) - p == 4) alphaStart = p
            }
            if (alphaStart < d) {
                val prevSz = candidates.size
                val nxt = tryAlphanum(doc, alphaStart, needRaw, candidates)
                if (candidates.size > prevSz) { pos = nxt; continue }
                if (segStart < d) {
                    var endRun = d + 1
                    while (endRun < n && (classes[endRun] == ModelConstants.CC_ASCII_LETTER || (classes[endRun] == ModelConstants.CC_DIGIT && scripts[endRun] == 1))) endRun++
                    pos = maxOf(nxt, endRun); continue
                }
            }
        }

        val brandPrefix = checkBrandPrefix(d, doc)
        var leftBad = false
        if (d > 0) {
            val pcc = classes[d - 1]
            if (pcc == ModelConstants.CC_DIGIT || pcc == ModelConstants.CC_ASCII_LETTER || pcc == ModelConstants.CC_LETTER_CONT) leftBad = true
            else if (brandPrefix == null && d >= 2 && classes[d - 2] == ModelConstants.CC_DIGIT && (isDecimalJoiner(cps[d - 1]) || cps[d - 1] == 32)) leftBad = true
        }
        if (leftBad) {
            var p = d
            while (p < n && (classes[p] == ModelConstants.CC_DIGIT || classes[p] == ModelConstants.CC_ASCII_LETTER)) p++
            pos = p; continue
        }

        val script0 = scripts[d]; var r1End = d; var mixed = false
        while (r1End < n && classes[r1End] == ModelConstants.CC_DIGIT) { if (scripts[r1End] != script0) mixed = true; r1End++ }
        val r1Len = r1End - d
        if (mixed) { pos = r1End; continue }

        var suffix = r1End
        if ((r1Len == 3 || r1Len == 4) && suffix < n && cps[suffix] == 45) {
            suffix++; while (suffix < n && suffix < r1End + 4 && classes[suffix] == ModelConstants.CC_DIGIT) suffix++
        }
        if (suffix < n && classes[suffix] == ModelConstants.CC_ASCII_LETTER) {
            if (allowAlphanumeric && script0 == 1) { pos = tryAlphanum(doc, d, needRaw, candidates) }
            else { while (r1End < n && (classes[r1End] == ModelConstants.CC_DIGIT || classes[r1End] == ModelConstants.CC_ASCII_LETTER)) r1End++; pos = r1End }
            continue
        }

        var candEnd = if (r1Len in 4..8) r1End else -1
        if ((r1Len == 3 || r1Len == 4) && r1End < n && (cps[r1End] == 32 || cps[r1End] == 45)) {
            if (sameSizeGroup(classes, scripts, n, r1End + 1, r1Len, script0)) candEnd = r1End + 1 + r1Len
        } else if (r1Len == 1 || r1Len == 2) {
            val minGroups = if (r1Len == 1) 4 else 3
            var p = r1End; var groups = 1
            while (groups < 8 / r1Len && p < n && cps[p] == 32 && sameSizeGroup(classes, scripts, n, p + 1, r1Len, script0)) {
                if (groups >= minGroups && hasTrailingUnitTime(p, doc, lexHits, automaton)) break
                p += 1 + r1Len; groups++
            }
            if (groups >= minGroups) candEnd = p
        }

        if (candEnd > d) {
            var rightBad = false
            if (candEnd < n) {
                val ncc = classes[candEnd]
                if (ncc == ModelConstants.CC_DIGIT || ncc == ModelConstants.CC_ASCII_LETTER || ncc == ModelConstants.CC_LETTER_CONT) rightBad = true
                else if (candEnd + 1 < n && isDecimalJoiner(cps[candEnd]) && classes[candEnd + 1] == ModelConstants.CC_DIGIT) rightBad = true
                else if (candEnd + 1 < n && cps[candEnd] == 32 && classes[candEnd + 1] == ModelConstants.CC_DIGIT && !hasTrailingUnitTime(candEnd, doc, lexHits, automaton)) rightBad = true
            }
            if (!rightBad) {
                val dig = CharArray(8); var kLen = 0
                for (k in d until candEnd) if (classes[k] == ModelConstants.CC_DIGIT) dig[kLen++] = cps[k].toChar()
                val u16s = if (needRaw) doc.u16Start[d] else 0; val u16e = if (needRaw) doc.utf16End(candEnd) else 0
                candidates.add(Candidate(
                    String(dig, 0, kLen), if (needRaw) doc.sourceText.substring(u16s, u16e) else "",
                    d, candEnd, if (needRaw) doc.srcStart[d] else 0, if (needRaw) doc.sourceEnd(candEnd) else 0, u16s, u16e,
                    candEnd > r1End, false, brandPrefix, 0, false,
                ))
                pos = candEnd; continue
            }
        }
        pos = maxOf(d + 1, r1End)
    }
    return candidates
}
