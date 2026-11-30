"""Explicit synchronous project CLI; trusted scope comes from a configuration file."""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from fourgoats_assistant.bootstrap.answering import (
    compose_answer_dependencies,
    compose_answer_service,
)
from fourgoats_assistant.bootstrap.paths import PROJECT_ROOT
from fourgoats_assistant.bootstrap.prompts import PromptConfig
from fourgoats_assistant.bootstrap.telemetry import create_telemetry, project_tracing_values
from fourgoats_assistant.modules.answering.api import render_answer
from fourgoats_assistant.modules.answering.contracts import (
    AnswerError,
    AnswerRequest,
    InvalidAnswerInput,
)
from fourgoats_assistant.modules.knowledge.contracts import (
    CatalogStorageError,
    ChunkReadBudgetExceeded,
    IngestionError,
    Platform,
    RequestContext,
    RevisionIdentity,
)
from fourgoats_assistant.modules.retrieval.contracts import (
    EmbeddingError,
    InvalidRetrievalInput,
    RetrievalRequest,
    RevisionScope,
)
from fourgoats_assistant.observability.contracts import NO_TELEMETRY

ROOT = PROJECT_ROOT


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", required=True, choices=("bm25", "e5"))
    parser.add_argument(
        "--live", required=True, action="store_true", help="Allow one Groq generation call."
    )
    parser.add_argument("--scope-file", type=Path, required=True)
    parser.add_argument("--configuration-id", required=True)
    parser.add_argument("--schema", default="fourgoats_publications")
    parser.add_argument("--question", required=True)
    parser.add_argument("--language", choices=("ar-EG", "en"), default="ar-EG")
    parser.add_argument("--platform", choices=[item.value for item in Platform], required=True)
    parser.add_argument("--version")
    parser.add_argument("--at", help="ISO timestamp; otherwise capture UTC once for this attempt.")
    parser.add_argument(
        "--project-env", action="store_true", help="Allow this repository's .env key."
    )
    args = parser.parse_args()
    failure: Exception | None = None
    telemetry = NO_TELEMETRY
    try:
        if args.scope_file.stat().st_size > 16_000:
            raise InvalidAnswerInput()
        identities = json.loads(args.scope_file.read_bytes())
        if type(identities) is not list or any(
            type(item) is not dict or set(item) != {"document_id", "revision"}
            for item in identities
        ):
            raise InvalidAnswerInput()
        scope = RevisionScope(tuple(RevisionIdentity(**item) for item in identities))
        prompt_config = PromptConfig.from_mapping(
            project_tracing_values(project_env=args.project_env)
        )
        telemetry = create_telemetry(
            project_env=args.project_env, prompt_management=prompt_config.source == "langfuse"
        )
        if telemetry.status not in ("disabled", "ready"):
            print("Tracing disabled: " + telemetry.status, file=sys.stderr)
        retriever, reader = compose_answer_dependencies(
            args.backend, scope, schema=args.schema, telemetry=telemetry
        )
        request = AnswerRequest(
            RetrievalRequest(
                args.question,
                RequestContext(platform=Platform(args.platform), version=args.version),
                datetime.fromisoformat(args.at) if args.at else datetime.now(UTC),
                args.configuration_id,
                top_k=3,
            ),
            args.language,
        )
        answer = compose_answer_service(
            retriever,
            reader,
            project_env=args.project_env,
            telemetry=telemetry,
            prompt_config=prompt_config,
        ).answer(request)
        print(render_answer(answer))
        return 0
    except (
        AnswerError,
        InvalidRetrievalInput,
        ChunkReadBudgetExceeded,
        EmbeddingError,
        IngestionError,
        CatalogStorageError,
        ValueError,
        OSError,
        TypeError,
    ) as error:
        failure = error
    finally:
        telemetry.shutdown()
    # Do not print validation errors or arbitrary input-bearing exception messages.
    print("Answer attempt failed: " + (type(failure).__name__), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
