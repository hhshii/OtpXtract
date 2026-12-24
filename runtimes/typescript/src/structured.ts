// Zero-regex structured extractors: provider, domain, expiresIn (seconds), intent.

import { CanonDoc } from "./canon.js";
import {
  CAT_CHANGE_CONTACT,
  CAT_EXPIRY,
  CAT_SHORT_LABEL,
  CAT_STRONG_LABEL,
  CAT_UNIT_TIME,
  CC_DIGIT,
  CC_NEWLINE,
  CC_SPACE,
} from "./model.js";
import { Candidate, LexiconHit, WebOtpMatch } from "./scanner.js";

const BRACKET_PAIRS: ReadonlyArray<[string, string]> = [
  ["【", "】"], ["〖", "〗"], ["[", "]"], ["『", "』"],
  ["「", "」"], ["〈", "〉"], ["《", "》"], ["［", "］"],
];

const CARRIER_NOISE = new Set([
  "web발신", "국외발신", "국제발신", "광고", "성인",
  "sms", "notice", "alert", "info", "notification", "reminder", "warning",
  "通知", "提醒", "系统通知", "系統通知", "短信", "簡訊", "公告", "安全提醒", "温馨提示", "溫馨提示",
  "安全验证", "安全驗證", "登录保护", "登入保護", "个人信息保护", "身份验证", "身份驗證", "身份认证", "身份認證",
  "境外短信", "国际短信", "國際簡訊", "海外短信", "广告", "廣告", "sms alert", "security alert",
  "otp", "code", "verification", "verification code", "验证码", "驗證碼", "认证码", "認證碼", "校验码", "校驗碼",
]);

const PROVIDER_STOP_WORDS = new Set([
  "your", "the", "this", "that", "a", "an", "my", "our", "new", "one",
  "account", "login", "log-in", "sign-in", "signin", "verification", "verify",
  "security", "confirmation", "confirm", "authentication", "auth", "access",
  "one-time", "onetime", "temporary", "temp", "single-use", "2fa", "mfa",
  "sms", "text", "message", "email", "phone", "mobile", "device", "app", "service",
  "code", "passcode", "password", "otp", "pin", "token", "id", "api",
  "use", "enter", "type", "input", "is", "are", "was", "for", "from", "with", "to", "in", "on", "at", "of",
  "est", "votre", "le", "la", "un", "une", "pour", "de",
  "ist", "ihr", "dein", "der", "die", "das", "fur", "von", "lautet",
  "es", "tu", "su", "el", "para", "del",
  "e", "seu", "do", "da", "o",
  "il", "tuo", "suo", "di", "per",
  "ваш", "твои", "твой", "код", "для", "от", "twoj", "twój", "uw", "je", "anda", "kode",
  "please", "here", "never", "not", "share", "valid", "expires", "sent", "requested", "following",
  "vas", "váš", "din", "ditt", "dit", "jouw", "ihre", "sizin", "vérification", "verificacion",
  "请勿向任何人透露", "请勿向任何人透露您", "向任何人透露", "透露您", "透露",
  "pickup", "delivery", "reservation", "collection", "postal", "discount", "promo", "zip", "coupon",
  "order", "ref", "reference", "transaction", "warning", "alert", "note", "notice", "reminder", "dear",
  "card", "bank", "payment", "request", "recovery", "reset", "activation", "two-factor", "pass",
  "口令", "通行证", "通行證", "手机号码", "信息", "短信通知", "提示", "一次性密码", "用户", "用戶", "支付", "交易", "本次登录",
  "新的", "业务", "業務", "访客", "訪客", "会员", "會員", "为您", "為您", "是您", "您在", "您本次",
  "登录时", "登入時", "登录验证", "登入驗證", "激活", "啟用", "另一个", "另一個", "이메일", "수신된",
  "您的", "你的", "本次", "当前", "當前", "本机", "本機", "短信", "簡訊", "手机", "手機", "位数", "6位数",
  "账号", "帐号", "账户", "帳戶", "登录", "登入", "登錄", "注册", "註冊", "安全", "动态", "動態", "绑定", "綁定",
  "一次性", "验证码", "驗證碼", "校验码", "校驗碼", "动态码", "動態碼", "确认码", "確認碼", "请勿", "請勿",
  "认证码", "認證碼", "动态口令", "動態口令", "绑定手机",
  "アカウント", "あなた", "ログイン", "認証", "確認", "セキュリティ", "ワンタイム",
  "본인", "인증", "로그인", "보안", "확인", "일회용", "الخاص", "بك", "שלך", "आपका", "คุณ", "ของ",
]);

