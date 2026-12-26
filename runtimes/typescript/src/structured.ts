// Zero-regex structured extractors: provider, domain, expiresIn (seconds), intent.

import { CanonDoc, utf16End } from "./canon.js";
import {
  CAT_CHANGE_CONTACT,
  CAT_EXPIRY,
  CAT_SHORT_LABEL,
  CAT_STRONG_LABEL,
  CAT_UNIT_TIME,
  CC_CLAUSE_HARD,
  CC_DIGIT,
  CC_NEWLINE,
  CC_SPACE,
} from "./model.js";
import { Candidate, LexiconHit, WebOtpMatch } from "./scanner.js";

const BRACKET_PAIRS: ReadonlyArray<[string, string]> = [
  ["【", "】"], ["〖", "〗"], ["[", "]"], ["『", "』"],
  ["「", "」"], ["〈", "〉"], ["《", "》"], ["［", "］"],
];

const CARRIER_NOISE = new Set(
  "web발신|국외발신|국제발신|광고|성인|sms|notice|alert|info|notification|reminder|warning|通知|提醒|系统通知|系統通知|短信|簡訊|公告|安全提醒|温馨提示|溫馨提示|安全验证|安全驗證|登录保护|登入保護|个人信息保护|身份验证|身份驗證|身份认证|身份認證|境外短信|国际短信|國際簡訊|海外短信|广告|廣告|sms alert|security alert|otp|code|verification|verification code|验证码|驗證碼|认证码|認證碼|校验码|校驗碼".split("|"),
);

const PROVIDER_STOP_WORDS = new Set(
  "your the this that a an my our new one account login log-in sign-in signin verification verify security confirmation confirm authentication auth access one-time onetime temporary temp single-use 2fa mfa sms text message email phone mobile device app service code passcode password otp pin token id api use enter type input is are was for from with to in on at of est votre le la un une pour de ist ihr dein der die das fur von lautet es tu su el para del e seu do da o il tuo suo di per ваш твои твой код для от twoj twój uw je anda kode please here never not share valid expires sent requested following don't dont vas váš din ditt dit jouw ihre sizin vérification verificacion 请勿向任何人透露 请勿向任何人透露您 向任何人透露 透露您 透露 pickup delivery reservation collection postal discount promo zip coupon order ref reference transaction warning alert note notice reminder dear card bank payment request recovery reset activation two-factor pass 口令 通行证 通行證 手机号码 信息 短信通知 提示 一次性密码 用户 用戶 支付 交易 本次登录 新的 业务 業務 访客 訪客 会员 會員 为您 為您 是您 您在 您本次 登录时 登入時 登录验证 登入驗證 激活 啟用 另一个 另一個 이메일 수신된 您的 你的 本次 当前 當前 本机 本機 短信 簡訊 手机 手機 位数 6位数 账号 帐号 账户 帳戶 登录 登入 登錄 注册 註冊 安全 动态 動態 绑定 綁定 一次性 验证码 驗證碼 校验码 校驗碼 动态码 動態碼 确认码 確認碼 请勿 請勿 认证码 認證碼 动态口令 動態口令 绑定手机 アカウント あなた ログイン 認証 確認 セキュリティ ワンタイム 본인 인증 로그인 보안 확인 일회용 الخاص بك שלך आपका คุณ ของ".split(" "),
);

const TRAILING_FILLERS = " account| id| api| app| service| online| banking| security|账号|帐号|账户|帐户|帳戶|帳號|アカウント|계정".split("|");

const TWO_PART_TLDS = new Set(
  "co.jp ne.jp or.jp co.uk org.uk com.cn net.cn org.cn com.hk com.tw com.au com.br com.sg com.my co.kr co.in com.mx com.tr co.nz co.id com.ar com.sa co.za com.vn".split(" "),
);

const KNOWN_LOWER_CASING: Record<string, string> = {};
for (const v of "GitHub GitLab Google Apple OpenAI ChatGPT PayPal eBay YouTube LinkedIn WhatsApp TikTok WeChat AWS QQ X".split(" ")) {
  KNOWN_LOWER_CASING[v.toLowerCase()] = v;
}

