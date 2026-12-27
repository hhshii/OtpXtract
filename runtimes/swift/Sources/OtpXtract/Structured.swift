// Zero-Foundation structured extractors over CanonView: provider, domain, expiresIn, intent.

private let bracketPairs: [Unicode.Scalar: Unicode.Scalar] = ["【": "】", "〖": "〗", "[": "]", "『": "』", "「": "」", "〈": "〉", "《": "》", "［": "］"]
private let trailingBrackets: [Unicode.Scalar: Unicode.Scalar] = ["】": "【", "］": "［", "〗": "〖", "]": "[", "』": "『", "」": "「"]
private let carrierNoise: Set<String> = Set("web발신|국외발신|국제발신|광고|성인|sms|notice|alert|info|notification|reminder|warning|通知|提醒|系统通知|系統通知|短信|簡訊|公告|安全提醒|温馨提示|溫馨提示|安全验证|安全驗證|登录保护|登入保護|个人信息保护|身份验证|身份驗證|身份认证|身份認證|境外短信|国际短信|國際簡訊|海外短信|广告|廣告|sms alert|security alert|otp|code|verification|verification code|验证码|驗證碼|认证码|認證碼|校验码|校驗碼".split(separator: "|").map(String.init))
private let providerStopWords: Set<String> = Set("your the this that a an my our new one account login log-in sign-in signin verification verify security confirmation confirm authentication auth access one-time onetime temporary temp single-use 2fa mfa sms text message email phone mobile device app service code passcode password otp pin token id api use enter type input is are was for from with to in on at of est votre le la un une pour de ist ihr dein der die das fur von lautet es tu su el para del e seu do da o il tuo suo di per ваш твои твой код для от twoj twój uw je anda kode please here never not share valid expires sent requested following don't dont vas váš din ditt dit jouw ihre sizin vérification verificacion 请勿向任何人透露 请勿向任何人透露您 向任何人透露 透露您 透露 pickup delivery reservation collection postal discount promo zip coupon order ref reference transaction warning alert note notice reminder dear card bank payment request recovery reset activation two-factor pass 口令 通行证 通行證 手机号码 信息 短信通知 提示 一次性密码 用户 用戶 支付 交易 本次登录 新的 业务 業務 访客 訪客 会员 會員 为您 為您 是您 您在 您本次 登录时 登入時 登录验证 登入驗證 激活 啟用 另一个 另一個 이메일 수신된 您的 你的 本次 当前 當前 本机 本機 短信 簡訊 手机 手機 位数 6位数 账号 帐号 账户 帳戶 登录 登入 登錄 注册 註冊 安全 动态 動態 绑定 綁定 一次性 验证码 驗證碼 校验码 校驗碼 动态码 動態碼 确认码 確認碼 请勿 請勿 认证码 認證碼 动态口令 動態口令 绑定手机 アカウント あなた ログイン 認証 確認 セキュリティ ワンタイム 본인 인증 로그인 보안 확인 일회용 الخاص بك שלך आपका คุณ ของ".split(separator: " ").map(String.init))
private let trailingFillersScalars: [[Unicode.Scalar]] = " account| id| api| app| service| online| banking| security|账号|帐号|账户|帐户|帳戶|帳號|アカウント|계정".split(separator: "|").map { Array($0.unicodeScalars) }
private let twoPartTLDs: Set<String> = Set("co.jp ne.jp or.jp co.uk org.uk com.cn net.cn org.cn com.hk com.tw com.au com.br com.sg com.my co.kr co.in com.mx com.tr co.nz co.id com.ar com.sa co.za com.vn".split(separator: " ").map(String.init))
private let knownLowerCasing: [String: String] = Dictionary(uniqueKeysWithValues: "GitHub GitLab Google Apple OpenAI ChatGPT PayPal eBay YouTube LinkedIn WhatsApp TikTok WeChat AWS QQ X".split(separator: " ").map { (String($0).lowercased(), String($0)) })