const TRAILING_FILLERS = [
  " account", " id", " api", " app", " service", " online", " banking", " security",
  "账号", "帐号", "账户", "帐户", "帳戶", "帳號", "アカウント", "계정",
];

const TWO_PART_TLDS = new Set([
  "co.jp", "ne.jp", "or.jp", "co.uk", "org.uk", "com.cn", "net.cn", "org.cn",
  "com.hk", "com.tw", "com.au", "com.br", "com.sg", "com.my", "co.kr", "co.in",
  "com.mx", "com.tr", "co.nz", "co.id", "com.ar", "com.sa", "co.za", "com.vn",
]);

const KNOWN_LOWER_CASING: Record<string, string> = {
  github: "GitHub", gitlab: "GitLab", google: "Google", apple: "Apple",
  openai: "OpenAI", chatgpt: "ChatGPT", paypal: "PayPal", ebay: "eBay",
  youtube: "YouTube", linkedin: "LinkedIn", whatsapp: "WhatsApp",
  tiktok: "TikTok", wechat: "WeChat", aws: "AWS", qq: "QQ", x: "X",
};

const UNIT_SECONDS: Record<string, number> = {
  second: 1, seconds: 1, sec: 1, secs: 1, s: 1,
  "秒": 1, "秒钟": 1, "秒鐘": 1, "秒間": 1, "초": 1, saniye: 1, sekunden: 1,
  segundos: 1, secondi: 1, "секунд": 1, detik: 1, giay: 1, "วินาที": 1, "ثانية": 1,
  minute: 60, minutes: 60, min: 60, mins: 60,
  "分": 60, "分钟": 60, "分鐘": 60, "分内": 60, "分內": 60, "分間": 60, "분": 60, "분간": 60,
  dakika: 60, minuten: 60, minutos: 60, minuti: 60, "минут": 60, "минуты": 60,
  "минуту": 60, menit: 60, phut: 60, "นาที": 60, "دقائق": 60, "دقيقة": 60, "دقیقه": 60, "דקות": 60,
  hour: 3600, hours: 3600, hr: 3600, hrs: 3600,
  "小时": 3600, "小時": 3600, "時間": 3600, "시간": 3600, stunde: 3600, stunden: 3600,
  heures: 3600, horas: 3600, ore: 3600, "часа": 3600, "часов": 3600,
};

const WRITTEN_NUMBERS: Record<string, number> = {
  "一": 1, "两": 2, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5,
  "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十五": 15, "二十": 20, "三十": 30,
  one: 1, two: 2, three: 3, five: 5, ten: 10, fifteen: 15, thirty: 30,
};

function foldFullwidthStr(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; i++) {
    const o = s.charCodeAt(i);
    out += o >= 0xff01 && o <= 0xff5e ? String.fromCharCode(o - 0xfee0) : s[i];
  }
  return out;
}

function simpleLower(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; i++) {
    const o = s.charCodeAt(i);
    if (o >= 0x0300 && o <= 0x036f) continue;
    if (o >= 65 && o <= 90) out += String.fromCharCode(o + 32);
    else if (o >= 0x00c0 && o <= 0x00de && o !== 0x00d7) out += String.fromCharCode(o + 32);
    else if (o >= 0x0410 && o <= 0x042f) out += String.fromCharCode(o + 32);
    else out += s[i];
  }
  return out;
}

