package dev.otpxtract

private val BRACKET_PAIRS = arrayOf("【" to "】", "〖" to "〗", "[" to "]", "『" to "』", "「" to "」", "〈" to "〉", "《" to "》", "［" to "］")
private val END_BRACKET_PAIRS = arrayOf("【" to "】", "［" to "］", "〖" to "〗", "[" to "]", "『" to "』", "「" to "」")
private const val END_BRACKET_TRIM = " \t\r\n\u00A0\u3000。.!！?？"
private const val TRIM_L = " \t:：-—·•.,;\"'()[]【】「」『』<>"
private const val TRIM_R = " \t:：-—·•.,;\"'()[]【】「」『』<>的の의"
private const val LEFT_SEPS = "\n。，,、:：;；（(【[】]）)"

private val CARRIER_NOISE = ("web발신|국외발신|국제발신|광고|성인|sms|notice|alert|info|notification|reminder|warning|" +
    "通知|提醒|系统通知|系統通知|短信|簡訊|公告|安全提醒|温馨提示|溫馨提示|安全验证|安全驗證|登录保护|登入保護|" +
    "个人信息保护|身份验证|身份驗證|身份认证|身份認證|境外短信|国际短信|國際簡訊|海外短信|广告|廣告|sms alert|" +
    "security alert|otp|code|verification|verification code|验证码|驗證碼|认证码|認證碼|校验码|校驗碼").split('|').toHashSet()

private val PROVIDER_STOP_WORDS = ("your|the|this|that|a|an|my|our|new|one|account|login|log-in|sign-in|signin|" +
    "verification|verify|security|confirmation|confirm|authentication|auth|access|one-time|onetime|temporary|temp|" +
    "single-use|2fa|mfa|sms|text|message|email|phone|mobile|device|app|service|code|passcode|password|otp|pin|token|" +
    "id|api|use|enter|type|input|is|are|was|for|from|with|to|in|on|at|of|est|votre|le|la|un|une|pour|de|ist|ihr|" +
    "dein|der|die|das|fur|von|lautet|es|tu|su|el|para|del|e|seu|do|da|o|il|tuo|suo|di|per|ваш|твои|твой|код|для|" +
    "от|twoj|twój|uw|je|anda|kode|please|here|never|not|share|valid|expires|sent|requested|following|don't|dont|" +
    "vas|váš|din|ditt|dit|jouw|ihre|sizin|vérification|verificacion|请勿向任何人透露|请勿向任何人透露您|向任何人透露|" +
    "透露您|透露|pickup|delivery|reservation|collection|postal|discount|promo|zip|coupon|order|ref|reference|" +
    "transaction|warning|alert|note|notice|reminder|dear|card|bank|payment|request|recovery|reset|activation|" +
    "two-factor|pass|口令|通行证|通行證|手机号码|信息|短信通知|提示|一次性密码|用户|用戶|支付|交易|本次登录|" +
    "新的|业务|業務|访客|訪客|会员|會員|为您|為您|是您|您在|您本次|登录时|登入時|登录验证|登入驗證|激活|啟用|" +
    "另一个|另一個|이메일|수신된|您的|你的|本次|当前|當前|本机|本機|短信|簡訊|手机|手機|位数|6位数|账号|帐号|" +
    "账户|帳戶|登录|登入|登錄|注册|註冊|安全|动态|動態|绑定|綁定|一次性|验证码|驗證碼|校验码|校驗碼|动态码|" +
    "動態碼|确认码|確認碼|请勿|請勿|认证码|認證碼|动态口令|動態口令|绑定手机|アカウント|あなた|ログイン|認証|" +
    "確認|セキュリティ|ワンタイム|본인|인증|로그인|보안|확인|일회용|الخاص|بك|שלך|आपका|คุณ|ของ").split('|').toHashSet()

