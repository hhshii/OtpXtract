# OtpXtract Specification (v1.0)

`OtpXtract` is a zero-dependency, offline, pure-CPU, linear-time OTP extraction specification and multi-language runtime family (`Python`, `TypeScript`, `Swift`, `Kotlin`).

Every runtime MUST produce **bit-identical** outputs on all conformance test vectors and differential fuzzing inputs:
- Same canonicalized codepoints and source index mapping
- Same candidate spans, normalized values, and hard-veto bitmasks
- Same Aho-Corasick lexicon hits
- Same `u8` feature vectors
- Same `i32` fixed-point GBDT logits and final decision (`accept` / `uncertain` / `reject`)
- Same structured fields (`code`, `rawCode`, `provider`, `domain`, `expiresIn`, `intent`)

No runtime may invoke regular expressions or platform-dependent Unicode normalization/case-folding APIs (`lowercased()`, `NSRegularExpression`, `unicodedata.normalize`, `String.prototype.normalize`, etc.) on the decision path. All Unicode and linguistic knowledge resides in `model.otpx`.

---

## 1. Layered Public API

Every runtime exposes three ergonomic levels plus a custom-model constructor:

| Tier | Function | Return | Use Case |
| :--- | :--- | :--- | :--- |
| **Simple** | `extractCode(text, options?)` | `string \| null` | One-line OTP code extraction (`accept` only; `FA = 0` guarded). |
| **Standard** | `extract(text, options?)` | `ExtractResult \| null` | Structured extraction (`code`, `rawCode`, `provider`, `domain`, `expiresIn`, `intent`, `span`, `confidence`) on `accept` only. |
| **Full** | `analyze(text, options?)` | `Analysis` | Complete 3-state decision (`accept` / `uncertain` / `reject`), scored candidates, explainable reasons, and `escalation()` for safe LLM fallback. |
| **HTML** | `extractHtml` / `analyzeHtml` | Same as above | Streaming HTML email extraction (strips tags/scripts/styles, decodes entities, preserves layout cues like bold/large-font/centered/link-text). |
| **Custom** | `createExtractor(modelBytes)` | `Extractor` | Load a custom or updated `.otpx` byte buffer synchronously with zero filesystem I/O. |

### Options
- `allowBareCode: boolean` (default `false`): Accept a message consisting solely of a valid 4–8 digit code.
- `alphanumeric: boolean` (default determined by `model.otpx` header flags, overridable by caller): Enable strict mixed letter+digit OTP extraction.
- `maxLength: number` (default `4096` for plain text, `262144` for HTML): Inputs exceeding this codepoint/byte bound return `reject` with veto `INPUT_TOO_LONG`.
- `format: 'text' | 'html' | 'auto'` (default `'text'`): Input format selector.

### Data Structures

```ts
type Decision = 'accept' | 'uncertain' | 'reject'

interface Span {
  start: number // Source codepoint index (UTF-16 index also exposed in TS/Kotlin; String.Index in Swift)
  end: number
}

interface ExtractResult {
  code: string
  rawCode: string
  span: Span
  provider: string | null
  domain: string | null
  expiresIn: number | null // Relative validity duration in seconds
  intent: string | null    // 'login' | 'register' | 'payment' | 'reset_password' | 'bind' | 'verify' | null
  confidence: number       // Display-only sigmoid(logit / 1024), not part of parity contract
}

interface CandidateAnalysis {
  code: string
  rawCode: string
  span: Span
  isAlphanumeric: boolean
  logit: number            // Exact i32 Q10 fixed-point logit
  vetoes: number           // Bitmask of hard vetoes
  features: number[]       // Exact u8[FEATURE_COUNT] vector
}

interface Escalation {
  maskedText: string       // Candidates replaced by ⟦C1⟧..⟦Cn⟧; other digits zeroed; literal markers escaped
  candidateMap: Record<string, string> // "C1" -> code
  resolve(label: string): string | null
}

interface Analysis {
  decision: Decision
  result: ExtractResult | null // Non-null iff decision === 'accept'
  bestGuess: string | null     // Optional candidate when decision === 'uncertain'
  confidence: number
  candidates: CandidateAnalysis[]
  reasons: string[]
  escalation(): Escalation | null
}
```

