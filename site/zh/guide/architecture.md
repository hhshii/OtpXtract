# 工作原理 {#architecture}

一条支付短信可能同时包含银行卡尾号、验证码和有效期。OtpXtract 结合每组数字前后的文字，判断哪组适合填入。四个 SDK 内置同一份模型，离线即可运行。

## 从消息到判定 {#pipeline}

1. **整理输入。** 流式解析 HTML，跳过脚本、样式和隐藏内容，保留加粗等排版线索。内置的 Unicode 15.1 表将 68 个十进制数字区段映射为 ASCII 数字，同时记录原文位置。
2. **寻找候选。** 扫描器识别分组数字和字母数字混合码，Aho–Corasick 自动机一次匹配「验证码」「订单」等上下文。结构规则排除网址、日期和订单编号中的数字。
3. **给上下文打分。** 72 棵决策树读取 48 个整数特征，用 Q10 定点分数比较候选。四端共用字符表和整数阈值，避免不同系统 Unicode 版本引入差异。
4. **决定是否返回。** 引擎核对 WebOTP 绑定、分数阈值和候选间的分差。两组强候选冲突时，可以直接拒绝整条消息。用 [analyze](./api#analysis) 查看原因。

## `.otpx` 模型 {#model}

内置模型原始大小为 21.7 KiB，gzip 后为 12.6 KiB。文件采用小端序和 CRC-32 校验。`CANN` 保存 Unicode 表，`LEXI` 保存词表，`FEAT` 定义特征，`TREE` 存储决策树，`DECI` 保存阈值。可选的 `meta` 区块记录模型来源。

[运行时规范](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [二进制格式](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [基准测试](../benchmark)