private let unitSeconds: [String: Int] = {
    var d: [String: Int] = [:]
    for (m, s) in [
        (1, "second seconds sec secs s 秒 秒钟 秒鐘 秒間 초 saniye sekunden segundos secondi секунд detik giay วินาที ثانية"),
        (60, "minute minutes min mins 分 分钟 分鐘 分内 分內 分間 분 분간 dakika minuten minutos minuti минут минуты минуту menit phut นาที دقائق دقيقة دقیقه דקות"),
        (3600, "hour hours hr hrs 小时 小時 時間 시간 stunde stunden heures horas ore часа часов"),
    ] { for w in s.split(separator: " ") { d[String(w)] = m } }
    return d
}()
private let writtenNumbers: [String: Int] = [
    "一": 1, "两": 2, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
    "十五": 15, "二十": 20, "三十": 30, "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15, "thirty": 30,
]
private let trimLSet: Set<UInt32> = Set(" \t:：-—·•.,;\"'()[]【】「」『』<>".unicodeScalars.map(\.value))
private let trimRSet: Set<UInt32> = Set(" \t:：-—·•.,;\"'()[]【】「」『』<>的の의".unicodeScalars.map(\.value))
private let endBracketTrimSet: Set<UInt32> = Set(" \t\r\n\u{00A0}\u{3000}。.!！?？".unicodeScalars.map(\.value))
private let cooldownCuesBytes: [[UInt8]] = "重复获取|重新获取|再次获取|重新发送|再次发送|重发|请勿重复|勿重复|重複獲取|重新獲取|再次獲取|重新發送|再次發送|重發|請勿重複|勿重複|稍后再试|后再试|重试|频繁|稍後再試|後再試|重試|頻繁|resend|retry|try again|request another|request a new|send again|再送信|再取得|재전송|재발송|다시 요청".split(separator: "|").map { Array($0.utf8) }
private let prepWordsList: [(String, Int)] = "for logging in to |for signing in to |for login to |for sign in to |to log in to |to sign in to |to log into |to verify your |for your |for |from |of |pour |para |per |fur |für |do |da |di |de |dla |для |от |cua |của |untuk |الخاص بك من |الخاصة بك من |من ".split(separator: "|").map { (String($0), $0.unicodeScalars.count) }
private let copulaStopSet: Set<String> = Set("is was are est ist es e è é to la là adalah هو है".split(separator: " ").map(String.init))
private let afterStopCharsSet: Set<UInt32> = Set("\n。，,;；!！?？:".unicodeScalars.map(\.value))
private let leftSepValsSet: Set<UInt32> = Set("\n。，,、:：;；（(【[】]）)".unicodeScalars.map(\.value))
private let leftPrefsList: [(String, Int)] = "为您的|為您的|是您的|您的|你的|为|為|是|正在登录|正在登入|欢迎登录|はあなたの|あなたの".split(separator: "|").map { (String($0), $0.unicodeScalars.count) }
private let leftSufsScalars: [[Unicode.Scalar]] = "'s|’s|的|の|의|登录|登入|登錄|短信|簡訊|支付|注册|註冊|账号|帳號|动态|動態|安全|身份|一次性|验证|驗證|认证|認證|校验|校驗".split(separator: "|").map { Array($0.unicodeScalars) }
private let enStopSet: Set<UInt32> = Set("\n.,;!?:".unicodeScalars.map(\.value))
private let zhStopSet: Set<UInt32> = Set("\n，,、。：: ".unicodeScalars.map(\.value))
private let actEnScalars: [[Unicode.Scalar]] = ["to sign in to ", "to log in to ", "to log into ", "for logging in to ", "for signing in to "].map { Array($0.unicodeScalars) }
private let actZhScalars: [[Unicode.Scalar]] = ["正在登录", "正在登入", "正在登錄", "欢迎登录", "欢迎使用"].map { Array($0.unicodeScalars) }
private let intentRules: [(String, [[UInt8]])] = [
    ("reset_password", "reset password|reset your password|重置密码|修改密码|找回密码|找回账号|密码重置|account recovery|账户恢复|アカウント復旧".split(separator: "|").map { Array($0.utf8) }),
    ("payment", "payment|transfer|purchase|debit|支付|转账|付款|消费|还款|扣款|交易".split(separator: "|").map { Array($0.utf8) }),
    ("register", "register|sign up|sign-up|signup|activate|activation|注册|開戶|开户|激活".split(separator: "|").map { Array($0.utf8) }),
    ("bind", "绑定|改绑|新号码|bind|link phone|link email".split(separator: "|").map { Array($0.utf8) }),
    ("login", "sign in|sign-in|log in|log-in|login|signin|登录|登入|로그인|ログイン|connexion|anmeldung|inicio de sesion|вход|giris|เข้าสู่ระบบ|تسجيل الدخول".split(separator: "|").map { Array($0.utf8) }),
]

