PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    environment TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_key TEXT NOT NULL,
    workflow_kind TEXT NOT NULL,
    registration_status TEXT NOT NULL,
    sync_cursor TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(environment, source_type, source_key)
);

CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    title TEXT NOT NULL,
    source_type TEXT NOT NULL,
    source_key TEXT NOT NULL,
    owner_id TEXT NOT NULL,
    owner_display_name TEXT NOT NULL,
    department TEXT NOT NULL,
    classification TEXT NOT NULL,
    lifecycle_status TEXT NOT NULL,
    current_version_id TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY(source_id) REFERENCES sources(source_id)
);

CREATE TABLE IF NOT EXISTS document_versions (
    document_version_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    version_label TEXT NOT NULL,
    effective_at TEXT NOT NULL,
    expires_at TEXT,
    owner_id TEXT NOT NULL,
    owner_display_name TEXT NOT NULL,
    department TEXT NOT NULL,
    classification TEXT NOT NULL,
    source_type TEXT NOT NULL,
    lifecycle_status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    superseded_by_version_id TEXT,
    FOREIGN KEY(document_id) REFERENCES documents(document_id),
    UNIQUE(document_id, version_label)
);

CREATE TABLE IF NOT EXISTS ingestion_jobs (
    job_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    document_version_id TEXT NOT NULL,
    environment TEXT NOT NULL,
    workflow_kind TEXT NOT NULL,
    status TEXT NOT NULL,
    retry_count INTEGER NOT NULL DEFAULT 0,
    failure_reason TEXT,
    deduplication_status TEXT NOT NULL DEFAULT 'not_checked',
    previous_job_id TEXT,
    accepted_at TEXT NOT NULL,
    started_at TEXT,
    completed_at TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY(source_id) REFERENCES sources(source_id),
    FOREIGN KEY(document_id) REFERENCES documents(document_id),
    FOREIGN KEY(document_version_id) REFERENCES document_versions(document_version_id),
    FOREIGN KEY(previous_job_id) REFERENCES ingestion_jobs(job_id),
    CHECK(status IN ('queued', 'running', 'succeeded', 'failed', 'retried')),
    CHECK(deduplication_status IN ('not_checked', 'unique', 'duplicate')),
    CHECK(retry_count >= 0)
);

CREATE INDEX IF NOT EXISTS idx_document_versions_document_id
    ON document_versions(document_id);

CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_source_id
    ON ingestion_jobs(source_id);

CREATE INDEX IF NOT EXISTS idx_ingestion_jobs_document_version_id
    ON ingestion_jobs(document_version_id);

CREATE TRIGGER IF NOT EXISTS ingestion_jobs_append_only_update
BEFORE UPDATE ON ingestion_jobs
BEGIN
    SELECT RAISE(FAIL, 'ingestion_jobs are append-only; insert a new row for retries');
END;

CREATE TRIGGER IF NOT EXISTS ingestion_jobs_append_only_delete
BEFORE DELETE ON ingestion_jobs
BEGIN
    SELECT RAISE(FAIL, 'ingestion_jobs are append-only; delete is not allowed');
END;
