package dev.otpxtract

import java.io.BufferedReader
import java.io.InputStreamReader
import java.io.OutputStreamWriter
import java.io.PrintWriter

// Zero-dependency JSON encoder/decoder for conformance JSONL CLI
private fun jsonEscape(s: String): String {
    val sb = StringBuilder(s.length + 2)
    sb.append('"')
    for (ch in s) {
        when (ch) {
            '"' -> sb.append("\\\"")
            '\\' -> sb.append("\\\\")
            '\n' -> sb.append("\\n")
            '\r' -> sb.append("\\r")
            '\t' -> sb.append("\\t")
            else -> if (ch.code < 0x20) sb.append(String.format("\\u%04x", ch.code)) else sb.append(ch)
        }
    }
    sb.append('"')
    return sb.toString()
}

private fun jsonStrOrNull(s: String?): String = if (s == null) "null" else jsonEscape(s)

private fun analysisToJson(a: Analysis): String {
    val sb = StringBuilder(512)
    sb.append("{\"decision\":").append(jsonEscape(a.decision.wireName))
    sb.append(",\"code\":").append(jsonStrOrNull(a.result?.code))
    sb.append(",\"rawCode\":").append(jsonStrOrNull(a.result?.rawCode))
    sb.append(",\"span\":").append(if (a.result != null) "[${a.result.span.start},${a.result.span.end}]" else "null")
    sb.append(",\"provider\":").append(jsonStrOrNull(a.result?.provider))
    sb.append(",\"domain\":").append(jsonStrOrNull(a.result?.domain))
    sb.append(",\"expiresIn\":").append(a.result?.expiresIn?.toString() ?: "null")
    sb.append(",\"intent\":").append(jsonStrOrNull(a.result?.intent))
    sb.append(",\"bestGuess\":").append(jsonStrOrNull(a.bestGuess))
    sb.append(",\"candidates\":[")
    for (i in a.candidates.indices) {
        if (i > 0) sb.append(',')
        val c = a.candidates[i]
        sb.append("{\"code\":").append(jsonEscape(c.code))
        sb.append(",\"span\":[").append(c.span.start).append(',').append(c.span.end).append(']')
        sb.append(",\"alpha\":").append(c.isAlphanumeric)
        sb.append(",\"logit\":").append(c.logit)
        sb.append(",\"vetoes\":").append(c.vetoes)
        sb.append(",\"features\":[")
        for (k in c.features.indices) {
            if (k > 0) sb.append(',')
            sb.append(c.features[k])
        }
        sb.append("]}")
    }
    sb.append("]}")
    return sb.toString()
}

// Minimal recursive JSON object parser for conformance input lines
private class MiniJson(private val s: String) {
    private var i = 0
    private fun skipWs() { while (i < s.length && s[i] in " \t\r\n") i++ }
    fun parseObject(): Map<String, Any?> {
        skipWs(); require(s[i] == '{'); i++
        val map = HashMap<String, Any?>()
        skipWs()
        if (i < s.length && s[i] == '}') { i++; return map }
        while (i < s.length) {
            skipWs()
            val key = parseString()
            skipWs(); require(s[i] == ':'); i++
            skipWs()
            map[key] = parseValue()
            skipWs()
            if (s[i] == ',') { i++; continue }
            if (s[i] == '}') { i++; break }
            error("Unexpected char ${s[i]} at $i")
        }
        return map
    }
    private fun parseValue(): Any? {
        skipWs()
        return when (s[i]) {
            '"' -> parseString()
            '[' -> parseArray()
            '{' -> parseObject()
            't' -> { i += 4; true }
            'f' -> { i += 5; false }
            'n' -> { i += 4; null }
            else -> {
                val st = i
                while (i < s.length && s[i] !in ",}] \t\r\n") i++
                s.substring(st, i).toLongOrNull() ?: s.substring(st, i)
            }
        }
    }
    private fun parseArray(): List<Any?> {
        require(s[i] == '['); i++
        val list = ArrayList<Any?>()
        skipWs()
        if (i < s.length && s[i] == ']') { i++; return list }
        while (i < s.length) {
            list.add(parseValue())
            skipWs()
            if (s[i] == ',') { i++; continue }
            if (s[i] == ']') { i++; break }
            error("Unexpected char ${s[i]} at $i")
        }
        return list
    }
    private fun parseString(): String {
        require(s[i] == '"'); i++
        val sb = StringBuilder()
        while (i < s.length) {
            val ch = s[i++]
            if (ch == '"') return sb.toString()
            if (ch == '\\') {
                when (val esc = s[i++]) {
                    '"' -> sb.append('"')
                    '\\' -> sb.append('\\')
                    '/' -> sb.append('/')
                    'b' -> sb.append('\b')
                    'f' -> sb.append('\u000C')
                    'n' -> sb.append('\n')
                    'r' -> sb.append('\r')
                    't' -> sb.append('\t')
                    'u' -> {
                        val hex = s.substring(i, i + 4)
                        i += 4
                        sb.append(hex.toInt(16).toChar())
                    }
                    else -> sb.append(esc)
                }
            } else sb.append(ch)
        }
        error("Unterminated string")
    }
}

