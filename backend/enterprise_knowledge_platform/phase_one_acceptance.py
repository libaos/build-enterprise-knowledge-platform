from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class AcceptanceStage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order: int = Field(ge=1)
    capability: str = Field(min_length=1)
    rationale: str = Field(min_length=1)


class AcceptanceGate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area: str = Field(min_length=1)
    required_checks: list[str] = Field(default_factory=list)


class PhaseOneAcceptanceContract(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str = Field(min_length=1)
    goals: list[str] = Field(default_factory=list)
    non_goals: list[str] = Field(default_factory=list)
    phase_sequence: list[AcceptanceStage] = Field(default_factory=list)
    gates: list[AcceptanceGate] = Field(default_factory=list)
    cross_cutting_checks: list[str] = Field(default_factory=list)


def build_phase_one_acceptance_contract() -> PhaseOneAcceptanceContract:
    return PhaseOneAcceptanceContract(
        version="phase-one-v1",
        goals=[
            "Translate the architecture discussion into an implementable phased delivery plan.",
            "Keep ingestion, retrieval, answer, operations, and evaluation on shared contracts and models.",
            "Treat observability, traceability, environment isolation, and refusal safety as first-class requirements.",
            "Preserve extension space for multi-step retrieval without making it a phase-one prerequisite.",
        ],
        non_goals=[
            "Selecting a concrete vector database, search engine, queue, or LLM vendor.",
            "Designing the final frontend page or console visual structure.",
            "Enumerating every REST endpoint, table, and worker implementation detail up front.",
            "Making multi-agent orchestration a mandatory phase-one deliverable.",
        ],
        phase_sequence=[
            AcceptanceStage(
                order=1,
                capability="platform_foundation",
                rationale="The platform must establish the FastAPI skeleton, shared contracts, environment isolation, and trace standards first.",
            ),
            AcceptanceStage(
                order=2,
                capability="knowledge_ingestion",
                rationale="Reliable document and version records are required before downstream retrieval or operations can be trusted.",
            ),
            AcceptanceStage(
                order=3,
                capability="retrieval",
                rationale="Retrieval quality must be stable before answer generation can claim evidence-backed behavior.",
            ),
            AcceptanceStage(
                order=4,
                capability="answer",
                rationale="Structured answer envelopes and refusal logic depend on stable retrieval evidence.",
            ),
            AcceptanceStage(
                order=5,
                capability="operations",
                rationale="Operations APIs should land after the underlying objects and traces they inspect already exist.",
            ),
            AcceptanceStage(
                order=6,
                capability="evaluation",
                rationale="Evaluation, bad-case replay, and quality analysis require persisted traces and domain records from the earlier stages.",
            ),
        ],
        gates=[
            AcceptanceGate(
                area="knowledge_ingestion",
                required_checks=[
                    "Document, version, source, and ingestion-job records are queryable and append-only where history matters.",
                    "Supported source contracts preserve shared metadata before content enters retrieval or answer flows.",
                ],
            ),
            AcceptanceGate(
                area="retrieval",
                required_checks=[
                    "The retrieval pipeline exposes normalization, filtering, multi-granularity recall, and rerank metadata.",
                    "Environment, department, document-type, lifecycle, and permission filters execute before expensive ranking work.",
                ],
            ),
            AcceptanceGate(
                area="answer",
                required_checks=[
                    "Both retrieval-only and retrieval-generation modes return the shared answer envelope.",
                    "Refusal behavior covers insufficient evidence, conflicting evidence, and unauthorized-scope cases.",
                ],
            ),
            AcceptanceGate(
                area="operations",
                required_checks=[
                    "Operations can inspect inventory, traces, failures, bad cases, and evaluation history without reconstructing them from raw logs.",
                    "Manual operations require explicit target-environment confirmation and remain isolated to that environment.",
                ],
            ),
            AcceptanceGate(
                area="evaluation",
                required_checks=[
                    "Evaluation datasets, runs, metric results, and bad cases are persisted as append-only history.",
                    "Phase-one evaluation can support repeated runs, historical comparison, and bad-case replay inputs.",
                ],
            ),
        ],
        cross_cutting_checks=[
            "Environment isolation must stay explicit across configuration, storage targets, index targets, and manual operations.",
            "Trace continuity must connect ingestion, retrieval, answer, operations, and evaluation records.",
            "Rollback and rebuild actions must preserve canonical document history instead of overwriting the source of truth.",
        ],
    )