---

## 2. Four-Stage Deterministic Pipeline

```text
Input ──► 1. Canon ──► 2. Scan ──► 3. Score ──► 4. Decide
```

### Stage 1: Canon (Stateless 1 -> 0/1 Codepoint Normalization)

Driven exclusively by the `CANN` section of `model.otpx` (frozen to Unicode 15.1). Every input codepoint `cp` at source index `srcIdx` maps to **zero or one** canonical codepoint, guaranteeing strictly monotonic source index mapping `canonToSrc[i]` (and `canonToSrcEnd[i]`):

1. **Drop (1 -> 0)**:
   - Invisible format / bidi controls: `U+00AD` (SHY), `U+061C`, `U+200B..U+200F`, `U+202A..U+202E`, `U+2060`, `U+2066..U+2069`, `U+FEFF`.
   - Ignorable combining diacritics: `U+0300..U+036F`, `U+1AB0..U+1AFF`, `U+1DC0..U+1DFF`, `U+20D0..U+20FF`.
   - Arabic tatweel `U+0640` and tashkeel `U+064B..U+065F`, `U+0670`, `U+06D6..U+06ED`.
   - Hebrew niqqud `U+0591..U+05C7` excluding punctuation `U+05BE`, `U+05C0`, `U+05C3`, `U+05C6`.
   - Consecutive horizontal whitespace (`0x20`, `0x09`, Unicode `Zs` space separators) collapsed to a single ASCII `0x20`; leading/trailing whitespace stripped at boundaries.
2. **Fold (1 -> 1)**:
   - Fullwidth ASCII `U+FF01..U+FF5E` -> `cp - 0xFEE0` (then lowercased if uppercase ASCII); fullwidth comma `U+FF0C` -> `U+3001` (`、`, clause delimiter).
   - Dash variants `U+2010..U+2015`, `U+2212` -> ASCII `-` (`0x2D`).
   - 68 Unicode `Nd` decimal digit blocks -> ASCII `'0'..'9'`, recording `digitScriptId ∈ [1..68]` (`1` = ASCII, `2` = Fullwidth, `3..68` = non-ASCII Nd scripts).
   - Simple lowercase + de-diacritic folding for Latin, Greek, Cyrillic (including `İ -> i`, `ı -> i`, `đ -> d`, `ł -> l`, `ø -> o`, `ς -> σ`) and Arabic/Persian letter variants (`أ/إ/آ -> ا`, `ى -> ي`, `ة -> ه`, `ک -> ك`, `ی -> ي`).
   - Semantic combining marks (Thai, Devanagari, Bengali, Tamil, Telugu, Gurmukhi, Gujarati, etc.) are **preserved** with `width = 0` and `charClass = LETTER_CONT` so word boundaries remain intact.
3. **Per-codepoint outputs**:
   - `canonCp: u32[]`
   - `charClass: u8[]` (`OTHER=0`, `SPACE=1`, `NEWLINE=2`, `DIGIT=3`, `ASCII_LETTER=4`, `OTHER_LETTER=5`, `LETTER_CONT=6`, `CURRENCY=7`, `CLAUSE_HARD=8`, `COLON=9`, `OPEN_BRACKET=10`, `CLOSE_BRACKET=11`, `PUNCT_JOIN=12`)
   - `width: u8[]` (`0` for semantic `Mn`, `1` for ASCII/Latin/Cyrillic/Greek/Arabic/Hebrew/Thai/Indic, `2` for CJK Han/Kana/Hangul/Fullwidth)
   - `digitScript: u8[]` (`0` if non-digit, else `1..68`)
   - `srcStart: u32[]`, `srcEnd: u32[]` (exact source codepoint offsets; UTF-16 offsets tracked in parallel for TS/Kotlin)
   - `styleBits: u8[]` (all `0` for plain text; populated by streaming HTML scanner: `BOLD=1`, `LARGE_FONT=2`, `CENTERED=4`, `IN_LINK=8`, `ISOLATED_BLOCK=16`, `CODE_TAG=32`)