private val TRAILING_FILLERS = " account| id| api| app| service| online| banking| security|账号|帐号|账户|帐户|帳戶|帳號|アカウント|계정".split('|')
private val TWO_PART_TLDS = "co.jp ne.jp or.jp co.uk org.uk com.cn net.cn org.cn com.hk com.tw com.au com.br com.sg com.my co.kr co.in com.mx com.tr co.nz co.id com.ar com.sa co.za com.vn".split(' ').toHashSet()
private val KNOWN_LOWER_CASING = mapOf(
    "github" to "GitHub", "gitlab" to "GitLab", "google" to "Google", "apple" to "Apple", "openai" to "OpenAI",
    "chatgpt" to "ChatGPT", "paypal" to "PayPal", "ebay" to "eBay", "youtube" to "YouTube", "linkedin" to "LinkedIn",
    "whatsapp" to "WhatsApp", "tiktok" to "TikTok", "wechat" to "WeChat", "aws" to "AWS", "qq" to "QQ", "x" to "X",
)

private val UNIT_SECONDS: HashMap<String, Int> = HashMap<String, Int>(64).apply {
    for (u in "second seconds sec secs s 秒 秒钟 秒鐘 秒間 초 saniye sekunden segundos secondi секунд detik giay วินาที ثانية".split(' ')) this[u] = 1
    for (u in "minute minutes min mins 分 分钟 分鐘 分内 分內 分間 분 분간 dakika minuten minutos minuti минут минуты минуту menit phut นาที دقائق دقيقة دقیقه דקות".split(' ')) this[u] = 60
    for (u in "hour hours hr hrs 小时 小時 時間 시간 stunde stunden heures horas ore часа часов".split(' ')) this[u] = 3600
}

private val WRITTEN_NUMBERS = mapOf(
    "一" to 1, "两" to 2, "兩" to 2, "二" to 2, "三" to 3, "四" to 4, "五" to 5, "六" to 6, "七" to 7, "八" to 8,
    "九" to 9, "十" to 10, "十五" to 15, "二十" to 20, "三十" to 30,
    "one" to 1, "two" to 2, "three" to 3, "five" to 5, "ten" to 10, "fifteen" to 15, "thirty" to 30,
)

private val COOLDOWN_CUES = ("重复获取|重新获取|再次获取|重新发送|再次发送|重发|请勿重复|勿重复|重複獲取|重新獲取|" +
    "再次獲取|重新發送|再次發送|重發|請勿重複|勿重複|稍后再试|后再试|重试|频繁|稍後再試|後再試|重試|頻繁|" +
    "resend|retry|try again|request another|request a new|send again|再送信|再取得|재전송|재발송|다시 요청").split('|')

private val PREP_WORDS = ("for logging in to |for signing in to |for login to |for sign in to |to log in to |" +
    "to sign in to |to log into |to verify your |for your |for |from |of |pour |para |per |fur |für |" +
    "do |da |di |de |dla |для |от |cua |của |untuk |الخاص بك من |الخاصة بك من |من ").split('|')
private val COPULA_STOP = "is was are est ist es e è é to la là adalah هو है".split(' ').toHashSet()
private val LEFT_PREFS = "为您的|為您的|是您的|您的|你的|为|為|是|正在登录|正在登入|欢迎登录|はあなたの|あなたの".split('|')
private val LEFT_SUFS = "'s|’s|的|の|의|登录|登入|登錄|短信|簡訊|支付|注册|註冊|账号|帳號|动态|動態|安全|身份|一次性|验证|驗證|认证|認證|校验|校驗".split('|')
private val BRAND_CONN = setOf("of", "and", "&")
private val TRAIL_CONN = setOf("of", "and", "&", "de", "du")
private val EXAMPLE_HOSTS = setOf("example", "test", "invalid", "localhost")

private fun isBareLatinBrandToken(tok: String, tl: String): Boolean {
    if (tok.isEmpty()) return false
    for (ch in tok) if (ch.code >= 0x0250) return false
    val c0 = tok[0].code
    return c0 in 65..90 || (c0 in 0x00C0..0x00DE && c0 != 0x00D7) || tl in KNOWN_LOWER_CASING
}

