// Zero-regex structured extractors: provider, domain, expiresIn (seconds), intent.

import { CanonDoc, utf16End } from "./canon.js";
import { CAT_CHANGE_CONTACT, CAT_EXPIRY, CAT_SHORT_LABEL, CAT_STRONG_LABEL, CAT_UNIT_TIME, CC_CLAUSE_HARD, CC_DIGIT, CC_NEWLINE, CC_SPACE } from "./model.js";
import { Candidate, HitBuffer, WebOtpMatch } from "./scanner.js";

const BRACKET_PAIRS: ReadonlyArray<[string, string]> = [["【", "】"], ["〖", "〗"], ["[", "]"], ["『", "』"], ["「", "」"], ["〈", "〉"], ["《", "》"], ["［", "］"]];
const END_BRACKET_PAIRS: ReadonlyArray<[string, string]> = [["【", "】"], ["［", "］"], ["〖", "〗"], ["[", "]"], ["『", "』"], ["「", "」"]];
const END_BRACKET_TRIM = " \t\r\n\u00a0\u3000。.!！?？";
const TRIM_L = " \t:：-—·•.,;\"'()[]【】「」『』<>";
const TRIM_R = TRIM_L + "的の의";

const CARRIER_NOISE = new Set("web발신|국외발신|국제발신|광고|성인|sms|notice|alert|info|notification|reminder|warning|通知|提醒|系统通知|系統通知|短信|簡訊|公告|安全提醒|温馨提示|溫馨提示|安全验证|安全驗證|登录保护|登入保護|个人信息保护|身份验证|身份驗證|身份认证|身份認證|境外短信|国际短信|國際簡訊|海外短信|广告|廣告|sms alert|security alert|otp|code|verification|verification code|验证码|驗證碼|认证码|認證碼|校验码|校驗碼".split("|"));
const PROVIDER_STOP_WORDS = new Set("your the this that a an my our new one account login log-in sign-in signin verification verify security confirmation confirm authentication auth access one-time onetime temporary temp single-use 2fa mfa sms text message email phone mobile device app service code passcode password otp pin token id api use enter type input is are was for from with to in on at of est votre le la un une pour de ist ihr dein der die das fur von lautet es tu su el para del e seu do da o il tuo suo di per ваш твои твой код для от twoj twój uw je anda kode please here never not share valid expires sent requested following don't dont vas váš din ditt dit jouw ihre sizin vérification verificacion 请勿向任何人透露 请勿向任何人透露您 向任何人透露 透露您 透露 pickup delivery reservation collection postal discount promo zip coupon order ref reference transaction warning alert note notice reminder dear card bank payment request recovery reset activation two-factor pass 口令 通行证 通行證 手机号码 信息 短信通知 提示 一次性密码 用户 用戶 支付 交易 本次登录 新的 业务 業務 访客 訪客 会员 會員 为您 為您 是您 您在 您本次 登录时 登入時 登录验证 登入驗證 激活 啟用 另一个 另一個 이메일 수신된 您的 你的 本次 当前 當前 本机 本機 短信 簡訊 手机 手機 位数 6位数 账号 帐号 账户 帳戶 登录 登入 登錄 注册 註冊 安全 动态 動態 绑定 綁定 一次性 验证码 驗證碼 校验码 校驗碼 动态码 動態碼 确认码 確認碼 请勿 請勿 认证码 認證碼 动态口令 動態口令 绑定手机 アカウント あなた ログイン 認証 確認 セキュリティ ワンタイム 본인 인증 로그인 보안 확인 일회용 الخاص بك שלך आपका คุณ ของ".split(" "));
const TRAILING_FILLERS = " account| id| api| app| service| online| banking| security|账号|帐号|账户|帐户|帳戶|帳號|アカウント|계정".split("|");
const TWO_PART_TLDS = new Set("co.jp ne.jp or.jp co.uk org.uk com.cn net.cn org.cn com.hk com.tw com.au com.br com.sg com.my co.kr co.in com.mx com.tr co.nz co.id com.ar com.sa co.za com.vn".split(" "));
const KNOWN_LOWER_CASING: Record<string, string> = {};
for (const v of "GitHub GitLab Google Apple OpenAI ChatGPT PayPal eBay YouTube LinkedIn WhatsApp TikTok WeChat AWS QQ X".split(" ")) KNOWN_LOWER_CASING[v.toLowerCase()] = v;

