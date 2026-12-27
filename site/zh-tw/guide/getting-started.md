<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# 快速入門 {#getting-started}

將應用程式已收到的簡訊、通知或郵件內容傳給 OtpXtract，即可取得能讓使用者確認填入的驗證碼。擷取動作在裝置上同步完成，離線也能使用。應用程式負責提供訊息和決定填入時機。

## 安裝並執行 {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

儲存為 `demo.mjs`，執行 `node demo.mjs`。

</template>

<template #swiftGuide>

在 Xcode 的 **Package Dependencies** 加入上方儲存庫網址，並在應用程式目標中選取 `OtpXtract`。使用 SwiftPM 時，將上方的套件宣告加到 `Package.swift` 的 `dependencies`，再將下方產品加入目標的相依項目。

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

在可執行目標的 `main.swift` 中執行範例。

</template>

<template #pythonGuide>

安裝前，先在虛擬環境執行 `python3 -m pip install -U pip`。將範例儲存為 `demo.py`，執行 `python3 demo.py`。

</template>

<template #kotlinGuide>

儲存為 `demo.kts`，執行 `kotlinc -classpath otpxtract.jar -script demo.kts`。在 Android，將 JAR 放進 `app/libs/`，在應用程式模組 `build.gradle.kts` 的 `dependencies` 中加入 `implementation(files("libs/otpxtract.jar"))`。

</template>

</SdkTabs>

## 處理回傳值 {#result}

範例回傳 `"482910"`。擷取時會移除分隔空格，保留開頭的零。請以字串形式將驗證碼提供給使用者確認。

將輸入換成 `Your order #918273 has shipped.`，訂單編號會被排除，回傳 `null`（Swift 為 `nil`，Python 為 `None`）。此時保留手動輸入。只有 `accept` 會回傳驗證碼。

## 選擇 API {#choose}

| 需求 | 呼叫方式 |
| --- | --- |
| 取得可填入的驗證碼 | `extractCode` / `extract_code` |
| 取得服務名稱、網域或有效秒數 | `extract` |
| 解析 HTML 郵件原始碼 | `extractHtml` / `extract_html` |
| 查看判斷結果和原因，決定是否需要確認 | `analyze` |

[試用範例](./examples)，或查閱 [API 參考](./api) 了解選項與回傳型別。

## 適用情境 {#integration}

瀏覽器擴充功能或 Worker 只處理純文字時，可從 `otpxtract/code` 匯入 `extractCode`，gzip 後為 27.0 KiB。收件匣還要解析 HTML 郵件時，請用完整的 `otpxtract`，gzip 後為 36.4 KiB。兩個入口都已內建模型，首次呼叫即可離線執行。

Swift、Kotlin 和 Python 也使用相同模型。開發跨平台應用程式時，統一 SDK 版本和選項，就能使用同一組簡訊和郵件來測試各平台的判斷。[查看準確度和延遲](../benchmark)。