private fun foldFullwidthStr(s: String): String {
    val sb = StringBuilder(s.length)
    for (ch in s) { val o = ch.code; sb.append(if (o in 0xFF01..0xFF5E) (o - 0xFEE0).toChar() else ch) }
    return sb.toString()
}

private fun simpleLower(s: String): String {
    val sb = StringBuilder(s.length)
    for (ch in s) {
        val o = ch.code
        if (o in 0x0300..0x036F) continue
        sb.append(if (o in 65..90 || (o in 0x00C0..0x00DE && o != 0x00D7) || o in 0x0410..0x042F) (o + 32).toChar() else ch)
    }
    return sb.toString()
}

private fun splitWS(s: String): List<String> {
    val out = ArrayList<String>(); var i = 0; val n = s.length
    while (i < n) {
        while (i < n && s[i] <= ' ' && (s[i] == ' ' || s[i] == '\t' || s[i] == '\n' || s[i] == '\r')) i++
        if (i >= n) break
        val st = i
        while (i < n && s[i] != ' ' && s[i] != '\t' && s[i] != '\n' && s[i] != '\r') i++
        out.add(s.substring(st, i))
    }
    return out
}

private fun cleanProviderCandidate(raw: String, winningCode: String?): String? {
    var s = foldFullwidthStr(raw).trim()
    while (s.isNotEmpty() && s[0] in TRIM_L) s = s.substring(1)
    while (s.isNotEmpty() && s[s.length - 1] in TRIM_R) s = s.substring(0, s.length - 1)
    s = s.trim()
    if (s.isEmpty() || s.length > 36 || '@' in s || "://" in s || "www." in simpleLower(s)) return null
    var low = simpleLower(s)
    for (f in TRAILING_FILLERS) {
        if (low.endsWith(f) && s.length > f.length + 1) { s = s.substring(0, s.length - f.length).trim(); low = simpleLower(s) }
    }
    if (s.isEmpty() || s.length > 32 || (winningCode != null && winningCode in s)) return null
    var dRun = 0; var hasNonDigit = false
    for (ch in s) {
        if (ch in '0'..'9') { if (++dRun >= 4) return null }
        else { dRun = 0; if (ch !in " \t-_.") hasNonDigit = true }
    }
    if (!hasNonDigit || low in CARRIER_NOISE || low in PROVIDER_STOP_WORDS) return null
    val words = splitWS(low)
    if (words.isNotEmpty() && words.all { it in PROVIDER_STOP_WORDS }) return null
    val known = KNOWN_LOWER_CASING[low]
    return if (known != null && s == low) known else s
}

private fun domainToProvider(host: String): String? {
    val parts = simpleLower(host).split('.').filter { it.isNotEmpty() }
    if (parts.size < 2) return null
    val offset = if ("${parts[parts.size - 2]}.${parts[parts.size - 1]}" in TWO_PART_TLDS) 3 else 2
    if (parts.size < offset) return null
    val label = parts[parts.size - offset]
    if (label.isEmpty() || label in EXAMPLE_HOSTS) return null
    return KNOWN_LOWER_CASING[label] ?: (label[0].uppercaseChar() + label.substring(1))
}

private fun extractFromBrackets(section: String, winningCode: String?): String? {
    var pos = 0; val n = section.length
    while (pos < n && section[pos] in " \t\r\n") pos++
    var foundAny = true
    while (foundAny && pos < n) {
        foundAny = false
        for ((op, cl) in BRACKET_PAIRS) {
            if (section.startsWith(op, pos)) {
                val end = section.indexOf(cl, pos + op.length)
                if (end > pos + op.length && end - pos <= 40) {
                    cleanProviderCandidate(section.substring(pos + op.length, end), winningCode)?.let { return it }
                    pos = end + cl.length; while (pos < n && section[pos] in " \t") pos++
                    foundAny = true; break
                }
            }
        }
    }
    var trimEnd = section.length
    while (trimEnd > 0 && section[trimEnd - 1] in END_BRACKET_TRIM) trimEnd--
    val sTrim = section.substring(0, trimEnd)
    for ((op, cl) in END_BRACKET_PAIRS) {
        if (sTrim.endsWith(cl)) {
            val st = sTrim.lastIndexOf(op)
            if (st >= 0 && sTrim.length - st <= 32) {
                cleanProviderCandidate(sTrim.substring(st + op.length, sTrim.length - cl.length), winningCode)?.let { return it }
            }
        }
    }
    return null
}

