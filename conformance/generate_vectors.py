#!/usr/bin/env python3
"""Generate bit-exact cross-language golden conformance vectors from the Python reference runtime."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "runtimes" / "python"))

from otpxtract import Options, create_extractor
from otpxtract.cli import analysis_to_dict


def main() -> None:
    ext = create_extractor((ROOT / "model" / "model.otpx").read_bytes())
    out_dir = ROOT / "conformance" / "vectors"
    out_dir.mkdir(parents=True, exist_ok=True)

    inputs = []

    # 1. Explicit edge-case vectors (Unicode, bare code, expiresIn, intent, provider, escalation, mixed script)
    edge_cases = [
        {"id": "edge-empty", "text": "", "format": "text"},
        {"id": "edge-bare-off", "text": "123456", "allowBareCode": False, "format": "text"},
        {"id": "edge-bare-on", "text": "123-456", "allowBareCode": True, "format": "text"},
        {"id": "edge-turkish-nfd", "text": "YILDIZBANK GI\u0307RI\u0307S\u0327 KODUNUZ: 141614. 5 dakika ge\u00e7erlidir.", "format": "text"},
        {"id": "edge-greek-upper", "text": "\u039f \u039a\u03a9\u0394\u0399\u039a\u039f\u03a3 \u0395\u03a0\u0391\u039b\u0397\u0398\u0395\u03a5\u03a3\u0397\u03a3 \u0395\u0399\u039d\u0391\u0399 482917.", "format": "text"},
        {"id": "edge-arabic-tashkeel-bidi", "text": "\u200f\u0631\u064e\u0645\u0652\u0632\u064f \u0627\u0644\u062a\u0651\u064e\u062d\u064e\u0642\u0651\u064f\u0642\u0650 \u0647\u064f\u0648\u064e \u200e\u0664\u0668\u0662\u0669\u0661\u0667\u200f.", "format": "text"},
        {"id": "edge-mixed-digit-script", "text": "Your verification code is 12\u0663\u066456.", "format": "text"},
        {"id": "edge-thai-digits", "text": "\u0e23\u0e2b\u0e31\u0e2a OTP \u0e2a\u0e33\u0e2b\u0e23\u0e31\u0e1a\u0e40\u0e02\u0e49\u0e32\u0e2a\u0e39\u0e48\u0e23\u0e30\u0e1a\u0e1a\u0e14\u0e32\u0e23\u0e32\u0e40\u0e1e\u0e22\u0e4c\u0e04\u0e37\u0e2d \u0e58\u0e51\u0e59\u0e58\u0e58\u0e51", "format": "text"},
        {"id": "edge-expiry-zh-written", "text": "【示例银行】您的登录验证码为 482917，五分钟内有效，请勿泄露。", "format": "text"},
        {"id": "edge-expiry-half-hour", "text": "【示例云】重置密码验证码 918273，半小时内有效。", "format": "text"},
        {"id": "edge-expiry-en-mins", "text": "Your GitHub verification code is 628194. Valid for 10 minutes.", "format": "text"},
        {"id": "edge-webotp-domain", "text": "Your login code is 482917.\n@auth.example.com #482917", "format": "text"},
        {"id": "edge-alphanum-default", "text": "Your verification code is A7K9M2. Valid for 5 minutes.", "format": "text"},
        {"id": "edge-alphanum-disabled", "text": "Your verification code is A7K9M2. Valid for 5 minutes.", "alphanumeric": False, "format": "text"},
        {"id": "edge-alphanum-hyphen", "text": "Security code: 4F8B-2C1A. Do not share.", "format": "text"},
        {"id": "edge-crossref-card", "text": "Verification code for your card ending in 4321: 904812.", "format": "text"},
        {"id": "edge-crossref-trap-list", "text": "Verification code notice for orders 998877, 445566.", "format": "text"},
        {"id": "edge-escalation-collision", "text": "Reminder [C1] and \u27e6C1\u27e7: to confirm access, enter 847291.", "format": "text"},
        {"id": "edge-html-styled", "text": "<html><head><style>.c{color:#1A2B3C}</style></head><body><p>Your login code:</p><div style='font-size:28px;font-weight:bold'>619482</div><p>Expires in 5 minutes.</p></body></html>", "format": "html"},
        {"id": "edge-html-entities", "text": "<html><body><p>Votre code de v&eacute;rification est&nbsp;:</p><b>291847</b></body></html>", "format": "html"},
        {"id": "edge-provider-apple-id", "text": "Your Apple ID code is: 123456.", "format": "text"},
        {"id": "edge-provider-openai-api", "text": "Your OpenAI API verification code is: 729104", "format": "text"},
        {"id": "edge-provider-end-brace", "text": "验证码 0012〖支付宝〗", "format": "text"},
        {"id": "edge-provider-end-period", "text": "您的验证码是 482716。【阿里云】。", "format": "text"},
        {"id": "edge-provider-fr-bare", "text": "Votre code de vérification Airbnb est 391842.", "format": "text"},
        {"id": "edge-provider-id-bare", "text": "Kode verifikasi Gojek Anda adalah 418293.", "format": "text"},
        {"id": "edge-provider-ar-possessive", "text": "رمز التحقق الخاص بك من نجم هو ٤٨٢٧١٦", "format": "text"},
        {"id": "edge-provider-veto-section", "text": "【青松银行】卡片尾号 6518。认证码 482716。", "format": "text"},
        {"id": "edge-expiry-cooldown-first", "text": "您的验证码为 123456，60秒内请勿重复获取，5分钟内有效。", "format": "text"},
        {"id": "edge-expiry-cooldown-last", "text": "您的验证码为 123456，5分钟内有效，60秒内请勿重复获取。", "format": "text"},
        {"id": "edge-expiry-cooldown-only", "text": "您的验证码为 123456，60秒后可重新获取。", "format": "text"},
        {"id": "edge-zh-shield-code", "text": "【青松云】本次密盾码为 420047，3分钟内有效，请勿向他人泄露。", "format": "text"},
        {"id": "edge-ja-sov-login", "text": "【さくら銀行】ログインを続けるには、画面に 850478 を入力してください。", "format": "text"},
        {"id": "edge-ru-svo-login", "text": "Введите 173757 на странице, чтобы подтвердить вход в аккаунт ЗвездаБанк.", "format": "text"},
    ]
    inputs.extend(edge_cases)

    # 2. All core_text (257), alphanumeric (180), html (120), realworld_messy (200), codedrop_compat (100 code + 58 svc)
    for fname, default_fmt, default_alpha in [
        ("core_text.jsonl", "text", False),
        ("alphanumeric_otp.jsonl", "text", True),
        ("email_html.jsonl", "html", True),
        ("realworld_messy.jsonl", "text", True),
        ("codedrop_compat.jsonl", "text", True),
    ]:
        p = ROOT / "benchmark" / "corpus" / fname
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("suite") == "service_selected":
                continue
            inputs.append({
                "id": row["id"],
                "text": row["message"],
                "format": row.get("format", default_fmt),
                "alphanumeric": default_alpha,
            })

    # Write golden vectors
    out_path = out_dir / "golden.jsonl"
    with out_path.open("w", encoding="utf-8") as f:
        for item in inputs:
            opts = Options(
                allow_bare_code=bool(item.get("allowBareCode", False)),
                alphanumeric=item.get("alphanumeric", None),
                format=item.get("format", "text"),
            )
            a = ext.analyze(item["text"], opts)
            rec = {
                "id": item["id"],
                "input": {
                    "text": item["text"],
                    "format": item.get("format", "text"),
                    "allowBareCode": bool(item.get("allowBareCode", False)),
                    "alphanumeric": item.get("alphanumeric", None),
                },
                "expected": analysis_to_dict(a),
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # Verify escalation safety contract on uncertain cases + adversarial collision
    esc_test_msgs = [
        "请输入 847291 完成操作，参考编号 551234。",
        "Reminder [C1] and ⟦C1⟧: confirm action 847291 with ref 1234.",
    ]
    for msg in esc_test_msgs:
        a = ext.analyze(msg)
        if a.decision == "uncertain":
            esc = a.escalation()
            assert esc is not None
            # Verify no unmasked non-zero digits remain outside ⟦C\d+⟧
            import re
            stripped = re.sub(r"⟦C\d+⟧", "", esc.masked_text)
            assert not re.search(r"[1-9]", stripped), f"Leaked non-zero digit: {esc.masked_text}"
            assert "[C1]" not in esc.masked_text

    print(f"Wrote {out_path}: {len(inputs)} bit-exact conformance vectors (escalation safety verified)")


if __name__ == "__main__":
    main()
