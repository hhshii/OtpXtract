"""Stateless 1 -> 0/1 Canonicalizer and streaming HTML email tokenizer.

Uses ONLY model.cann tables (zero platform Unicode normalization / regex dependencies).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Tuple

from .model import (
    CC_DIGIT,
    CC_NEWLINE,
    CC_SPACE,
    CannTables,
)

# Style bits for HTML layout awareness (all 0 for plain text)
STYLE_BOLD = 1 << 0
STYLE_LARGE_FONT = 1 << 1
STYLE_CENTERED = 1 << 2
STYLE_IN_LINK = 1 << 3
STYLE_ISOLATED_BLOCK = 1 << 4
STYLE_CODE_TAG = 1 << 5


@dataclass
class CanonDoc:
    cps: List[int]                 # Canonicalized codepoints
    classes: List[int]             # charClass per canonical codepoint
    widths: List[int]              # width (0, 1, 2) per canonical codepoint
    digit_scripts: List[int]       # 0 if non-digit, else 1..68
    src_start: List[int]           # Source codepoint start index
    src_end: List[int]             # Source codepoint end index (exclusive)
    raw_upper: List[bool]          # True if original source cp was ASCII uppercase A-Z
    style_bits: List[int]          # HTML style bits (0 for plain text)
    prefix_width: List[int]        # Prefix sum of widths (len = len(cps) + 1)
    source_text: str               # Original plain text (or extracted HTML text)
    digit_count: int = 0
    has_at: bool = False
    has_hash: bool = False


def canonicalize(
    text: str,
    cann: CannTables,
    per_cp_styles: Optional[List[int]] = None,
) -> CanonDoc:
    """Stateless 1 -> 0/1 canonicalization preserving exact source codepoint offsets."""
    cps: List[int] = []
    classes: List[int] = []
    widths: List[int] = []
    digit_scripts: List[int] = []
    src_start: List[int] = []
    src_end: List[int] = []
    raw_upper: List[bool] = []
    style_bits: List[int] = []

    ascii_lut = cann.ascii_lut
    is_drop = cann.is_drop
    nd_digit = cann.nd_digit
    fold_cp = cann.fold_cp
    classify = cann.classify

    cps_app = cps.append
    cls_app = classes.append
    wid_app = widths.append
    dsc_app = digit_scripts.append
    sst_app = src_start.append
    sen_app = src_end.append
    rup_app = raw_upper.append
    stb_app = style_bits.append

    has_styles = per_cp_styles is not None
    digit_count = 0
    has_at = False
    has_hash = False
    n = len(text)
    for i in range(n):
        orig_cp = ord(text[i])
        st = per_cp_styles[i] if has_styles else 0  # type: ignore[index]

        if orig_cp < 128:
            kind, folded, cc, w, is_up = ascii_lut[orig_cp]
            if kind == 0:
                if folded == 64:
                    has_at = True
                elif folded == 35:
                    has_hash = True
                cps_app(folded); cls_app(cc); wid_app(w); dsc_app(0)
                sst_app(i); sen_app(i + 1); rup_app(is_up); stb_app(st)
                continue
            if kind == 5:
                digit_count += 1
                cps_app(folded); cls_app(CC_DIGIT); wid_app(1); dsc_app(1)
                sst_app(i); sen_app(i + 1); rup_app(False); stb_app(st)
                continue
            if kind == 2:
                if not cps or classes[-1] == CC_SPACE or classes[-1] == CC_NEWLINE:
                    continue
                cps_app(0x20); cls_app(CC_SPACE); wid_app(1); dsc_app(0)
                sst_app(i); sen_app(i + 1); rup_app(False); stb_app(st)
                continue
            if kind == 1:
                continue
            if kind == 4:
                if i + 1 < n and ord(text[i + 1]) == 0x0A:
                    continue
            if cps and classes[-1] == CC_SPACE:
                cps.pop(); classes.pop(); widths.pop(); digit_scripts.pop()
                src_start.pop(); src_end.pop(); raw_upper.pop(); style_bits.pop()
            if not cps:
                continue
            cps_app(0x0A); cls_app(CC_NEWLINE); wid_app(1); dsc_app(0)
            sst_app(i); sen_app(i + 1); rup_app(False); stb_app(st)
            continue

        if is_drop(orig_cp):
            continue

        if orig_cp == 0x00A0 or orig_cp == 0x1680 or (0x2000 <= orig_cp <= 0x200A) or orig_cp == 0x202F or orig_cp == 0x205F or orig_cp == 0x3000:
            if not cps or classes[-1] == CC_SPACE or classes[-1] == CC_NEWLINE:
                continue
            cps_app(0x20); cls_app(CC_SPACE); wid_app(1); dsc_app(0)
            sst_app(i); sen_app(i + 1); rup_app(False); stb_app(st)
            continue

        d_val, d_script = nd_digit(orig_cp)
        if d_val >= 0:
            digit_count += 1
            cps_app(48 + d_val); cls_app(CC_DIGIT); wid_app(1); dsc_app(d_script)
            sst_app(i); sen_app(i + 1); rup_app(False); stb_app(st)
            continue

        is_up = 0xFF21 <= orig_cp <= 0xFF3A
        folded = fold_cp(orig_cp)
        cc, w = classify(folded)
        if cc == CC_SPACE:
            if not cps or classes[-1] == CC_SPACE or classes[-1] == CC_NEWLINE:
                continue
            cps_app(0x20); cls_app(CC_SPACE); wid_app(1); dsc_app(0)
            sst_app(i); sen_app(i + 1); rup_app(False); stb_app(st)
            continue

        if folded == 64:
            has_at = True
        elif folded == 35:
            has_hash = True
        cps_app(folded); cls_app(cc); wid_app(w); dsc_app(0)
        sst_app(i); sen_app(i + 1); rup_app(is_up); stb_app(st)

    while cps and (classes[-1] == CC_SPACE or classes[-1] == CC_NEWLINE):
        cps.pop(); classes.pop(); widths.pop(); digit_scripts.pop()
        src_start.pop(); src_end.pop(); raw_upper.pop(); style_bits.pop()

    pw = [0] * (len(widths) + 1)
    acc = 0
    for idx, w in enumerate(widths):
        acc += w
        pw[idx + 1] = acc

    return CanonDoc(
        cps=cps,
        classes=classes,
        widths=widths,
        digit_scripts=digit_scripts,
        src_start=src_start,
        src_end=src_end,
        raw_upper=raw_upper,
        style_bits=style_bits,
        prefix_width=pw,
        source_text=text,
        digit_count=digit_count,
        has_at=has_at,
        has_hash=has_hash,
    )


# ---- Streaming HTML Email Tokenizer (Zero-Regex) ----

_NAMED_ENTITIES = {
    "amp": "&",
    "lt": "<",
    "gt": ">",
    "quot": '"',
    "apos": "'",
    "nbsp": " ",
    "ensp": " ",
    "emsp": " ",
    "thinsp": " ",
    "ndash": "-",
    "mdash": "-",
    "minus": "-",
    "copy": "\u00A9",
    "reg": "\u00AE",
    "trade": "\u2122",
    "euro": "\u20AC",
    "pound": "\u00A3",
    "yen": "\u00A5",
    "hellip": "...",
    "auml": "\u00E4",
    "ouml": "\u00F6",
    "uuml": "\u00FC",
    "Auml": "\u00C4",
    "Ouml": "\u00D6",
    "Uuml": "\u00DC",
    "szlig": "\u00DF",
    "eacute": "\u00E9",
    "egrave": "\u00E8",
    "ecirc": "\u00EA",
    "aacute": "\u00E1",
    "agrave": "\u00E0",
    "acirc": "\u00E2",
    "atilde": "\u00E3",
    "Atilde": "\u00C3",
    "oacute": "\u00F3",
    "ograve": "\u00F2",
    "ocirc": "\u00F4",
    "otilde": "\u00F5",
    "Otilde": "\u00D5",
    "uacute": "\u00FA",
    "ugrave": "\u00F9",
    "ucirc": "\u00FB",
    "iacute": "\u00ED",
    "igrave": "\u00EC",
    "icirc": "\u00EE",
    "yacute": "\u00FD",
    "oslash": "\u00F8",
    "aring": "\u00E5",
    "ntilde": "\u00F1",
    "ccedil": "\u00E7",
    "Eacute": "\u00C9",
}

_BLOCK_TAGS = frozenset((
    "p", "div", "br", "tr", "td", "th", "li", "ul", "ol",
    "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
    "header", "footer", "table", "blockquote", "pre", "hr",
))


def _ascii_lower(s: str) -> str:
    out = []
    for ch in s:
        o = ord(ch)
        out.append(chr(o + 32) if 65 <= o <= 90 else ch)
    return "".join(out)


def _parse_style_attr(attrs_lower: str) -> int:
    bits = 0
    if "font-weight:bold" in attrs_lower or "font-weight: bold" in attrs_lower or "font-weight:700" in attrs_lower or "font-weight: 700" in attrs_lower or "font-weight:600" in attrs_lower or "font-weight: 600" in attrs_lower:
        bits |= STYLE_BOLD
    if "text-align:center" in attrs_lower or "text-align: center" in attrs_lower or 'align="center"' in attrs_lower or "align='center'" in attrs_lower or "align=center" in attrs_lower:
        bits |= STYLE_CENTERED
    # Check font-size >= 20px
    pos = attrs_lower.find("font-size:")
    if pos >= 0:
        p = pos + 10
        while p < len(attrs_lower) and attrs_lower[p] == " ":
            p += 1
        num = 0
        has_d = False
        while p < len(attrs_lower) and "0" <= attrs_lower[p] <= "9":
            num = num * 10 + (ord(attrs_lower[p]) - 48)
            has_d = True
            p += 1
        if has_d and num >= 20:
            bits |= STYLE_LARGE_FONT
    return bits


def stream_html_to_text(html: str) -> Tuple[str, List[int]]:
    """Single-pass streaming HTML tokenizer returning (plain_text, per_cp_style_bits)."""
    out_chars: List[str] = []
    out_styles: List[int] = []
    style_stack: List[Tuple[str, int]] = []
    cur_style = 0

    def recompute_style() -> int:
        s = 0
        for _, b in style_stack:
            s |= b
        return s

    n = len(html)
    i = 0
    skip_tag: Optional[str] = None

    while i < n:
        ch = html[i]
        if ch == "<":
            # Comment <!-- ... -->
            if html[i : i + 4] == "<!--":
                end_c = html.find("-->", i + 4)
                i = n if end_c < 0 else end_c + 3
                continue
            gt = html.find(">", i + 1)
            if gt < 0:
                break
            tag_raw = html[i + 1 : gt].strip()
            i = gt + 1
            if not tag_raw or tag_raw[0] == "!" or tag_raw[0] == "?":
                continue

            is_close = tag_raw[0] == "/"
            if is_close:
                tag_body = tag_raw[1:].strip()
            else:
                tag_body = tag_raw
            is_self_close = tag_body.endswith("/")
            if is_self_close:
                tag_body = tag_body[:-1].strip()

            # Split tag name from attributes
            sp = 0
            while sp < len(tag_body) and tag_body[sp] not in " \t\r\n/":
                sp += 1
            tag_name = _ascii_lower(tag_body[:sp])
            attrs_lower = _ascii_lower(tag_body[sp:])

            if skip_tag is not None:
                if is_close and tag_name == skip_tag:
                    skip_tag = None
                continue

            if not is_close and tag_name in ("script", "style", "head", "title", "noscript"):
                if not is_self_close:
                    skip_tag = tag_name
                continue

            if tag_name in _BLOCK_TAGS:
                if out_chars and out_chars[-1] != "\n":
                    out_chars.append("\n")
                    out_styles.append(0)

            if is_close:
                for idx in range(len(style_stack) - 1, -1, -1):
                    if style_stack[idx][0] == tag_name:
                        style_stack.pop(idx)
                        break
                cur_style = recompute_style()
            elif not is_self_close:
                add_bits = _parse_style_attr(attrs_lower)
                if tag_name in ("b", "strong"):
                    add_bits |= STYLE_BOLD
                elif tag_name in ("h1", "h2", "h3"):
                    add_bits |= STYLE_BOLD | STYLE_LARGE_FONT
                elif tag_name == "a":
                    add_bits |= STYLE_IN_LINK
                elif tag_name in ("code", "kbd", "pre"):
                    add_bits |= STYLE_CODE_TAG
                if add_bits != 0:
                    style_stack.append((tag_name, add_bits))
                    cur_style |= add_bits
            continue

        if skip_tag is not None:
            i += 1
            continue

        if ch == "&":
            semi = html.find(";", i + 1, min(n, i + 12))
            if semi > i + 1:
                ent = html[i + 1 : semi]
                decoded: Optional[str] = None
                if ent.startswith("#x") or ent.startswith("#X"):
                    try:
                        val = int(ent[2:], 16)
                        if 0 < val <= 0x10FFFF and not (0xD800 <= val <= 0xDFFF):
                            decoded = chr(val)
                    except ValueError:
                        decoded = None
                elif ent.startswith("#"):
                    try:
                        val = int(ent[1:], 10)
                        if 0 < val <= 0x10FFFF and not (0xD800 <= val <= 0xDFFF):
                            decoded = chr(val)
                    except ValueError:
                        decoded = None
                else:
                    decoded = _NAMED_ENTITIES.get(ent)
                if decoded is not None:
                    for dc in decoded:
                        out_chars.append(dc)
                        out_styles.append(cur_style)
                    i = semi + 1
                    continue

        out_chars.append(ch)
        out_styles.append(cur_style)
        i += 1

    # Post-pass: mark short isolated single-line tokens (<= 12 non-space chars) with STYLE_ISOLATED_BLOCK
    line_start = 0
    total = len(out_chars)
    while line_start < total:
        line_end = line_start
        while line_end < total and out_chars[line_end] != "\n":
            line_end += 1
        non_ws = 0
        for k in range(line_start, line_end):
            if out_chars[k] not in " \t\r":
                non_ws += 1
        if 4 <= non_ws <= 12:
            for k in range(line_start, line_end):
                if out_chars[k] not in " \t\r":
                    out_styles[k] |= STYLE_ISOLATED_BLOCK
        line_start = line_end + 1

    return "".join(out_chars), out_styles
