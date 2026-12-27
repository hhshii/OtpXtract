"""Stateless 1 -> 0/1 Canonicalizer and streaming HTML email tokenizer."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate
from typing import Dict, List, Optional, Sequence, Tuple

from .model import CC_NEWLINE, CC_SPACE, CannTables

STYLE_BOLD = 1 << 0
STYLE_LARGE_FONT = 1 << 1
STYLE_CENTERED = 1 << 2
STYLE_IN_LINK = 1 << 3
STYLE_ISOLATED_BLOCK = 1 << 4
STYLE_CODE_TAG = 1 << 5


class CanonDoc:
    __slots__ = (
        "cps", "classes", "digit_scripts", "src_start", "source_styles",
        "prefix_width", "source_text", "digit_count", "has_at", "has_hash", "unit_width",
    )

    def __init__(
        self, cps: Sequence[int], classes: bytes, digit_scripts: bytes, src_start: Sequence[int],
        source_styles: Optional[List[int]], prefix_width: Sequence[int], source_text: str,
        digit_count: int = 0, has_at: bool = False, has_hash: bool = False, unit_width: bool = True,
    ) -> None:
        self.cps = cps
        self.classes = classes
        self.digit_scripts = digit_scripts
        self.src_start = src_start
        self.source_styles = source_styles
        self.prefix_width = prefix_width
        self.source_text = source_text
        self.digit_count = digit_count
        self.has_at = has_at
        self.has_hash = has_hash
        self.unit_width = unit_width

    def in_link(self, start: int, end: int) -> bool:
        styles = self.source_styles
        return styles is not None and any(styles[self.src_start[i]] & STYLE_IN_LINK for i in range(start, end))


def canonicalize(
    text: str,
    cann: CannTables,
    per_cp_styles: Optional[List[int]] = None,
) -> CanonDoc:
    """Stateless 1 -> 0/1 canonicalization preserving exact source codepoint offsets."""
    if not text:
        return CanonDoc(b"", b"", b"", (), per_cp_styles, (0,), text, 0, False, False, True)

    if (text.isascii() and text[0] != " " and text[-1] != " " and "  " not in text
            and "\r" not in text and "\n" not in text and "\t" not in text and cann.ascii_columns):
        folded, class_table, script_table = cann.ascii_columns
        raw = text.encode("ascii")
        cps = raw.translate(folded)
        scripts = raw.translate(script_table)
        n = len(raw)
        return CanonDoc(
            cps, raw.translate(class_table), scripts, range(n), per_cp_styles,
            range(n + 1), text, n - scripts.count(0), 64 in cps, 35 in cps, True,
        )

    cache = cann.char_cache
    try:
        entries = list(map(cache.__getitem__, text))
    except KeyError:
        cann.fill_chars(text)
        entries = list(map(cache.__getitem__, text))

    source: Sequence[int] = range(len(text))
    cps_t, classes_t, scripts_t, widths_t = zip(*entries)
    if (-1 in classes_t or CC_NEWLINE in classes_t or classes_t.count(CC_SPACE) != text.count(" ")
            or text[0] == " " or text[-1] == " " or "  " in text):
        keep: List[int] = []
        for i, cc in enumerate(classes_t):
            if cc == -1:
                continue
            if cc == CC_SPACE and (not keep or classes_t[keep[-1]] in (CC_SPACE, CC_NEWLINE)):
                continue
            if cc == CC_NEWLINE and ord(text[i]) < 128:
                if text.startswith("\r\n", i):
                    continue
                if keep and classes_t[keep[-1]] == CC_SPACE:
                    keep.pop()
                if not keep:
                    continue
            keep.append(i)
        while keep and classes_t[keep[-1]] in (CC_SPACE, CC_NEWLINE):
            keep.pop()
        source = keep
        entries = [entries[i] for i in keep]
        if not entries:
            return CanonDoc(b"", b"", b"", (), per_cp_styles, (0,), text, 0, False, False, True)
        cps_t, classes_t, scripts_t, widths_t = zip(*entries)

    cps_seq: Sequence[int] = bytes(cps_t) if max(cps_t) < 128 else cps_t
    classes_b = bytes(classes_t)
    scripts_b = bytes(scripts_t)
    unit_w = widths_t.count(1) == len(widths_t)
    prefix: Sequence[int] = range(len(widths_t) + 1) if unit_w else tuple(accumulate(widths_t, initial=0))
    return CanonDoc(
        cps_seq, classes_b, scripts_b, source, per_cp_styles, prefix, text,
        len(scripts_b) - scripts_b.count(0), 64 in cps_seq, 35 in cps_seq, unit_w,
    )


_NAMED_ENTITIES: Dict[str, str] = {
    "amp": "&", "lt": "<", "gt": ">", "quot": '"', "apos": "'",
    "nbsp": " ", "ensp": " ", "emsp": " ", "thinsp": " ", "ndash": "-", "mdash": "-", "minus": "-",
    "copy": "\u00A9", "reg": "\u00AE", "trade": "\u2122", "euro": "\u20AC", "pound": "\u00A3", "yen": "\u00A5",
    "hellip": "...", "auml": "\u00E4", "ouml": "\u00F6", "uuml": "\u00FC", "Auml": "\u00C4", "Ouml": "\u00D6",
    "Uuml": "\u00DC", "szlig": "\u00DF", "eacute": "\u00E9", "egrave": "\u00E8", "ecirc": "\u00EA",
    "aacute": "\u00E1", "agrave": "\u00E0", "acirc": "\u00E2", "atilde": "\u00E3", "Atilde": "\u00C3",
    "oacute": "\u00F3", "ograve": "\u00F2", "ocirc": "\u00F4", "otilde": "\u00F5", "Otilde": "\u00D5",
    "uacute": "\u00FA", "ugrave": "\u00F9", "ucirc": "\u00FB", "iacute": "\u00ED", "igrave": "\u00EC",
    "icirc": "\u00EE", "yacute": "\u00FD", "oslash": "\u00F8", "aring": "\u00E5", "ntilde": "\u00F1",
    "ccedil": "\u00E7", "Eacute": "\u00C9",
}
_BLOCK_TAGS = frozenset("p div br tr td th li ul ol h1 h2 h3 h4 h5 h6 section article header footer table blockquote pre hr".split())
_VOID_TAGS = frozenset("area base br col embed hr img input link meta param source track wbr".split())
_SKIP_TAGS = frozenset(("script", "style", "head", "title", "noscript"))
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")


def _ascii_lower(s: str) -> str:
    return s.translate(_ASCII_LOWER)


def _tag_end(html: str, start: int) -> int:
    quote = None
    for i in range(start, len(html)):
        ch = html[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch == ">":
            return i
        elif ch in ("'", '"'):
            quote = ch
    return -1


def _parse_style_attr(a: str) -> int:
    bits = 0
    if any(k in a for k in ("font-weight:bold", "font-weight: bold", "font-weight:700", "font-weight: 700", "font-weight:600", "font-weight: 600")):
        bits |= STYLE_BOLD
    if any(k in a for k in ("text-align:center", "text-align: center", 'align="center"', "align='center'", "align=center")):
        bits |= STYLE_CENTERED
    pos = a.find("font-size:")
    if pos >= 0:
        p = pos + 10
        while p < len(a) and a[p] == " ":
            p += 1
        num = 0
        while num < 20 and p < len(a) and "0" <= a[p] <= "9":
            num = num * 10 + ord(a[p]) - 48
            p += 1
        if num >= 20:
            bits |= STYLE_LARGE_FONT
    return bits


def stream_html_to_text(html: str, limit: Optional[int] = None) -> Optional[Tuple[str, List[int]]]:
    """Single-pass streaming HTML tokenizer returning (plain_text, per_cp_style_bits)."""
    out_chars: List[str] = []
    out_styles: List[int] = []
    styles_by_tag: Dict[str, List[int]] = {}
    counts = [0] * 6
    cur_style, n, i = 0, len(html), 0
    skip_tag: Optional[str] = None
    max_out = n if limit is None else limit

    while i < n and len(out_chars) <= max_out:
        ch = html[i]
        if ch == "<":
            if html.startswith("<!--", i):
                end_c = html.find("-->", i + 4)
                i = n if end_c < 0 else end_c + 3
                continue
            if skip_tag and not html.startswith("</", i):
                nxt = html.find("</", i + 1)
                i = n if nxt < 0 else nxt
                continue
            gt = html.find(">", i + 1)
            if gt < 0:
                break
            tag_raw = html[i + 1 : gt].strip()
            if '"' in tag_raw or "'" in tag_raw:
                gt = _tag_end(html, i + 1)
                if gt < 0:
                    break
                tag_raw = html[i + 1 : gt].strip()
            i = gt + 1
            if not tag_raw or tag_raw[0] in "!?":
                continue
            is_close = tag_raw[0] == "/"
            tag_body = tag_raw[1:].strip() if is_close else tag_raw
            is_self = tag_body.endswith("/")
            if is_self:
                tag_body = tag_body[:-1].strip()
            if tag_body.isascii() and tag_body.isalnum():
                tag_name, attrs = _ascii_lower(tag_body), ""
            else:
                sp = 0
                while sp < len(tag_body) and tag_body[sp] not in " \t\r\n/":
                    sp += 1
                tag_name, attrs = _ascii_lower(tag_body[:sp]), tag_body[sp:]
            if skip_tag is not None:
                if is_close and tag_name == skip_tag:
                    skip_tag = None
                continue
            if not is_close and tag_name in _SKIP_TAGS:
                if not is_self:
                    skip_tag = tag_name
                continue
            if tag_name in _BLOCK_TAGS and out_chars and out_chars[-1] != "\n":
                out_chars.append("\n")
                out_styles.append(0)
            if is_close:
                stack = styles_by_tag.get(tag_name)
                if not stack:
                    continue
                bits, delta = stack.pop(), -1
            elif not is_self and tag_name not in _VOID_TAGS:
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
                cur_style = (cur_style | bit) if counts[pos] else (cur_style & ~bit)
                bits ^= bit
            continue

        if skip_tag is not None:
            nxt = html.find("<", i + 1)
            i = n if nxt < 0 else nxt
            continue

        if ch == "&":
            semi = html.find(";", i + 1, min(n, i + 12))
            if semi > i + 1:
                ent = html[i + 1 : semi]
                decoded: Optional[str] = None
                if ent[0] == "#":
                    is_hex = len(ent) > 1 and ent[1] in "xX"
                    digits = ent[2:] if is_hex else ent[1:]
                    alpha = "0123456789abcdefABCDEF" if is_hex else "0123456789"
                    if digits and all(c in alpha for c in digits):
                        val = int(digits, 16 if is_hex else 10)
                        if 0 < val <= 0x10FFFF and not 0xD800 <= val <= 0xDFFF:
                            decoded = chr(val)
                else:
                    decoded = _NAMED_ENTITIES.get(ent)
                if decoded is not None:
                    out_chars.extend(decoded)
                    out_styles.extend((cur_style,) * len(decoded))
                    i = semi + 1
                    continue

        # Bulk-copy plain text span up to next '<' or '&' (or limit)
        lt = html.find("<", i + 1)
        amp = html.find("&", i + 1)
        end = n
        if lt >= 0:
            end = lt
        if amp >= 0 and amp < end:
            end = amp
        cap = max_out + 1 - len(out_chars)
        if end - i > cap:
            end = i + cap
        chunk = html[i:end]
        out_chars.extend(chunk)
        out_styles.extend((cur_style,) * len(chunk))
        i = end

    if len(out_chars) > max_out:
        return None
    text = "".join(out_chars)
    line_start, total = 0, len(text)
    while line_start < total:
        line_end = text.find("\n", line_start)
        if line_end < 0:
            line_end = total
        non_ws = sum(1 for k in range(line_start, line_end) if text[k] not in " \t\r")
        if 4 <= non_ws <= 12:
            for k in range(line_start, line_end):
                if text[k] not in " \t\r":
                    out_styles[k] |= STYLE_ISOLATED_BLOCK
        line_start = line_end + 1
    return text, out_styles
