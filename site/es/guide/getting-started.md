<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Primeros pasos {#getting-started}

Pasa el texto de un SMS, una notificación o un correo a OtpXtract para obtener un código que puedas sugerir al usuario. La llamada es síncrona y funciona sin conexión. Tu aplicación aporta el mensaje y decide cuándo rellenar el campo.

## Instalar y ejecutar {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

En el navegador, añade el ejemplo al archivo de entrada de Vite o webpack. En Node.js, guárdalo en `demo.mjs` y ejecuta `node demo.mjs`.

</template>

<template #swiftGuide>

Para usar un paquete local, descomprime las fuentes en la carpeta `OtpXtract` junto a `Package.swift`. Añade `.package(path: "OtpXtract")` a `dependencies` y este producto a las dependencias del destino.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

Ejecuta el ejemplo en `main.swift` de un destino ejecutable.

</template>

<template #pythonGuide>

Guarda el ejemplo en `demo.py` y ejecuta `python demo.py`.

</template>

<template #kotlinGuide>

Añade `includeBuild` al archivo de configuración raíz e `implementation` a las dependencias del módulo de la aplicación. Sincroniza Gradle y ejecuta `Main.kt` en la JVM o llama a `extractCode` desde Android.

</template>

</SdkTabs>

## Procesar el resultado {#result}

El resultado es `"482910"`. Se eliminan los espacios y se conservan los ceros iniciales. Mantén el código como cadena al ofrecerlo al usuario.

Un número de pedido como el de `Your order #918273 has shipped.` devuelve `null` (`nil` en Swift y `None` en Python). Deja que el usuario introduzca el código manualmente. Solo `accept` devuelve un código.

## Elegir una API {#choose}

| Objetivo | Función |
| --- | --- |
| Obtener el código para autocompletar | `extractCode` / `extract_code` |
| Obtener el servicio, el dominio o la vigencia en segundos | `extract` |
| Procesar el HTML de un correo | `extractHtml` / `extract_html` |
| Consultar la decisión y sus motivos | `analyze` |

[Prueba los ejemplos](./examples) o consulta las opciones y los tipos de retorno en la [referencia de la API](./api).

## Qué paquete elegir {#integration}

Si tu extensión o Worker solo lee texto, importa `extractCode` desde `otpxtract/code`. Para correos HTML y resultados estructurados usa `otpxtract`. Ambas entradas incluyen el modelo y funcionan sin conexión.

Swift, Kotlin y Python usan el mismo modelo. Con la misma versión y opciones puedes reutilizar los mensajes de prueba para verificar las decisiones en todas las plataformas. [Compara precisión y latencia](../benchmark).
