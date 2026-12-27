<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Primeiros passos {#getting-started}

Passe o texto de um SMS, uma notificação ou um e-mail para o OtpXtract e receba um código para sugerir ao usuário. A chamada síncrona funciona offline. Seu aplicativo fornece o texto e controla quando preencher o campo.

## Instalar e executar {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

No navegador, coloque o exemplo no arquivo de entrada do Vite ou webpack. No Node.js, salve-o em `demo.mjs` e execute `node demo.mjs`.

</template>

<template #swiftGuide>

Para usar um pacote local, descompacte o código na pasta `OtpXtract` ao lado de `Package.swift`. Adicione `.package(path: "OtpXtract")` a `dependencies` e o produto abaixo às dependências do destino.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

Execute o exemplo em `main.swift` de um destino executável.

</template>

<template #pythonGuide>

Salve o exemplo em `demo.py` e execute `python demo.py`.

</template>

<template #kotlinGuide>

Adicione `includeBuild` ao arquivo de configurações da raiz e `implementation` às dependências do módulo do app. Sincronize o Gradle e execute `Main.kt` na JVM ou chame `extractCode` no Android.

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

Em uma extensão ou Worker que lê apenas texto, importe `extractCode` de `otpxtract/code`. Para e-mails HTML e resultados estruturados, use `otpxtract`. As duas entradas incluem o modelo e funcionam offline.

Swift, Kotlin e Python usam o mesmo modelo. Com a mesma versão e as mesmas opções, reutilize as mensagens de teste para verificar as decisões em todas as plataformas. [Compare precisão e latência](../benchmark).