function isAsciiStr(s: string): boolean {
  for (let i = 0; i < s.length; i++) if (s.charCodeAt(i) >= 128) return false;
  return true;
}

const TRIM_L = " \t:：-—·•.,;\"'()[]【】「」『』<>";
const TRIM_R = " \t:：-—·•.,;\"'()[]【】「」『』<>的の의";

function cleanProviderCandidate(raw: string, winningCode: string | null): string | null {
  let s = foldFullwidthStr(raw).trim();
  while (s.length > 0 && TRIM_L.includes(s[0])) s = s.slice(1);
  while (s.length > 0 && TRIM_R.includes(s[s.length - 1])) s = s.slice(0, -1);
  s = s.trim();
  if (!s || s.length > 36) return null;
  if (s.includes("@") || s.includes("://") || simpleLower(s).includes("www.")) return null;

  let low = simpleLower(s);
  for (const f of TRAILING_FILLERS) {
    if (low.endsWith(f) && s.length > f.length + 1) {
      s = s.slice(0, s.length - f.length).trim();
      low = simpleLower(s);
    }
  }
  if (!s || s.length > 32) return null;
  if (winningCode && s.includes(winningCode)) return null;

  let dRun = 0;
  let hasNonDigit = false;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c >= 48 && c <= 57) {
      dRun++;
      if (dRun >= 4) return null;
    } else {
      dRun = 0;
      if (s[i] !== " " && s[i] !== "\t" && s[i] !== "-" && s[i] !== "_" && s[i] !== ".") hasNonDigit = true;
    }
  }
  if (!hasNonDigit) return null;
  if (CARRIER_NOISE.has(low) || PROVIDER_STOP_WORDS.has(low)) return null;

  const words = low.split(/\s+/).filter(Boolean);
  if (words.length > 0 && words.every((w) => PROVIDER_STOP_WORDS.has(w))) return null;

  if (Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, low) && s === low) {
    return KNOWN_LOWER_CASING[low];
  }
  return s;
}

function domainToProvider(host: string): string | null {
  const parts = simpleLower(host).split(".").filter(Boolean);
  if (parts.length < 2) return null;
  const suffix = parts[parts.length - 2] + "." + parts[parts.length - 1];
  const offset = TWO_PART_TLDS.has(suffix) ? 3 : 2;
  if (parts.length < offset) return null;
  const label = parts[parts.length - offset];
  if (label === "example" || label === "test" || label === "invalid" || label === "localhost") return null;
  if (Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, label)) return KNOWN_LOWER_CASING[label];
  if (!label) return null;
  return label[0].toUpperCase() + label.slice(1);
}

function extractFromBrackets(section: string, winningCode: string | null): string | null {
  let pos = 0;
  const n = section.length;
  while (pos < n && (section[pos] === " " || section[pos] === "\t" || section[pos] === "\r" || section[pos] === "\n")) pos++;
  let foundAny = true;
  while (foundAny && pos < n) {
    foundAny = false;
    for (const [op, cl] of BRACKET_PAIRS) {
      if (section.startsWith(op, pos)) {
        const end = section.indexOf(cl, pos + op.length);
        if (end > pos + op.length && end - pos <= 40) {
          const inner = section.slice(pos + op.length, end);
          const cleaned = cleanProviderCandidate(inner, winningCode);
          if (cleaned !== null) return cleaned;
          pos = end + cl.length;
          while (pos < n && (section[pos] === " " || section[pos] === "\t")) pos++;
          foundAny = true;
          break;
        }
      }
    }
  }
  const sTrim = section.trimEnd();
  for (const [op, cl] of [["【", "】"], ["［", "］"]]) {
    if (sTrim.endsWith(cl)) {
      const st = sTrim.lastIndexOf(op);
      if (st >= 0 && sTrim.length - st <= 32) {
        const cleaned = cleanProviderCandidate(sTrim.slice(st + 1, -1), winningCode);
        if (cleaned !== null) return cleaned;
      }
    }
  }
  return null;
}

