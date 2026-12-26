# `.otpx` Binary Model Format Specification (v1)

The `.otpx` binary container holds all Unicode tables, pre-canonicalized lexicon patterns, feature metadata, quantized GBDT forests, and integer decision thresholds in a single little-endian file (~21.7 KB raw / ~12.6 KB gzipped).

---

## 1. File Header (32 bytes, little-endian)

| Offset | Size | Type | Field | Description |
| ---: | ---: | :--- | :--- | :--- |
| 0 | 4 | `[u8; 4]` | `magic` | ASCII `"OTPX"` (`0x4F 0x54 0x50 0x58`) |
| 4 | 2 | `u16` | `formatMajor` | Must equal `1` |
| 6 | 2 | `u16` | `formatMinor` | Backward-compatible minor version (`0`) |
| 8 | 2 | `u16` | `featureSet` | Feature schema ID (`1` = v1.0 48-feature text+html) |
| 10 | 2 | `u16` | `flags` | Bit 0: `DEFAULT_ALPHANUMERIC_ENABLED`; Bits 1..15 reserved (0) |
| 12 | 4 | `u32` | `modelVersion` | Monotonic build/release version |
| 16 | 4 | `u32` | `unicodeVersion` | Packed `major<<16 \| minor<<8 \| patch` (e.g., `15.1.0` = `0x000F0100`) |
| 20 | 4 | `u32` | `crc32` | IEEE CRC-32 of bytes `[32 .. fileLength)` |
| 24 | 4 | `u32` | `sectionCount` | Number of section directory entries |
| 28 | 4 | `u32` | `reserved` | Must be `0` |

## 2. Section Directory (`sectionCount × 12` bytes, starting at offset 32)

Each entry:
- `fourcc`: `[u8; 4]` ASCII tag
- `offset`: `u32` byte offset from start of file (must satisfy `offset >= 32 + 12 * sectionCount` and `offset + length <= fileLength`)
- `length`: `u32` byte length of payload

**Forward compatibility (PNG rule)**:
- Sections whose first ASCII byte is **uppercase (`A-Z`)** are **critical**: a reader encountering an unknown critical section MUST reject the file.
- Sections whose first ASCII byte is **lowercase (`a-z`)** are **ancillary**: a reader MAY safely skip unknown ancillary sections.

---

## 3. Critical Sections

### 3.1 `CANN` — Canonicalization & Unicode Character Class Tables

Uses delta + ULEB128 / zigzag-SLEB128 varint encoding for compact storage:
1. `uleb rangeCount`: Character class + width ranges, sorted by `start` (`prev = 0`):
   - Each entry: `uleb(start - prev)`, `uleb(end - start)`, `u8((charClass << 2) | width)`, then `prev = end`.
2. `uleb dropRangeCount`: Codepoint ranges dropped (1 -> 0) by Canon, sorted by `start` (`prev = 0`):
   - Each entry: `uleb(start - prev)`, `uleb(end - start)`, then `prev = end`.
3. `uleb ndCount`: Unicode `Nd` decimal digit block starts (68 entries, sorted, `prev = 0`):
   - Each entry: `uleb(zeroCp - prev)`, `u8(scriptId)` (`1..68`), then `prev = zeroCp`.
4. `uleb foldRunCount`: Strided linear case/de-diacritic folding runs, sorted by `start` (`prev = 0`):
   - Each entry: `uleb(start - prev)`, `uleb(end - start)`, `u8(stride)`, `sleb(delta)` (zigzag-encoded), then `prev = start`.
5. `uleb foldSingleCount`: Individual 1 -> 1 codepoint mappings, sorted by `src` (`prev = 0`):
   - Each entry: `uleb(src - prev)`, `sleb(dst - src)`, then `prev = src`.

TypeScript, Kotlin and Swift expand these tables into pages of 256 scalars, sharing uniform pages. Python uses precomputed ASCII byte translations and a bounded per-model cache of scalar lookups over the sorted ranges.

### 3.2 `LEXI` — Pre-Canonicalized Sorted Prefix-Compressed Lexicon

