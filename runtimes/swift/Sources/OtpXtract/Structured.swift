// Zero-Foundation structured extractors: provider, domain, expiresIn (seconds), intent.

private let bracketPairs: [(String, String)] = [
    ("【", "】"), ("〖", "〗"), ("[", "]"), ("『", "』"),
    ("「", "」"), ("〈", "〉"), ("《", "》"), ("［", "］"),
]

private let carrierNoise: Set<String> = [
    "web발신", "국외발신", "국제발신", "광고", "성인",
    "sms", "notice", "alert", "info", "notification", "reminder", "warning",
    "通知", "提醒", "系统通知", "系統通知", "短信", "簡訊", "公告", "安全提醒", "温馨提示", "溫馨提示",
    "安全验证", "安全驗證", "登录保护", "登入保護", "个人信息保护", "身份验证", "身份驗證", "身份认证", "身份認證",
    "境外短信", "国际短信", "國際簡訊", "海外短信", "广告", "廣告", "sms alert", "security alert",
    "otp", "code", "verification", "verification code", "验证码", "驗證碼", "认证码", "認證碼", "校验码", "校驗碼",
]

private let providerStopWords: Set<String> = [
    "your", "the", "this", "that", "a", "an", "my", "our", "new", "one",
    "account", "login", "log-in", "sign-in", "signin", "verification", "verify",
    "security", "confirmation", "confirm", "authentication", "auth", "access",
    "one-time", "onetime", "temporary", "temp", "single-use", "2fa", "mfa",
    "sms", "text", "message", "email", "phone", "mobile", "device", "app", "service",
    "code", "passcode", "password", "otp", "pin", "token", "id", "api",
    "use", "enter", "type", "input", "is", "are", "was", "for", "from", "with", "to", "in", "on", "at", "of",
    "est", "votre", "le", "la", "un", "une", "pour", "de",
    "ist", "ihr", "dein", "der", "die", "das", "fur", "von", "lautet",
    "es", "tu", "su", "el", "para", "del",
    "e", "seu", "do", "da", "o",
    "il", "tuo", "suo", "di", "per",
    "ваш", "твои", "твой", "код", "для", "от", "twoj", "twój", "uw", "je", "anda", "kode",
    "please", "here", "never", "not", "share", "valid", "expires", "sent", "requested", "following", "don't", "dont",
    "vas", "váš", "din", "ditt", "dit", "jouw", "ihre", "sizin", "vérification", "verificacion",
    "请勿向任何人透露", "请勿向任何人透露您", "向任何人透露", "透露您", "透露",
    "pickup", "delivery", "reservation", "collection", "postal", "discount", "promo", "zip", "coupon",
    "order", "ref", "reference", "transaction", "warning", "alert", "note", "notice", "reminder", "dear",
    "card", "bank", "payment", "request", "recovery", "reset", "activation", "two-factor", "pass",
    "口令", "通行证", "通行證", "手机号码", "信息", "短信通知", "提示", "一次性密码", "用户", "用戶", "支付", "交易", "本次登录",
    "新的", "业务", "業務", "访客", "訪客", "会员", "會員", "为您", "為您", "是您", "您在", "您本次",
    "登录时", "登入時", "登录验证", "登入驗證", "激活", "啟用", "另一个", "另一個", "이메일", "수신된",
    "您的", "你的", "本次", "当前", "當前", "本机", "本機", "短信", "簡訊", "手机", "手機", "位数", "6位数",
    "账号", "帐号", "账户", "帳戶", "登录", "登入", "登錄", "注册", "註冊", "安全", "动态", "動態", "绑定", "綁定",
    "一次性", "验证码", "驗證碼", "校验码", "校驗碼", "动态码", "動態碼", "确认码", "確認碼", "请勿", "請勿",
    "认证码", "認證碼", "动态口令", "動態口令", "绑定手机",
    "アカウント", "あなた", "ログイン", "認証", "確認", "セキュリティ", "ワンタイム",
    "본인", "인증", "로그인", "보안", "확인", "일회용", "الخاص", "بك", "שלך", "आपका", "คุณ", "ของ",
]

private let trailingFillers: [String] = [
    " account", " id", " api", " app", " service", " online", " banking", " security",
    "账号", "帐号", "账户", "帐户", "帳戶", "帳號", "アカウント", "계정",
]

private let twoPartTLDs: Set<String> = [
    "co.jp", "ne.jp", "or.jp", "co.uk", "org.uk", "com.cn", "net.cn", "org.cn",
    "com.hk", "com.tw", "com.au", "com.br", "com.sg", "com.my", "co.kr", "co.in",
    "com.mx", "com.tr", "co.nz", "co.id", "com.ar", "com.sa", "co.za", "com.vn",
]