function selectSection(doc: CanonDoc, candidates: Candidate[], winnerIdx: number): [number, number] {
  const n = doc.cps.length;
  if (candidates.length <= 1) return [0, n];
  const wCand = candidates[winnerIdx];
  let hasNl = false;
  for (let k = 0; k < n; k++) if (doc.classes[k] === CC_NEWLINE) { hasNl = true; break; }
  let start = 0, end = n;
  if (winnerIdx > 0) {
    const prevEnd = candidates[winnerIdx - 1].endCp;
    for (let k = prevEnd; k < wCand.startCp; k++) {
      const c = doc.cps[k];
      if (doc.classes[k] === CC_NEWLINE || (!hasNl && (c === 0x3002 || c === 33 || c === 63 || c === 59 || c === 46))) {
        start = k + 1; break;
      }
    }
  }
  if (winnerIdx + 1 < candidates.length) {
    const nextStart = candidates[winnerIdx + 1].startCp;
    for (let k = nextStart - 1; k >= wCand.endCp; k--) {
      const c = doc.cps[k];
      if (doc.classes[k] === CC_NEWLINE || (!hasNl && (c === 0x3002 || c === 33 || c === 63 || c === 59 || c === 46))) {
        end = k; break;
      }
    }
  }
  return [start, end];
}

export function extractDomain(webMatches: WebOtpMatch[], winningCode: string): string | null {
  const hosts = Array.from(new Set(webMatches.filter((w) => w.code === winningCode).map((w) => w.domain))).sort();
  return hosts.length === 1 ? hosts[0] : null;
}

