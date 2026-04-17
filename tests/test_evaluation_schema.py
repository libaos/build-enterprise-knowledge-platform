import json
import sqlite3
from pathlib import Path

import pytest
from pydantic import ValidationError

from backend.enterprise_knowledge_platform import (
    BadCaseFailureOrigin,
    BadCaseRegistration,
    EvaluationCaseResultInput,
    EvaluationDatasetDefinition,
    EvaluationMetricCategory,
    EvaluationMetricResultInput,
    EvaluationRunRegistration,
    EvaluationStore,
)
from backend.enterprise_knowledge_platform.document_models import DocumentReference
from backend.enterprise_knowledge_platform.settings import DeploymentEnvironment


SCHEMA_PATH = Path("schema/evaluation_quality_center.sql")


def load_schema() -> str:
    return SCHEMA_PATH.read_text(encoding="utf-8")


def open_schema_connection() -> sqlite3.Connection:
    connection = sqlite3.connect(":memory:")
    connection.executescript(load_schema())
    return connection


def build_expected_reference() -> DocumentReference:
    return DocumentReference(
        document_id="doc_0123456789abcdef",
        document_version_id="doc_0123456789abcdef@v1",
    )


def test_bad_case_registration_requires_dataset_id_when_case_id_is_present() -> None:
    with pytest.raises(ValidationError, match="dataset_id"):
        BadCaseRegistration(
            environment=DeploymentEnvironment.TEST,
            trace_id="trace-bad-case-001",
            question="Why did the answer cite the wrong policy?",
            created_by="ops-user",
            dataset_case_id="evalcase_0123456789abcdef",
        )


def test_evaluation_store_preserves_repeated_runs_metric_results_case_results_and_bad_cases() -> None:
    store = EvaluationStore()
    dataset_snapshot = store.create_dataset(
        EvaluationDatasetDefinition(
            environment=DeploymentEnvironment.TEST,
            name="seed-eval-dataset",
            description="Representative seed cases for repeated evaluation.",
            created_by="qa-user",
            source_label="seed-v1",
            cases=[
                {
                    "question": "How do employees reset passwords?",
                    "expected_answer": "Employees use the self service portal.",
                    "expected_document_refs": [build_expected_reference()],
                    "question_type": "faq",
                    "department": "security",
                    "classification": "internal",
                    "document_type": "markdown",
                    "evaluation_mode": "retrieval_generation",
                }
            ],
        )
    )

    first_run = store.create_run(
        EvaluationRunRegistration(
            dataset_id=dataset_snapshot.dataset.dataset_id,
            environment=DeploymentEnvironment.TEST,
            initiated_by="qa-user",
            trigger="baseline",
            git_commit="abc1234",
            retrieval_config_fingerprint="ret-config-v1",
            answer_config_fingerprint="answer-config-v1",
        )
    )
    second_run = store.create_run(
        EvaluationRunRegistration(
            dataset_id=dataset_snapshot.dataset.dataset_id,
            environment=DeploymentEnvironment.TEST,
            initiated_by="qa-user",
            trigger="post-change",
            git_commit="def5678",
            retrieval_config_fingerprint="ret-config-v2",
            answer_config_fingerprint="answer-config-v2",
        )
    )

    first_metric = store.record_metric_result(
        run_id=first_run.run_id,
        payload=EvaluationMetricResultInput(
            metric_name="recall_at_5",
            metric_category=EvaluationMetricCategory.RETRIEVAL,
            metric_value=0.5,
            sample_size=dataset_snapshot.dataset.case_count,
            summary="Baseline retrieval quality.",
        ),
    )
    second_metric = store.record_metric_result(
        run_id=second_run.run_id,
        payload=EvaluationMetricResultInput(
            metric_name="recall_at_5",
            metric_category=EvaluationMetricCategory.RETRIEVAL,
            metric_value=1.0,
            sample_size=dataset_snapshot.dataset.case_count,
            summary="Improved retrieval quality after the change.",
        ),
    )
    case_result = store.record_case_result(
        run_id=second_run.run_id,
        payload=EvaluationCaseResultInput(
            dataset_case_id=dataset_snapshot.cases[0].dataset_case_id,
            department="security",
            document_type="markdown",
            question_type="faq",
            recall_at_k=1.0,
            mrr=1.0,
            ndcg_at_k=1.0,
            hit_rate=1.0,
            answer_supported=True,
            refusal_observed=False,
            citation_correct=True,
            answer_summary="Employees use the self service portal.",
        ),
    )
    bad_case = store.record_bad_case(
        BadCaseRegistration(
            environment=DeploymentEnvironment.TEST,
            trace_id="trace-bad-case-002",
            retrieval_trace_id="trace-bad-case-002",
            question="How do employees reset passwords?",
            expected_answer="Employees use the self service portal.",
            actual_answer_summary="The answer cited an outdated help desk process.",
            expected_document_refs=[build_expected_reference()],
            created_by="ops-user",
            failure_origin_hint=BadCaseFailureOrigin.RETRIEVAL,
            dataset_id=dataset_snapshot.dataset.dataset_id,
            dataset_case_id=dataset_snapshot.cases[0].dataset_case_id,
            originating_run_id=second_run.run_id,
            department="security",
            classification="internal",
            document_type="markdown",
            question_type="faq",
        )
    )

    runs = store.list_runs(dataset_id=dataset_snapshot.dataset.dataset_id)
    metric_results = store.list_metric_results()
    case_results = store.list_case_results(run_id=second_run.run_id)
    related_bad_cases = store.list_bad_cases(originating_run_id=second_run.run_id)

    assert [run.run_id for run in runs] == [first_run.run_id, second_run.run_id]
    assert [result.metric_result_id for result in metric_results] == [
        first_metric.metric_result_id,
        second_metric.metric_result_id,
    ]
    assert case_results == [case_result]
    assert related_bad_cases == [bad_case]
    assert second_run.git_commit == "def5678"
    assert bad_case.dataset_case_id == dataset_snapshot.cases[0].dataset_case_id


