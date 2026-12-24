// Stateless 1 -> 0/1 Canonicalizer and streaming HTML email tokenizer.
// Tracks both Unicode codepoint offsets (for cross-language parity) and UTF-16 offsets (for fast JS slicing).

import { CC_DIGIT, CC_NEWLINE, CC_SPACE, CannTables } from "./model.js";

export const STYLE_BOLD = 1 << 0;
export const STYLE_LARGE_FONT = 1 << 1;
export const STYLE_CENTERED = 1 << 2;
export const STYLE_IN_LINK = 1 << 3;
export const STYLE_ISOLATED_BLOCK = 1 << 4;
export const STYLE_CODE_TAG = 1 << 5;

export interface CanonDoc {
  readonly cps: Int32Array;
  readonly classes: Uint8Array;
  readonly widths: Uint8Array;
  readonly digitScripts: Uint8Array;
  readonly srcStart: Int32Array;    // Codepoint offsets (parity with Python/Swift/Kotlin)
  readonly srcEnd: Int32Array;
  readonly u16Start: Int32Array;    // UTF-16 code unit offsets (for JS string.slice)
  readonly u16End: Int32Array;
  readonly rawUpper: Uint8Array;
  readonly styleBits: Uint8Array;
  readonly prefixWidth: Int32Array;
  readonly sourceText: string;
}

export function canonicalize(text: string, cann: CannTables, perCpStyles?: Uint8Array): CanonDoc {
  const cps: number[] = [];
  const classes: number[] = [];
  const widths: number[] = [];
  const digitScripts: number[] = [];
  const srcStart: number[] = [];
  const srcEnd: number[] = [];
  const u16Start: number[] = [];
  const u16End: number[] = [];
  const rawUpper: number[] = [];
  const styleBits: number[] = [];

  const n = text.length;
  let u16Idx = 0;
  let cpIdx = 0;

  while (u16Idx < n) {
    let origCp = text.codePointAt(u16Idx)!;
    const step = origCp > 0xffff ? 2 : 1;
    const curCpIdx = cpIdx;
    const curU16Start = u16Idx;
    const curU16End = u16Idx + step;
    const st = perCpStyles ? perCpStyles[curCpIdx] : 0;

    u16Idx += step;
    cpIdx += 1;

    if (origCp === 0x0d) {
      if (u16Idx < n && text.charCodeAt(u16Idx) === 0x0a) continue;
      origCp = 0x0a;
    }

    if (cann.isDrop(origCp)) continue;

    if (
      origCp === 0x20 || origCp === 0x09 || origCp === 0x00a0 || origCp === 0x1680 ||
      (origCp >= 0x2000 && origCp <= 0x200a) || origCp === 0x202f || origCp === 0x205f || origCp === 0x3000
    ) {
      const len = classes.length;
      if (len === 0 || classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE) continue;
      cps.push(0x20); classes.push(CC_SPACE); widths.push(1); digitScripts.push(0);
      srcStart.push(curCpIdx); srcEnd.push(curCpIdx + 1);
      u16Start.push(curU16Start); u16End.push(curU16End);
      rawUpper.push(0); styleBits.push(st);
      continue;
    }

    if (origCp === 0x0a) {
      if (classes.length > 0 && classes[classes.length - 1] === CC_SPACE) {
        cps.pop(); classes.pop(); widths.pop(); digitScripts.pop();
        srcStart.pop(); srcEnd.pop(); u16Start.pop(); u16End.pop();
        rawUpper.pop(); styleBits.pop();
      }
      if (cps.length === 0) continue;
      cps.push(0x0a); classes.push(CC_NEWLINE); widths.push(1); digitScripts.push(0);
      srcStart.push(curCpIdx); srcEnd.push(curCpIdx + 1);
      u16Start.push(curU16Start); u16End.push(curU16End);
      rawUpper.push(0); styleBits.push(st);
      continue;
    }

    const nd = cann.ndDigitPacked(origCp);
    if (nd >= 0) {
      cps.push(48 + (nd >> 8)); classes.push(CC_DIGIT); widths.push(1); digitScripts.push(nd & 0xff);
      srcStart.push(curCpIdx); srcEnd.push(curCpIdx + 1);
      u16Start.push(curU16Start); u16End.push(curU16End);
      rawUpper.push(0); styleBits.push(st);
      continue;
    }

    const isUp = (origCp >= 65 && origCp <= 90) || (origCp >= 0xff21 && origCp <= 0xff3a) ? 1 : 0;
    const folded = cann.foldCp(origCp);
    const packed = cann.classifyPacked(folded);
    const cc = packed >> 8;
    const w = packed & 0xff;
    if (cc === CC_SPACE) {
      const len = classes.length;
      if (len === 0 || classes[len - 1] === CC_SPACE || classes[len - 1] === CC_NEWLINE) continue;
      cps.push(0x20); classes.push(CC_SPACE); widths.push(1); digitScripts.push(0);
      srcStart.push(curCpIdx); srcEnd.push(curCpIdx + 1);
      u16Start.push(curU16Start); u16End.push(curU16End);
      rawUpper.push(0); styleBits.push(st);
      continue;
    }

    cps.push(folded); classes.push(cc); widths.push(w); digitScripts.push(0);
    srcStart.push(curCpIdx); srcEnd.push(curCpIdx + 1);
    u16Start.push(curU16Start); u16End.push(curU16End);
    rawUpper.push(isUp); styleBits.push(st);
  }

  while (classes.length > 0 && (classes[classes.length - 1] === CC_SPACE || classes[classes.length - 1] === CC_NEWLINE)) {
    cps.pop(); classes.pop(); widths.pop(); digitScripts.pop();
    srcStart.pop(); srcEnd.pop(); u16Start.pop(); u16End.pop();
    rawUpper.pop(); styleBits.pop();
  }

  const pw = new Int32Array(widths.length + 1);
  let acc = 0;
  for (let i = 0; i < widths.length; i++) {
    acc += widths[i];
    pw[i + 1] = acc;
  }

  return {
    cps: new Int32Array(cps),
    classes: new Uint8Array(classes),
    widths: new Uint8Array(widths),
    digitScripts: new Uint8Array(digitScripts),
    srcStart: new Int32Array(srcStart),
    srcEnd: new Int32Array(srcEnd),
    u16Start: new Int32Array(u16Start),
    u16End: new Int32Array(u16End),
    rawUpper: new Uint8Array(rawUpper),
    styleBits: new Uint8Array(styleBits),
    prefixWidth: pw,
    sourceText: text,
  };
}

