<script setup>
import SdkTabs from '@theme/components/SdkTabs.vue'
</script>

# Primeros pasos {#getting-started}

Pasa el texto de un SMS, una notificación o un correo a OtpXtract para obtener un código que puedas sugerir al usuario. La llamada es síncrona y funciona sin conexión. Tu aplicación aporta el mensaje y decide cuándo rellenar el campo.

## Instalar y ejecutar {#install}

<SdkTabs guide>

<!-- @include: @/.vitepress/snippets/sdks.md -->

<template #typescriptGuide>

Guarda el ejemplo en `demo.mjs` y ejecuta `node demo.mjs`.

</template>

<template #swiftGuide>

En Xcode, añade la URL del repositorio en **Package Dependencies** y vincula `OtpXtract` al destino de tu aplicación. En SwiftPM, añade la declaración de arriba a `dependencies` en `Package.swift` y este producto a las dependencias del destino.

```swift
.product(name: "OtpXtract", package: "OtpXtract")
```

Ejecuta el ejemplo en `main.swift` de un destino ejecutable.

</template>

<template #pythonGuide>

Actualiza pip en un entorno virtual con `python3 -m pip install -U pip` antes de instalar. Guarda el ejemplo en `demo.py` y ejecuta `python3 demo.py`.

</template>

<template #kotlinGuide>

Guarda el ejemplo en `demo.kts` y ejecuta `kotlinc -classpath otpxtract.jar -script demo.kts`. Para Android, coloca el JAR en `app/libs/` y añade `implementation(files("libs/otpxtract.jar"))` a `dependencies` en el archivo `build.gradle.kts` de la aplicación.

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

Si tu extensión o Worker solo lee texto, importa `extractCode` desde `otpxtract/code` (27,0 KiB con gzip). Para una bandeja de entrada que también procesa HTML, usa `otpxtract` (36,4 KiB con gzip). Ambos paquetes incluyen el modelo y funcionan sin conexión desde la primera llamada.

Swift, Kotlin y Python usan el mismo modelo. Con la misma versión y opciones puedes reutilizar los mensajes de prueba para verificar las decisiones en todas las plataformas. [Compara precisión y latencia](../benchmark).
