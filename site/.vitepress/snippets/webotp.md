<SdkTabs example>

<template #typescript>

```ts
import { extract } from "otpxtract";

const msg = "Your GitHub verification code is 482917. " +
  "Valid for 10 minutes.\n@github.com #482917";
const otp = extract(msg);
console.log(otp?.code, otp?.domain, otp?.expiresIn);
// 482917 github.com 600
```

</template>

<template #swift>

```swift
import OtpXtract

let msg = "Your GitHub verification code is 482917. " +
    "Valid for 10 minutes.\n@github.com #482917"
if let otp = OTPX.extract(msg) {
    print(otp.code, otp.domain ?? "", otp.expiresIn ?? 0)
}
// 482917 github.com 600
```

</template>

<template #python>

```python
from otpxtract import extract

msg = ("Your GitHub verification code is 482917. "
       "Valid for 10 minutes.\n@github.com #482917")
otp = extract(msg)
if otp:
    print(otp.code, otp.domain, otp.expires_in)
# 482917 github.com 600
```

</template>

<template #kotlin>

```kotlin
import dev.otpxtract.OtpXtract

val msg = "Your GitHub verification code is 482917. " +
    "Valid for 10 minutes.\n@github.com #482917"
OtpXtract.extract(msg)?.let {
    println("${it.code} ${it.domain} ${it.expiresIn}")
}
// 482917 github.com 600
```

</template>

</SdkTabs>
