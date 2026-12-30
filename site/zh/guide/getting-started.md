<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# 快速上手 {#getting-started}

传入短信、通知或 HTML 邮件字符串，同步返回验证码。纯本地内存执行，无网络请求，零外部依赖。

## 安装并运行 {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

支持 Node.js 18+、Bun、Deno、浏览器和 Edge Runtime。Node.js 可保存为 `demo.mjs` 后运行 `node demo.mjs`。

</template>

<template #swiftGuide>

使用本地包时，将源码解压到 `Package.swift` 同级的 `OtpXtract` 目录，在 `dependencies` 中加入 `.package(path: "OtpXtract")`，并将下方产品添加到目标依赖：

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

</template>

<template #pythonGuide>

仅依赖 Python 标准库（3.9+）。保存为 `demo.py` 后运行 `python demo.py`。

</template>

<template #kotlinGuide>

在根目录 `settings.gradle.kts` 添加 `includeBuild`，在模块 `build.gradle.kts` 添加 `implementation` 并同步 Gradle。支持 JVM 17+ 与 Android。

</template>

</SdkTabs>

## 返回值说明 {#result}

`extractCode("Your code is 482 910.")` 返回 `"482910"`。分隔符会自动去除、前导零完整保留——请始终按字符串处理，不要转成整数。

非验证码消息（例如 `Your order #918273 has shipped.`）返回 `null`（Swift 为 `nil`，Python 为 `None`）。只有判定为 `accept` 时才返回验证码。

## 接口选择 {#choose}

| 需求 | 调用 |
| --- | --- |
| 只要验证码字符串 | `extractCode` / `extract_code` |
| 验证码 + 服务商、域名、有效期、用途 | `extract` |
| 直接传入原始 HTML 邮件 | `extractHtml` / `extract_html` |
| 完整三态判定（`accept` / `uncertain` / `reject`）与脱敏 | `analyze` / `analyzeHtml` |

下一步：[在线试用示例](./examples) · [查阅 API 文档](./api)

## 包体积与跨端一致性 {#integration}

仅处理纯文本的 JS 环境（如浏览器扩展、Worker）可从 `otpxtract/code` 导入（gzip 27.0 KiB）。需要 HTML 邮件解析或完整元数据时从 `otpxtract` 导入（gzip 36.4 KiB）。两个入口均内置模型，离线可用。

TypeScript、Swift、Python 和 Kotlin 内置同一份 `.otpx` 模型，相同版本和参数下四端返回结果完全一致。[查看基准测试](../benchmark)。
