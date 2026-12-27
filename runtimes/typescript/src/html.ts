// Zero-regex streaming HTML email tokenizer preserving layout style signals.

import { STYLE_BOLD, STYLE_CENTERED, STYLE_CODE_TAG, STYLE_IN_LINK, STYLE_ISOLATED_BLOCK, STYLE_LARGE_FONT } from "./canon.js";

const NAMED_ENTITIES: Record<string, string> = {
  amp: "&", lt: "<", gt: ">", quot: '"', apos: "'", nbsp: " ", ensp: " ", emsp: " ", thinsp: " ",
  ndash: "-", mdash: "-", minus: "-", copy: "\u00a9", reg: "\u00ae", trade: "\u2122",
  euro: "\u20ac", pound: "\u00a3", yen: "\u00a5", hellip: "...", auml: "\u00e4", ouml: "\u00f6", uuml: "\u00fc",
  Auml: "\u00c4", Ouml: "\u00d6", Uuml: "\u00dc", szlig: "\u00df", eacute: "\u00e9", egrave: "\u00e8", ecirc: "\u00ea",
  aacute: "\u00e1", agrave: "\u00e0", acirc: "\u00e2", atilde: "\u00e3", Atilde: "\u00c3",
  oacute: "\u00f3", ograve: "\u00f2", ocirc: "\u00f4", otilde: "\u00f5", Otilde: "\u00d5",
  uacute: "\u00fa", ugrave: "\u00f9", ucirc: "\u00fb", iacute: "\u00ed", igrave: "\u00ec",
  icirc: "\u00ee", yacute: "\u00fd", oslash: "\u00f8", aring: "\u00e5", ntilde: "\u00f1", ccedil: "\u00e7", Eacute: "\u00c9",
};
const BLOCK_TAGS = new Set("p div br tr td th li ul ol h1 h2 h3 h4 h5 h6 section article header footer table blockquote pre hr".split(" "));
const VOID_TAGS = new Set("area base br col embed hr img input link meta param source track wbr".split(" "));
const SKIP_TAGS = new Set(["script", "style", "head", "title", "noscript"]);

export function asciiLower(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; i++) { const c = s.charCodeAt(i); out += c >= 65 && c <= 90 ? String.fromCharCode(c + 32) : s[i]; }
  return out;
}

function parseStyleAttr(a: string): number {
  let bits = 0;
  if (a.includes("font-weight:bold") || a.includes("font-weight: bold") || a.includes("font-weight:700") || a.includes("font-weight: 700") || a.includes("font-weight:600") || a.includes("font-weight: 600")) bits |= STYLE_BOLD;
  if (a.includes("text-align:center") || a.includes("text-align: center") || a.includes('align="center"') || a.includes("align='center'") || a.includes("align=center")) bits |= STYLE_CENTERED;
  const pos = a.indexOf("font-size:");
  if (pos >= 0) {
    let p = pos + 10, num = 0;
    while (p < a.length && a[p] === " ") p++;
    while (num < 20 && p < a.length) { const c = a.charCodeAt(p++); if (c < 48 || c > 57) break; num = num * 10 + c - 48; }
    if (num >= 20) bits |= STYLE_LARGE_FONT;
  }
  return bits;
}

function tagEnd(html: string, start: number): number {
  let quote = "";
  for (let i = start; i < html.length; i++) {
    const c = html[i];
    if (quote) { if (c === quote) quote = ""; }
    else if (c === ">") return i;
    else if (c === "'" || c === '"') quote = c;
  }
  return -1;
}

function decodeEntity(ent: string): string | null {
  if (ent[0] !== "#") return Object.prototype.hasOwnProperty.call(NAMED_ENTITIES, ent) ? NAMED_ENTITIES[ent] : null;
  const hex = ent[1] === "x" || ent[1] === "X", digits = ent.slice(hex ? 2 : 1);
  if (!digits) return null;
  for (let i = 0; i < digits.length; i++) {
    const c = digits.charCodeAt(i);
    if (!((c >= 48 && c <= 57) || (hex && ((c >= 65 && c <= 70) || (c >= 97 && c <= 102))))) return null;
  }
  const cp = parseInt(digits, hex ? 16 : 10);
  return cp > 0 && cp <= 0x10ffff && (cp < 0xd800 || cp > 0xdfff) ? String.fromCodePoint(cp) : null;
}

