"""Zero-regex structured metadata extractors: provider, domain, expiresIn (seconds), intent."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from .canon import CanonDoc
from .model import (
    CAT_CHANGE_CONTACT,
    CAT_EXPIRY,
    CAT_SHORT_LABEL,
    CAT_STRONG_LABEL,
    CAT_UNIT_TIME,
    CC_ASCII_LETTER,
    CC_DIGIT,
    CC_LETTER_CONT,
    CC_NEWLINE,
    CC_OTHER_LETTER,
    CC_SPACE,
)
from .scanner import Candidate, LexiconHit, WebOtpMatch

_BRACKET_PAIRS: Tuple[Tuple[str, str], ...] = (
    ("【", "】"),
    ("〖", "〗"),
    ("[", "]"),
    ("『", "』"),
    ("「", "」"),
    ("〈", "〉"),
    ("《", "》"),
    ("［", "］"),
)

_CARRIER_NOISE = frozenset((
    "web발신", "국외발신", "국제발신", "광고", "성인",
    "sms", "notice", "alert", "info", "notification", "reminder", "warning",
    "通知", "提醒", "系统通知", "系統通知", "短信", "簡訊", "公告", "安全提醒", "温馨提示", "溫馨提示",
    "安全验证", "安全驗證", "登录保护", "登入保護", "个人信息保护", "身份验证", "身份驗證", "身份认证", "身份認證",
    "境外短信", "国际短信", "國際簡訊", "海外短信", "广告", "廣告", "sms alert", "security alert",
    "otp", "code", "verification", "verification code", "验证码", "驗證碼", "认证码", "認證碼", "校验码", "校驗碼",
))

_PROVIDER_STOP_WORDS = frozenset((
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
))

_TRAILING_FILLERS = (
    " account", " id", " api", " app", " service", " online", " banking", " security",
    "账号", "帐号", "账户", "帐户", "帳戶", "帳號", "アカウント", "계정",
)

_TWO_PART_TLDS = frozenset((
    "co.jp", "ne.jp", "or.jp", "co.uk", "org.uk", "com.cn", "net.cn", "org.cn",
    "com.hk", "com.tw", "com.au", "com.br", "com.sg", "com.my", "co.kr", "co.in",
    "com.mx", "com.tr", "co.nz", "co.id", "com.ar", "com.sa", "co.za", "com.vn",
))

_KNOWN_LOWER_CASING: Dict[str, str] = {
    "github": "GitHub", "gitlab": "GitLab", "google": "Google", "apple": "Apple",
    "openai": "OpenAI", "chatgpt": "ChatGPT", "paypal": "PayPal", "ebay": "eBay",
    "youtube": "YouTube", "linkedin": "LinkedIn", "whatsapp": "WhatsApp",
    "tiktok": "TikTok", "wechat": "WeChat", "aws": "AWS", "qq": "QQ", "x": "X",
}

_UNIT_SECONDS: Dict[str, int] = {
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
}

_WRITTEN_NUMBERS: Dict[str, int] = {
    "一": 1, "两": 2, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十五": 15, "二十": 20, "三十": 30,
    "one": 1, "two": 2, "three": 3, "five": 5, "ten": 10, "fifteen": 15, "thirty": 30,
}


_COOLDOWN_CUES = (
    "重复获取", "重新获取", "再次获取", "重新发送", "再次发送", "重发", "请勿重复", "勿重复",
    "重複獲取", "重新獲取", "再次獲取", "重新發送", "再次發送", "重發", "請勿重複", "勿重複",
    "稍后再试", "后再试", "重试", "频繁", "稍後再試", "後再試", "重試", "頻繁",
    "resend", "retry", "try again", "request another", "request a new", "send again",
    "再送信", "再取得", "재전송", "재발송", "다시 요청",
)

_END_BRACKET_PAIRS: Tuple[Tuple[str, str], ...] = (
    ("【", "】"), ("［", "］"), ("〖", "〗"), ("[", "]"), ("『", "』"), ("「", "」"),
)

_END_BRACKET_TRIM = " \t\r\n\u00a0\u3000。.!！?？"


def _is_bare_latin_brand_token(tok: str, tl: str) -> bool:
    if not tok:
        return False
    for ch in tok:
        if ord(ch) >= 0x0250:
            return False
    c0 = ord(tok[0])
    if (65 <= c0 <= 90) or (0x00C0 <= c0 <= 0x00DE and c0 != 0x00D7):
        return True
    return tl in _KNOWN_LOWER_CASING


def _fold_fullwidth_str(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch)
        if 0xFF01 <= o <= 0xFF5E:
            out.append(chr(o - 0xFEE0))
        else:
            out.append(ch)
    return "".join(out)


def _simple_lower(s: str) -> str:
    # Lowercase ASCII + common Latin/Cyrillic uppercase and strip Latin combining diacritics (0300..036F)
    # so NFD/NFC accented stopwords (e.g. `ve\u0301rification` vs `vérification`) match identically across runtimes.
    out = []
    for ch in s:
        o = ord(ch)
        if 0x0300 <= o <= 0x036F:
            continue
        if 65 <= o <= 90:
            out.append(chr(o + 32))
        elif 0x00C0 <= o <= 0x00DE and o != 0x00D7:
            o = o + 32
            out.append(chr(o))
        elif 0x0410 <= o <= 0x042F:
            out.append(chr(o + 32))
        else:
            out.append(ch)
    return "".join(out)


def _clean_provider_candidate(raw: str, winning_code: Optional[str]) -> Optional[str]:
    s = _fold_fullwidth_str(raw).strip()
    # Trim enclosing quotes/punct
    while s and s[0] in " \t:：-—·•.,;\"'()[]【】「」『』<>":
        s = s[1:]
    while s and s[-1] in " \t:：-—·•.,;\"'()[]【】「」『』<>的の의":
        s = s[:-1]
    s = s.strip()
    if not s or len(s) > 36:
        return None
    if "@" in s or "://" in s or "www." in _simple_lower(s):
        return None
    # Strip trailing fillers ("account", "账号", etc.)
    low = _simple_lower(s)
    for f in _TRAILING_FILLERS:
        if low.endswith(f) and len(s) > len(f) + 1:
            s = s[: -len(f)].strip()
            low = _simple_lower(s)
    if not s or len(s) > 32:
        return None
    # Reject purely numeric or containing winning code or 4+ consecutive digits (e.g. "Card 4827", "用户482716")
    if winning_code and winning_code in s:
        return None
    d_run = 0
    has_non_digit = False
    for ch in s:
        if "0" <= ch <= "9":
            d_run += 1
            if d_run >= 4:
                return None
        else:
            d_run = 0
            if ch not in " \t-_.":
                has_non_digit = True
    if not has_non_digit:
        return None
    if low in _CARRIER_NOISE or low in _PROVIDER_STOP_WORDS:
        return None
    # Reject if every space-separated word is a stopword
    words = [w for w in low.split() if w]
    if words and all(w in _PROVIDER_STOP_WORDS for w in words):
        return None
    # Canonicalize known lowercase brand spellings when all lowercase ASCII
    if low in _KNOWN_LOWER_CASING and s == low:
        return _KNOWN_LOWER_CASING[low]
    return s


def _domain_to_provider(host: str) -> Optional[str]:
    parts = [p for p in _simple_lower(host).split(".") if p]
    if len(parts) < 2:
        return None
    suffix = parts[-2] + "." + parts[-1]
    offset = 3 if suffix in _TWO_PART_TLDS else 2
    if len(parts) < offset:
        return None
    label = parts[len(parts) - offset]
    if label in ("example", "test", "invalid", "localhost"):
        return None
    if label in _KNOWN_LOWER_CASING:
        return _KNOWN_LOWER_CASING[label]
    if not label:
        return None
    return label[0].upper() + label[1:]


def _extract_from_brackets(section: str, winning_code: Optional[str]) -> Optional[str]:
    """Scan bracketed prefixes (`【...】`, `[...]`, etc.) at the start/end of the message section."""
    # Check leading sequence of brackets (skipping carrier noise like 【境外短信】【安全提醒】)
    pos = 0
    n = len(section)
    while pos < n and section[pos] in " \t\r\n":
        pos += 1
    found_any_leading = True
    while found_any_leading and pos < n:
        found_any_leading = False
        for op, cl in _BRACKET_PAIRS:
            if section.startswith(op, pos):
                end = section.find(cl, pos + len(op))
                if end > pos + len(op) and end - pos <= 40:
                    inner = section[pos + len(op) : end]
                    cleaned = _clean_provider_candidate(inner, winning_code)
                    if cleaned is not None:
                        return cleaned
                    pos = end + len(cl)
                    while pos < n and section[pos] in " \t":
                        pos += 1
                    found_any_leading = True
                    break
    # Also check trailing bracket signature (`【...】`, `〖...〗`, `[...]`, etc.), stripping trailing sentence punct
    s_trim = section
    while s_trim and s_trim[-1] in _END_BRACKET_TRIM:
        s_trim = s_trim[:-1]
    for op, cl in _END_BRACKET_PAIRS:
        if s_trim.endswith(cl):
            st = s_trim.rfind(op)
            if st >= 0 and len(s_trim) - st <= 32:
                inner = s_trim[st + len(op) : len(s_trim) - len(cl)]
                cleaned = _clean_provider_candidate(inner, winning_code)
                if cleaned is not None:
                    return cleaned
    return None


def _select_section(
    doc: CanonDoc,
    candidates: List[Candidate],
    winner_idx: int,
    vetoes: Optional[List[int]] = None,
) -> Tuple[int, int]:
    """Scope provider search to the winning candidate's message section when multiple messages are pasted."""
    n = len(doc.cps)
    if len(candidates) <= 1:
        return (0, n)
    w_cand = candidates[winner_idx]
    has_nl = any(doc.classes[k] == CC_NEWLINE for k in range(n))
    start = 0
    end = n
    if winner_idx > 0:
        prev_end = candidates[winner_idx - 1].end_cp
        prev_vetoed = vetoes is not None and vetoes[winner_idx - 1] != 0
        for k in range(prev_end, w_cand.start_cp):
            if doc.classes[k] == CC_NEWLINE or (not has_nl and not prev_vetoed and doc.cps[k] in (0x3002, 33, 63, 59, 46)):
                start = k + 1
                break
    if winner_idx + 1 < len(candidates):
        next_start = candidates[winner_idx + 1].start_cp
        next_vetoed = vetoes is not None and vetoes[winner_idx + 1] != 0
        for k in range(next_start - 1, w_cand.end_cp - 1, -1):
            if doc.classes[k] == CC_NEWLINE or (not has_nl and not next_vetoed and doc.cps[k] in (0x3002, 33, 63, 59, 46)):
                end = k
                break
    return (start, end)


