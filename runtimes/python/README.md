# otpxtract (Python)

Pure-Python, zero-dependency runtime for [OtpXtract](../../README.md). Extracts one-time verification codes from SMS, notifications, and raw HTML emails locally using only the Python standard library and an embedded 12.6 KB (gzip) integer GBDT model.

Docs & live playground: https://otpxtract.pages.dev

## Requirements

- Python 3.9+
- Zero third-party dependencies (standard library only)

## Installation

Download and unpack the [source archive](https://github.com/hhshii/OtpXtract/releases/latest) or use a local checkout. In a virtual environment, run this from the repository root.

```bash
pip install ./runtimes/python
```

For development, install in editable mode.

```bash
pip install -e runtimes/python
```

## Quick start

```python
from otpxtract import Options, analyze, extract, extract_code, extract_html

# 1. Bare code only (returns None unless it clears the accept threshold)
code = extract_code("Your GitHub verification code is 482 910. Valid for 10 minutes.")
# "482910"

# 2. Structured metadata (code, provider, expires_in seconds, domain, intent, span)
otp = extract("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。")
if otp:
    print(otp.code, otp.provider, otp.expires_in, otp.intent)
    # 605281 招商银行 300 login

# 3. Raw HTML emails (strips styles/scripts/hidden blocks, keeps bold/font-size cues)
email_otp = extract_html(
    "<html><body><p>Code:</p><b style='font-size:28px'>739205</b></body></html>"
)
# email_otp.code == "739205"

# 4. 3-state triage + masked escalation() for optional LLM fallback
analysis = analyze("Use 123456 or 654321 for login", Options(format="auto"))
if analysis.decision == "uncertain":
    esc = analysis.escalation()
    if esc:
        # Send esc.masked_text to an LLM, then resolve the label locally
        chosen = esc.resolve("C1")
        full = esc.resolve_result("C1")  # ExtractResult with provider, domain, expires_in, intent
        # Or look up metadata by code: analysis.metadata(chosen)
```

## API overview

| Function | Returns | Purpose |
| :--- | :--- | :--- |
| `extract_code(text, options=None)` | `Optional[str]` | Fast path returning only the code on `"accept"`. |
| `extract(text, options=None)` | `Optional[ExtractResult]` | Code plus `raw_code`, `span`, `provider`, `domain`, `expires_in`, `intent`, `confidence`. |
| `analyze(text, options=None)` | `Analysis` | Full `decision` (`"accept" \| "uncertain" \| "reject"`), `candidates`, `reasons`, `escalation()`. |
| `extract_html(html, options=None)` | `Optional[ExtractResult]` | Shorthand for `extract` with `format="html"`. |
| `analyze_html(html, options=None)` | `Analysis` | Shorthand for `analyze` with `format="html"`. |
| `create_extractor(model_bytes=None)` | `Extractor` | Load a custom `.otpx` binary from `bytes` without touching global state. |

### `Options`

```python
@dataclass(frozen=True)
class Options:
    allow_bare_code: bool = False       # Accept 4-8 digit bare codes with no surrounding text
    alphanumeric: Optional[bool] = None # None uses model default (True: strict 5-8 char ASCII alnum)
    max_length: Optional[int] = None    # Default: 4096 (text) / 262144 (HTML)
    format: str = "text"                # "text" | "html" | "auto"
```

### Loading a custom `.otpx` model

```python
from pathlib import Path
from otpxtract import create_extractor

extractor = create_extractor(Path("model/model.otpx").read_bytes())
result = extractor.extract("Your code is 482917.")
```

## CLI

```bash
otpxtract "Your GitHub verification code is 482917."
cat email.html | otpxtract --html
cat messages.jsonl | otpxtract --jsonl
```

Or without installing the console script:

```bash
PYTHONPATH=runtimes/python python3 -m otpxtract.cli "Your verification code is 482917."
```

Pass `--model path/to/custom.otpx` to use an external model file.

## Verify from source

Run from the repository root:

```sh
PYTHONPATH=runtimes/python python3 conformance/verify.py \
  --name python --cmd "python3 -m otpxtract.cli --jsonl" --fuzz 2000
```

## License

MIT. See [LICENSE](../../LICENSE).
