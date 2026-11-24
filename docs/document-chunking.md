# Step 04A: deterministic source-linked chunks

`chunk_document(artifact, config)` is a pure transformation from an existing
validated `DocumentArtifact` and an explicit `ChunkingConfig` to a tuple of frozen
`DocumentChunk` values. It performs no I/O, catalog access, authorization, or
eligibility evaluation. Importing the module connects to no external services.
Source references are opaque labels; they are never opened as paths or URLs.

## Baseline and configuration

The algorithm is **`character-window`, version `1`**. It sizes windows using Python
Unicode code points. Starting at code-point zero, take at most `max_characters`,
advance by `max_characters - overlap_characters`, and stop after the first window
that reaches the end of the document. There are no redundant contained tails.

`ChunkingConfig()` has development defaults of **1,000 maximum characters and 200
overlap characters**. These are starting values for experimentation, not measured
quality optima or product policy. The function requires an explicit config argument.
For small windows, specify both limits, e.g. `ChunkingConfig(80, 20)`.

- Maximum must be an exact positive Python `int`.
- Overlap must be an exact `int` in `[0, maximum)`; zero is supported.
- Booleans, floats (including integral floats), Decimal, Fraction, strings, and
  other numeric/coercible types are rejected. Invalid limits raise `ValueError`
  with a fixed message. Wrong artifact/config input types raise `TypeError`.
- Configs, nested chunk configuration, chunks, and the returned tuple are immutable.
  The artifact's bytes and metadata are retained unchanged.

Whitespace-only windows, according to Python `str.strip()`, are omitted. Surviving
windows are not trimmed, shifted, or joined across gaps. Window positions advance
even when a window is omitted. Emitted ordinals are contiguous and zero-based;
they are not raw window indexes. All non-whitespace source code points remain
covered because the step is positive and never exceeds the maximum window size.
Omitted source whitespace remains available in the original artifact. An artifact
cannot be entirely empty or whitespace-only under the existing artifact contract.

This baseline treats Markdown as source text. It does not detect headings,
paragraphs, sentences, fenced code, or semantic boundaries. No Unicode, whitespace,
or line-ending normalization occurs. Code-point boundaries can separate a combining
mark from its base, an emoji sequence, or CR from LF. They never split a UTF-8 code
point. Grapheme-aware or structure-aware behavior would require a versioned change.

**Character limits are not token limits.** This is not a tokenizer, and it offers
no guarantee of fitting an embedding model's input limit. A future model boundary
must measure the actual tokenizer input and enforce its own supported limits.

## Exact source lineage and identity

Each chunk contains:

| Field | Meaning |
|---|---|
| `document_id`, `revision` | Original document identity |
| `source_ref` | Unresolved original source reference |
| `content_sha256` | SHA-256 of the entire original artifact, not just the passage |
| `config` | Frozen maximum, overlap, algorithm, algorithm version, and `configuration_id` |
| `ordinal` | Zero-based position in the emitted tuple |
| `start_byte`, `end_byte` | Half-open interval `[start_byte, end_byte)` in the original bytes |
| `text` | Exact UTF-8 decoded source slice, excluded from the dataclass repr |
| `chunk_id` | Deterministic SHA-256 identity |

For every output chunk:

```python
artifact.content[chunk.start_byte : chunk.end_byte].decode("utf-8") == chunk.text
```

The implementation decodes the document and builds a code-point-to-byte-offset
index once by scanning validated UTF-8 byte boundaries. It does not repeatedly
encode the whole document or its prefixes. Construction of each chunk validates
and decodes its selected byte slice through one path, including direct construction.
Offsets, nonnegative ordinal, nonblank text, and maximum character size are checked;
lineage, text, and IDs are derived rather than supplied independently. Decoder
errors are replaced outside their handler so rejected source bytes are not retained
in exception context. Direct construction validates a source slice; only
`chunk_document` establishes the complete window sequence and contiguous ordinals.

Identity encoding is precisely ASCII JSON with `ensure_ascii=True` and separators
`(',', ':')`, no added whitespace, preserving array order. Hash these arrays:

```text
configuration_id = SHA256([
  "fourgoats.chunking-config", algorithm, algorithm_version,
  max_characters, overlap_characters
])
chunk_id = SHA256([
  "fourgoats.document-chunk", document_id, revision, source_ref,
  content_sha256, configuration_id, ordinal, start_byte, end_byte
])
```

