"""Walk through chunk lineage using only the repository's synthetic product fixture."""

from pathlib import Path

from fourgoats_assistant.document_artifact import build_document_artifact
from fourgoats_assistant.document_chunking import ChunkingConfig, chunk_document
from fourgoats_assistant.document_metadata import DocumentMetadata


def main() -> None:
    # Explicit trusted fixture paths; never interpret source_ref as a path or URL.
    fixtures = Path(__file__).resolve().parent / "documents"
    metadata = DocumentMetadata.model_validate_json(
        (fixtures / "product.metadata.json").read_bytes()
    )
    artifact = build_document_artifact(metadata, (fixtures / "product.md").read_bytes())
    config = ChunkingConfig(max_characters=80, overlap_characters=20)
    chunks = chunk_document(artifact, config)
    print(f"Synthetic document: {metadata.document_id} / {metadata.revision}")
    print(f"Source reference (opaque): {metadata.source_ref}")
    print(f"Original content SHA-256: {artifact.content_sha256}")
    print(f"Algorithm: {config.algorithm} / {config.algorithm_version}")
    print(f"Configuration ID: {config.configuration_id}")
    print(f"Chunks: {len(chunks)}")
    for chunk in chunks:
        recovered = artifact.content[chunk.start_byte : chunk.end_byte].decode("utf-8")
        assert recovered == chunk.text
        print(
            f"{chunk.ordinal}: bytes [{chunk.start_byte}, {chunk.end_byte}), "
            f"{len(chunk.text)} code points, ID {chunk.chunk_id}"
        )
        # Escape only terminal display for Windows legacy encodings; source text stays exact.
        print(ascii(recovered))


if __name__ == "__main__":
    main()