private fun selectSection(doc: CanonDoc, candidates: List<Candidate>, winnerIdx: Int, vetoes: IntArray?): Pair<Int, Int> {
    val n = doc.len
    if (candidates.size <= 1) return 0 to n
    val w = candidates[winnerIdx]
    var hasNl = false; for (i in 0 until n) if (doc.classes[i] == ModelConstants.CC_NEWLINE) { hasNl = true; break }
    var start = 0; var end = n
    if (winnerIdx > 0) {
        val pv = vetoes != null && vetoes[winnerIdx - 1] != 0
        for (k in candidates[winnerIdx - 1].endCp until w.startCp) {
            val c = doc.cps[k]
            if (doc.classes[k] == ModelConstants.CC_NEWLINE || (!hasNl && !pv && (c == 0x3002 || c == 33 || c == 63 || c == 59 || c == 46))) {
                start = k + 1; break
            }
        }
    }
    if (winnerIdx + 1 < candidates.size) {
        val nv = vetoes != null && vetoes[winnerIdx + 1] != 0
        for (k in candidates[winnerIdx + 1].startCp - 1 downTo w.endCp) {
            val c = doc.cps[k]
            if (doc.classes[k] == ModelConstants.CC_NEWLINE || (!hasNl && !nv && (c == 0x3002 || c == 33 || c == 63 || c == 59 || c == 46))) {
                end = k; break
            }
        }
    }
    return start to end
}

internal fun extractDomain(webMatches: List<WebOtpMatch>, winningCode: String): String? {
    var domain: String? = null
    for (m in webMatches) {
        if (m.code != winningCode) continue
        if (domain != null && domain != m.domain) return null
        domain = m.domain
    }
    return domain
}

