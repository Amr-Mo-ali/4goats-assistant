"""Pure tracing configuration values and unchanged validation; no environment loading."""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from urllib.parse import urlsplit


class TracingConfigurationError(Exception):
    def __init__(self, category: str) -> None:
        self.category = category
        super().__init__("tracing configuration unavailable: " + category)


@dataclass(frozen=True, slots=True)
class TracingConfig:
    enabled: bool = False
    public_key: str = field(default="", repr=False)
    secret_key: str = field(default="", repr=False)
    base_url: str = field(default="", repr=False)
    server_version: str = ""
    sample_rate: float = 1.0
    capture_content: bool = False
    environment: str = "local"
    release: str = "0.1.0"

    @classmethod
    def from_mapping(cls, values: Mapping[str, str]) -> "TracingConfig":
        enabled = values.get("FOURGOATS_TRACING_ENABLED", "false").lower()
        if enabled in ("false", "0", ""):
            return cls()
        if enabled not in ("true", "1"):
            raise TracingConfigurationError("invalid_enabled_flag")
        public, secret, base = (
            values.get(name, "")
            for name in ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_BASE_URL")
        )
        if not all((public, secret, base)):
            raise TracingConfigurationError("missing_project_configuration")
        url = urlsplit(base)
        if (
            url.username
            or url.password
            or url.query
            or url.fragment
            or url.path not in ("", "/")
            or not url.hostname
            or (
                url.scheme != "https"
                and not (url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1"))
            )
        ):
            raise TracingConfigurationError("invalid_base_url")
        version = values.get("LANGFUSE_SERVER_VERSION", "")
        cloud = url.hostname in (
            "cloud.langfuse.com",
            "us.cloud.langfuse.com",
            "jp.cloud.langfuse.com",
            "hipaa.cloud.langfuse.com",
        )
        match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version)
        if not cloud and (match is None or tuple(map(int, match.groups())) < (4, 59, 0)):
            raise TracingConfigurationError("unconfirmed_or_incompatible_server")
        rate: float | None = None
        try:
            rate = float(values.get("LANGFUSE_SAMPLE_RATE", "1"))
        except ValueError:
            pass
        if rate is None or not math.isfinite(rate) or not 0 <= rate <= 1:
            raise TracingConfigurationError("invalid_sample_rate")
        content = values.get("FOURGOATS_TRACE_CONTENT", "false").lower()
        if content not in ("true", "false", "1", "0"):
            raise TracingConfigurationError("invalid_content_flag")
        environment = values.get("FOURGOATS_ENVIRONMENT", "local")
        release = values.get("FOURGOATS_APP_RELEASE", "0.1.0")
        if (
            environment not in ("local", "test", "production")
            or re.fullmatch(r"[A-Za-z0-9._-]{1,80}", release) is None
        ):
            raise TracingConfigurationError("invalid_deployment_metadata")
        if any(
            len(value) > 512 or any(char.isspace() for char in value) for value in (public, secret)
        ):
            raise TracingConfigurationError("invalid_project_credentials")
        return cls(
            True,
            public,
            secret,
            base.rstrip("/"),
            version,
            rate,
            content in ("true", "1"),
            environment,
            release,
        )