def extract_domain(web_matches: List[WebOtpMatch], winning_code: str) -> Optional[str]:
    hosts = sorted({w.domain for w in web_matches if w.code == winning_code})
    if len(hosts) == 1:
        return hosts[0]
    return None


def extract_provider(
    doc: CanonDoc,
    candidates: List[Candidate],
    winner_idx: int,
    hits: List[LexiconHit],
    web_matches: List[WebOtpMatch],
    vetoes: Optional[List[int]] = None,
) -> Optional[str]:
    """Zero-regex structural provider extractor scoped to the winning OTP code."""
    if not doc.cps:
        return None
    winner = candidates[winner_idx]
    sec_s, sec_e = _select_section(doc, candidates, winner_idx, vetoes)
    if sec_s >= sec_e:
        sec_s, sec_e = 0, len(doc.cps)

    src_s = doc.src_start[sec_s]
    src_e = doc.src_end[sec_e - 1]
    section = doc.source_text[src_s:src_e].strip()
    if section.startswith("<#>"):
        section = section[3:].strip()

    # 1. Bracketed signature (`【松果银行】`, `[Example Pay]`, `［ＧｉｔＨｕｂ］`)
    br = _extract_from_brackets(section, winner.code)
    if br is not None:
        return br

    # 2. WebOTP domain (if unique for this code)
    dom = extract_domain(web_matches, winner.code)
    if dom is not None:
        db = _domain_to_provider(dom)
        if db is not None:
            return db

    # Prefer strongLabel (longest first) and suppress shortLabels overlapped by a strongLabel
    strong_lbls = sorted(
        [h for h in hits if h.cat_id == CAT_STRONG_LABEL and h.start_cp >= sec_s and h.end_cp <= sec_e],
        key=lambda h: -(h.end_cp - h.start_cp),
    )
    short_lbls = [
        h for h in hits
        if h.cat_id == CAT_SHORT_LABEL and h.start_cp >= sec_s and h.end_cp <= sec_e
        and not any(s.start_cp <= h.start_cp and h.end_cp <= s.end_cp for s in strong_lbls)
    ]
    label_hits = strong_lbls + short_lbls
    for sep_ch in (":", "："):
        c_idx = section.find(sep_ch)
        if 1 <= c_idx <= 24:
            head = section[:c_idx]
            if "\n" not in head and "。" not in head and "," not in head and "，" not in head:
                # Skip if head contains an OTP label (e.g. "云雀银行短信验证码：")
                head_end_src = src_s + c_idx
                has_lbl = any(doc.src_start[lh.start_cp] < head_end_src for lh in label_hits)
                if not has_lbl:
                    cleaned = _clean_provider_candidate(head, winner.code)
                    if cleaned is not None:
                        return cleaned

    # 4. Preposition phrase right after winning label or code (`for Acme Cloud`, `from X`, `do Allegro`, `của Shopee`, `для Яндекс`, `من نجم`, `for Coinbase`)
    prep_words = (
        "for logging in to ", "for signing in to ", "for login to ", "for sign in to ",
        "to log in to ", "to sign in to ", "to log into ", "to verify your ",
        "for your ", "for ", "from ", "of ", "pour ", "para ", "per ", "fur ", "für ",
        "do ", "da ", "di ", "de ", "dla ", "для ", "от ", "cua ", "của ", "untuk ",
        "الخاص بك من ", "الخاصة بك من ", "من ",
    )

    # Helper to grab clean brand span after an anchor source offset
    def _brand_after(src_offset: int, allow_bare: bool) -> Optional[str]:
        frag = doc.source_text[src_offset : min(src_e, src_offset + 48)]
        # Cut at clause break
        for stop_c in ("\n", "。", "，", ",", ";", "；", "!", "！", "?", "？", ":"):
            idx_s = frag.find(stop_c)
            if idx_s >= 0:
                frag = frag[:idx_s]
        has_leading_ws = bool(frag) and frag[0] in (" ", "\t", "\u00a0")
        frag_s = frag.lstrip()
        frag_l = _simple_lower(frag_s)
        matched_prep = None
        for pw in prep_words:
            if frag_l.startswith(pw):
                matched_prep = pw
                break
        if matched_prep is not None:
            rest = frag_s[len(matched_prep) :].strip()
            is_bare = False
        elif allow_bare and has_leading_ws:
            rest = frag_s.strip()
            is_bare = True
        else:
            return None
        # Take up to 4 words stopping at stopwords/digits/is/to/are
        tokens = rest.split()
        picked: List[str] = []
        for tok in tokens[:4]:
            tok_trim = tok.rstrip(".,")
            if not tok_trim:
                break
            tl = _simple_lower(tok_trim)
            if tl in ("is", "was", "are", "est", "ist", "es", "e", "è", "é", "to", "la", "là", "adalah", "هو", "है"):
                break
            if any("0" <= c <= "9" for c in tok) and not any(("a" <= c <= "z" or "A" <= c <= "Z") for c in tok):
                break
            if tl in _PROVIDER_STOP_WORDS and picked:
                break
            if tl in ("of", "and", "&", "de", "du") and picked:
                picked.append(tok)
                continue
            if tl in _PROVIDER_STOP_WORDS and not picked:
                break
            if is_bare and not _is_bare_latin_brand_token(tok_trim, tl):
                break
            picked.append(tok_trim)
        if picked:
            cand_str = " ".join(picked)
            return _clean_provider_candidate(cand_str, winner.code)
        return None

    # Check after each label hit, then after winning code
    for lh in label_hits:
        b = _brand_after(doc.src_end[lh.end_cp - 1], True)
        if b is not None:
            return b
    b_after_code = _brand_after(winner.src_end, False)
    if b_after_code is not None:
        return b_after_code

    # 5. Phrase immediately BEFORE a strong/short label (`Your Blue Garden login code`, `Trendyol doğrulama kodunuz`, `您的云雀科技登录认证码`, `카카오의 인증번호`, `桜銀行のワンタイムパスワード`)
    for lh in label_hits:
        ls_src = doc.src_start[lh.start_cp]
        left_frag = doc.source_text[max(src_s, ls_src - 40) : ls_src]
        # Trim to last clause/bracket delimiter
        for sep_c in ("\n", "。", "，", ",", "、", ":", "：", ";", "；", "（", "(", "【", "[", "】", "]", "）", ")"):
            pos_s = left_frag.rfind(sep_c)
            if pos_s >= 0:
                left_frag = left_frag[pos_s + 1 :]
        left_frag = left_frag.strip()
        # Strip leading digits (e.g. `482716 為您的松果銀行認證碼`, `482716はあなたのGoogle確認コード`)
        d_p = 0
        while d_p < len(left_frag) and (left_frag[d_p] in "0123456789 -"):
            d_p += 1
        if d_p > 0:
            left_frag = left_frag[d_p:].strip()
        if not left_frag:
            continue
        # Strip leading CJK intro prefixes iteratively
        changed = True
        while changed:
            changed = False
            for pref in ("为您的", "為您的", "是您的", "您的", "你的", "为", "為", "是", "正在登录", "正在登入", "欢迎登录", "はあなたの", "あなたの"):
                if left_frag.startswith(pref):
                    left_frag = left_frag[len(pref) :].strip()
                    changed = True
        # Strip trailing possessive particles and CJK action modifiers iteratively
        changed = True
        while changed:
            changed = False
            for suf in ("'s", "’s", "的", "の", "의", "登录", "登入", "登錄", "短信", "簡訊", "支付", "注册", "註冊", "账号", "帳號", "动态", "動態", "安全", "身份", "一次性", "验证", "驗證", "认证", "認證", "校验", "校驗"):
                if left_frag.endswith(suf) and len(left_frag) > len(suf):
                    left_frag = left_frag[: -len(suf)].strip()
                    changed = True
        # Strip trailing fillers (e.g. " id", " api", " account") before space backtracking
        changed = True
        while changed:
            changed = False
            lf_low = _simple_lower(left_frag)
            for f in _TRAILING_FILLERS:
                if lf_low.endswith(f) and len(left_frag) > len(f) + 1:
                    left_frag = left_frag[: -len(f)].strip()
                    changed = True
                    break
        if not left_frag:
            continue
        # For space-separated scripts, take trailing non-stopword capitalized/brand phrase
        if " " in left_frag:
            toks = left_frag.split()
            kept: List[str] = []
            for tok in reversed(toks):
                tl = _simple_lower(tok)
                if tl in ("of", "and", "&") and kept:
                    kept.append(tok)
                    continue
                if tl == "bank" and kept and _simple_lower(kept[-1]) == "of":
                    kept.append(tok)
                    continue
                if tl in _PROVIDER_STOP_WORDS:
                    break
                # Require uppercase start or known brand or digit-leading brand (1Password) for ASCII words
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
            cleaned = _clean_provider_candidate(left_frag, winner.code)
            if cleaned is not None:
                return cleaned

    # 5.5 Action-object brand extraction (`您正在登录星河社区，验证码为...`, `to sign in to Acme Cloud`)
    sec_l = _simple_lower(section)
    for act in ("to sign in to ", "to log in to ", "to log into ", "for logging in to ", "for signing in to "):
        idx_a = sec_l.find(act)
        if idx_a >= 0:
            rest = section[idx_a + len(act) :]
            for stop_c in ("\n", ".", ",", ";", "!", "?", ":"):
                p_s = rest.find(stop_c)
                if p_s >= 0:
                    rest = rest[:p_s]
            cleaned = _clean_provider_candidate(rest.strip(), winner.code)
            if cleaned is not None:
                return cleaned
    for act_zh in ("正在登录", "正在登入", "正在登錄", "欢迎登录", "欢迎使用"):
        idx_z = section.find(act_zh)
        if idx_z >= 0:
            rest = section[idx_z + len(act_zh) :]
            for stop_c in ("\n", "，", ",", "、", "。", "：", ":", " "):
                p_s = rest.find(stop_c)
                if p_s >= 0:
                    rest = rest[:p_s]
            cleaned = _clean_provider_candidate(rest.strip(), winner.code)
            if cleaned is not None:
                return cleaned

    # 6. Brand prefix on candidate (`G-123456` -> `Google`)
    if winner.brand_prefix is not None:
        return winner.brand_prefix

    return None


