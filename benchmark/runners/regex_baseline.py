"""Common regex OTP extraction baselines for public cross-solution benchmark comparison."""

from __future__ import annotations

import re
from typing import Optional

# Baseline 1: Naive 4-8 digit regex (what most tutorials / quick scripts do)
_NAIVE_RE = re.compile(r"\b(\d{4,8})\b")

# Baseline 2: Keyword-anchored regex (typical production hand-written English/Chinese rule)
_KEYWORD_RE = re.compile(
    r"(?:verification\s+code|security\s+code|login\s+code|passcode|otp|code|pin|验证码|驗證碼|认证码|認證碼|动态码|动态口令|認証コード|인증번호)"
    r"[^\d]{0,20}(\d{4,8})\b"
    r"|\b(\d{4,8})\s+(?:is\s+your|is\s+the|为您的|為您的|是您的)",
    re.IGNORECASE,
)

_HTML_TAG_RE = re.compile(r"<[^>]+>")


def extract_naive_regex(text: str, is_html: bool = False) -> Optional[str]:
    if is_html:
        text = _HTML_TAG_RE.sub(" ", text)
    m = _NAIVE_RE.search(text)
    return m.group(1) if m else None


def extract_keyword_regex(text: str, is_html: bool = False) -> Optional[str]:
    if is_html:
        text = _HTML_TAG_RE.sub(" ", text)
    m = _KEYWORD_RE.search(text)
    if not m:
        return None
    return m.group(1) or m.group(2)
