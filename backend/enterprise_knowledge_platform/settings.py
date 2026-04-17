from __future__ import annotations

import os
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Iterable
from collections.abc import Mapping


DOMAIN_NAMES = ("ingestion", "retrieval", "answer", "operations", "evaluation")
DOMAIN_NAME_SET = frozenset(DOMAIN_NAMES)


class DeploymentEnvironment(StrEnum):
    DEVELOPMENT = "dev"
    TEST = "test"
    PRODUCTION = "prod"


def _parse_domain_list(raw_value: str | None, *, default: frozenset[str]) -> frozenset[str]:
    if raw_value is None:
        return default
    values = frozenset(part.strip() for part in raw_value.split(",") if part.strip())
    return values or default


def _parse_environment_list(
    raw_value: str | None,
    *,
    default: frozenset[DeploymentEnvironment],
) -> frozenset[DeploymentEnvironment]:
    if raw_value is None:
        return default
    values = frozenset(
        DeploymentEnvironment(part.strip())
        for part in raw_value.split(",")
        if part.strip()
    )
    return values or default


@dataclass(frozen=True, slots=True)
class EnvironmentTargets:
    environment: DeploymentEnvironment
    config_source: str
    storage_namespace: str
    index_namespace: str

    @classmethod
    def for_environment(
        cls,
        environment: DeploymentEnvironment,
        *,
        config_source: str,
        storage_namespace: str | None = None,
        index_namespace: str | None = None,
    ) -> "EnvironmentTargets":
        resolved_storage_namespace = storage_namespace or f"ekp-{environment.value}-storage"
        resolved_index_namespace = index_namespace or f"ekp-{environment.value}-index"
        cls._validate_namespace(
            environment=environment,
            namespace=resolved_storage_namespace,
            purpose="storage",
        )
        cls._validate_namespace(
            environment=environment,
            namespace=resolved_index_namespace,
            purpose="index",
        )
        return cls(
            environment=environment,
            config_source=config_source,
            storage_namespace=resolved_storage_namespace,
            index_namespace=resolved_index_namespace,
        )

    @staticmethod
    def _validate_namespace(
        *,
        environment: DeploymentEnvironment,
        namespace: str,
        purpose: str,
    ) -> None:
        expected_prefix = f"ekp-{environment.value}-"
        if not namespace.startswith(expected_prefix):
            raise ValueError(
                f"{purpose} namespace '{namespace}' must start with '{expected_prefix}' "
                f"for environment '{environment.value}'."
            )


@dataclass(frozen=True, slots=True)
class AppSettings:
    environment: DeploymentEnvironment = DeploymentEnvironment.DEVELOPMENT
    enabled_domains: frozenset[str] = field(default_factory=lambda: DOMAIN_NAME_SET)
    preview_domains: frozenset[str] = field(default_factory=frozenset)
    manual_operation_environments: frozenset[DeploymentEnvironment] = field(
        default_factory=lambda: frozenset(DeploymentEnvironment)
    )
    manual_operation_confirmation_environments: frozenset[DeploymentEnvironment] = field(
        default_factory=lambda: frozenset(DeploymentEnvironment)
    )
    config_source: str = "defaults"
    targets: EnvironmentTargets | None = None
    api_prefix: str = "/api/v1"
    title: str = "Enterprise Knowledge Platform"
    version: str = "0.1.0"

    def __post_init__(self) -> None:
        unknown_domains = (self.enabled_domains | self.preview_domains) - DOMAIN_NAME_SET
        if unknown_domains:
            invalid = ", ".join(sorted(unknown_domains))
            raise ValueError(f"Unknown domains configured: {invalid}")
        if self.preview_domains and self.environment != DeploymentEnvironment.DEVELOPMENT:
            raise ValueError("Preview domains may only be enabled in the development environment.")
        resolved_targets = self.targets or EnvironmentTargets.for_environment(
            self.environment,
            config_source=self.config_source,
        )
        if resolved_targets.environment != self.environment:
            raise ValueError("Targets must use the same environment as the application settings.")
        object.__setattr__(self, "targets", resolved_targets)

    @property
    def effective_enabled_domains(self) -> frozenset[str]:
        return self.enabled_domains | self.preview_domains

    @property
    def ordered_enabled_domains(self) -> tuple[str, ...]:
        return tuple(domain for domain in DOMAIN_NAMES if domain in self.effective_enabled_domains)

    @classmethod
    def with_enabled_domains(
        cls,
        domains: Iterable[str],
        *,
        environment: DeploymentEnvironment = DeploymentEnvironment.DEVELOPMENT,
    ) -> "AppSettings":
        return cls(environment=environment, enabled_domains=frozenset(domains))

    @classmethod
    def for_environment(cls, environment: DeploymentEnvironment) -> "AppSettings":
        return cls(environment=environment)

    def targets_for_environment(self, environment: DeploymentEnvironment) -> EnvironmentTargets:
        if environment == self.environment:
            return self.targets
        return EnvironmentTargets.for_environment(
            environment,
            config_source=self.config_source,
        )

    def is_manual_operation_enabled(self, environment: DeploymentEnvironment) -> bool:
        return environment in self.manual_operation_environments

    def requires_manual_operation_confirmation(self, environment: DeploymentEnvironment) -> bool:
        return environment in self.manual_operation_confirmation_environments

    @classmethod
    def from_env(cls) -> "AppSettings":
        return cls.from_mapping(os.environ)

    @classmethod
    def from_mapping(cls, values: Mapping[str, str]) -> "AppSettings":
        environment = DeploymentEnvironment(values.get("EKP_ENV", DeploymentEnvironment.DEVELOPMENT.value))
        config_source = values.get("EKP_CONFIG_SOURCE", "environment-variables")
        enabled_domains = _parse_domain_list(
            values.get("EKP_ENABLED_DOMAINS"),
            default=DOMAIN_NAME_SET,
        )
        preview_domains = _parse_domain_list(
            values.get("EKP_PREVIEW_DOMAINS"),
            default=frozenset(),
        )
        manual_operation_environments = _parse_environment_list(
            values.get("EKP_MANUAL_OPERATION_ENVIRONMENTS"),
            default=frozenset(DeploymentEnvironment),
        )
        manual_operation_confirmation_environments = _parse_environment_list(
            values.get("EKP_MANUAL_OPERATION_CONFIRMATION_ENVIRONMENTS"),
            default=frozenset(DeploymentEnvironment),
        )
        targets = EnvironmentTargets.for_environment(
            environment,
            config_source=config_source,
            storage_namespace=values.get("EKP_STORAGE_NAMESPACE"),
            index_namespace=values.get("EKP_INDEX_NAMESPACE"),
        )
        return cls(
            environment=environment,
            enabled_domains=enabled_domains,
            preview_domains=preview_domains,
            manual_operation_environments=manual_operation_environments,
            manual_operation_confirmation_environments=manual_operation_confirmation_environments,
            config_source=config_source,
            targets=targets,
        )