const UNIT_SECONDS: Record<string, number> = {};
for (const [m, s] of [
  [1, "second seconds sec secs s 秒 秒钟 秒鐘 秒間 초 saniye sekunden segundos secondi секунд detik giay วินาที ثانية"],
  [60, "minute minutes min mins 分 分钟 分鐘 分内 分內 分間 분 분간 dakika minuten minutos minuti минут минуты минуту menit phut นาที دقائق دقيقة دقیقه דקות"],
  [3600, "hour hours hr hrs 小时 小時 時間 시간 stunde stunden heures horas ore часа часов"],
] as const) for (const w of s.split(" ")) UNIT_SECONDS[w] = m;

const WRITTEN_NUMBERS: Record<string, number> = {
  "一": 1, "两": 2, "兩": 2, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
  "十五": 15, "二十": 20, "三十": 30, one: 1, two: 2, three: 3, five: 5, ten: 10, fifteen: 15, thirty: 30,
};
const PREP_WORDS = "for logging in to |for signing in to |for login to |for sign in to |to log in to |to sign in to |to log into |to verify your |for your |for |from |of |pour |para |per |fur |für |do |da |di |de |dla |для |от |cua |của |untuk |الخاص بك من |الخاصة بك من |من ".split("|");
const COOLDOWN_CUES = "重复获取|重新获取|再次获取|重新发送|再次发送|重发|请勿重复|勿重复|重複獲取|重新獲取|再次獲取|重新發送|再次發送|重發|請勿重複|勿重複|稍后再试|后再试|重试|频繁|稍後再試|後再試|重試|頻繁|resend|retry|try again|request another|request a new|send again|再送信|再取得|재전송|재발송|다시 요청".split("|");
const COPULA_STOP = new Set("is was are est ist es e è é to la là adalah هو है".split(" "));
const LEFT_PREFS = "为您的|為您的|是您的|您的|你的|为|為|是|正在登录|正在登入|欢迎登录|はあなたの|あなたの".split("|");
const LEFT_SUFS = "'s|’s|的|の|의|登录|登入|登錄|短信|簡訊|支付|注册|註冊|账号|帳號|动态|動態|安全|身份|一次性|验证|驗證|认证|認證|校验|校驗".split("|");
const INTENT_RULES: ReadonlyArray<[string, string[]]> = [
  ["reset_password", "reset password|reset your password|重置密码|修改密码|找回密码|找回账号|密码重置|account recovery|账户恢复|アカウント復旧".split("|")],
  ["payment", "payment|transfer|purchase|debit|支付|转账|付款|消费|还款|扣款|交易".split("|")],
  ["register", "register|sign up|sign-up|signup|activate|activation|注册|開戶|开户|激活".split("|")],
  ["bind", "绑定|改绑|新号码|bind|link phone|link email".split("|")],
  ["login", "sign in|sign-in|log in|log-in|login|signin|登录|登入|로그인|ログイン|connexion|anmeldung|inicio de sesion|вход|giris|เข้าสู่ระบบ|تسجيل الدخول".split("|")],
];

function foldFullwidthStr(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; i++) { const o = s.charCodeAt(i); out += o >= 0xff01 && o <= 0xff5e ? String.fromCharCode(o - 0xfee0) : s[i]; }
  return out;
}