export function extractProvider(
  doc: CanonDoc,
  candidates: Candidate[],
  winnerIdx: number,
  hits: LexiconHit[],
  webMatches: WebOtpMatch[],
): string | null {
  if (doc.cps.length === 0) return null;
  const winner = candidates[winnerIdx];
  let [secS, secE] = selectSection(doc, candidates, winnerIdx);
  if (secS >= secE) { secS = 0; secE = doc.cps.length; }

  const srcU16S = doc.u16Start[secS];
  const srcU16E = doc.u16End[secE - 1];
  let section = doc.sourceText.slice(srcU16S, srcU16E).trim();
  if (section.startsWith("<#>")) section = section.slice(3).trim();

  // 1. Bracketed signature
  const br = extractFromBrackets(section, winner.code);
  if (br !== null) return br;

  // 2. WebOTP domain
  const dom = extractDomain(webMatches, winner.code);
  if (dom !== null) {
    const db = domainToProvider(dom);
    if (db !== null) return db;
  }

  // 3. Leading Provider: header
  const strongLbls = hits
    .filter((h) => h.catId === CAT_STRONG_LABEL && h.startCp >= secS && h.endCp <= secE)
    .sort((a, b) => (b.endCp - b.startCp) - (a.endCp - a.startCp));
  const shortLbls = hits.filter(
    (h) => h.catId === CAT_SHORT_LABEL && h.startCp >= secS && h.endCp <= secE &&
      !strongLbls.some((s) => s.startCp <= h.startCp && h.endCp <= s.endCp),
  );
  const labelHits = [...strongLbls, ...shortLbls];

  for (const sepCh of [":", "："]) {
    const cIdx = section.indexOf(sepCh);
    if (cIdx >= 1 && cIdx <= 24) {
      const head = section.slice(0, cIdx);
      if (!head.includes("\n") && !head.includes("。") && !head.includes(",") && !head.includes("，")) {
        const headEndU16 = srcU16S + cIdx;
        const hasLbl = labelHits.some((lh) => doc.u16Start[lh.startCp] < headEndU16);
        if (!hasLbl) {
          const cleaned = cleanProviderCandidate(head, winner.code);
          if (cleaned !== null) return cleaned;
        }
      }
    }
  }

  // 4. Preposition phrase right after winning label or code
  const prepWords = [
    "for logging in to ", "for signing in to ", "for login to ", "for sign in to ",
    "to log in to ", "to sign in to ", "to log into ", "to verify your ",
    "for your ", "for ", "from ", "of ", "pour ", "para ", "per ", "fur ", "für ",
    "do ", "da ", "di ", "de ", "dla ", "для ", "от ", "cua ", "của ", "untuk ", "من ",
  ];
  const copulaStop = new Set(["is", "was", "are", "est", "ist", "es", "e", "è", "é", "to", "la", "là", "adalah", "هو", "है"]);

  const brandAfter = (u16Offset: number): string | null => {
    let frag = doc.sourceText.slice(u16Offset, Math.min(srcU16E, u16Offset + 48));
    for (const sc of ["\n", "。", "，", ",", ";", "；", "!", "！", "?", "？", ":"]) {
      const idxS = frag.indexOf(sc);
      if (idxS >= 0) frag = frag.slice(0, idxS);
    }
    const fragTrim = frag.trimStart();
    const fragL = simpleLower(fragTrim);
    let matchedPrep: string | null = null;
    for (const pw of prepWords) {
      if (fragL.startsWith(pw)) { matchedPrep = pw; break; }
    }
    if (matchedPrep === null) return null;
    const rest = fragTrim.slice(matchedPrep.length).trim();
    const tokens = rest.split(/\s+/).filter(Boolean);
    const picked: string[] = [];
    for (let ti = 0; ti < Math.min(4, tokens.length); ti++) {
      const tok = tokens[ti];
      const tokTrim = tok.replace(/[.,]+$/, "");
      const tl = simpleLower(tokTrim);
      if (copulaStop.has(tl)) break;
      let hasD = false, hasL = false;
      for (let k = 0; k < tok.length; k++) {
        const c = tok.charCodeAt(k);
        if (c >= 48 && c <= 57) hasD = true;
        else if ((c >= 65 && c <= 90) || (c >= 97 && c <= 122)) hasL = true;
      }
      if (hasD && !hasL) break;
      if (PROVIDER_STOP_WORDS.has(tl) && picked.length > 0) break;
      if ((tl === "of" || tl === "and" || tl === "&" || tl === "de" || tl === "du") && picked.length > 0) {
        picked.push(tok); continue;
      }
      if (PROVIDER_STOP_WORDS.has(tl) && picked.length === 0) break;
      picked.push(tokTrim);
    }
    if (picked.length > 0) return cleanProviderCandidate(picked.join(" "), winner.code);
    return null;
  };

  for (const lh of labelHits) {
    const b = brandAfter(doc.u16End[lh.endCp - 1]);
    if (b !== null) return b;
  }
  const bAfterCode = brandAfter(winner.u16End);
  if (bAfterCode !== null) return bAfterCode;

  // 5. Phrase immediately BEFORE a strong/short label
  const leftSeps = ["\n", "。", "，", ",", "、", ":", "：", ";", "；", "（", "(", "【", "[", "】", "]", "）", ")"];
  const leftPrefs = ["为您的", "為您的", "是您的", "您的", "你的", "为", "為", "是", "正在登录", "正在登入", "欢迎登录", "はあなたの", "あなたの"];
  const leftSufs = ["'s", "’s", "的", "の", "의", "登录", "登入", "登錄", "短信", "簡訊", "支付", "注册", "註冊", "账号", "帳號", "动态", "動態", "安全", "身份", "一次性", "验证", "驗證", "认证", "認證", "校验", "校驗"];

  for (const lh of labelHits) {
    const lsU16 = doc.u16Start[lh.startCp];
    let leftFrag = doc.sourceText.slice(Math.max(srcU16S, lsU16 - 40), lsU16);
    for (const sepC of leftSeps) {
      const posS = leftFrag.lastIndexOf(sepC);
      if (posS >= 0) leftFrag = leftFrag.slice(posS + 1);
    }
    leftFrag = leftFrag.trim();
    let dP = 0;
    while (dP < leftFrag.length && "0123456789 -".includes(leftFrag[dP])) dP++;
    if (dP > 0) leftFrag = leftFrag.slice(dP).trim();
    if (!leftFrag) continue;

    let changed = true;
    while (changed) {
      changed = false;
      for (const pref of leftPrefs) {
        if (leftFrag.startsWith(pref)) { leftFrag = leftFrag.slice(pref.length).trim(); changed = true; }
      }
    }
    changed = true;
    while (changed) {
      changed = false;
      for (const suf of leftSufs) {
        if (leftFrag.endsWith(suf) && leftFrag.length > suf.length) {
          leftFrag = leftFrag.slice(0, leftFrag.length - suf.length).trim();
          changed = true;
        }
      }
    }
    if (!leftFrag) continue;

    if (leftFrag.includes(" ")) {
      const toks = leftFrag.split(/\s+/).filter(Boolean);
      const kept: string[] = [];
      for (let ti = toks.length - 1; ti >= 0; ti--) {
        const tok = toks[ti];
        const tl = simpleLower(tok);
        if ((tl === "of" || tl === "and" || tl === "&") && kept.length > 0) { kept.push(tok); continue; }
        if (tl === "bank" && kept.length > 0 && simpleLower(kept[kept.length - 1]) === "of") { kept.push(tok); continue; }
        if (PROVIDER_STOP_WORDS.has(tl)) break;
        if (isAsciiStr(tok)) {
          const c0 = tok.charCodeAt(0);
          let hasDig = false;
          for (let k = 0; k < tok.length; k++) if (tok.charCodeAt(k) >= 48 && tok.charCodeAt(k) <= 57) hasDig = true;
          if (!(c0 >= 65 && c0 <= 90) && !Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, tl) && !hasDig) {
            if (kept.length > 0) break;
            continue;
          }
        }
        kept.push(tok);
        if (kept.length >= 3) break;
      }
      if (kept.length > 0) {
        const cleaned = cleanProviderCandidate(kept.reverse().join(" "), winner.code);
        if (cleaned !== null) return cleaned;
      }
    } else {
      const cleaned = cleanProviderCandidate(leftFrag, winner.code);
      if (cleaned !== null) return cleaned;
    }
  }

  // 5.5 Action-object brand extraction
  const secL = simpleLower(section);
  for (const act of ["to sign in to ", "to log in to ", "to log into ", "for logging in to ", "for signing in to "]) {
    const idxA = secL.indexOf(act);
    if (idxA >= 0) {
      let rest = section.slice(idxA + act.length);
      for (const sc of ["\n", ".", ",", ";", "!", "?", ":"]) {
        const ps = rest.indexOf(sc);
        if (ps >= 0) rest = rest.slice(0, ps);
      }
      const cleaned = cleanProviderCandidate(rest.trim(), winner.code);
      if (cleaned !== null) return cleaned;
    }
  }
  for (const actZh of ["正在登录", "正在登入", "正在登錄", "欢迎登录", "欢迎使用"]) {
    const idxZ = section.indexOf(actZh);
    if (idxZ >= 0) {
      let rest = section.slice(idxZ + actZh.length);
      for (const sc of ["\n", "，", ",", "、", "。", "：", ":", " "]) {
        const ps = rest.indexOf(sc);
        if (ps >= 0) rest = rest.slice(0, ps);
      }
      const cleaned = cleanProviderCandidate(rest.trim(), winner.code);
      if (cleaned !== null) return cleaned;
    }
  }

  // 6. Brand prefix on candidate
  if (winner.brandPrefix !== null) return winner.brandPrefix;
  return null;
}

