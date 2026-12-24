# 公开基准测试

以下全部数据均由 `python3 benchmark/run.py` 实时跑出并直接渲染自 `benchmark/reports/latest.json`，保证与训练集 **0 重叠** 且严格遵循 RFC 2606 脱敏域名规范。

<ClientOnly>
  <BenchmarkView lang="zh" />
</ClientOnly>

## 本地一键复现

```bash
# 1. 运行全量评测（OtpXtract vs 正则基线，覆盖 3,680+ 条样本）
python3 benchmark/run.py

# 2. 运行发版级质量门禁检查
python3 benchmark/check_gates.py

# 3. 验证四端逐位一致与差分模糊测试
python3 conformance/verify.py --name ts-node --cmd "node runtimes/typescript/dist/cli.js --jsonl" --fuzz 2000
python3 conformance/verify.py --name swift   --cmd ".build/release/otpxtract-cli --jsonl" --fuzz 2000
```
