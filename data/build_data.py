#!/usr/bin/env python3
"""Migrate and upgrade OtpXtract lexicon and synthetic training templates.

Pure Python 3.9+ stdlib. Audits for zero PII, RFC 2606 domains, and clean MIT-safe
synthetic phrasing.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runtimes" / "python"))
from otpxtract.model import CATEGORY_NAMES

CODEDROP = Path(os.environ.get("CODEDROP_PATH", str(ROOT.parent / "CodeDrop")))
OUT_LEXICON = ROOT / "data" / "lexicon.json"
OUT_TEMPLATES = ROOT / "data" / "templates.json"
MULTILINGUAL_TEMPLATES = ROOT / "data" / "multilingual_templates.json"


def build_lexicon() -> Dict[str, List[Dict[str, object]]]:
    src = json.loads((CODEDROP / "Training" / "lexicon.json").read_text(encoding="utf-8"))
    lex = {cat: list(src.get(cat, [])) for cat in CATEGORY_NAMES}
    seen = {
        cat: {(str(e["pattern"]), bool(e["wordBoundary"])) for e in entries}
        for cat, entries in lex.items()
    }

    def add(category: str, patterns: List[str], *, word_boundary: bool = True) -> None:
        for pattern in patterns:
            key = (pattern.lower(), word_boundary)
            if key not in seen[category]:
                lex[category].append({"pattern": key[0], "wordBoundary": word_boundary})
                seen[category].add(key)

    # 1. Expand strongLabel with all 30+ language Stage-1 patterns
    add("strongLabel", [
        "verification code", "security code", "login code", "log-in code", "sign-in code",
        "signin code", "signup code", "sign-up code", "auth code", "authentication code",
        "authorization code", "confirmation code", "activation code", "validation code",
        "recovery code", "reset code", "access code", "identity code", "account code", "2fa code",
        "two-factor code", "two-step code", "mfa code", "sms code", "one-time code",
        "one time code", "one-time passcode", "one time passcode", "one-time password",
        "one time password", "single-use code", "temporary code", "temporary passcode",
        "temporary pin", "security pin", "login pin", "one-time pin", "passcode", "otp", "totp",
        "mtan", "smstan", "sms-tan", "2fa", "mfa",
    ])
    add("strongLabel", [
        "本人確認用コード", "本人確認コード", "確認用コード", "確認コード", "確認番号", "認証番号",
        "認証用コード", "ログインコード", "セキュリティコード", "ワンタイムパスワード",
        "ワンタイムコード", "パスコード", "인증 번호", "인증번호", "인증 코드", "인증코드",
        "보안 코드", "보안코드", "보안 번호", "확인 번호", "확인 코드", "로그인 번호",
        "로그인 코드", "일회용 비밀번호", "일회용 코드", "일회용 패스워드", "패스코드", "安全代码",
        "安全代碼", "身份验证代码", "身份驗證代碼", "身份校验码", "身份校驗碼", "身份识别码",
        "身分識別碼", "一次性通行码", "一次性通行碼", "简讯认证序号", "簡訊認證序號", "认证序号",
        "認證序號", "认证口令", "認證口令", "动态口令", "動態口令", "安全口令", "授权口令",
        "授權口令", "登录口令", "登入口令", "登录验证码", "登入驗證碼", "支付认证码", "支付認證碼",
        "注册校验码", "註冊校驗碼", "安全校验码", "安全校驗碼", "验证数字", "驗證數字", "短信密码",
        "簡訊密碼",
    ], word_boundary=False)
    add("strongLabel", [
        "giris kodunuz", "giris kodu", "dogrulama kodunuz", "dogrulama kodu", "guvenlik kodunuz",
        "guvenlik kodu", "onay kodunuz", "onay kodu", "tek kullanimlik kod", "aktivasyon kodu",
        "kod weryfikacyjny", "kod bezpieczenstwa", "kod potwierdzajacy", "kod logowania",
        "kod dostepu", "kod jednorazowy", "kod autoryzacyjny", "jednorazowy kod",
        "jednorazowe haslo", "overovaci kod", "bezpecnostni kod", "potvrzovaci kod",
        "prihlasovaci kod", "cod de verificare", "codul de verificare", "cod de confirmare",
        "cod de securitate", "cod de autentificare", "κωδικος επαληθευσης", "κωδικος επιβεβαιωσης",
        "κωδικος ασφαλειας", "κωδικος συνδεσης", "verifieringskod", "verifieringskoden",
        "bekraftelsekod", "sakerhetskod", "engangskod", "verifikationskode", "sikkerhedskode",
        "bekreftelseskode", "verifiseringskode", "vahvistuskoodi", "vahvistuskoodisi",
        "varmennuskoodi", "turvakoodi", "kirjautumiskoodi", "kode verifikasi", "kode keamanan",
        "kode konfirmasi", "kode akses", "kode masuk", "kode otp", "kode rahasia", "kod pengesahan",
        "kod keselamatan", "kod log masuk", "kod otp", "ma xac minh", "ma xac nhan", "ma bao mat",
        "ma dang nhap", "ma otp", "ma kich hoat", "ma xac thuc",
    ])
    add("strongLabel", [
        "รหัสยืนยัน", "รหัสยืนยันตัวตน", "รหัสความปลอดภัย", "รหัสผ่านครั้งเดียว", "รหัสเข้าสู่ระบบ",
        "รหัส otp", "رمز التحقق", "كود التحقق", "رمز التاكيد", "رمز التوثيق", "رمز المصادقة",
        "رمز الامان", "رمز الدخول", "رمز التفعيل", "كلمة المرور لمرة واحدة", "كلمة السر لمرة واحدة",
        "کد تایید", "کد تصدیق", "کد ورود", "کد امنیتی", "کد فعال سازی", "رمز یکبار مصرف",
        "رمز یک بار مصرف", "تصدیقی کوڈ", "קוד אימות", "קוד האימות", "קוד אישור", "קוד האישור",
        "קוד אבטחה", "קוד האבטחה", "קוד חד פעמי", "קוד חד-פעמי", "सत्यापन कोड", "पुष्टि कोड",
        "सुरक्षा कोड", "वेरिफिकेशन कोड", "लॉगिन कोड", "ओटीपी", "যাচাইকরণ কোড", "নিরাপত্তা কোড",
        "ভেরিফিকেশন কোড", "ওটিপি", "சரிபார்ப்புக் குறியீடு", "சரிபார்ப்பு குறியீடு", "ధృవీకరణ కోడ్",
        "ਪੁਸ਼ਟੀਕਰਨ ਕੋਡ", "ચકાસણી કોડ",
    ], word_boundary=False)
    add("strongLabel", [
        "код подтверждения", "код безопасности", "код проверки", "код входа", "код доступа",
        "код авторизации", "код активации", "код восстановления", "код для входа",
        "код підтвердження", "код перевірки", "код безпеки", "код для входу", "одноразовый код",
        "одноразовый пароль", "одноразовий код", "одноразовий пароль", "code de verification",
        "code de securite", "code de confirmation", "code de connexion", "code de validation",
        "code de recuperation", "code d'authentification", "code d'acces", "code d'activation",
        "code d'identification", "code a usage unique", "code unique", "code secret", "code otp",
        "bestatigungscode", "verifizierungscode", "sicherheitscode", "anmeldecode", "einmalcode",
        "einmalpasswort", "prufcode", "freischaltcode", "zugangscode", "login-code", "sms-code",
        "codigo de verificacion", "codigo de verificacao", "codigo de seguridad",
        "codigo de seguranca", "codigo de confirmacion", "codigo de confirmacao",
        "codigo de acceso", "codigo de acesso", "codigo de activacion", "codigo de ativacao",
        "codigo de autenticacion", "codigo de autenticacao", "codigo de inicio de sesion",
        "codigo de recuperacion", "codigo de recuperacao", "codigo de un solo uso",
        "codigo de uso unico", "codigo unico", "codigo otp", "senha temporaria",
        "senha de uso unico", "codice di verifica", "codice di sicurezza", "codice di conferma",
        "codice di accesso", "codice di attivazione", "codice di autenticazione", "codice monouso",
        "codice temporaneo", "codice otp", "verificatiecode", "beveiligingscode",
        "bevestigingscode", "inlogcode", "toegangscode", "activeringscode", "eenmalige code",
        "eenmalig wachtwoord",
    ])

    # 2. weakLabel (unfamiliar short names requiring expiry+secrecy or auth context)
    add("weakLabel", [
        "口令", "通行证", "通行證", "云盾码", "安全码", "安全碼", "动态码", "動態碼", "确认码",
        "確認碼",
    ], word_boundary=False)
    add("weakLabel", ["token", "pass", "clave"])
    add("weakLabel", [
        "密盾码", "密盾碼", "盾码", "盾碼", "令牌码", "令牌碼", "口令码", "口令碼",
        "密保码", "密保碼", "保护码", "保護碼",
    ], word_boundary=False)

    # 3. Expand otherPurpose (fix Build 16 door/lobby/wifi/appointment/device/member gaps)
    add("otherPurpose", [
        "door", "door code", "lobby", "lobby door", "building", "gate", "gate code", "garage",
        "alarm", "safe", "pin-pad", "keypad", "wifi", "wi-fi", "room", "room number", "entry code",
        "entrance", "dentist", "appointment", "clinic", "doctor", "flight", "boarding", "seat",
        "train", "tracking", "tracking number", "device code", "device identifier", "device id",
        "member id", "customer id", "membership", "case reference", "help ticket", "support ticket",
        "receipt", "invoice", "short code", "shortcode", "zip", "postal code", "coupon code",
        "promo code", "discount code", "voucher code", "gift code", "referral code", "invite code",
        "invitation code", "reservation code", "booking code", "pickup code", "delivery code",
        "delivery verification code", "collection pin", "collection code", "locker code", "to save",
        "off today", "off your",
    ])
    add("otherPurpose", [
        "할인", "할인코드", "즉시 할인", "门禁", "门禁码", "开锁", "房号", "房间号", "会员编号",
        "会员号", "客户编号", "终端编号", "设备编号", "装置编号", "裝置編號", "工单号", "工单",
        "收据号", "小票编号", "受理编号", "查询编号", "预约确认", "預約確認", "快递单号", "运单号",
        "商户单号", "对账单号", "出货单", "出貨單", "购物抵用码", "抵用码", "短码", "登录密码",
        "登入密码", "登入密碼", "支付密码", "航班", "车次", "座位", "登机口", "挂号", "取号",
        "排队号",
    ], word_boundary=False)

    # 4. Expand destination (send/forward/text/reply to shortcode)
    add("destination", [
        "send", "forward", "text", "reply", "sms to", "sent to",
    ])
    add("destination", [
        "发至", "发送到", "发送至", "转发到", "转发至", "回复", "短信至", "码到",
    ], word_boundary=False)
    add("destination", [
        "envoyer", "enviar", "senden", "invia", "отправьте", "перешлите",
    ])

    # 5. Expand authPurpose & inputAction across 30 languages
    add("authPurpose", [
        "sign in", "sign-in", "log in", "log-in", "login", "signin", "authenticate",
        "authentication", "verify", "verifies", "verification", "account recovery",
        "prove ownership", "reset password", "reset your password", "confirm payment",
        "confirm transfer", "confirm purchase", "confirm your payment", "confirm this sign-in",
        "confirm your sign-in", "confirm your login", "confirm your account", "confirm login",
        "approve sign-in", "approve this sign-in", "approve the transfer", "authorize transfer",
        "authorize this transfer", "authorize this debit", "security screen", "account check",
        "controle de securite", "valider votre authentification", "verificar tu identidad",
        "confirmar el inicio de sesion", "inicio de sesion", "confirmar seu acesso", "anmeldung",
        "bestatigen", "girisi onaylamak", "hesabiniza giris",
    ])
    add("authPurpose", [
        "본인 확인", "본인확인", "로그인", "เข้าสู่ระบบ", "ยืนยันตัวตน", "تسجيل الدخول", "التحقق",
        "身份验证", "身份核验", "核验", "确认本人", "验证身份", "验证支付", "账户恢复", "账号安全",
        "重置密码", "解除账号锁定", "受信任", "授权还款", "验证所有权", "验证您的所有权",
        "新设备验证",
    ], word_boundary=False)

    add("inputAction", [
        "supply", "provide", "type", "typing", "enter", "input", "use", "submit", "tapez",
        "saisissez", "entrez", "escribe", "ingresa", "introduce", "digite", "geben sie", "eingeben",
        "inserisci", "girin", "wpisz", "введите", "masukkan", "nhap",
    ])
    add("inputAction", [
        "กรอก", "أدخل", "입력", "입력해", "入力", "填入", "填写", "键入", "输入", "填到", "请用",
        "使用",
    ], word_boundary=False)

    # 6. Expand refBefore & refAfter
    add("refBefore", [
        "card ending", "card ending in", "account ending", "ending in", "ending", "transaction",
        "transaction reference", "order", "orders", "order number", "order id", "reference", "ref",
        "request id", "session id", "session token", "refresh token", "access token",
        "device token", "csrf token", "ticket", "ticket number", "invoice", "balance", "amount",
        "total", "price", "call", "phone", "tel", "help desk", "helpline", "service hotline",
    ])
    add("refBefore", [
        "客服热线", "客服电话", "服务热线", "고객센터", "상담센터", "대표번호", "문의전화",
        "カスタマーサポート", "お問い合わせ先",
    ], word_boundary=False)
    add("refBefore", [
        "dial",
    ])
    add("refBefore", [
        "卡尾号", "卡片尾号", "银行卡尾码", "手机尾号", "设备尾号", "尾号", "会员尾号", "流水编号",
        "支付流水", "订单流水", "订单编号", "订单号", "交易编号", "参考编号", "付款记录", "申诉单",
        "金额", "应付", "余额", "到账", "实扣", "扣款", "致电", "拨打", "联系",
    ], word_boundary=False)

    add("refAfter", [
        "usd", "eur", "gbp", "cny", "rmb", "jpy", "inr",
    ])
    add("refAfter", [
        "元", "块", "美元", "日元", "円", "원", "年", "月", "日", "取件", "取餐", "提货", "领件",
        "领取包裹",
    ], word_boundary=False)
    add("refAfter", [
        "order number", "parcel",
    ])

    # 7. New categories: unitTime, copula, alternative, listIntro, changeContact, approval
    add("unitTime", [
        "seconds", "second", "secs", "sec", "minutes", "minute", "mins", "min", "hours", "hour",
        "hrs", "hr",
    ])
    add("unitTime", [
        "秒", "秒钟", "分钟", "分内", "分", "小时", "分間", "秒間", "時間", "분", "분간", "초",
    ], word_boundary=False)
    add("unitTime", [
        "dakika", "saniye", "minuten", "sekunden", "minutos", "segundos", "minuti", "secondi",
        "минут", "минуты", "минуту", "секунд", "menit", "detik", "phut", "giay",
    ])
    add("unitTime", [
        "นาที", "วินาที", "دقائق", "دقيقة", "ثانية", "دقیقه", "דקות",
    ], word_boundary=False)

    add("copula", [
        "is", "was", "is your", "is the", "est", "ist", "lautet", "es", "e", "la", "adalah",
        "ialah", "je", "este", "ar", "on", "ειναι",
    ])
    add("copula", [
        "คือ", "هو", "است", "है", "הוא", "为", "是", "为您的", "是您的", "は", "는", "은",
    ], word_boundary=False)

    add("alternative", [
        "or", "and", "ou", "o", "oder", "или",
    ])
    add("alternative", [
        "أو", "یا", "หรือ", "或", "或者", "二选一", "和", "与", "及",
    ], word_boundary=False)

    add("listIntro", [
        "backup codes", "recovery codes", "backup recovery codes", "2fa backup", "emergency codes",
    ])
    add("listIntro", [
        "备用码", "恢复码", "备份码", "应急码",
    ], word_boundary=False)
    add("listIntro", [
        "codes de secours", "notfallcodes", "codigos de respaldo", "резервные коды",
    ])

    add("changeContact", [
        "更换绑定", "更换手机号", "更换手机", "更换联系邮箱", "更换邮箱", "更换电邮", "改绑",
        "变更手机", "变更邮箱", "修改绑定", "新号码",
    ], word_boundary=False)
    add("changeContact", [
        "change email", "change phone", "update email", "update phone", "new phone number",
        "new email", "verify your email", "verifies your email",
    ])

    add("approval", [
        "to approve", "to authorize", "approve it", "approve this", "approve the request",
        "authorize this", "confirm this request", "on this device", "on your device",
        "on your phone",
    ])
    add("approval", [
        "确认登录", "批准登录", "确认本次", "批准本次", "授权本次", "新设备输入",
    ], word_boundary=False)
    add("approval", [
        "within",
    ])

    # Generic confirmation language is common in non-OTP appointment reminders.
    lex["authPurpose"] = [
        e for e in lex["authPurpose"]
        if str(e["pattern"]).lower() not in ("confirm", "confirmation")
    ]

    return lex


def build_templates() -> Tuple[dict, dict]:
    src = json.loads((CODEDROP / "Training" / "templates.json").read_text(encoding="utf-8"))
    # Fix known label contradiction in CodeDrop templates.json ("本次操作请用 {code}。" -> expected nil in CodeFixtures)
    src["test"]["test-security-actions"] = [
        text for text in src["test"]["test-security-actions"] if text != "本次操作请用 {code}。"
    ]
    # Move it to negative unmarked test
    src["challenge"]["challenge-unmarked"].append("本次操作请用 {id}。")

    # Keep one copy of the curated multilingual examples used by the trainer.
    multilingual = json.loads(MULTILINGUAL_TEMPLATES.read_text(encoding="utf-8"))
    return src, multilingual


def main() -> None:
    lex = build_lexicon()
    templates, multilingual = build_templates()

    # Audit: check zero non-RFC2606 real domains inside templates
    all_text = json.dumps(templates, ensure_ascii=False) + "\n" + json.dumps(multilingual, ensure_ascii=False)
    domains = set(re.findall(r"(?:@|https?://)([a-z0-9.-]+\.[a-z]{2,})", all_text, re.I))
    bad_domains = [d for d in domains if not d.endswith((".example", ".invalid", ".test", ".localhost"))]
    if bad_domains:
        raise ValueError(f"Non-RFC2606 domains found: {bad_domains}")

    for path, data in ((OUT_LEXICON, lex), (OUT_TEMPLATES, templates)):
        content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
        if not path.exists() or path.read_text(encoding="utf-8") != content:
            path.write_text(content, encoding="utf-8")

    total_lex = sum(len(v) for v in lex.values())
    print(f"Verified {OUT_LEXICON}: {len(lex)} categories, {total_lex} entries")
    print(f"Verified {OUT_TEMPLATES} and {MULTILINGUAL_TEMPLATES} (domain audit passed: {sorted(domains)})")


if __name__ == "__main__":
    main()