function simpleLower(s: string): string {
  let out = "";
  for (let i = 0; i < s.length; i++) {
    const o = s.charCodeAt(i);
    if (o >= 0x0300 && o <= 0x036f) continue;
    out += (o >= 65 && o <= 90) || (o >= 0x00c0 && o <= 0x00de && o !== 0x00d7) || (o >= 0x0410 && o <= 0x042f) ? String.fromCharCode(o + 32) : s[i];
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
  return (c0 >= 65 && c0 <= 90) || (c0 >= 0x00c0 && c0 <= 0x00de && c0 !== 0x00d7) || Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, tl);
}

function cleanProviderCandidate(raw: string, winningCode: string | null): string | null {
  let s = foldFullwidthStr(raw).trim();
  while (s.length && TRIM_L.includes(s[0])) s = s.slice(1);
  while (s.length && TRIM_R.includes(s[s.length - 1])) s = s.slice(0, -1);
  s = s.trim();
  if (!s || s.length > 36) return null;
  let low = simpleLower(s);
  if (s.includes("@") || s.includes("://") || low.includes("www.")) return null;
  for (const f of TRAILING_FILLERS) {
    if (low.endsWith(f) && s.length > f.length + 1) { s = s.slice(0, -f.length).trim(); low = simpleLower(s); }
  }
  if (!s || s.length > 32 || (winningCode && s.includes(winningCode))) return null;
  let dRun = 0, hasNonDigit = false;
  for (let i = 0; i < s.length; i++) {
    const c = s.charCodeAt(i);
    if (c >= 48 && c <= 57) { if (++dRun >= 4) return null; }
    else { dRun = 0; if (!" \t-_.".includes(s[i])) hasNonDigit = true; }
  }
  if (!hasNonDigit || CARRIER_NOISE.has(low) || PROVIDER_STOP_WORDS.has(low)) return null;
  const words = splitWords(low);
  if (words.length && words.every(w => PROVIDER_STOP_WORDS.has(w))) return null;
  return Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, low) && s === low ? KNOWN_LOWER_CASING[low] : s;
}

function domainToProvider(host: string): string | null {
  const parts = host.split(".");
  if (parts.length < 2) return null;
  const offset = TWO_PART_TLDS.has(parts[parts.length - 2] + "." + parts[parts.length - 1]) ? 3 : 2;
  if (parts.length < offset) return null;
  const label = parts[parts.length - offset];
  if (!label || label === "example" || label === "test" || label === "invalid" || label === "localhost") return null;
  return Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, label) ? KNOWN_LOWER_CASING[label] : label[0].toUpperCase() + label.slice(1);
}

function extractFromBrackets(section: string, winningCode: string | null): string | null {
  let pos = 0, n = section.length;
  while (pos < n && " \t\r\n".includes(section[pos])) pos++;
  while (pos < n) {
    let matched = false;
    for (const [op, cl] of BRACKET_PAIRS) {
      if (section.startsWith(op, pos)) {
        const end = section.indexOf(cl, pos + op.length);
        if (end > pos + op.length && end - pos <= 40) {
          const cleaned = cleanProviderCandidate(section.slice(pos + op.length, end), winningCode);
          if (cleaned !== null) return cleaned;
          pos = end + cl.length;
          while (pos < n && (section[pos] === " " || section[pos] === "\t")) pos++;
          matched = true;
          break;
        }
      }
    }
    if (!matched) break;
  }
  let sTrim = section;
  while (sTrim.length && END_BRACKET_TRIM.includes(sTrim[sTrim.length - 1])) sTrim = sTrim.slice(0, -1);
  for (const [op, cl] of END_BRACKET_PAIRS) {
    if (sTrim.endsWith(cl)) {
      const st = sTrim.lastIndexOf(op);
      if (st >= 0 && sTrim.length - st <= 32) {
        const cleaned = cleanProviderCandidate(sTrim.slice(st + op.length, -cl.length), winningCode);
        if (cleaned !== null) return cleaned;
      }
    }
  }
  return null;
}

