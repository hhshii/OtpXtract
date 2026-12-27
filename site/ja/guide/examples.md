<!-- @include: @/.vitepress/snippets/examples.md -->

# 使用例 {#examples}

用途別の例、または 30 種類の言語・表記のサンプルを選べます。本文を編集すると、このタブ内で TypeScript SDK が処理します。「解析結果」で戻り値、理由、候補のスコアを確認できます。

<OtpPlayground ref="demo" :samples="samples" detailed />

## 試してみる {#cases}

| 例 | 期待される結果 |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">カード番号の末尾</button> | 末尾の `4321` を除外し、`904812` を返します。 |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">英数字</button> | `4F8B-2C1A` を `4F8B2C1A` に変換します。英数字を無効にして比較できます。 |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">アラビア数字</button> | `٠٥١٧٣٢` を先頭のゼロを保ったまま `051732` に変換します。 |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">数字のみ</button> | `482910` だけでは `null` です。数字のみの入力を許可すると抽出できます。 |
| <button type="button" class="try-example" @click="demo.selectExample('order')">注文番号</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">入館コード</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">複数のコード</button> | 注文番号、入館コード、競合する複数の認証コードはいずれも `null` になります。 |

## ドメインと有効期間を取得 {#webotp}

最終行はコードと `github.com` の対応を示します。`600` は有効期間を秒で表した値です。入力を提案する前に、ドメインが想定どおりか確認します。

<!-- @include: @/.vitepress/snippets/webotp.md -->

## HTML メールから抽出 {#html}

ソースを直接渡します。メールの表示処理を行わず、非表示の `999111` を除外し、本文の `739205` を抽出します。

<!-- @include: @/.vitepress/snippets/html.md -->

## 判定が曖昧な場合 {#uncertain}

候補があっても文脈が足りない場合、`analyze` は `uncertain` を返します。ユーザーに確認を求めてください。マスク済みの本文では候補が `⟦C1⟧` に、その他の十進数字がゼロに置換されます。

<!-- @include: @/.vitepress/snippets/review.md -->

[SDK の導入](./getting-started#install) · [オプションと戻り値](./api)