fun main(args: Array<String>) {
    val ext = OtpXtract.shared
    val out = PrintWriter(OutputStreamWriter(System.out, Charsets.UTF_8), true)
    if (args.contains("--bench")) {
        val fIdx = args.indexOf("--bench-file")
        val noAlpha = args.contains("--no-alpha")
        val opts = Options(alphanumeric = if (noAlpha) false else null)
        val samples = if (fIdx >= 0 && fIdx + 1 < args.size) {
            java.io.File(args[fIdx + 1]).readLines(Charsets.UTF_8)
                .filter { it.isNotBlank() }
                .map { MiniJson(it).parseObject()["message"] as String }
        } else {
            listOf(
                "【中国移动】您的认证码是０１４２７５，5分钟内有效，请勿泄露。",
                "Your GitHub verification code is 482917. Expires in 10 minutes.",
                "Building lobby door code is 1389 for deliveries today.",
            )
        }
        repeat(15) { for (s in samples) { ext.extractCode(s, opts); ext.analyze(s, opts) } }
        val reps = if (samples.size > 200) 10 else 1000
        val tCode = DoubleArray(samples.size * reps)
        val tAna = DoubleArray(samples.size * reps)
        var k = 0
        repeat(reps) {
            for (s in samples) {
                val t0 = System.nanoTime()
                ext.extractCode(s, opts)
                val t1 = System.nanoTime()
                ext.analyze(s, opts)
                val t2 = System.nanoTime()
                tCode[k] = (t1 - t0) / 1000.0
                tAna[k] = (t2 - t1) / 1000.0
                k++
            }
        }
        tCode.sort(); tAna.sort()
        val n = tCode.size
        out.println(String.format(
            java.util.Locale.ROOT, "kotlin_extractCode_us: p50=%.2f p95=%.2f p99=%.2f | kotlin_analyze_us: p50=%.2f p95=%.2f p99=%.2f",
            tCode[n / 2], tCode[(n * 0.95).toInt()], tCode[(n * 0.99).toInt()],
            tAna[n / 2], tAna[(n * 0.95).toInt()], tAna[(n * 0.99).toInt()],
        ))
        out.flush()
        return
    }
    if (args.contains("--jsonl")) {
        val br = BufferedReader(InputStreamReader(System.`in`, Charsets.UTF_8))
        while (true) {
            val line = br.readLine() ?: break
            val trimmed = line.trim()
            if (trimmed.isEmpty()) continue
            val obj = MiniJson(trimmed).parseObject()
            val text = obj["text"] as String
            val fmt = when (obj["format"] as? String) {
                "html" -> InputFormat.HTML
                "auto" -> InputFormat.AUTO
                else -> InputFormat.TEXT
            }
            val opts = Options(
                allowBareCode = (obj["allowBareCode"] as? Boolean) ?: false,
                alphanumeric = obj["alphanumeric"] as? Boolean,
                maxLength = (obj["maxLength"] as? Long)?.toInt(),
                format = fmt,
            )
            out.println(analysisToJson(ext.analyze(text, opts)))
        }
    } else {
        val text = args.firstOrNull { !it.startsWith("--") } ?: ""
        val fmt = if (args.contains("--html")) InputFormat.HTML else InputFormat.TEXT
        out.println(analysisToJson(ext.analyze(text, Options(format = fmt))))
    }
    out.flush()
}
