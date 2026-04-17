from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable


DOMAIN_NAMES = ("ingestion", "retrieval", "answer", "operations", "evaluation")
DOMAIN_NAME_SET = frozenset(DOMAIN_NAMES)


@dataclass(frozen=True, slots=True)
class AppSettings:
    enabled_domains: frozenset[str] = field(default_factory=lambda: DOMAIN_NAME_SET)
    api_prefix: str = "/api/v1"
    title: str = "Enterprise Knowledge Platform"
    version: str = "0.1.0"

    def __post_init__(self) -> None:
        unknown_domains = self.enabled_domains - DOMAIN_NAME_SET
        if unknown_domains:
            invalid = ", ".join(sorted(unknown_domains))
            raise ValueError(f"Unknown domains configured: {invalid}")

    @property
    def ordered_enabled_domains(self) -> tuple[str, ...]:
        return tuple(domain for domain in DOMAIN_NAMES if domain in self.enabled_domains)

    @classmethod
    def with_enabled_domains(cls, domains: Iterable[str]) -> "AppSettings":
        return cls(enabled_domains=frozenset(domains))