@inline(__always) private func isWS(_ v: UInt32) -> Bool { v == 32 || v == 9 || v == 10 || v == 13 || v == 0xA0 || v == 0x3000 }
private func scalarTrimWS(_ s: String) -> String {
    var v = s.unicodeScalars[...]
    while let f = v.first, isWS(f.value) { v.removeFirst() }
    while let l = v.last, isWS(l.value) { v.removeLast() }
    return String(v)
}
private func scalarsToString(_ sc: [Unicode.Scalar], _ a: Int, _ b: Int) -> String {
    a >= 0 && b >= a && b <= sc.count ? String(String.UnicodeScalarView(sc[a..<b])) : ""
}
private func indexOfScalars(_ hay: [Unicode.Scalar], _ needle: [Unicode.Scalar]) -> Int {
    if needle.isEmpty { return 0 }
    if hay.count < needle.count { return -1 }
    for i in 0...(hay.count - needle.count) {
        var ok = true
        for j in 0..<needle.count where hay[i + j].value != needle[j].value { ok = false; break }
        if ok { return i }
    }
    return -1
}
private func splitWS(_ s: String) -> [String] { s.unicodeScalars.split { isWS($0.value) }.map { String($0) } }

private func foldFullwidthStr(_ s: String) -> String {
    guard s.utf8.contains(0xEF) else { return s }
    var sv = String.UnicodeScalarView()
    for sc in s.unicodeScalars { sv.append((0xFF01...0xFF5E).contains(sc.value) ? Unicode.Scalar(sc.value - 0xFEE0)! : sc) }
    return String(sv)
}

private func simpleLower(_ s: String) -> String {
    var sv = String.UnicodeScalarView()
    for sc in s.unicodeScalars {
        let o = sc.value
        if o >= 0x0300 && o <= 0x036F { continue }
        if (65...90).contains(o) || ((0x00C0...0x00DE).contains(o) && o != 0x00D7) || (0x0410...0x042F).contains(o) { sv.append(Unicode.Scalar(o + 32)!) }
        else { sv.append(sc) }
    }
    return String(sv)
}

private func isBareLatinBrandToken(_ tok: String, _ tl: String) -> Bool {
    let sc = Array(tok.unicodeScalars)
    guard !sc.isEmpty, sc.allSatisfy({ $0.value < 0x0250 }) else { return false }
    let c0 = sc[0].value
    return (65...90).contains(c0) || ((0x00C0...0x00DE).contains(c0) && c0 != 0x00D7) || knownLowerCasing[tl] != nil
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
    let sb = Array(s.utf8), lb = Array(low.utf8)
    if bytesContains(sb, [64]) || bytesContains(sb, [58, 47, 47]) || bytesContains(lb, [119, 119, 119, 46]) { return nil }
    var lowSc = Array(low.unicodeScalars)
    for fSc in trailingFillersScalars where lowSc.suffix(fSc.count).elementsEqual(fSc) && sc.count > fSc.count + 1 {
        s = scalarTrimWS(scalarsToString(sc, 0, sc.count - fSc.count))
        sc = Array(s.unicodeScalars); low = simpleLower(s); lowSc = Array(low.unicodeScalars)
    }
    if sc.isEmpty || sc.count > 32 { return nil }
    if let wc = winningCode, asciiContains(s, wc) { return nil }
    var dRun = 0, hasNonDigit = false
    for u in sc {
        if (48...57).contains(u.value) { dRun += 1; if dRun >= 4 { return nil } }
        else { dRun = 0; if u.value != 32 && u.value != 9 && u.value != 45 && u.value != 95 && u.value != 46 { hasNonDigit = true } }
    }
    if !hasNonDigit || carrierNoise.contains(low) || providerStopWords.contains(low) { return nil }
    let words = splitWS(low)
    if !words.isEmpty && words.allSatisfy({ providerStopWords.contains($0) }) { return nil }
    if let known = knownLowerCasing[low], s == low { return known }
    return s
}

