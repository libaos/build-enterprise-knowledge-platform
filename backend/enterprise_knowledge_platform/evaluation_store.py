from __future__ import annotations

from collections import OrderedDict
from datetime import UTC, datetime
from uuid import uuid4

from .evaluation_models import (
    BadCaseRecord,
    BadCaseReplayRecord,
    BadCaseRegistration,
    EvaluationCaseResultInput,
    EvaluationCaseResultRecord,
    EvaluationDatasetCaseRecord,
    EvaluationDatasetDefinition,
    EvaluationDatasetRecord,
    EvaluationDatasetSnapshot,
    EvaluationMetricResultInput,
    EvaluationMetricResultRecord,
    EvaluationRunRecord,
    EvaluationRunRegistration,
    EvaluationRunStatus,
)


class EvaluationDatasetNotFoundError(KeyError):
    """Raised when an evaluation dataset is missing."""


class EvaluationDatasetCaseNotFoundError(KeyError):
    """Raised when an evaluation dataset case is missing."""


class EvaluationRunNotFoundError(KeyError):
    """Raised when an evaluation run is missing."""


class BadCaseNotFoundError(KeyError):
    """Raised when a bad case is missing."""


class EvaluationStore:
    def __init__(self) -> None:
        self.datasets: "OrderedDict[str, EvaluationDatasetRecord]" = OrderedDict()
        self.dataset_cases: "OrderedDict[str, EvaluationDatasetCaseRecord]" = OrderedDict()
        self.runs: "OrderedDict[str, EvaluationRunRecord]" = OrderedDict()
        self.metric_results: "OrderedDict[str, EvaluationMetricResultRecord]" = OrderedDict()
        self.case_results: "OrderedDict[str, EvaluationCaseResultRecord]" = OrderedDict()
        self.bad_cases: "OrderedDict[str, BadCaseRecord]" = OrderedDict()
        self.bad_case_replays: "OrderedDict[str, BadCaseReplayRecord]" = OrderedDict()

    def create_dataset(self, payload: EvaluationDatasetDefinition) -> EvaluationDatasetSnapshot:
        created_at = datetime.now(tz=UTC)
        dataset = EvaluationDatasetRecord(
            dataset_id=self._new_id("evalds"),
            environment=payload.environment,
            name=payload.name,
            description=payload.description,
            created_by=payload.created_by,
            source_label=payload.source_label,
            case_count=len(payload.cases),
            created_at=created_at,
        )
        cases = [
            EvaluationDatasetCaseRecord(
                dataset_case_id=self._new_id("evalcase"),
                dataset_id=dataset.dataset_id,
                question=case.question,
                expected_answer=case.expected_answer,
                expected_document_refs=case.expected_document_refs,
                question_type=case.question_type,
                department=case.department,
                classification=case.classification,
                document_type=case.document_type,
                evaluation_mode=case.evaluation_mode,
                created_at=created_at,
            )
            for case in payload.cases
        ]
        self.datasets[dataset.dataset_id] = dataset
        for case in cases:
            self.dataset_cases[case.dataset_case_id] = case
        return EvaluationDatasetSnapshot(dataset=dataset, cases=cases)

    def create_run(self, payload: EvaluationRunRegistration) -> EvaluationRunRecord:
        dataset = self.get_dataset(payload.dataset_id)
        started_at = payload.started_at or datetime.now(tz=UTC)
        completed_at = payload.completed_at
        if payload.status == EvaluationRunStatus.COMPLETED and completed_at is None:
            completed_at = started_at
        run = EvaluationRunRecord(
            run_id=self._new_id("evalrun"),
            dataset_id=dataset.dataset_id,
            environment=payload.environment,
            initiated_by=payload.initiated_by,
            trigger=payload.trigger,
            status=payload.status,
            git_commit=payload.git_commit,
            retrieval_config_fingerprint=payload.retrieval_config_fingerprint,
            rerank_config_fingerprint=payload.rerank_config_fingerprint,
            answer_config_fingerprint=payload.answer_config_fingerprint,
            case_count=dataset.case_count if payload.case_count is None else payload.case_count,
            started_at=started_at,
            completed_at=completed_at,
            created_at=started_at,
        )
        self.runs[run.run_id] = run
        return run

    def record_metric_result(
        self,
        *,
        run_id: str,
        payload: EvaluationMetricResultInput,
    ) -> EvaluationMetricResultRecord:
        self.get_run(run_id)
        metric_result = EvaluationMetricResultRecord(
            metric_result_id=self._new_id("metric"),
            run_id=run_id,
            metric_name=payload.metric_name,
            metric_category=payload.metric_category,
            metric_value=payload.metric_value,
            sample_size=payload.sample_size,
            dimension_name=payload.dimension_name,
            dimension_value=payload.dimension_value,
            summary=payload.summary,
            recorded_at=datetime.now(tz=UTC),
        )
        self.metric_results[metric_result.metric_result_id] = metric_result
        return metric_result

    def record_case_result(
        self,
        *,
        run_id: str,
        payload: EvaluationCaseResultInput,
    ) -> EvaluationCaseResultRecord:
        self.get_run(run_id)
        self.get_dataset_case(payload.dataset_case_id)
        case_result = EvaluationCaseResultRecord(
            case_result_id=self._new_id("caseres"),
            run_id=run_id,
            dataset_case_id=payload.dataset_case_id,
            department=payload.department,
            document_type=payload.document_type,
            question_type=payload.question_type,
            recall_at_k=payload.recall_at_k,
            mrr=payload.mrr,
            ndcg_at_k=payload.ndcg_at_k,
            hit_rate=payload.hit_rate,
            answer_supported=payload.answer_supported,
            refusal_observed=payload.refusal_observed,
            citation_correct=payload.citation_correct,
            answer_summary=payload.answer_summary,
            recorded_at=datetime.now(tz=UTC),
        )
        self.case_results[case_result.case_result_id] = case_result
        return case_result

    def record_bad_case(self, payload: BadCaseRegistration) -> BadCaseRecord:
        if payload.dataset_id is not None:
            self.get_dataset(payload.dataset_id)
        if payload.dataset_case_id is not None:
            case = self.get_dataset_case(payload.dataset_case_id)
            if case.dataset_id != payload.dataset_id:
                raise EvaluationDatasetCaseNotFoundError(payload.dataset_case_id)
        if payload.originating_run_id is not None:
            run = self.get_run(payload.originating_run_id)
            if run.environment != payload.environment:
                raise EvaluationRunNotFoundError(payload.originating_run_id)
        bad_case = BadCaseRecord(
            bad_case_id=self._new_id("badcase"),
            environment=payload.environment,
            trace_id=payload.trace_id,
            retrieval_trace_id=payload.retrieval_trace_id,
            question=payload.question,
            expected_answer=payload.expected_answer,
            actual_answer_summary=payload.actual_answer_summary,
            expected_document_refs=payload.expected_document_refs,
            actual_citation_refs=payload.actual_citation_refs,
            created_by=payload.created_by,
            created_at=datetime.now(tz=UTC),
            status=payload.status,
            failure_origin_hint=payload.failure_origin_hint,
            dataset_id=payload.dataset_id,
            dataset_case_id=payload.dataset_case_id,
            originating_run_id=payload.originating_run_id,
            evaluation_mode=payload.evaluation_mode,
            top_k=payload.top_k,
            enabled_unit_levels=payload.enabled_unit_levels,
            rerank_provider=payload.rerank_provider,
            allow_rerank_fallback=payload.allow_rerank_fallback,
            allow_generation_fallback=payload.allow_generation_fallback,
            answer_supported=payload.answer_supported,
            refusal_observed=payload.refusal_observed,
            execution_error=payload.execution_error,
            department=payload.department,
            classification=payload.classification,
            document_type=payload.document_type,
            question_type=payload.question_type,
        )
        self.bad_cases[bad_case.bad_case_id] = bad_case
        return bad_case

    def record_bad_case_replay(self, payload: BadCaseReplayRecord) -> BadCaseReplayRecord:
        self.get_bad_case(payload.bad_case_id)
        self.bad_case_replays[payload.bad_case_replay_id] = payload
        return payload

    def get_dataset(self, dataset_id: str) -> EvaluationDatasetRecord:
        try:
            return self.datasets[dataset_id]
        except KeyError as exc:
            raise EvaluationDatasetNotFoundError(dataset_id) from exc

    def get_dataset_case(self, dataset_case_id: str) -> EvaluationDatasetCaseRecord:
        try:
            return self.dataset_cases[dataset_case_id]
        except KeyError as exc:
            raise EvaluationDatasetCaseNotFoundError(dataset_case_id) from exc

    def list_dataset_cases(
        self,
        *,
        dataset_id: str | None = None,
    ) -> list[EvaluationDatasetCaseRecord]:
        dataset_cases = list(self.dataset_cases.values())
        if dataset_id is not None:
            dataset_cases = [
                dataset_case
                for dataset_case in dataset_cases
                if dataset_case.dataset_id == dataset_id
            ]
        return dataset_cases

    def get_run(self, run_id: str) -> EvaluationRunRecord:
        try:
            return self.runs[run_id]
        except KeyError as exc:
            raise EvaluationRunNotFoundError(run_id) from exc

    def get_bad_case(self, bad_case_id: str) -> BadCaseRecord:
        try:
            return self.bad_cases[bad_case_id]
        except KeyError as exc:
            raise BadCaseNotFoundError(bad_case_id) from exc

    def list_runs(self, *, dataset_id: str | None = None) -> list[EvaluationRunRecord]:
        runs = list(self.runs.values())
        if dataset_id is not None:
            runs = [run for run in runs if run.dataset_id == dataset_id]
        return runs

    def list_metric_results(self, *, run_id: str | None = None) -> list[EvaluationMetricResultRecord]:
        metric_results = list(self.metric_results.values())
        if run_id is not None:
            metric_results = [result for result in metric_results if result.run_id == run_id]
        return metric_results

    def list_case_results(self, *, run_id: str | None = None) -> list[EvaluationCaseResultRecord]:
        case_results = list(self.case_results.values())
        if run_id is not None:
            case_results = [result for result in case_results if result.run_id == run_id]
        return case_results

    def list_bad_cases(
        self,
        *,
        originating_run_id: str | None = None,
    ) -> list[BadCaseRecord]:
        bad_cases = list(self.bad_cases.values())
        if originating_run_id is not None:
            bad_cases = [
                bad_case
                for bad_case in bad_cases
                if bad_case.originating_run_id == originating_run_id
            ]
        return bad_cases

    def list_bad_case_replays(
        self,
        *,
        bad_case_id: str | None = None,
    ) -> list[BadCaseReplayRecord]:
        bad_case_replays = list(self.bad_case_replays.values())
        if bad_case_id is not None:
            bad_case_replays = [
                replay
                for replay in bad_case_replays
                if replay.bad_case_id == bad_case_id
            ]
        return bad_case_replays

    @staticmethod
    def _new_id(prefix: str) -> str:
        return f"{prefix}_{uuid4().hex[:16]}"
