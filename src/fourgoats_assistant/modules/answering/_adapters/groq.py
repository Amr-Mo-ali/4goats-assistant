"""Explicit opt-in official Groq SDK boundary; no clients or credentials at import."""

import importlib
import logging
import math
import re
from dataclasses import dataclass
from time import perf_counter
from typing import TYPE_CHECKING

from fourgoats_assistant.modules.answering._application.prompts import (
    SYSTEM_PROMPT as SYSTEM_PROMPT,
)
from fourgoats_assistant.modules.answering._application.prompts import (
    BundledPromptProvider,
)
from fourgoats_assistant.modules.answering.contracts import (
    AnswerError,
    EvidenceContext,
    GenerationDraft,
    GenerationMetadata,
    response_schema,
)
from fourgoats_assistant.modules.answering.contracts import (
    GenerationContextRejected as GenerationContextRejected,
)
from fourgoats_assistant.modules.answering.contracts import (
    GenerationProviderFailure as GenerationProviderFailure,
)
from fourgoats_assistant.modules.answering.contracts import (
    GenerationRateLimited as GenerationRateLimited,
)
from fourgoats_assistant.modules.answering.contracts import GenerationRefused as GenerationRefused
from fourgoats_assistant.modules.answering.contracts import GenerationTimeout as GenerationTimeout
from fourgoats_assistant.modules.answering.contracts import (
    GenerationTruncated as GenerationTruncated,
)
from fourgoats_assistant.modules.answering.contracts import (
    GenerationUnauthorized as GenerationUnauthorized,
)
from fourgoats_assistant.modules.answering.contracts import (
    GenerationUnavailable as GenerationUnavailable,
)
from fourgoats_assistant.modules.answering.contracts import (
    MissingGenerationCredentials as MissingGenerationCredentials,
)
from fourgoats_assistant.modules.answering.ports import PromptProvider
from fourgoats_assistant.observability.contracts import NO_TELEMETRY, Observation, Telemetry

if TYPE_CHECKING:
    import httpx as httpx_types

ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"


@dataclass(frozen=True, slots=True)
class GroqProfile:
    model: str = "openai/gpt-oss-20b"
    max_completion_tokens: int = 1024
    timeout_seconds: float = 30.0

    def __post_init__(self) -> None:
        if (
            self.model != "openai/gpt-oss-20b"
            or type(self.max_completion_tokens) is not int
            or not 1 <= self.max_completion_tokens <= 1024
            or type(self.timeout_seconds) not in (float, int)
            or not math.isfinite(self.timeout_seconds)
            or not 0 < self.timeout_seconds <= 60
        ):
            raise GenerationProviderFailure()