function sliceCanonStr(doc: CanonDoc, s: number, e: number): string {
  let out = "";
  for (let k = s; k < e; k++) out += String.fromCodePoint(doc.cps[k]);
  return out;
}

export function extractExpiresIn(doc: CanonDoc, hits: LexiconHit[]): number | null {
  const unitHits = hits.filter((h) => h.catId === CAT_UNIT_TIME);
  const expiryHits = hits.filter((h) => h.catId === CAT_EXPIRY);
  if (unitHits.length === 0) return null;

  for (const uh of unitHits) {
    const unitStr = sliceCanonStr(doc, uh.startCp, uh.endCp);
    const mult = UNIT_SECONDS[unitStr];
    if (mult === undefined) continue;
    let nearExpiry = unitStr === "分内" || unitStr === "分內";
    if (!nearExpiry) {
      for (const eh of expiryHits) {
        if (Math.abs(eh.startCp - uh.startCp) <= 36) { nearExpiry = true; break; }
      }
    }
    if (!nearExpiry) continue;

    let p = uh.startCp;
    while (p > 0 && doc.classes[p - 1] === CC_SPACE) p--;
    if (p <= 0) continue;
    if (mult === 3600 && doc.cps[p - 1] === 0x534a) return 1800; // 半

    if (doc.classes[p - 1] === CC_DIGIT) {
      const dEnd = p;
      let dStart = dEnd;
      while (dStart > 0 && doc.classes[dStart - 1] === CC_DIGIT) dStart--;
      if (dEnd - dStart >= 1 && dEnd - dStart <= 4) {
        const val = parseInt(sliceCanonStr(doc, dStart, dEnd), 10);
        const secs = val * mult;
        if (secs >= 10 && secs <= 86400) return secs;
      }
    }
    for (const wlen of [7, 6, 5, 4, 3, 2, 1]) {
      const ws = p - wlen;
      if (ws >= 0) {
        const word = sliceCanonStr(doc, ws, p);
        if (Object.prototype.hasOwnProperty.call(WRITTEN_NUMBERS, word)) {
          const secs = WRITTEN_NUMBERS[word] * mult;
          if (secs >= 10 && secs <= 86400) return secs;
        }
      }
    }
  }
  return null;
}