export function streamHtmlToText(html: string): { text: string; styles: Uint8Array } | null {
  const limit = 16384, outChars: string[] = [], outStyles: number[] = [];
  const stylesByTag = new Map<string, number[]>(), counts = new Int32Array(6);
  let curStyle = 0, i = 0, skipTag: string | null = null;
  const n = html.length;

  while (i < n && outChars.length <= limit) {
    const ch = html[i];
    if (ch === "<") {
      if (html.startsWith("<!--", i)) { const e = html.indexOf("-->", i + 4); i = e < 0 ? n : e + 3; continue; }
      if (skipTag && !html.startsWith("</", i)) { i++; continue; }
      const gt = tagEnd(html, i + 1);
      if (gt < 0) break;
      const tagRaw = html.slice(i + 1, gt).trim();
      i = gt + 1;
      if (!tagRaw || tagRaw[0] === "!" || tagRaw[0] === "?") continue;
      const isClose = tagRaw[0] === "/";
      let tagBody = isClose ? tagRaw.slice(1).trim() : tagRaw;
      const isSelfClose = tagBody.endsWith("/");
      if (isSelfClose) tagBody = tagBody.slice(0, -1).trim();
      let sp = 0;
      while (sp < tagBody.length && !" \t\r\n/".includes(tagBody[sp])) sp++;
      const tagName = asciiLower(tagBody.slice(0, sp));
      if (skipTag !== null) { if (isClose && tagName === skipTag) skipTag = null; continue; }
      if (!isClose && SKIP_TAGS.has(tagName)) { if (!isSelfClose) skipTag = tagName; continue; }
      if (BLOCK_TAGS.has(tagName) && outChars.length && outChars[outChars.length - 1] !== "\n") { outChars.push("\n"); outStyles.push(0); }
      const stack = stylesByTag.get(tagName);
      let bits: number;
      if (isClose) { if (!stack?.length) continue; bits = stack.pop()!; }
      else if (!isSelfClose && !VOID_TAGS.has(tagName)) {
        bits = sp < tagBody.length ? parseStyleAttr(asciiLower(tagBody.slice(sp))) : 0;
        if (tagName === "b" || tagName === "strong") bits |= STYLE_BOLD;
        else if (tagName === "h1" || tagName === "h2" || tagName === "h3") bits |= STYLE_BOLD | STYLE_LARGE_FONT;
        else if (tagName === "a") bits |= STYLE_IN_LINK;
        else if (tagName === "code" || tagName === "kbd" || tagName === "pre") bits |= STYLE_CODE_TAG;
        if (stack?.length) stack.push(bits); else if (bits) stylesByTag.set(tagName, [bits]);
      } else continue;
      while (bits) {
        const bit = bits & -bits, pos = 31 - Math.clz32(bit);
        counts[pos] += isClose ? -1 : 1;
        curStyle = counts[pos] ? (curStyle | bit) : (curStyle & ~bit);
        bits ^= bit;
      }
      continue;
    }
    if (skipTag !== null) { i++; continue; }
    if (ch === "&") {
      let semi = i + 1;
      const end = Math.min(n, i + 12);
      while (semi < end && html[semi] !== ";") semi++;
      if (semi > i + 1 && semi < end) {
        const decoded = decodeEntity(html.slice(i + 1, semi));
        if (decoded !== null) {
          for (const dc of decoded) { outChars.push(dc); outStyles.push(curStyle); }
          i = semi + 1; continue;
        }
      }
    }
    const cp = html.codePointAt(i)!, step = cp > 0xffff ? 2 : 1;
    outChars.push(html.slice(i, i + step)); outStyles.push(curStyle); i += step;
  }

  if (outChars.length > limit) return null;
  for (let lineStart = 0, total = outChars.length; lineStart < total; ) {
    let lineEnd = lineStart, nonWs = 0;
    while (lineEnd < total && outChars[lineEnd] !== "\n") {
      if (outChars[lineEnd] !== " " && outChars[lineEnd] !== "\t" && outChars[lineEnd] !== "\r") nonWs++;
      lineEnd++;
    }
    if (nonWs >= 4 && nonWs <= 12) {
      for (let k = lineStart; k < lineEnd; k++) if (outChars[k] !== " " && outChars[k] !== "\t" && outChars[k] !== "\r") outStyles[k] |= STYLE_ISOLATED_BLOCK;
    }
    lineStart = lineEnd + 1;
  }
  return { text: outChars.join(""), styles: new Uint8Array(outStyles) };
}