---

### Stage 2: Scan (Zero-Regex Candidates, WebOTP, and Lexicon)

#### 2.1 Candidate State Machine
Single linear pass over `canonCp`:
1. **Pure Numeric Candidates (4–8 digits)**:
   - Contiguous 4–8 digits of a **single** `digitScript` (mixed script runs like `12٣٤56` are rejected).
   - Grouped forms (uniform separator and single `digitScript`):
     - `4+4` (`1234-5678`, `1234 5678`)
     - `3+3` (`123-456`, `123 456`)
     - `2×3` or `2×4` space-separated (`12 34 56`, `12 34 56 78`)
     - Single-digit space-separated 4–8 digits (`1 2 3 4 5 6`)
   - Boundary exclusions:
     - Preceded or followed immediately by `ASCII_LETTER`, `DIGIT`, or `LETTER_CONT` (except known brand prefixes `g-`, `fb-`, `ig-`, `wa-`, `tw-` immediately before a 4–8 digit code, which preserve the brand prefix signal while extracting the digits!).
     - Part of a decimal, date, phone chain, or slash/dot/comma numeric sequence (`[0-9][.,،٫٬/\-][0-9]`).
     - Followed by space + digit EXCEPT when the trailing short number (1–3 digits) is immediately followed by a `unitTime` lexicon hit (e.g., `"014275 5分钟内有效"` / `"014275 5 minutes"`).
2. **Alphanumeric Mixed Candidates (5–8 ASCII chars, when enabled)**:
   - Strict grammar: ASCII `a-z` and `0-9` ONLY; MUST contain at least 1 letter and at least 1 digit; length `5..8` (excluding optional single hyphen).
   - Optional hyphen grouping ONLY (`3-3`, `4-4`, `3-4`, `4-3`, e.g. `A3K-9M2`, `4F8B-2C1A`). **Space grouping is strictly forbidden.**
   - Hard exclusions:
     - Preceded by `#` (CSS/hex color like `#A1B2C3`) unless `@host #code` WebOTP.
     - Inside a URL, email local-part/domain, or `{{...}}` placeholder.
     - Common technical/version tokens (`v1..`, `utf8`, `sha256`, `base64`, `http2`, `h264`, `ios26`, etc.) or lower-case-only words ending in digits unless raw source had uppercase letters or a tight label.
   - Records raw source case properties (`rawHasUpper`, `rawHasLower`, `digitCount`, `letterDigitTransitions`, `isPrefixLettersSuffixDigits`).

#### 2.2 WebOTP Line Parser
Hand-written line scanner matching W3C/Apple WebOTP format:
- Line begins with `@<valid-host>` + spaces + `#<valid-code>` (optional trailing `@<embedded-host>`).
- Records `(code, domain, lineSpan)` as deterministic WebOTP evidence.

#### 2.3 Aho-Corasick Lexicon Automaton
- `LEXI` stores **pre-canonicalized**, globally UTF-8-sorted, prefix-compressed patterns with `(catMask: u32, cpLen: u8, flags: u8)`.
- Runtime builds the trie in O(total bytes) without hash tables, converts transitions during BFS into flat CSR arrays plus:
  - `root[256]` dense table for state 0;
  - 64-slot dense tables (`b - 0x80`) for depth-1 high-fanout UTF-8 lead-byte states (fanout ≥ 16, mainly CJK `0xE4..0xE9`).
- Runtime verifies `Canon(term) == term` on load (optional fast check / conformance invariant).
- Scanning advances UTF-8 bytes per canonical codepoint and emits `(catId, startCp, endCp)` hits (including dictionary suffix links).
- Word-boundary flag (`flags & 1`): match is valid iff the preceding and following canonical codepoints are NOT `ASCII_LETTER`, `OTHER_LETTER`, or `LETTER_CONT` (and for digit-starting/ending patterns, not `DIGIT`).