private let knownLowerCasing: [String: String] = [
    "github": "GitHub", "gitlab": "GitLab", "google": "Google", "apple": "Apple",
    "openai": "OpenAI", "chatgpt": "ChatGPT", "paypal": "PayPal", "ebay": "eBay",
    "youtube": "YouTube", "linkedin": "LinkedIn", "whatsapp": "WhatsApp",
    "tiktok": "TikTok", "wechat": "WeChat", "aws": "AWS", "qq": "QQ", "x": "X",
]

private let unitSeconds: [String: Int] = [
    "second": 1, "seconds": 1, "sec": 1, "secs": 1, "s": 1,
    "秒": 1, "秒钟": 1, "秒鐘": 1, "秒間": 1, "초": 1, "saniye": 1, "sekunden": 1,
    "segundos": 1, "secondi": 1, "секунд": 1, "detik": 1, "giay": 1, "วินาที": 1, "ثانية": 1,
    "minute": 60, "minutes": 60, "min": 60, "mins": 60,
    "分": 60, "分钟": 60, "分鐘": 60, "分内": 60, "分內": 60, "分間": 60, "분": 60, "분간": 60,
    "dakika": 60, "minuten": 60, "minutos": 60, "minuti": 60, "минут": 60, "минуты": 60,
    "минуту": 60, "menit": 60, "phut": 60, "นาที": 60, "دقائق": 60, "دقيقة": 60, "دقیقه": 60, "דקות": 60,
    "hour": 3600, "hours": 3600, "hr": 3600, "hrs": 3600,
    "小时": 3600, "小時": 3600, "時間": 3600, "시간": 3600, "stunde": 3600, "stunden": 3600,
    "heures": 3600, "horas": 3600, "ore": 3600, "часа": 3600, "часов": 3600,
]

private let writtenNumbers: [String: Int] = [
    "一": 1, "两": 2, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十五": 15, "二十": 20, "三十": 30,
    "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15, "thirty": 30,
]

// Pure scalar helpers (zero Foundation, deterministic across OS/Swift versions)
private func scalarTrimWS(_ s: String) -> String {
    let sc = Array(s.unicodeScalars)
    var a = 0, b = sc.count
    while a < b && isWS(sc[a].value) { a += 1 }
    while b > a && isWS(sc[b - 1].value) { b -= 1 }
    return scalarsToString(sc, a, b)
}

@inline(__always) private func isWS(_ v: UInt32) -> Bool {
    v == 32 || v == 9 || v == 10 || v == 13 || v == 0xA0 || v == 0x3000
}

private func scalarsToString(_ sc: [Unicode.Scalar], _ a: Int, _ b: Int) -> String {
    guard a >= 0 && b >= a && b <= sc.count else { return "" }
    var sv = String.UnicodeScalarView(); sv.reserveCapacity(b - a)
    for i in a..<b { sv.append(sc[i]) }
    return String(sv)
}

private func indexOfScalars(_ hay: [Unicode.Scalar], _ needle: [Unicode.Scalar], from start: Int = 0) -> Int {
    if needle.isEmpty { return start }
    if hay.count - start < needle.count { return -1 }
    let lim = hay.count - needle.count
    var i = start
    while i <= lim {
        var ok = true
        for j in 0..<needle.count { if hay[i + j].value != needle[j].value { ok = false; break } }
        if ok { return i }
        i += 1
    }
    return -1
}

private func lastIndexOfScalars(_ hay: [Unicode.Scalar], _ needle: [Unicode.Scalar]) -> Int {
    if needle.isEmpty || hay.count < needle.count { return -1 }
    var i = hay.count - needle.count
    while i >= 0 {
        var ok = true
        for j in 0..<needle.count { if hay[i + j].value != needle[j].value { ok = false; break } }
        if ok { return i }
        i -= 1
    }
    return -1
}

private func hasPrefixScalars(_ hay: [Unicode.Scalar], _ prefix: [Unicode.Scalar], at pos: Int = 0) -> Bool {
    if pos + prefix.count > hay.count { return false }
    for j in 0..<prefix.count { if hay[pos + j].value != prefix[j].value { return false } }
    return true
}

private func hasSuffixScalars(_ hay: [Unicode.Scalar], _ suffix: [Unicode.Scalar]) -> Bool {
    if suffix.count > hay.count { return false }
    let base = hay.count - suffix.count
    for j in 0..<suffix.count { if hay[base + j].value != suffix[j].value { return false } }
    return true
}

private func splitWS(_ s: String) -> [String] {
    let sc = Array(s.unicodeScalars)
    var out: [String] = []
    var i = 0
    while i < sc.count {
        while i < sc.count && isWS(sc[i].value) { i += 1 }
        if i >= sc.count { break }
        let st = i
        while i < sc.count && !isWS(sc[i].value) { i += 1 }
        out.append(scalarsToString(sc, st, i))
    }
    return out
}