// ---- Streaming HTML Tokenizer (Zero-Regex) ----

const NAMED_ENTITIES: Record<string, string> = {
  amp: "&", lt: "<", gt: ">", quot: '"', apos: "'",
  nbsp: " ", ensp: " ", emsp: " ", thinsp: " ",
  ndash: "-", mdash: "-", minus: "-",
  copy: "\u00a9", reg: "\u00ae", trade: "\u2122",
  euro: "\u20ac", pound: "\u00a3", yen: "\u00a5", hellip: "...",
  auml: "\u00e4", ouml: "\u00f6", uuml: "\u00fc",
  Auml: "\u00c4", Ouml: "\u00d6", Uuml: "\u00dc", szlig: "\u00df",
  eacute: "\u00e9", egrave: "\u00e8", ecirc: "\u00ea",
  aacute: "\u00e1", agrave: "\u00e0", oacute: "\u00f3",
  uacute: "\u00fa", iacute: "\u00ed", ntilde: "\u00f1",
  ccedil: "\u00e7", Eacute: "\u00c9",
};

const BLOCK_TAGS = new Set([
  "p", "div", "br", "tr", "td", "th", "li", "ul", "ol",
  "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
  "header", "footer", "table", "blockquote", "pre", "hr",
]);

function asciiLower(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    out += c >= 65 && c <= 90 ? String.fromCharCode(c + 32) : s[i];
  }
  return out;
}

function parseStyleAttr(attrsLower: string): number {
  let bits = 0;
  if (
    attrsLower.includes("font-weight:bold") || attrsLower.includes("font-weight: bold") ||
    attrsLower.includes("font-weight:700") || attrsLower.includes("font-weight: 700") ||
    attrsLower.includes("font-weight:600") || attrsLower.includes("font-weight: 600")
  ) bits |= STYLE_BOLD;
  if (
    attrsLower.includes("text-align:center") || attrsLower.includes("text-align: center") ||
    attrsLower.includes('align="center"') || attrsLower.includes("align='center'") ||
    attrsLower.includes("align=center")
  ) bits |= STYLE_CENTERED;
  const pos = attrsLower.indexOf("font-size:");
  if (pos >= 0) {
    let p = pos + 10;
    while (p < attrsLower.length && attrsLower[p] === " ") p++;
    let num = 0, hasD = false;
    while (p < attrsLower.length) {
      const c = attrsLower.charCodeAt(p);
      if (c >= 48 && c <= 57) { num = num * 10 + (c - 48); hasD = true; p++; }
      else break;
    }
    if (hasD && num >= 20) bits |= STYLE_LARGE_FONT;
  }
  return bits;
}