export function extractIntent(doc: CanonDoc, hits: LexiconHit[]): string | null {
  const text = sliceCanonStr(doc, 0, doc.cps.length);
  if (hits.some((h) => h.catId === CAT_CHANGE_CONTACT)) return "bind";
  for (const kw of ["reset password", "reset your password", "重置密码", "修改密码", "找回密码", "找回账号", "密码重置", "account recovery", "账户恢复", "アカウント復旧"]) {
    if (text.includes(kw)) return "reset_password";
  }
  for (const kw of ["payment", "transfer", "purchase", "debit", "支付", "转账", "付款", "消费", "还款", "扣款", "交易"]) {
    if (text.includes(kw)) return "payment";
  }
  for (const kw of ["register", "sign up", "sign-up", "signup", "activate", "activation", "注册", "開戶", "开户", "激活"]) {
    if (text.includes(kw)) return "register";
  }
  for (const kw of ["绑定", "改绑", "新号码", "bind", "link phone", "link email"]) {
    if (text.includes(kw)) return "bind";
  }
  for (const kw of ["sign in", "sign-in", "log in", "log-in", "login", "signin", "登录", "登入", "로그인", "ログイン", "connexion", "anmeldung", "inicio de sesion", "вход", "giris", "เข้าสู่ระบบ", "تسجيل الدخول"]) {
    if (text.includes(kw)) return "login";
  }
  if (hits.some((h) => h.catId === CAT_STRONG_LABEL)) return "verify";
  return null;
}
