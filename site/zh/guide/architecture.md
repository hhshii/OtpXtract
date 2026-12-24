# 架构设计与 `.otpx` 二进制格式

OtpXtract 采用 **规范优先、数据驱动、全整数决策** 架构：

```text
原始输入 ──► 1. Canon ──► 2. Scan ──► 3. Score ──► 4. Decide
           (1 -> 0/1)    (零正则)    (u8 + GBDT)  (i32 Logit)
```

## 为什么坚持「零正则 + 零平台 Unicode + 全整数」？

- **严格线性时间，杜绝 ReDoS**：彻底废弃跨语言方言不兼容的复杂正则（ICU `NSRegularExpression` vs JS RegExp vs Python `re`），候选扫描、WebOTP 行解析和 HTML 分词全部手写状态机完成。
- **跨语言零偏差**：不同操作系统的 Unicode 版本并不相同（如 Python 3.9 内置 Unicode 13.0，iOS ICU 为 15.x）。OtpXtract 将 Unicode 15.1 字符类、宽度、68 段 `Nd` 十进制数字与无状态 1→0/1 去变音折叠表直接固化在 `model.otpx` 中，各运行时不调用任何平台 Unicode API。
- **整数特征与整数 logit**：决策树对单调变换不敏感，将距离衰减替换为带宽度权重的 `u8` 紧密度（`0..255`），叶节点量化为 `i16` Q10（`logit × 1024`），累加与阈值判定全在 `i32` 域完成，四端实现**零容差逐位一致**。

## `.otpx` 分块格式（~16.3 KB gzip）

采用 PNG 风格小端序分块布局与 IEEE CRC-32 校验（首字母大写为必需块、小写为可跳过附加块）：

| 块标识 | 属性 | 内容 |
| :--- | :--- | :--- |
| `CANN` | 必需 | Unicode 15.1 字符类/宽度区间、丢弃范围、68 段 `Nd` 起点、线性/单点折叠表。 |
| `LEXI` | 必需 | **已 Canon**、全局 UTF-8 排序并前缀压缩的 19 类词条原文（~10 KB gz，运行时加载时 1 ms 内现建 CSR AC 自动机）。 |
| `FEAT` | 必需 | 特征契约（`featureCount = 48`、同子句/跨子句窗口宽度）。 |
| `TREE` | 必需 | 前序数组布局的单调约束整数 GBDT（内部节点 4B，叶节点 2B `i16`）。 |
| `DECI` | 必需 | 留出集直接标定的整数 Q10 阈值（`accept`、`acceptAlpha`、`conflict`、`floor`、`minMargin`）。 |
| `meta` | 附加 | 可选 UTF-8 JSON 溯源信息（数据集哈希、树数、词条数）。 |
