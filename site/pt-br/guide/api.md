# Referência da API {#api}

Todas as chamadas são síncronas. Use `OTPX` no Swift e `OtpXtract` no Kotlin. O Python usa snake_case. [Teste os exemplos](./examples) com seu SDK.

## Funções {#entry-points}

| API | Retorno |
| --- | --- |
| `extractCode` / `extract_code` | Uma string em `accept` ou `null` (`nil` no Swift, `None` no Python). |
| `extract` | Um `ExtractResult` em `accept` ou um valor nulo. |
| `analyze` | Um `Analysis` com `decision`, `result`, `reasons` e `candidates`. |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | Equivalem a `extract` e `analyze` para HTML. |

Para texto simples em JavaScript, `otpxtract/code` exporta `extractCode` e `createCodeExtractor`. Use `otpxtract` para HTML e resultados estruturados.

## ExtractResult {#extractresult}

| Campo | Significado |
| --- | --- |
| `code` | String normalizada, como `"051732"`. Mantém os zeros iniciais. |
| `rawCode` / `raw_code` | Trecho original com separadores, como `"482 910"`. |
| `span` | Posições em pontos de código Unicode. Inclui `start` e exclui `end`. Em HTML, referem-se ao texto processado. Em JavaScript, use `Array.from(text).slice(start, end)` no texto simples. |
| `provider` | Nome do serviço inferido da mensagem, quando disponível. |
| `domain` | Domínio de uma linha WebOTP, como `@github.com #482917`. |
| `expiresIn` / `expires_in` | Duração em segundos. `600` equivale a dez minutos. |
| `intent` | Finalidade detectada, como `login`, `payment` ou `verify`. |
| `confidence` | Pontuação de 0 a 1 para exibição. Use `decision` para controlar o fluxo. |

## Options {#options}

Passe as opções como segundo argumento. Os valores padrão abaixo se aplicam ao modelo integrado.

- `allowBareCode` / `allow_bare_code` (`false`) — Aceita mensagens com apenas 4 a 8 dígitos. Ative quando conhecer a origem dos dados.
- `alphanumeric` (`true`) — Aceita de 5 a 8 caracteres ASCII com letras e números, incluindo `4F8B-2C1A`.
- `format` (`text`) — Escolha `text`, `html` ou `auto`. Use `html` para o código-fonte do e-mail.
- `maxLength` / `max_length` (`4096` / HTML `262144`) — Limite em valores escalares Unicode. Acima dele, retorna `reject` com `input_too_long`.

## Decisão e revisão {#analysis}

`accept` fornece um resultado, `uncertain` exige confirmação e `reject` deixa o campo vazio. `bestGuess` serve para diagnóstico. Cada candidato tem um `logit` Q10 e uma máscara de bits `vetoes`.

Para `uncertain`, `analysis.escalation()` pode retornar um objeto ou `null`. `maskedText` substitui candidatos elegíveis por etiquetas e os outros dígitos decimais por zeros. Nomes e outros textos podem ficar visíveis. Mantenha `candidateMap` e `candidateResults` no dispositivo.

`resolve("C1")` procura o código por etiqueta. `resolveResult("C1")` devolve o resultado completo e `analysis.metadata(code)` consulta um candidato. Etiquetas desconhecidas retornam `null`.

O pacote npm oferece `resolve(label)`. A compilação a partir do código-fonte também inclui `candidateResults`, `resolveResult` e `metadata`.

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Extractor {#extractor}

Carregue os bytes de um modelo `.otpx` personalizado com o construtor correspondente. [Formato do modelo](./architecture#model).

| SDK | API |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
