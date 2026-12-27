<template #typescript>

```sh
npm install https://github.com/hhshii/OtpXtract/releases/download/v__SDK_VERSION__/otpxtract-__SDK_VERSION__.tgz
```

```ts
import { extractCode } from "otpxtract";

const code = extractCode("Your code is 482 910.");
console.log(code); // "482910"
```

</template>

<template #swift>

```swift
.package(url: "https://github.com/hhshii/OtpXtract.git", from: "__SDK_VERSION__")
```

```swift
import OtpXtract

let code = OTPX.extractCode("Your code is 482 910.")
print(code ?? "") // "482910"
```

</template>

<template #python>

```sh
python3 -m pip install "git+https://github.com/hhshii/OtpXtract.git@v__SDK_VERSION__#subdirectory=runtimes/python"
```

```python
from otpxtract import extract_code

code = extract_code("Your code is 482 910.")
print(code)  # "482910"
```

</template>

<template #kotlin>

```sh
git clone --depth 1 --branch v__SDK_VERSION__ https://github.com/hhshii/OtpXtract.git
kotlinc OtpXtract/runtimes/kotlin/src/main/kotlin/dev/otpxtract/*.kt -d otpxtract.jar
```

```kotlin
import dev.otpxtract.OtpXtract

val code = OtpXtract.extractCode("Your code is 482 910.")
println(code) // "482910"
```

</template>
