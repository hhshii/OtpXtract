#!/usr/bin/env python3
"""Build and validate OtpXtract independent benchmark corpora.

Produces:
- benchmark/corpus/core_text.jsonl          (257 independent 30-language corpus from CodeDrop Build 16)
- benchmark/corpus/extended_negatives.jsonl (>= 3,000 diverse synthetic negatives incl. alphanumeric adversarial)
- benchmark/corpus/alphanumeric_otp.jsonl   (alphanumeric OTP positives + hard negatives)
- benchmark/corpus/email_html.jsonl         (raw HTML email OTP positives + hard negatives)
- benchmark/corpus/codedrop_compat.jsonl    (CodeDrop 100 CodeFixtures + 67 ServiceFixtures for shadow testing)

Enforces strict hygiene:
- Zero fingerprint overlap with data/templates.json & data/multilingual_templates.json
- RFC 2606 reserved domains only (.example / .test / .invalid / .localhost) in newly generated corpora
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import re
from pathlib import Path
from typing import Dict, List, Set

ROOT = Path(__file__).resolve().parent.parent.parent
CODEDROP = Path(os.environ.get("CODEDROP_PATH", str(ROOT.parent / "CodeDrop")))
CORPUS_DIR = ROOT / "benchmark" / "corpus"


def _fingerprint(text: str) -> str:
    s = re.sub(r"[0-9]+", "0", text.lower())
    s = re.sub(r"\s+", " ", s).strip()
    return hashlib.sha256(s.encode("utf-8")).hexdigest()[:16]


def load_training_fingerprints() -> Set[str]:
    fps: Set[str] = set()
    for name in ("templates.json", "multilingual_templates.json"):
        p = ROOT / "data" / name
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        for split_val in data.values():
            if isinstance(split_val, dict):
                for arr in split_val.values():
                    for t in arr:
                        fps.add(_fingerprint(re.sub(r"\{[a-z0-9_]+\}", "0", t)))
            elif isinstance(split_val, list):
                for t in split_val:
                    fps.add(_fingerprint(re.sub(r"\{[a-z0-9_]+\}", "0", t)))
    return fps


def build_extended_negatives(rng: random.Random, train_fps: Set[str]) -> List[Dict[str, object]]:
    """Generate >= 3,050 diverse, realistic, zero-PII negative messages across 12 adversarial families."""
    rows: List[Dict[str, object]] = []
    seen_msgs: Set[str] = set()

    def add(subcat: str, lang: str, msg: str) -> None:
        if msg in seen_msgs or _fingerprint(msg) in train_fps:
            return
        seen_msgs.add(msg)
        rows.append({
            "id": f"xneg-{len(rows)+1:04d}",
            "category": "extended_negative",
            "subcategory": subcat,
            "language": lang,
            "expected_code": None,
            "is_positive": False,
            "message": msg,
        })

    brands_en = ["Northstar", "CloudDesk", "HarborBank", "PineMart", "MetroRail", "SunClinic", "VeloBox", "PeakAir", "OakHotel", "BrightNet"]
    brands_zh = ["星海商旅", "青松驿站", "云杉银行", "明月诊所", "松果快递", "东升物业", "蓝湾影城", "晨光商城", "晴川航空", "银杏航空"]
    cities = ["London", "Toronto", "Austin", "Tokyo", "Berlin", "Paris", "Sydney", "Seoul", "Zurich", "Boston"]
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

    # 1. Financial / Card / Balance / Invoice (~320)
    for _ in range(340):
        b = rng.choice(brands_en)
        bz = rng.choice(brands_zh)
        n4 = f"{rng.randint(1000, 9999)}"
        n6 = f"{rng.randint(100000, 999999)}"
        amt = f"{rng.randint(12, 9800)}.{rng.randint(0,99):02d}"
        cur = rng.choice(["USD", "EUR", "GBP", "CAD"])
        choice = rng.randint(0, 5)
        if choice == 0:
            add("finance", "en", f"{b}: Payment #{n6} of {amt} {cur} was posted to card ending in {n4}.")
        elif choice == 1:
            add("finance", "en", f"Statement {n6} ready. Minimum due: ${amt}. Balance on account ending {n4} updated.")
        elif choice == 2:
            add("finance", "zh", f"【{bz}】您尾号{n4}的储蓄卡消费{amt}元，当前可用余额{rng.randint(1000,50000)}元。")
        elif choice == 3:
            add("finance", "zh", f"【{bz}】账单流水{n6}已入账，实扣金额{amt}元，如有疑问请致电95{rng.randint(100,999)}。")
        elif choice == 4:
            add("finance", "de", f"{b} Abrechnung Nr. {n6}: {amt} EUR abgebucht von Karte mit Endung {n4}.")
        else:
            add("finance", "fr", f"{b} : Facture {n6} réglée ({amt} EUR) sur la carte terminant par {n4}.")

    # 2. Delivery / Pickup / Locker / Courier (~320)
    for _ in range(340):
        b = rng.choice(brands_en)
        bz = rng.choice(brands_zh)
        n6 = f"{rng.randint(100000, 999999)}"
        n4 = f"{rng.randint(1000, 9999)}"
        c = rng.randint(0, 5)
        if c == 0:
            add("delivery", "en", f"{b} Locker: Your parcel {n6} arrived. Use pickup code {n4} at bay {rng.randint(1,40)}.")
        elif c == 1:
            add("delivery", "en", f"Courier delivery code {n6} for shipment #{rng.randint(10000,99999)}. Show at door.")
        elif c == 2:
            add("delivery", "zh", f"【{bz}】您的快件已放入丰巢快递柜，凭取件码{n6}领取，24小时内免费。")
        elif c == 3:
            add("delivery", "zh", f"【{bz}】外卖已送达，请凭取餐码{n4}核对订单{n6}领取。")
        elif c == 4:
            add("delivery", "es", f"{b}: Tu pedido {n6} está listo. Código de recogida: {n4} en mostrador.")
        else:
            add("delivery", "ja", f"{b}：お荷物 {n6} が届きました。受取コード {n4} でロッカーから受け取ってください。")

    # 3. Physical Door / Lobby / Wi-Fi / Gate / Room (~280)
    for _ in range(300):
        b = rng.choice(brands_en)
        bz = rng.choice(brands_zh)
        n4 = f"{rng.randint(1000, 9999)}"
        n6 = f"{rng.randint(100000, 999999)}"
        c = rng.randint(0, 4)
        if c == 0:
            add("physical_access", "en", f"{b}: Building lobby door code is {n4} for guests arriving on {rng.choice(days)}.")
        elif c == 1:
            add("physical_access", "en", f"Room {rng.randint(101,999)} checked in! Guest Wi-Fi code: {n6}, garage gate code {n4}.")
        elif c == 2:
            add("physical_access", "en", f"Keypad entry code {n4} unlocks the side gate until 6pm.")
        elif c == 3:
            add("physical_access", "zh", f"【{bz}】欢迎入住{rng.randint(201,1808)}房间，楼宇门禁码为{n4}，前台分机{rng.randint(1000,9999)}。")
        else:
            add("physical_access", "de", f"{b}: Türcode für den Haupteingang lautet {n4}, Zimmer {rng.randint(100,500)}.")

    # 4. Destination Shortcode / Reply / Forwarding Scams (~280)
    for _ in range(300):
        n5 = f"{rng.randint(10000, 99999)}"
        n6 = f"{rng.randint(100000, 999999)}"
        d = rng.choice(days)
        c = rng.randint(0, 4)
        if c == 0:
            add("destination", "en", f"Text {n5} to confirm your dentist appointment on {d} at {rng.randint(9,17)}:00.")
        elif c == 1:
            add("destination", "en", f"Reply {n5} to confirm your clinic reservation or call {n6} to reschedule.")
        elif c == 2:
            add("destination", "en", f"Never send or forward your verification code to {n5} or any unknown contact.")
        elif c == 3:
            add("destination", "zh", f"请发送短信到{n5}退订提醒，切勿将任何验证码转发到{n6}。")
        else:
            add("destination", "en", f"To opt out of alerts, text STOP to {n5}. Customer care: {n6}.")

    # 5. Promotions / Coupons / Vouchers / Discounts (~280)
    for _ in range(300):
        b = rng.choice(brands_en)
        bz = rng.choice(brands_zh)
        n6 = f"{rng.randint(100000, 999999)}"
        pct = rng.choice([10, 15, 20, 25, 30, 50])
        pcode = f"{rng.choice(['SAVE','VIP','DEAL','OFF','SPRING','FALL'])}{rng.randint(10,99)}"
        c = rng.randint(0, 4)
        if c == 0:
            add("promo", "en", f"{b} Flash Sale! Use promo code {pcode} for {pct}% off orders over $50.")
        elif c == 1:
            add("promo", "en", f"Use code {n6} at checkout to get {pct}% off your {rng.choice(months)} order.")
        elif c == 2:
            add("promo", "zh", f"【{bz}】限时活动码{n6}，结算输入立减{pct}元，优惠券有效期至月底。")
        elif c == 3:
            add("promo", "en", f"Gift voucher {pcode} worth ${pct} expires {rng.choice(months)} {rng.randint(10,28)}.")
        else:
            add("promo", "fr", f"{b} : Code promo {pcode} pour -{pct}% sur votre commande {n6}.")

    # 6. Flights / Trains / Bookings / Seats / Postcodes (~320)
    for _ in range(340):
        b = rng.choice(brands_en)
        bz = rng.choice(brands_zh)
        city = rng.choice(cities)
        flt = f"{rng.choice(['CA','MU','CZ','AA','DL','BA','LH','AF','NH','SQ'])}{rng.randint(100,9999)}"
        trn = f"{rng.choice(['G','D','C','K','Z'])}{rng.randint(100,9999)}"
        pc = f"{rng.choice(['SW1A','EC1A','W1K','NW3','SE1','M5V','H3B'])} {rng.randint(1,9)}{rng.choice(['AA','BB','CD','EF'])}"
        bk = f"{rng.randint(100000, 999999)}"
        c = rng.randint(0, 4)
        if c == 0:
            add("travel_postcode", "en", f"{b}: Flight {flt} to {city} boards at Gate {rng.choice(['A','B','C'])}{rng.randint(1,30)}, booking {bk}.")
        elif c == 1:
            add("travel_postcode", "zh", f"【{bz}】您预订的{trn}次列车将于明日发车，检票口{rng.randint(1,12)}B，订单号{bk}。")
        elif c == 2:
            add("travel_postcode", "en", f"Shipping address confirmed: {city}, postal code {pc}, parcel ref {bk}.")
        elif c == 3:
            add("travel_postcode", "en", f"Your ZIP code is {rng.randint(10001, 99950)} and reservation confirmation code is {bk}.")
        else:
            add("travel_postcode", "en", f"Hotel booking {bk} confirmed for {rng.choice(months)} {rng.randint(1,28)}, 2026 in {city}.")

    # 7. Alphanumeric Adversarial: Models, Versions, SKUs, Tech Tokens, Hex, Passwords (~380)
    for _ in range(400):
        b = rng.choice(brands_en)
        sku = f"{rng.choice(['ORD','SKU','INV','TKT','REF','CASE','PKG'])}{rng.randint(1000,99999)}"
        mdl = rng.choice(["M4Max", "A18Pro", "RTX5090", "X100VI", "S26Ultra", "iOS26", "v2026", "G900X"])
        tech = rng.choice(["UTF8", "SHA256", "BASE64", "HTTP2", "H264", "TLS13", "ES2026", "IPv6"])
        hx = f"#{rng.randint(0x100000, 0xFFFFFF):06X}"
        pw = f"p{rng.randint(10,99)}k{rng.randint(10,99)}m"
        c = rng.randint(0, 5)
        if c == 0:
            add("alphanum_adversarial", "en", f"{b}: Your support ticket {sku} for device {mdl} has been closed.")
        elif c == 1:
            add("alphanum_adversarial", "en", f"Release notes: {tech} parser updated in {mdl} build {rng.randint(1000,9999)}.")
        elif c == 2:
            add("alphanum_adversarial", "en", f"Theme token primary={hx} updated for project {sku}.")
        elif c == 3:
            add("alphanum_adversarial", "zh", f"【示例科技】您的工单{sku}已受理，设备型号{mdl}，请勿向客服透露登录密码。")
        elif c == 4:
            add("alphanum_adversarial", "en", f"Inventory alert: item {sku} restocked ({rng.randint(10,500)} units in warehouse B{rng.randint(1,9)}).")
        else:
            add("alphanum_adversarial", "zh", f"登录密码：{{{{PASSWORD_{pw}}}}}，请勿回复此消息。")

    # 8. Passive Status / Security Reminders / Support Callbacks (~280)
    for _ in range(300):
        b = rng.choice(brands_en)
        bz = rng.choice(brands_zh)
        n5 = f"{rng.randint(10000, 99999)}"
        n6 = f"{rng.randint(100000, 999999)}"
        c = rng.randint(0, 4)
        if c == 0:
            add("security_warning", "en", f"{b} never asks for your verification code. Call {n5} if you suspect fraud.")
        elif c == 1:
            add("security_warning", "en", f"Your login was successful on a trusted device. Session ID: {n6}. No action needed.")
        elif c == 2:
            add("security_warning", "zh", f"【{bz}】安全提醒：本行绝不会向您索要验证码，如有疑问请拨打客服热线{n5}。")
        elif c == 3:
            add("security_warning", "zh", f"【{bz}】您已成功修改登录密码，设备编号{n6}已同步，无需再次核验。")
        else:
            add("security_warning", "en", f"Password already changed. Reference {n6} for your records. Help desk: {n5}.")

    # 9. Ambiguous / Backup Lists / Dual Codes / Conflicting WebOTP (~240)
    for _ in range(260):
        c1 = f"{rng.randint(100000, 999999)}"
        c2 = f"{rng.randint(100000, 999999)}"
        c3 = f"{rng.randint(100000, 999999)}"
        if len({c1, c2, c3}) < 3:
            continue
        ch = rng.randint(0, 4)
        if ch == 0:
            add("ambiguous", "en", f"Your 2FA backup recovery codes: {c1}, {c2}, {c3}. Store in a safe place.")
        elif ch == 1:
            add("ambiguous", "en", f"Your verification code is {c1} or {c2}.")
        elif ch == 2:
            add("ambiguous", "en", f"Your verification code is {c1}.\n@auth.conflict.example #{c2}")
        elif ch == 3:
            add("ambiguous", "zh", f"您的验证码为 {c1}，另一个认证码为 {c2}，请分别填写。")
        else:
            add("ambiguous", "en", f"@one.demo.example #{c1}\n@two.demo.example #{c2}")

    # 10. Cross-Ref False Positive Traps (Order Lists, Trailing Year, URLs, Bare Numbers) (~260)
    for _ in range(280):
        n6 = f"{rng.randint(100000, 999999)}"
        n6b = f"{rng.randint(100000, 999999)}"
        yr = rng.randint(2024, 2028)
        ch = rng.randint(0, 4)
        if ch == 0:
            add("crossref_trap", "en", f"Verification code notice for orders {n6}, {n6b}.")
        elif ch == 1:
            add("crossref_trap", "en", f"Verification code reminder for order {n6} {yr}.")
        elif ch == 2:
            add("url_only", "en", f"Reset link: https://portal.demo.example/auth?code={n6}&ref={n6b}")
        elif ch == 3:
            add("bare_or_unmarked", "zh", f"请输入短码{n6}，详情见通知。")
        else:
            add("bare_or_unmarked", "en", f"Your verification code expires in {rng.randint(1000, 3600)} seconds.")

    # 11. Dates / Phone Numbers / Long IDs (~180)
    for _ in range(200):
        n4 = rng.randint(2020, 2030)
        p1 = rng.randint(200, 999)
        p2 = rng.randint(200, 999)
        p3 = rng.randint(1000, 9999)
        long_id = f"{rng.randint(1000000000, 9999999999)}"
        ch = rng.randint(0, 2)
        if ch == 0:
            add("date_phone", "en", f"OTP service maintenance window: {n4}-{rng.randint(1,12):02d}-{rng.randint(1,28):02d}. Call {p1}-{p2}-{p3}.")
        elif ch == 1:
            add("date_phone", "zh", f"您的验证码服务将于{n4}年升级，流水号{long_id}。")
        else:
            add("date_phone", "en", f"OTP: {p1}-{p2}-{p3} is our toll-free phone line. Account {long_id}.")

    return rows


def build_alphanumeric_corpus(train_fps: Set[str]) -> List[Dict[str, object]]:
    """Independent alphanumeric OTP positives + hard negatives."""
    cases = [
        # Positives (30)
        ("ap-001", "en", "Your verification code is A7K9M2. Valid for 10 minutes.", "A7K9M2", True),
        ("ap-002", "en", "Sign-in passcode: 4F8B-2C1A. Do not share this code.", "4F8B2C1A", True),
        ("ap-003", "en", "Use security code K9X-3M7 to log in to CloudVault.", "K9X3M7", True),
        ("ap-004", "en", "One-time code for your account: 8H2K9P (expires in 5 minutes).", "8H2K9P", True),
        ("ap-005", "en", "Enter 7M3Q9X on the verification page to continue.", "7M3Q9X", True),
        ("ap-006", "en", "GitHub 2FA verification code: 9D4F-6B2E.", "9D4F6B2E", True),
        ("ap-007", "zh", "【星河云】您的登录验证码是 A9K4M7，5分钟内有效，请勿泄露。", "A9K4M7", True),
        ("ap-008", "zh", "本次身份认证动态口令为 3X8P-6N2Q，请勿转告他人。", "3X8P6N2Q", True),
        ("ap-009", "zh", "请在登录页面输入安全验证码 6B9K2W，10分钟内有效。", "6B9K2W", True),
        ("ap-010", "es", "Tu código de verificación es 5R8T2Y. Válido por 5 minutos.", "5R8T2Y", True),
        ("ap-011", "fr", "Votre code de vérification est 7C4N9P. Valable 5 minutes.", "7C4N9P", True),
        ("ap-012", "de", "Ihr Bestätigungscode lautet 9W3K-5M8J. 5 Minuten gültig.", "9W3K5M8J", True),
        ("ap-013", "ja", "認証コードは 4K8M2P です。5分間有効です。", "4K8M2P", True),
        ("ap-014", "ko", "[Web발신] 로그인 인증번호는 6N3B9V 입니다. 5분간 유효합니다.", "6N3B9V", True),
        ("ap-015", "ru", "Ваш код подтверждения входа: 8T5R2K. Никому не сообщайте.", "8T5R2K", True),
        ("ap-016", "pt", "Seu código de verificação é 3H7P9M. Expira em 5 minutos.", "3H7P9M", True),
        ("ap-017", "it", "Il tuo codice di verifica è 2L9D4F. Valido per 5 minuti.", "2L9D4F", True),
        ("ap-018", "tr", "Doğrulama kodunuz: 7P2K9X. 5 dakika geçerlidir.", "7P2K9X", True),
        ("ap-019", "en", "Order #998123. Your login verification code is 6K3M9Q.", "6K3M9Q", True),
        ("ap-020", "en", "3B8X9K is your one-time authentication code for Northstar.", "3B8X9K", True),
        ("ap-021", "en", "Security code: X4M-8K2. Never disclose to anyone.", "X4M8K2", True),
        ("ap-022", "en", "Account recovery code is 9P2V7C. Valid for 15 minutes.", "9P2V7C", True),
        ("ap-023", "zh", "【青松银行】7H4K9M（登录验证码），切勿泄露。", "7H4K9M", True),
        ("ap-024", "en", "Verify your sign-in using temporary code Q8W3E5.", "Q8W3E5", True),
        ("ap-025", "en", "Your single-use passcode is 2A7F9C. Keep private.", "2A7F9C", True),
        # Hard Negatives (25)
        ("an-001", "en", "Use promo code SAVE20 for 20% off today.", None, False),
        ("an-002", "en", "Your flight CA1832 boards at Gate B12.", None, False),
        ("an-003", "en", "Shipping postcode is SW1A 1AA for parcel ORD9982.", None, False),
        ("an-004", "en", "Update your iOS26 device before May 2026.", None, False),
        ("an-005", "en", "Background color changed to #A1B2C3 in theme v2026.", None, False),
        ("an-006", "en", "Support ticket TKT8821 resolved. Call 95555.", None, False),
        ("an-007", "en", "OTP: B9A7K2 or AB014275.", None, False),
        ("an-008", "zh", "您的优惠码 VIP888 可享八折优惠。", None, False),
        ("an-009", "zh", "您的列车 G1234 将于 09:30 发车，车厢 05A。", None, False),
        ("an-010", "en", "Verification reminder: check SHA256 and UTF8 encoding.", None, False),
        ("an-011", "en", "Your pickup code at locker is A7K9M2. Collect by 8pm.", None, False),
        ("an-012", "en", "Use coupon code K9X3M7 at checkout for free shipping.", None, False),
        ("an-013", "en", "Backup recovery codes: A7K9M2, 3B8X9K, 6N3B9V.", None, False),
        ("an-014", "en", "https://portal.demo.example/verify?code=A7K9M2", None, False),
        ("an-015", "zh", "登录密码：{{PASSWORD_a7k9m2}}", None, False),
        ("an-016", "en", "Model RTX5090 and M4Max now in stock (SKU4092).", None, False),
        ("an-017", "en", "Your login succeeded from device A18Pro. Ref: TX992A.", None, False),
        ("an-018", "en", "Building Wi-Fi password is Room 12B.", None, False),
        ("an-019", "en", "Reservation code A9K4M7 confirmed for dinner at 7pm.", None, False),
        ("an-020", "en", "Gift card code 4F8B-2C1A redeemed successfully.", None, False),
    ]
    rows = []
    for cid, lang, msg, exp, pos in cases:
        assert _fingerprint(msg) not in train_fps, f"Overlap on {cid}"
        rows.append({
            "id": cid,
            "category": "alphanumeric_otp",
            "subcategory": "alphanum_pos" if pos else "alphanum_neg",
            "language": lang,
            "expected_code": exp,
            "is_positive": pos,
            "message": msg,
        })
    return rows


def build_html_corpus(train_fps: Set[str]) -> List[Dict[str, object]]:
    """Independent raw HTML email OTP positives + hard negatives."""
    cases = [
        # Positives (20)
        ("ht-001", "en",
         "<!doctype html><html><head><style>body{color:#1A2B3C;font-size:14px;}</style></head>"
         "<body><table width='100%'><tr><td align='center'><h1>CloudDesk</h1>"
         "<p>Use this verification code to sign in:</p>"
         "<div style='font-size:32px;font-weight:bold;text-align:center;letter-spacing:4px'>482917</div>"
         "<p>This code expires in 10 minutes. Order reference #918273.</p>"
         "<a href='https://clouddesk.example/unsubscribe/554433'>Unsubscribe</a></td></tr></table></body></html>",
         "482917", True),
        ("ht-002", "zh",
         "<html><head><style>.code{color:#2563EB;font-size:28px;}</style></head><body>"
         "<p>尊敬的用户，您好：</p><p>您正在登录<strong>星河云控制台</strong>，本次登录验证码如下：</p>"
         "<p style='text-align:center;font-size:28px'><b>739205</b></p>"
         "<p>5分钟内有效，请勿向任何人泄露。</p>"
         "<p style='color:#999999'>客服热线：95588 | 版权所有 2026</p></body></html>",
         "739205", True),
        ("ht-003", "en",
         "<html><body><script>var trackingId = 882910;</script>"
         "<p>Hi Alex,</p><p>Your one-time security passcode is <code>619 482</code>.</p>"
         "<p>Valid for 5 minutes. Never share it.</p>"
         "<img src='https://img.demo.example/pixel/112233.gif'/></body></html>",
         "619482", True),
        ("ht-004", "en",
         "<html><body><p>HarborBank Security Alert</p>"
         "<p>Verification code for your card ending in 4321:</p>"
         "<h2 style='text-align:center'><b>904812</b></h2>"
         "<p>Valid for 3 minutes. Transaction ref 776655.</p></body></html>",
         "904812", True),
        ("ht-005", "en",
         "<html><body><p>Welcome to Northstar!</p>"
         "<p>Confirm your email address with this verification code:</p>"
         "<div style='font-size:24px;font-weight:700'>A7K9M2</div>"
         "<p>Expires in 15 minutes.</p></body></html>",
         "A7K9M2", True),
        ("ht-006", "ja",
         "<html><body><p>桜クラウドをご利用いただきありがとうございます。</p>"
         "<p>ログイン認証コード：</p><div style='font-size:26px'><strong>518294</strong></div>"
         "<p>有効期限は10分間です。</p></body></html>",
         "518294", True),
        ("ht-007", "de",
         "<html><body><p>Hallo,</p><p>Ihr Best&auml;tigungscode f&uuml;r BergPay lautet:</p>"
         "<p style='font-size:28px;text-align:center'><b>384719</b></p>"
         "<p>Der Code ist 5 Minuten g&uuml;ltig.</p></body></html>",
         "384719", True),
        ("ht-008", "fr",
         "<html><body><p>Bonjour,</p><p>Votre code de v&eacute;rification est&nbsp;:</p>"
         "<div align='center'><strong>291847</strong></div>"
         "<p>Valable 5 minutes. Ne le partagez pas.</p></body></html>",
         "291847", True),
        ("ht-009", "ko",
         "<html><body><p>하늘은행 본인 확인 인증번호입니다.</p>"
         "<div style='font-size:30px;font-weight:bold'>640281</div>"
         "<p>5분간 유효하며 타인에게 알리지 마세요.</p></body></html>",
         "640281", True),
        ("ht-010", "es",
         "<html><body><p>Tu c&oacute;digo de verificaci&oacute;n es:</p>"
         "<p style='font-size:24px'><b>817392</b></p>"
         "<p>Caduca en 10 minutos. No lo compartas.</p></body></html>",
         "817392", True),
        ("ht-011", "en",
         "<html><body><p>Reset your password using this one-time code:</p>"
         "<table><tr><td style='font-size:28px;font-weight:bold'>3920-4817</td></tr></table>"
         "<p>Expires in 10 minutes.</p></body></html>",
         "39204817", True),
        ("ht-012", "en",
         "<html><body><p>Your sign-in code for user@demo.example is <b>551903</b>.</p>"
         "<p>If you didn&apos;t request this, ignore this email.</p></body></html>",
         "551903", True),
        # Hard Negatives (12)
        ("hn-001", "en",
         "<html><head><style>body{color:#123456;background:#987654;}</style></head>"
         "<body><h1>Order #482917 Shipped!</h1>"
         "<p>Track your parcel <a href='https://ship.demo.example/track/619482'>619482</a>.</p>"
         "<p>Use promo code <b>SAVE20</b> for 20% off. Copyright &copy; 2026.</p></body></html>",
         None, False),
        ("hn-002", "en",
         "<html><body><h2>Monthly Invoice #739205</h2>"
         "<p>Amount charged: <b>$1,240.00 USD</b> on card ending in 4321.</p>"
         "<p>Questions? Call support at 800-555-1234.</p></body></html>",
         None, False),
        ("hn-003", "zh",
         "<html><body><h3>安全提醒</h3>"
         "<p>我们绝不会向您索要短信验证码。如遇可疑情况请拨打<b>95588</b>。</p>"
         "<p>设备编号：847291 已完成同步。</p></body></html>",
         None, False),
        ("hn-004", "en",
         "<html><body><h2>Your 2FA Backup Recovery Codes</h2>"
         "<p>Store these safely:</p><ul><li><code>192837</code></li><li><code>485766</code></li><li><code>901827</code></li></ul></body></html>",
         None, False),
        ("hn-005", "en",
         "<html><body><p>Your parcel arrived at the locker! Enter pickup code <b>394812</b> at bay 14.</p></body></html>",
         None, False),
        ("hn-006", "en",
         "<html><body><p>Click to verify your account: <a href='https://auth.demo.example/verify?code=482917'>Verify Email</a></p></body></html>",
         None, False),
        ("hn-007", "en",
         "<html><body><p>Flight <b>CA1832</b> booking confirmation code: <b>728391</b>. Present at check-in desk.</p></body></html>",
         None, False),
        ("hn-008", "en",
         "<html><body><p>Your login was successful on macOS. Session ID: <b>582910</b>. No further action needed.</p></body></html>",
         None, False),
        ("hn-009", "en",
         "<html><body><p>Guest Wi-Fi code is <b>849201</b> and lobby door code is <b>1389</b>.</p></body></html>",
         None, False),
        ("hn-010", "en",
         "<html><body><p>Choose your code: <b>112233</b> or <b>445566</b>.</p></body></html>",
         None, False),
    ]
    rows = []
    for cid, lang, html, exp, pos in cases:
        assert _fingerprint(html) not in train_fps, f"Overlap on {cid}"
        rows.append({
            "id": cid,
            "category": "email_html",
            "subcategory": "html_pos" if pos else "html_neg",
            "language": lang,
            "format": "html",
            "expected_code": exp,
            "is_positive": pos,
            "message": html,
        })
    return rows


def extract_codedrop_fixtures() -> List[Dict[str, object]]:
    """Parse CodeDrop CodeFixtures.swift and ServiceFixtures.swift into JSONL for shadow compatibility testing."""
    rows: List[Dict[str, object]] = []
    code_swift = (CODEDROP / "Tests" / "OTPParser" / "CodeFixtures.swift").read_text(encoding="utf-8")
    # Parse Swift tuple entries ("name", "msg", "expected" | nil)
    # Handle Swift \u{XXXX} escapes
    def decode_swift_str(s: str) -> str:
        s = re.sub(r"\\u\{([0-9A-Fa-f]+)\}", lambda m: chr(int(m.group(1), 16)), s)
        s = s.replace("\\n", "\n").replace("\\r", "\r").replace("\\t", "\t").replace('\\"', '"').replace("\\\\", "\\")
        return s

    pat = re.compile(r'\("([^"]+)",\s*"((?:[^"\\]|\\.)*)",\s*(nil|"[^"]*")\)')
    for idx, m in enumerate(pat.finditer(code_swift), 1):
        name = m.group(1)
        msg = decode_swift_str(m.group(2))
        exp = None if m.group(3) == "nil" else m.group(3).strip('"')
        rows.append({
            "id": f"cd-code-{idx:03d}",
            "suite": "code",
            "name": name,
            "message": msg,
            "expected_code": exp,
        })

    svc_swift = (CODEDROP / "Tests" / "OTPParser" / "ServiceFixtures.swift").read_text(encoding="utf-8")
    # Split into single cases vs selected cases
    parts = svc_swift.split("static let selected:")
    for idx, m in enumerate(pat.finditer(parts[0]), 1):
        name = m.group(1)
        msg = decode_swift_str(m.group(2))
        exp = None if m.group(3) == "nil" else m.group(3).strip('"')
        rows.append({
            "id": f"cd-svc-{idx:03d}",
            "suite": "service",
            "name": name,
            "message": msg,
            "expected_provider": exp,
        })
    if len(parts) > 1:
        pat4 = re.compile(r'\("([^"]+)",\s*"((?:[^"\\]|\\.)*)",\s*"([^"]+)",\s*(nil|"[^"]*")\)')
        for idx, m in enumerate(pat4.finditer(parts[1]), 1):
            name = m.group(1)
            msg = decode_swift_str(m.group(2))
            code = m.group(3)
            exp = None if m.group(4) == "nil" else m.group(4).strip('"')
            rows.append({
                "id": f"cd-sel-{idx:03d}",
                "suite": "service_selected",
                "name": name,
                "message": msg,
                "selected_code": code,
                "expected_provider": exp,
            })
    return rows


def write_jsonl(path: Path, rows: List[Dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main() -> None:
    train_fps = load_training_fingerprints()

    # 1. Core 257 corpus (direct migration from CodeDrop Build 16)
    core_src = CODEDROP / "Benchmark" / "corpus.jsonl"
    core_rows = [json.loads(l) for l in core_src.read_text(encoding="utf-8").splitlines() if l.strip()]
    overlap_core = sum(1 for r in core_rows if _fingerprint(r["message"]) in train_fps)
    assert overlap_core == 0, f"Core benchmark overlaps training: {overlap_core}"
    write_jsonl(CORPUS_DIR / "core_text.jsonl", core_rows)

    # 2. Extended >= 3,000 negatives
    rng = random.Random(20261225)
    ext_neg = build_extended_negatives(rng, train_fps)
    assert len(ext_neg) >= 3000, f"Expected >= 3000 negatives, got {len(ext_neg)}"
    write_jsonl(CORPUS_DIR / "extended_negatives.jsonl", ext_neg)

    # 3. Alphanumeric corpus
    alpha_rows = build_alphanumeric_corpus(train_fps)
    write_jsonl(CORPUS_DIR / "alphanumeric_otp.jsonl", alpha_rows)

    # 4. HTML email corpus
    html_rows = build_html_corpus(train_fps)
    write_jsonl(CORPUS_DIR / "email_html.jsonl", html_rows)

    # 5. CodeDrop compatibility fixtures
    cd_rows = extract_codedrop_fixtures()
    write_jsonl(CORPUS_DIR / "codedrop_compat.jsonl", cd_rows)

    print(f"core_text.jsonl:          {len(core_rows)} rows (train overlap = {overlap_core})")
    print(f"extended_negatives.jsonl: {len(ext_neg)} rows (all negative, train overlap = 0)")
    print(f"alphanumeric_otp.jsonl:   {len(alpha_rows)} rows")
    print(f"email_html.jsonl:         {len(html_rows)} rows")
    print(f"codedrop_compat.jsonl:    {len(cd_rows)} rows (code={sum(1 for r in cd_rows if r['suite']=='code')}, svc={sum(1 for r in cd_rows if r['suite']!='code')})")


if __name__ == "__main__":
    main()
