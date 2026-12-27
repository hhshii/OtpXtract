#!/usr/bin/env python3
"""Build and validate OtpXtract independent benchmark corpora (zero training overlap, RFC 2606 domains)."""

from __future__ import annotations

import hashlib, json, os, random, re
from pathlib import Path
from typing import Dict, List, Set, Tuple

ROOT = Path(__file__).resolve().parent.parent.parent
CODEDROP = Path(os.environ.get("CODEDROP_PATH", str(ROOT.parent / "CodeDrop")))
CORPUS_DIR = ROOT / "benchmark/corpus"
_AR = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_FW = str.maketrans("0123456789", "０１２３４５６７８９")
_TH = str.maketrans("0123456789", "๐๑๒๓๔๕๖๗๘๙")


def _fingerprint(text: str) -> str:
    return hashlib.sha256(re.sub(r"\s+", " ", re.sub(r"[0-9]+", "0", text.lower())).strip().encode("utf-8")).hexdigest()[:16]


def load_training_fingerprints() -> Set[str]:
    fps: Set[str] = set()
    for name in ("templates.json", "multilingual_templates.json"):
        p = ROOT / "data" / name
        if not p.exists(): continue
        for v in json.loads(p.read_text("utf-8")).values():
            arrs = v.values() if isinstance(v, dict) else (v,)
            for arr in arrs:
                for t in arr: fps.add(_fingerprint(re.sub(r"\{[a-z0-9_]+\}", "0", t)))
    return fps


def _mk_alpha(rng: random.Random, length: int, hyphen: bool = False) -> Tuple[str, str]:
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        s = "".join(rng.choice(chars) for _ in range(length))
        nd = sum("0" <= c <= "9" for c in s)
        tr = sum(("0" <= a <= "9") != ("0" <= b <= "9") for a, b in zip(s, s[1:]))
        if nd >= 2 and length - nd >= 2 and tr >= 2:
            return (f"{s[:length//2]}-{s[length//2:]}" if hyphen and length in (6, 8) else s), s