#### 2.4 Lexicon Categories (19 categories, bitmask `u32`)
0. `strongLabel` — unambiguous OTP labels (`verification code`, `验证码`, `認証コード`, `код подтверждения`, ...)
1. `shortLabel` — generic code nouns (`code`, `pin`, `passcode`, `codigo`, `код`, ...)
2. `weakLabel` — unfamiliar/suffix code nouns (`码`, `碼`, `口令`, `通行证`, `token`, ...)
3. `authPurpose` — authentication/security actions (`sign in`, `login`, `verify identity`, `登录`, `身份验证`, `reset password`, ...)
4. `inputAction` — user entry verbs (`enter`, `type`, `use`, `输入`, `填写`, `أدخل`, `введите`, ...)
5. `expiry` — short lifetime cues (`expires in`, `valid for`, `有效`, `失效`, `过期`, `valable`, ...)
6. `secrecy` — confidentiality warnings (`do not share`, `never disclose`, `请勿泄露`, `不要告诉他人`, ...)
7. `refBefore` — reference/amount/ID prefixes (`order`, `card ending`, `amount`, `订单号`, `尾号`, `金额`, `call`, `致电`, `工单`, ...)
8. `refAfter` — reference/unit suffixes (`元`, `usd`, `年`, `取件`, `取餐`, `提货`, `order number`, ...)
9. `otherPurpose` — non-OTP code purposes (`pickup`, `delivery`, `coupon`, `promo`, `postal`, `door`, `lobby`, `gate`, `wifi`, `reservation`, `device code`, `取件码`, `活动码`, `邀请码`, ...)
10. `destination` — send/forward-to-shortcode verbs (`send`, `forward`, `text`, `reply`, `发至`, `发送到`, `转发到`, ...)
11. `passiveStatus` — completed/past-tense notifications (`login successful`, `completed`, `already signed in`, `登录成功`, `已完成`, `已支付`, `已更换`, ...)
12. `distraction` — warning/support/non-code words (`never ask`, `不会索要`, `support`, `customer service`, `客服`, `invalid`, `failed`, ...)
13. `unitTime` — time units (`seconds`, `minutes`, `hours`, `秒`, `分钟`, `分`, `小时`, `dakika`, `분`, `分間`, ...)
14. `copula` — direct assignment connectors (`is`, `was`, `is your`, `为`, `是`, `est`, `ist`, `es`, `é`, `è`, `là`, `adalah`, `هو`, `คือ`, `は`, `는`, `은`, ...)
15. `alternative` — choice/list conjunctions (`or`, `and`, `ou`, `oder`, `или`, `或`, `或者`, `和`, `与`, `及`, `/`, `,`, `、`)
16. `listIntro` — plural backup/recovery list cues (`backup codes`, `recovery codes`, `备用码`, `恢复码`, ...)
17. `changeContact` — account profile/contact change cues (`change email`, `更换手机号`, `改绑`, `更换联系邮箱`, ...)
18. `approval` — request approval cues (`to approve`, `to authorize`, `confirm this request`, `确认登录`, `批准本次请求`, ...)

---

### Stage 3: Score (`u8` Closeness Features + Monotonic Integer GBDT)

#### 3.1 Hard Veto Bitmask (Pass 1)
Each candidate receives a `u32` veto bitmask:
- `VETO_IN_URL` (`1<<0`): inside `http://`, `https://`, `www.`, `?code=`, `&otp=`, domain path.
- `VETO_DESTINATION` (`1<<1`): preceded in same clause by `destination` + target preposition (`to`/`到`/`至`, allowing intervening short object like `"send this OTP to 88421"` or `"text 16410 to confirm"`).
- `VETO_CURRENCY` (`1<<2`): immediately preceded by `CURRENCY` (`$`, `¥`, `€`, `£`, `₹`) or followed by currency unit.
- `VETO_REF_DIRECT` (`1<<3`): immediately adjacent to `refBefore` (left, gap ≤ 4 width) or `refAfter` / `unitTime` (right, gap ≤ 4 width).
- `VETO_OTHER_PURPOSE` (`1<<4`): same-clause `otherPurpose` without competing stronger auth context, or `promotion` (`for 20% off`).
- `VETO_DATE_PHONE` (`1<<5`): adjacent to year/date/phone/percent markers.
- `VETO_LIST_MEMBER` (`1<<6`): part of a ≥3-item comma/conjunction-separated list of same-shape candidates (e.g. `547491, 648200, 189887`) OR inherits veto from an immediately preceding comma/conjunction-linked vetoed reference (`orders 998877, 445566`).
- `VETO_ALPHANUM_NOISE` (`1<<7`): alphanumeric candidate failing strict noise/hex/version/password checks.
- `VETO_WEBOTP_CONFLICT` (`1<<8`): message contains conflicting WebOTP codes or a strong candidate conflicting with the WebOTP code.

