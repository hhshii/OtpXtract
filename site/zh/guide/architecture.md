# 实现原理与 `.otpx` 格式

每一条输入都会按顺序走完这四步，整条主链路没有正则、也没有浮点比较：

```text
原始输入 ──► 1. Canon ──► 2. Scan ──► 3. Score ──► 4. Decide
           (1 -> 0/1)    (无正则)     (u8 + GBDT)  (i32 logit)
```

## 为什么不用正则、不调系统 Unicode、决策全用整数？

- **耗时稳定可预期**：各语言的正则方言本来就不统一（ICU `NSRegularExpression`、JS RegExp、Python `re` 行为都有差异），遇到畸形 HTML 邮件还容易回溯卡死。候选扫描、WebOTP 行解析和 HTML 分词全部手写单遍状态机，线性扫完。
- **跨系统不跑偏**：不同运行环境的 Unicode 版本不一样（比如 Python 3.9 是 13.0，iOS 是 15.x），直接调系统的 `.lowercased()` 或 `isNumber` 迟早会在边缘语种上分叉。把 Unicode 15.1 字符类、宽度、68 段 `Nd` 数字块和无状态 1→0/1 去变音折叠表直接封进 `model.otpx`，四端就永远按同一套表做事。
- **全整数判分不丢精度**：决策树只关心大小顺序。把距离映射到 `u8` 紧密度（`0..255`），叶子量化成 `i16` Q10（`logit × 1024`），最后用 `i32` 累加并比阈值，彻底绕开各端浮点误差。

## `.otpx` 二进制格式（约 12.3 KB gzip / 21.5 KB 原始）

采用类似 PNG 的小端序分块结构，带 IEEE CRC-32 校验。块名首字母大写代表必需块，小写代表老版本可以直接跳过的附加块：

| 块名 | 必需 | 内容 |
| :--- | :--- | :--- |
| `CANN` | 是 | Delta + ULEB128/SLEB128 编码的 Unicode 15.1 字符类、宽度、丢弃区间、68 段 `Nd` 起点和折叠表（约 1.5 KB gz）。 |
| `LEXI` | 是 | 预先做好 Canon、全局按 UTF-8 排序并前缀压缩的 19 类词条（1,591 条，约 9.1 KB gz），加载时约 1 ms 现建 CSR AC 自动机。 |
| `FEAT` | 是 | 特征契约（`featureCount = 48`、同子句和跨子句窗口宽度）。 |
| `TREE` | 是 | 每节点 3 字节的前序单调约束整数 GBDT（72 棵树，内部节点 `featIdx + thr + rightU8`，叶节点 `0xFF + i16`）。 |
| `DECI` | 是 | 留出集直接标定出的整数 Q10 阈值（`accept`、`acceptAlpha`、`conflict`、`floor`、`minMargin`）。 |
| `meta` | 否 | 可选的 UTF-8 JSON 溯源信息（数据集哈希、树数、词条数）。 |

完整规范见仓库内的 [spec/SPEC.md](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) 和 [spec/FORMAT.md](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md)。
