<SdkTabs example>

<template #typescript>

```ts
import { analyze } from "otpxtract";

const notice = "Login security check. Check 847291. Valid for 5 minutes.";
const check = analyze(notice);
console.log(check.decision); // "uncertain"
if (check.decision === "uncertain") {
  console.log(check.escalation()?.maskedText);
}
```

</template>

<template #swift>

```swift
import OtpXtract

let notice = "Login security check. Check 847291. Valid for 5 minutes."
let check = OTPX.analyze(notice)
print(check.decision.rawValue) // "uncertain"
if check.decision == .uncertain, let review = check.escalation() {
    print(review.maskedText)
}
```

</template>

<template #python>

```python
from otpxtract import analyze

notice = "Login security check. Check 847291. Valid for 5 minutes."
check = analyze(notice)
print(check.decision)  # "uncertain"
if check.decision == "uncertain":
    review = check.escalation()
    if review:
        print(review.masked_text)
```

</template>

<template #kotlin>

```kotlin
import dev.otpxtract.Decision
import dev.otpxtract.OtpXtract

val notice = "Login security check. Check 847291. Valid for 5 minutes."
val check = OtpXtract.analyze(notice)
println(check.decision.wireName) // "uncertain"
if (check.decision == Decision.UNCERTAIN) {
    println(check.escalation()?.maskedText)
}
```

</template>

</SdkTabs>
