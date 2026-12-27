# API 참고 자료 {#api}

모든 호출은 동기식입니다. Swift는 `OTPX`, Kotlin은 `OtpXtract`, Python은 스네이크 표기법을 사용합니다. [예제](./examples)에서 SDK를 선택할 수 있습니다.

## 호출 방법 {#entry-points}

| API | 반환값 |
| --- | --- |
| `extractCode` / `extract_code` | `accept`이면 문자열, 그 외에는 `null`(Swift는 `nil`, Python은 `None`). |
| `extract` | `accept`이면 `ExtractResult`, 그 외에는 빈 값. |
| `analyze` | `decision`, `result`, `reasons`, `candidates`를 포함한 `Analysis`. |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | HTML을 입력으로 받는 `extract`와 `analyze`. |

JavaScript에서 일반 텍스트만 처리할 때는 `otpxtract/code`의 `extractCode` 또는 `createCodeExtractor`를 사용하세요. HTML이나 부가 정보에는 `otpxtract`를 사용합니다.

## ExtractResult {#extractresult}

| 필드 | 의미 |
| --- | --- |
| `code` | 정규화된 문자열. `"051732"`처럼 앞자리 0을 유지합니다. |
| `rawCode` / `raw_code` | 구분자를 포함한 원문. 예를 들어 `"482 910"`. |
| `span` | 유니코드 코드 포인트 단위의 위치. `start`는 포함하고 `end`는 제외합니다. HTML은 파싱한 텍스트 기준입니다. JavaScript의 일반 텍스트에는 `Array.from(text).slice(start, end)`를 사용하세요. |
| `provider` | 메시지에서 추론한 서비스 이름. 없을 수 있습니다. |
| `domain` | `@github.com #482917` 같은 WebOTP 줄의 도메인. |
| `expiresIn` / `expires_in` | 초 단위 유효 시간. `600`은 10분입니다. |
| `intent` | `login`, `payment`, `verify` 등 사용 목적. |
| `confidence` | 표시용 0~1 점수. 흐름을 제어할 때는 `decision`을 사용하세요. |

## Options {#options}

두 번째 인수로 전달합니다. 아래 기본값은 내장 모델 기준입니다.

- `allowBareCode` / `allow_bare_code` (`false`) — 4~8자리 숫자만 있는 메시지를 허용합니다. 출처가 명확한 경우에만 활성화하세요.
- `alphanumeric` (`true`) — `4F8B-2C1A`처럼 5~8자의 ASCII 영문과 숫자 조합을 허용합니다.
- `format` (`text`) — `text`, `html`, `auto` 중 선택합니다. 이메일 원문에는 `html`을 지정하세요.
- `maxLength` / `max_length` (`4096` / HTML `262144`) — 유니코드 스칼라 개수 제한. 초과하면 `input_too_long` 사유로 `reject`가 반환됩니다.

## 판정 및 확인 {#analysis}

`accept`는 결과를 제공하고 `uncertain`은 확인이 필요하며 `reject`는 입력란을 비워 둡니다. `bestGuess`는 진단용입니다. 각 후보에는 Q10 점수 `logit`과 제외 플래그 `vetoes`가 있습니다.

`uncertain`이면 `analysis.escalation()`이 마스킹 객체 또는 `null`을 반환합니다. `maskedText`는 후보를 태그로, 다른 십진 숫자를 0으로 바꿉니다. 이름 등의 텍스트는 남을 수 있습니다. `candidateMap`과 `candidateResults`는 기기에 보관하세요.

`resolve("C1")`으로 레이블에 해당하는 코드를 가져옵니다. `resolveResult("C1")`으로 전체 결과를, `analysis.metadata(code)`로 후보 정보를 조회합니다. 알 수 없는 레이블은 `null`을 반환합니다.

npm 패키지는 `resolve(label)`을 지원합니다. 소스에서 빌드하면 `candidateResults`, `resolveResult`, `metadata`도 사용할 수 있습니다.

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Extractor {#extractor}

각 런타임의 생성자에 바이트를 전달해 사용자 지정 `.otpx`를 로드합니다. [모델 형식](./architecture#model).

| SDK | API |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