All patterns are **already canonicalized by `CANN`**, deduplicated (merging categories into `catMask`), and sorted strictly in ascending UTF-8 byte order.

Payload layout:
1. `u16 categoryCount` (`19`)
2. `u32 entryCount`
3. Repeated `entryCount` times:
   - `prefixLen: u8` — number of leading UTF-8 bytes shared with the previous entry
   - `suffixLen: u8` — number of new UTF-8 suffix bytes following
   - `meta: u8`:
     - Bit 7 (`0x80`): `WORD_BOUNDARY` flag
     - Bit 6 (`0x40`): `0` = single category (`catMask = 1 << (meta & 0x3F)`); `1` = multi-category, followed immediately by `u24` LE `catMask` (3 bytes)
   - `suffixBytes: [u8; suffixLen]`
   - Canonical `cpLen` is computed at load time by counting UTF-8 non-continuation bytes (`(b & 0xC0) != 0x80`).

### 3.3 `FEAT` — Feature Schema Contract

Payload layout:
1. `u16 featureCount` (`48`)
2. `u16 sameClauseMaxWidth` (`80`)
3. `u16 crossClauseMaxWidth` (`160`)
4. `u16 reserved` (`0`)
5. `[u16; featureCount]` feature IDs (verified by runtime at load time).

### 3.4 `TREE` — Quantized Integer GBDT Forest(s)

Payload layout:
1. `u16 headCount` (`1` for v1.0 code head; extensible for future tree heads)
2. For each head:
   - `headId: u16` (`0` = `CODE_SCORER`)
   - `treeCount: u16`
   - `baseLogitQ10: i32` (initial logit scaled by `1024`)
   - `maxAbsSum: u32` (compiler-proven upper bound `< 2^31`)
   - For each tree:
     - `nodeCount: u8` (`1..255`)
     - Preorder node array (`nodeCount × 3` bytes):
       - **Internal node**: `featIdx: u8` (`0..254`), `threshold: u8`, `rightOffset: u8` (index of right child relative to tree root; left child is always `current + 1`)
       - **Leaf node**: `featIdx: u8 = 0xFF`, `valueQ10: i16` (LE signed 16-bit leaf logit contribution × `1024`)

### 3.5 `DECI` — Calibrated Integer Logit Thresholds

Payload layout (24 bytes):
- `acceptLogitQ10: i32` — minimum logit to accept a pure numeric candidate
- `acceptLogitAlphaQ10: i32` — minimum logit to accept an alphanumeric candidate
- `conflictLogitQ10: i32` — second-candidate logit at or above which `accept` is blocked (`uncertain`)
- `floorLogitQ10: i32` — minimum logit to enter `uncertain` (below this -> `reject`)
- `minMarginQ10: i32` — optional auxiliary margin (`0` if disabled)
- `maxCandidates: u16` (`8`), `reserved: u16` (`0`)

---

## 4. Ancillary Sections

### 4.1 `meta` — Provenance & Build Metadata (UTF-8 JSON, optional)
Contains `gitSha`, `datasetHash`, `patternCount`, `treeCount`, `buildDate`, and benchmark summary. Readers may ignore or expose via diagnostics.

---

## 5. Security & Loader Validation Requirements

Every runtime loader MUST validate before allocating:
1. File size ≥ 32 bytes and `magic == "OTPX"`.
2. `formatMajor == 1` and `crc32` matches payload bytes `[32..)`.
3. All section offsets and lengths are within file bounds without integer overflow.
4. No unknown uppercase critical section.
5. `CANN` ranges are valid Unicode scalar values (`<= 0x10FFFF`) and strictly sorted.
6. `LEXI` prefix reconstruction never exceeds 255 bytes and preserves strictly ascending UTF-8 order.
7. `TREE` node indices (`left = i + 1`, `right = rightOffset`) strictly increase (`> i`) and stay `< nodeCount` (guaranteeing acyclic bounded traversal), and `featIdx < featureCount` for every internal node.