private func domainToProvider(_ host: String) -> String? {
    let parts = host.split(separator: ".").map(String.init)
    if parts.count < 2 { return nil }
    let offset = twoPartTLDs.contains(parts[parts.count - 2] + "." + parts[parts.count - 1]) ? 3 : 2
    if parts.count < offset { return nil }
    let label = parts[parts.count - offset]
    if label == "example" || label == "test" || label == "invalid" || label == "localhost" { return nil }
    if let known = knownLowerCasing[label] { return known }
    guard let first = label.utf8.first else { return nil }
    if (97...122).contains(first) { var b = Array(label.utf8); b[0] = first - 32; return String(decoding: b, as: UTF8.self) }
    return label
}

private func extractFromBrackets(_ section: [Unicode.Scalar], _ winningCode: String) -> String? {
    var pos = 0
    while pos < section.count, let close = bracketPairs[section[pos]] {
        guard let end = section[(pos + 1)..<min(section.count, pos + 41)].firstIndex(of: close), end > pos + 1 else { break }
        if let name = cleanProviderCandidate(scalarsToString(section, pos + 1, end), winningCode) { return name }
        pos = end + 1
        while pos < section.count && (section[pos] == " " || section[pos] == "\t") { pos += 1 }
    }
    var end = section.count
    while end > 0 && endBracketTrimSet.contains(section[end - 1].value) { end -= 1 }
    guard end > 0, let open = trailingBrackets[section[end - 1]],
          let start = section[max(0, end - 32)..<end].lastIndex(of: open) else { return nil }
    return cleanProviderCandidate(scalarsToString(section, start + 1, end - 1), winningCode)
}

private func selectSection(_ doc: CanonView, _ candidates: [Candidate], _ winnerIdx: Int, _ vetoes: UnsafeBufferPointer<UInt32>) -> (Int, Int) {
    let n = doc.count
    if candidates.count <= 1 { return (0, n) }
    let wCand = candidates[winnerIdx]
    var hasNl = false
    for k in 0..<n where doc.classes[k] == ModelConstants.ccNewline { hasNl = true; break }
    var start = 0, end = n
    if winnerIdx > 0 {
        let prevVetoed = !vetoes.isEmpty && vetoes[winnerIdx - 1] != 0
        for k in candidates[winnerIdx - 1].endCp..<wCand.startCp {
            let c = doc.cps[k]
            if doc.classes[k] == ModelConstants.ccNewline || (!hasNl && !prevVetoed && (c == 0x3002 || c == 33 || c == 63 || c == 59 || c == 46)) { start = k + 1; break }
        }
    }
    if winnerIdx + 1 < candidates.count {
        let nextVetoed = !vetoes.isEmpty && vetoes[winnerIdx + 1] != 0
        for k in stride(from: candidates[winnerIdx + 1].startCp - 1, through: wCand.endCp, by: -1) {
            let c = doc.cps[k]
            if doc.classes[k] == ModelConstants.ccNewline || (!hasNl && !nextVetoed && (c == 0x3002 || c == 33 || c == 63 || c == 59 || c == 46)) { end = k; break }
        }
    }
    return (start, end)
}

func extractDomain(_ webMatches: [WebOtpMatch], winningCode: String) -> String? {
    var domain: String?
    for match in webMatches where match.code == winningCode {
        if let d = domain, d != match.domain { return nil }
        domain = match.domain
    }
    return domain
}

