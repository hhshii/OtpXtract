<!-- @include: @/.vitepress/snippets/examples.md -->

# 示例 {#examples}

选择常见场景，或从 30 种语言和书写形式的样本中挑一条。点击「编辑」可换成自己的消息。TypeScript SDK 在浏览器本地运行，展开「查看分析结果」可检查返回值、判定原因和候选分数。

<OtpPlayground ref="demo" :samples="samples" detailed />

## 试试这些情况 {#cases}

| 示例 | 预期行为 |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">银行卡尾号</button> | 跳过尾号 `4321`，返回 `904812`。 |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">字母数字混合</button> | 把 `4F8B-2C1A` 还原成 `4F8B2C1A`。取消勾选「允许字母数字混合码」可以对比结果。 |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">阿拉伯文数字</button> | 把 `٠٥١٧٣٢` 转为 `051732`，保留开头的零。 |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">纯数字</button> | 单独输入 `482910` 返回 `null`。勾选「允许纯数字消息」后才会取码。 |
| <button type="button" class="try-example" @click="demo.selectExample('order')">订单号</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">门禁码</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">两组验证码</button> | 订单号、门禁码和两组相互冲突的验证码都会返回 `null`。 |

## 读取域名和有效期 {#webotp}

最后一行把验证码绑定到 `github.com`。返回的 `600` 表示有效期为 600 秒。向用户建议填入前，先核对域名是否与应用预期一致。

<!-- @include: @/.vitepress/snippets/webotp.md -->

## 从 HTML 邮件提取验证码 {#html}

直接传邮件源码。解析器会跳过隐藏的 `999111`，提取正文中的 `739205`，整个过程无需渲染邮件。

<!-- @include: @/.vitepress/snippets/html.md -->

## 处理不确定的消息 {#uncertain}

这条消息包含候选码，但上下文不足，`analyze` 返回 `uncertain`。此时请用户确认。需要复核时可取得脱敏文本，候选码会被替换为 `⟦C1⟧`，其他十进制数字会被替换为零。

<!-- @include: @/.vitepress/snippets/review.md -->

[安装 SDK](./getting-started#install) · [查阅选项与返回值](./api)
