<!-- @include: @/.vitepress/snippets/examples.md -->

# Exemplos {#examples}

Escolha um cenário ou uma amostra entre 30 idiomas e sistemas de escrita. Edite a mensagem para testar o SDK TypeScript nesta aba. Abra **Ver análise** para conferir o resultado, os motivos e as pontuações.

<OtpPlayground ref="demo" :samples="samples" detailed />

## Casos para testar {#cases}

| Exemplo | Resultado esperado |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">Final do cartão</button> | Ignora `4321` e retorna `904812`. |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">Letras e números</button> | Converte `4F8B-2C1A` em `4F8B2C1A`. Desative os códigos alfanuméricos para comparar. |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">Dígitos árabes</button> | Converte `٠٥١٧٣٢` em `051732`, mantendo o zero inicial. |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">Somente dígitos</button> | `482910` sozinho retorna `null` até você permitir mensagens com apenas dígitos. |
| <button type="button" class="try-example" @click="demo.selectExample('order')">Número do pedido</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">Código da portaria</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">Dois códigos</button> | O número do pedido, o código da portaria e dois códigos conflitantes retornam `null`. |

## Ler o domínio e a validade {#webotp}

A última linha vincula o código a `github.com`. A duração `600` é expressa em segundos. Confira se o domínio corresponde ao esperado pelo app antes de sugerir o código.

<!-- @include: @/.vitepress/snippets/webotp.md -->

## Extrair de um e-mail HTML {#html}

Passe o código-fonte diretamente. O analisador ignora o `999111` oculto e extrai o `739205` visível sem renderizar o e-mail.

<!-- @include: @/.vitepress/snippets/html.md -->

## Tratar uma mensagem ambígua {#uncertain}

Há um candidato, mas falta contexto. `analyze` retorna `uncertain`. Peça confirmação ao usuário. O texto mascarado opcional troca o candidato por `⟦C1⟧` e os demais dígitos decimais por zeros.

<!-- @include: @/.vitepress/snippets/review.md -->

[Instalar o SDK](./getting-started#install) · [Opções e valores de retorno](./api)
