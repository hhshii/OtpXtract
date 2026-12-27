"""Zero-regex structured metadata extractors: provider, domain, expiresIn (seconds), intent."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .canon import CanonDoc
from .model import CAT_CHANGE_CONTACT, CAT_EXPIRY, CAT_SHORT_LABEL, CAT_STRONG_LABEL, CAT_UNIT_TIME, CC_CLAUSE_HARD, CC_DIGIT, CC_NEWLINE, CC_SPACE
from .scanner import Candidate, LexiconHit, WebOtpMatch

_BRACKET_PAIRS = (("【", "】"), ("〖", "〗"), ("[", "]"), ("『", "』"), ("「", "」"), ("〈", "〉"), ("《", "》"), ("［", "］"))
_END_BRACKET_PAIRS = (("【", "】"), ("［", "］"), ("〖", "〗"), ("[", "]"), ("『", "』"), ("「", "」"))
_END_BRACKET_TRIM = " \t\r\n\u00a0\u3000。.!！?？"
_TRIM_CHARS = " \t:：-—·•.,;\"'()[]【】「」『』<>"

_CARRIER_NOISE = frozenset(
    "web발신|국외발신|국제발신|광고|성인|sms|notice|alert|info|notification|reminder|warning|通知|提醒|系统通知|系統通知|短信|簡訊|公告|安全提醒|温馨提示|溫馨提示|安全验证|安全驗證|登录保护|登入保護|个人信息保护|身份验证|身份驗證|身份认证|身份認證|境外短信|国际短信|國際簡訊|海外短信|广告|廣告|sms alert|security alert|otp|code|verification|verification code|验证码|驗證碼|认证码|認證碼|校验码|校驗碼".split("|")
)
_PROVIDER_STOP_WORDS = frozenset(
    "your the this that a an my our new one account login log-in sign-in signin verification verify security confirmation confirm authentication auth access one-time onetime temporary temp single-use 2fa mfa sms text message email phone mobile device app service code passcode password otp pin token id api use enter type input is are was for from with to in on at of est votre le la un une pour de ist ihr dein der die das fur von lautet es tu su el para del e seu do da o il tuo suo di per ваш твои твой код для от twoj twój uw je anda kode please here never not share valid expires sent requested following don't dont vas váš din ditt dit jouw ihre sizin vérification verificacion 请勿向任何人透露 请勿向任何人透露您 向任何人透露 透露您 透露 pickup delivery reservation collection postal discount promo zip coupon order ref reference transaction warning alert note notice reminder dear card bank payment request recovery reset activation two-factor pass 口令 通行证 通行證 手机号码 信息 短信通知 提示 一次性密码 用户 用戶 支付 交易 本次登录 新的 业务 業務 访客 訪客 会员 會員 为您 為您 是您 您在 您本次 登录时 登入時 登录验证 登入驗證 激活 啟用 另一个 另一個 이메일 수신된 您的 你的 本次 当前 當前 本机 本機 短信 簡訊 手机 手機 位数 6位数 账号 帐号 账户 帳戶 登录 登入 登錄 注册 註冊 安全 动态 動態 绑定 綁定 一次性 验证码 驗證碼 校验码 校驗碼 动态码 動態碼 确认码 確認碼 请勿 請勿 认证码 認證碼 动态口令 動態口令 绑定手机 アカウント あなた ログイン 認証 確認 セキュリティ ワンタイム 본인 인증 로그인 보안 확인 일회용 الخاص بك שלך आपका คุณ ของ".split()
)
_TRAILING_FILLERS = tuple(" account| id| api| app| service| online| banking| security|账号|帐号|账户|帐户|帳戶|帳號|アカウント|계정".split("|"))
_TWO_PART_TLDS = frozenset("co.jp ne.jp or.jp co.uk org.uk com.cn net.cn org.cn com.hk com.tw com.au com.br com.sg com.my co.kr co.in com.mx com.tr co.nz co.id com.ar com.sa co.za com.vn".split())
_KNOWN_LOWER_CASING = {v.lower(): v for v in "GitHub GitLab Google Apple OpenAI ChatGPT PayPal eBay YouTube LinkedIn WhatsApp TikTok WeChat AWS QQ X".split()}
_UNIT_SECONDS: Dict[str, int] = {
    **dict.fromkeys("second seconds sec secs s 秒 秒钟 秒鐘 秒間 초 saniye sekunden segundos secondi секунд detik giay วินาที ثانية".split(), 1),
    **dict.fromkeys("minute minutes min mins 分 分钟 分鐘 分内 分內 分間 분 분간 dakika minuten minutos minuti минут минуты минуту menit phut นาที دقائق دقيقة دقیقه דקות".split(), 60),
    **dict.fromkeys("hour hours hr hrs 小时 小時 時間 시간 stunde stunden heures horas ore часа часов".split(), 3600),
}
_WRITTEN_NUMBERS = {
    "一": 1, "两": 2, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
    "十五": 15, "二十": 20, "三十": 30, "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15, "thirty": 30,
}
_COOLDOWN_CUES = tuple("重复获取|重新获取|再次获取|重新发送|再次发送|重发|请勿重复|勿重复|重複獲取|重新獲取|再次獲取|重新發送|再次發送|重發|請勿重複|勿重複|稍后再试|后再试|重试|频繁|稍後再試|後再試|重試|頻繁|resend|retry|try again|request another|request a new|send again|再送信|再取得|재전송|재발송|다시 요청".split("|"))
_PREP_WORDS = (
    "for logging in to ", "for signing in to ", "for login to ", "for sign in to ",
    "to log in to ", "to sign in to ", "to log into ", "to verify your ",
    "for your ", "for ", "from ", "of ", "pour ", "para ", "per ", "fur ", "für ",
    "do ", "da ", "di ", "de ", "dla ", "для ", "от ", "cua ", "của ", "untuk ",
    "الخاص بك من ", "الخاصة بك من ", "من ",
)
_COPULA_STOP = frozenset("is was are est ist es e è é to la là adalah هو है".split())
_LEFT_PREFS = tuple("为您的|為您的|是您的|您的|你的|为|為|是|正在登录|正在登入|欢迎登录|はあなたの|あなたの".split("|"))
_LEFT_SUFS = tuple("'s|’s|的|の|의|登录|登入|登錄|短信|簡訊|支付|注册|註冊|账号|帳號|动态|動態|安全|身份|一次性|验证|驗證|认证|認證|校验|校驗".split("|"))
_INTENT_RULES = (
    ("reset_password", tuple("reset password|reset your password|重置密码|修改密码|找回密码|找回账号|密码重置|account recovery|账户恢复|アカウント復旧".split("|"))),
    ("payment", tuple("payment|transfer|purchase|debit|支付|转账|付款|消费|还款|扣款|交易".split("|"))),
    ("register", tuple("register|sign up|sign-up|signup|activate|activation|注册|開戶|开户|激活".split("|"))),
    ("bind", tuple("绑定|改绑|新号码|bind|link phone|link email".split("|"))),
    ("login", tuple("sign in|sign-in|log in|log-in|login|signin|登录|登入|로그인|ログイン|connexion|anmeldung|inicio de sesion|вход|giris|เข้าสู่ระบบ|تسجيل الدخول".split("|"))),
)

_FULLWIDTH = {cp: cp - 0xFEE0 for cp in range(0xFF01, 0xFF5F)}
_LOWER = {cp: cp + 32 for s, e in ((65, 90), (0xC0, 0xD6), (0xD8, 0xDE), (0x410, 0x42F)) for cp in range(s, e + 1)}
_LOWER.update(dict.fromkeys(range(0x300, 0x370)))


def _simple_lower(s: str) -> str:
    return s.translate(_LOWER)


def _canon_str(doc: CanonDoc) -> str:
    return doc.cps.decode("ascii") if isinstance(doc.cps, bytes) else "".join(map(chr, doc.cps))


def _is_bare_latin_brand_token(tok: str, tl: str) -> bool:
    if not tok or any(ord(ch) >= 0x0250 for ch in tok):
        return False
    c0 = ord(tok[0])
    return (65 <= c0 <= 90) or (0x00C0 <= c0 <= 0x00DE and c0 != 0x00D7) or (tl in _KNOWN_LOWER_CASING)


def _clean_provider_candidate(raw: str, winning_code: Optional[str]) -> Optional[str]:
    s = raw.translate(_FULLWIDTH).strip().lstrip(_TRIM_CHARS).rstrip(_TRIM_CHARS + "的の의").strip()
    if not s or len(s) > 36:
        return None
    low = _simple_lower(s)
    if "@" in s or "://" in s or "www." in low:
        return None
    for f in _TRAILING_FILLERS:
        if low.endswith(f) and len(s) > len(f) + 1:
            s = s[: -len(f)].strip()
            low = _simple_lower(s)
    if not s or len(s) > 32 or (winning_code and winning_code in s):
        return None
    d_run, has_non_digit = 0, False
    for ch in s:
        if "0" <= ch <= "9":
            d_run += 1
            if d_run >= 4:
                return None
        else:
            d_run = 0
            if ch not in " \t-_.":
                has_non_digit = True
    if not has_non_digit or low in _CARRIER_NOISE or low in _PROVIDER_STOP_WORDS:
        return None
    words = low.split()
    if words and all(w in _PROVIDER_STOP_WORDS for w in words):
        return None
    return _KNOWN_LOWER_CASING[low] if low in _KNOWN_LOWER_CASING and s == low else s


def _domain_to_provider(host: str) -> Optional[str]:
    parts = host.split(".")
    if len(parts) < 2:
        return None
    offset = 3 if f"{parts[-2]}.{parts[-1]}" in _TWO_PART_TLDS else 2
    if len(parts) < offset:
        return None
    label = parts[len(parts) - offset]
    if not label or label in ("example", "test", "invalid", "localhost"):
        return None
    return _KNOWN_LOWER_CASING.get(label, label.capitalize())


def _extract_from_brackets(section: str, winning_code: Optional[str]) -> Optional[str]:
    pos, n = 0, len(section)
    while pos < n and section[pos] in " \t\r\n":
        pos += 1
    while pos < n:
        for op, cl in _BRACKET_PAIRS:
            if section.startswith(op, pos):
                end = section.find(cl, pos + len(op))
                if end > pos + len(op) and end - pos <= 40:
                    cleaned = _clean_provider_candidate(section[pos + len(op) : end], winning_code)
                    if cleaned is not None:
                        return cleaned
                    pos = end + len(cl)
                    while pos < n and section[pos] in " \t":
                        pos += 1
                    break
        else:
            break
    s_trim = section.rstrip(_END_BRACKET_TRIM)
    for op, cl in _END_BRACKET_PAIRS:
        if s_trim.endswith(cl):
            st = s_trim.rfind(op)
            if st >= 0 and len(s_trim) - st <= 32:
                cleaned = _clean_provider_candidate(s_trim[st + len(op) : -len(cl)], winning_code)
                if cleaned is not None:
                    return cleaned
    return None


def _select_section(doc: CanonDoc, candidates: List[Candidate], winner_idx: int, vetoes: Optional[List[int]] = None) -> Tuple[int, int]:
    n = len(doc.cps)
    if len(candidates) <= 1:
        return 0, n
    w_cand = candidates[winner_idx]
    has_nl = CC_NEWLINE in doc.classes
    start, end = 0, n
    if winner_idx > 0:
        prev_vetoed = vetoes is not None and vetoes[winner_idx - 1] != 0
        for k in range(candidates[winner_idx - 1].end_cp, w_cand.start_cp):
            if doc.classes[k] == CC_NEWLINE or (not has_nl and not prev_vetoed and doc.cps[k] in (0x3002, 33, 63, 59, 46)):
                start = k + 1
                break
    if winner_idx + 1 < len(candidates):
        next_vetoed = vetoes is not None and vetoes[winner_idx + 1] != 0
        for k in range(candidates[winner_idx + 1].start_cp - 1, w_cand.end_cp - 1, -1):
            if doc.classes[k] == CC_NEWLINE or (not has_nl and not next_vetoed and doc.cps[k] in (0x3002, 33, 63, 59, 46)):
                end = k
                break
    return start, end


def extract_domain(web_matches: List[WebOtpMatch], winning_code: str) -> Optional[str]:
    domain = None
    for match in web_matches:
        if match.code == winning_code:
            if domain is not None and domain != match.domain:
                return None
            domain = match.domain
    return domain


def extract_provider(
    doc: CanonDoc, candidates: List[Candidate], winner_idx: int,
    hits: List[LexiconHit], web_matches: List[WebOtpMatch], vetoes: Optional[List[int]] = None,
) -> Optional[str]:
    if not doc.cps:
        return None
    winner = candidates[winner_idx]
    sec_s, sec_e = _select_section(doc, candidates, winner_idx, vetoes)
    if sec_s >= sec_e:
        sec_s, sec_e = 0, len(doc.cps)
    src_s, src_e = doc.src_start[sec_s], doc.src_start[sec_e - 1] + 1
    section = doc.source_text[src_s:src_e].strip()
    if section.startswith("<#>"):
        section = section[3:].strip()

    br = _extract_from_brackets(section, winner.code)
    if br is not None:
        return br
    dom = extract_domain(web_matches, winner.code)
    if dom is not None:
        db = _domain_to_provider(dom)
        if db is not None:
            return db

    strong = [h for h in hits if h[0] == CAT_STRONG_LABEL and h[1] >= sec_s and h[2] <= sec_e]
    short, remaining, earliest = [], len(strong), sec_e
    for h in reversed(hits):
        if h[0] != CAT_SHORT_LABEL or h[1] < sec_s or h[2] > sec_e:
            continue
        while remaining and strong[remaining - 1][2] >= h[2]:
            remaining -= 1
            earliest = min(earliest, strong[remaining][1])
        if h[1] < earliest:
            short.append(h)
    strong.sort(key=lambda h: h[1] - h[2])
    label_hits = strong + short[::-1]

    for sep_ch in (":", "："):
        c_idx = section.find(sep_ch)
        if 1 <= c_idx <= 24:
            head = section[:c_idx]
            if not any(c in head for c in "\n。,，") and not any(doc.src_start[lh[1]] < src_s + c_idx for lh in label_hits):
                cleaned = _clean_provider_candidate(head, winner.code)
                if cleaned is not None:
                    return cleaned

    def _brand_after(src_offset: int, allow_bare: bool) -> Optional[str]:
        frag = doc.source_text[src_offset : min(src_e, src_offset + 48)]
        for sc in "\n。，,;；!！?？:":
            idx_s = frag.find(sc)
            if idx_s >= 0:
                frag = frag[:idx_s]
        has_ws = bool(frag) and frag[0] in " \t\u00a0"
        frag_s = frag.lstrip()
        frag_l = _simple_lower(frag_s)
        matched = next((pw for pw in _PREP_WORDS if frag_l.startswith(pw)), None)
        if matched is not None:
            rest, is_bare = frag_s[len(matched) :].strip(), False
        elif allow_bare and has_ws:
            rest, is_bare = frag_s.strip(), True
        else:
            return None
        picked: List[str] = []
        for tok in rest.split()[:4]:
            tok_trim = tok.rstrip(".,")
            if not tok_trim:
                break
            tl = _simple_lower(tok_trim)
            if tl in _COPULA_STOP or (any("0" <= c <= "9" for c in tok) and not any("a" <= c <= "z" or "A" <= c <= "Z" for c in tok)) or tl in _PROVIDER_STOP_WORDS:
                break
            if tl in ("of", "and", "&", "de", "du") and picked:
                picked.append(tok)
                continue
            if is_bare and not _is_bare_latin_brand_token(tok_trim, tl):
                break
            picked.append(tok_trim)
        return _clean_provider_candidate(" ".join(picked), winner.code) if picked else None

    for lh in label_hits:
        b = _brand_after(doc.src_start[lh[2] - 1] + 1, True)
        if b is not None:
            return b
    b = _brand_after(winner.src_end, False)
    if b is not None:
        return b

    for lh in label_hits:
        ls_src = doc.src_start[lh[1]]
        lf = doc.source_text[max(src_s, ls_src - 40) : ls_src]
        for sep_c in "\n。，,、:：;；（(【[】]）)":
            pos_s = lf.rfind(sep_c)
            if pos_s >= 0:
                lf = lf[pos_s + 1 :]
        lf = lf.strip().lstrip("0123456789 -").strip()
        if not lf:
            continue
        changed = True
        while changed:
            changed = False
            for pref in _LEFT_PREFS:
                if lf.startswith(pref):
                    lf, changed = lf[len(pref) :].strip(), True
        changed = True
        while changed:
            changed = False
            for suf in _LEFT_SUFS:
                if lf.endswith(suf) and len(lf) > len(suf):
                    lf, changed = lf[: -len(suf)].strip(), True
        changed = True
        while changed:
            changed = False
            lf_low = _simple_lower(lf)
            for f in _TRAILING_FILLERS:
                if lf_low.endswith(f) and len(lf) > len(f) + 1:
                    lf, changed = lf[: -len(f)].strip(), True
                    break
        if not lf:
            continue
        if " " in lf:
            kept: List[str] = []
            for tok in reversed(lf.split()):
                tl = _simple_lower(tok)
                if tl in ("of", "and", "&") and kept:
                    kept.append(tok); continue
                if tl == "bank" and kept and _simple_lower(kept[-1]) == "of":
                    kept.append(tok); continue
                if tl in _PROVIDER_STOP_WORDS:
                    break
                if tok.isascii() and not (tok[0].isupper() or tl in _KNOWN_LOWER_CASING or any("0" <= c <= "9" for c in tok)):
                    if kept:
                        break
                    continue
                kept.append(tok)
                if len(kept) >= 3:
                    break
            if kept:
                cleaned = _clean_provider_candidate(" ".join(reversed(kept)), winner.code)
                if cleaned is not None:
                    return cleaned
        else:
            cleaned = _clean_provider_candidate(lf, winner.code)
            if cleaned is not None:
                return cleaned

    sec_l = _simple_lower(section)
    for needles, seps, hay in (
        (("to sign in to ", "to log in to ", "to log into ", "for logging in to ", "for signing in to "), "\n.,;!?:", sec_l),
        (("正在登录", "正在登入", "正在登錄", "欢迎登录", "欢迎使用"), "\n，,、。：: ", section),
    ):
        for act in needles:
            idx_a = hay.find(act)
            if idx_a >= 0:
                rest = section[idx_a + len(act) :]
                for sc in seps:
                    ps = rest.find(sc)
                    if ps >= 0:
                        rest = rest[:ps]
                cleaned = _clean_provider_candidate(rest.strip(), winner.code)
                if cleaned is not None:
                    return cleaned
    return winner.brand_prefix


def _is_expiry_clause_break(doc: CanonDoc, pos: int) -> bool:
    cc = doc.classes[pos]
    if cc in (CC_NEWLINE, CC_CLAUSE_HARD):
        return True
    if doc.cps[pos] == 46:
        return pos + 1 >= len(doc.cps) or doc.cps[pos + 1] in (32, 10, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F)
    return False


def _duration_seconds(doc: CanonDoc, text: str, start: int, multiplier: int) -> Optional[int]:
    end = start
    while end and doc.classes[end - 1] == CC_SPACE:
        end -= 1
    if end and multiplier == 3600 and text[end - 1] == "半":
        return 1800
    if end and doc.classes[end - 1] == CC_DIGIT:
        pos = end
        while pos and doc.classes[pos - 1] == CC_DIGIT:
            pos -= 1
            if end - pos > 4:
                return None
        seconds = int(text[pos:end]) * multiplier
        return seconds if 10 <= seconds <= 86400 else None
    for pos in range(max(0, end - 7), end):
        seconds = _WRITTEN_NUMBERS.get(text[pos:end], 0) * multiplier
        if 10 <= seconds <= 86400:
            return seconds
    return None


def extract_expires_in(doc: CanonDoc, hits: List[LexiconHit]) -> Optional[int]:
    units = [h for h in hits if h[0] == CAT_UNIT_TIME]
    if not units:
        return None
    cues = [h for h in hits if h[0] == CAT_EXPIRY]
    span = max(h[2] - h[1] for h in hits)
    text = _canon_str(doc)
    clause_start = clause_end = first = previous = 0
    cooldown, best, result = False, None, None

    for _, start, end in units:
        name = text[start:end]
        multiplier = _UNIT_SECONDS.get(name)
        implicit = name in ("分内", "分內")
        if not multiplier or (not cues and not implicit):
            continue
        seconds = _duration_seconds(doc, text, start, multiplier)
        if seconds is None:
            continue
        if start < clause_start or end > clause_end:
            clause_start, clause_end = start, end
            while clause_start and not _is_expiry_clause_break(doc, clause_start - 1):
                clause_start -= 1
            while clause_end < len(text) and not _is_expiry_clause_break(doc, clause_end):
                clause_end += 1
            clause = text[clause_start:clause_end]
            cooldown = any(word in clause for word in _COOLDOWN_CUES)
        if cooldown:
            continue
        while first < len(cues) and cues[first][2] < end - span - 36:
            if cues[first][1] >= clause_start:
                previous = cues[first][2]
            first += 1
        rank = (0, start - previous) if previous > clause_start else (99, 0)
        if implicit:
            rank = min(rank, (1, 0))
        limit = max(clause_end, start + 36 + span)
        for i in range(first, len(cues)):
            _, cs, ce = cues[i]
            if ce > limit:
                break
            if cs >= clause_start and ce <= clause_end:
                dist = max(start - ce, cs - end)
                if dist >= 0:
                    rank = min(rank, (0, dist))
                    limit = min(clause_end, end + rank[1] + span)
                else:
                    rank = min(rank, (2, 0))
            elif abs(cs - start) <= 36:
                rank = min(rank, (3, abs(cs - start)))
        key = (*rank, start)
        if rank[0] < 99 and (best is None or key < best):
            best, result = key, seconds
    return result


def extract_intent(doc: CanonDoc, hits: List[LexiconHit]) -> Optional[str]:
    if any(h[0] == CAT_CHANGE_CONTACT for h in hits):
        return "bind"
    text = _canon_str(doc)
    for intent, keywords in _INTENT_RULES:
        if any(kw in text for kw in keywords):
            return intent
    return "verify" if any(h[0] == CAT_STRONG_LABEL for h in hits) else None
