package dev.otpxtract

import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertNotNull
import kotlin.test.assertNull

class OtpXtractTest {
    @Test
    fun layeredApiExtractsStructuredResult() {
        val msg = "【示例银行】您的登录验证码为 482917，5分钟内有效，请勿泄露。"
        assertEquals("482917", OtpXtract.extractCode(msg))

        val res = OtpXtract.extract(msg)
        assertNotNull(res)
        assertEquals("482917", res.code)
        assertEquals("示例银行", res.provider)
        assertEquals(300, res.expiresIn)
        assertEquals("login", res.intent)

        val a = OtpXtract.analyze(msg)
        assertEquals(Decision.ACCEPT, a.decision)
    }

    @Test
    fun alphanumericHtmlWebOtpAndSafetyGuards() {
        assertEquals("A7K9M2", OtpXtract.extractCode("Your verification code is A7K9M2. Valid for 10 minutes."))
        assertNull(OtpXtract.extractCode("Use promo code SAVE20 for 20% off today."))
        assertNull(OtpXtract.extractCode("Building lobby door code is 1389 for deliveries."))
        assertNull(OtpXtract.extractCode("Your 2FA backup recovery codes: 547491, 648200, 189887."))
        assertNull(OtpXtract.extractCode("Verification code notice for orders 998877, 445566."))
        assertEquals("014275", OtpXtract.extractCode("Verification code for card ending 1234: 014275."))

        val web = OtpXtract.extract("Your login code is 482917.\n@auth.example.com #482917")
        assertEquals("482917", web?.code)
        assertEquals("auth.example.com", web?.domain)

        val html = "<html><head><style>.c{color:#1A2B3C}</style></head><body><p>Your login code:</p><div style='font-size:28px;font-weight:bold'>619482</div><p>Expires in 5 minutes.</p></body></html>"
        val hr = OtpXtract.extractHtml(html)
        assertEquals("619482", hr?.code)
        assertEquals(300, hr?.expiresIn)
    }
}