const UNIT_SECONDS: Record<string, number> = {};
for (const w of "second seconds sec secs s 秒 秒钟 秒鐘 秒間 초 saniye sekunden segundos secondi секунд detik giay วินาที ثانية".split(" ")) UNIT_SECONDS[w] = 1;
for (const w of "minute minutes min mins 分 分钟 分鐘 分内 分內 分間 분 분간 dakika minuten minutos minuti минут минуты минуту menit phut นาที دقائق دقيقة دقیقه דקות".split(" ")) UNIT_SECONDS[w] = 60;
for (const w of "hour hours hr hrs 小时 小時 時間 시간 stunde stunden heures horas ore часа часов".split(" ")) UNIT_SECONDS[w] = 3600;

const WRITTEN_NUMBERS: Record<string, number> = {
  "一": 1, "两": 2, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5,
  "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "十五": 15, "二十": 20, "三十": 30,
  one: 1, two: 2, three: 3, five: 5, ten: 10, fifteen: 15, thirty: 30,
};

const PREP_WORDS = [
  "for logging in to ", "for signing in to ", "for login to ", "for sign in to ",
  "to log in to ", "to sign in to ", "to log into ", "to verify your ",
  "for your ", "for ", "from ", "of ", "pour ", "para ", "per ", "fur ", "für ",
  "do ", "da ", "di ", "de ", "dla ", "для ", "от ", "cua ", "của ", "untuk ",
  "الخاص بك من ", "الخاصة بك من ", "من ",
];
const END_BRACKET_PAIRS: ReadonlyArray<[string, string]> = [
  ["【", "】"], ["［", "］"], ["〖", "〗"], ["[", "]"], ["『", "』"], ["「", "」"],
];
const END_BRACKET_TRIM = " \t\r\n\u00a0\u3000。.!！?？";
const COOLDOWN_CUES = "重复获取|重新获取|再次获取|重新发送|再次发送|重发|请勿重复|勿重复|重複獲取|重新獲取|再次獲取|重新發送|再次發送|重發|請勿重複|勿重複|稍后再试|后再试|重试|频繁|稍後再試|後再試|重試|頻繁|resend|retry|try again|request another|request a new|send again|再送信|再取得|재전송|재발송|다시 요청".split("|");
const COPULA_STOP = new Set("is was are est ist es e è é to la là adalah هو है".split(" "));
const FRAG_SEPS = ["\n", "。", "，", ",", ";", "；", "!", "！", "?", "？", ":"];
const LEFT_SEPS = ["\n", "。", "，", ",", "、", ":", "：", ";", "；", "（", "(", "【", "[", "】", "]", "）", ")"];
const LEFT_PREFS = "为您的|為您的|是您的|您的|你的|为|為|是|正在登录|正在登入|欢迎登录|はあなたの|あなたの".split("|");
const LEFT_SUFS = "'s|’s|的|の|의|登录|登入|登錄|短信|簡訊|支付|注册|註冊|账号|帳號|动态|動態|安全|身份|一次性|验证|驗證|认证|認證|校验|校驗".split("|");
const ACT_EN = ["to sign in to ", "to log in to ", "to log into ", "for logging in to ", "for signing in to "];
const ACT_EN_SEPS = ["\n", ".", ",", ";", "!", "?", ":"];
const ACT_ZH = ["正在登录", "正在登入", "正在登錄", "欢迎登录", "欢迎使用"];
const ACT_ZH_SEPS = ["\n", "，", ",", "、", "。", "：", ":", " "];
const INTENT_RESET = "reset password|reset your password|重置密码|修改密码|找回密码|找回账号|密码重置|account recovery|账户恢复|アカウント復旧".split("|");
const INTENT_PAY = "payment|transfer|purchase|debit|支付|转账|付款|消费|还款|扣款|交易".split("|");
const INTENT_REG = "register|sign up|sign-up|signup|activate|activation|注册|開戶|开户|激活".split("|");
const INTENT_BIND = "绑定|改绑|新号码|bind|link phone|link email".split("|");
const INTENT_LOGIN = "sign in|sign-in|log in|log-in|login|signin|登录|登入|로그인|ログイン|connexion|anmeldung|inicio de sesion|вход|giris|เข้าสู่ระบบ|تسجيل الدخول".split("|");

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

