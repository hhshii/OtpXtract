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
from typing import Dict, List, Set, Tuple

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

    # 12. Developer / Infra / Git / IP:Port / SMS-Retriever Hash Alerts (~550)
    for _ in range(580):
        b = rng.choice(brands_en)
        ip = f"{rng.randint(10, 223)}.{rng.randint(0, 255)}.{rng.randint(0, 255)}.{rng.randint(1, 254)}"
        port = rng.randint(1024, 65535)
        sha7 = f"{rng.randint(0x1000000, 0xFFFFFFF):07x}"
        pr = rng.randint(1000, 99999)
        ret_hash = "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/") for _ in range(11))
        ch = rng.randint(0, 4)
        if ch == 0:
            add("dev_infra", "en", f"{b} CI: Build #{pr} passed on commit {sha7} (node {ip}:{port}).")
        elif ch == 1:
            add("dev_infra", "en", f"SSH alert: login succeeded from {ip} port {port}. Key fingerprint {sha7}.")
        elif ch == 2:
            add("dev_infra", "en", f"PR #{pr} merged into release/v2026.{rng.randint(1,12)}. Artifact checksum {sha7}.")
        elif ch == 3:
            add("dev_infra", "en", f"<#> {b} notice: maintenance scheduled at 03:00 UTC. App signature {ret_hash}")
        else:
            add("dev_infra", "en", f"Database cluster replica-{rng.randint(1000,9999)} synced {rng.randint(10000,999999)} rows in {rng.randint(100,9999)}ms.")

    # 13. Multilingual Non-OTP Notifications (14 languages, ~650)
    ml_neg_templates = [
        ("ja", "【さくら通販】ご注文番号 {n6} の商品を発送しました。お問い合わせ番号 {n8}。"),
        ("ja", "【くも銀行】カード末尾 {n4} で {amt}円のご利用がありました。残高は {amt2}円です。"),
        ("ko", "[Web발신] 하늘택배 송장번호 {n8} 배송완료. 보관함 번호 {n4}에서 수령하세요."),
        ("ko", "[국외발신] 카드 {n4} 승인 {amt}원 완료. 고객센터 1588-{n4}."),
        ("de", "BergShop: Ihre Bestellung Nr. {n6} über {amt} EUR wurde versandt. Paket {n8}."),
        ("fr", "VeloPay : Paiement de {amt} EUR accepté sur la carte terminant par {n4}. Réf {n6}."),
        ("es", "SolEnvío: Tu pedido #{n6} fue entregado. Total pagado: {amt} EUR. Soporte: 900 {n6}."),
        ("pt", "NuvemBank: Compra aprovada de R$ {amt} no cartão final {n4}. Protocolo {n6}."),
        ("it", "LagoStore: Ordine {n6} spedito con corriere. Codice tracking {n8}. Totale {amt} EUR."),
        ("ru", "ЗвездаБанк: Покупка {amt} RUB по карте *{n4}. Баланс {amt2} RUB. Номер операции {n6}."),
        ("tr", "YıldızKargo: {n6} numaralı siparişiniz teslim edildi. Tutar: {amt} TL. Müşteri hizmetleri {n5}."),
        ("pl", "ChmuraSklep: Zamówienie nr {n6} na kwotę {amt} PLN zostało wysłane. Paczka {n8}."),
        ("id", "AwanMart: Pesanan #{n6} sebesar Rp {amt} telah dikirim. Resi {n8}."),
        ("vi", "MayShop: Don hang #{n6} tri gia {amt} VND da giao thanh cong. Tong dai 1900 {n4}."),
        ("th", "เมฆช็อป: คำสั่งซื้อ #{n6} ยอด {amt} บาท จัดส่งแล้ว เลขพัสดุ {n8}"),
        ("ar", "متجر السحاب: تم شحن الطلب رقم {n6} بمبلغ {amt} ريال. البطاقة المنتهية بـ {n4}."),
        ("nl", "WolkShop: Bestelling #{n6} van {amt} EUR is verzonden. Pakketcode {n8}."),
    ]
    for _ in range(700):
        lang, tmpl = rng.choice(ml_neg_templates)
        msg = tmpl.format(
            n4=rng.randint(1000, 9999),
            n5=rng.randint(10000, 99999),
            n6=rng.randint(100000, 999999),
            n8=rng.randint(10000000, 99999999),
            amt=rng.randint(120, 9999),
            amt2=rng.randint(1000, 99999),
        )
        add("multilingual_neg", lang, msg)

    # 14. Calendar / Appointments / 2FA Guides / Marketing Footers (~480)
    for _ in range(520):
        b = rng.choice(brands_en)
        bz = rng.choice(brands_zh)
        n4 = rng.randint(1000, 9999)
        n6 = rng.randint(100000, 999999)
        ch = rng.randint(0, 4)
        if ch == 0:
            add("calendar_guide", "en", f"Reminder: Dental appointment confirmed for {rng.choice(months)} {rng.randint(1,28)}, 2026 at Suite {n4}. Ref #{n6}.")
        elif ch == 1:
            add("calendar_guide", "en", f"Tip from {b}: enable 2FA in Settings > Security. Never share a 6-digit verification code with callers. Help: 800-555-{n4}.")
        elif ch == 2:
            add("calendar_guide", "zh", f"【{bz}】取餐码 {n4}，您的咖啡已制作完成，请前往3号柜台凭号领取，订单号 {n6}。")
        elif ch == 3:
            add("calendar_guide", "zh", f"【{bz}】菜鸟驿站提醒：您的包裹已到达，请凭取件码 {n6} 到西门丰巢柜领取，超时将收费。")
        else:
            add("calendar_guide", "en", f"{b} Rewards: you earned {rng.randint(1000, 9999)} points on receipt #{n6}. Text STOP to 74829 to opt out.")

    return rows


