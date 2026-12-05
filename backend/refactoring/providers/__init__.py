"""Provider registry and the bounded patch-generation transport contract."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class Failure(StrEnum):
    CONTEXT_REQUIRED = "CONTEXT_REQUIRED"
    EGRESS_DENIED = "EGRESS_DENIED"
    COST_UNVERIFIED = "COST_UNVERIFIED"
    TOKEN_LIMIT = "TOKEN_LIMIT"
    TIMEOUT = "TIMEOUT"
    RATE_LIMIT = "RATE_LIMIT"
    PROVIDER_ERROR = "PROVIDER_ERROR"
    INVALID_RESPONSE = "INVALID_RESPONSE"
    INVALID_PATCH = "INVALID_PATCH"


class GenerationFailed(Exception):
    def __init__(
        self, failure: Failure, *, retry_after: int | None = None,
        http_status: int | None = None,
    ):
        super().__init__(failure.value)
        self.failure = failure
        self.retry_after = retry_after
        self.http_status = http_status


@dataclass(frozen=True, slots=True, repr=False)
class Generation:
    content: str
    prompt_tokens: int
    completion_tokens: int
    response_id: str


class Provider(Protocol):
    name: str
    model: str
    max_parallel: int

    async def generate(
        self, prompt: str, *, max_prompt_tokens: int, max_completion_tokens: int,
    ) -> Generation: ...


class ProviderRegistry:
    """Constructed by trusted workers. Request content cannot register adapters."""

    def __init__(self, *providers: Provider):
        self._providers = {provider.name: provider for provider in providers}
        if len(self._providers) != len(providers):
            raise ValueError("Duplicate patch provider names.")

    def get(self, name: str) -> Provider:
        try:
            return self._providers[name]
        except KeyError:
            raise GenerationFailed(Failure.EGRESS_DENIED) from None
