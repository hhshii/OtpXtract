<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# はじめに {#getting-started}

アプリが受け取った SMS、通知、メールの本文を OtpXtract に渡すと、自動入力の候補になる認証コードを取得できます。端末内で同期的に処理するので、オフラインでも動作します。入力するタイミングはアプリ側で決められます。

## インストールと実行 {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

ブラウザーでは Vite や webpack のエントリーファイルに例を貼り付けます。Node.js では `demo.mjs` として保存し、`node demo.mjs` を実行します。

</template>

<template #swiftGuide>

ローカルパッケージを使う場合は、`Package.swift` と同じ階層の `OtpXtract` フォルダにソースを展開します。パッケージの `dependencies` に `.package(path: "OtpXtract")` を、ターゲットの依存関係に次の製品を追加してください。

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

実行可能ターゲットの `main.swift` で例を実行します。

</template>

<template #pythonGuide>

例を `demo.py` として保存し、`python demo.py` を実行します。

</template>

<template #kotlinGuide>

ルートの設定ファイルに `includeBuild`、アプリモジュールの依存関係に `implementation` を追加します。Gradle を同期し、JVM で `Main.kt` を実行するか、Android アプリから `extractCode` を呼び出します。

</template>

</SdkTabs>

## 戻り値の扱い {#result}

結果は `"482910"` です。区切りの空白が取り除かれ、先頭のゼロは保持されます。文字列のままユーザーに入力候補として提示してください。

`Your order #918273 has shipped.` の注文番号は除外され、`null`（Swift では `nil`、Python では `None`）が返ります。手入力できるようにしておきます。コードが返るのは `accept` の場合だけです。

## API の選び方 {#choose}

| 目的 | 呼び出し |
| --- | --- |
| 自動入力用のコードを取得 | `extractCode` / `extract_code` |
| サービス名、ドメイン、有効期間（秒）も取得 | `extract` |
| HTML メールのソースを解析 | `extractHtml` / `extract_html` |
| 判定と理由を確認 | `analyze` |

[使用例](./examples)で試すか、[API リファレンス](./api)でオプションと戻り値を確認してください。

## 用途に合った構成 {#integration}

ブラウザー拡張や Worker でプレーンテキストだけを扱う場合は `otpxtract/code` から `extractCode` を読み込みます。HTML メールや付加情報には `otpxtract` を使います。どちらもモデルを内蔵し、初回からオフラインで動作します。

Swift、Kotlin、Python も同じモデルを使います。バージョンとオプションを揃えると、複数の環境で同じテストデータを使って判定を検証できます。[精度と処理時間を比較](../benchmark)。
