# Referencia de la API {#api}

Todas las llamadas son síncronas. Usa `OTPX` en Swift y `OtpXtract` en Kotlin. Python usa snake_case. [Prueba los ejemplos](./examples) con tu SDK.

## Funciones {#entry-points}

| API | Valor de retorno |
| --- | --- |
| `extractCode` / `extract_code` | Una cadena si la decisión es `accept`. En los demás casos, `null` (`nil` en Swift, `None` en Python). |
| `extract` | Un `ExtractResult` si se acepta el código o un valor nulo. |
| `analyze` | Un `Analysis` con `decision`, `result`, `reasons` y `candidates`. |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | Equivalentes a `extract` y `analyze` para HTML. |

Para texto plano en JavaScript, `otpxtract/code` exporta `extractCode` y `createCodeExtractor`. Usa `otpxtract` para HTML y resultados estructurados.

## ExtractResult {#extractresult}

| Campo | Significado |
| --- | --- |
| `code` | Cadena normalizada como `"051732"`. Conserva los ceros iniciales. |
| `rawCode` / `raw_code` | Fragmento original con separadores, como `"482 910"`. |
| `span` | Posiciones en puntos de código Unicode. Incluye `start` y excluye `end`. En HTML se refieren al texto procesado. En JavaScript usa `Array.from(text).slice(start, end)` para texto plano. |
| `provider` | Nombre del servicio inferido del mensaje, si se reconoce. |
| `domain` | Dominio de una línea WebOTP como `@github.com #482917`. |
| `expiresIn` / `expires_in` | Duración en segundos. `600` equivale a diez minutos. |
| `intent` | Finalidad detectada, como `login`, `payment` o `verify`. |
| `confidence` | Puntuación de 0 a 1 para mostrar. Usa `decision` para controlar el flujo. |

## Options {#options}

Pasa las opciones como segundo argumento. Estos valores predeterminados corresponden al modelo incluido.

- `allowBareCode` / `allow_bare_code` (`false`) — Permite mensajes con solo 4 a 8 dígitos. Actívalo cuando conozcas el origen de los datos.
- `alphanumeric` (`true`) — Acepta de 5 a 8 caracteres ASCII que combinen letras y dígitos, como `4F8B-2C1A`.
- `format` (`text`) — Elige `text`, `html` o `auto`. Usa `html` si tienes el código fuente del correo.
- `maxLength` / `max_length` (`4096` / HTML `262144`) — Límite en valores escalares Unicode. Si se supera, devuelve `reject` con `input_too_long`.

## Decisiones y revisión {#analysis}

`accept` proporciona el resultado, `uncertain` pide confirmación y `reject` deja el campo vacío. `bestGuess` sirve para diagnóstico. Cada candidato tiene un `logit` Q10 y una máscara de bits `vetoes`.

Para `uncertain`, `analysis.escalation()` puede devolver un objeto o `null`. `maskedText` sustituye los candidatos válidos por etiquetas y los demás dígitos decimales por ceros. Pueden quedar nombres u otros datos. Conserva `candidateMap` y `candidateResults` en el dispositivo.

`resolve("C1")` busca un código por etiqueta. `resolveResult("C1")` devuelve el resultado completo y `analysis.metadata(code)` consulta un candidato. Las etiquetas desconocidas devuelven `null`.

El paquete npm admite `resolve(label)`. La compilación desde el código fuente también incluye `candidateResults`, `resolveResult` y `metadata`.

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Extractor {#extractor}

Carga los bytes de tu propio modelo `.otpx` con el constructor correspondiente. [Formato del modelo](./architecture#model).

| SDK | API |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
