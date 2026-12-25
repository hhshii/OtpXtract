# 实测跑分

下面第一组数据直接读取自 `benchmark/reports/latest.json`（由 `python3 benchmark/run.py` 生成，测试模板与训练集完全隔离），第二组是拉取 7 个开源 OTP 项目的自家测试集做的跨库交叉测试。

<ClientOnly>
  <BenchmarkView lang="zh" />
</ClientOnly>

## 本地复现

```bash
# 1. 安装可选的 npm 对比基线，构建 TS 和 Swift 运行时
cd benchmark && bun install && cd ..
cd runtimes/typescript && bun run build && cd ../..
swift build -c release

# 2. 跑全量评测
python3 benchmark/run.py

# 3. 跑发版精度、体积与延迟门禁
python3 benchmark/check_gates.py

# 4. 跑四端逐位一致性与 2,000 条差分模糊测试
python3 conformance/verify.py --name ts-node --cmd "node runtimes/typescript/dist/cli.js --jsonl" --fuzz 2000
python3 conformance/verify.py --name swift   --cmd ".build/release/otpxtract-cli --jsonl" --fuzz 2000
```
