<!-- @include: @/.vitepress/snippets/examples.md -->

# Examples {#examples}

Choose a scenario or a sample in one of 30 languages and scripts. Edit the message to run the TypeScript SDK locally. Open **Analysis** for the result, reasons and candidate scores.

<OtpPlayground ref="demo" :samples="samples" detailed />

## What to try {#cases}

| Example | Expected behavior |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">Card ending</button> | Skips `4321` and returns `904812`. |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">Letters and digits</button> | `4F8B-2C1A` becomes `4F8B2C1A`. Disable letters and digits to compare. |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">Arabic digits</button> | `٠٥١٧٣٢` becomes `051732`, including the leading zero. |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">Bare digits</button> | `482910` alone returns `null` until you enable bare digits. |
| <button type="button" class="try-example" @click="demo.selectExample('order')">Order number</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">Door code</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">Two codes</button> | An order number, a door code and two competing codes each return `null`. |

## Read the domain and expiry {#webotp}

The last line binds the code to `github.com`. The duration `600` is in seconds. Compare the domain with the one your app expects before offering the code.

<!-- @include: @/.vitepress/snippets/webotp.md -->

## Extract from HTML email {#html}

Pass the source directly. The parser skips the hidden `999111` and finds the visible `739205`, without rendering the email.

<!-- @include: @/.vitepress/snippets/html.md -->

## Handle an uncertain message {#uncertain}

This message has a candidate but too little context for autofill. `analyze` returns `uncertain`. Ask the user to confirm. The optional masked text substitutes `⟦C1⟧` for the candidate and zeroes other decimal digits.

<!-- @include: @/.vitepress/snippets/review.md -->

[Install the SDK](./getting-started#install) · [Review options and return values](./api)