def build_extended_negatives(rng: random.Random, train_fps: Set[str]) -> List[Dict[str, object]]:
    rows: List[Dict[str, object]] = []; seen: Set[str] = set()
    brands_en = "Northstar CloudDesk HarborBank PineMart MetroRail SunClinic VeloBox PeakAir OakHotel BrightNet".split()
    brands_zh = "星海商旅 青松驿站 云杉银行 明月诊所 松果快递 东升物业 蓝湾影城 晨光商城 晴川航空 银杏航空".split()
    cities = "London Toronto Austin Tokyo Berlin Paris Sydney Seoul Zurich Boston".split()
    months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
    days = "Monday Tuesday Wednesday Thursday Friday Saturday".split()

    def add(subcat: str, lang: str, msg: str) -> None:
        if msg in seen or _fingerprint(msg) in train_fps: return
        seen.add(msg)
        rows.append({"id": f"xneg-{len(rows)+1:04d}", "category": "extended_negative", "subcategory": subcat,
                     "language": lang, "expected_code": None, "is_positive": False, "message": msg})

    def ctx() -> Dict[str, object]:
        r = rng.randint
        return {
            "b": rng.choice(brands_en), "bz": rng.choice(brands_zh), "city": rng.choice(cities),
            "mon": rng.choice(months), "day": rng.choice(days), "cur": rng.choice(["USD", "EUR", "GBP", "CAD"]),
            "n4": r(1000, 9999), "n5": r(10000, 99999), "n6": r(100000, 999999), "n6b": r(100000, 999999),
            "n6c": r(100000, 999999), "n8": r(10000000, 99999999), "amt": f"{r(12, 9800)}.{r(0, 99):02d}",
            "amti": r(120, 9999), "bal": r(1000, 50000), "p95": f"95{r(100, 999)}", "bay": r(1, 40),
            "rm": r(101, 999), "rm2": r(201, 1808), "hr": r(9, 17), "pct": rng.choice([10, 15, 20, 25, 30, 50]),
            "pcode": f"{rng.choice(['SAVE','VIP','DEAL','OFF','SPRING','FALL'])}{r(10, 99)}",
            "flt": f"{rng.choice(['CA','MU','CZ','AA','DL','BA','LH','AF','NH','SQ'])}{r(100, 9999)}",
            "trn": f"{rng.choice(['G','D','C','K','Z'])}{r(100, 9999)}",
            "pc": f"{rng.choice(['SW1A','EC1A','W1K','NW3','SE1','M5V','H3B'])} {r(1, 9)}{rng.choice(['AA','BB','CD','EF'])}",
            "zip": r(10001, 99950), "gate": f"{rng.choice(['A','B','C'])}{r(1, 30)}", "d28": r(1, 28),
            "sku": f"{rng.choice(['ORD','SKU','INV','TKT','REF','CASE','PKG'])}{r(1000, 99999)}",
            "mdl": rng.choice(["M4Max", "A18Pro", "RTX5090", "X100VI", "S26Ultra", "iOS26", "v2026", "G900X"]),
            "tech": rng.choice(["UTF8", "SHA256", "BASE64", "HTTP2", "H264", "TLS13", "ES2026", "IPv6"]),
            "hx": f"#{r(0x100000, 0xFFFFFF):06X}", "pw": f"p{r(10, 99)}k{r(10, 99)}m", "yr": r(2024, 2028),
            "sec": r(1000, 3600), "ph": f"{r(200, 999)}-{r(200, 999)}-{r(1000, 9999)}", "lid": r(1000000000, 9999999999),
            "ip": f"{r(10, 223)}.{r(0, 255)}.{r(0, 255)}.{r(1, 254)}", "port": r(1024, 65535), "sha": f"{r(0x1000000, 0xFFFFFFF):07x}",
            "rhash": "".join(rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/") for _ in range(11)),
        }

    families = [
        ("finance", 340, [
            ("en", "{b}: Payment #{n6} of {amt} {cur} was posted to card ending in {n4}."),
            ("en", "Statement {n6} ready. Minimum due: ${amt}. Balance on account ending {n4} updated."),
            ("zh", "【{bz}】您尾号{n4}的储蓄卡消费{amt}元，当前可用余额{bal}元。"),
            ("zh", "【{bz}】账单流水{n6}已入账，实扣金额{amt}元，如有疑问请致电{p95}。"),
            ("de", "{b} Abrechnung Nr. {n6}: {amt} EUR abgebucht von Karte mit Endung {n4}."),
            ("fr", "{b} : Facture {n6} réglée ({amt} EUR) sur la carte terminant par {n4}."),
        ]),
        ("delivery", 340, [
            ("en", "{b} Locker: Your parcel {n6} arrived. Use pickup code {n4} at bay {bay}."),
            ("en", "Courier delivery code {n6} for shipment #{n5}. Show at door."),
            ("zh", "【{bz}】您的快件已放入丰巢快递柜，凭取件码{n6}领取，24小时内免费。"),
            ("zh", "【{bz}】外卖已送达，请凭取餐码{n4}核对订单{n6}领取。"),
            ("es", "{b}: Tu pedido {n6} está listo. Código de recogida: {n4} en mostrador."),
            ("ja", "{b}：お荷物 {n6} が届きました。受取コード {n4} でロッカーから受け取ってください。"),
        ]),
        ("physical_access", 300, [
            ("en", "{b}: Building lobby door code is {n4} for guests arriving on {day}."),
            ("en", "Room {rm} checked in! Guest Wi-Fi code: {n6}, garage gate code {n4}."),
            ("en", "Keypad entry code {n4} unlocks the side gate until 6pm."),
            ("zh", "【{bz}】欢迎入住{rm2}房间，楼宇门禁码为{n4}，前台分机{n4}。"),
            ("de", "{b}: Türcode für den Haupteingang lautet {n4}, Zimmer {rm}."),
        ]),
        ("destination", 300, [
            ("en", "Text {n5} to confirm your dentist appointment on {day} at {hr}:00."),
            ("en", "Reply {n5} to confirm your clinic reservation or call {n6} to reschedule."),
            ("en", "Never send or forward your verification code to {n5} or any unknown contact."),
            ("zh", "请发送短信到{n5}退订提醒，切勿将任何验证码转发到{n6}。"),
            ("en", "To opt out of alerts, text STOP to {n5}. Customer care: {n6}."),
        ]),
        ("promo", 300, [
            ("en", "{b} Flash Sale! Use promo code {pcode} for {pct}% off orders over $50."),
            ("en", "Use code {n6} at checkout to get {pct}% off your {mon} order."),
            ("zh", "【{bz}】限时活动码{n6}，结算输入立减{pct}元，优惠券有效期至月底。"),
            ("en", "Gift voucher {pcode} worth ${pct} expires {mon} {d28}."),
            ("fr", "{b} : Code promo {pcode} pour -{pct}% sur votre commande {n6}."),
        ]),
        ("travel_postcode", 340, [
            ("en", "{b}: Flight {flt} to {city} boards at Gate {gate}, booking {n6}."),
            ("zh", "【{bz}】您预订的{trn}次列车将于明日发车，检票口{bay}B，订单号{n6}。"),
            ("en", "Shipping address confirmed: {city}, postal code {pc}, parcel ref {n6}."),
            ("en", "Your ZIP code is {zip} and reservation confirmation code is {n6}."),
            ("en", "Hotel booking {n6} confirmed for {mon} {d28}, 2026 in {city}."),
        ]),
        ("alphanum_adversarial", 400, [
            ("en", "{b}: Your support ticket {sku} for device {mdl} has been closed."),
            ("en", "Release notes: {tech} parser updated in {mdl} build {n4}."),
            ("en", "Theme token primary={hx} updated for project {sku}."),
            ("zh", "【示例科技】您的工单{sku}已受理，设备型号{mdl}，请勿向客服透露登录密码。"),
            ("en", "Inventory alert: item {sku} restocked ({rm} units in warehouse B{bay})."),
            ("zh", "登录密码：{{{{PASSWORD_{pw}}}}}，请勿回复此消息。"),
        ]),
        ("security_warning", 300, [
            ("en", "{b} never asks for your verification code. Call {n5} if you suspect fraud."),
            ("en", "Your login was successful on a trusted device. Session ID: {n6}. No action needed."),
            ("zh", "【{bz}】安全提醒：本行绝不会向您索要验证码，如有疑问请拨打客服热线{n5}。"),
            ("zh", "【{bz}】您已成功修改登录密码，设备编号{n6}已同步，无需再次核验。"),
            ("en", "Password already changed. Reference {n6} for your records. Help desk: {n5}."),
        ]),
        ("ambiguous", 260, [
            ("en", "Your 2FA backup recovery codes: {n6}, {n6b}, {n6c}. Store in a safe place."),
            ("en", "Your verification code is {n6} or {n6b}."),
            ("en", "Your verification code is {n6}.\n@auth.conflict.example #{n6b}"),
            ("zh", "您的验证码为 {n6}，另一个认证码为 {n6b}，请分别填写。"),
            ("en", "@one.demo.example #{n6}\n@two.demo.example #{n6b}"),
        ]),
        ("crossref_trap", 280, [
            ("en", "Verification code notice for orders {n6}, {n6b}."),
            ("en", "Verification code reminder for order {n6} {yr}."),
            ("en", "Reset link: https://portal.demo.example/auth?code={n6}&ref={n6b}"),
            ("zh", "请输入短码{n6}，详情见通知。"),
            ("en", "Your verification code expires in {sec} seconds."),
        ]),
        ("date_phone", 200, [
            ("en", "OTP service maintenance window: {yr}-12-{d28:02d}. Call {ph}."),
            ("zh", "您的验证码服务将于{yr}年升级，流水号{lid}。"),
            ("en", "OTP: {ph} is our toll-free phone line. Account {lid}."),
        ]),
        ("dev_infra", 580, [
            ("en", "{b} CI: Build #{n5} passed on commit {sha} (node {ip}:{port})."),
            ("en", "SSH alert: login succeeded from {ip} port {port}. Key fingerprint {sha}."),
            ("en", "PR #{n5} merged into release/v2026.12. Artifact checksum {sha}."),
            ("en", "<#> {b} notice: maintenance scheduled at 03:00 UTC. App signature {rhash}"),
            ("en", "Database cluster replica-{n4} synced {n6} rows in {rm}ms."),
        ]),
        ("multilingual_neg", 700, [
            ("ja", "【さくら通販】ご注文番号 {n6} の商品を発送しました。お問い合わせ番号 {n8}。"),
            ("ja", "【くも銀行】カード末尾 {n4} で {amti}円のご利用がありました。残高は {bal}円です。"),
            ("ko", "[Web발신] 하늘택배 송장번호 {n8} 배송완료. 보관함 번호 {n4}에서 수령하세요."),
            ("ko", "[국외발신] 카드 {n4} 승인 {amti}원 완료. 고객센터 1588-{n4}."),
            ("de", "BergShop: Ihre Bestellung Nr. {n6} über {amti} EUR wurde versandt. Paket {n8}."),
            ("fr", "VeloPay : Paiement de {amti} EUR accepté sur la carte terminant par {n4}. Réf {n6}."),
            ("es", "SolEnvío: Tu pedido #{n6} fue entregado. Total pagado: {amti} EUR. Soporte: 900 {n6}."),
            ("pt", "NuvemBank: Compra aprovada de R$ {amti} no cartão final {n4}. Protocolo {n6}."),
            ("it", "LagoStore: Ordine {n6} spedito con corriere. Codice tracking {n8}. Totale {amti} EUR."),
            ("ru", "ЗвездаБанк: Покупка {amti} RUB по карте *{n4}. Баланс {bal} RUB. Номер операции {n6}."),
            ("tr", "YıldızKargo: {n6} numaralı siparişiniz teslim edildi. Tutar: {amti} TL. Müşteri hizmetleri {n5}."),
            ("pl", "ChmuraSklep: Zamówienie nr {n6} na kwotę {amti} PLN zostało wysłane. Paczka {n8}."),
            ("id", "AwanMart: Pesanan #{n6} sebesar Rp {amti} telah dikirim. Resi {n8}."),
            ("vi", "MayShop: Don hang #{n6} tri gia {amti} VND da giao thanh cong. Tong dai 1900 {n4}."),
            ("th", "เมฆช็อป: คำสั่งซื้อ #{n6} ยอด {amti} บาท จัดส่งแล้ว เลขพัสดุ {n8}"),
            ("ar", "متجر السحاب: تم شحن الطلب رقم {n6} بمبلغ {amti} ريال. البطاقة المنتهية بـ {n4}."),
            ("nl", "WolkShop: Bestelling #{n6} van {amti} EUR is verzonden. Pakketcode {n8}."),
        ]),
        ("calendar_guide", 520, [
            ("en", "Reminder: Dental appointment confirmed for {mon} {d28}, 2026 at Suite {n4}. Ref #{n6}."),
            ("en", "Tip from {b}: enable 2FA in Settings > Security. Never share a 6-digit verification code with callers. Help: 800-555-{n4}."),
            ("zh", "【{bz}】取餐码 {n4}，您的咖啡已制作完成，请前往3号柜台凭号领取，订单号 {n6}。"),
            ("zh", "【{bz}】菜鸟驿站提醒：您的包裹已到达，请凭取件码 {n6} 到西门丰巢柜领取，超时将收费。"),
            ("en", "{b} Rewards: you earned {n4} points on receipt #{n6}. Text STOP to 74829 to opt out."),
        ]),
    ]
    for subcat, count, tmpls in families:
        for _ in range(count):
            lang, tmpl = rng.choice(tmpls); c = ctx()
            if subcat == "ambiguous" and len({c["n6"], c["n6b"], c["n6c"]}) < 3: continue
            add(subcat, lang, tmpl.format(**c))
    return rows


def build_alphanumeric_corpus(train_fps: Set[str]) -> List[Dict[str, object]]:
    rng = random.Random(20260711)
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
    rows: List[Dict[str, object]] = []; seen: Set[str] = set()
    for i in range(100):
        lang, tmpl = pos_tmpls[i % len(pos_tmpls)]
        raw_c, exp_c = _mk_alpha(rng, [6, 8, 6, 7, 5, 8][i % 6], hyphen=(i % 3 == 1))
        msg = tmpl.format(c=raw_c, m=rng.choice([3, 5, 10, 15]), ref=rng.randint(100000, 999999), p4=rng.randint(1000, 9999))
        if msg not in seen and _fingerprint(msg) not in train_fps:
            seen.add(msg); rows.append({"id": f"ap-{i+1:03d}", "category": "alphanumeric_otp", "subcategory": "alphanum_pos", "language": lang, "expected_code": exp_c, "is_positive": True, "message": msg})
    for i in range(80):
        lang, tmpl = neg_tmpls[i % len(neg_tmpls)]
        c1, _ = _mk_alpha(rng, 6, i % 4 == 0); c2, _ = _mk_alpha(rng, 6); c3, _ = _mk_alpha(rng, 6)
        msg = tmpl.format(c=c1, c2=c2, c3=c3, m=rng.randint(1, 25), ref=rng.randint(100000, 999999), p4=rng.randint(1000, 9999))
        if msg not in seen and _fingerprint(msg) not in train_fps:
            seen.add(msg); rows.append({"id": f"an-{i+1:03d}", "category": "alphanumeric_otp", "subcategory": "alphanum_neg", "language": lang, "expected_code": None, "is_positive": False, "message": msg})
    return rows


def build_html_corpus(train_fps: Set[str]) -> List[Dict[str, object]]:
    rng = random.Random(20260712)
    brands = "Northstar CloudDesk HarborBank VeloPay BergCloud LagoMail SolVault".split()
    pos_tmpls = [
        ("en", "<!doctype html><html><head><style>body{{color:#{hex1};}}</style></head><body><table width='600'><tr><td align='center'><h2>{brand}</h2><p>Your one-time verification code is:</p><div style='font-size:32px;font-weight:bold;text-align:center'>{code}</div><p>Expires in {m} minutes. Ref #{ref}.</p><a href='https://mail.demo.example/u/{unsub}'>Unsubscribe</a></td></tr></table></body></html>"),
        ("en", "<html><body><p>Enter security passcode <code style='font-size:24px;font-weight:700'>{code}</code> to sign in to {brand}.</p><p>Card ending in {c4} · Valid {m} minutes.</p></body></html>"),
        ("zh", "<html><body><p>【{brand}】您的登录验证码为：</p><p style='font-size:28px;text-align:center'><b>{code}</b></p><p>{m}分钟内有效，请勿向他人泄露。订单号 {ref}</p></body></html>"),
        ("ja", "<html><body><p>{brand} ログイン認証コードのお知らせ</p><div style='font-size:26px;font-weight:bold'>{code}</div><p>有効期限：{m}分間。</p></body></html>"),
        ("ko", "<html><body><p>{brand} 로그인 인증번호 안내</p><div style='font-size:28px;font-weight:bold'>{code}</div><p>{m}분 이내에 입력해 주세요.</p></body></html>"),
        ("de", "<html><body><p>{brand}: Ihr Bestätigungscode lautet:</p><p style='font-size:28px'><strong>{code}</strong></p><p>{m} Minuten gültig.</p></body></html>"),
        ("fr", "<html><body><p>{brand} : Votre code de vérification est :</p><div style='font-size:28px;font-weight:bold'>{code}</div><p>Valable {m} minutes.</p></body></html>"),
    ]
    neg_tmpls = [
        ("en", "<html><body><h2>{brand} Order #{ref} Confirmed</h2><p>Amount paid: <b>${amt}.00 USD</b> on card ending in {c4}.</p><a href='https://ship.demo.example/t/{unsub}'>{unsub}</a></body></html>"),
        ("en", "<html><body><h2>{brand} Security Notice</h2><p>Your login succeeded. Session ID: <b>{ref}</b>. We never ask for your verification code. Call 800-555-{c4}.</p></body></html>"),
        ("en", "<html><body><p>Use promo code <b style='font-size:28px'>SAVE{p2}</b> on orders above $50. Ref #{ref}.</p></body></html>"),
        ("en", "<html><body><h3>2FA Backup Recovery Codes</h3><ul><li><code>{ref}</code></li><li><code>{unsub}</code></li><li><code>{c6b}</code></li></ul></body></html>"),
        ("zh", "<html><body><p>【{brand}】您的账单 #{ref} 已支付 {amt} 元（卡尾号 {c4}），客服 95588。</p></body></html>"),
    ]
    rows: List[Dict[str, object]] = []; seen: Set[str] = set()
    for i in range(70):
        lang, tmpl = pos_tmpls[i % len(pos_tmpls)]; code = f"{rng.randint(0, 999999):06d}"
        disp = f"{code[:3]} {code[3:]}" if i % 5 == 1 else (f"{code[:3]}-{code[3:]}" if i % 5 == 2 else code)
        html = tmpl.format(brand=brands[i % len(brands)], code=disp, m=rng.choice([3, 5, 10, 15]), ref=rng.randint(100000, 999999), unsub=rng.randint(100000, 999999), c4=rng.randint(1000, 9999), hex1=f"{rng.randint(0x100000, 0xFFFFFF):06X}")
        if html not in seen and _fingerprint(html) not in train_fps:
            seen.add(html); rows.append({"id": f"ht-{i+1:03d}", "category": "email_html", "subcategory": "html_pos", "language": lang, "format": "html", "expected_code": code, "is_positive": True, "message": html})
    for i in range(50):
        lang, tmpl = neg_tmpls[i % len(neg_tmpls)]
        html = tmpl.format(brand=brands[i % len(brands)], ref=rng.randint(100000, 999999), unsub=rng.randint(100000, 999999), c6b=rng.randint(100000, 999999), c4=rng.randint(1000, 9999), amt=rng.randint(25, 4500), p2=rng.choice([15, 20, 25, 30]))
        if html not in seen and _fingerprint(html) not in train_fps:
            seen.add(html); rows.append({"id": f"hn-{i+1:03d}", "category": "email_html", "subcategory": "html_neg", "language": lang, "format": "html", "expected_code": None, "is_positive": False, "message": html})
    return rows


def build_realworld_messy_corpus(train_fps: Set[str]) -> List[Dict[str, object]]:
    rng = random.Random(20260713)
    pos_gens = [
        ("zh", "carrier_wrap", lambda c, r: f"【系统提醒】【星河银行】卡尾号{r%9000+1000}消费提醒：本次交易验证码为 {c}，5分钟内有效。回复TD退订"),
        ("ko", "carrier_wrap", lambda c, r: f"[Web발신] [구름페이] 결제 인증번호는 {c} 입니다. 3분 이내 입력 (주문번호 {r})"),
        ("en", "multi_distractor", lambda c, r: f"CloudPay: Order #{r} ($199.00 on card {r%9000+1000}). Enter verification code {c} within 5 min. Call 800-555-{r%8999+1000}."),
        ("en", "invisible_unicode", lambda c, r: f"Northstar security code:\u00a0{c[:3]}\u200b{c[3:]}. Expires in 10 minutes."),
        ("ar", "arabic_digits", lambda c, r: f"رمز التحقق الخاص بك هو \u200f{c.translate(_AR)}\u200e صالح لمدة 5 دقائق."),
        ("fa", "persian_digits", lambda c, r: f"کد تایید ورود شما: {c.translate(_FA)} (اعتبار ۵ دقیقه)"),
        ("zh", "fullwidth_digits", lambda c, r: f"【青松云】登录动态码：{c.translate(_FW)}，请勿告知他人。"),
        ("th", "thai_digits", lambda c, r: f"รหัส OTP สำหรับเข้าสู่ระบบคือ {c.translate(_TH)} หมดอายุใน 5 นาที"),
        ("en", "grouped_formats", lambda c, r: f"HarborVault login passcode: {c[:3]}-{c[3:]}. Do not share this code."),
        ("en", "webotp_messy", lambda c, r: f"Your verification code is {c}.\n@login.demo.example #{c}"),
    ]
    neg_gens = [
        ("zh", "parcel_locker", lambda a, b: f"【驿站提醒】您尾号{a%9000+1000}的快递已到丰巢柜，取件码 {a}，单号 {b}。"),
        ("en", "bank_completed", lambda a, b: f"HarborBank: Direct deposit of ${a%4000+100}.00 posted to acct *{b%9000+1000}. Ref #{a}."),
        ("en", "scam_warning", lambda a, b: f"Security tip: Never share OTP codes with anyone. Case #{a} closed. Support 800-555-{b%9000+1000}."),
        ("en", "dual_conflict", lambda a, b: f"Use verification code {a} or {b} to proceed."),
        ("en", "mixed_script_attack", lambda a, b: f"Your verification code is {str(a)[:3]}{str(b)[:3].translate(_AR)}."),
        ("en", "login_ip_alert", lambda a, b: f"New sign-in detected from 198.51.100.{a%250+1}:{b%50000+1024}. Session ID {a}."),
        ("zh", "food_queue", lambda a, b: f"【青松茶饮】取餐码 {a%9000+1000} 已出餐，订单号 {b}，请尽快取餐。"),
    ]
    rows: List[Dict[str, object]] = []; seen: Set[str] = set()
    for i in range(110):
        lang, sub, fn = pos_gens[i % len(pos_gens)]; code = f"{rng.randint(0, 999999):06d}"
        msg = fn(code, rng.randint(100000, 999999))
        if msg not in seen and _fingerprint(msg) not in train_fps:
            seen.add(msg); rows.append({"id": f"rw-{i+1:03d}", "category": "realworld_messy", "subcategory": sub, "language": lang, "expected_code": code, "is_positive": True, "message": msg})
    for i in range(90):
        lang, sub, fn = neg_gens[i % len(neg_gens)]; a, b = rng.randint(100000, 999999), rng.randint(100000, 999999)
        if a == b: continue
        msg = fn(a, b)
        if msg not in seen and _fingerprint(msg) not in train_fps:
            seen.add(msg); rows.append({"id": f"rwn-{i+1:03d}", "category": "realworld_messy", "subcategory": sub, "language": lang, "expected_code": None, "is_positive": False, "message": msg})
    return rows


def extract_codedrop_fixtures() -> List[Dict[str, object]]:
    def decode(s: str) -> str:
        s = re.sub(r"\\u\{([0-9A-Fa-f]+)\}", lambda m: chr(int(m.group(1), 16)), s)
        return s.replace("\\n", "\n").replace("\\r", "\r").replace("\\t", "\t").replace('\\"', '"').replace("\\\\", "\\")
    pat3 = re.compile(r'\("([^"]+)",\s*"((?:[^"\\]|\\.)*)",\s*(nil|"[^"]*")\)')
    pat4 = re.compile(r'\("([^"]+)",\s*"((?:[^"\\]|\\.)*)",\s*"([^"]+)",\s*(nil|"[^"]*")\)')
    rows: List[Dict[str, object]] = []
    for i, m in enumerate(pat3.finditer((CODEDROP / "Tests/OTPParser/CodeFixtures.swift").read_text("utf-8")), 1):
        rows.append({"id": f"cd-code-{i:03d}", "suite": "code", "name": m.group(1), "message": decode(m.group(2)), "expected_code": None if m.group(3) == "nil" else m.group(3).strip('"')})
    parts = (CODEDROP / "Tests/OTPParser/ServiceFixtures.swift").read_text("utf-8").split("static let selected:")
    for i, m in enumerate(pat3.finditer(parts[0]), 1):
        rows.append({"id": f"cd-svc-{i:03d}", "suite": "service", "name": m.group(1), "message": decode(m.group(2)), "expected_provider": None if m.group(3) == "nil" else m.group(3).strip('"')})
    if len(parts) > 1:
        for i, m in enumerate(pat4.finditer(parts[1]), 1):
            rows.append({"id": f"cd-sel-{i:03d}", "suite": "service_selected", "name": m.group(1), "message": decode(m.group(2)), "selected_code": m.group(3), "expected_provider": None if m.group(4) == "nil" else m.group(4).strip('"')})
    return rows


def write_jsonl(path: Path, rows: List[Dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def main() -> None:
    fps = load_training_fingerprints()
    core = [json.loads(l) for l in (CODEDROP / "Benchmark/corpus.jsonl").read_text("utf-8").splitlines() if l.strip()]
    assert not any(_fingerprint(r["message"]) in fps for r in core)
    suites = {
        "core_text.jsonl": core, "extended_negatives.jsonl": build_extended_negatives(random.Random(20261225), fps),
        "alphanumeric_otp.jsonl": build_alphanumeric_corpus(fps), "email_html.jsonl": build_html_corpus(fps),
        "realworld_messy.jsonl": build_realworld_messy_corpus(fps), "codedrop_compat.jsonl": extract_codedrop_fixtures(),
    }
    for name, rows in suites.items():
        write_jsonl(CORPUS_DIR / name, rows)
        print(f"{name:26s} {len(rows)} rows")


if __name__ == "__main__":
    main()
