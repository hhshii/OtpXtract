<template #typescript>

```sh
npm install otpxtract
```

```ts
import { extractCode } from "otpxtract";

const code = extractCode("Your code is 482 910.");
console.log(code); // "482910"
```

</template>

<template #swift>

```swift
import OtpXtract

let code = OTPX.extractCode("Your code is 482 910.")
print(code ?? "") // "482910"
```

</template>

<template #python>

```sh
pip install ./runtimes/python
```

```python
from otpxtract import extract_code

code = extract_code("Your code is 482 910.")
print(code)  # "482910"
```

</template>

<template #kotlin>

```kotlin
// settings.gradle.kts
includeBuild("otpxtract")
```

```kotlin
// build.gradle.kts
dependencies {
    implementation("dev.otpxtract:otpxtract")
}
```

```kotlin
import dev.otpxtract.OtpXtract

fun main() {
    val code = OtpXtract.extractCode("Your code is 482 910.")
    println(code) // "482910"
}
```

</template>
