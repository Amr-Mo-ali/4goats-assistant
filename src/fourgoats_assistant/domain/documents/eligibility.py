"""Compatibility exports; canonical implementation belongs to its business module."""

from fourgoats_assistant.modules.knowledge._domain.documents.eligibility import (
    EligibilityDecision as EligibilityDecision,
)
from fourgoats_assistant.modules.knowledge._domain.documents.eligibility import (
    EligibilityReason as EligibilityReason,
)
from fourgoats_assistant.modules.knowledge._domain.documents.eligibility import (
    RequestContext as RequestContext,
)
from fourgoats_assistant.modules.knowledge._domain.documents.eligibility import (
    evaluate_eligibility as evaluate_eligibility,
)