func extractProvider(
    _ doc: CanonView, candidates: [Candidate], winnerIdx: Int,
    hits: [LexiconHit], webMatches: [WebOtpMatch], vetoes: UnsafeBufferPointer<UInt32>
) -> String? {
    if doc.count == 0 { return nil }
    let winner = candidates[winnerIdx]
    var (secS, secE) = selectSection(doc, candidates, winnerIdx, vetoes)
    if secS >= secE { secS = 0; secE = doc.count }
    let srcU8S = Int(doc.u8Start[secS]), srcU8E = doc.utf8End(secE)
    let srcScalarS = Int(doc.srcStart[secS])
    var section = scalarTrimWS(doc.sliceUtf8(srcU8S, srcU8E))
    if section.hasPrefix("<#>") { section = scalarTrimWS(String(section.unicodeScalars.dropFirst(3))) }

    let secSc = Array(section.unicodeScalars)
    if let br = extractFromBrackets(secSc, winner.code) { return br }
    if let dom = extractDomain(webMatches, winningCode: winner.code), let db = domainToProvider(dom) { return db }

    let s32 = Int32(secS), e32 = Int32(secE)
    var labelHits = hits.filter { $0.catId == UInt8(ModelConstants.catStrongLabel) && $0.startCp >= s32 && $0.endCp <= e32 }
    var short: [LexiconHit] = []
    var remaining = labelHits.count, earliest = e32
    for h in hits.reversed() where h.catId == UInt8(ModelConstants.catShortLabel) && h.startCp >= s32 && h.endCp <= e32 {
        while remaining > 0 && labelHits[remaining - 1].endCp >= h.endCp { remaining -= 1; earliest = min(earliest, labelHits[remaining].startCp) }
        if h.startCp < earliest { short.append(h) }
    }
    labelHits.sort { $0.endCp - $0.startCp > $1.endCp - $1.startCp }
    labelHits.append(contentsOf: short.reversed())

    for sepVal: UInt32 in [58, 0xFF1A] {
        if let cIdx = secSc.prefix(25).firstIndex(where: { $0.value == sepVal }), cIdx >= 1 && cIdx <= 24 {
            let head = scalarsToString(secSc, 0, cIdx)
            if !asciiContains(head, "\n") && !asciiContains(head, "。") && !asciiContains(head, ",") && !asciiContains(head, "，") &&
                !labelHits.contains(where: { Int(doc.srcStart[Int($0.startCp)]) < srcScalarS + cIdx }) {
                if let cleaned = cleanProviderCandidate(head, winner.code) { return cleaned }
            }
        }
    }

    // Lazily materialize section source scalars only if bracket/domain/header didn't match.
    let rawSection = String(decoding: doc.sourceUtf8[srcU8S..<srcU8E], as: UTF8.self)
    let srcScalars = Array(rawSection.unicodeScalars)
    let srcCount = srcScalars.count

    func brandAfter(_ absSrcOffset: Int, _ allowBare: Bool) -> String? {
        let off = absSrcOffset - srcScalarS
        guard off >= 0 && off < srcCount else { return nil }
        let endLim = min(srcCount, off + 48)
        var fragEnd = endLim
        for k in off..<endLim where afterStopCharsSet.contains(srcScalars[k].value) { fragEnd = k; break }
        let hasWs = off < fragEnd && (srcScalars[off].value == 32 || srcScalars[off].value == 9 || srcScalars[off].value == 0xA0)
        var lead = off
        while lead < fragEnd && isWS(srcScalars[lead].value) { lead += 1 }
        if lead >= fragEnd { return nil }
        let fragTrim = scalarsToString(srcScalars, lead, fragEnd), fragL = simpleLower(fragTrim)
        var matchedLen = 0
        for (pw, pwLen) in prepWordsList where fragL.hasPrefix(pw) { matchedLen = pwLen; break }
        let rest: String; var isBare = false
        if matchedLen > 0 { rest = scalarTrimWS(String(fragTrim.unicodeScalars.dropFirst(matchedLen))) }
        else if allowBare && hasWs { rest = scalarTrimWS(fragTrim); isBare = true }
        else { return nil }
        var picked: [String] = []
        for tok in splitWS(rest).prefix(4) {
            var tSc = Array(tok.unicodeScalars)
            while tSc.last == "." || tSc.last == "," { tSc.removeLast() }
            let tokTrim = scalarsToString(tSc, 0, tSc.count)
            if tokTrim.isEmpty { break }
            let tl = simpleLower(tokTrim)
            if copulaStopSet.contains(tl) || providerStopWords.contains(tl) { break }
            var hasD = false, hasL = false
            for u in tok.unicodeScalars {
                if (48...57).contains(u.value) { hasD = true }
                else if (65...90).contains(u.value) || (97...122).contains(u.value) { hasL = true }
            }
            if hasD && !hasL { break }
            if (tl == "of" || tl == "and" || tl == "&" || tl == "de" || tl == "du") && !picked.isEmpty { picked.append(tok); continue }
            if isBare && !isBareLatinBrandToken(tokTrim, tl) { break }
            picked.append(tokTrim)
        }
        return picked.isEmpty ? nil : cleanProviderCandidate(picked.joined(separator: " "), winner.code)
    }

    for lh in labelHits { if let b = brandAfter(doc.sourceEnd(Int(lh.endCp)), true) { return b } }
    if let b = brandAfter(winner.srcEnd, false) { return b }

    for lh in labelHits {
        let lsRel = Int(doc.srcStart[Int(lh.startCp)]) - srcScalarS
        let sliceS = max(0, lsRel - 40)
        if sliceS >= lsRel { continue }
        var cutStart = sliceS
        for k in sliceS..<lsRel where leftSepValsSet.contains(srcScalars[k].value) { cutStart = k + 1 }
        var lf = scalarTrimWS(scalarsToString(srcScalars, cutStart, lsRel))
        let fSc = Array(lf.unicodeScalars)
        var dP = 0
        while dP < fSc.count && ((48...57).contains(fSc[dP].value) || fSc[dP].value == 32 || fSc[dP].value == 45) { dP += 1 }
        if dP > 0 { lf = scalarTrimWS(scalarsToString(fSc, dP, fSc.count)) }
        if lf.isEmpty { continue }
        var changed = true
        while changed {
            changed = false
            for (pref, pLen) in leftPrefsList where lf.hasPrefix(pref) { lf = scalarTrimWS(String(lf.unicodeScalars.dropFirst(pLen))); changed = true }
        }
        changed = true; var lfSc = Array(lf.unicodeScalars)
        while changed {
            changed = false
            for suf in leftSufsScalars where lfSc.suffix(suf.count).elementsEqual(suf) && lfSc.count > suf.count {
                lf = scalarTrimWS(scalarsToString(lfSc, 0, lfSc.count - suf.count)); lfSc = Array(lf.unicodeScalars); changed = true
            }
        }
        changed = true
        while changed {
            changed = false; let lowSc = Array(simpleLower(lf).unicodeScalars)
            for fSc in trailingFillersScalars where lowSc.suffix(fSc.count).elementsEqual(fSc) && lfSc.count > fSc.count + 1 {
                lf = scalarTrimWS(scalarsToString(lfSc, 0, lfSc.count - fSc.count)); lfSc = Array(lf.unicodeScalars); changed = true; break
            }
        }
        if lf.isEmpty { continue }
        if asciiContains(lf, " ") {
            var kept: [String] = []
            for tok in splitWS(lf).reversed() {
                let tl = simpleLower(tok)
                if (tl == "of" || tl == "and" || tl == "&") && !kept.isEmpty { kept.append(tok); continue }
                if tl == "bank" && !kept.isEmpty && simpleLower(kept[kept.count - 1]) == "of" { kept.append(tok); continue }
                if providerStopWords.contains(tl) { break }
                if tok.unicodeScalars.allSatisfy({ $0.value < 128 }) {
                    let c0 = tok.utf8.first ?? 0, hasDig = tok.utf8.contains { $0 >= 48 && $0 <= 57 }
                    if !(65...90).contains(c0) && knownLowerCasing[tl] == nil && !hasDig { if !kept.isEmpty { break }; continue }
                }
                kept.append(tok)
                if kept.count >= 3 { break }
            }
            if !kept.isEmpty, let cleaned = cleanProviderCandidate(kept.reversed().joined(separator: " "), winner.code) { return cleaned }
        } else if let cleaned = cleanProviderCandidate(lf, winner.code) { return cleaned }
    }

    let secLSc = Array(simpleLower(section).unicodeScalars)
    for (acts, hay, stops) in [(actEnScalars, secLSc, enStopSet), (actZhScalars, secSc, zhStopSet)] {
        for actSc in acts {
            let idxA = indexOfScalars(hay, actSc)
            if idxA >= 0 {
                var endR = secSc.count
                for k in (idxA + actSc.count)..<secSc.count where stops.contains(secSc[k].value) { endR = k; break }
                if let cleaned = cleanProviderCandidate(scalarTrimWS(scalarsToString(secSc, idxA + actSc.count, endR)), winner.code) { return cleaned }
            }
        }
    }
    return winner.brandPrefix
}