internal fun extractProvider(
    doc: CanonDoc, candidates: List<Candidate>, winnerIdx: Int, hits: HitBuffer, webMatches: List<WebOtpMatch>, vetoes: IntArray? = null,
): String? {
    if (doc.len == 0) return null
    val winner = candidates[winnerIdx]
    var (secS, secE) = selectSection(doc, candidates, winnerIdx, vetoes)
    if (secS >= secE) { secS = 0; secE = doc.len }
    val srcU16S = doc.u16Start[secS]; val srcU16E = doc.utf16End(secE)
    var section = doc.sourceText.substring(srcU16S, srcU16E).trim()
    if (section.startsWith("<#>")) section = section.substring(3).trim()

    extractFromBrackets(section, winner.code)?.let { return it }
    extractDomain(webMatches, winner.code)?.let { domainToProvider(it)?.let { p -> return p } }

    // Sweep backwards over hits ordered by end position to exclude short labels inside strong labels.
    val strongIdx = ArrayList<Int>()
    for (i in 0 until hits.size) {
        if (hits.cat[i].toInt() == ModelConstants.CAT_STRONG_LABEL && hits.start[i] >= secS && hits.end[i] <= secE) strongIdx.add(i)
    }
    val shortIdx = ArrayList<Int>()
    var rem = strongIdx.size; var earliest = secE
    for (i in hits.size - 1 downTo 0) {
        if (hits.cat[i].toInt() != ModelConstants.CAT_SHORT_LABEL || hits.start[i] < secS || hits.end[i] > secE) continue
        while (rem > 0 && hits.end[strongIdx[rem - 1]] >= hits.end[i]) earliest = minOf(earliest, hits.start[strongIdx[--rem]])
        if (hits.start[i] < earliest) shortIdx.add(i)
    }
    strongIdx.sortByDescending { hits.end[it] - hits.start[it] }
    for (i in shortIdx.indices.reversed()) strongIdx.add(shortIdx[i])

    for (sepCh in charArrayOf(':', '：')) {
        val cIdx = section.indexOf(sepCh)
        if (cIdx in 1..24) {
            val head = section.substring(0, cIdx)
            if ('\n' !in head && '。' !in head && ',' !in head && '，' !in head) {
                val headEndU16 = srcU16S + cIdx
                if (strongIdx.none { doc.u16Start[hits.start[it]] < headEndU16 }) cleanProviderCandidate(head, winner.code)?.let { return it }
            }
        }
    }

    fun brandAfter(u16Offset: Int, allowBare: Boolean): String? {
        var frag = doc.sourceText.substring(u16Offset, minOf(srcU16E, u16Offset + 48))
        for (sc in "\n。，,;；!！?？:") { val ix = frag.indexOf(sc); if (ix >= 0) frag = frag.substring(0, ix) }
        val leadWs = frag.isNotEmpty() && (frag[0] == ' ' || frag[0] == '\t' || frag[0] == '\u00A0')
        val fragTrim = frag.trimStart(); val fragL = simpleLower(fragTrim)
        val mp = PREP_WORDS.firstOrNull { fragL.startsWith(it) }
        val rest: String; var isBare = false
        if (mp != null) rest = fragTrim.substring(mp.length).trim()
        else if (allowBare && leadWs) { rest = fragTrim.trim(); isBare = true }
        else return null
        val tokens = splitWS(rest); val picked = ArrayList<String>()
        for (ti in 0 until minOf(4, tokens.size)) {
            val tok = tokens[ti]; val tokTrim = tok.trimEnd('.', ',')
            if (tokTrim.isEmpty()) break
            val tl = simpleLower(tokTrim)
            if (tl in COPULA_STOP) break
            var hasD = false; var hasL = false
            for (c in tok) if (c in '0'..'9') hasD = true else if (c in 'A'..'Z' || c in 'a'..'z') hasL = true
            if ((hasD && !hasL) || tl in PROVIDER_STOP_WORDS) break
            if (tl in TRAIL_CONN && picked.isNotEmpty()) { picked.add(tok); continue }
            if (isBare && !isBareLatinBrandToken(tokTrim, tl)) break
            picked.add(tokTrim)
        }
        return if (picked.isNotEmpty()) cleanProviderCandidate(picked.joinToString(" "), winner.code) else null
    }

    for (hi in strongIdx) brandAfter(doc.utf16End(hits.end[hi]), true)?.let { return it }
    brandAfter(winner.u16End, false)?.let { return it }

    for (hi in strongIdx) {
        val lsU16 = doc.u16Start[hits.start[hi]]
        var lf = doc.sourceText.substring(maxOf(srcU16S, lsU16 - 40), lsU16)
        for (sc in LEFT_SEPS) { val ps = lf.lastIndexOf(sc); if (ps >= 0) lf = lf.substring(ps + 1) }
        lf = lf.trim()
        var dP = 0; while (dP < lf.length && lf[dP] in "0123456789 -") dP++
        if (dP > 0) lf = lf.substring(dP).trim()
        if (lf.isEmpty()) continue
        var chg = true; while (chg) { chg = false; for (p in LEFT_PREFS) if (lf.startsWith(p)) { lf = lf.substring(p.length).trim(); chg = true } }
        chg = true; while (chg) { chg = false; for (s in LEFT_SUFS) if (lf.endsWith(s) && lf.length > s.length) { lf = lf.substring(0, lf.length - s.length).trim(); chg = true } }
        chg = true; while (chg) {
            chg = false; val low = simpleLower(lf)
            for (f in TRAILING_FILLERS) if (low.endsWith(f) && lf.length > f.length + 1) { lf = lf.substring(0, lf.length - f.length).trim(); chg = true; break }
        }
        if (lf.isEmpty()) continue
        if (' ' in lf) {
            val toks = splitWS(lf); val kept = ArrayList<String>()
            for (ti in toks.size - 1 downTo 0) {
                val tok = toks[ti]; val tl = simpleLower(tok)
                if (tl in BRAND_CONN && kept.isNotEmpty()) { kept.add(tok); continue }
                if (tl == "bank" && kept.isNotEmpty() && simpleLower(kept[kept.size - 1]) == "of") { kept.add(tok); continue }
                if (tl in PROVIDER_STOP_WORDS) break
                if (tok.all { it.code < 128 } && tok[0].code !in 65..90 && tl !in KNOWN_LOWER_CASING && tok.none { it in '0'..'9' }) {
                    if (kept.isNotEmpty()) break else continue
                }
                kept.add(tok); if (kept.size >= 3) break
            }
            if (kept.isNotEmpty()) { kept.reverse(); cleanProviderCandidate(kept.joinToString(" "), winner.code)?.let { return it } }
        } else cleanProviderCandidate(lf, winner.code)?.let { return it }
    }

    val secL = simpleLower(section)
    for (act in arrayOf("to sign in to ", "to log in to ", "to log into ", "for logging in to ", "for signing in to ")) {
        val ix = secL.indexOf(act)
        if (ix >= 0) {
            var rest = section.substring(ix + act.length)
            for (sc in "\n.,;!?:") { val ps = rest.indexOf(sc); if (ps >= 0) rest = rest.substring(0, ps) }
            cleanProviderCandidate(rest.trim(), winner.code)?.let { return it }
        }
    }
    for (actZh in arrayOf("正在登录", "正在登入", "正在登錄", "欢迎登录", "欢迎使用")) {
        val ix = section.indexOf(actZh)
        if (ix >= 0) {
            var rest = section.substring(ix + actZh.length)
            for (sc in "\n，,、。：: ") { val ps = rest.indexOf(sc); if (ps >= 0) rest = rest.substring(0, ps) }
            cleanProviderCandidate(rest.trim(), winner.code)?.let { return it }
        }
    }
    return winner.brandPrefix
}