private func foldFullwidthStr(_ s: String) -> String {
    var sv = String.UnicodeScalarView()
    for sc in s.unicodeScalars {
        let o = sc.value
        if o >= 0xFF01 && o <= 0xFF5E { sv.append(Unicode.Scalar(o - 0xFEE0)!) }
        else { sv.append(sc) }
    }
    return String(sv)
}

private func simpleLower(_ s: String) -> String {
    var sv = String.UnicodeScalarView()
    for sc in s.unicodeScalars {
        let o = sc.value
        if o >= 0x0300 && o <= 0x036F { continue }
        if o >= 65 && o <= 90 { sv.append(Unicode.Scalar(o + 32)!) }
        else if o >= 0x00C0 && o <= 0x00DE && o != 0x00D7 { sv.append(Unicode.Scalar(o + 32)!) }
        else if o >= 0x0410 && o <= 0x042F { sv.append(Unicode.Scalar(o + 32)!) }
        else { sv.append(sc) }
    }
    return String(sv)
}

private let trimLSet: Set<UInt32> = Set(" \t:：-—·•.,;\"'()[]【】「」『』<>".unicodeScalars.map(\.value))
private let trimRSet: Set<UInt32> = Set(" \t:：-—·•.,;\"'()[]【】「」『』<>的の의".unicodeScalars.map(\.value))
private let trailingFillersScalars: [[Unicode.Scalar]] = trailingFillers.map { Array($0.unicodeScalars) }
private let bracketPairsScalars: [([Unicode.Scalar], [Unicode.Scalar])] = bracketPairs.map { (Array($0.0.unicodeScalars), Array($0.1.unicodeScalars)) }
private let endBracketScalars: [([Unicode.Scalar], [Unicode.Scalar])] = [("【", "】"), ("［", "］"), ("〖", "〗"), ("[", "]"), ("『", "』"), ("「", "」")].map { (Array($0.0.unicodeScalars), Array($0.1.unicodeScalars)) }
private let endBracketTrimSet: Set<UInt32> = Set(" \t\r\n\u{00A0}\u{3000}。.!！?？".unicodeScalars.map(\.value))
private let cooldownCuesBytes: [[UInt8]] = [
    "重复获取", "重新获取", "再次获取", "重新发送", "再次发送", "重发", "请勿重复", "勿重复",
    "重複獲取", "重新獲取", "再次獲取", "重新發送", "再次發送", "重發", "請勿重複", "勿重複",
    "稍后再试", "后再试", "重试", "频繁", "稍後再試", "後再試", "重試", "頻繁",
    "resend", "retry", "try again", "request another", "request a new", "send again",
    "再送信", "再取得", "재전송", "재발송", "다시 요청",
].map { Array($0.utf8) }
private let prepWordsList: [(String, Int)] = [
    "for logging in to ", "for signing in to ", "for login to ", "for sign in to ",
    "to log in to ", "to sign in to ", "to log into ", "to verify your ",
    "for your ", "for ", "from ", "of ", "pour ", "para ", "per ", "fur ", "für ",
    "do ", "da ", "di ", "de ", "dla ", "для ", "от ", "cua ", "của ", "untuk ",
    "الخاص بك من ", "الخاصة بك من ", "من ",
].map { ($0, $0.unicodeScalars.count) }
private let copulaStopSet: Set<String> = ["is", "was", "are", "est", "ist", "es", "e", "è", "é", "to", "la", "là", "adalah", "هو", "है"]
private let afterStopCharsSet: Set<UInt32> = Set("\n。，,;；!！?？:".unicodeScalars.map(\.value))
private let leftSepValsSet: Set<UInt32> = Set("\n。，,、:：;；（(【[】]）)".unicodeScalars.map(\.value))
private let leftPrefsList: [(String, Int)] = ["为您的", "為您的", "是您的", "您的", "你的", "为", "為", "是", "正在登录", "正在登入", "欢迎登录", "はあなたの", "あなたの"].map { ($0, $0.unicodeScalars.count) }
private let leftSufsScalars: [[Unicode.Scalar]] = ["'s", "’s", "的", "の", "의", "登录", "登入", "登錄", "短信", "簡訊", "支付", "注册", "註冊", "账号", "帳號", "动态", "動態", "安全", "身份", "一次性", "验证", "驗證", "认证", "認證", "校验", "校驗"].map { Array($0.unicodeScalars) }
private let enStopSet: Set<UInt32> = Set("\n.,;!?:".unicodeScalars.map(\.value))
private let zhStopSet: Set<UInt32> = Set("\n，,、。：: ".unicodeScalars.map(\.value))
private let actEnScalars: [[Unicode.Scalar]] = ["to sign in to ", "to log in to ", "to log into ", "for logging in to ", "for signing in to "].map { Array($0.unicodeScalars) }
private let actZhScalars: [[Unicode.Scalar]] = ["正在登录", "正在登入", "正在登錄", "欢迎登录", "欢迎使用"].map { Array($0.unicodeScalars) }
private let intentResetBytes: [[UInt8]] = ["reset password", "reset your password", "重置密码", "修改密码", "找回密码", "找回账号", "密码重置", "account recovery", "账户恢复", "アカウント復旧"].map { Array($0.utf8) }
private let intentPayBytes: [[UInt8]] = ["payment", "transfer", "purchase", "debit", "支付", "转账", "付款", "消费", "还款", "扣款", "交易"].map { Array($0.utf8) }
private let intentRegBytes: [[UInt8]] = ["register", "sign up", "sign-up", "signup", "activate", "activation", "注册", "開戶", "开户", "激活"].map { Array($0.utf8) }
private let intentBindBytes: [[UInt8]] = ["绑定", "改绑", "新号码", "bind", "link phone", "link email"].map { Array($0.utf8) }
private let intentLoginBytes: [[UInt8]] = ["sign in", "sign-in", "log in", "log-in", "login", "signin", "登录", "登入", "로그인", "ログイン", "connexion", "anmeldung", "inicio de sesion", "вход", "giris", "เข้าสู่ระบบ", "تسجيل الدخول"].map { Array($0.utf8) }