function selectSection(doc: CanonDoc, candidates: Candidate[], winnerIdx: number, vetoes?: Int32Array): [number, number] {
  const n = doc.len;
  if (candidates.length <= 1) return [0, n];
  const wCand = candidates[winnerIdx];
  let hasNl = false;
  for (let k = 0; k < n; k++) if (doc.classes[k] === CC_NEWLINE) { hasNl = true; break; }
  let start = 0, end = n;
  if (winnerIdx > 0) {
    const prevVetoed = vetoes !== undefined && vetoes[winnerIdx - 1] !== 0;
    for (let k = candidates[winnerIdx - 1].endCp; k < wCand.startCp; k++) {
      const c = doc.cps[k];
      if (doc.classes[k] === CC_NEWLINE || (!hasNl && !prevVetoed && (c === 0x3002 || c === 33 || c === 63 || c === 59 || c === 46))) { start = k + 1; break; }
    }
  }
  if (winnerIdx + 1 < candidates.length) {
    const nextVetoed = vetoes !== undefined && vetoes[winnerIdx + 1] !== 0;
    for (let k = candidates[winnerIdx + 1].startCp - 1; k >= wCand.endCp; k--) {
      const c = doc.cps[k];
      if (doc.classes[k] === CC_NEWLINE || (!hasNl && !nextVetoed && (c === 0x3002 || c === 33 || c === 63 || c === 59 || c === 46))) { end = k; break; }
    }
  }
  return [start, end];
}

export function extractDomain(webMatches: WebOtpMatch[], winningCode: string): string | null {
  let domain: string | null = null;
  for (const m of webMatches) {
    if (m.code !== winningCode) continue;
    if (domain !== null && domain !== m.domain) return null;
    domain = m.domain;
  }
  return domain;
}

