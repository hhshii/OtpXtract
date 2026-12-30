<!-- @include: @/.vitepress/snippets/examples.md -->

# Examples {#examples}

Test real SMS, HTML emails, edge cases, or samples across 30 languages. Click the message to edit it — the TypeScript SDK runs directly in your browser. Expand **Analysis** to inspect candidate scores, veto flags, and masked text.

<OtpPlayground ref="demo" :samples="samples" detailed />

## Edge cases to test {#cases}

| Case | Expected output |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">Card + OTP</button> | Skips card ending `4321` and returns `904812`. |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">Alphanumeric</button> | Normalizes `4F8B-2C1A` to `4F8B2C1A`. Toggle `alphanumeric` off to reject it. |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">Arabic digits</button> | Converts `٠٥١٧٣٢` to `051732`, preserving the leading zero. |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">Bare digits</button> | Standalone `482910` returns `null` unless `allowBareCode` is enabled. |
| <button type="button" class="try-example" @click="demo.selectExample('order')">Order #</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">Door code</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">Two codes</button> | Order numbers, door codes, and conflicting multi-code messages all return `null`. |

## WebOTP domain and expiry {#webotp}

Parses `@github.com #482917` and converts relative expiry into seconds (`600` = 10 minutes). Verify `domain` against your expected origin before autofilling.

<!-- @include: @/.vitepress/snippets/webotp.md -->

## Raw HTML email {#html}

Pass raw HTML directly without rendering a DOM. Hidden elements (`hidden`, `display:none`, `<script>`, `<style>`) are skipped, so `999111` is ignored and `739205` is extracted.

<!-- @include: @/.vitepress/snippets/html.md -->

## Uncertain messages & safe masking {#uncertain}

When context is weak, `analyze()` returns `decision: "uncertain"` instead of guessing. Call `escalation()` to get `maskedText`, where candidates become `⟦C1⟧` and all other digits become `0`, then resolve the chosen label locally.

<!-- @include: @/.vitepress/snippets/review.md -->

[Install an SDK](./getting-started#install) · [API reference](./api)