function splitWords(text: string): string[] {
  const words: string[] = [];
  let start = 0;
  for (let i = 0; i <= text.length; i++) {
    if (i !== text.length && text[i].trim()) continue;
    if (i > start) words.push(text.slice(start, i));
    start = i + 1;
  }
  return words;
}

function isBareLatinBrandToken(tok: string, tl: string): boolean {
  if (!tok) return false;
  for (let i = 0; i < tok.length; i++) if (tok.charCodeAt(i) >= 0x0250) return false;
  const c0 = tok.charCodeAt(0);
  if ((c0 >= 65 && c0 <= 90) || (c0 >= 0x00c0 && c0 <= 0x00de && c0 !== 0x00d7)) return true;
  return Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, tl);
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
  let low = simpleLower(s);
  if (s.includes("@") || s.includes("://") || low.includes("www.")) return null;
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

  const words = splitWords(low);
  if (words.length > 0 && words.every((w) => PROVIDER_STOP_WORDS.has(w))) return null;

  if (Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, low) && s === low) {
    return KNOWN_LOWER_CASING[low];
  }
  return s;
}

function domainToProvider(host: string): string | null {
  const parts = host.split(".");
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
  let sTrim = section;
  while (sTrim.length > 0 && END_BRACKET_TRIM.includes(sTrim[sTrim.length - 1])) sTrim = sTrim.slice(0, -1);
  for (const [op, cl] of END_BRACKET_PAIRS) {
    if (sTrim.endsWith(cl)) {
      const st = sTrim.lastIndexOf(op);
      if (st >= 0 && sTrim.length - st <= 32) {
        const cleaned = cleanProviderCandidate(sTrim.slice(st + op.length, sTrim.length - cl.length), winningCode);
        if (cleaned !== null) return cleaned;
      }
    }
  }
  return null;
}

function selectSection(doc: CanonDoc, candidates: Candidate[], winnerIdx: number, vetoes?: Int32Array): [number, number] {
  const n = doc.cps.length;
  if (candidates.length <= 1) return [0, n];
  const wCand = candidates[winnerIdx];
  const hasNl = doc.classes.includes(CC_NEWLINE);
  let start = 0, end = n;
  if (winnerIdx > 0) {
    const prevEnd = candidates[winnerIdx - 1].endCp;
    const prevVetoed = vetoes !== undefined && vetoes[winnerIdx - 1] !== 0;
    for (let k = prevEnd; k < wCand.startCp; k++) {
      const c = doc.cps[k];
      if (doc.classes[k] === CC_NEWLINE || (!hasNl && !prevVetoed && (c === 0x3002 || c === 33 || c === 63 || c === 59 || c === 46))) {
        start = k + 1; break;
      }
    }
  }
  if (winnerIdx + 1 < candidates.length) {
    const nextStart = candidates[winnerIdx + 1].startCp;
    const nextVetoed = vetoes !== undefined && vetoes[winnerIdx + 1] !== 0;
    for (let k = nextStart - 1; k >= wCand.endCp; k--) {
      const c = doc.cps[k];
      if (doc.classes[k] === CC_NEWLINE || (!hasNl && !nextVetoed && (c === 0x3002 || c === 33 || c === 63 || c === 59 || c === 46))) {
        end = k; break;
      }
    }
  }
  return [start, end];
}

export function extractDomain(webMatches: WebOtpMatch[], winningCode: string): string | null {
  let domain: string | null = null;
  for (const match of webMatches) {
    if (match.code !== winningCode) continue;
    if (domain !== null && domain !== match.domain) return null;
    domain = match.domain;
  }
  return domain;
}