export function extractProvider(
  doc: CanonDoc, candidates: Candidate[], winnerIdx: number, hits: HitBuffer, webMatches: WebOtpMatch[], vetoes?: Int32Array,
): string | null {
  if (!doc.len) return null;
  const winner = candidates[winnerIdx];
  let [secS, secE] = selectSection(doc, candidates, winnerIdx, vetoes);
  if (secS >= secE) { secS = 0; secE = doc.len; }
  const srcU16S = doc.u16Start[secS], srcU16E = utf16End(doc, secE);
  let section = doc.sourceText.slice(srcU16S, srcU16E).trim();
  if (section.startsWith("<#>")) section = section.slice(3).trim();

  const br = extractFromBrackets(section, winner.code);
  if (br !== null) return br;
  const dom = extractDomain(webMatches, winner.code);
  if (dom !== null) { const db = domainToProvider(dom); if (db !== null) return db; }

  const hCat = hits.cat, hStart = hits.start, hEnd = hits.end;
  const labelHits: Array<[number, number]> = [];
  for (let i = 0; i < hits.len; i++) {
    if (hCat[i] === CAT_STRONG_LABEL && hStart[i] >= secS && hEnd[i] <= secE) labelHits.push([hStart[i], hEnd[i]]);
  }
  const short: Array<[number, number]> = [];
  let remaining = labelHits.length, earliest = secE;
  for (let i = hits.len - 1; i >= 0; i--) {
    if (hCat[i] !== CAT_SHORT_LABEL || hStart[i] < secS || hEnd[i] > secE) continue;
    while (remaining && labelHits[remaining - 1][1] >= hEnd[i]) earliest = Math.min(earliest, labelHits[--remaining][0]);
    if (hStart[i] < earliest) short.push([hStart[i], hEnd[i]]);
  }
  labelHits.sort((a, b) => (b[1] - b[0]) - (a[1] - a[0]));
  for (let i = short.length - 1; i >= 0; i--) labelHits.push(short[i]);

  for (const sepCh of [":", "："]) {
    const cIdx = section.indexOf(sepCh);
    if (cIdx >= 1 && cIdx <= 24) {
      const head = section.slice(0, cIdx);
      if (!head.includes("\n") && !head.includes("。") && !head.includes(",") && !head.includes("，") &&
          !labelHits.some(([s]) => doc.u16Start[s] < srcU16S + cIdx)) {
        const cleaned = cleanProviderCandidate(head, winner.code);
        if (cleaned !== null) return cleaned;
      }
    }
  }

  const brandAfter = (u16Offset: number, allowBare: boolean): string | null => {
    let frag = doc.sourceText.slice(u16Offset, Math.min(srcU16E, u16Offset + 48));
    for (const sc of "\n。，,;；!！?？:") { const p = frag.indexOf(sc); if (p >= 0) frag = frag.slice(0, p); }
    const hasWs = frag.length > 0 && " \t\u00a0".includes(frag[0]);
    const fragTrim = frag.trimStart(), fragL = simpleLower(fragTrim);
    const matchedPrep = PREP_WORDS.find(pw => fragL.startsWith(pw));
    let rest: string, isBare = false;
    if (matchedPrep !== undefined) rest = fragTrim.slice(matchedPrep.length).trim();
    else if (allowBare && hasWs) { rest = fragTrim.trim(); isBare = true; }
    else return null;
    const picked: string[] = [];
    for (const tok of splitWords(rest).slice(0, 4)) {
      let end = tok.length;
      while (end && (tok[end - 1] === "." || tok[end - 1] === ",")) end--;
      const tokTrim = tok.slice(0, end);
      if (!tokTrim) break;
      const tl = simpleLower(tokTrim);
      if (COPULA_STOP.has(tl) || PROVIDER_STOP_WORDS.has(tl)) break;
      let hasD = false, hasL = false;
      for (let k = 0; k < tok.length; k++) {
        const c = tok.charCodeAt(k);
        if (c >= 48 && c <= 57) hasD = true; else if ((c >= 65 && c <= 90) || (c >= 97 && c <= 122)) hasL = true;
      }
      if (hasD && !hasL) break;
      if ((tl === "of" || tl === "and" || tl === "&" || tl === "de" || tl === "du") && picked.length) { picked.push(tok); continue; }
      if (isBare && !isBareLatinBrandToken(tokTrim, tl)) break;
      picked.push(tokTrim);
    }
    return picked.length ? cleanProviderCandidate(picked.join(" "), winner.code) : null;
  };

  for (const [, lhEnd] of labelHits) { const b = brandAfter(utf16End(doc, lhEnd), true); if (b !== null) return b; }
  const bAfter = brandAfter(winner.u16End, false);
  if (bAfter !== null) return bAfter;

  for (const [lhStart] of labelHits) {
    const lsU16 = doc.u16Start[lhStart];
    let lf = doc.sourceText.slice(Math.max(srcU16S, lsU16 - 40), lsU16);
    for (const sepC of "\n。，,、:：;；（(【[】]）)") { const p = lf.lastIndexOf(sepC); if (p >= 0) lf = lf.slice(p + 1); }
    lf = lf.trim();
    let dP = 0;
    while (dP < lf.length && "0123456789 -".includes(lf[dP])) dP++;
    if (dP) lf = lf.slice(dP).trim();
    if (!lf) continue;
    for (let ch = true; ch; ) { ch = false; for (const pr of LEFT_PREFS) if (lf.startsWith(pr)) { lf = lf.slice(pr.length).trim(); ch = true; } }
    for (let ch = true; ch; ) { ch = false; for (const sf of LEFT_SUFS) if (lf.endsWith(sf) && lf.length > sf.length) { lf = lf.slice(0, -sf.length).trim(); ch = true; } }
    for (let ch = true; ch; ) {
      ch = false; const low = simpleLower(lf);
      for (const f of TRAILING_FILLERS) if (low.endsWith(f) && lf.length > f.length + 1) { lf = lf.slice(0, -f.length).trim(); ch = true; break; }
    }
    if (!lf) continue;
    if (lf.includes(" ")) {
      const toks = splitWords(lf), kept: string[] = [];
      for (let ti = toks.length - 1; ti >= 0; ti--) {
        const tok = toks[ti], tl = simpleLower(tok);
        if ((tl === "of" || tl === "and" || tl === "&") && kept.length) { kept.push(tok); continue; }
        if (tl === "bank" && kept.length && simpleLower(kept[kept.length - 1]) === "of") { kept.push(tok); continue; }
        if (PROVIDER_STOP_WORDS.has(tl)) break;
        let isAsc = true, hasDig = false;
        for (let k = 0; k < tok.length; k++) { const c = tok.charCodeAt(k); if (c >= 128) isAsc = false; if (c >= 48 && c <= 57) hasDig = true; }
        if (isAsc) {
          const c0 = tok.charCodeAt(0);
          if (!(c0 >= 65 && c0 <= 90) && !Object.prototype.hasOwnProperty.call(KNOWN_LOWER_CASING, tl) && !hasDig) {
            if (kept.length) break; else continue;
          }
        }
        kept.push(tok);
        if (kept.length >= 3) break;
      }
      if (kept.length) { const cleaned = cleanProviderCandidate(kept.reverse().join(" "), winner.code); if (cleaned !== null) return cleaned; }
    } else {
      const cleaned = cleanProviderCandidate(lf, winner.code);
      if (cleaned !== null) return cleaned;
    }
  }

  const secL = simpleLower(section);
  for (const [acts, seps, hay] of [
    [["to sign in to ", "to log in to ", "to log into ", "for logging in to ", "for signing in to "], "\n.,;!?:", secL],
    [["正在登录", "正在登入", "正在登錄", "欢迎登录", "欢迎使用"], "\n，,、。：: ", section],
  ] as const) {
    for (const act of acts) {
      const idx = hay.indexOf(act);
      if (idx >= 0) {
        let rest = section.slice(idx + act.length);
        for (const sc of seps) { const ps = rest.indexOf(sc); if (ps >= 0) rest = rest.slice(0, ps); }
        const cleaned = cleanProviderCandidate(rest.trim(), winner.code);
        if (cleaned !== null) return cleaned;
      }
    }
  }
  return winner.brandPrefix;
}