private func isBareLatinBrandToken(_ tok: String, _ tl: String) -> Bool {
    let sc = Array(tok.unicodeScalars)
    if sc.isEmpty { return false }
    for u in sc { if u.value >= 0x0250 { return false } }
    let c0 = sc[0].value
    if (c0 >= 65 && c0 <= 90) || (c0 >= 0x00C0 && c0 <= 0x00DE && c0 != 0x00D7) { return true }
    return knownLowerCasing[tl] != nil
}

private func cleanProviderCandidate(_ raw: String, _ winningCode: String?) -> String? {
    var sc = Array(scalarTrimWS(foldFullwidthStr(raw)).unicodeScalars)
    var a = 0, b = sc.count
    while a < b && trimLSet.contains(sc[a].value) { a += 1 }
    while b > a && trimRSet.contains(sc[b - 1].value) { b -= 1 }
    var s = scalarTrimWS(scalarsToString(sc, a, b))
    sc = Array(s.unicodeScalars)
    if sc.isEmpty || sc.count > 36 { return nil }
    var low = simpleLower(s)
    let sBytes = Array(s.utf8)
    let lowBytes = Array(low.utf8)
    if bytesContains(sBytes, [64]) || bytesContains(sBytes, [58, 47, 47]) || bytesContains(lowBytes, [119, 119, 119, 46]) { return nil }

    var lowSc = Array(low.unicodeScalars)
    for fSc in trailingFillersScalars {
        if hasSuffixScalars(lowSc, fSc) && sc.count > fSc.count + 1 {
            s = scalarTrimWS(scalarsToString(sc, 0, sc.count - fSc.count))
            sc = Array(s.unicodeScalars)
            low = simpleLower(s)
            lowSc = Array(low.unicodeScalars)
        }
    }
    if sc.isEmpty || sc.count > 32 { return nil }
    if let wc = winningCode, asciiContains(s, wc) { return nil }

    var dRun = 0
    var hasNonDigit = false
    for u in sc {
        let v = u.value
        if v >= 48 && v <= 57 {
            dRun += 1
            if dRun >= 4 { return nil }
        } else {
            dRun = 0
            if v != 32 && v != 9 && v != 45 && v != 95 && v != 46 { hasNonDigit = true }
        }
    }
    if !hasNonDigit { return nil }
    if carrierNoise.contains(low) || providerStopWords.contains(low) { return nil }

    let words = splitWS(low)
    if !words.isEmpty && words.allSatisfy({ providerStopWords.contains($0) }) { return nil }

    if let known = knownLowerCasing[low], s == low { return known }
    return s
}

private func domainToProvider(_ host: String) -> String? {
    let low = simpleLower(host)
    var parts: [String] = []
    var cur: [UInt8] = []
    for b in low.utf8 {
        if b == 46 {
            if !cur.isEmpty { parts.append(String(decoding: cur, as: UTF8.self)); cur.removeAll(keepingCapacity: true) }
        } else { cur.append(b) }
    }
    if !cur.isEmpty { parts.append(String(decoding: cur, as: UTF8.self)) }
    if parts.count < 2 { return nil }
    let suffix = parts[parts.count - 2] + "." + parts[parts.count - 1]
    let offset = twoPartTLDs.contains(suffix) ? 3 : 2
    if parts.count < offset { return nil }
    let label = parts[parts.count - offset]
    if label == "example" || label == "test" || label == "invalid" || label == "localhost" { return nil }
    if let known = knownLowerCasing[label] { return known }
    guard let first = label.utf8.first else { return nil }
    if first >= 97 && first <= 122 {
        var b = Array(label.utf8)
        b[0] = first - 32
        return String(decoding: b, as: UTF8.self)
    }
    return label
}

