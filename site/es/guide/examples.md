<!-- @include: @/.vitepress/snippets/examples.md -->

# Ejemplos {#examples}

Elige un caso o una muestra entre 30 idiomas y sistemas de escritura. Edita el texto para probar el SDK de TypeScript en esta pestaña. Abre **Ver análisis** para consultar el resultado, los motivos y las puntuaciones.

<OtpPlayground ref="demo" :samples="samples" detailed />

## Casos de prueba {#cases}

| Ejemplo | Resultado esperado |
| --- | --- |
| <button type="button" class="try-example" @click="demo.selectExample('card')">Últimas cifras de la tarjeta</button> | Omite `4321` y devuelve `904812`. |
| <button type="button" class="try-example" @click="demo.selectExample('alpha')">Letras y números</button> | Convierte `4F8B-2C1A` en `4F8B2C1A`. Desactiva los códigos alfanuméricos para comparar. |
| <button type="button" class="try-example" @click="demo.selectExample('unicode')">Dígitos árabes</button> | Convierte `٠٥١٧٣٢` en `051732` y conserva el cero inicial. |
| <button type="button" class="try-example" @click="demo.selectExample('bare')">Solo dígitos</button> | `482910` por sí solo devuelve `null` hasta que permitas mensajes con solo dígitos. |
| <button type="button" class="try-example" @click="demo.selectExample('order')">Número de pedido</button> / <button type="button" class="try-example" @click="demo.selectExample('door')">Código de acceso al edificio</button> / <button type="button" class="try-example" @click="demo.selectExample('multiple')">Dos códigos</button> | El pedido, el código de acceso al edificio y los dos códigos en conflicto devuelven `null`. |

## Leer el dominio y la vigencia {#webotp}

La última línea vincula el código a `github.com`. La duración `600` se expresa en segundos. Comprueba el dominio esperado por tu aplicación antes de sugerir el código.

<!-- @include: @/.vitepress/snippets/webotp.md -->

## Extraer el código de un correo HTML {#html}

Pasa el código fuente directamente. El analizador omite el `999111` oculto y extrae el `739205` visible sin renderizar el correo.

<!-- @include: @/.vitepress/snippets/html.md -->

## Resolver un mensaje ambiguo {#uncertain}

Hay un candidato, pero falta contexto. `analyze` devuelve `uncertain`. Pide confirmación al usuario. El texto enmascarado opcional sustituye el candidato por `⟦C1⟧` y el resto de los dígitos decimales por ceros.

<!-- @include: @/.vitepress/snippets/review.md -->

[Instalar el SDK](./getting-started#install) · [Opciones y valores de retorno](./api)