The notation means hashing the encoded JSON bytes, not the displayed pseudocode.
IDs are lowercase hexadecimal digests. JSON array positions and escaping distinguish
values containing delimiters, quotes, NUL, or non-ASCII characters. No publication
ID, clock, random value, Python hash, or environment value enters the identity.
Changes to document/revision, source reference, entire content, config, algorithm
version, or interval change the identity inputs. An unchanged passage gets a new
ID when any other part of its original document changes. Equal text at distinct
source intervals also has distinct identities.

Algorithm/version are captured in config construction from this implementation,
not selectable names for unimplemented algorithms. Advance the version for changes
to windows, whitespace handling, offset conventions, encoding, or ID behavior.
This module does not dispatch older versions. Other metadata fields are not hashed
into a chunk ID; these IDs identify source transformations, not complete publication
records, metadata integrity, or authorization. Later persistence must bind them to
the authoritative publication record.

## Synthetic walkthrough

Run from the repository root after dependency synchronization:

```powershell
uv run --locked --no-sync python examples/chunk_document.py
```

The example explicitly loads the existing `examples/documents/product.metadata.json`
and `product.md` synthetic fixtures. It never follows `source_ref`. The fixture
states that it supplies no real 4goats product facts. It builds an artifact, uses
`ChunkingConfig(max_characters=80, overlap_characters=20)`, and prints each identity,
offset, and recovered passage. Unicode escapes are used only for terminal display
so the example also runs with legacy Windows output encodings.

For the current LF fixture bytes, document `synthetic-product-overview`, revision
`rev-a`, source reference `synthetic:product-overview:rev-a`, the first chunk is:

```text
ordinal: 0
byte interval: [0, 136)
code points: 80
content_sha256: 23676ba4b9fc44ce34d4a9cfd62a99c1c54f97d3ec8f84fa627b4116048776e8
configuration_id: 3bc4dfcff40c4ba91d586e1ae877f644ddfdaeb96518f4b2d19b4ca5e49c9aca
chunk_id: 50cf739a57ccb748db5b90ca47f3150901b1d418805eda75cefacfd3af8b7879
text: "# مثال اصطناعي: وثيقة منتج\n\nهذه fixture لاختبار عقد الوثائق فقط. يفترض هذا المثا"
```

Recover it with `artifact.content[0:136].decode('utf-8')`. Byte 136 differs from
code-point 80 because Arabic characters occupy multiple UTF-8 bytes. The script
asserts recovery for every chunk and prints offsets computed from its actual input.
Changing a checkout's LF to CRLF changes the source digest, offsets, and IDs;
the chunker preserves whichever exact bytes it receives.

Overlap repeats boundary context: for a nonblank ASCII source `abcdefg` with
maximum 4 and overlap 2, the passages are `abcd`, `cdef`, `efg`, with byte intervals
`[0,4)`, `[2,6)`, `[4,7)`. This can help later retrieval retain nearby context, but
duplicates text and increases chunk count, storage, embedding work, and retrieved
context cost. With zero overlap the windows abut. After whitespace-only windows
are skipped, adjacent emitted chunks need not share the configured overlap.

The output is materialized as a tuple, with one byte-offset index entry per source
code point. Large documents and overlap near the maximum increase memory and
processing cost. No latency, capacity, semantic quality, or retrieval-quality claim
is made. Future evaluation should compare Arabic/mixed-language questions, evidence
coverage, split passages, duplicated results, and answerability before tuning or
replacing this baseline.

## Step 04B authority requirements

Chunks can be made from approved, draft, internal, or withdrawn-source artifacts.
Their existence, IDs, and metadata do not establish current publication authority.
Step 04B must:

1. Obtain source artifacts through the authoritative catalog and inspect current
   publication state, rather than accepting a caller's approval claim.
2. Bind each persisted chunk set to its publication and chunking configuration,
   preserving original artifact lineage.
3. Recheck current publication state before committing ingestion results, with
   concurrency control that prevents stale work from making withdrawn content
   available. A check followed by an unguarded write is insufficient.
4. Enforce current publication state and request eligibility during retrieval,
   including visibility, validity times, platform, and release constraints.

These persistence and retrieval operations are not implemented in Step 04A.
There are no embeddings, vector storage, generation, workers, new HTTP endpoints,
database changes, or deployment changes.
