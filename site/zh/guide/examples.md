<!-- @include: @/.vitepress/snippets/examples.md -->

# 示例 {#examples}

直接测试短信、HTML 邮件、常见干扰场景或 30 种语言的真实样本。点击消息即可编辑，浏览器内运行的就是实际的 TypeScript SDK。展开**分析详情**可查看候选得分、排除原因和脱敏文本。

<OtpPlayground ref="demo" :samples="samples" detailed />

## 常见边界用例 {#cases}

| 示例 | 预期输出 |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">卡号+验证码</button> | 跳过卡号尾号 `4321`，提取 `904812`。 |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">字母数字</button> | 将 `4F8B-2C1A` 标准化为 `4F8B2C1A`；关闭 `alphanumeric` 后会拒绝提取。 |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">阿拉伯文数字</button> | 将 `٠٥١٧٣٢` 转为 `051732`，保留前导零。 |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">纯数字</button> | 仅输入 `482910` 时默认返回 `null`，开启 `allowBareCode` 后才提取。 |
| <button type="button" class="try-example" @click="demo.selectExample('order')">订单号</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">门禁码</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">双验证码</button> | 订单号、门禁码和互相冲突的多组候选都会直接返回 `null`。 |

## WebOTP 域名与有效期 {#webotp}

自动解析 `@github.com #482917` 绑定域名，并将相对有效期转为秒数（`600` 即 10 分钟）。自动填充前请核对 `domain` 是否匹配目标站点。

<!-- @include: @/.vitepress/snippets/webotp.md -->

## 原始 HTML 邮件 {#html}

直接传入原始 HTML，无需渲染 DOM。解析器会自动忽略隐藏元素（`hidden`、`display:none`、`<script>`、`<style>`），跳过 `999111` 并提取 `739205`。

<!-- @include: @/.vitepress/snippets/html.md -->

## 不确定消息与安全脱敏 {#uncertain}

当上下文不足以确定是否为验证码时，`analyze()` 返回 `decision: "uncertain"` 而不硬猜。调用 `escalation()` 生成 `maskedText`（候选码替换为 `⟦C1⟧`，其他数字全替换为 `0`），确认后再在本地还原明文。

<!-- @include: @/.vitepress/snippets/review.md -->

[安装 SDK](./getting-started#install) · [查阅 API 文档](./api)
