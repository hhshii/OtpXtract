<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# 시작하기 {#getting-started}

앱에서 받은 문자, 알림 또는 이메일 본문을 OtpXtract에 전달하면 자동 완성에 사용할 인증 코드를 얻을 수 있습니다. 기기에서 동기적으로 처리하므로 오프라인에서도 작동합니다. 입력 시점은 앱이 결정합니다.

## 설치 및 실행 {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

`demo.mjs`로 저장하고 `node demo.mjs`를 실행하세요.

</template>

<template #swiftGuide>

Xcode의 **Package Dependencies**에 위 저장소 URL을 추가하고 앱 대상에 `OtpXtract`를 연결합니다. SwiftPM에서는 위 선언을 `Package.swift`의 `dependencies`에, 아래 제품을 대상의 의존성 목록에 추가합니다.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

실행 대상의 `main.swift`에서 예제를 실행하세요.

</template>

<template #pythonGuide>

설치 전에 가상 환경에서 `python3 -m pip install -U pip`를 실행합니다. 예제를 `demo.py`로 저장하고 `python3 demo.py`를 실행하세요.

</template>

<template #kotlinGuide>

`demo.kts`로 저장하고 `kotlinc -classpath otpxtract.jar -script demo.kts`를 실행합니다. Android에서는 JAR를 `app/libs/`에 넣고 앱의 `build.gradle.kts`에서 `dependencies`에 `implementation(files("libs/otpxtract.jar"))`를 추가합니다.

</template>

</SdkTabs>

## 반환값 처리 {#result}

결과는 `"482910"`입니다. 구분용 공백은 사라지고 앞자리의 0은 유지됩니다. 사용자에게 코드를 제안할 때 문자열 그대로 전달하세요.

`Your order #918273 has shipped.`의 주문 번호는 제외되므로 `null`(Swift는 `nil`, Python은 `None`)을 반환합니다. 사용자가 직접 입력할 수 있도록 하세요. `accept`일 때만 코드를 반환합니다.

## API 선택 {#choose}

| 목적 | 호출 방법 |
| --- | --- |
| 자동 완성용 인증 코드 추출 | `extractCode` / `extract_code` |
| 서비스, 도메인 또는 유효 시간(초) 확인 | `extract` |
| HTML 이메일 원문 처리 | `extractHtml` / `extract_html` |
| 판정과 사유 확인 | `analyze` |

[예제](./examples)를 실행하거나 [API 문서](./api)에서 옵션과 반환 형식을 확인하세요.

## 용도에 맞게 선택하기 {#integration}

브라우저 확장 프로그램이나 Worker에서 일반 텍스트만 처리한다면 `otpxtract/code`에서 `extractCode`를 가져오세요(gzip 27.0 KiB). HTML 이메일도 처리하는 수신함이라면 `otpxtract`를 사용하세요(gzip 36.4 KiB). 두 패키지 모두 모델을 내장해 첫 호출부터 오프라인으로 작동합니다.

Swift, Kotlin, Python도 같은 모델을 사용합니다. 버전과 옵션을 맞추면 동일한 테스트 메시지로 여러 플랫폼의 판정 결과를 확인할 수 있습니다. [정확도와 지연 시간 비교](../benchmark).