def _is_expiry_clause_break(doc: CanonDoc, pos: int) -> bool:
    cc = doc.classes[pos]
    if cc == CC_NEWLINE or cc == 8:  # CC_CLAUSE_HARD == 8
        return True
    if doc.cps[pos] == 46:
        if pos + 1 >= len(doc.cps):
            return True
        if doc.cps[pos + 1] in (32, 0x0A, 41, 93, 34, 39, 0x3011, 0x300D, 0x300F):
            return True
    return False


def extract_expires_in(doc: CanonDoc, hits: List[LexiconHit]) -> Optional[int]:
    """Deterministic expiry duration extractor returning relative seconds (skipping resend-cooldown durations)."""
    cps = doc.cps
    n = len(cps)
    unit_hits = [h for h in hits if h.cat_id == CAT_UNIT_TIME]
    expiry_hits = [h for h in hits if h.cat_id == CAT_EXPIRY]
    if not unit_hits:
        return None

    best_key: Optional[Tuple[int, int, int]] = None
    best_secs: Optional[int] = None

    for uh in unit_hits:
        unit_str = "".join(chr(cps[k]) for k in range(uh.start_cp, uh.end_cp))
        mult = _UNIT_SECONDS.get(unit_str)
        if mult is None:
            continue

        c_start = uh.start_cp
        while c_start > 0 and not _is_expiry_clause_break(doc, c_start - 1):
            c_start -= 1
        c_end = uh.end_cp
        while c_end < n and not _is_expiry_clause_break(doc, c_end):
            c_end += 1
        clause_str = "".join(chr(cps[k]) for k in range(c_start, c_end))
        if any(cue in clause_str for cue in _COOLDOWN_CUES):
            continue

        cand_tier = 99
        cand_dist = 999999
        for eh in expiry_hits:
            in_clause = eh.start_cp >= c_start and eh.end_cp <= c_end
            non_overlap = eh.end_cp <= uh.start_cp or eh.start_cp >= uh.end_cp
            if in_clause and non_overlap:
                d = (uh.start_cp - eh.end_cp) if eh.end_cp <= uh.start_cp else (eh.start_cp - uh.end_cp)
                if 0 < cand_tier or (cand_tier == 0 and d < cand_dist):
                    cand_tier = 0
                    cand_dist = d
            elif in_clause:
                if 2 < cand_tier:
                    cand_tier = 2
                    cand_dist = 0
            else:
                ad = abs(eh.start_cp - uh.start_cp)
                if ad <= 36 and (3 < cand_tier or (cand_tier == 3 and ad < cand_dist)):
                    cand_tier = 3
                    cand_dist = ad
        if unit_str in ("分内", "分內") and 1 < cand_tier:
            cand_tier = 1
            cand_dist = 0
        if cand_tier >= 99:
            continue

        # Look immediately left of unit_hit for a 1-4 digit number or small written number ("五", "ten", "半")
        p = uh.start_cp
        while p > 0 and doc.classes[p - 1] == CC_SPACE:
            p -= 1
        if p <= 0:
            continue
        secs: Optional[int] = None
        if mult == 3600 and chr(cps[p - 1]) == "半":
            secs = 1800
        elif doc.classes[p - 1] == CC_DIGIT:
            d_end = p
            d_start = d_end
            while d_start > 0 and doc.classes[d_start - 1] == CC_DIGIT:
                d_start -= 1
            if 1 <= d_end - d_start <= 4:
                val = int("".join(chr(cps[k]) for k in range(d_start, d_end)))
                v_secs = val * mult
                if 10 <= v_secs <= 86400:
                    secs = v_secs
        if secs is None:
            for wlen in (7, 6, 5, 4, 3, 2, 1):
                ws = p - wlen
                if ws >= 0:
                    word = "".join(chr(cps[k]) for k in range(ws, p))
                    if word in _WRITTEN_NUMBERS:
                        v_secs = _WRITTEN_NUMBERS[word] * mult
                        if 10 <= v_secs <= 86400:
                            secs = v_secs
                            break
        if secs is None:
            continue

        key = (cand_tier, cand_dist, uh.start_cp)
        if best_key is None or key < best_key:
            best_key = key
            best_secs = secs

    return best_secs


