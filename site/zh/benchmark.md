# 公开基准测试

以下全部数据均由 `python3 benchmark/run.py` 实时跑出并直接渲染自 `benchmark/reports/latest.json`，保证与训练集 **0 重叠** 且严格遵循 RFC 2606 脱敏域名规范。

<ClientOnly>
  <BenchmarkView lang="zh" />
</ClientOnly>

## 本地一键复现

```bash
# 1. 安装外部开源对比基线并构建 TS / Swift 运行时
cd benchmark && bun install && cd ..
cd runtimes/typescript && bun run build && cd ../..
swift build -c release

# 2. 运行全量头对头评测（OtpXtract 四端 vs parse-otp-message 与正则基线）
python3 benchmark/run.py

# 3. 运行发版级精度、体积与延迟门禁检查
python3 benchmark/check_gates.py

# 4. 验证四端逐位一致与差分模糊测试
python3 conformance/verify.py --name ts-node --cmd "node runtimes/typescript/dist/cli.js --jsonl" --fuzz 2000
python3 conformance/verify.py --name swift   --cmd ".build/release/otpxtract-cli --jsonl" --fuzz 2000
```
