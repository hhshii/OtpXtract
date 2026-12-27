<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Primeiros passos {#getting-started}

Passe o texto de um SMS, uma notificação ou um e-mail para o OtpXtract e receba um código para sugerir ao usuário. A chamada síncrona funciona offline. Seu aplicativo fornece o texto e controla quando preencher o campo.

## Instalar e executar {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

Salve o exemplo em `demo.mjs` e execute `node demo.mjs`.

</template>

<template #swiftGuide>

No Xcode, adicione a URL do repositório em **Package Dependencies** e vincule `OtpXtract` ao destino do app. Com SwiftPM, inclua a declaração acima em `dependencies` no `Package.swift` e o produto abaixo nas dependências do destino.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

Execute o exemplo em `main.swift` de um destino executável.

</template>

<template #pythonGuide>

Antes de instalar, atualize o pip em um ambiente virtual com `python3 -m pip install -U pip`. Salve o exemplo em `demo.py` e execute `python3 demo.py`.

</template>

<template #kotlinGuide>

Salve o exemplo em `demo.kts` e execute `kotlinc -classpath otpxtract.jar -script demo.kts`. No Android, coloque o JAR em `app/libs/` e adicione `implementation(files("libs/otpxtract.jar"))` a `dependencies` no `build.gradle.kts` do app.

</template>

</SdkTabs>

## Tratar o resultado {#result}

O resultado é `"482910"`. Os espaços são removidos e os zeros iniciais são preservados. Mantenha o código como string ao sugeri-lo ao usuário.

Um número de pedido como o de `Your order #918273 has shipped.` retorna `null` (`nil` no Swift e `None` no Python). Deixe o campo disponível para entrada manual. Somente `accept` retorna um código.

## Escolher uma API {#choose}

| Objetivo | Chamada |
| --- | --- |
| Obter o código para preenchimento automático | `extractCode` / `extract_code` |
| Obter serviço, domínio ou validade em segundos | `extract` |
| Processar o HTML de um e-mail | `extractHtml` / `extract_html` |
| Consultar a decisão e os motivos | `analyze` |

[Teste os exemplos](./examples) ou consulte as opções e os tipos de retorno na [referência da API](./api).

## Qual pacote usar {#integration}

Em uma extensão ou Worker que lê apenas texto, importe `extractCode` de `otpxtract/code` (27,0 KiB com gzip). Para uma caixa de entrada que também processa HTML, use `otpxtract` (36,4 KiB com gzip). Os dois pacotes incluem o modelo e funcionam offline desde a primeira chamada.

Swift, Kotlin e Python usam o mesmo modelo. Com a mesma versão e as mesmas opções, reutilize as mensagens de teste para verificar as decisões em todas as plataformas. [Compare precisão e latência](../benchmark).