private fun sliceCanonStr(doc: CanonDoc, start: Int, end: Int): String = String(doc.cps, start, end - start)

private fun isExpiryClauseBreak(doc: CanonDoc, pos: Int): Boolean {
    val cc = doc.classes[pos]
    if (cc == ModelConstants.CC_NEWLINE || cc == ModelConstants.CC_CLAUSE_HARD) return true
    if (doc.cps[pos] == 46) {
        if (pos + 1 >= doc.len) return true
        when (doc.cps[pos + 1]) { 32, 10, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F -> return true }
    }
    return false
}

private fun durationSeconds(doc: CanonDoc, start: Int, mult: Int): Int? {
    var end = start; while (end > 0 && doc.classes[end - 1] == ModelConstants.CC_SPACE) end--
    if (end == 0) return null
    if (mult == 3600 && doc.cps[end - 1] == 0x534A) return 1800
    if (doc.classes[end - 1] == ModelConstants.CC_DIGIT) {
        var pos = end
        while (pos > 0 && doc.classes[pos - 1] == ModelConstants.CC_DIGIT) { pos--; if (end - pos > 4) return null }
        val v = sliceCanonStr(doc, pos, end).toIntOrNull() ?: return null
        return (v * mult).takeIf { it in 10..86400 }
    }
    for (pos in maxOf(0, end - 7) until end) {
        val v = WRITTEN_NUMBERS[sliceCanonStr(doc, pos, end)] ?: continue
        val s = v * mult; if (s in 10..86400) return s
    }
    return null
}

