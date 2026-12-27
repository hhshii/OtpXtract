<!-- @include: @/.vitepress/snippets/examples.md -->

# 예제 {#examples}

상황별 예제 또는 30가지 언어와 표기 방식의 샘플을 선택하세요. 메시지를 편집하면 TypeScript SDK가 현재 탭에서 처리합니다. ‘분석 결과’에서 반환값, 사유와 후보 점수를 확인할 수 있습니다.

<OtpPlayground ref="demo" :samples="samples" detailed />

## 테스트할 상황 {#cases}

| 예제 | 예상 결과 |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">카드 끝자리</button> | 카드 끝자리 `4321`을 제외하고 `904812`를 반환합니다. |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">영문과 숫자</button> | `4F8B-2C1A`가 `4F8B2C1A`가 됩니다. 영문과 숫자 조합을 해제해 결과를 비교하세요. |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">아랍 문자 숫자</button> | `٠٥١٧٣٢`가 앞자리의 0을 유지한 `051732`로 변환됩니다. |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">숫자만 있는 문자</button> | `482910`만 입력하면 `null`이 반환됩니다. 숫자만 있는 메시지를 허용하면 추출됩니다. |
| <button type="button" class="try-example" @click="demo.selectExample('order')">주문 번호</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">출입 코드</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">두 개의 코드</button> | 주문 번호, 출입 코드, 서로 다른 인증 코드 두 개는 모두 `null`을 반환합니다. |

## 도메인과 유효 시간 읽기 {#webotp}

마지막 줄은 코드를 `github.com`에 연결합니다. `600`은 초 단위 유효 시간입니다. 코드를 제안하기 전에 앱에서 기대하는 도메인과 일치하는지 확인하세요.

<!-- @include: @/.vitepress/snippets/webotp.md -->

## HTML 이메일에서 추출 {#html}

원문을 직접 전달합니다. 이메일을 렌더링하지 않고 숨겨진 `999111`을 건너뛰어 본문의 `739205`를 추출합니다.

<!-- @include: @/.vitepress/snippets/html.md -->

## 불확실한 메시지 처리 {#uncertain}

후보는 있지만 문맥이 불분명하므로 `analyze`가 `uncertain`을 반환합니다. 사용자에게 확인을 요청하세요. 마스킹된 텍스트에서는 후보가 `⟦C1⟧`로, 다른 십진 숫자는 0으로 바뀝니다.

<!-- @include: @/.vitepress/snippets/review.md -->

[SDK 설치](./getting-started#install) · [옵션과 반환값](./api)
