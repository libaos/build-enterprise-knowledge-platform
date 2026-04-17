PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS evaluation_datasets (
    dataset_id TEXT PRIMARY KEY,
    environment TEXT NOT NULL,
    name TEXT NOT NULL,
    description TEXT,
    created_by TEXT NOT NULL,
    source_label TEXT,
    case_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    CHECK(case_count >= 0)
);

CREATE TABLE IF NOT EXISTS evaluation_dataset_cases (
    dataset_case_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    question TEXT NOT NULL,
    expected_answer TEXT,
    expected_document_refs_json TEXT NOT NULL,
    question_type TEXT NOT NULL,
    department TEXT,
    classification TEXT,
    document_type TEXT,
    evaluation_mode TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(dataset_id) REFERENCES evaluation_datasets(dataset_id)
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
    run_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    environment TEXT NOT NULL,
    initiated_by TEXT NOT NULL,
    trigger TEXT NOT NULL,
    status TEXT NOT NULL,
    git_commit TEXT,
    retrieval_config_fingerprint TEXT,
    rerank_config_fingerprint TEXT,
    answer_config_fingerprint TEXT,
    case_count INTEGER NOT NULL DEFAULT 0,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(dataset_id) REFERENCES evaluation_datasets(dataset_id),
    CHECK(status IN ('completed', 'failed')),
    CHECK(case_count >= 0)
);

CREATE TABLE IF NOT EXISTS evaluation_metric_results (
    metric_result_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    metric_category TEXT NOT NULL,
    metric_value REAL NOT NULL,
    sample_size INTEGER NOT NULL DEFAULT 0,
    dimension_name TEXT,
    dimension_value TEXT,
    summary TEXT,
    recorded_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES evaluation_runs(run_id),
    CHECK(metric_category IN ('retrieval', 'answer', 'global')),
    CHECK(sample_size >= 0)
);

CREATE TABLE IF NOT EXISTS evaluation_case_results (
    case_result_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    dataset_case_id TEXT NOT NULL,
    department TEXT,
    document_type TEXT,
    question_type TEXT,
    recall_at_k REAL,
    mrr REAL,
    ndcg_at_k REAL,
    hit_rate REAL,
    answer_supported INTEGER,
    refusal_observed INTEGER,
    citation_correct INTEGER,
    answer_summary TEXT,
    recorded_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES evaluation_runs(run_id),
    FOREIGN KEY(dataset_case_id) REFERENCES evaluation_dataset_cases(dataset_case_id),
    CHECK(answer_supported IS NULL OR answer_supported IN (0, 1)),
    CHECK(refusal_observed IS NULL OR refusal_observed IN (0, 1)),
    CHECK(citation_correct IS NULL OR citation_correct IN (0, 1))
);

CREATE TABLE IF NOT EXISTS bad_cases (
    bad_case_id TEXT PRIMARY KEY,
    environment TEXT NOT NULL,
    dataset_id TEXT,
    dataset_case_id TEXT,
    originating_run_id TEXT,
    trace_id TEXT NOT NULL,
    retrieval_trace_id TEXT,
    question TEXT NOT NULL,
    expected_answer TEXT,
    actual_answer_summary TEXT,
    expected_document_refs_json TEXT NOT NULL,
    actual_citation_refs_json TEXT NOT NULL DEFAULT '[]',
    document_type TEXT,
    department TEXT,
    classification TEXT,
    question_type TEXT,
    evaluation_mode TEXT,
    top_k INTEGER NOT NULL DEFAULT 5,
    enabled_unit_levels_json TEXT NOT NULL DEFAULT '[]',
    rerank_provider TEXT NOT NULL DEFAULT 'rule_based',
    allow_rerank_fallback INTEGER NOT NULL DEFAULT 1,
    allow_generation_fallback INTEGER NOT NULL DEFAULT 1,
    answer_supported INTEGER,
    refusal_observed INTEGER,
    execution_error TEXT,
    failure_origin_hint TEXT,
    status TEXT NOT NULL,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(dataset_id) REFERENCES evaluation_datasets(dataset_id),
    FOREIGN KEY(dataset_case_id) REFERENCES evaluation_dataset_cases(dataset_case_id),
    FOREIGN KEY(originating_run_id) REFERENCES evaluation_runs(run_id),
    CHECK(failure_origin_hint IS NULL OR failure_origin_hint IN ('retrieval', 'generation', 'mixed')),
    CHECK(status IN ('open', 'in_regression', 'resolved')),
    CHECK(top_k >= 1),
    CHECK(allow_rerank_fallback IN (0, 1)),
    CHECK(allow_generation_fallback IN (0, 1)),
    CHECK(answer_supported IS NULL OR answer_supported IN (0, 1)),
    CHECK(refusal_observed IS NULL OR refusal_observed IN (0, 1))
);

