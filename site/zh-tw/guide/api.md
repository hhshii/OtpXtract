# API 參考 {#api}

所有呼叫都同步回傳。Swift 使用 `OTPX`，Kotlin 使用 `OtpXtract`，Python 使用底線命名。可在[範例頁](./examples)切換 SDK。

## 呼叫方式 {#entry-points}

| API | 回傳值 |
| --- | --- |
| `extractCode` / `extract_code` | `accept` 時回傳字串，其他情況回傳 `null`（Swift 為 `nil`，Python 為 `None`）。 |
| `extract` | `accept` 時回傳 `ExtractResult`，其他情況回傳空值。 |
| `analyze` | 回傳 `Analysis`，包含 `decision`、`result`、`reasons` 和 `candidates`。 |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | 分別對應 `extract` 和 `analyze`，輸入為 HTML 原始碼。 |

JavaScript 只需處理純文字時，可從 `otpxtract/code` 匯入 `extractCode` 或 `createCodeExtractor`。解析郵件或取得其他欄位請用 `otpxtract`。

## ExtractResult {#extractresult}

| 欄位 | 意義 |
| --- | --- |
| `code` | 整理後的字串，例如 `"051732"`。請用字串保留開頭的零。 |
| `rawCode` / `raw_code` | 原始片段，保留分隔符號，例如 `"482 910"`。 |
| `span` | 以 Unicode 碼點計數，包含 `start`，不含 `end`。HTML 的位置對應解析後的文字。JavaScript 處理純文字時可用 `Array.from(text).slice(start, end)` 擷取。 |
| `provider` | 從訊息推斷出的服務名稱，可能為空。 |
| `domain` | 從 `@github.com #482917` 這類 WebOTP 行取得的網域。 |
| `expiresIn` / `expires_in` | 有效時間以秒為單位。`600` 表示十分鐘。 |
| `intent` | 辨識出的用途，例如 `login`、`payment` 或 `verify`。 |
| `confidence` | 供顯示的 0 到 1 分數。請用 `decision` 控制流程。 |

## Options {#options}

將選項傳入第二個參數。以下預設值適用於內建模型。

- `allowBareCode` / `allow_bare_code` (`false`) — 允許整則訊息僅有 4–8 位數字。建議只在輸入來源明確時啟用。
- `alphanumeric` (`true`) — 允許 5–8 位 ASCII 英數混合碼，包括 `4F8B-2C1A`。
- `format` (`text`) — 可選 `text`、`html` 或 `auto`。已知是郵件原始碼時請選 `html`。
- `maxLength` / `max_length` (`4096` / HTML `262144`) — 以 Unicode 純量計數。超出上限會回傳 `reject`，原因為 `input_too_long`。

## 判斷與複查 {#analysis}

`accept` 提供結果，`uncertain` 需要確認，`reject` 則將欄位留空。`bestGuess` 供診斷使用。每個候選項都有 Q10 分數 `logit` 和排除標記 `vetoes`。

遇到 `uncertain` 時，`analysis.escalation()` 可能回傳遮罩物件或 `null`。`maskedText` 將合格的候選碼換成標籤，其餘十進位數字換成零。姓名等文字仍可能保留。請將 `candidateMap` 和 `candidateResults` 留在裝置上。

使用 `resolve("C1")` 依標籤取得驗證碼。可呼叫 `resolveResult("C1")` 取得完整結果，或以 `analysis.metadata(code)` 查詢候選資訊。未知標籤回傳 `null`。

npm 套件支援 `resolve(label)`。從原始碼建置時還可使用 `candidateResults`、`resolveResult` 和 `metadata`。

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Extractor {#extractor}

透過對應的建構方法從位元組載入自訂 `.otpx`。[查看模型格式](./architecture#model)。

| SDK | API |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
