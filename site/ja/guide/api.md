# API リファレンス {#api}

すべて同期呼び出しです。Swift は `OTPX`、Kotlin は `OtpXtract`、Python はスネークケースを使います。[使用例](./examples)で SDK を選択できます。

## 関数 {#entry-points}

| API | 戻り値 |
| --- | --- |
| `extractCode` / `extract_code` | `accept` なら文字列、それ以外は `null`（Swift は `nil`、Python は `None`）。 |
| `extract` | `accept` なら `ExtractResult`、それ以外は空の値。 |
| `analyze` | `decision`、`result`、`reasons`、`candidates` を含む `Analysis`。 |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | HTML 入力用の `extract` と `analyze`。 |

JavaScript でプレーンテキストからコードだけを取得する場合は `otpxtract/code` の `extractCode` または `createCodeExtractor` を使います。HTML や付加情報には `otpxtract` を使います。

## ExtractResult {#extractresult}

| フィールド | 意味 |
| --- | --- |
| `code` | 正規化した文字列。`"051732"` のように先頭のゼロを保持します。 |
| `rawCode` / `raw_code` | 区切り文字を含む元の表記。例は `"482 910"`。 |
| `span` | Unicode コードポイント単位の位置。`start` を含み `end` を含みません。HTML では解析後のテキストが基準です。JavaScript ではプレーンテキストに `Array.from(text).slice(start, end)` を使えます。 |
| `provider` | 本文から推定できた場合のサービス名。 |
| `domain` | `@github.com #482917` のような WebOTP 行から得たドメイン。 |
| `expiresIn` / `expires_in` | 有効期間を秒で表した値。`600` は 10 分。 |
| `intent` | `login`、`payment`、`verify` などの用途。 |
| `confidence` | 表示用の 0 から 1 のスコア。分岐には `decision` を使います。 |

## Options {#options}

第 2 引数で指定します。以下は内蔵モデルの既定値です。

- `allowBareCode` / `allow_bare_code` (`false`) — 4〜8 桁の数字だけのメッセージを許可。入力元が明確な場合に有効にします。
- `alphanumeric` (`true`) — `4F8B-2C1A` など 5〜8 文字の ASCII 英数字混在コードを許可。
- `format` (`text`) — `text`、`html`、`auto` から選択。メールのソースには `html` を指定します。
- `maxLength` / `max_length` (`4096` / HTML `262144`) — Unicode スカラー数の上限。超過すると `input_too_long` を理由に `reject` になります。

## 判定と確認 {#analysis}

`accept` は結果を返し、`uncertain` は確認を求め、`reject` は入力を空のままにします。`bestGuess` は診断用です。各候補には Q10 スコア `logit` と除外フラグ `vetoes` があります。

`uncertain` のとき `analysis.escalation()` はマスク用のオブジェクトまたは `null` を返します。`maskedText` は候補をタグに、他の十進数字をゼロに置換します。氏名などの文字は残ることがあります。`candidateMap` と `candidateResults` は端末内で扱います。

`resolve("C1")` でラベルからコードを取得できます。`resolveResult("C1")` で結果全体、`analysis.metadata(code)` で候補の情報を取得できます。未知のラベルは `null` になります。

npm パッケージは `resolve(label)` に対応します。ソースからビルドすると `candidateResults`、`resolveResult`、`metadata` も利用できます。

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Extractor {#extractor}

各言語のコンストラクタにバイト列を渡すと独自の `.otpx` を読み込めます。[モデル形式](./architecture#model)。

| SDK | API |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
