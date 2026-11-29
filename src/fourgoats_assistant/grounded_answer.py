"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.answering._application.answer import (
    DEFAULT_CONTEXT_LIMITS as DEFAULT_CONTEXT_LIMITS,
)
from fourgoats_assistant.modules.answering._application.answer import (
    DEFAULT_READ_LIMITS as DEFAULT_READ_LIMITS,
)
from fourgoats_assistant.modules.answering._application.answer import (
    GroundedAnswerService as GroundedAnswerService,
)
from fourgoats_assistant.modules.answering._application.answer import build_context as build_context
from fourgoats_assistant.modules.answering._application.answer import (
    recheck_context as recheck_context,
)
from fourgoats_assistant.modules.answering.ports import AnswerGenerator as AnswerGenerator
from fourgoats_assistant.modules.retrieval.ports import AnswerRetriever as AnswerRetriever