internal fun extractExpiresIn(doc: CanonDoc, hits: HitBuffer): Int? {
    if ((hits.mask and (1 shl ModelConstants.CAT_UNIT_TIME)) == 0) return null
    val cueIdx = ArrayList<Int>(); var span = 0
    for (i in 0 until hits.size) {
        val d = hits.end[i] - hits.start[i]; if (d > span) span = d
        if (hits.cat[i].toInt() == ModelConstants.CAT_EXPIRY) cueIdx.add(i)
    }
    var clauseStart = 0; var clauseEnd = 0; var cooldown = false
    var first = 0; var previous = 0; var bestTier = 99; var bestDist = 0; var bestPos = 0; var result: Int? = null
    for (i in 0 until hits.size) {
        if (hits.cat[i].toInt() != ModelConstants.CAT_UNIT_TIME) continue
        val start = hits.start[i]; val end = hits.end[i]
        val name = sliceCanonStr(doc, start, end)
        val implicit = name == "分内" || name == "分內"
        if (!implicit && cueIdx.isEmpty()) continue
        val mult = UNIT_SECONDS[name] ?: continue
        val seconds = durationSeconds(doc, start, mult) ?: continue
        if (start < clauseStart || end > clauseEnd) {
            clauseStart = start; clauseEnd = end
            while (clauseStart > 0 && !isExpiryClauseBreak(doc, clauseStart - 1)) clauseStart--
            while (clauseEnd < doc.len && !isExpiryClauseBreak(doc, clauseEnd)) clauseEnd++
            val clause = sliceCanonStr(doc, clauseStart, clauseEnd)
            cooldown = COOLDOWN_CUES.any { it in clause }
        }
        if (cooldown) continue
        while (first < cueIdx.size && hits.end[cueIdx[first]] < end - span - 36) {
            val ci = cueIdx[first++]; if (hits.start[ci] >= clauseStart) previous = hits.end[ci]
        }
        var tier = if (implicit) 1 else 99; var dist = 0
        if (previous > clauseStart) { tier = 0; dist = start - previous }
        var limit = maxOf(clauseEnd, start + 36 + span)
        for (j in first until cueIdx.size) {
            val ci = cueIdx[j]; val cs = hits.start[ci]; val ce = hits.end[ci]
            if (ce > limit) break
            if (cs >= clauseStart && ce <= clauseEnd) {
                val gap = maxOf(start - ce, cs - end)
                if (gap >= 0) { dist = if (tier == 0) minOf(dist, gap) else gap; tier = 0; limit = minOf(clauseEnd, end + dist + span) }
                else if (tier > 2) { tier = 2; dist = 0 }
            } else {
                val gap = kotlin.math.abs(cs - start)
                if (gap <= 36 && (tier > 3 || (tier == 3 && gap < dist))) { tier = 3; dist = gap }
            }
        }
        if (tier < bestTier || (tier == bestTier && (dist < bestDist || (dist == bestDist && start < bestPos)))) {
            bestTier = tier; bestDist = dist; bestPos = start; result = seconds
        }
    }
    return result
}

private val INTENT_RULES = arrayOf(
    "reset_password" to "reset password|reset your password|重置密码|修改密码|找回密码|找回账号|密码重置|account recovery|账户恢复|アカウント復旧".split('|'),
    "payment" to "payment|transfer|purchase|debit|支付|转账|付款|消费|还款|扣款|交易".split('|'),
    "register" to "register|sign up|sign-up|signup|activate|activation|注册|開戶|开户|激活".split('|'),
    "bind" to "绑定|改绑|新号码|bind|link phone|link email".split('|'),
    "login" to "sign in|sign-in|log in|log-in|login|signin|登录|登入|로그인|ログイン|connexion|anmeldung|inicio de sesion|вход|giris|เข้าสู่ระบบ|تسجيل الدخول".split('|'),
)

internal fun extractIntent(doc: CanonDoc, hits: HitBuffer): String? {
    if ((hits.mask and (1 shl ModelConstants.CAT_CHANGE_CONTACT)) != 0) return "bind"
    val text = sliceCanonStr(doc, 0, doc.len)
    for ((intent, kws) in INTENT_RULES) for (kw in kws) if (kw in text) return intent
    return if ((hits.mask and (1 shl ModelConstants.CAT_STRONG_LABEL)) != 0) "verify" else null
}
