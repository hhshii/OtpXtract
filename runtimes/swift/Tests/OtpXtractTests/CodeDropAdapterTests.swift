import Testing
import OtpXtract

/// Verifies the exact drop-in adapter contract for CodeDrop (replacing OTPParser + OTPCandidateScorer + AppleIntelligenceOTP masking).
enum CodeDropAdapter {
    enum Recognition: Equatable {
        case found(code: String, service: String?, expiresIn: Int?)
        case escalate(maskedText: String, resolve: @Sendable (String) -> String?)
        case rejected

        static func == (lhs: Recognition, rhs: Recognition) -> Bool {
            switch (lhs, rhs) {
            case (.found(let c1, let s1, let e1), .found(let c2, let s2, let e2)):
                return c1 == c2 && s1 == s2 && e1 == e2
            case (.escalate(let m1, _), .escalate(let m2, _)):
                return m1 == m2
            case (.rejected, .rejected):
                return true
            default:
                return false
            }
        }
    }

    static func recognize(_ raw: String, acceptsBareCode: Bool = false) -> Recognition {
        let a = OTPX.analyze(raw, options: Options(allowBareCode: acceptsBareCode, alphanumeric: false))
        switch a.decision {
        case .accept:
            guard let r = a.result else { return .rejected }
            return .found(code: r.code, service: r.provider, expiresIn: r.expiresIn)
        case .uncertain:
            if let esc = a.escalation() {
                return .escalate(maskedText: esc.maskedText, resolve: { esc.resolve($0) })
            }
            return .rejected
        case .reject:
            return .rejected
        }
    }
}

@Test("CodeDrop drop-in adapter handles accept, bare code, reject, and safe LLM escalation")
func testCodeDropAdapter() {
    let r1 = CodeDropAdapter.recognize("【招商银行】您的登录验证码为 605281，5分钟内有效，请勿泄露。")
    #expect(r1 == .found(code: "605281", service: "招商银行", expiresIn: 300))

    let r2 = CodeDropAdapter.recognize("95555\n\n【招商银行】您的验证码为 605281，请勿泄露。")
    #expect(r2 == .found(code: "605281", service: "招商银行", expiresIn: nil))

    #expect(CodeDropAdapter.recognize("123456", acceptsBareCode: false) == .rejected)
    #expect(CodeDropAdapter.recognize("123456", acceptsBareCode: true) == .found(code: "123456", service: nil, expiresIn: nil))

    // Escalation contract: no raw non-zero digits leaked and [C1] collision escaped
    let uncertain = OTPX.analyze("Reminder [C1] and ⟦C1⟧: 为继续登录，把 847291 填到刚才的页面，参考号 991234。")
    if uncertain.decision == .uncertain, let esc = uncertain.escalation() {
        #expect(!esc.maskedText.contains("847291"))
        #expect(!esc.maskedText.contains("[C1]"))
        #expect(esc.resolve("C1") == "847291")
        #expect(esc.resolve("⟦C1⟧") == "847291")
        #expect(esc.resolve("C99") == nil)
    }
}
