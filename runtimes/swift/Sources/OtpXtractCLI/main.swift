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
    // Microbenchmark warm-cache latency in microseconds (analyze + extractCode)
    let samples: [String]
    if let idx = args.firstIndex(of: "--bench-file"), idx + 1 < args.count,
       let raw = try? String(contentsOfFile: args[idx + 1], encoding: .utf8) {
        let dec = JSONDecoder()
        struct Row: Decodable { let message: String }
        samples = raw.split(separator: "\n").compactMap { line in
            guard let d = line.data(using: .utf8), let r = try? dec.decode(Row.self, from: d) else { return nil }
            return r.message
        }
    } else {
        samples = [
            "【中国移动】您的认证码是０１４２７５，5分钟内有效，请勿泄露。",
            "Your GitHub verification code is 482917. Expires in 10 minutes.",
            "Order #918265. Your bank OTP is 014275. Ref: 4242.",
            "Building lobby door code is 1389 for deliveries today.",
            "Your verification code is A7K9M2. Valid for 5 minutes.",
            "Verification code for your card ending in 4321: 904812.",
        ]
    }
    let noAlpha = args.contains("--no-alpha")
    let opts = Options(alphanumeric: noAlpha ? false : nil)
    for _ in 0..<5 { for s in samples { _ = ext.analyze(s, options: opts); _ = ext.extractCode(s, options: opts) } }
    let reps = samples.count > 200 ? 10 : 1000
    var tAna: [Double] = []; tAna.reserveCapacity(samples.count * reps)
    var tCode: [Double] = []; tCode.reserveCapacity(samples.count * reps)
    for _ in 0..<reps {
        for s in samples {
            let t0 = DispatchTime.now().uptimeNanoseconds
            _ = ext.extractCode(s, options: opts)
            let t1 = DispatchTime.now().uptimeNanoseconds
            _ = ext.analyze(s, options: opts)
            let t2 = DispatchTime.now().uptimeNanoseconds
            let dCode = t1 >= t0 ? (t1 - t0) : 0
            let dAna = t2 >= t1 ? (t2 - t1) : 0
            tCode.append(Double(dCode) / 1000.0)
            tAna.append(Double(dAna) / 1000.0)
        }
    }
    tCode.sort(); tAna.sort()
    print(String(
        format: "swift_extractCode_us: p50=%.2f p95=%.2f p99=%.2f | swift_analyze_us: p50=%.2f p95=%.2f p99=%.2f",
        tCode[tCode.count / 2], tCode[Int(Double(tCode.count) * 0.95)], tCode[Int(Double(tCode.count) * 0.99)],
        tAna[tAna.count / 2], tAna[Int(Double(tAna.count) * 0.95)], tAna[Int(Double(tAna.count) * 0.99)]
    ))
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
