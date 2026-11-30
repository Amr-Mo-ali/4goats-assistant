"""Construct explicit answer dependencies while preserving their original loading order."""

from fourgoats_assistant.bootstrap.credentials import project_groq_key
from fourgoats_assistant.bootstrap.prompts import PromptConfig, compose_prompts
from fourgoats_assistant.bootstrap.retrieval import compose_retriever
from fourgoats_assistant.bootstrap.telemetry import project_tracing_values
from fourgoats_assistant.modules.answering._adapters.groq import GroqGenerator
from fourgoats_assistant.modules.answering.api import GroundedAnswerService
from fourgoats_assistant.modules.knowledge._adapters.postgres_catalog import (
    PostgresPublicationCatalog,
)
from fourgoats_assistant.modules.knowledge._adapters.postgres_chunks import PostgresChunkSetCatalog
from fourgoats_assistant.modules.knowledge.ports import GuardedChunkReader
from fourgoats_assistant.modules.retrieval.contracts import RevisionScope
from fourgoats_assistant.modules.retrieval.ports import AnswerRetriever
from fourgoats_assistant.observability.contracts import NO_TELEMETRY, Telemetry


def compose_answer_dependencies(
    backend: str, scope: RevisionScope, *, schema: str, telemetry: Telemetry = NO_TELEMETRY
) -> tuple[AnswerRetriever, GuardedChunkReader]:
    reader = PostgresChunkSetCatalog(PostgresPublicationCatalog(schema=schema))
    retriever = compose_retriever(backend, reader, scope, telemetry=telemetry)
    return retriever, reader


def compose_answer_service(
    retriever: AnswerRetriever,
    reader: GuardedChunkReader,
    *,
    project_env: bool = False,
    telemetry: Telemetry = NO_TELEMETRY,
    prompt_config: PromptConfig | None = None,
) -> GroundedAnswerService:
    return GroundedAnswerService(
        retriever,
        reader,
        GroqGenerator(
            project_groq_key(project_env=project_env),
            telemetry=telemetry,
            prompts=compose_prompts(
                prompt_config
                if prompt_config is not None
                else PromptConfig.from_mapping(project_tracing_values(project_env=project_env)),
                telemetry,
            ),
        ),
        telemetry=telemetry,
    )