private func extractFromBrackets(_ section: String, _ winningCode: String?) -> String? {
    let sc = Array(section.unicodeScalars)
    let n = sc.count
    var pos = 0
    while pos < n && isWS(sc[pos].value) { pos += 1 }
    var foundAny = true
    while foundAny && pos < n {
        foundAny = false
        for (opSc, clSc) in bracketPairsScalars {
            if hasPrefixScalars(sc, opSc, at: pos) {
                let end = indexOfScalars(sc, clSc, from: pos + opSc.count)
                if end > pos + opSc.count && end - pos <= 40 {
                    let inner = scalarsToString(sc, pos + opSc.count, end)
                    if let cleaned = cleanProviderCandidate(inner, winningCode) { return cleaned }
                    pos = end + clSc.count
                    while pos < n && (sc[pos].value == 32 || sc[pos].value == 9) { pos += 1 }
                    foundAny = true
                    break
                }
            }
        }
    }
    var trimEnd = n
    while trimEnd > 0 && endBracketTrimSet.contains(sc[trimEnd - 1].value) { trimEnd -= 1 }
    let trimmed = Array(sc[0..<trimEnd])
    for (opSc, clSc) in endBracketScalars {
        if hasSuffixScalars(trimmed, clSc) {
            let st = lastIndexOfScalars(trimmed, opSc)
            if st >= 0 && trimmed.count - st <= 32 {
                let inner = scalarsToString(trimmed, st + opSc.count, trimmed.count - clSc.count)
                if let cleaned = cleanProviderCandidate(inner, winningCode) { return cleaned }
            }
        }
    }
    return nil
}

private func selectSection(_ doc: CanonDoc, _ candidates: [Candidate], _ winnerIdx: Int, _ vetoes: [UInt32]? = nil) -> (Int, Int) {
    let n = doc.cps.count
    if candidates.count <= 1 { return (0, n) }
    let wCand = candidates[winnerIdx]
    let hasNl = doc.classes.contains(ModelConstants.ccNewline)
    var start = 0, end = n
    if winnerIdx > 0 {
        let prevEnd = candidates[winnerIdx - 1].endCp
        let prevVetoed = vetoes != nil && vetoes![winnerIdx - 1] != 0
        for k in prevEnd..<wCand.startCp {
            let c = doc.cps[k]
            if doc.classes[k] == ModelConstants.ccNewline || (!hasNl && !prevVetoed && (c == 0x3002 || c == 33 || c == 63 || c == 59 || c == 46)) {
                start = k + 1; break
            }
        }
    }
    if winnerIdx + 1 < candidates.count {
        let nextStart = candidates[winnerIdx + 1].startCp
        let nextVetoed = vetoes != nil && vetoes![winnerIdx + 1] != 0
        var k = nextStart - 1
        while k >= wCand.endCp {
            let c = doc.cps[k]
            if doc.classes[k] == ModelConstants.ccNewline || (!hasNl && !nextVetoed && (c == 0x3002 || c == 33 || c == 63 || c == 59 || c == 46)) {
                end = k; break
            }
            k -= 1
        }
    }
    return (start, end)
}

func extractDomain(_ webMatches: [WebOtpMatch], winningCode: String) -> String? {
    let hosts = Array(Set(webMatches.filter { $0.code == winningCode }.map(\.domain))).sorted()
    return hosts.count == 1 ? hosts[0] : nil
}

