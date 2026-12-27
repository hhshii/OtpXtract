# 運作原理 {#architecture}

一則付款簡訊可能同時出現卡號末四碼、驗證碼和有效時間。OtpXtract 會根據每組數字前後的文字判斷哪一組適合填入。四個 SDK 內建相同模型，離線也能使用。

## 從訊息到判斷 {#pipeline}

1. **整理輸入。** 串流解析 HTML，略過指令碼、樣式和隱藏內容，保留粗體等排版線索。內建的 Unicode 15.1 資料表將 68 個十進位數字區段對應至 ASCII 數字，並記錄原文位置。
2. **尋找候選碼。** 掃描器辨識分組數字和英數混合碼，Aho–Corasick 自動機一次比對「驗證碼」「訂單」等關鍵字。結構規則排除網址、日期與訂單編號中的數字。
3. **評估上下文。** 72 棵決策樹讀取 48 個整數特徵，以 Q10 定點分數比較候選碼。四個 SDK 共用字元表和整數門檻，避免作業系統的 Unicode 版本造成差異。
4. **決定是否回傳。** 引擎核對 WebOTP 綁定、分數門檻和候選碼分差。兩組強候選碼衝突時可拒絕整則訊息。用 [analyze](./api#analysis) 查看原因。

## `.otpx` 模型 {#model}

內建模型原始大小為 21.7 KiB，gzip 後為 12.6 KiB。檔案採小端序和 CRC-32 校驗。`CANN` 儲存 Unicode 資料表，`LEXI` 儲存詞彙，`FEAT` 定義特徵，`TREE` 儲存決策樹，`DECI` 儲存門檻。選用的 `meta` 區段記錄模型來源。

[執行環境規格](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [二進位格式](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [效能測試](../benchmark)