class _NoPayloadLogs(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        return False


def _metadata_text(value: object, *, optional: bool = False) -> str | None:
    if optional and value is None:
        return None
    if type(value) is not str or re.fullmatch(r"[A-Za-z0-9_./:-]{1,256}", value) is None:
        raise GenerationProviderFailure()
    return value


class GroqGenerator:
    def __init__(
        self,
        api_key: str | None,
        *,
        profile: GroqProfile = GroqProfile(),
        transport: "httpx_types.BaseTransport | None" = None,
        telemetry: Telemetry = NO_TELEMETRY,
        prompts: PromptProvider | None = None,
    ) -> None:
        self._api_key, self.profile, self._transport = api_key, profile, transport
        self.telemetry = telemetry
        self.prompts = prompts if prompts is not None else BundledPromptProvider()
        telemetry.exclude_secret(api_key)

    def generate(self, context: EvidenceContext) -> GenerationDraft:
        key = self._api_key
        if type(key) is not str or not key.strip():
            raise MissingGenerationCredentials()
        libraries = None
        try:
            libraries = importlib.import_module("groq"), importlib.import_module("httpx")
        except ImportError:
            pass
        if libraries is None:
            raise GenerationUnavailable()
        groq, httpx = libraries
        # SDK DEBUG logs include request JSON and raw error details. Suppress only these
        # two pinned SDK payload loggers, including when GROQ_LOG=debug is inherited.
        for name in ("groq._base_client", "groq._response"):
            logger = logging.getLogger(name)
            if not any(isinstance(item, _NoPayloadLogs) for item in logger.filters):
                logger.addFilter(_NoPayloadLogs())

        snapshot = self.prompts.resolve()
        messages = snapshot.compile(context.payload)
        generation_observation: Observation | None = None

        def guard(request: "httpx_types.Request") -> None:
            nonlocal generation_observation
            if str(request.url) != ENDPOINT or request.method != "POST":
                raise GenerationProviderFailure()
            # Ignore SDK environment custom headers, proxies and redirects. Only the
            # explicit project key can authenticate this exact official endpoint.
            request.headers.clear()
            request.headers.update(
                {
                    "Authorization": "Bearer " + key,
                    "Content-Type": "application/json",
                    "Host": "api.groq.com",
                    "Content-Length": str(len(request.content)),
                    "X-Stainless-Raw-Response": "true",
                }
            )
            # Start only for an actual SDK HTTP request, after credential/runtime checks.
            generation_observation = self.telemetry.begin(
                "generate-answer",
                "generation",
                provider="groq",
                configured_model=self.profile.model,
                cost_status="unknown",
            )
            generation_observation.model(self.profile.model)
            identity = snapshot.identity
            generation_observation.prompt(
                name=identity.name,
                version=identity.version,
                digest=identity.digest,
                source=identity.source,
                fallback=identity.fallback,
            )

        failure: type[AnswerError] | None = None
        draft: GenerationDraft | None = None
        metadata: GenerationMetadata | None = None
        started = perf_counter()
        try:
            with httpx.Client(
                timeout=httpx.Timeout(self.profile.timeout_seconds, connect=5.0),
                trust_env=False,
                follow_redirects=False,
                transport=self._transport,
                event_hooks={"request": [guard]},
            ) as http:
                with groq.Groq(
                    api_key=key,
                    base_url="https://api.groq.com",
                    http_client=http,
                    max_retries=0,
                    timeout=httpx.Timeout(self.profile.timeout_seconds, connect=5.0),
                ) as client:
                    raw = client.chat.completions.with_raw_response.create(
                        model=self.profile.model,
                        messages=messages,
                        response_format={
                            "type": "json_schema",
                            "json_schema": {
                                "name": "grounded_claims_v1",
                                "strict": True,
                                "schema": response_schema(),
                            },
                        },
                        max_completion_tokens=self.profile.max_completion_tokens,
                        temperature=0,
                        reasoning_effort="low",
                        include_reasoning=False,
                        stream=False,
                        n=1,
                        tool_choice="none",
                    )
                    result = raw.parse()
                    usage = result.usage
                    counts = tuple(
                        getattr(usage, name, None)
                        for name in ("prompt_tokens", "completion_tokens", "total_tokens")
                    )
                    if any(
                        value is not None and (type(value) is not int or value < 0)
                        for value in counts
                    ):
                        raise GenerationProviderFailure()
                    request_id = raw.headers.get("x-request-id") or getattr(
                        getattr(result, "x_groq", None), "id", None
                    )
                    metadata = GenerationMetadata(
                        self.profile.model,
                        _metadata_text(result.model),
                        _metadata_text(request_id, optional=True),
                        _metadata_text(result.system_fingerprint, optional=True),
                        counts[0],
                        counts[1],
                        counts[2],
                        perf_counter() - started,
                        prompt_version=(
                            f"{snapshot.identity.name}/{snapshot.identity.version}"
                            if snapshot.identity.version is not None
                            else "grounded-answer/1"
                        ),
                        prompt=snapshot.identity,
                    )
                    if len(result.choices) != 1:
                        raise GenerationProviderFailure()
                    choice = result.choices[0]
                    if (
                        getattr(choice.message, "refusal", None)
                        or choice.finish_reason == "content_filter"
                    ):
                        failure = GenerationRefused
                    elif choice.finish_reason == "length":
                        failure = GenerationTruncated
                    elif (
                        choice.finish_reason != "stop"
                        or choice.message.tool_calls
                        or choice.message.function_call
                        or not isinstance(choice.message.content, str)
                    ):
                        failure = GenerationProviderFailure
                    else:
                        draft = GenerationDraft(choice.message.content, metadata)
        except groq.APITimeoutError:
            failure = GenerationTimeout
        except groq.APIStatusError as error:
            failure = {
                401: GenerationUnauthorized,
                403: GenerationUnauthorized,
                429: GenerationRateLimited,
                413: GenerationContextRejected,
                400: GenerationContextRejected,
                422: GenerationContextRejected,
            }.get(error.status_code, GenerationProviderFailure)
            # HTTP 400 also covers provider-generated JSON validation failures.
            # Use the pinned SDK's structured body, never diagnostic message text.
            if (
                error.status_code == 400
                and isinstance(error.body, dict)
                and isinstance(error.body.get("error"), dict)
                and error.body["error"].get("code") == "json_validate_failed"
            ):
                failure = GenerationProviderFailure
            safe_id = None
            try:
                safe_id = _metadata_text(error.response.headers.get("x-request-id"), optional=True)
            except AnswerError:
                pass
            metadata = GenerationMetadata(
                self.profile.model,
                None,
                safe_id,
                None,
                None,
                None,
                None,
                perf_counter() - started,
                prompt_version=(
                    f"{snapshot.identity.name}/{snapshot.identity.version}"
                    if snapshot.identity.version is not None
                    else "grounded-answer/1"
                ),
                prompt=snapshot.identity,
            )
        except Exception:
            if failure is None:
                failure = GenerationProviderFailure
        except BaseException as cancellation:
            if generation_observation is not None:
                generation_observation.error(cancellation)
            raise
        finally:
            if failure is not None and metadata is None:
                metadata = GenerationMetadata(
                    self.profile.model,
                    None,
                    None,
                    None,
                    None,
                    None,
                    None,
                    perf_counter() - started,
                    prompt_version=(
                        f"{snapshot.identity.name}/{snapshot.identity.version}"
                        if snapshot.identity.version is not None
                        else "grounded-answer/1"
                    ),
                    prompt=snapshot.identity,
                )
            if generation_observation is not None:
                if metadata is not None:
                    generation_observation.generation(metadata)
                if failure is not None:
                    generation_observation.error(failure())
                generation_observation.close()
        if failure is not None:
            raise failure(metadata)
        if draft is None:
            raise GenerationProviderFailure()
        return draft
