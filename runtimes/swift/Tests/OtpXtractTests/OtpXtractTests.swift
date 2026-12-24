import Testing
@testable import OtpXtract

@Test("Simple extractCode, structured extract, and full analyze")
func testLayeredAPI() {
    let msg = "【示例银行】您的登录验证码为 482917，5分钟内有效，请勿泄露。"
    #expect(OTPX.extractCode(msg) == "482917")

    let res = OTPX.extract(msg)
    #expect(res != nil)
    #expect(res?.code == "482917")
    #expect(res?.provider == "示例银行")
    #expect(res?.expiresIn == 300)
    #expect(res?.intent == "login")

    let a = OTPX.analyze(msg)
    #expect(a.decision == .accept)
    #expect(a.result?.code == "482917")
}

@Test("Alphanumeric, HTML, WebOTP, and zero-FA safety guards")
func testAdvancedAndSafety() {
    #expect(OTPX.extractCode("Your verification code is A7K9M2. Valid for 10 minutes.") == "A7K9M2")
    #expect(OTPX.extractCode("Use promo code SAVE20 for 20% off today.") == nil)
    #expect(OTPX.extractCode("Building lobby door code is 1389 for deliveries.") == nil)
    #expect(OTPX.extractCode("Your 2FA backup recovery codes: 547491, 648200, 189887.") == nil)
    #expect(OTPX.extractCode("Verification code notice for orders 998877, 445566.") == nil)
    #expect(OTPX.extractCode("Verification code for card ending 1234: 014275.") == "014275")

    let web = OTPX.extract("Your login code is 482917.\n@auth.example.com #482917")
    #expect(web?.code == "482917")
    #expect(web?.domain == "auth.example.com")

    let html = "<html><head><style>.c{color:#1A2B3C}</style></head><body><p>Your login code:</p><div style='font-size:28px;font-weight:bold'>619482</div><p>Expires in 5 minutes.</p></body></html>"
    let hr = OTPX.extractHtml(html)
    #expect(hr?.code == "619482")
    #expect(hr?.expiresIn == 300)
}
