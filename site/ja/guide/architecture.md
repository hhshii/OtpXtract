# 仕組み {#architecture}

決済の SMS にカード番号の末尾、認証コード、有効期間が含まれることがあります。OtpXtract は各数字の周囲の語句を調べ、入力候補を選びます。4 つの SDK は同じモデルを内蔵し、オフラインで動作します。

## メッセージから判定まで {#pipeline}

1. **正規化。** HTML は逐次解析し、スクリプト、スタイル、非表示の要素を除外して強調などの情報を残します。Unicode 15.1 の内蔵テーブルで 68 ブロックの十進数字を ASCII に変換し、元の位置を記録します。
2. **候補の抽出。** 区切りのある数字と英数字混在のコードを検出し、Aho–Corasick 法で「認証」「注文」などを検索します。URL、日付、番号として使われる数字を構造から除外します。
3. **文脈の採点。** 72 本の決定木が 48 個の整数特徴量を評価し、Q10 固定小数点で比較します。OS の Unicode バージョンに左右されず、同じ表としきい値を利用できます。
4. **判定。** WebOTP の対応、しきい値、候補の点差を確認します。有力な候補が競合するとメッセージを棄却する場合があります。[analyze](./api#analysis) で理由を確認できます。

## `.otpx` モデル {#model}

モデルは 21.7 KiB、gzip 圧縮後は 12.6 KiB です。リトルエンディアンで CRC-32 を使います。`CANN` は Unicode 表、`LEXI` は語彙、`FEAT` は特徴量の定義、`TREE` は決定木、`DECI` はしきい値、任意の `meta` は来歴を格納します。

[実行仕様](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [バイナリ形式](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [ベンチマーク](../benchmark)
