## Why

当前项目讨论的目标已经明显超出基础 RAG Demo，正在走向一个面向企业知识场景的完整平台。现在需要把讨论纪要收敛成一份可执行的 OpenSpec 变更方案，避免后续实现停留在零散想法或临时开发层面。

## What Changes

- 建立基于 FastAPI 的后端平台基础，统一承载摄取、检索、问答、运维和评估相关 API。
- 建立知识接入中心，支持多源文档接入、异步摄取任务、增量同步、去重、版本管理和文档生命周期元数据。
- 建立检索引擎中心，支持关键词检索、语义检索、元数据过滤、结构化检索、查询改写、多粒度召回和强 rerank。
- 建立问答服务中心，支持只检索和检索+生成两种模式，并提供 citations、置信度、可回答标志和明确拒答。
- 建立管理与运维中心，支持查看集合、文档、版本、摄取任务、索引状态、trace、bad case 和人工运维操作。
- 建立评估与质量中心，支持持续评估、bad case 沉淀、回归验证，以及区分检索错误与生成错误。
- 统一定义共享元数据、版本语义、时间有效性、部门归属、密级、环境隔离和可追踪性等平台级约束。

## Capabilities

### New Capabilities

- `platform-foundation`: FastAPI 服务基础、共享领域模型、环境隔离、统一 trace 和跨域 API 规范。
- `knowledge-ingestion-hub`: 多源知识接入、异步摄取任务、同步流程、版本化文档和生命周期元数据管理。
- `retrieval-engine`: 查询理解、多策略检索、前置过滤、多粒度召回和强 rerank。
- `answer-service`: 带 citations、置信度和拒答能力的可解释问答服务，支持只检索和检索+生成。
- `operations-console`: 面向文档、摄取、索引、trace、失败任务和人工干预的运维管理能力。
- `evaluation-quality-center`: 持续评估、bad case 管理、回归验证，以及检索/生成质量归因分析。

### Modified Capabilities

- None at this stage; `openspec/specs/` 当前为空，本次变更用于建立第一批平台级能力规范。

## Impact

- 为仓库新增一份面向企业知识平台的 OpenSpec 变更提案。
- 在 `openspec/changes/build-enterprise-knowledge-platform/specs/` 下建立 6 个能力规范。
- 影响后续后端模块边界、API 设计、数据模型、索引流程、评估流程和运维控制面设计。
- 明确后端服务框架统一采用 FastAPI。