#### 3.2 `u8` Feature Vector (48 features, FeatureSet 1)
All proximity features use **width-weighted canonical codepoint distance `wDist`** inside same-clause (`maxWidth = 80`) or cross-clause (`maxWidth = 160`) windows, encoded as:
```text
closeness(wDist) = (absent || wDist > maxWindow) ? 0 : (255 - min(wDist, 254))
```
- **Intrinsic (0..7)**: `digitLen`, `isSixDigits`, `isGrouped`, `candidateCount` (capped 8), `isRepeatedValue`, `isWebOtpMatch`, `hasBrandPrefix`, `isFirstClause` (`0/1`).
- **Same-clause Left & Right Closeness (8..31)** (strict `prevBound` / `nextBound`; right blocker tracks `minRightBlockerStart` checking `h.endCp <= minRightBlockerStart`):
  - `strongLabel_L`, `strongLabel_R`, `strongLabel_LR`
  - `shortLabel_L`, `shortLabel_R`
  - `weakLabel_L`, `weakLabel_R`
  - `authPurpose_L`, `authPurpose_R`
  - `inputAction_L`, `inputAction_R`
  - `expiry_L`, `expiry_R`
  - `secrecy_L`, `secrecy_R`
  - `refBefore_L`, `refAfter_R`
  - `otherPurpose_LR`, `destination_L`, `passiveStatus_LR`, `distraction_LR`
  - `changeContact_L`, `approval_R`, `copula_L`
- **Cross-clause / Paragraph Closeness (32..37)**:
  - `cross_strongLabel`, `cross_authPurpose` (suppressed by cross-left `passiveStatus`), `cross_expiry`, `cross_secrecy`, `cross_passiveStatus`, `cross_otherPurpose`
- **Structural & Relational (38..42)**:
  - `hasBracketedLabelRight` (`0/1`)
  - `hasImmediateConnectorLeft` (`0/1`, pure sep + `copula`, excluding bare English `"to"`)
  - `crossRefLabelCloseness` (`u8`, gated: crosses at most 1 hard-vetoed reference candidate in same clause AND requires an assignment connector immediately left of the candidate)
  - `isAlternative` (`0/1`, adjacent distinct candidate separated only by `alternative` token)
  - `isVetoed` (`0/1`)
- **Alphanumeric & HTML Layout (43..47)**:
  - `isAlphanumeric` (`0/1`)
  - `alphaRandomnessScore` (`u8`: combines uppercase/lowercase mix + letter-digit transitions; penalizes pure `PREFIX+DIGITS` like `ORD12345`/`CA1832`)
  - `htmlVisualProminence` (`u8`: bit-weighted sum of `BOLD`, `LARGE_FONT`, `CENTERED`, `ISOLATED_BLOCK`, `CODE_TAG`; `0` for plain text)
  - `htmlInLink` (`0/1`: `1` if candidate lies inside `<a href=...>`)
  - `isSenderHeaderCandidate` (`0/1`: standalone 4–6 digit line before `\n\n` at start of message, e.g. `"95555\n\n【招商银行】..."`)

