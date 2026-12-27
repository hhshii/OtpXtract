# Référence de l’API {#api}

Les appels sont synchrones. Utilisez `OTPX` en Swift et `OtpXtract` en Kotlin. Python utilise la notation snake_case. [Essayez les exemples](./examples) avec votre SDK.

## Fonctions {#entry-points}

| API | Valeur de retour |
| --- | --- |
| `extractCode` / `extract_code` | Une chaîne pour `accept`, sinon `null` (`nil` en Swift, `None` en Python). |
| `extract` | Un `ExtractResult` pour `accept`, sinon une valeur nulle. |
| `analyze` | Un objet `Analysis` avec `decision`, `result`, `reasons` et `candidates`. |
| `extractHtml` / `extract_html`<br>`analyzeHtml` / `analyze_html` | Équivalents de `extract` et `analyze` pour le HTML. |

Pour le texte brut en JavaScript, `otpxtract/code` exporte `extractCode` et `createCodeExtractor`. Utilisez `otpxtract` pour le HTML et les résultats structurés.

## ExtractResult {#extractresult}

| Champ | Signification |
| --- | --- |
| `code` | Chaîne normalisée telle que `"051732"`. Les zéros initiaux sont conservés. |
| `rawCode` / `raw_code` | Extrait original avec séparateurs, par exemple `"482 910"`. |
| `span` | Positions en points de code Unicode, `start` inclus et `end` exclu. Pour le HTML, elles concernent le texte après analyse. En JavaScript, utilisez `Array.from(text).slice(start, end)` sur le texte brut. |
| `provider` | Nom du service déduit du message, si disponible. |
| `domain` | Domaine d’une ligne WebOTP comme `@github.com #482917`. |
| `expiresIn` / `expires_in` | Durée en secondes. `600` correspond à dix minutes. |
| `intent` | Usage détecté, par exemple `login`, `payment` ou `verify`. |
| `confidence` | Score d’affichage entre 0 et 1. Utilisez `decision` pour le traitement. |

## Options {#options}

Passez les options en deuxième argument. Ces valeurs par défaut concernent le modèle intégré.

- `allowBareCode` / `allow_bare_code` (`false`) — Accepte les messages composés uniquement de 4 à 8 chiffres. À activer si l’origine du texte est connue.
- `alphanumeric` (`true`) — Accepte 5 à 8 caractères ASCII mêlant lettres et chiffres, comme `4F8B-2C1A`.
- `format` (`text`) — Choisissez `text`, `html` ou `auto`. Utilisez `html` pour une source HTML connue.
- `maxLength` / `max_length` (`4096` / HTML `262144`) — Limite en valeurs scalaires Unicode. Au-delà, le résultat est `reject` avec le motif `input_too_long`.

## Décision et vérification {#analysis}

`accept` fournit un résultat, `uncertain` demande une confirmation et `reject` laisse le champ vide. `bestGuess` sert au diagnostic. Chaque candidat possède un `logit` Q10 et un masque de bits `vetoes`.

Pour `uncertain`, `analysis.escalation()` peut renvoyer un objet ou `null`. `maskedText` remplace les candidats admissibles par des balises et les autres chiffres décimaux par des zéros. Des noms et du texte peuvent subsister. Conservez `candidateMap` et `candidateResults` sur l’appareil.

`resolve("C1")` retrouve le code associé à une étiquette. `resolveResult("C1")` fournit le résultat complet et `analysis.metadata(code)` les informations d’un candidat. Une étiquette inconnue donne `null`.

Le paquet npm prend en charge `resolve(label)`. La compilation des sources inclut aussi `candidateResults`, `resolveResult` et `metadata`.

| TypeScript / Kotlin | Swift | Python |
| --- | --- | --- |
| `maskedText` | `maskedText` | `masked_text` |
| `resolveResult(label)` | `resolveResult(label)` | `resolve_result(label)` |
| `metadata(code)` | `metadata(forCode:)` | `metadata(code)` |

## Extractor {#extractor}

Chargez les octets d’un modèle `.otpx` personnalisé avec le constructeur adapté. [Format du modèle](./architecture#model).

| SDK | API |
| --- | --- |
| TypeScript | `createExtractor(bytes)` |
| Swift | `try Extractor(modelBytes: bytes)` |
| Python | `create_extractor(data)` |
| Kotlin | `Extractor.fromBytes(bytes)` |
