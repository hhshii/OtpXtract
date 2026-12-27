# Cómo funciona {#architecture}

Un SMS de pago puede incluir los últimos dígitos de una tarjeta, un código y un plazo. OtpXtract lee las palabras que rodean a cada número para decidir cuál sugerir. Los cuatro SDK integran el mismo modelo y funcionan sin conexión.

## Del mensaje a la decisión {#pipeline}

1. **Normalización.** El analizador HTML omite scripts, estilos y bloques ocultos y conserva las señales de énfasis. Las tablas Unicode 15.1 convierten 68 bloques de dígitos decimales a ASCII y conservan las posiciones originales.
2. **Búsqueda.** El escáner reconoce códigos agrupados y alfanuméricos. Aho–Corasick detecta palabras como «código» y «pedido». Las reglas estructurales descartan números de enlaces, fechas y referencias.
3. **Puntuación.** El modelo evalúa 48 características enteras con 72 árboles de decisión. La representación de punto fijo Q10 y las tablas integradas permiten comparar candidatos independientemente de la versión de Unicode del sistema.
4. **Decisión.** El motor comprueba el vínculo WebOTP, los umbrales y la diferencia entre candidatos. Si compiten dos códigos claros, puede rechazar el mensaje. Consulta el motivo con [analyze](./api#analysis).

## El modelo `.otpx` {#model}

El modelo ocupa 21.7 KiB o 12.6 KiB con gzip. El archivo usa orden little-endian y CRC-32. `CANN` almacena las tablas Unicode, `LEXI` el vocabulario, `FEAT` las características, `TREE` los árboles y `DECI` los umbrales. La sección opcional `meta` registra la procedencia.

[Especificación](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [Formato binario](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [Rendimiento](../benchmark)
