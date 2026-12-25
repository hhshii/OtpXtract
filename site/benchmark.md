# Public Benchmark

All numbers below are generated directly from `benchmark/reports/latest.json` via `python3 benchmark/run.py` with **zero overlap** against training templates and strict RFC 2606 domain hygiene.

<ClientOnly>
  <BenchmarkView lang="en" />
</ClientOnly>

## Reproduce Locally

```bash
# 1. Install optional external npm comparison baseline & build TS/Swift runtimes
cd benchmark && bun install && cd ..
cd runtimes/typescript && bun run build && cd ../..
swift build -c release

# 2. Run full head-to-head benchmark (OtpXtract 4 runtimes vs parse-otp-message & regex baselines)
python3 benchmark/run.py

# 3. Enforce release accuracy, size, and latency gates
python3 benchmark/check_gates.py

# 4. Verify 4-runtime bit-exact conformance & differential fuzzing
python3 conformance/verify.py --name ts-node --cmd "node runtimes/typescript/dist/cli.js --jsonl" --fuzz 2000
python3 conformance/verify.py --name swift   --cmd ".build/release/otpxtract-cli --jsonl" --fuzz 2000
```