def test_sqlite_schema_creates_evaluation_tables_and_append_only_triggers() -> None:
    connection = open_schema_connection()
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )
    }
    triggers = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='trigger'"
        )
    }

    assert {
        "evaluation_datasets",
        "evaluation_dataset_cases",
        "evaluation_runs",
        "evaluation_metric_results",
        "evaluation_case_results",
        "bad_cases",
        "bad_case_replays",
    }.issubset(tables)
    assert {
        "evaluation_runs_append_only_update",
        "evaluation_runs_append_only_delete",
        "evaluation_metric_results_append_only_update",
        "evaluation_metric_results_append_only_delete",
        "evaluation_case_results_append_only_update",
        "evaluation_case_results_append_only_delete",
        "bad_cases_append_only_update",
        "bad_cases_append_only_delete",
        "bad_case_replays_append_only_update",
        "bad_case_replays_append_only_delete",
    }.issubset(triggers)


def test_evaluation_schema_keeps_run_history_metrics_and_bad_cases_append_only() -> None:
    connection = open_schema_connection()
    created_at = "2026-04-17T10:45:00+00:00"
    connection.execute(
        """
        INSERT INTO evaluation_datasets (
            dataset_id, environment, name, description, created_by, source_label, case_count, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "evalds_0123456789abcdef",
            "test",
            "seed-eval-dataset",
            "Representative cases.",
            "qa-user",
            "seed-v1",
            1,
            created_at,
        ),
    )
    connection.execute(
        """
        INSERT INTO evaluation_dataset_cases (
            dataset_case_id, dataset_id, question, expected_answer, expected_document_refs_json,
            question_type, department, classification, document_type, evaluation_mode, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "evalcase_0123456789abcdef",
            "evalds_0123456789abcdef",
            "How do employees reset passwords?",
            "Employees use the self service portal.",
            json.dumps([build_expected_reference().model_dump()]),
            "faq",
            "security",
            "internal",
            "markdown",
            "retrieval_generation",
            created_at,
        ),
    )
    connection.execute(
        """
        INSERT INTO evaluation_runs (
            run_id, dataset_id, environment, initiated_by, trigger, status, git_commit,
            retrieval_config_fingerprint, rerank_config_fingerprint, answer_config_fingerprint,
            case_count, started_at, completed_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "evalrun_0123456789abcdef",
            "evalds_0123456789abcdef",
            "test",
            "qa-user",
            "baseline",
            "completed",
            "abc1234",
            "ret-config-v1",
            "rerank-config-v1",
            "answer-config-v1",
            1,
            created_at,
            created_at,
            created_at,
        ),
    )
    connection.execute(
        """
        INSERT INTO evaluation_metric_results (
            metric_result_id, run_id, metric_name, metric_category, metric_value, sample_size,
            dimension_name, dimension_value, summary, recorded_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "metric_0123456789abcdef",
            "evalrun_0123456789abcdef",
            "recall_at_5",
            "retrieval",
            0.75,
            1,
            None,
            None,
            "Baseline retrieval quality.",
            created_at,
            created_at,
        ),
    )
    connection.execute(
        """
        INSERT INTO evaluation_case_results (
            case_result_id, run_id, dataset_case_id, department, document_type, question_type,
            recall_at_k, mrr, ndcg_at_k, hit_rate, answer_supported, refusal_observed,
            citation_correct, answer_summary, recorded_at, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "caseres_0123456789abcdef",
            "evalrun_0123456789abcdef",
            "evalcase_0123456789abcdef",
            "security",
            "markdown",
            "faq",
            1.0,
            1.0,
            1.0,
            1.0,
            1,
            0,
            1,
            "Employees use the self service portal.",
            created_at,
            created_at,
        ),
    )
    connection.execute(
        """
        INSERT INTO bad_cases (
            bad_case_id, environment, dataset_id, dataset_case_id, originating_run_id, trace_id,
            retrieval_trace_id, question, expected_answer, actual_answer_summary, expected_document_refs_json,
            document_type, department, classification, question_type, failure_origin_hint, status,
            created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "badcase_0123456789abcdef",
            "test",
            "evalds_0123456789abcdef",
            "evalcase_0123456789abcdef",
            "evalrun_0123456789abcdef",
            "trace-bad-case-001",
            "trace-bad-case-001",
            "How do employees reset passwords?",
            "Employees use the self service portal.",
            "The answer cited an outdated help desk process.",
            json.dumps([build_expected_reference().model_dump()]),
            "markdown",
            "security",
            "internal",
            "faq",
            "retrieval",
            "open",
            "ops-user",
            created_at,
        ),
    )
    connection.execute(
        """
        INSERT INTO bad_case_replays (
            bad_case_replay_id, bad_case_id, environment, replayed_by, git_commit, replay_trace_id,
            replay_retrieval_trace_id, replay_answer_summary, replay_citation_refs_json,
            replay_answer_supported, replay_refusal_observed, replay_status, comparison_outcome,
            baseline_score, replay_score, comparison_summary, execution_error, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "badreplay_0123456789abcdef",
            "badcase_0123456789abcdef",
            "test",
            "qa-user",
            "def5678",
            "trace-bad-case-replay-001",
            "trace-bad-case-replay-001",
            "Employees use the self service portal.",
            json.dumps([build_expected_reference().model_dump()]),
            1,
            0,
            "succeeded",
            "improved",
            0,
            2,
            "Baseline score 0 vs replay score 2: improved.",
            None,
            created_at,
        ),
    )

    run_row = connection.execute(
        "SELECT status, git_commit, case_count FROM evaluation_runs WHERE run_id = ?",
        ("evalrun_0123456789abcdef",),
    ).fetchone()
    metric_row = connection.execute(
        "SELECT metric_name, metric_category, metric_value FROM evaluation_metric_results WHERE metric_result_id = ?",
        ("metric_0123456789abcdef",),
    ).fetchone()
    case_result_row = connection.execute(
        "SELECT department, question_type, citation_correct FROM evaluation_case_results WHERE case_result_id = ?",
        ("caseres_0123456789abcdef",),
    ).fetchone()
    bad_case_row = connection.execute(
        "SELECT status, originating_run_id, failure_origin_hint FROM bad_cases WHERE bad_case_id = ?",
        ("badcase_0123456789abcdef",),
    ).fetchone()
    replay_row = connection.execute(
        "SELECT replay_status, comparison_outcome, replay_score FROM bad_case_replays WHERE bad_case_replay_id = ?",
        ("badreplay_0123456789abcdef",),
    ).fetchone()

    assert run_row == ("completed", "abc1234", 1)
    assert metric_row == ("recall_at_5", "retrieval", 0.75)
    assert case_result_row == ("security", "faq", 1)
    assert bad_case_row == ("open", "evalrun_0123456789abcdef", "retrieval")
    assert replay_row == ("succeeded", "improved", 2)

    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        connection.execute(
            "UPDATE evaluation_runs SET git_commit = 'fffffff' WHERE run_id = ?",
            ("evalrun_0123456789abcdef",),
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        connection.execute(
            "UPDATE evaluation_metric_results SET metric_value = 0.5 WHERE metric_result_id = ?",
            ("metric_0123456789abcdef",),
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        connection.execute(
            "DELETE FROM evaluation_case_results WHERE case_result_id = ?",
            ("caseres_0123456789abcdef",),
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        connection.execute(
            "DELETE FROM bad_cases WHERE bad_case_id = ?",
            ("badcase_0123456789abcdef",),
        )
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        connection.execute(
            "UPDATE bad_case_replays SET replay_score = 1 WHERE bad_case_replay_id = ?",
            ("badreplay_0123456789abcdef",),
        )
