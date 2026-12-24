# Public Benchmark

All numbers below are generated directly from `benchmark/reports/latest.json` via `python3 benchmark/run.py` with **zero overlap** against training templates and strict RFC 2606 domain hygiene.

<ClientOnly>
  <BenchmarkView lang="en" />
</ClientOnly>

## Reproduce Locally

```bash
# 1. Run full benchmark (OtpXtract vs Regex Baselines across 3,680+ messages)
python3 benchmark/run.py

# 2. Enforce release quality gates
python3 benchmark/check_gates.py

# 3. Verify 4-runtime bit-exact conformance & differential fuzzing
python3 conformance/verify.py --name ts-node --cmd "node runtimes/typescript/dist/cli.js --jsonl" --fuzz 2000
python3 conformance/verify.py --name swift   --cmd ".build/release/otpxtract-cli --jsonl" --fuzz 2000
```