private func sliceCanonStr(_ doc: CanonView, _ s: Int, _ e: Int) -> String {
    var sv = String.UnicodeScalarView(); sv.reserveCapacity(max(0, e - s))
    for k in s..<e { if let u = Unicode.Scalar(doc.cps[k]) { sv.append(u) } }
    return String(sv)
}

private func isExpiryClauseBreak(_ doc: CanonView, _ pos: Int) -> Bool {
    let cc = doc.classes[pos]
    if cc == ModelConstants.ccNewline || cc == ModelConstants.ccClauseHard { return true }
    if doc.cps[pos] == 46 {
        if pos + 1 >= doc.count { return true }
        switch doc.cps[pos + 1] {
        case 32, 10, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F: return true
        default: break
        }
    }
    return false
}

private func durationSeconds(_ doc: CanonView, _ start: Int, _ multiplier: Int) -> Int? {
    var end = start
    while end > 0 && doc.classes[end - 1] == ModelConstants.ccSpace { end -= 1 }
    guard end > 0 else { return nil }
    if multiplier == 3600 && doc.cps[end - 1] == 0x534A { return 1800 }
    if doc.classes[end - 1] == ModelConstants.ccDigit {
        var pos = end
        while pos > 0 && doc.classes[pos - 1] == ModelConstants.ccDigit { pos -= 1; if end - pos > 4 { return nil } }
        guard let value = Int(sliceCanonStr(doc, pos, end)) else { return nil }
        let seconds = value * multiplier
        return (10...86400).contains(seconds) ? seconds : nil
    }
    for pos in max(0, end - 7)..<end {
        if let value = writtenNumbers[sliceCanonStr(doc, pos, end)] {
            let seconds = value * multiplier
            if (10...86400).contains(seconds) { return seconds }
        }
    }
    return nil
}

