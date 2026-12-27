# How it works {#architecture}

A card payment message can contain the last four digits of a card, a code and a time limit. OtpXtract uses the words around each number to decide which one to offer. All four SDKs bundle the same model and run offline.

## From a message to a decision {#pipeline}

1. **Normalize the input.** A streaming HTML parser skips scripts, styles and hidden blocks while recording emphasis. Embedded Unicode 15.1 tables map 68 decimal digit blocks to ASCII and preserve source positions.
2. **Find candidates.** A scanner reads grouped digits and mixed codes. An Aho–Corasick matcher finds nearby words such as “code” and “order”. Structural checks exclude numbers in URLs, dates and references.
3. **Score the context.** The model evaluates 48 integer features with 72 decision trees. Fixed-point Q10 scores let the runtimes compare candidates consistently, independent of the operating system’s Unicode version.
4. **Decide.** The engine checks WebOTP bindings, thresholds and the gap between candidates. When multiple strong codes compete, it can reject the message. Use [analyze](./api#analysis) to see why.

## The `.otpx` model {#model}

The embedded model is 21.7 KiB, or 12.6 KiB with gzip. The little-endian file uses CRC-32 for integrity. `CANN` stores Unicode tables, `LEXI` the vocabulary, `FEAT` the feature schema, `TREE` the forest and `DECI` the thresholds. The optional `meta` section records provenance.

[Runtime specification](https://github.com/hhshii/OtpXtract/blob/main/spec/SPEC.md) · [Binary format](https://github.com/hhshii/OtpXtract/blob/main/spec/FORMAT.md) · [Benchmarks](../benchmark)