function sliceCanonStr(doc: CanonDoc, start: number, end: number): string {
  let text = "";
  for (let i = start; i < end; i += 256) text += String.fromCodePoint(...doc.cps.subarray(i, Math.min(i + 256, end)));
  return text;
}

function isExpiryClauseBreak(doc: CanonDoc, pos: number): boolean {
  const cc = doc.classes[pos];
  if (cc === CC_NEWLINE || cc === CC_CLAUSE_HARD) return true;
  if (doc.cps[pos] === 46) {
    if (pos + 1 >= doc.len) return true;
    const nxt = doc.cps[pos + 1];
    return nxt === 32 || nxt === 10 || nxt === 41 || nxt === 93 || nxt === 34 || nxt === 39 || nxt === 0x3011 || nxt === 0x300d || nxt === 0x300f;
  }
  return false;
}

function durationSeconds(doc: CanonDoc, start: number, multiplier: number): number | null {
  let end = start;
  while (end > 0 && doc.classes[end - 1] === CC_SPACE) end--;
  if (!end) return null;
  if (multiplier === 3600 && doc.cps[end - 1] === 0x534a) return 1800;
  if (doc.classes[end - 1] === CC_DIGIT) {
    let pos = end;
    while (pos > 0 && doc.classes[pos - 1] === CC_DIGIT) { if (end - --pos > 4) return null; }
    const seconds = Number(sliceCanonStr(doc, pos, end)) * multiplier;
    return seconds >= 10 && seconds <= 86400 ? seconds : null;
  }
  for (let pos = Math.max(0, end - 7); pos < end; pos++) {
    const seconds = WRITTEN_NUMBERS[sliceCanonStr(doc, pos, end)] * multiplier;
    if (seconds >= 10 && seconds <= 86400) return seconds;
  }
  return null;
}

