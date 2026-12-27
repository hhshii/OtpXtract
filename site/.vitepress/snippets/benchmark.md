```sh
bun install --cwd benchmark
bun run --cwd runtimes/typescript build
swift build -c release
python3 benchmark/run.py
python3 benchmark/check_gates.py
```
