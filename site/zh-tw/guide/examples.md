<!-- @include: @/.vitepress/snippets/examples.md -->

# 範例 {#examples}

選擇常見情境，或從 30 種語言和書寫形式的範例中挑選一則。按「編輯」可換成自己的訊息。TypeScript SDK 在瀏覽器中執行，展開「查看分析結果」可查看回傳值、原因和候選分數。

<OtpPlayground ref="demo" :samples="samples" detailed />

## 值得一試的情境 {#cases}

| 範例 | 預期結果 |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">卡號末四碼</button> | 略過卡號末四碼 `4321`，回傳 `904812`。 |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">英數混合</button> | 將 `4F8B-2C1A` 轉為 `4F8B2C1A`。取消勾選「允許英數混合碼」即可比較結果。 |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">阿拉伯文數字</button> | 將 `٠٥١٧٣٢` 轉為 `051732`，保留開頭的零。 |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">純數字</button> | 單獨輸入 `482910` 會回傳 `null`。勾選「允許純數字訊息」後才會擷取。 |
| <button type="button" class="try-example" @click="demo.selectExample('order')">訂單編號</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">門禁碼</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">兩組驗證碼</button> | 訂單編號、門禁碼和兩組互相衝突的驗證碼都會回傳 `null`。 |

## 讀取網域和有效時間 {#webotp}

最後一行將驗證碼綁定至 `github.com`。回傳的 `600` 表示有效時間為 600 秒。建議使用者填入之前，先核對網域是否符合預期。

<!-- @include: @/.vitepress/snippets/webotp.md -->

## 從 HTML 郵件擷取驗證碼 {#html}

直接傳入郵件原始碼。解析器會略過隱藏的 `999111`，擷取本文中的 `739205`，無須顯示郵件。

<!-- @include: @/.vitepress/snippets/html.md -->

## 處理不確定的訊息 {#uncertain}

訊息含有候選碼但上下文不足，`analyze` 會回傳 `uncertain`。此時請使用者確認。如需複查，可取得遮罩文字。候選碼會替換成 `⟦C1⟧`，其他十進位數字會替換成零。

<!-- @include: @/.vitepress/snippets/review.md -->

[安裝 SDK](./getting-started#install) · [查看選項與回傳值](./api)