func extractProvider(
    _ doc: CanonDoc,
    candidates: [Candidate],
    winnerIdx: Int,
    hits: [LexiconHit],
    webMatches: [WebOtpMatch],
    vetoes: [UInt32]? = nil
) -> String? {
    if doc.cps.isEmpty { return nil }
    let winner = candidates[winnerIdx]
    var (secS, secE) = selectSection(doc, candidates, winnerIdx, vetoes)
    if secS >= secE { secS = 0; secE = doc.cps.count }

    let srcS = doc.srcStart[secS]
    let srcE = doc.srcEnd[secE - 1]
    var section = scalarTrimWS(doc.sliceSource(srcS, srcE))
    if section.hasPrefix("<#>") {
        section = scalarTrimWS(String(section.unicodeScalars.dropFirst(3)))
    }

    // 1. Bracketed signature
    if let br = extractFromBrackets(section, winner.code) { return br }

    // 2. WebOTP domain
    if let dom = extractDomain(webMatches, winningCode: winner.code), let db = domainToProvider(dom) { return db }

    // 3. Leading Provider: header
    let strongLbls = hits
        .filter { $0.catId == ModelConstants.catStrongLabel && $0.startCp >= secS && $0.endCp <= secE }
        .sorted { ($0.endCp - $0.startCp) > ($1.endCp - $1.startCp) }
    let shortLbls = hits.filter { h in
        h.catId == ModelConstants.catShortLabel && h.startCp >= secS && h.endCp <= secE &&
            !strongLbls.contains { s in s.startCp <= h.startCp && h.endCp <= s.endCp }
    }
    let labelHits = strongLbls + shortLbls

    let secSc = Array(section.unicodeScalars)
    for sepVal: UInt32 in [58, 0xFF1A] {
        let cIdx = indexOfScalars(secSc, [Unicode.Scalar(sepVal)!])
        if cIdx >= 1 && cIdx <= 24 {
            let head = scalarsToString(secSc, 0, cIdx)
            if !asciiContains(head, "\n") && !asciiContains(head, "。") && !asciiContains(head, ",") && !asciiContains(head, "，") {
                let headEndSrc = srcS + cIdx
                let hasLbl = labelHits.contains { doc.srcStart[$0.startCp] < headEndSrc }
                if !hasLbl, let cleaned = cleanProviderCandidate(head, winner.code) { return cleaned }
            }
        }
    }

    // 4. Preposition phrase (or capitalized bare brand) right after label or code
    func brandAfter(_ srcOffset: Int, _ allowBare: Bool) -> String? {
        let endLim = min(srcE, srcOffset + 48)
        if srcOffset >= endLim { return nil }
        var fragEnd = endLim
        for k in srcOffset..<endLim {
            if afterStopCharsSet.contains(doc.sourceScalars[k].value) { fragEnd = k; break }
        }
        let hasLeadingWs = srcOffset < fragEnd && (doc.sourceScalars[srcOffset].value == 32 || doc.sourceScalars[srcOffset].value == 9 || doc.sourceScalars[srcOffset].value == 0xA0)
        var lead = srcOffset
        while lead < fragEnd && isWS(doc.sourceScalars[lead].value) { lead += 1 }
        if lead >= fragEnd { return nil }
        let fragTrim = doc.sliceSource(lead, fragEnd)
        let fragL = simpleLower(fragTrim)
        var matchedLen = 0
        for (pw, pwLen) in prepWordsList {
            if fragL.hasPrefix(pw) { matchedLen = pwLen; break }
        }
        let rest: String
        var isBare = false
        if matchedLen > 0 {
            rest = scalarTrimWS(String(fragTrim.unicodeScalars.dropFirst(matchedLen)))
        } else if allowBare && hasLeadingWs {
            rest = scalarTrimWS(fragTrim)
            isBare = true
        } else {
            return nil
        }
        let tokens = splitWS(rest)
        var picked: [String] = []
        for ti in 0..<min(4, tokens.count) {
            let tok = tokens[ti]
            var tSc = Array(tok.unicodeScalars)
            while !tSc.isEmpty && (tSc.last!.value == 46 || tSc.last!.value == 44) { tSc.removeLast() }
            let tokTrim = scalarsToString(tSc, 0, tSc.count)
            if tokTrim.isEmpty { break }
            let tl = simpleLower(tokTrim)
            if copulaStopSet.contains(tl) { break }
            var hasD = false, hasL = false
            for u in tok.unicodeScalars {
                if u.value >= 48 && u.value <= 57 { hasD = true }
                else if (u.value >= 65 && u.value <= 90) || (u.value >= 97 && u.value <= 122) { hasL = true }
            }
            if hasD && !hasL { break }
            if providerStopWords.contains(tl) && !picked.isEmpty { break }
            if (tl == "of" || tl == "and" || tl == "&" || tl == "de" || tl == "du") && !picked.isEmpty {
                picked.append(tok); continue
            }
            if providerStopWords.contains(tl) && picked.isEmpty { break }
            if isBare && !isBareLatinBrandToken(tokTrim, tl) { break }
            picked.append(tokTrim)
        }
        if !picked.isEmpty { return cleanProviderCandidate(picked.joined(separator: " "), winner.code) }
        return nil
    }

    for lh in labelHits {
        if let b = brandAfter(doc.srcEnd[lh.endCp - 1], true) { return b }
    }
    if let b = brandAfter(winner.srcEnd, false) { return b }

    // 5. Phrase immediately BEFORE a strong/short label
    for lh in labelHits {
        let lsSrc = doc.srcStart[lh.startCp]
        let sliceS = max(srcS, lsSrc - 40)
        if sliceS >= lsSrc { continue }
        var cutStart = sliceS
        for k in sliceS..<lsSrc { if leftSepValsSet.contains(doc.sourceScalars[k].value) { cutStart = k + 1 } }
        var leftFrag = scalarTrimWS(doc.sliceSource(cutStart, lsSrc))
        let fSc = Array(leftFrag.unicodeScalars)
        var dP = 0
        while dP < fSc.count && ((fSc[dP].value >= 48 && fSc[dP].value <= 57) || fSc[dP].value == 32 || fSc[dP].value == 45) { dP += 1 }
        if dP > 0 { leftFrag = scalarTrimWS(scalarsToString(fSc, dP, fSc.count)) }
        if leftFrag.isEmpty { continue }

        var changed = true
        while changed {
            changed = false
            for (pref, prefLen) in leftPrefsList {
                if leftFrag.hasPrefix(pref) {
                    leftFrag = scalarTrimWS(String(leftFrag.unicodeScalars.dropFirst(prefLen)))
                    changed = true
                }
            }
        }
        changed = true
        var lfSc = Array(leftFrag.unicodeScalars)
        while changed {
            changed = false
            for sufSc in leftSufsScalars {
                if hasSuffixScalars(lfSc, sufSc) && lfSc.count > sufSc.count {
                    leftFrag = scalarTrimWS(scalarsToString(lfSc, 0, lfSc.count - sufSc.count))
                    lfSc = Array(leftFrag.unicodeScalars)
                    changed = true
                }
            }
        }
        changed = true
        while changed {
            changed = false
            let lfLowSc = Array(simpleLower(leftFrag).unicodeScalars)
            for fSc in trailingFillersScalars {
                if hasSuffixScalars(lfLowSc, fSc) && lfSc.count > fSc.count + 1 {
                    leftFrag = scalarTrimWS(scalarsToString(lfSc, 0, lfSc.count - fSc.count))
                    lfSc = Array(leftFrag.unicodeScalars)
                    changed = true
                    break
                }
            }
        }
        if leftFrag.isEmpty { continue }

        if asciiContains(leftFrag, " ") {
            let toks = splitWS(leftFrag)
            var kept: [String] = []
            for tok in toks.reversed() {
                let tl = simpleLower(tok)
                if (tl == "of" || tl == "and" || tl == "&") && !kept.isEmpty { kept.append(tok); continue }
                if tl == "bank" && !kept.isEmpty && simpleLower(kept[kept.count - 1]) == "of" { kept.append(tok); continue }
                if providerStopWords.contains(tl) { break }
                let allAscii = tok.unicodeScalars.allSatisfy { $0.value < 128 }
                if allAscii {
                    let c0 = tok.utf8.first ?? 0
                    let hasDig = tok.utf8.contains { $0 >= 48 && $0 <= 57 }
                    if !(c0 >= 65 && c0 <= 90) && knownLowerCasing[tl] == nil && !hasDig {
                        if !kept.isEmpty { break }
                        continue
                    }
                }
                kept.append(tok)
                if kept.count >= 3 { break }
            }
            if !kept.isEmpty, let cleaned = cleanProviderCandidate(kept.reversed().joined(separator: " "), winner.code) {
                return cleaned
            }
        } else if let cleaned = cleanProviderCandidate(leftFrag, winner.code) {
            return cleaned
        }
    }

    // 5.5 Action-object brand extraction
    let secLSc = Array(simpleLower(section).unicodeScalars)
    for actSc in actEnScalars {
        let idxA = indexOfScalars(secLSc, actSc)
        if idxA >= 0 {
            var endR = secSc.count
            for k in (idxA + actSc.count)..<secSc.count { if enStopSet.contains(secSc[k].value) { endR = k; break } }
            let rest = scalarTrimWS(scalarsToString(secSc, idxA + actSc.count, endR))
            if let cleaned = cleanProviderCandidate(rest, winner.code) { return cleaned }
        }
    }
    for actSc in actZhScalars {
        let idxZ = indexOfScalars(secSc, actSc)
        if idxZ >= 0 {
            var endR = secSc.count
            for k in (idxZ + actSc.count)..<secSc.count { if zhStopSet.contains(secSc[k].value) { endR = k; break } }
            let rest = scalarTrimWS(scalarsToString(secSc, idxZ + actSc.count, endR))
            if let cleaned = cleanProviderCandidate(rest, winner.code) { return cleaned }
        }
    }

    // 6. Brand prefix on candidate
    if let bp = winner.brandPrefix { return bp }
    return nil
}

