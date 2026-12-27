<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# 快速上手 {#getting-started}

把应用已收到的短信、通知或邮件正文传给 OtpXtract，就能得到可供用户确认填入的验证码。提取过程在本地同步完成，离线也能用。消息由你的应用提供，何时填入由你决定。

## 安装并运行 {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

保存为 `demo.mjs`，运行 `node demo.mjs`。

</template>

<template #swiftGuide>

在 Xcode 的 **Package Dependencies** 中添加上方仓库地址，给应用目标勾选 `OtpXtract`。使用 SwiftPM 时，把上面的包声明加入 `Package.swift` 的 `dependencies`，再将下面的产品加入目标的依赖列表。

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

在可执行目标的 `main.swift` 中运行示例。

</template>

<template #pythonGuide>

安装前，先在虚拟环境里运行 `python3 -m pip install -U pip`。把示例保存为 `demo.py`，运行 `python3 demo.py`。

</template>

<template #kotlinGuide>

保存为 `demo.kts`，运行 `kotlinc -classpath otpxtract.jar -script demo.kts`。在 Android 中，将 JAR 放入 `app/libs/`，在应用模块 `build.gradle.kts` 的 `dependencies` 中添加 `implementation(files("libs/otpxtract.jar"))`。

</template>

</SdkTabs>

## 处理返回值 {#result}

示例返回 `"482910"`。提取器会去掉分隔空格，保留开头的零。把结果作为字符串交给用户确认，就能保留完整的验证码。

把输入换成 `Your order #918273 has shipped.`，订单号会被排除，返回 `null`（Swift 为 `nil`，Python 为 `None`）。此时保留手动输入。只有 `accept` 才会返回验证码。

## 选用哪个接口 {#choose}

| 需要什么 | 调用方式 |
| --- | --- |
| 只取验证码，用于填充 | `extractCode` / `extract_code` |
| 同时获取服务商、域名或有效期（秒） | `extract` |
| 直接解析 HTML 邮件源码 | `extractHtml` / `extract_html` |
| 查看判断结果和原因，决定是否需要人工确认 | `analyze` |

[试用不同消息](./examples)，或查阅 [API 参考](./api) 了解选项和返回类型。

## 适用场景 {#integration}

浏览器扩展或 Worker 只处理纯文本时，可以从 `otpxtract/code` 导入 `extractCode`，gzip 后为 27.0 KiB。收件箱还要解析 HTML 邮件时，使用完整的 `otpxtract`，gzip 后为 36.4 KiB。两个入口都已内置模型，首次调用即可离线运行。

Swift、Kotlin 和 Python 也使用同一份模型。做跨平台应用时，统一 SDK 版本和选项，就能复用同一组短信和邮件来测试各端的判定。[查看准确性和延迟数据](../benchmark)。
