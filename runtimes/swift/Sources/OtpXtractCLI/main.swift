import Foundation
import OtpXtract

struct CliTask: Decodable {
    let text: String
    let format: String?
    let allowBareCode: Bool?
    let alphanumeric: Bool?
}

func analysisToJsonObject(_ a: Analysis) -> [String: Any] {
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

let args = CommandLine.arguments
let isJsonl = args.contains("--jsonl")
let isBench = args.contains("--bench")
let ext = OTPX.shared

if isBench {
    // Microbenchmark cold-cache latency in microseconds
    let samples = [
        "【中国移动】您的认证码是０１４２７５，5分钟内有效，请勿泄露。",
        "Your GitHub verification code is 482917. Expires in 10 minutes.",
        "Order #918265. Your bank OTP is 014275. Ref: 4242.",
        "Building lobby door code is 1389 for deliveries today.",
        "Your verification code is A7K9M2. Valid for 5 minutes.",
        "Verification code for your card ending in 4321: 904812.",
    ]
    for s in samples { _ = ext.analyze(s) }
    var times: [Double] = []
    times.reserveCapacity(6000)
    for _ in 0..<1000 {
        for s in samples {
            let t0 = DispatchTime.now().uptimeNanoseconds
            _ = ext.analyze(s)
            let dt = DispatchTime.now().uptimeNanoseconds - t0
            times.append(Double(dt) / 1000.0)
        }
    }
    times.sort()
    let p50 = times[times.count / 2]
    let p95 = times[Int(Double(times.count) * 0.95)]
    let p99 = times[Int(Double(times.count) * 0.99)]
    print(String(format: "swift_latency_us: p50=%.2f p95=%.2f p99=%.2f", p50, p95, p99))
    exit(0)
}

if isJsonl {
    let decoder = JSONDecoder()
    while let line = readLine() {
        let trimmed = line.trimmingCharacters(in: .whitespacesAndNewlines)
        if trimmed.isEmpty { continue }
        guard let data = trimmed.data(using: .utf8),
              let task = try? decoder.decode(CliTask.self, from: data) else {
            fputs("Invalid JSON input\n", stderr)
            exit(1)
        }
        let fmt: InputFormat = task.format == "html" ? .html : (task.format == "auto" ? .auto : .text)
        let opts = Options(allowBareCode: task.allowBareCode ?? false, alphanumeric: task.alphanumeric, format: fmt)
        let a = ext.analyze(task.text, options: opts)
        let obj = analysisToJsonObject(a)
        let out = try JSONSerialization.data(withJSONObject: obj, options: [.withoutEscapingSlashes])
        print(String(decoding: out, as: UTF8.self))
    }
} else {
    let input = args.dropFirst().first(where: { !$0.hasPrefix("--") }) ?? ""
    let a = ext.analyze(input, options: Options(format: args.contains("--html") ? .html : .text))
    let out = try JSONSerialization.data(withJSONObject: analysisToJsonObject(a), options: [.prettyPrinted, .withoutEscapingSlashes])
    print(String(decoding: out, as: UTF8.self))
}
