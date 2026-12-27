import Foundation
#if canImport(Darwin)
import Darwin
#elseif canImport(Glibc)
import Glibc
#endif
import OtpXtract

private struct CliTask: Decodable { let text: String; let format: String?; let allowBareCode: Bool?; let alphanumeric: Bool?; let maxLength: Int? }
private struct BenchRow: Decodable { let message: String }

private func analysisToJsonObject(_ a: Analysis) -> [String: Any] {
    [
        "decision": a.decision.rawValue, "code": a.result?.code ?? NSNull(), "rawCode": a.result?.rawCode ?? NSNull(),
        "span": a.result.map { [$0.span.start, $0.span.end] } ?? NSNull(),
        "provider": a.result?.provider ?? NSNull(), "domain": a.result?.domain ?? NSNull(),
        "expiresIn": a.result?.expiresIn ?? NSNull(), "intent": a.result?.intent ?? NSNull(),
        "bestGuess": a.bestGuess ?? NSNull(),
        "candidates": a.candidates.map { c -> [String: Any] in
            ["code": c.code, "span": [c.span.start, c.span.end], "alpha": c.isAlphanumeric,
             "logit": Int(c.logit), "vetoes": Int(c.vetoes), "features": c.features.map(Int.init)]
        },
    ]
}

private func durationMicros(_ d: Duration) -> Double { Double(d.components.seconds) * 1e6 + Double(d.components.attoseconds) / 1e12 }
private func fmt2(_ v: Double) -> String { let s = Int64((v * 100).rounded()); return "\(s / 100).\(abs(s % 100) < 10 ? "0" : "")\(abs(s % 100))" }
private func pct(_ sorted: [Double], _ p: Double) -> Double { sorted.isEmpty ? 0 : sorted[max(0, min(sorted.count - 1, Int(Double(sorted.count) * p)))] }

private func runBench(_ args: [String], _ ext: Extractor) {
    let samples: [String] = {
        if let idx = args.firstIndex(of: "--bench-file"), idx + 1 < args.count,
           let raw = try? String(contentsOfFile: args[idx + 1], encoding: .utf8) {
            let dec = JSONDecoder()
            let loaded = raw.split(separator: "\n").compactMap { l -> String? in
                guard let d = l.data(using: .utf8), let r = try? dec.decode(BenchRow.self, from: d) else { return nil }
                return r.message
            }
            if !loaded.isEmpty { return loaded }
        }
        return ["【中国移动】您的认证码是０１４２７５，5分钟内有效，请勿泄露。", "Your GitHub verification code is 482917. Expires in 10 minutes.", "Building lobby door code is 1389 for deliveries today."]
    }()
    let opts = Options(alphanumeric: args.contains("--no-alpha") ? false : nil)
    for _ in 0..<5 { for s in samples { _ = ext.analyze(s, options: opts); _ = ext.extractCode(s, options: opts) } }
    let reps = samples.count > 200 ? 10 : 1000
    var tCode = [Double](), tAna = [Double]()
    tCode.reserveCapacity(samples.count * reps); tAna.reserveCapacity(samples.count * reps)
    let clock = ContinuousClock()
    for _ in 0..<reps {
        for s in samples {
            let t0 = clock.now; _ = ext.extractCode(s, options: opts)
            let t1 = clock.now; _ = ext.analyze(s, options: opts)
            let t2 = clock.now
            tCode.append(durationMicros(t0.duration(to: t1))); tAna.append(durationMicros(t1.duration(to: t2)))
        }
    }
    tCode.sort(); tAna.sort()
    print("swift_extractCode_us: p50=\(fmt2(pct(tCode, 0.50))) p95=\(fmt2(pct(tCode, 0.95))) p99=\(fmt2(pct(tCode, 0.99))) | swift_analyze_us: p50=\(fmt2(pct(tAna, 0.50))) p95=\(fmt2(pct(tAna, 0.95))) p99=\(fmt2(pct(tAna, 0.99)))")
}

do {
    let args = CommandLine.arguments, ext = OTPX.shared
    if args.contains("--bench") { runBench(args, ext) }
    else if args.contains("--jsonl") {
        let dec = JSONDecoder()
        while let line = readLine() {
            let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
            if trimmed.isEmpty { continue }
            guard let data = trimmed.data(using: .utf8), let t = try? dec.decode(CliTask.self, from: data) else {
                FileHandle.standardError.write(Data("Invalid JSON input\n".utf8)); exit(1)
            }
            let fmt: InputFormat = t.format == "html" ? .html : (t.format == "auto" ? .auto : .text)
            let a = ext.analyze(t.text, options: Options(allowBareCode: t.allowBareCode ?? false, alphanumeric: t.alphanumeric, maxLength: t.maxLength, format: fmt))
            print(String(decoding: try JSONSerialization.data(withJSONObject: analysisToJsonObject(a), options: [.withoutEscapingSlashes]), as: UTF8.self))
        }
    } else {
        let input = args.dropFirst().first { !$0.hasPrefix("--") } ?? ""
        let a = ext.analyze(input, options: Options(format: args.contains("--html") ? .html : .text))
        print(String(decoding: try JSONSerialization.data(withJSONObject: analysisToJsonObject(a), options: [.prettyPrinted, .withoutEscapingSlashes]), as: UTF8.self))
    }
} catch {
    FileHandle.standardError.write(Data("Error: \(error)\n".utf8)); exit(1)
}
