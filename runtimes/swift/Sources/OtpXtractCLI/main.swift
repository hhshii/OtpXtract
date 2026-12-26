import Foundation
#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#endif
import OtpXtract

private struct CliTask: Decodable {
    let text: String
    let format: String?
    let allowBareCode: Bool?
    let alphanumeric: Bool?
    let maxLength: Int?
}

private struct BenchRow: Decodable {
    let message: String
}

private func analysisToJsonObject(_ a: Analysis) -> [String: Any] {
    let spanVal: Any = a.result.map { [$0.span.start, $0.span.end] } ?? NSNull()
    let cands: [[String: Any]] = a.candidates.map { c in
        [
            "code": c.code,
            "span": [c.span.start, c.span.end],
            "alpha": c.isAlphanumeric,
            "logit": Int(c.logit),
            "vetoes": Int(c.vetoes),
            "features": c.features.map { Int($0) },
        ]
    }
    return [
        "decision": a.decision.rawValue,
        "code": a.result?.code ?? NSNull(),
        "rawCode": a.result?.rawCode ?? NSNull(),
        "span": spanVal,
        "provider": a.result?.provider ?? NSNull(),
        "domain": a.result?.domain ?? NSNull(),
        "expiresIn": a.result?.expiresIn ?? NSNull(),
        "intent": a.result?.intent ?? NSNull(),
        "bestGuess": a.bestGuess ?? NSNull(),
        "candidates": cands,
    ]
}

private func writeStderr(_ msg: String) {
    FileHandle.standardError.write(Data(msg.utf8))
}

private func nowNanos() -> UInt64 {
    var ts = timespec()
    clock_gettime(CLOCK_MONOTONIC, &ts)
    return UInt64(ts.tv_sec) &* 1_000_000_000 &+ UInt64(ts.tv_nsec)
}

private func fmt2(_ v: Double) -> String {
    let scaled = Int64((v * 100.0).rounded())
    let whole = scaled / 100
    let frac = abs(scaled % 100)
    return frac < 10 ? "\(whole).0\(frac)" : "\(whole).\(frac)"
}

private func loadBenchSamples(args: [String]) -> [String] {
    if let idx = args.firstIndex(of: "--bench-file"), idx + 1 < args.count,
       let raw = try? String(contentsOfFile: args[idx + 1], encoding: .utf8) {
        let dec = JSONDecoder()
        let loaded: [String] = raw.split(separator: "\n").compactMap { line in
            guard let d = line.data(using: .utf8), let r = try? dec.decode(BenchRow.self, from: d) else { return nil }
            return r.message
        }
        if !loaded.isEmpty { return loaded }
    }
    return [
        "【中国移动】您的认证码是０１４２７５，5分钟内有效，请勿泄露。",
        "Your GitHub verification code is 482917. Expires in 10 minutes.",
        "Order #918265. Your bank OTP is 014275. Ref: 4242.",
        "Building lobby door code is 1389 for deliveries today.",
        "Your verification code is A7K9M2. Valid for 5 minutes.",
        "Verification code for your card ending in 4321: 904812.",
    ]
}

private func percentile(_ sorted: [Double], _ p: Double) -> Double {
    guard !sorted.isEmpty else { return 0.0 }
    let idx = max(0, min(sorted.count - 1, Int(Double(sorted.count) * p)))
    return sorted[idx]
}

private func runBench(args: [String], ext: Extractor) {
    let samples = loadBenchSamples(args: args)
    let noAlpha = args.contains("--no-alpha")
    let opts = Options(alphanumeric: noAlpha ? false : nil)
    for _ in 0..<5 {
        for s in samples {
            _ = ext.analyze(s, options: opts)
            _ = ext.extractCode(s, options: opts)
        }
    }
    let reps = samples.count > 200 ? 10 : 1000
    let total = samples.count * reps
    var tCode: [Double] = []
    var tAna: [Double] = []
    tCode.reserveCapacity(total)
    tAna.reserveCapacity(total)
    for _ in 0..<reps {
        for s in samples {
            let t0 = nowNanos()
            _ = ext.extractCode(s, options: opts)
            let t1 = nowNanos()
            _ = ext.analyze(s, options: opts)
            let t2 = nowNanos()
            let dCode = t1 >= t0 ? (t1 - t0) : 0
            let dAna = t2 >= t1 ? (t2 - t1) : 0
            tCode.append(Double(dCode) / 1000.0)
            tAna.append(Double(dAna) / 1000.0)
        }
    }
    tCode.sort()
    tAna.sort()
    print(
        "swift_extractCode_us: p50=\(fmt2(percentile(tCode, 0.50))) p95=\(fmt2(percentile(tCode, 0.95))) p99=\(fmt2(percentile(tCode, 0.99)))" +
        " | swift_analyze_us: p50=\(fmt2(percentile(tAna, 0.50))) p95=\(fmt2(percentile(tAna, 0.95))) p99=\(fmt2(percentile(tAna, 0.99)))"
    )
}

private func runCLI() throws {
    let args = CommandLine.arguments
    let ext = OTPX.shared

    if args.contains("--bench") {
        runBench(args: args, ext: ext)
        return
    }

    if args.contains("--jsonl") {
        let decoder = JSONDecoder()
        while let line = readLine() {
            let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
            if trimmed.isEmpty { continue }
            guard let data = trimmed.data(using: .utf8),
                  let task = try? decoder.decode(CliTask.self, from: data) else {
                writeStderr("Invalid JSON input\n")
                exit(1)
            }
            let fmt: InputFormat = task.format == "html" ? .html : (task.format == "auto" ? .auto : .text)
            let opts = Options(allowBareCode: task.allowBareCode ?? false, alphanumeric: task.alphanumeric, maxLength: task.maxLength, format: fmt)
            let a = ext.analyze(task.text, options: opts)
            let obj = analysisToJsonObject(a)
            let out = try JSONSerialization.data(withJSONObject: obj, options: [.withoutEscapingSlashes])
            print(String(decoding: out, as: UTF8.self))
        }
        return
    }

    let input = args.dropFirst().first(where: { !$0.hasPrefix("--") }) ?? ""
    let a = ext.analyze(input, options: Options(format: args.contains("--html") ? .html : .text))
    let out = try JSONSerialization.data(withJSONObject: analysisToJsonObject(a), options: [.prettyPrinted, .withoutEscapingSlashes])
    print(String(decoding: out, as: UTF8.self))
}

do {
    try runCLI()
} catch {
    writeStderr("Error: \(error)\n")
    exit(1)
}
