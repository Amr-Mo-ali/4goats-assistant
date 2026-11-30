"""Read one bounded chat snapshot using the composition root's owned SDK client."""

from typing import Any, Literal, cast

from fourgoats_assistant.modules.answering._application.prompts import BundledPromptProvider
from fourgoats_assistant.modules.answering.contracts import (
    PromptIdentity,
    PromptMessage,
    PromptSnapshot,
    PromptUnavailable,
    prompt_digest,
)


class LangfusePromptProvider:
    def __init__(
        self, client: Any, *, name: str, label: str | None = None, version: int | None = None
    ) -> None:
        self.client, self.name, self.label, self.version = client, name, label, version

    def resolve(self) -> PromptSnapshot:
        import httpx
        from langfuse.model import ChatPromptClient

        failed = False
        try:
            # Labels are fresh; pinned immutable versions may use the SDK cache.
            prompt = self.client.get_prompt(
                self.name,
                type="chat",
                label=self.label,
                version=self.version,
                cache_ttl_seconds=60 if self.version is not None else 0,
                max_retries=0,
                fetch_timeout_seconds=3,
            )
            if (
                not isinstance(prompt, ChatPromptClient)
                or prompt.is_fallback
                or prompt.name != self.name
                or type(prompt.version) is not int
                or prompt.version < 1
                or (self.version is not None and prompt.version != self.version)
                or type(prompt.prompt) is not list
            ):
                raise PromptUnavailable()
            messages = []
            for message in prompt.prompt:
                if (
                    type(message) is not dict
                    or set(message) - {"role", "content", "type"}
                    or not {"role", "content"} <= set(message)
                    or message.get("type", "message") != "message"
                ):
                    raise PromptUnavailable()
                value = cast(dict[str, Any], message)
                messages.append(
                    PromptMessage(cast(Literal["system", "user"], value["role"]), value["content"])
                )
            immutable = tuple(messages)
            return PromptSnapshot(
                immutable,
                PromptIdentity(self.name, prompt.version, prompt_digest(immutable), "langfuse"),
            )
        except httpx.TransportError:
            # Only network/timeout failures get the exact compatible local policy.
            return BundledPromptProvider(fallback=True).resolve()
        except Exception:
            failed = True
        # Avoid retaining raw SDK payloads or secrets as chained exceptions.
        if failed:
            raise PromptUnavailable()
        raise PromptUnavailable()