#### 3.3 Monotonic Constraints & Integer Inference
- Positive evidence features (`strongLabel_*`, `shortLabel_*`, `authPurpose_*`, `inputAction_*`, `expiry_*`, `secrecy_*`, `crossRefLabelCloseness`, `hasBracketedLabelRight`, `hasImmediateConnectorLeft`, `isWebOtpMatch`, `htmlVisualProminence`) carry monotonic constraint `+1`.
- Negative/safety features (`refBefore_L`, `refAfter_R`, `otherPurpose_LR`, `destination_L`, `passiveStatus_LR`, `distraction_LR`, `cross_passiveStatus`, `cross_otherPurpose`, `isAlternative`, `isVetoed`, `htmlInLink`, `isSenderHeaderCandidate`) carry monotonic constraint `-1`.
- Tree inference is exact `i32` arithmetic:
  ```text
  logit: i32 = baseLogit_q10
  for tree in trees:
    node = root
    while node is internal:
      node = (features[node.feat] <= node.threshold) ? left : right
    logit += leaf_i16
  ```
- Compiler proves `|baseLogit| + Σ max|leaf| < 2^31`.

---

### Stage 4: Decide & Structured Extraction

1. **Deduplicate by normalized `code`**: take max `logit` across occurrences; merge `isAlternative` flags.
2. **WebOTP deterministic check**:
   - Multiple distinct WebOTP codes -> `reject`.
   - Single WebOTP code: if another distinct non-vetoed candidate reaches `logit >= conflictLogit` -> `reject`; otherwise `accept` the WebOTP code.
3. **Logit Decision (calibrated on validation holdout in integer Q10 domain)**:
   - Let `best = ranked[0]`, `second = ranked[1]` (or `INT32_MIN` if single candidate).
   - If `best.isAlternative` or `best.vetoes != 0`: `reject`.
   - Threshold `acceptT = best.isAlphanumeric ? acceptLogitAlpha : acceptLogit`.
   - If `best.logit >= acceptT`:
     - If `second.logit >= acceptLogit` or `best.logit == second.logit` -> `reject`.
     - If `second.logit >= conflictLogit` -> `uncertain` (`bestGuess = null`).
     - Otherwise -> `accept`!
   - Else if `best.logit >= floorLogit` and not `best.isAlphanumeric`:
     - If `second.logit >= conflictLogit` -> `uncertain` (`bestGuess = null`).
     - Otherwise -> `uncertain` (`bestGuess = best.code`).
   - Else -> `reject`.
4. **Structured Field Extractors (executed on `accept`)**:
   - **`provider`**: Structural extraction scoped to the winning code's message section:
     1. Bracketed signatures (`【...】`, `[...]`, `〖...〗`, `「...」`, `『...』`, skipping carrier noise like `Web발신`/`境外短信`/`安全提醒` and skipping label-only tags like `【验证码】`);
     2. WebOTP host -> registrable brand label;
     3. Leading `Provider:` header;
     4. Brand prefix (`G-`->`Google`, `FB-`->`Facebook`, `IG-`->`Instagram`, `WA-`->`WhatsApp`, `TW-`->`X`);
     5. Adjacent phrase around `strongLabel` / `shortLabel` / login action (`for X`, `from X`, `正在登录X`, `X的验证码`, `X의 인증번호`, `Xの認証コード`, filtering stop-words & emails).
   - **`domain`**: Host from WebOTP line or explicit domain bound to the code (normalized lowercase).
   - **`expiresIn`**: Deterministic parser scanning around `expiry` hits for `<number> <unitTime>` (supporting ASCII/Nd digits and common CJK/EN written small numbers like `五分钟`->`300`, `十分钟`->`600`, `半小时`->`1800`, `两分钟`->`120`), returning seconds (`int | null`).
   - **`intent`**: Lightweight deterministic/multi-head classifier mapping message cues to `'login' | 'register' | 'payment' | 'reset_password' | 'bind' | 'verify' | null`.
5. **Safe LLM Escalation (`escalation()`)**:
   - Available whenever `decision === 'uncertain'` and there are `1..8` non-vetoed candidates in a message containing at least one letter.
   - Escapes any literal `⟦C...⟧` or `[C...]` in source text, replaces candidate spans with `⟦C1⟧..⟦Cn⟧`, masks all remaining non-candidate digits to `'0'`, and wraps the body in explicit untrusted-data delimiters.
   - `resolve(answer)` strictly accepts only an ID present in `candidateMap`, returning the corresponding code or `null`.