export function extractExpiresIn(doc: CanonDoc, hits: HitBuffer): number | null {
  if (!(hits.mask & (1 << CAT_UNIT_TIME))) return null;
  const hCat = hits.cat, hStart = hits.start, hEnd = hits.end;
  const cues: Array<[number, number]> = [];
  let span = 0;
  for (let i = 0; i < hits.len; i++) {
    const ln = hEnd[i] - hStart[i];
    if (ln > span) span = ln;
    if (hCat[i] === CAT_EXPIRY) cues.push([hStart[i], hEnd[i]]);
  }
  let clauseStart = 0, clauseEnd = 0, first = 0, previous = 0, cooldown = false;
  let bestTier = 99, bestDist = 0, bestPos = 0, result: number | null = null;

  for (let i = 0; i < hits.len; i++) {
    if (hCat[i] !== CAT_UNIT_TIME) continue;
    const start = hStart[i], end = hEnd[i], name = sliceCanonStr(doc, start, end);
    const implicit = name === "分内" || name === "分內";
    if (!implicit && !cues.length) continue;
    const mult = UNIT_SECONDS[name];
    if (typeof mult !== "number") continue;
    const seconds = durationSeconds(doc, start, mult);
    if (seconds === null) continue;

    if (start < clauseStart || end > clauseEnd) {
      clauseStart = start; clauseEnd = end;
      while (clauseStart > 0 && !isExpiryClauseBreak(doc, clauseStart - 1)) clauseStart--;
      while (clauseEnd < doc.len && !isExpiryClauseBreak(doc, clauseEnd)) clauseEnd++;
      const clause = sliceCanonStr(doc, clauseStart, clauseEnd);
      cooldown = COOLDOWN_CUES.some(word => clause.includes(word));
    }
    if (cooldown) continue;

    while (first < cues.length && cues[first][1] < end - span - 36) {
      if (cues[first][0] >= clauseStart) previous = cues[first][1];
      first++;
    }
    let tier = implicit ? 1 : 99, dist = 0;
    if (previous > clauseStart) { tier = 0; dist = start - previous; }
    let limit = Math.max(clauseEnd, start + 36 + span);
    for (let j = first; j < cues.length && cues[j][1] <= limit; j++) {
      const [cs, ce] = cues[j];
      if (cs >= clauseStart && ce <= clauseEnd) {
        const gap = Math.max(start - ce, cs - end);
        if (gap >= 0) { dist = tier === 0 ? Math.min(dist, gap) : gap; tier = 0; limit = Math.min(clauseEnd, end + dist + span); }
        else if (tier > 2) { tier = 2; dist = 0; }
      } else {
        const gap = Math.abs(cs - start);
        if (gap <= 36 && (tier > 3 || (tier === 3 && gap < dist))) { tier = 3; dist = gap; }
      }
    }
    if (tier < bestTier || (tier === bestTier && (dist < bestDist || (dist === bestDist && start < bestPos)))) {
      bestTier = tier; bestDist = dist; bestPos = start; result = seconds;
    }
  }
  return result;
}

export function extractIntent(doc: CanonDoc, hits: HitBuffer): string | null {
  if (hits.mask & (1 << CAT_CHANGE_CONTACT)) return "bind";
  const text = sliceCanonStr(doc, 0, doc.len);
  for (const [intent, kws] of INTENT_RULES) if (kws.some(kw => text.includes(kw))) return intent;
  return (hits.mask & (1 << CAT_STRONG_LABEL)) ? "verify" : null;
}
