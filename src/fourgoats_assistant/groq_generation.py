"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.answering._adapters.groq import ENDPOINT as ENDPOINT
from fourgoats_assistant.modules.answering._adapters.groq import SYSTEM_PROMPT as SYSTEM_PROMPT
from fourgoats_assistant.modules.answering._adapters.groq import GroqGenerator as GroqGenerator
from fourgoats_assistant.modules.answering._adapters.groq import GroqProfile as GroqProfile
from fourgoats_assistant.modules.answering._adapters.groq import _metadata_text as _metadata_text
from fourgoats_assistant.modules.answering._adapters.groq import _NoPayloadLogs as _NoPayloadLogs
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
