# 工作原理 {#architecture}

一条支付短信里往往同时出现卡号尾号、金额、验证码和有效期。OtpXtract 用单遍确定性流水线处理文本——不依赖正则引擎、不依赖系统 Unicode API，也不受跨平台浮点误差影响。

## 处理流水线 {#pipeline}

```text
输入（纯文本 / 原始 HTML）
  │
  ├─ 1. 规范化       流式剥离 HTML（跳过 script/style/隐藏元素，保留加粗等布局信号）
  │                  + 内置 Unicode 15.1 查表（68 种数字体系 -> ASCII）
  │
  ├─ 2. 扫描与排除   识别 4-8 位数字与 5-8 位字母数字候选 + Aho-Corasick 词表匹配
  │                  + 确定性排除规则（网址、电话、日期、金额、订单号、卡号尾号）
  │
  ├─ 3. 打分         提取 48 个整数特征 -> 72 棵单调决策树（GBDT）
  │                  -> Q10 定点整数分数（按 1024 缩放）
  │
  └─ 4. 判定         检查 WebOTP 绑定、接受/不确定阈值、候选分差与多码冲突
                     -> accept | uncertain | reject
```

所有阶段都基于内置查表和整数运算，因此 TypeScript、Swift、Python 和 Kotlin 在任意系统上都能输出完全一致的结果。可通过 [`analyze`](./api#analysis) 查看每个候选的得分与排除标记。

## `.otpx` 二进制模型格式 {#model}

四个 SDK 内置同一份小端序二进制模型（原始 `21.7 KiB`，gzip `12.6 KiB`），内置 CRC-32 完整性校验：

| 区块 | 内容 |
| --- | --- |
| `CANN` | 压缩的 Unicode 15.1 规范化表与 68 种数字映射表 |
| `LEXI` | 30+ 语种正向/负向关键词编译后的 UTF-8 Aho-Corasick 自动机 |
| `FEAT` | 48 个上下文与 HTML 布局整数特征的定义 |
| `TREE` | 量化后的 72 棵单调 GBDT 决策树 |
| `DECI` | Q10 定点判定阈值与候选分差参数 |
| `meta` | 可选的模型构建元数据 |

[运行时规范](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [二进制格式](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [基准测试](../benchmark)