def build_alphanumeric_corpus(train_fps: Set[str]) -> List[Dict[str, object]]:
    """Expanded independent alphanumeric OTP positives (100) + hard negatives (80)."""
    hand_cases = [
        # Hand-crafted multilingual positives (35)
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
        ("ap-026", "pl", "Twój kod weryfikacyjny to 8M4K2P. Ważny przez 5 minut.", "8M4K2P", True),
        ("ap-027", "nl", "Uw verificatiecode is 6R9T-3W2K. Geldig voor 10 minuten.", "6R9T3W2K", True),
        ("ap-028", "id", "Kode verifikasi login Anda adalah 5H8N2K. Berlaku 5 menit.", "5H8N2K", True),
        ("ap-029", "vi", "Mã xác minh đăng nhập của bạn là 9C2P7M. Hiệu lực 5 phút.", "9C2P7M", True),
        ("ap-030", "ar", "رمز التحقق الخاص بك لتسجيل الدخول هو 7K4M9P. صالح لمدة 5 دقائق.", "7K4M9P", True),
        ("ap-031", "zh-Hant", "【星河銀行】您的登入驗證碼為 4N8K-2P6R，請於5分鐘內輸入。", "4N8K2P6R", True),
        ("ap-032", "en", "Verification code for card ending in 4321: 9X4K2M. Expires in 3 minutes.", "9X4K2M", True),
        ("ap-033", "en", "CloudVault login OTP: 5B2K9 (5 chars). Do not share.", "5B2K9", True),
        ("ap-034", "en", "Your 7-character authentication code is K8M3P9X.", "K8M3P9X", True),
        ("ap-035", "en", "Northstar security OTP: m7K9p2 (case-insensitive). Valid for 5 minutes.", "M7K9P2", True),
        # Hand-crafted hard negatives (35)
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
        ("an-021", "en", "Your verification failed due to OAuth2 / TLS13 handshake error.", None, False),
        ("an-022", "en", "App hash FA+9qCX9VSu registered for SMS Retriever API.", None, False),
        ("an-023", "en", "Discount code SPRING26 saves $25 on orders over $100.", None, False),
        ("an-024", "en", "Package tracking ID 1Z999AA1 delivered to front porch.", None, False),
        ("an-025", "zh", "【星河商城】会员折扣码 DEAL2026 已发放至您的卡包。", None, False),
        ("an-026", "en", "Hotel booking confirmation code 7K9M2P for check-in on Friday.", None, False),
        ("an-027", "de", "Ihr Gutscheincode SPARE20 gilt bis Sonntag.", None, False),
        ("an-028", "fr", "Votre code promo HIVER26 est valable sur tout le site.", None, False),
        ("an-029", "es", "Código de descuento VERANO25 aplicado en tu pedido ORD8291.", None, False),
        ("an-030", "en", "Verification notice for orders 9X4K2M, 3B8P7Q.", None, False),
        ("an-031", "en", "Your API key prefix is pk_test_9A7K2M. Rotate every 90 days.", None, False),
        ("an-032", "en", "License plate 7ABC234 parked in Garage Level B2.", None, False),
        ("an-033", "en", "Verification service upgraded to v2.4.1 on k8s cluster ec2.", None, False),
        ("an-034", "en", "Your 2FA recovery codes are 4F8B-2C1A, 9D4F-6B2E, 3X8P-6N2Q.", None, False),
        ("an-035", "zh", "安全提醒：客服绝不会索要动态码，工单编号 CASE8K2M 已关闭。", None, False),
    ]

    # Deterministically synthesize +65 multilingual alphanumeric positives and +45 adversarial negatives
    rng = random.Random(20260711)
    alpha_chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    def mk_alpha(length: int, hyphen: bool = False) -> Tuple[str, str]:
        while True:
            s = "".join(rng.choice(alpha_chars) for _ in range(length))
            nd = sum(1 for c in s if "0" <= c <= "9")
            nl = length - nd
            tr = sum(1 for a, b in zip(s, s[1:]) if ("0" <= a <= "9") != ("0" <= b <= "9"))
            if nd >= 2 and nl >= 2 and tr >= 2:
                raw_s = (s[:length // 2] + "-" + s[length // 2:]) if (hyphen and length in (6, 8)) else s
                return raw_s, s

    pos_tmpls = [
        ("en", "Northstar: Your sign-in verification code is {c}. Expires in {m} minutes. Ref #{ref}."),
        ("en", "Use OTP {c} to confirm your login to HarborPay. Do not share with anyone."),
        ("en", "Security passcode for your account is {c} (valid {m} min). Support: 800-555-{p4}."),
        ("en", "CloudDesk login confirmation code: {c}. If you did not request this, ignore."),
        ("zh", "【星河云】您的安全验证码为 {c}，{m}分钟内有效，请勿向他人泄露。订单尾号{p4}。"),
        ("zh", "【青松科技】登录动态码：{c}，请在页面输入完成验证。"),
        ("ja", "【さくら雲】ログイン認証コードは {c} です。{m}分間有効です。"),
        ("ko", "[Web발신] 구름은행 본인인증번호는 {c} 입니다. {m}분 이내 입력해주세요."),
        ("de", "BergPay: Ihr Einmal-Bestätigungscode lautet {c}. Gültig für {m} Minuten."),
        ("fr", "VeloCloud : Votre code de sécurité unique est {c}. Valable {m} minutes."),
        ("es", "SolBank: Tu código de seguridad de un solo uso es {c}. Expira en {m} minutos."),
        ("pt", "NuvemPay: Use o código de verificação {c} para entrar. Válido por {m} minutos."),
        ("it", "LagoBank: Il codice di sicurezza per accedere è {c}. Scade tra {m} minuti."),
        ("ru", "ЗвездаКлауд: Одноразовый код подтверждения: {c}. Действителен {m} минут."),
        ("tr", "YıldızPay: Giriş doğrulama kodunuz {c}. {m} dakika boyunca geçerlidir."),
    ]
    neg_tmpls = [
        ("en", "Promo alert: apply coupon code {c} at checkout for 15% off order #{ref}."),
        ("en", "Shipping update: parcel locker pickup code {c} ready at Station {p4}."),
        ("en", "Your flight booking reference {c} is confirmed. Departure gate B{m}."),
        ("en", "Login succeeded from new device. Session token {c}. No action needed."),
        ("en", "2FA backup codes generated: {c}, {c2}, {c3}. Store offline."),
        ("en", "Click https://auth.demo.example/confirm?token={c} to finish setup."),
        ("zh", "【星河商城】您的快递已到驿站，取件码 {c}，请于今晚前凭码取件。"),
        ("zh", "【青松生活】限时折扣码 {c}，满100立减20，订单号 {ref}。"),
        ("en", "Choose one verification code: {c} or {c2}."),
    ]

    rows = []
    seen = set()
    for cid, lang, msg, exp, pos in hand_cases:
        assert _fingerprint(msg) not in train_fps, f"Overlap on {cid}"
        seen.add(msg)
        rows.append({
            "id": cid, "category": "alphanumeric_otp",
            "subcategory": "alphanum_pos" if pos else "alphanum_neg",
            "language": lang, "expected_code": exp, "is_positive": pos, "message": msg,
        })

    p_idx = len([r for r in rows if r["is_positive"]]) + 1
    for i in range(65):
        lang, tmpl = pos_tmpls[i % len(pos_tmpls)]
        length = [6, 8, 6, 7, 5, 8][i % 6]
        raw_c, exp_c = mk_alpha(length, hyphen=(i % 3 == 1))
        msg = tmpl.format(c=raw_c, m=rng.choice([3, 5, 10, 15]), ref=rng.randint(100000, 999999), p4=rng.randint(1000, 9999))
        if msg in seen or _fingerprint(msg) in train_fps:
            continue
        seen.add(msg)
        rows.append({
            "id": f"ap-{p_idx:03d}", "category": "alphanumeric_otp", "subcategory": "alphanum_pos",
            "language": lang, "expected_code": exp_c, "is_positive": True, "message": msg,
        })
        p_idx += 1

    n_idx = len([r for r in rows if not r["is_positive"]]) + 1
    for i in range(45):
        lang, tmpl = neg_tmpls[i % len(neg_tmpls)]
        c1, _ = mk_alpha(6, hyphen=(i % 4 == 0))
        c2, _ = mk_alpha(6, hyphen=False)
        c3, _ = mk_alpha(6, hyphen=False)
        msg = tmpl.format(c=c1, c2=c2, c3=c3, m=rng.randint(1, 25), ref=rng.randint(100000, 999999), p4=rng.randint(1000, 9999))
        if msg in seen or _fingerprint(msg) in train_fps:
            continue
        seen.add(msg)
        rows.append({
            "id": f"an-{n_idx:03d}", "category": "alphanumeric_otp", "subcategory": "alphanum_neg",
            "language": lang, "expected_code": None, "is_positive": False, "message": msg,
        })
        n_idx += 1

    return rows


def build_html_corpus(train_fps: Set[str]) -> List[Dict[str, object]]:
    """Expanded independent raw HTML email OTP positives (70) + hard negatives (50)."""
    hand_cases = [
        # Positives (20 hand-crafted diverse layouts)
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
        ("ht-013", "en",
         "<!doctype html><html><head><style>.h{color:#482917;width:600px;padding:16px 24px;}</style></head>"
         "<body><!--[if mso]><table width='600'><tr><td><![endif]-->"
         "<table width='600' cellpadding='0' cellspacing='0'><tr><td align='center'>"
         "<p>Enter the following verification code to complete sign-in:</p>"
         "<pre style='font-size:34px;font-weight:700;text-align:center'>004829</pre>"
         "<p>Valid for 10 minutes. HarborPay Inc., 540 Market St Suite 4020, CA 94107. &copy; 2026</p>"
         "<a href='https://harborpay.example/optout/889900'>Manage preferences</a>"
         "</td></tr></table><!--[if mso]></td></tr></table><![endif]--></body></html>",
         "004829", True),
        ("ht-014", "ar",
         "<html dir='rtl'><body><table width='100%'><tr><td align='center'>"
         "<p>رمز التحقق الخاص بك لتسجيل الدخول هو:</p>"
         "<div style='font-size:32px;font-weight:bold'>٤٨٢٩١٧</div>"
         "<p>صالح لمدة 5 دقائق. لا تشاركه مع أحد.</p>"
         "</td></tr></table></body></html>",
         "482917", True),
        ("ht-015", "en",
         "<html><body><p>Your numeric entity verification code is <b>&#48;&#57;&#52;&#49;&#56;&#50;</b>.</p>"
         "<p>Expires in 5 minutes.</p></body></html>",
         "094182", True),
        ("ht-016", "pt",
         "<html><body><p>Ol&aacute;, seu c&oacute;digo de verifica&ccedil;&atilde;o:</p>"
         "<div style='font-size:28px;font-weight:bold;text-align:center'>719384</div>"
         "<p>Expira em 5 minutos. Pedido #602918.</p></body></html>",
         "719384", True),
        ("ht-017", "it",
         "<html><body><p>Il tuo codice di verifica monouso:</p>"
         "<p style='font-size:30px'><strong>842 916</strong></p>"
         "<p>Valido per 10 minuti. Non condividerlo.</p></body></html>",
         "842916", True),
        ("ht-018", "ru",
         "<html><body><p>Ваш одноразовый код подтверждения входа:</p>"
         "<div style='font-size:28px;font-weight:bold'>936104</div>"
         "<p>Код действует 5 минут. Служба поддержки: 8-800-555-3535.</p></body></html>",
         "936104", True),
        ("ht-019", "tr",
         "<html><body><p>Giriş doğrulama kodunuz aşağıdadır:</p>"
         "<div style='font-size:28px;font-weight:bold'>508271</div>"
         "<p>5 dakika içinde geçerliliğini yitirir.</p></body></html>",
         "508271", True),
        ("ht-020", "en",
         "<html><body><p>Your two-factor authentication code is:</p>"
         "<div style='font-size:26px;font-weight:bold;text-align:center'><code>4F8B-2C1A</code></div>"
         "<p>Expires in 5 minutes. Support phone: 800-555-1920.</p></body></html>",
         "4F8B2C1A", True),
        # Hard Negatives (15 hand-crafted)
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
        ("hn-011", "en",
         "<html><body><h2>Flash Sale!</h2><p>Use discount code <span style='font-size:32px;font-weight:bold'>VIP2026</span> at checkout for 30% off.</p></body></html>",
         None, False),
        ("hn-012", "en",
         "<html><body><p>Your password was changed successfully. Ticket reference <b>#829104</b>. If this wasn't you, call 800-555-0199.</p></body></html>",
         None, False),
        ("hn-013", "zh",
         "<html><body><p>您的菜鸟驿站包裹已到站，请凭取件码 <b style='font-size:28px'>618293</b> 前往丰巢柜领取。</p></body></html>",
         None, False),
        ("hn-014", "en",
         "<html><body><p>Verify your email by clicking <a href='https://portal.demo.example/v/918273'>918273</a> now.</p></body></html>",
         None, False),
        ("hn-015", "en",
         "<html><body><table><tr><td>Recovery Codes:</td><td><code>A7K9M2</code></td><td><code>3B8X9K</code></td><td><code>6N3B9V</code></td></tr></table></body></html>",
         None, False),
    ]

    rng = random.Random(20260712)
    brands = ["Northstar", "CloudDesk", "HarborBank", "VeloPay", "BergCloud", "LagoMail", "SolVault"]
    pos_html_tmpls = [
        ("en", "<!doctype html><html><head><style>body{{color:#{hex1};margin:0;}}</style></head><body><table width='600'><tr><td align='center'><h2>{brand}</h2><p>Your one-time verification code is:</p><div style='font-size:32px;font-weight:bold;text-align:center'>{code}</div><p>Expires in {m} minutes. Ref #{ref}. &copy; 2026 {brand}</p><a href='https://mail.demo.example/u/{unsub}'>Unsubscribe</a></td></tr></table></body></html>"),
        ("en", "<html><body><p>Hi there,</p><p>Enter security passcode <code style='font-size:24px;font-weight:700'>{code}</code> to sign in to {brand}.</p><p>Card ending in {c4} · Valid {m} minutes.</p><img src='https://track.demo.example/p?id={unsub}' width='1' height='1'/></body></html>"),
        ("zh", "<html><head><style>.box{{color:#{hex1};padding:12px 24px;}}</style></head><body><p>【{brand}】尊敬的用户，您的登录验证码为：</p><p style='font-size:28px;text-align:center'><b>{code}</b></p><p>{m}分钟内有效，请勿向他人泄露。客服热线：95588 | 订单号 {ref}</p></body></html>"),
        ("ja", "<html><body><p>{brand} ログイン認証コードのお知らせ</p><div style='font-size:26px;font-weight:bold'>{code}</div><p>有効期限：{m}分間。お問い合わせ番号 {ref}。</p></body></html>"),
        ("ko", "<html><body><p>{brand} 로그인 인증번호 안내</p><div style='font-size:28px;font-weight:bold'>{code}</div><p>{m}분 이내에 입력해 주세요. 고객센터 1588-{c4}</p></body></html>"),
        ("de", "<html><body><p>{brand}: Ihr Bestätigungscode lautet:</p><p style='font-size:28px;text-align:center'><strong>{code}</strong></p><p>{m} Minuten gültig. Referenz #{ref}.</p></body></html>"),
        ("fr", "<html><body><p>{brand} : Votre code de vérification est :</p><div style='font-size:28px;font-weight:bold'>{code}</div><p>Valable {m} minutes. Ne le partagez pas.</p></body></html>"),
        ("es", "<html><body><p>{brand}: Tu código de verificación de un solo uso:</p><p style='font-size:28px'><b>{code}</b></p><p>Válido por {m} minutos. Pedido #{ref}.</p></body></html>"),
        ("nl", "<html><body><p>{brand}: Uw eenmalige verificatiecode is:</p><div style='font-size:26px;font-weight:bold'>{code}</div><p>Geldig voor {m} minuten.</p></body></html>"),
        ("pl", "<html><body><p>{brand}: Twój kod weryfikacyjny to:</p><div style='font-size:26px;font-weight:bold'>{code}</div><p>Ważny przez {m} minut.</p></body></html>"),
    ]
    neg_html_tmpls = [
        ("en", "<html><head><style>body{{color:#{hex1};}}</style></head><body><h2>{brand} Order #{ref} Confirmed</h2><p>Amount paid: <b>${amt}.00 USD</b> on card ending in {c4}.</p><p>Track at <a href='https://ship.demo.example/t/{unsub}'>{unsub}</a>.</p></body></html>"),
        ("en", "<html><body><h2>{brand} Security Notice</h2><p>Your login from macOS succeeded. Session ID: <b>{ref}</b>. We will never ask for your verification code. Call 800-555-{c4}.</p></body></html>"),
        ("en", "<html><body><h1>Exclusive Offer!</h1><p>Use promo code <b style='font-size:28px'>SAVE{p2}</b> on orders above $50. Ref #{ref}. &copy; 2026</p></body></html>"),
        ("en", "<html><body><h3>Your 2FA Backup Recovery Codes</h3><ul><li><code>{ref}</code></li><li><code>{unsub}</code></li><li><code>{c6b}</code></li></ul></body></html>"),
        ("zh", "<html><body><p>【{brand}】您的账单 #{ref} 已支付 {amt} 元（卡尾号 {c4}），如有疑问请致电 95588。</p></body></html>"),
        ("en", "<html><body><p>Hotel reservation confirmation code: <b>{ref}</b>. Check-in Suite {c4}. Flight CA{c4}.</p></body></html>"),
        ("en", "<html><body><p>Click to verify your email: <a href='https://auth.demo.example/verify?code={ref}'>Confirm Account</a></p></body></html>"),
    ]

    rows = []
    seen = set()
    for cid, lang, html, exp, pos in hand_cases:
        assert _fingerprint(html) not in train_fps, f"Overlap on {cid}"
        seen.add(html)
        rows.append({
            "id": cid, "category": "email_html",
            "subcategory": "html_pos" if pos else "html_neg",
            "language": lang, "format": "html",
            "expected_code": exp, "is_positive": pos, "message": html,
        })

    p_idx = len([r for r in rows if r["is_positive"]]) + 1
    for i in range(50):
        lang, tmpl = pos_html_tmpls[i % len(pos_html_tmpls)]
        code = f"{rng.randint(0, 999999):06d}"
        disp = f"{code[:3]} {code[3:]}" if i % 5 == 1 else (f"{code[:3]}-{code[3:]}" if i % 5 == 2 else code)
        html = tmpl.format(
            brand=brands[i % len(brands)], code=disp, m=rng.choice([3, 5, 10, 15]),
            ref=rng.randint(100000, 999999), unsub=rng.randint(100000, 999999),
            c4=rng.randint(1000, 9999), hex1=f"{rng.randint(0x100000, 0xFFFFFF):06X}",
        )
        if html in seen or _fingerprint(html) in train_fps:
            continue
        seen.add(html)
        rows.append({
            "id": f"ht-{p_idx:03d}", "category": "email_html", "subcategory": "html_pos",
            "language": lang, "format": "html", "expected_code": code, "is_positive": True, "message": html,
        })
        p_idx += 1

    n_idx = len([r for r in rows if not r["is_positive"]]) + 1
    for i in range(35):
        lang, tmpl = neg_html_tmpls[i % len(neg_html_tmpls)]
        html = tmpl.format(
            brand=brands[i % len(brands)], ref=rng.randint(100000, 999999),
            unsub=rng.randint(100000, 999999), c6b=rng.randint(100000, 999999),
            c4=rng.randint(1000, 9999), amt=rng.randint(25, 4500), p2=rng.choice([15, 20, 25, 30, 50]),
            hex1=f"{rng.randint(0x100000, 0xFFFFFF):06X}",
        )
        if html in seen or _fingerprint(html) in train_fps:
            continue
        seen.add(html)
        rows.append({
            "id": f"hn-{n_idx:03d}", "category": "email_html", "subcategory": "html_neg",
            "language": lang, "format": "html", "expected_code": None, "is_positive": False, "message": html,
        })
        n_idx += 1

    return rows


def build_realworld_messy_corpus(train_fps: Set[str]) -> List[Dict[str, object]]:
    """Messy real-world carrier SMS, invisible Unicode/Bidi/NFD, non-ASCII scripts, multi-number traps (200 rows)."""
    hand_cases = [
        # Positives: carrier wrappers, invisible chars, NFD, scripts, multi-number nightmares, leading zeros, prefixes
        ("rw-001", "ko", "carrier_wrap", "[Web발신]\n[국외발신] [구름은행] 로그인 인증번호 [048291] 3분내 입력", "048291", True),
        ("rw-002", "zh", "carrier_wrap", "【系统通知】【青松银行】您的转账验证码为 009184，5分钟内有效，请勿告知他人。回复TD退订", "009184", True),
        ("rw-003", "zh", "carrier_wrap", "您正在登录示例云账号，动态验证码：738291，请勿转发给他人。【示例云】", "738291", True),
        ("rw-004", "en", "carrier_wrap", "<#> CloudVault verification code: 582914. Valid for 10 min. Reply STOP to opt out.\nFA+9qCX9VSu", "582914", True),
        ("rw-005", "en", "invisible_unicode", "Your verification code is 482\u200b917. Valid for 5 minutes.", "482917", True),
        ("rw-006", "en", "invisible_unicode", "One-time passcode:\u00a0\ufeff619\u200c482. Never share this.", "619482", True),
        ("rw-007", "ar", "bidi_tashkeel", "رَمْزُ التَّحَقُّقِ الخاص بك هو \u200f٤٨٢٩١٧\u200e صالح لمدة ٥ دقائق.", "482917", True),
        ("rw-008", "fa", "persian_digits", "کد تایید شما برای ورود به حساب: ۰۴۸۲۹۱. تا ۵ دقیقه معتبر است.", "048291", True),
        ("rw-009", "hi", "devanagari_digits", "आपका लॉगिन सत्यापन कोड ०४८२९१ है। यह 5 मिनट के लिए वैध है।", "048291", True),
        ("rw-010", "th", "thai_digits", "รหัสยืนยันการเข้าสู่ระบบของคุณคือ ๐๙๔๘๒๑ ใช้ได้ภายใน 5 นาที", "094821", True),
        ("rw-011", "bn", "bengali_digits", "আপনার যাচাইকরণ কোড হলো ০৪৮২৯১। ৫ মিনিটের মধ্যে ব্যবহার করুন।", "048291", True),
        ("rw-012", "fr", "nfd_diacritics", "Votre code de ve\u0301rification est 739104. Valable 5 minutes.", "739104", True),
        ("rw-013", "es", "nfd_diacritics", "Tu co\u0301digo de verificacio\u0301n es 519283. Va\u0301lido por 5 minutos.", "519283", True),
        ("rw-014", "tr", "turkish_case", "DO\u011eRULAMA KODUNUZ: 842917. 5 DAK\u0130KA GE\u00c7ERL\u0130D\u0130R.", "842917", True),
        ("rw-015", "el", "greek_upper", "\u039f \u039a\u03a9\u0394\u0399\u039a\u039f\u03a3 \u0395\u03a0\u0391\u039b\u0397\u0398\u0395\u03a5\u03a3\u0397\u03a3 \u03a3\u0391\u03a3 \u0395\u0399\u039d\u0391\u0399 629184.", "629184", True),
        ("rw-016", "vi", "nfd_diacritics", "Ma\u0303 xa\u0301c minh \u0111a\u0306ng nha\u0323\u0302p cu\u0309a ba\u0323n la\u0300 394812.", "394812", True),
        ("rw-017", "en", "brand_prefix", "G-482917 is your Google verification code.", "482917", True),
        ("rw-018", "en", "brand_prefix", "FB-391042 is your confirmation code for signing in.", "391042", True),
        ("rw-019", "en", "brand_prefix", "WA-619304 is your WhatsApp security code. Don't share.", "619304", True),
        ("rw-020", "en", "grouped_formats", "Your sign-in verification code is 12 34 56. Expires in 5 minutes.", "123456", True),
        ("rw-021", "en", "grouped_formats", "Use OTP 4 8 2 9 1 7 to verify your account.", "482917", True),
        ("rw-022", "en", "grouped_formats", "Your 8-digit verification code is 0048-2917. Valid for 10 min.", "00482917", True),
        ("rw-023", "en", "multi_distractor", "HarborBank: Payment of $1,249.50 on 2026-12-25 for card ending 4321 (Order #918273). Your OTP is 048291. Help: 800-555-1234.", "048291", True),
        ("rw-024", "zh", "multi_distractor", "【青松银行】您尾号6518的信用卡于12月25日消费2580.00元，订单号829104，本次交易验证码为 007391，5分钟内有效。客服95588。", "007391", True),
        ("rw-025", "en", "webotp_messy", "Use 749201 to sign in to CloudVault. Valid 5 min.\n\n@auth.cloudvault.example #749201", "749201", True),
        ("rw-026", "zh", "fullwidth_digits", "【星河支付】您的支付动态码：００４８１９，有效期３分钟，请勿泄露。", "004819", True),
        ("rw-027", "ja", "fullwidth_digits", "【さくら銀行】ワンタイムパスワードは ７３８－２９１ です。5分以内に入力してください。", "738291", True),
        ("rw-028", "en", "long_noisy", "Welcome to Northstar Cloud Platform! " + ("Thank you for using our enterprise security services. " * 22) + "Your one-time verification code is 819402. Valid for 10 minutes. " + ("Need help? Visit https://help.demo.example/docs/2026. " * 10), "819402", True),
        ("rw-029", "en", "leading_zero", "Your 4-digit PIN verification code is 0042. Expires in 5 minutes.", "0042", True),
        ("rw-030", "en", "leading_zero", "Security code for login: 000019. Do not share with anyone.", "000019", True),
        # Hard real-world negatives (30 hand-crafted)
        ("rwn-001", "en", "mixed_script_attack", "Your verification code is 123٤٥٦. Valid for 5 minutes.", None, False),
        ("rwn-002", "en", "mixed_script_attack", "Your OTP is 482９１７. Expires in 5 minutes.", None, False),
        ("rwn-003", "zh", "parcel_locker", "【丰巢快递柜】您的顺丰包裹已入柜，请凭取件码 482917 到东门2号柜领取。", None, False),
        ("rwn-004", "zh", "food_queue", "【星河咖啡】您的取餐码为 8421，饮品已制作完成，请前往吧台领取。", None, False),
        ("rwn-005", "en", "door_wifi", "Welcome to Harbor Hotel! Room 1204 Wi-Fi code is 849201 and front gate code is 1389.", None, False),
        ("rwn-006", "en", "scam_warning", "FRAUD ALERT: HarborBank will never ask you for a verification code by phone. Call 800-555-0199. Ref 482917.", None, False),
        ("rwn-007", "en", "dual_conflict", "Your verification code is 482917 or 619482. Valid for 5 minutes.", None, False),
        ("rwn-008", "zh", "dual_conflict", "【青松云】登录验证码 482917，支付验证码 619482，请妥善保管。", None, False),
        ("rwn-009", "en", "bank_completed", "HarborBank: Transfer of $4,820.00 to acct ending 9182 completed. Ref #739205. Balance $12,450.00.", None, False),
        ("rwn-010", "en", "login_ip_alert", "Security alert: New sign-in to CloudDesk from 192.0.2.44:54321 (Device ID 849201). No action required.", None, False),
        ("rwn-011", "en", "oversized_spam", ("A" * 4200) + " Your verification code is 482917.", None, False),
        ("rwn-012", "en", "bare_digits", "482917", None, False),
        ("rwn-013", "en", "bare_grouped", "482 917", None, False),
        ("rwn-014", "en", "webotp_mismatch", "Your login code is 482917.\n@auth.demo.example #619482", None, False),
        ("rwn-015", "en", "webotp_dual", "@one.demo.example #482917\n@two.demo.example #619482", None, False),
        ("rwn-016", "en", "order_list", "Verification code notice for orders 998877, 445566.", None, False),
        ("rwn-017", "en", "trailing_year", "Verification code reminder for order 998877 2026.", None, False),
        ("rwn-018", "en", "expiry_seconds_only", "Your verification code expires in 1800 seconds.", None, False),
        ("rwn-019", "zh", "carrier_bill", "【中国示例通信】您本月话费账单总额 128.50 元，积分余额 4829，客服热线 10086。回复TD退订。", None, False),
        ("rwn-020", "ko", "carrier_parcel", "[Web발신] [하늘택배] 고객님 상품 송장번호 48291782 배송완료. 문앞 보관.", None, False),
    ]

    rng = random.Random(20260713)
    ar_map = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
    fa_map = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
    fw_map = str.maketrans("0123456789", "０１２３４５６７８９")
    th_map = str.maketrans("0123456789", "๐๑๒๓๔๕๖๗๘๙")

    rows = []
    seen = set()
    for cid, lang, subcat, msg, exp, pos in hand_cases:
        assert _fingerprint(msg) not in train_fps, f"Overlap on {cid}"
        seen.add(msg)
        rows.append({
            "id": cid, "category": "realworld_messy", "subcategory": subcat,
            "language": lang, "expected_code": exp, "is_positive": pos, "message": msg,
        })

    # +80 diverse messy positives
    pos_gens = [
        ("zh", "carrier_wrap", lambda c, r: f"【系统提醒】【星河银行】卡尾号{r%9000+1000}消费提醒：本次交易验证码为 {c}，5分钟内有效。回复TD退订"),
        ("ko", "carrier_wrap", lambda c, r: f"[Web발신] [구름페이] 결제 인증번호는 {c} 입니다. 3분 이내 입력 (주문번호 {r})"),
        ("en", "multi_distractor", lambda c, r: f"CloudPay: Order #{r} ($199.00 on card {r%9000+1000}). Enter verification code {c} within 5 min. Call 800-555-{r%8999+1000}."),
        ("en", "invisible_unicode", lambda c, r: f"Northstar security code:\u00a0{c[:3]}\u200b{c[3:]}. Expires in 10 minutes."),
        ("ar", "arabic_digits", lambda c, r: f"رمز التحقق الخاص بك هو \u200f{c.translate(ar_map)}\u200e صالح لمدة 5 دقائق."),
        ("fa", "persian_digits", lambda c, r: f"کد تایید ورود شما: {c.translate(fa_map)} (اعتبار ۵ دقیقه)"),
        ("zh", "fullwidth_digits", lambda c, r: f"【青松云】登录动态码：{c.translate(fw_map)}，请勿告知他人。"),
        ("th", "thai_digits", lambda c, r: f"รหัส OTP สำหรับเข้าสู่ระบบคือ {c.translate(th_map)} หมดอายุใน 5 นาที"),
        ("en", "grouped_formats", lambda c, r: f"HarborVault login passcode: {c[:3]}-{c[3:]}. Do not share this code."),
        ("en", "webotp_messy", lambda c, r: f"Your verification code is {c}.\n@login.demo.example #{c}"),
    ]
    p_idx = len([r for r in rows if r["is_positive"]]) + 1
    for i in range(80):
        lang, subcat, fn = pos_gens[i % len(pos_gens)]
        code = f"{rng.randint(0, 999999):06d}"
        msg = fn(code, rng.randint(100000, 999999))
        if msg in seen or _fingerprint(msg) in train_fps:
            continue
        seen.add(msg)
        rows.append({
            "id": f"rw-{p_idx:03d}", "category": "realworld_messy", "subcategory": subcat,
            "language": lang, "expected_code": code, "is_positive": True, "message": msg,
        })
        p_idx += 1

    # +70 messy real-world negatives
    neg_gens = [
        ("zh", "parcel_locker", lambda a, b: f"【驿站提醒】您尾号{a%9000+1000}的快递已到丰巢柜，取件码 {a}，单号 {b}。"),
        ("en", "bank_completed", lambda a, b: f"HarborBank: Direct deposit of ${a%4000+100}.00 posted to acct *{b%9000+1000}. Ref #{a}."),
        ("en", "scam_warning", lambda a, b: f"Security tip: Never share OTP codes with anyone. Case #{a} closed. Support 800-555-{b%9000+1000}."),
        ("en", "dual_conflict", lambda a, b: f"Use verification code {a} or {b} to proceed."),
        ("en", "mixed_script_attack", lambda a, b: f"Your verification code is {str(a)[:3]}{str(b)[:3].translate(ar_map)}."),
        ("en", "login_ip_alert", lambda a, b: f"New sign-in detected from 198.51.100.{a%250+1}:{b%50000+1024}. Session ID {a}."),
        ("zh", "food_queue", lambda a, b: f"【青松茶饮】取餐码 {a%9000+1000} 已出餐，订单号 {b}，请尽快取餐。"),
    ]
    n_idx = len([r for r in rows if not r["is_positive"]]) + 1
    for i in range(70):
        lang, subcat, fn = neg_gens[i % len(neg_gens)]
        a = rng.randint(100000, 999999)
        b = rng.randint(100000, 999999)
        if a == b:
            continue
        msg = fn(a, b)
        if msg in seen or _fingerprint(msg) in train_fps:
            continue
        seen.add(msg)
        rows.append({
            "id": f"rwn-{n_idx:03d}", "category": "realworld_messy", "subcategory": subcat,
            "language": lang, "expected_code": None, "is_positive": False, "message": msg,
        })
        n_idx += 1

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

    # 5. Messy real-world carrier & Unicode edge-case corpus
    rw_rows = build_realworld_messy_corpus(train_fps)
    write_jsonl(CORPUS_DIR / "realworld_messy.jsonl", rw_rows)

    # 6. CodeDrop compatibility fixtures
    cd_rows = extract_codedrop_fixtures()
    write_jsonl(CORPUS_DIR / "codedrop_compat.jsonl", cd_rows)

    print(f"core_text.jsonl:          {len(core_rows)} rows (train overlap = {overlap_core})")
    print(f"extended_negatives.jsonl: {len(ext_neg)} rows (all negative, train overlap = 0)")
    print(f"alphanumeric_otp.jsonl:   {len(alpha_rows)} rows (pos={sum(1 for r in alpha_rows if r['is_positive'])}, neg={sum(1 for r in alpha_rows if not r['is_positive'])})")
    print(f"email_html.jsonl:         {len(html_rows)} rows (pos={sum(1 for r in html_rows if r['is_positive'])}, neg={sum(1 for r in html_rows if not r['is_positive'])})")
    print(f"realworld_messy.jsonl:    {len(rw_rows)} rows (pos={sum(1 for r in rw_rows if r['is_positive'])}, neg={sum(1 for r in rw_rows if not r['is_positive'])})")
    print(f"codedrop_compat.jsonl:    {len(cd_rows)} rows (code={sum(1 for r in cd_rows if r['suite']=='code')}, svc={sum(1 for r in cd_rows if r['suite']!='code')})")


if __name__ == "__main__":
    main()
