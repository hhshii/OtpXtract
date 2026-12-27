<SdkTabs example>

<template #typescript>

```ts
import { extractHtml } from "otpxtract";

const html = "<p hidden>999111</p>\n" +
  "<p>Verification code: <b>739205</b></p>";
console.log(extractHtml(html)?.code); // "739205"
```

</template>

<template #swift>

```swift
import OtpXtract

let html = "<p hidden>999111</p>\n" +
    "<p>Verification code: <b>739205</b></p>"
print(OTPX.extractHtml(html)?.code ?? "") // "739205"
```

</template>

<template #python>

```python
from otpxtract import extract_html

html = ("<p hidden>999111</p>\n"
        "<p>Verification code: <b>739205</b></p>")
otp = extract_html(html)
if otp:
    print(otp.code)  # "739205"
```

</template>

<template #kotlin>

```kotlin
import dev.otpxtract.OtpXtract

val html = "<p hidden>999111</p>\n" +
    "<p>Verification code: <b>739205</b></p>"
println(OtpXtract.extractHtml(html)?.code) // "739205"
```

</template>

</SdkTabs>
