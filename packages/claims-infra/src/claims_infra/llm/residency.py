"""Residency guard: claim data may go only to providers that process it in an allowed region.

The guard cannot see inside a provider's data centre. What it does is make the decision explicit
and impossible to bypass by accident: each provider account declares where it processes data
(LLM_REGION_<PROVIDER>), the allow-list records what the client approved (LLM_ALLOWED_REGIONS),
and the gateway refuses to start if any route, fallbacks included, could cross that line.
"""

from dataclasses import dataclass

from claims_infra.errors import ResidencyError


@dataclass(frozen=True)
class ResidencyGuard:
    allowed_regions: frozenset[str]

    def check(self, provider: str, region: str) -> None:
        if region not in self.allowed_regions:
            allowed = ", ".join(sorted(self.allowed_regions)) or "none"
            raise ResidencyError(
                f"{provider} processes data in {region!r}, outside the allowed regions ({allowed})"
            )