CREATE TABLE IF NOT EXISTS bad_case_replays (
    bad_case_replay_id TEXT PRIMARY KEY,
    bad_case_id TEXT NOT NULL,
    environment TEXT NOT NULL,
    replayed_by TEXT NOT NULL,
    git_commit TEXT,
    replay_trace_id TEXT NOT NULL,
    replay_retrieval_trace_id TEXT,
    replay_answer_summary TEXT NOT NULL,
    replay_citation_refs_json TEXT NOT NULL DEFAULT '[]',
    replay_answer_supported INTEGER NOT NULL,
    replay_refusal_observed INTEGER NOT NULL,
    replay_status TEXT NOT NULL,
    comparison_outcome TEXT,
    baseline_score INTEGER NOT NULL,
    replay_score INTEGER NOT NULL,
    comparison_summary TEXT NOT NULL,
    execution_error TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(bad_case_id) REFERENCES bad_cases(bad_case_id),
    CHECK(replay_answer_supported IN (0, 1)),
    CHECK(replay_refusal_observed IN (0, 1)),
    CHECK(replay_status IN ('succeeded', 'failed')),
    CHECK(comparison_outcome IS NULL OR comparison_outcome IN ('improved', 'degraded', 'unresolved')),
    CHECK(baseline_score BETWEEN 0 AND 2),
    CHECK(replay_score BETWEEN 0 AND 2)
);

CREATE INDEX IF NOT EXISTS idx_evaluation_dataset_cases_dataset_id
    ON evaluation_dataset_cases(dataset_id);

CREATE INDEX IF NOT EXISTS idx_evaluation_runs_dataset_id
    ON evaluation_runs(dataset_id);

CREATE INDEX IF NOT EXISTS idx_evaluation_metric_results_run_id
    ON evaluation_metric_results(run_id);

CREATE INDEX IF NOT EXISTS idx_evaluation_case_results_run_id
    ON evaluation_case_results(run_id);

CREATE INDEX IF NOT EXISTS idx_bad_cases_originating_run_id
    ON bad_cases(originating_run_id);

CREATE INDEX IF NOT EXISTS idx_bad_case_replays_bad_case_id
    ON bad_case_replays(bad_case_id);

CREATE TRIGGER IF NOT EXISTS evaluation_runs_append_only_update
BEFORE UPDATE ON evaluation_runs
BEGIN
    SELECT RAISE(FAIL, 'evaluation_runs are append-only; insert a new row for each execution');
END;

CREATE TRIGGER IF NOT EXISTS evaluation_runs_append_only_delete
BEFORE DELETE ON evaluation_runs
BEGIN
    SELECT RAISE(FAIL, 'evaluation_runs are append-only; delete is not allowed');
END;

CREATE TRIGGER IF NOT EXISTS evaluation_metric_results_append_only_update
BEFORE UPDATE ON evaluation_metric_results
BEGIN
    SELECT RAISE(FAIL, 'evaluation_metric_results are append-only; insert a new row for each run result');
END;

CREATE TRIGGER IF NOT EXISTS evaluation_metric_results_append_only_delete
BEFORE DELETE ON evaluation_metric_results
BEGIN
    SELECT RAISE(FAIL, 'evaluation_metric_results are append-only; delete is not allowed');
END;

CREATE TRIGGER IF NOT EXISTS evaluation_case_results_append_only_update
BEFORE UPDATE ON evaluation_case_results
BEGIN
    SELECT RAISE(FAIL, 'evaluation_case_results are append-only; insert a new row for each case result');
END;

CREATE TRIGGER IF NOT EXISTS evaluation_case_results_append_only_delete
BEFORE DELETE ON evaluation_case_results
BEGIN
    SELECT RAISE(FAIL, 'evaluation_case_results are append-only; delete is not allowed');
END;

CREATE TRIGGER IF NOT EXISTS bad_cases_append_only_update
BEFORE UPDATE ON bad_cases
BEGIN
    SELECT RAISE(FAIL, 'bad_cases are append-only; insert a new row for replay or state changes');
END;

CREATE TRIGGER IF NOT EXISTS bad_cases_append_only_delete
BEFORE DELETE ON bad_cases
BEGIN
    SELECT RAISE(FAIL, 'bad_cases are append-only; delete is not allowed');
END;

CREATE TRIGGER IF NOT EXISTS bad_case_replays_append_only_update
BEFORE UPDATE ON bad_case_replays
BEGIN
    SELECT RAISE(FAIL, 'bad_case_replays are append-only; insert a new row for each replay');
END;

CREATE TRIGGER IF NOT EXISTS bad_case_replays_append_only_delete
BEFORE DELETE ON bad_case_replays
BEGIN
    SELECT RAISE(FAIL, 'bad_case_replays are append-only; delete is not allowed');
END;