export function streamHtmlToText(html: string): { text: string; styles: Uint8Array } {
  const outChars: string[] = [];
  const outStyles: number[] = [];
  const styleStack: Array<[string, number]> = [];
  let curStyle = 0;

  const recompute = () => {
    let s = 0;
    for (let k = 0; k < styleStack.length; k++) s |= styleStack[k][1];
    return s;
  };

  const n = html.length;
  let i = 0;
  let skipTag: string | null = null;

  while (i < n) {
    const ch = html[i];
    if (ch === "<") {
      if (html.startsWith("<!--", i)) {
        const endC = html.indexOf("-->", i + 4);
        i = endC < 0 ? n : endC + 3;
        continue;
      }
      const gt = html.indexOf(">", i + 1);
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
      const attrsLower = asciiLower(tagBody.slice(sp));

      if (skipTag !== null) {
        if (isClose && tagName === skipTag) skipTag = null;
        continue;
      }
      if (!isClose && (tagName === "script" || tagName === "style" || tagName === "head" || tagName === "title" || tagName === "noscript")) {
        if (!isSelfClose) skipTag = tagName;
        continue;
      }

      if (BLOCK_TAGS.has(tagName)) {
        if (outChars.length > 0 && outChars[outChars.length - 1] !== "\n") {
          outChars.push("\n");
          outStyles.push(0);
        }
      }

      if (isClose) {
        for (let idx = styleStack.length - 1; idx >= 0; idx--) {
          if (styleStack[idx][0] === tagName) { styleStack.splice(idx, 1); break; }
        }
        curStyle = recompute();
      } else if (!isSelfClose) {
        let add = parseStyleAttr(attrsLower);
        if (tagName === "b" || tagName === "strong") add |= STYLE_BOLD;
        else if (tagName === "h1" || tagName === "h2" || tagName === "h3") add |= STYLE_BOLD | STYLE_LARGE_FONT;
        else if (tagName === "a") add |= STYLE_IN_LINK;
        else if (tagName === "code" || tagName === "kbd" || tagName === "pre") add |= STYLE_CODE_TAG;
        if (add !== 0) {
          styleStack.push([tagName, add]);
          curStyle |= add;
        }
      }
      continue;
    }

    if (skipTag !== null) { i++; continue; }

    if (ch === "&") {
      const semi = html.indexOf(";", i + 1);
      if (semi > i + 1 && semi <= i + 11) {
        const ent = html.slice(i + 1, semi);
        let decoded: string | null = null;
        if (ent.startsWith("#x") || ent.startsWith("#X")) {
          const val = parseInt(ent.slice(2), 16);
          if (!Number.isNaN(val) && val > 0 && val <= 0x10ffff && (val < 0xd800 || val > 0xdfff)) {
            decoded = String.fromCodePoint(val);
          }
        } else if (ent.startsWith("#")) {
          const val = parseInt(ent.slice(1), 10);
          if (!Number.isNaN(val) && val > 0 && val <= 0x10ffff && (val < 0xd800 || val > 0xdfff)) {
            decoded = String.fromCodePoint(val);
          }
        } else if (Object.prototype.hasOwnProperty.call(NAMED_ENTITIES, ent)) {
          decoded = NAMED_ENTITIES[ent];
        }
        if (decoded !== null) {
          for (const dc of decoded) {
            outChars.push(dc);
            outStyles.push(curStyle);
          }
          i = semi + 1;
          continue;
        }
      }
    }

    const cp = html.codePointAt(i)!;
    const step = cp > 0xffff ? 2 : 1;
    outChars.push(html.slice(i, i + step));
    outStyles.push(curStyle);
    i += step;
  }

  // Mark short isolated single-line tokens (4..12 non-space chars)
  let lineStart = 0;
  const total = outChars.length;
  while (lineStart < total) {
    let lineEnd = lineStart;
    while (lineEnd < total && outChars[lineEnd] !== "\n") lineEnd++;
    let nonWs = 0;
    for (let k = lineStart; k < lineEnd; k++) {
      if (outChars[k] !== " " && outChars[k] !== "\t" && outChars[k] !== "\r") nonWs++;
    }
    if (nonWs >= 4 && nonWs <= 12) {
      for (let k = lineStart; k < lineEnd; k++) {
        if (outChars[k] !== " " && outChars[k] !== "\t" && outChars[k] !== "\r") outStyles[k] |= STYLE_ISOLATED_BLOCK;
      }
    }
    lineStart = lineEnd + 1;
  }

  return { text: outChars.join(""), styles: new Uint8Array(outStyles) };
}