func extractExpiresIn(_ doc: CanonView, hits: [LexiconHit], hitMask: UInt32) -> Int? {
    guard (hitMask & (1 << ModelConstants.catUnitTime)) != 0 else { return nil }
    let cues = hits.filter { $0.catId == UInt8(ModelConstants.catExpiry) }
    let span = hits.reduce(0) { max($0, Int($1.endCp - $1.startCp)) }
    var clauseStart = 0, clauseEnd = 0, first = 0, previous = 0, cooldown = false
    var best = (99, 0, 0), result: Int?

    for unit in hits where unit.catId == UInt8(ModelConstants.catUnitTime) {
        let start = Int(unit.startCp), end = Int(unit.endCp)
        let name = sliceCanonStr(doc, start, end)
        let implicit = name == "分内" || name == "分內"
        guard implicit || !cues.isEmpty, let mult = unitSeconds[name], let seconds = durationSeconds(doc, start, mult) else { continue }
        if start < clauseStart || end > clauseEnd {
            clauseStart = start; clauseEnd = end
            while clauseStart > 0 && !isExpiryClauseBreak(doc, clauseStart - 1) { clauseStart -= 1 }
            while clauseEnd < doc.count && !isExpiryClauseBreak(doc, clauseEnd) { clauseEnd += 1 }
            let clause = Array(sliceCanonStr(doc, clauseStart, clauseEnd).utf8)
            cooldown = cooldownCuesBytes.contains { bytesContains(clause, $0) }
        }
        if cooldown { continue }
        while first < cues.count && Int(cues[first].endCp) < end - span - 36 {
            if Int(cues[first].startCp) >= clauseStart { previous = Int(cues[first].endCp) }
            first += 1
        }
        var rank = previous > clauseStart ? (0, start - previous) : (implicit ? 1 : 99, 0)
        var limit = max(clauseEnd, start + 36 + span)
        for cue in cues[first...] {
            let cs = Int(cue.startCp), ce = Int(cue.endCp)
            if ce > limit { break }
            if cs >= clauseStart && ce <= clauseEnd {
                let d = max(start - ce, cs - end)
                if d >= 0 { if (0, d) < rank { rank = (0, d) }; limit = min(clauseEnd, end + rank.1 + span) }
                else if rank.0 > 2 { rank = (2, 0) }
            } else {
                let d = abs(cs - start)
                if d <= 36 && (3, d) < rank { rank = (3, d) }
            }
        }
        if (rank.0, rank.1, start) < best { best = (rank.0, rank.1, start); result = seconds }
    }
    return result
}

func extractIntent(_ doc: CanonView, hits: [LexiconHit], hitMask: UInt32) -> String? {
    if (hitMask & (1 << ModelConstants.catChangeContact)) != 0 { return "bind" }
    let tb = Array(sliceCanonStr(doc, 0, doc.count).utf8)
    for (intent, kws) in intentRules {
        for kw in kws { if bytesContains(tb, kw) { return intent } }
    }
    return (hitMask & (1 << ModelConstants.catStrongLabel)) != 0 ? "verify" : nil
}