export function extractProvider(
  doc: CanonDoc,
  candidates: Candidate[],
  winnerIdx: number,
  hits: LexiconHit[],
  webMatches: WebOtpMatch[],
  vetoes?: Int32Array,
): string | null {
  if (doc.cps.length === 0) return null;
  const winner = candidates[winnerIdx];
  let [secS, secE] = selectSection(doc, candidates, winnerIdx, vetoes);
  if (secS >= secE) { secS = 0; secE = doc.cps.length; }

  const srcU16S = doc.u16Start[secS];
  const srcU16E = utf16End(doc, secE);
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
  // Traverse by decreasing end offset. A short label is covered exactly
  // when a strong label ending at or after it starts no later.
  const labelHits = hits.filter(h => h.catId === CAT_STRONG_LABEL && h.startCp >= secS && h.endCp <= secE);
  const short: LexiconHit[] = [];
  let remaining = labelHits.length, earliest = secE;
  for (let i = hits.length - 1; i >= 0; i--) {
    const h = hits[i];
    if (h.catId !== CAT_SHORT_LABEL || h.startCp < secS || h.endCp > secE) continue;
    while (remaining && labelHits[remaining - 1].endCp >= h.endCp) {
      earliest = Math.min(earliest, labelHits[--remaining].startCp);
    }
    if (h.startCp < earliest) short.push(h);
  }
  labelHits.sort((a, b) => (b.endCp - b.startCp) - (a.endCp - a.startCp));
  for (let i = short.length - 1; i >= 0; i--) labelHits.push(short[i]);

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

  // 4. Preposition phrase (or capitalized bare brand) right after winning label or code
  const brandAfter = (u16Offset: number, allowBare: boolean): string | null => {
    let frag = doc.sourceText.slice(u16Offset, Math.min(srcU16E, u16Offset + 48));
    for (const sc of FRAG_SEPS) {
      const idxS = frag.indexOf(sc);
      if (idxS >= 0) frag = frag.slice(0, idxS);
    }
    const hasLeadingWs = frag.length > 0 && (frag[0] === " " || frag[0] === "\t" || frag[0] === "\u00a0");
    const fragTrim = frag.trimStart();
    const fragL = simpleLower(fragTrim);
    let matchedPrep: string | null = null;
    for (const pw of PREP_WORDS) {
      if (fragL.startsWith(pw)) { matchedPrep = pw; break; }
    }
    let rest: string;
    let isBare = false;
    if (matchedPrep !== null) {
      rest = fragTrim.slice(matchedPrep.length).trim();
    } else if (allowBare && hasLeadingWs) {
      rest = fragTrim.trim();
      isBare = true;
    } else {
      return null;
    }
    const tokens = splitWords(rest);
    const picked: string[] = [];
    for (let ti = 0; ti < Math.min(4, tokens.length); ti++) {
      const tok = tokens[ti];
      let end = tok.length;
      while (end && (tok[end - 1] === "." || tok[end - 1] === ",")) end--;
      const tokTrim = tok.slice(0, end);
      if (!tokTrim) break;
      const tl = simpleLower(tokTrim);
      if (COPULA_STOP.has(tl)) break;
      let hasD = false, hasL = false;
      for (let k = 0; k < tok.length; k++) {
        const c = tok.charCodeAt(k);
        if (c >= 48 && c <= 57) hasD = true;
        else if ((c >= 65 && c <= 90) || (c >= 97 && c <= 122)) hasL = true;
      }
      if (hasD && !hasL) break;
      if (PROVIDER_STOP_WORDS.has(tl)) break;
      if ((tl === "of" || tl === "and" || tl === "&" || tl === "de" || tl === "du") && picked.length > 0) {
        picked.push(tok); continue;
      }
      if (isBare && !isBareLatinBrandToken(tokTrim, tl)) break;
      picked.push(tokTrim);
    }
    if (picked.length > 0) return cleanProviderCandidate(picked.join(" "), winner.code);
    return null;
  };

  for (const lh of labelHits) {
    const b = brandAfter(utf16End(doc, lh.endCp), true);
    if (b !== null) return b;
  }
  const bAfterCode = brandAfter(winner.u16End, false);
  if (bAfterCode !== null) return bAfterCode;

  // 5. Phrase immediately BEFORE a strong/short label
  for (const lh of labelHits) {
    const lsU16 = doc.u16Start[lh.startCp];
    let leftFrag = doc.sourceText.slice(Math.max(srcU16S, lsU16 - 40), lsU16);
    for (const sepC of LEFT_SEPS) {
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
      for (const pref of LEFT_PREFS) {
        if (leftFrag.startsWith(pref)) { leftFrag = leftFrag.slice(pref.length).trim(); changed = true; }
      }
    }
    changed = true;
    while (changed) {
      changed = false;
      for (const suf of LEFT_SUFS) {
        if (leftFrag.endsWith(suf) && leftFrag.length > suf.length) {
          leftFrag = leftFrag.slice(0, leftFrag.length - suf.length).trim();
          changed = true;
        }
      }
    }
    changed = true;
    while (changed) {
      changed = false;
      const lfLow = simpleLower(leftFrag);
      for (const f of TRAILING_FILLERS) {
        if (lfLow.endsWith(f) && leftFrag.length > f.length + 1) {
          leftFrag = leftFrag.slice(0, leftFrag.length - f.length).trim();
          changed = true;
          break;
        }
      }
    }
    if (!leftFrag) continue;

    if (leftFrag.includes(" ")) {
      const toks = splitWords(leftFrag);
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
  for (const act of ACT_EN) {
    const idxA = secL.indexOf(act);
    if (idxA >= 0) {
      let rest = section.slice(idxA + act.length);
      for (const sc of ACT_EN_SEPS) {
        const ps = rest.indexOf(sc);
        if (ps >= 0) rest = rest.slice(0, ps);
      }
      const cleaned = cleanProviderCandidate(rest.trim(), winner.code);
      if (cleaned !== null) return cleaned;
    }
  }
  for (const actZh of ACT_ZH) {
    const idxZ = section.indexOf(actZh);
    if (idxZ >= 0) {
      let rest = section.slice(idxZ + actZh.length);
      for (const sc of ACT_ZH_SEPS) {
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

function sliceCanonStr(doc: CanonDoc, start: number, end: number): string {
  let text = "";
  for (let i = start; i < end; i += 256) {
    text += String.fromCodePoint(...doc.cps.subarray(i, Math.min(i + 256, end)));
  }
  return text;
}

function isExpiryClauseBreak(doc: CanonDoc, pos: number): boolean {
  const cc = doc.classes[pos];
  if (cc === CC_NEWLINE || cc === CC_CLAUSE_HARD) return true;
  if (doc.cps[pos] === 46) {
    if (pos + 1 >= doc.cps.length) return true;
    const nxt = doc.cps[pos + 1];
    if (nxt === 32 || nxt === 0x0a || nxt === 41 || nxt === 93 || nxt === 34 || nxt === 39 || nxt === 0x3011 || nxt === 0x300d || nxt === 0x300f) return true;
  }
  return false;
}

function durationSeconds(doc: CanonDoc, start: number, multiplier: number): number | null {
  let end = start;
  while (end > 0 && doc.classes[end - 1] === CC_SPACE) end--;
  if (multiplier === 3600 && doc.cps[end - 1] === 0x534a) return 1800;
  if (doc.classes[end - 1] === CC_DIGIT) {
    let pos = end;
    while (pos > 0 && doc.classes[pos - 1] === CC_DIGIT) {
      pos--;
      if (end - pos > 4) return null;
    }
    const seconds = Number(sliceCanonStr(doc, pos, end)) * multiplier;
    return seconds >= 10 && seconds <= 86400 ? seconds : null;
  }
  for (let pos = Math.max(0, end - 7); pos < end; pos++) {
    const seconds = WRITTEN_NUMBERS[sliceCanonStr(doc, pos, end)] * multiplier;
    if (seconds >= 10 && seconds <= 86400) return seconds;
  }
  return null;
}

export function extractExpiresIn(doc: CanonDoc, hits: LexiconHit[]): number | null {
  if (!hits.some(h => h.catId === CAT_UNIT_TIME)) return null;
  const cues = hits.filter(h => h.catId === CAT_EXPIRY);
  const span = hits.reduce((size, hit) => Math.max(size, hit.endCp - hit.startCp), 0);
  let clauseStart = 0, clauseEnd = 0, first = 0, previous = 0;
  let cooldown = false;
  let bestTier = 99, bestDist = 0, bestPos = 0;
  let result: number | null = null;

  for (const unit of hits) {
    if (unit.catId !== CAT_UNIT_TIME) continue;
    const { startCp: start, endCp: end } = unit;
    const name = sliceCanonStr(doc, start, end);
    const implicit = name === "分内" || name === "分內";
    if (!implicit && !cues.length) continue;
    const mult = UNIT_SECONDS[name];
    if (typeof mult !== "number") continue;
    const seconds = durationSeconds(doc, start, mult);
    if (seconds === null) continue;

    if (start < clauseStart || end > clauseEnd) {
      clauseStart = start;
      clauseEnd = end;
      while (clauseStart > 0 && !isExpiryClauseBreak(doc, clauseStart - 1)) clauseStart--;
      while (clauseEnd < doc.cps.length && !isExpiryClauseBreak(doc, clauseEnd)) clauseEnd++;
      const clause = sliceCanonStr(doc, clauseStart, clauseEnd);
      cooldown = COOLDOWN_CUES.some(word => clause.includes(word));
    }
    if (cooldown) continue;

    // Hits are ordered by end. Keep the nearest older same-clause cue
    // outside the 36-scalar window and allow for overlapping terms.
    while (first < cues.length && cues[first].endCp < end - span - 36) {
      if (cues[first].startCp >= clauseStart) previous = cues[first].endCp;
      first++;
    }
    let tier = implicit ? 1 : 99, dist = 0;
    if (previous > clauseStart) {
      tier = 0;
      dist = start - previous;
    }
    let limit = Math.max(clauseEnd, start + 36 + span);
    for (let j = first; j < cues.length && cues[j].endCp <= limit; j++) {
      const cue = cues[j];
      if (cue.startCp >= clauseStart && cue.endCp <= clauseEnd) {
        const gap = Math.max(start - cue.endCp, cue.startCp - end);
        if (gap >= 0) {
          dist = tier === 0 ? Math.min(dist, gap) : gap;
          tier = 0;
          limit = Math.min(clauseEnd, end + dist + span);
        } else if (tier > 2) {
          tier = 2;
          dist = 0;
        }
      } else {
        const gap = Math.abs(cue.startCp - start);
        if (gap <= 36 && (tier > 3 || (tier === 3 && gap < dist))) {
          tier = 3;
          dist = gap;
        }
      }
    }
    if (tier < bestTier || (tier === bestTier && (dist < bestDist || (dist === bestDist && start < bestPos)))) {
      bestTier = tier;
      bestDist = dist;
      bestPos = start;
      result = seconds;
    }
  }
  return result;
}

export function extractIntent(doc: CanonDoc, hits: LexiconHit[]): string | null {
  for (let i = 0; i < hits.length; i++) if (hits[i].catId === CAT_CHANGE_CONTACT) return "bind";
  const text = sliceCanonStr(doc, 0, doc.cps.length);
  for (let i = 0; i < INTENT_RESET.length; i++) if (text.includes(INTENT_RESET[i])) return "reset_password";
  for (let i = 0; i < INTENT_PAY.length; i++) if (text.includes(INTENT_PAY[i])) return "payment";
  for (let i = 0; i < INTENT_REG.length; i++) if (text.includes(INTENT_REG[i])) return "register";
  for (let i = 0; i < INTENT_BIND.length; i++) if (text.includes(INTENT_BIND[i])) return "bind";
  for (let i = 0; i < INTENT_LOGIN.length; i++) if (text.includes(INTENT_LOGIN[i])) return "login";
  for (let i = 0; i < hits.length; i++) if (hits[i].catId === CAT_STRONG_LABEL) return "verify";
  return null;
}