private func sliceCanonStr(_ doc: CanonDoc, _ s: Int, _ e: Int) -> String {
    var sv = String.UnicodeScalarView(); sv.reserveCapacity(max(0, e - s))
    for k in s..<e { if let u = Unicode.Scalar(doc.cps[k]) { sv.append(u) } }
    return String(sv)
}

private func isExpiryClauseBreak(_ doc: CanonDoc, _ pos: Int) -> Bool {
    let cc = doc.classes[pos]
    if cc == ModelConstants.ccNewline || cc == ModelConstants.ccClauseHard { return true }
    if doc.cps[pos] == 46 {
        if pos + 1 >= doc.cps.count { return true }
        switch doc.cps[pos + 1] {
        case 32, 0x0A, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F: return true
        default: break
        }
    }
    return false
}

func extractExpiresIn(_ doc: CanonDoc, hits: [LexiconHit]) -> Int? {
    let unitHits = hits.filter { $0.catId == ModelConstants.catUnitTime }
    let expiryHits = hits.filter { $0.catId == ModelConstants.catExpiry }
    if unitHits.isEmpty { return nil }

    let n = doc.cps.count
    var bestTier = 99
    var bestDist = 999_999
    var bestPos = 999_999
    var bestSecs: Int? = nil

    for uh in unitHits {
        let unitStr = sliceCanonStr(doc, uh.startCp, uh.endCp)
        guard let mult = unitSeconds[unitStr] else { continue }

        var cStart = uh.startCp
        while cStart > 0 && !isExpiryClauseBreak(doc, cStart - 1) { cStart -= 1 }
        var cEnd = uh.endCp
        while cEnd < n && !isExpiryClauseBreak(doc, cEnd) { cEnd += 1 }
        let clauseBytes = Array(sliceCanonStr(doc, cStart, cEnd).utf8)
        var isCooldown = false
        for cue in cooldownCuesBytes { if bytesContains(clauseBytes, cue) { isCooldown = true; break } }
        if isCooldown { continue }

        var candTier = 99
        var candDist = 999_999
        for eh in expiryHits {
            let inClause = eh.startCp >= cStart && eh.endCp <= cEnd
            let nonOverlap = eh.endCp <= uh.startCp || eh.startCp >= uh.endCp
            if inClause && nonOverlap {
                let d = eh.endCp <= uh.startCp ? (uh.startCp - eh.endCp) : (eh.startCp - uh.endCp)
                if 0 < candTier || (candTier == 0 && d < candDist) { candTier = 0; candDist = d }
            } else if inClause {
                if 2 < candTier { candTier = 2; candDist = 0 }
            } else {
                let ad = abs(eh.startCp - uh.startCp)
                if ad <= 36 && (3 < candTier || (candTier == 3 && ad < candDist)) { candTier = 3; candDist = ad }
            }
        }
        if (unitStr == "分内" || unitStr == "分內") && 1 < candTier { candTier = 1; candDist = 0 }
        if candTier >= 99 { continue }

        var p = uh.startCp
        while p > 0 && doc.classes[p - 1] == ModelConstants.ccSpace { p -= 1 }
        if p <= 0 { continue }
        var secs: Int? = nil
        if mult == 3600 && doc.cps[p - 1] == 0x534A {
            secs = 1800
        } else if doc.classes[p - 1] == ModelConstants.ccDigit {
            let dEnd = p
            var dStart = dEnd
            while dStart > 0 && doc.classes[dStart - 1] == ModelConstants.ccDigit { dStart -= 1 }
            if dEnd - dStart >= 1 && dEnd - dStart <= 4 {
                if let val = Int(sliceCanonStr(doc, dStart, dEnd)) {
                    let vSecs = val * mult
                    if vSecs >= 10 && vSecs <= 86400 { secs = vSecs }
                }
            }
        }
        if secs == nil {
            for wlen in [7, 6, 5, 4, 3, 2, 1] {
                let ws = p - wlen
                if ws >= 0 {
                    let word = sliceCanonStr(doc, ws, p)
                    if let wv = writtenNumbers[word] {
                        let vSecs = wv * mult
                        if vSecs >= 10 && vSecs <= 86400 { secs = vSecs; break }
                    }
                }
            }
        }
        guard let foundSecs = secs else { continue }
        if candTier < bestTier ||
            (candTier == bestTier && candDist < bestDist) ||
            (candTier == bestTier && candDist == bestDist && uh.startCp < bestPos) {
            bestTier = candTier
            bestDist = candDist
            bestPos = uh.startCp
            bestSecs = foundSecs
        }
    }
    return bestSecs
}

func extractIntent(_ doc: CanonDoc, hits: [LexiconHit]) -> String? {
    if hits.contains(where: { $0.catId == ModelConstants.catChangeContact }) { return "bind" }
    let tb = Array(sliceCanonStr(doc, 0, doc.cps.count).utf8)
    for kw in intentResetBytes { if bytesContains(tb, kw) { return "reset_password" } }
    for kw in intentPayBytes { if bytesContains(tb, kw) { return "payment" } }
    for kw in intentRegBytes { if bytesContains(tb, kw) { return "register" } }
    for kw in intentBindBytes { if bytesContains(tb, kw) { return "bind" } }
    for kw in intentLoginBytes { if bytesContains(tb, kw) { return "login" } }
    if hits.contains(where: { $0.catId == ModelConstants.catStrongLabel }) { return "verify" }
    return nil
}
