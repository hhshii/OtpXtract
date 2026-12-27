<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# 快速上手 {#getting-started}

把应用已收到的短信、通知或邮件正文传给 OtpXtract，就能得到可供用户确认填入的验证码。提取过程在本地同步完成，离线也能用。消息由你的应用提供，何时填入由你决定。

## 安装并运行 {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

浏览器项目把示例放进 Vite 或 webpack 的入口文件。Node.js 项目将示例保存为 `demo.mjs`，运行 `node demo.mjs`。

</template>

<template #swiftGuide>

也可以将源码解压到 `Package.swift` 旁的 `OtpXtract` 目录。在包的 `dependencies` 中加入 `.package(path: "OtpXtract")`，再将以下产品加入目标依赖。

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

在可执行目标的 `main.swift` 中运行示例。

</template>

<template #pythonGuide>

将示例保存为 `demo.py`，运行 `python demo.py`。

</template>

<template #kotlinGuide>

将 `includeBuild` 放在项目根目录的设置文件中，把 `implementation` 加到应用模块的依赖里。同步 Gradle 后，在 JVM 项目中运行 `Main.kt`，或在 Android 应用中调用 `extractCode`。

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

浏览器扩展或 Worker 只处理纯文本时，从 `otpxtract/code` 导入 `extractCode`。需要解析 HTML 邮件或读取附加信息时，从 `otpxtract` 导入。两个入口都内置了模型，首次调用即可离线运行。

Swift、Kotlin 和 Python 也使用同一份模型。做跨平台应用时，统一 SDK 版本和选项，就能复用同一组短信和邮件来测试各端的判定。[查看准确性和延迟数据](../benchmark)。
