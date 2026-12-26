"""Stateless 1 -> 0/1 Canonicalizer and streaming HTML email tokenizer.

Uses ONLY model.cann tables (zero platform Unicode normalization / regex dependencies).
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate
from typing import List, Optional, Sequence, Tuple

from .model import (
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
    cps: Tuple[int, ...]
    classes: Sequence[int]
    digit_scripts: Sequence[int]
    src_start: Sequence[int]
    source_styles: Optional[List[int]]
    prefix_width: Sequence[int]
    source_text: str               # Original plain text (or extracted HTML text)
    digit_count: int = 0
    has_at: bool = False
    has_hash: bool = False

    def in_link(self, start: int, end: int) -> bool:
        styles = self.source_styles
        return styles is not None and any(styles[self.src_start[i]] & STYLE_IN_LINK for i in range(start, end))


def canonicalize(
    text: str,
    cann: CannTables,
    per_cp_styles: Optional[List[int]] = None,
) -> CanonDoc:
    """Stateless 1 -> 0/1 canonicalization preserving exact source codepoint offsets."""
    if (text.isascii() and text and text[0] != " " and text[-1] != " " and "  " not in text
            and "\r" not in text and "\n" not in text and "\t" not in text and cann.ascii_columns):
        folded, class_table, script_table = cann.ascii_columns
        raw = text.encode("ascii")
        cps = tuple(raw.translate(folded))
        scripts = raw.translate(script_table)
        n = len(raw)
        return CanonDoc(cps, raw.translate(class_table), scripts, range(n), per_cp_styles, range(n + 1), text,
                        n - scripts.count(0), 64 in cps, 35 in cps)

    entries = list(map(cann.entry, map(ord, text)))
    source: Sequence[int] = range(len(text))
    if entries:
        cps, classes, scripts, widths = zip(*entries)
        # Most messages map one-to-one. Only build an offset list when a
        # scalar can be dropped or whitespace can collapse.
        if (-1 in classes or CC_NEWLINE in classes or classes.count(CC_SPACE) != text.count(" ")
                or text[0] == " " or text[-1] == " " or "  " in text):
            keep: List[int] = []
            for i, cc in enumerate(classes):
                if cc == -1:
                    continue
                if cc == CC_SPACE and (not keep or classes[keep[-1]] in (CC_SPACE, CC_NEWLINE)):
                    continue
                if cc == CC_NEWLINE and ord(text[i]) < 128:
                    if text.startswith("\r\n", i):
                        continue
                    if keep and classes[keep[-1]] == CC_SPACE:
                        keep.pop()
                    if not keep:
                        continue
                keep.append(i)
            while keep and classes[keep[-1]] in (CC_SPACE, CC_NEWLINE):
                keep.pop()
            source = keep
            entries = [entries[i] for i in keep]
            if entries:
                cps, classes, scripts, widths = zip(*entries)
    if not entries:
        cps = classes = scripts = widths = ()
    prefix = range(len(widths) + 1) if widths.count(1) == len(widths) else tuple(accumulate(widths, initial=0))
    return CanonDoc(cps, classes, scripts, source, per_cp_styles, prefix, text,
                    len(scripts) - scripts.count(0), 64 in cps, 35 in cps)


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


_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
_VOID_TAGS = frozenset("area base br col embed hr img input link meta param source track wbr".split())


def _ascii_lower(s: str) -> str:
    return s.translate(_ASCII_LOWER)


def _tag_end(html: str, start: int) -> int:
    quote = None
    for i in range(start, len(html)):
        char = html[i]
        if quote:
            if char == quote:
                quote = None
        elif char == ">":
            return i
        elif char in ("'", '"'):
            quote = char
    return -1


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
        while num < 20 and p < len(attrs_lower) and "0" <= attrs_lower[p] <= "9":
            num = num * 10 + ord(attrs_lower[p]) - 48
            p += 1
        if num >= 20:
            bits |= STYLE_LARGE_FONT
    return bits


def stream_html_to_text(html: str, limit: Optional[int] = None) -> Optional[Tuple[str, List[int]]]:
    """Single-pass streaming HTML tokenizer returning (plain_text, per_cp_style_bits)."""
    out_chars: List[str] = []
    out_styles: List[int] = []
    # Match close tags by name, including unstyled children of a styled tag.
    styles_by_tag: dict[str, List[int]] = {}
    counts = [0] * STYLE_CODE_TAG.bit_length()
    cur_style = 0

    n = len(html)
    i = 0
    skip_tag: Optional[str] = None

    max_output = n if limit is None else limit
    while i < n and len(out_chars) <= max_output:
        ch = html[i]
        if ch == "<":
            # Comment <!-- ... -->
            if html[i : i + 4] == "<!--":
                end_c = html.find("-->", i + 4)
                i = n if end_c < 0 else end_c + 3
                continue
            if skip_tag and not html.startswith("</", i):
                i += 1
                continue
            gt = html.find(">", i + 1)
            if gt < 0:
                break
            tag_raw = html[i + 1:gt].strip()
            if '"' in tag_raw or "'" in tag_raw:
                gt = _tag_end(html, i + 1)
                if gt < 0:
                    break
                tag_raw = html[i + 1:gt].strip()
            i = gt + 1
            if not tag_raw or tag_raw[0] == "!" or tag_raw[0] == "?":
                continue

            is_close = tag_raw[0] == "/"
            tag_body = tag_raw[1:].strip() if is_close else tag_raw
            is_self_close = tag_body.endswith("/")
            if is_self_close:
                tag_body = tag_body[:-1].strip()

            if tag_body.isascii() and tag_body.isalnum():
                tag_name = _ascii_lower(tag_body)
                attrs = ""
            else:
                sp = 0
                while sp < len(tag_body) and tag_body[sp] not in " \t\r\n/":
                    sp += 1
                tag_name = _ascii_lower(tag_body[:sp])
                attrs = tag_body[sp:]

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
                stack = styles_by_tag.get(tag_name)
                if not stack:
                    continue
                bits = stack.pop()
                delta = -1
            elif not is_self_close and tag_name not in _VOID_TAGS:
                bits = _parse_style_attr(_ascii_lower(attrs)) if attrs else 0
                if tag_name in ("b", "strong"):
                    bits |= STYLE_BOLD
                elif tag_name in ("h1", "h2", "h3"):
                    bits |= STYLE_BOLD | STYLE_LARGE_FONT
                elif tag_name == "a":
                    bits |= STYLE_IN_LINK
                elif tag_name in ("code", "kbd", "pre"):
                    bits |= STYLE_CODE_TAG
                stack = styles_by_tag.get(tag_name)
                if stack:
                    stack.append(bits)
                elif bits:
                    styles_by_tag[tag_name] = [bits]
                delta = 1
            else:
                continue
            while bits:
                bit = bits & -bits
                pos = bit.bit_length() - 1
                counts[pos] += delta
                if counts[pos]:
                    cur_style |= bit
                else:
                    cur_style &= ~bit
                bits ^= bit
            continue

        if skip_tag is not None:
            i += 1
            continue

        if ch == "&":
            semi = html.find(";", i + 1, min(n, i + 12))
            if semi > i + 1:
                ent = html[i + 1 : semi]
                decoded: Optional[str] = None
                if ent.startswith("#"):
                    hex_number = ent.startswith(("#x", "#X"))
                    digits = ent[2:] if hex_number else ent[1:]
                    alphabet = "0123456789abcdefABCDEF" if hex_number else "0123456789"
                    if digits and all(c in alphabet for c in digits):
                        val = int(digits, 16 if hex_number else 10)
                        if 0 < val <= 0x10FFFF and not 0xD800 <= val <= 0xDFFF:
                            decoded = chr(val)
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

    if len(out_chars) > max_output:
        return None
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
