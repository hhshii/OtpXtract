# Como funciona {#architecture}

Um SMS de pagamento pode incluir o final do cartão, um código e o prazo de validade. O OtpXtract usa as palavras próximas a cada número para decidir qual sugerir. Os quatro SDKs incluem o mesmo modelo e funcionam offline.

## Da mensagem à decisão {#pipeline}

1. **Normalização.** O analisador de HTML percorre o texto, ignora scripts, estilos e blocos ocultos e preserva sinais de destaque. As tabelas Unicode 15.1 convertem 68 blocos de dígitos decimais em ASCII e mantêm as posições originais.
2. **Busca de candidatos.** O mecanismo reconhece dígitos agrupados e códigos alfanuméricos. O algoritmo Aho–Corasick encontra termos como “código” e “pedido”. Regras estruturais descartam números de URLs, datas e referências.
3. **Pontuação.** O modelo avalia 48 características inteiras com 72 árvores de decisão. As pontuações em ponto fixo Q10 e as tabelas integradas permitem comparar candidatos independentemente da versão Unicode do sistema.
4. **Decisão.** O mecanismo confere o vínculo WebOTP, os limites e a diferença entre candidatos. Quando dois códigos fortes competem, a mensagem pode ser rejeitada. Consulte o motivo com [analyze](./api#analysis).

## Modelo `.otpx` {#model}

O modelo ocupa 21,7 KiB ou 12,6 KiB com gzip. O arquivo usa ordem little-endian e CRC-32. `CANN` armazena tabelas Unicode, `LEXI` o vocabulário, `FEAT` as características, `TREE` as árvores e `DECI` os limites. A seção opcional `meta` registra a origem.

[Especificação](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [Formato binário](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [Desempenho](../benchmark)