def extract_intent(doc: CanonDoc, hits: List[LexiconHit]) -> Optional[str]:
    """Deterministic message-level intent classifier."""
    text = "".join(chr(c) for c in doc.cps)
    if any(h.cat_id == CAT_CHANGE_CONTACT for h in hits):
        return "bind"
    for kw in ("reset password", "reset your password", "重置密码", "修改密码", "找回密码", "找回账号", "密码重置", "account recovery", "账户恢复", "アカウント復旧"):
        if kw in text:
            return "reset_password"
    for kw in ("payment", "transfer", "purchase", "debit", "支付", "转账", "付款", "消费", "还款", "扣款", "交易"):
        if kw in text:
            return "payment"
    for kw in ("register", "sign up", "sign-up", "signup", "activate", "activation", "注册", "開戶", "开户", "激活"):
        if kw in text:
            return "register"
    for kw in ("绑定", "改绑", "新号码", "bind", "link phone", "link email"):
        if kw in text:
            return "bind"
    for kw in ("sign in", "sign-in", "log in", "log-in", "login", "signin", "登录", "登入", "로그인", "ログイン", "connexion", "anmeldung", "inicio de sesion", "вход", "giris", "เข้าสู่ระบบ", "تسجيل الدخول"):
        if kw in text:
            return "login"
    if any(h.cat_id == CAT_STRONG_LABEL for h in hits):
        return "verify"
    return None
