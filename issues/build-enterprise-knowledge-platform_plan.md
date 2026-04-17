# build-enterprise-knowledge-platform 工作模式计划

## 开发依据
- 基线 CSV：issues/2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv
- 本 PLAN 只是一份执行视图；如果 PLAN 与 CSV 任一行冲突，以 CSV 为准。
- 当前仓库还没有明确的 backend / tests / frontend 目录，因此下文“提交文件”表示允许创建或修改的目标范围，不代表目录已存在。
- 执行时每次提交、评审、联调、回归都必须显式引用 CSV 的 id。

## CSV 参照标准
- id：唯一任务边界，开发、评审、回归和提交都要按 id 对齐，不能跨行偷扩范围。
- priority + phase：决定顺序；默认先做同 phase 内的高优先级，再进入下一 phase。
- description：定义“做什么”；超出 description 的内容，不应顺手带入当前开发。
- acceptance_criteria：定义“做完的标准”；任务结束必须能逐条解释如何满足。
- test_mcp：定义首选验证执行器；没有按 test_mcp 跑通的任务，不算完成。
- review_initial_requirements：开发完成后的初次 review 门槛；没有覆盖这些点，不应进入回归。
- review_regression_requirements：回归阶段门槛；用于验证回滚、退化、并发、隔离、历史兼容性。
- refs：唯一需求来源；实现出现歧义时，回到 refs 指向的 OpenSpec 文档，而不是改写任务边界。
- notes：仅用于记录阻塞、开放问题和依赖，不是扩 scope 的授权。

## 全局工作规则
- 进度字段只认 CSV 中的状态枚举：未开始 / 进行中 / 已完成 与 未提交 / 已提交，禁止写百分比。
- 推荐工作顺序：先平台基础与接入，再检索，再问答，再运维与评估，最后做一期验收和跨域联调。
- 全局工具：functions.shell_command、functions.apply_patch、Import-Csv。
- 全局 Skill：openspec-apply-change 用于按变更执行；遇到开放问题、依赖冲突或边界不清时，加用 openspec-explore。仓库当前没有专用“自动验收 Skill”，因此最终验收仍以 CSV 字段为准。
- 全局排除：.codex/**、openspec/changes/archive/**、本地密钥、缓存、导出物、无关 issues CSV。
- 全局提交：当前任务直接相关代码、测试、必要说明，以及当前计划文件/基线 CSV 的状态同步。

## 逐条执行清单

### BEKP-01-01 创建 FastAPI 模块化单体骨架
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 1 / backend
- 工作内容：创建统一的 FastAPI 应用入口，并把 ingestion、retrieval、answer、operations、evaluation 组织成领域模块。该 issue 只负责模块化单体骨架，不拆分微服务，也不保留脚本式临时入口。
- 结束的验收标准：WHEN 客户端需要接入摄取、检索、问答、运维或评估能力 → THEN 系统通过文档化 FastAPI 接口提供能力而不是零散脚本； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:6-8; 平台后端 SHALL 通过 FastAPI 统一暴露上述能力并保持一致 API 风格与请求校验； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:3-4
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 模块边界是否符合基于 FastAPI 的模块化单体决策，拒绝过早拆微服务或保留脚本式入口；确认每个领域通过清晰 router 和 shared infra 接入，而不是相互直连。]；回归前需覆盖[回归时验证任一领域 router 可按环境或分期禁用而不破坏其他领域启动；验证回滚到更小能力集后统一错误处理和 trace 仍然成立，且不会影响文档主数据。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:3; openspec/changes/build-enterprise-knowledge-platform/design.md:23-34; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:3-12; openspec/changes/build-enterprise-knowledge-platform/proposal.md:7-13
- 备注：平台基础依赖项，阻塞 2-6 阶段。Non-Goal: 不在本 issue 中拆成微服务或设计前端控制台。

### BEKP-01-02 建立环境隔离配置模型
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 1 / infra
- 工作内容：建立开发、测试、生产环境隔离的统一配置模型，明确配置来源、存储目标和索引目标。该 issue 不决定具体存储厂商，但必须把环境边界做实。
- 结束的验收标准：平台 SHALL 隔离开发、测试和生产环境； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:25-26; WHEN 同一类流程分别在不同环境中执行 → THEN 配置、存储和索引目标 MUST 按环境隔离且不能相互污染； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:28-30
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 配置模型是否显式携带环境作用域，避免共享默认值或隐式推断把流量写到错误目标；确认未完成能力可以通过配置仅在开发环境启用。]；回归前需覆盖[回归时模拟错误环境选择，验证 dev、test、prod 之间不能交叉写入；按照回滚策略确认能力可通过版本化配置关闭且不需要改动业务代码。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前配置/迁移无关的业务模块；未来 frontend/**
- 提交文件：backend/**/core/** 或配置目录（可新建）；tests/**（配置/迁移/隔离验证）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:4; openspec/changes/build-enterprise-knowledge-platform/design.md:111-123; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:25-30
- 备注：开放问题：主数据、索引、trace、评估数据的存储引擎尚未确定，但配置模型必须保持 provider-agnostic。

### BEKP-01-03 统一 API 错误信封与 trace 透传
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 1 / backend
- 工作内容：定义统一的 API 错误信封、错误码和 trace 标识透传机制，覆盖校验失败、依赖异常、鉴权失败和内部错误。该 issue 只建立契约与中间件，不实现每个业务错误细节。
- 结束的验收标准：WHEN 任意后端接口因校验失败、依赖异常、鉴权失败或内部错误而返回失败 → THEN 响应 MUST 使用统一的机器可读错误结构并包含错误码、错误信息和 trace 标识； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:10-12; WHEN 某次摄取生成的内容后续参与查询或评估 → THEN 运维人员 MUST 能通过共享 trace 标识把这些流程串联起来； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:32-34
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 错误信封是否真正统一且机器可读，避免不同模块各自发明错误格式；确认 trace 在入口、中间件、后台任务和响应对象之间持续透传。]；回归前需覆盖[回归时注入校验失败、鉴权失败和下游异常，验证 trace 仍可贯通摄取、检索、问答和评估；回滚到旧能力组合后错误结构仍保持单一契约。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；CONTRACT；OpenAPI/JSON Schema 校验；契约回归检查
- 验收 SKILL：openspec-apply-change；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；schema/** 或 OpenAPI/契约文档（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:5; openspec/changes/build-enterprise-knowledge-platform/design.md:80-89; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:10-12; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:32-34
- 备注：平台级契约，阻塞运维 trace 查询和评估回放。

### BEKP-01-04 定义共享核心文档模型
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 1 / backend
- 工作内容：定义文档、文档版本、owner、部门、密级和生命周期状态的共享核心模型，并统一文档与版本主键。该 issue 只建立主记录模型，不实现派生索引单元。
- 结束的验收标准：平台 SHALL 定义共享领域模型以统一描述文档身份、版本、生效时间、失效时间、所属部门、密级、owner、来源类型和生命周期状态； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:14-15; WHEN 任意支持的数据源被注册并摄取 → THEN 系统 MUST 在文档进入索引或问答前持久化共享元数据字段； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:17-19; WHEN 下游模块消费某个文档 → THEN 下游模块 MUST 使用统一的文档和文档版本标识； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:21-23
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 是否遵守主记录与派生检索单元分离的设计决策，避免在下游索引重复定义主键和生命周期字段；确认元数据字段是 canonical source of truth。]；回归前需覆盖[回归时验证重建索引、版本切换和文档下线不会破坏主记录；确认回滚检索或问答能力后文档与版本标识依旧稳定可用。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；CONTRACT；OpenAPI/JSON Schema 校验；契约回归检查
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；schema/** 或 OpenAPI/契约文档（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:6; openspec/changes/build-enterprise-knowledge-platform/design.md:36-46; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:14-23
- 备注：开放问题：主数据存储引擎未定。该 issue 是 2.1、3.4、5.x、6.x 的共同依赖。

### BEKP-02-01 设计 source-document-version-job 持久化模型
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 2 / backend
- 工作内容：设计 source、document、document version 和 ingestion job 的持久化模型，明确主记录字段、状态字段和关联键。该 issue 不实现具体 connector，只落清摄取主数据边界。
- 结束的验收标准：知识接入中心 SHALL 为每个文档版本持久化版本号、生效时间、失效时间、所属部门、密级和 owner； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:25-26; WHEN 新文档版本被提交进入摄取流程 → THEN 系统 MUST 要求提供共享模型中定义的生命周期和归属元数据； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:28-30; WHEN 一次摄取请求被系统接受 → THEN 系统 MUST 产生可查询的任务记录； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:39-41
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review ingestion 主数据是否与平台共享模型一致，并保持 source、document、version、job 职责分离；避免为了后续索引方便而把派生字段塞回主表。]；回归前需覆盖[回归时验证重试、去重、版本切换和回滚只重建派生内容，不覆写 source 或 document 主记录；确认 job 历史 append-only。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；MIGRATION；DDL/Alembic 校验；rollback rehearsal
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；migrations/** 或 schema 变更脚本（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:10; openspec/changes/build-enterprise-knowledge-platform/design.md:36-46; openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:25-41
- 备注：开放问题：主数据与任务状态分别落在哪类存储仍待澄清。

### BEKP-02-02 实现显式状态机的异步摄取编排
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 2 / backend
- 工作内容：实现带状态流转、重试和失败原因记录的异步摄取任务编排，覆盖 queued、running、succeeded、failed、retried 等阶段。该 issue 不做所有 connector，只先把编排框架和状态机做稳。
- 结束的验收标准：WHEN 用户手动上传一份文档 → THEN 系统 MUST 创建异步摄取任务而不是在请求线程内完成全部处理； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:17-19; 知识接入中心 SHALL 以异步方式执行摄取，并记录任务状态、重试次数、失败原因和去重结果； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:36-37; WHEN 摄取任务因解析、网络或下游索引异常失败 → THEN 系统 MUST 记录失败原因并支持保留历史记录的重试； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:43-45
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 是否采用显式状态机而非隐式布尔位拼装流程；确认失败原因、重试次数和去重结果能稳定供运维与评估复用。]；回归前需覆盖[回归时注入解析失败、网络失败和下游索引失败，验证重试不会抹掉历史记录或生成重复有效内容；确认异步任务回滚不会污染文档主数据。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:11; openspec/changes/build-enterprise-knowledge-platform/design.md:47-56; openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:17-19; openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:36-45
- 备注：Blocked by: BEKP-02-01。该任务被 2.3、2.5、5.3 多项依赖。

### BEKP-02-03 实现上传、扫描、定时同步与增量更新流程
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 2 / backend
- 工作内容：实现手动上传、目录扫描注册、定时同步注册和增量更新流程，并统一接入摄取任务入口。该 issue 不引入新的外部 provider 选择，只把工作流边界打通。
- 结束的验收标准：知识接入中心 SHALL 将手动上传、目录扫描、定时同步和增量更新作为正式摄取工作流支持； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:14-15; WHEN 目录型或定时同步型输入源在上次成功摄取后发生变化 → THEN 系统 MUST 默认只处理新增或变更内容，而不是总是全量重建； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:21-23
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 各工作流是否仍走统一 API 和异步任务入口，避免某一种流程走同步捷径；确认增量更新边界清晰，不把 source 认证逻辑硬编码到流程调度里。]；回归前需覆盖[回归时验证增量同步不会意外触发全量重建；在不同环境重复注册和执行工作流时，确认目标环境隔离仍然成立。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:12; openspec/changes/build-enterprise-knowledge-platform/design.md:47-56; openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:14-23
- 备注：Blocked by: BEKP-02-01, BEKP-02-02。开放问题：内部 Wiki 连接器认证方式仍待澄清。

### BEKP-02-04 定义统一标准化接入契约
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 2 / backend
- 工作内容：为 PDF、Word、Markdown、HTML、FAQ 表和内部 Wiki 定义统一标准化接入契约，包括支持范围、标准化输出和 unsupported-source 错误。该 issue 只做契约，不锁定具体解析器厂商。
- 结束的验收标准：知识接入中心 SHALL 支持 PDF、Word、Markdown、HTML、FAQ 表和内部 Wiki 作为正式输入源； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:3-4; WHEN 运维人员提交超出支持范围的输入源类型 → THEN 系统 MUST 返回明确的 unsupported-source 错误； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:10-12; WHEN 新文档版本被提交进入摄取流程 → THEN 系统 MUST 要求提供生命周期和归属元数据； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:28-30
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 统一接入契约是否真正屏蔽了 source-specific 差异，避免 API 随输入源类型漂移；确认 unsupported-source 和元数据缺失都落在可机读的契约里。]；回归前需覆盖[回归时验证受支持源在不改对外 API 的前提下可继续接入，未支持源安全失败；确认后续新增解析器不会破坏既有标准化输出。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；CONTRACT；OpenAPI/JSON Schema 校验；契约回归检查
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；schema/** 或 OpenAPI/契约文档（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:13; openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:3-12; openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:28-30
- 备注：开放问题：FAQ 表标准化和内部 Wiki 认证仍待定。

### BEKP-02-05 实现去重与激活规则
- 进度：开发=未开始；初审=未开始；回归=未开始；Git=未提交
- 优先级 / 阶段 / 领域：P1 / Phase 2 / backend
- 工作内容：实现基于生效时间、失效时间和版本状态的去重与激活规则，并把去重结果沉淀到任务记录。该 issue 不做检索排序，只保证参与检索的有效版本集合正确。
- 结束的验收标准：WHEN 某个文档版本已过失效时间或被标记为非激活状态 → THEN 系统 MUST 将该版本视为不再参与检索和问答； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:32-34; WHEN 新提交的文档版本根据去重策略判定为已有版本重复 → THEN 系统 MUST 避免生成重复的有效内容并在任务记录中保留去重结果； ref: openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:47-49
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 去重是否建立在版本、时间和生命周期语义上，而不是仅做内容哈希去重；确认激活规则可解释并能追溯到任务结果。]；回归前需覆盖[回归时覆盖失效版本、重复版本和版本回滚场景，验证检索与问答只消费当前有效版本；确认去重策略变更后旧任务历史仍可追溯。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:14; openspec/changes/build-enterprise-knowledge-platform/design.md:103-109; openspec/changes/build-enterprise-knowledge-platform/specs/knowledge-ingestion-hub/spec.md:32-49
- 备注：Blocked by: BEKP-02-01, BEKP-02-02。该任务直接影响 3.3、4.4 的正确性。

### BEKP-03-01 定义分阶段检索 pipeline 契约
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 3 / backend
- 工作内容：定义包含查询标准化、策略过滤、多路召回、结果融合和强 rerank 的检索 pipeline 契约，并明确每个阶段输入输出。该 issue 只做契约与边界，不绑定具体搜索厂商。
- 结束的验收标准：检索引擎中心 SHALL 在召回前支持 query rewrite、同义词扩展、缩写展开和错别字纠正； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:14-15; 检索引擎中心 SHALL 支持 section 级、chunk 级和 document 级召回，并在召回后执行强 rerank； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:25-26; 检索引擎中心 SHALL 在检索前按部门、文档类型、版本、时间有效性和权限范围执行前置过滤； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:36-37
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 是否保持标准化、过滤、召回、融合、rerank 的阶段边界清晰，并能解释为何不采用单次 hybrid search 直接返回；确认 trace 对每个阶段可观测。]；回归前需覆盖[回归时验证关闭 rerank 或某一路召回后基础检索仍可工作；确认过期、越权和错误环境数据会在昂贵排序前被剔除。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；CONTRACT；OpenAPI/JSON Schema 校验；契约回归检查
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；schema/** 或 OpenAPI/契约文档（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:18; openspec/changes/build-enterprise-knowledge-platform/design.md:58-67; openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:14-37
- 备注：Blocked by: BEKP-01-04, BEKP-02-05。该任务被 3.2-3.5、4.x、6.2 依赖。

### BEKP-03-02 实现查询标准化扩展点与 trace
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 3 / backend
- 工作内容：实现 query rewrite、同义词扩展、缩写展开和错别字纠正的扩展点，并把原始查询与标准化结果写入 trace。该 issue 不引入固定 provider 绑定。
- 结束的验收标准：检索引擎中心 SHALL 在召回前支持 query rewrite、同义词扩展、缩写展开和错别字纠正； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:14-15; WHEN 用户查询包含已知缩写 → THEN 系统 MUST 在保留原始查询 trace 的同时把缩写扩展为规范表达参与检索； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:17-19; WHEN 查询存在显著影响召回的可纠正拼写错误 → THEN 系统 MUST 在召回前应用纠正或标准化变体； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:21-23
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 标准化扩展点是否保留原始查询和变化原因，避免静默改写导致语义漂移；确认 provider 选择仍可替换，不把多步检索路线提前锁死。]；回归前需覆盖[回归时覆盖缩写、同义词和错别字场景，验证失败时能安全回落到原始查询；确认 trace 可还原每一步标准化。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:19; openspec/changes/build-enterprise-knowledge-platform/design.md:58-67; openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:14-23
- 备注：Blocked by: BEKP-03-01。开放问题：LangGraph 式多步检索何时升级为正式 roadmap 仍待明确。

### BEKP-03-03 实现元数据与权限前置过滤
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 3 / backend
- 工作内容：实现按部门、文档类型、版本、时间有效性和权限范围的前置过滤，并在 rerank 前完成过滤。该 issue 只做过滤契约与执行，不实现完整权限产品策略。
- 结束的验收标准：检索引擎中心 SHALL 在检索前按部门、文档类型、版本、时间有效性和权限范围执行前置过滤； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:36-37; WHEN 查询发生在受部门范围约束的上下文中 → THEN 系统 MUST 在最终返回结果前剔除超出部门范围的文档； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:39-41; WHEN 同一文档存在多个不同时期的版本 → THEN 系统 MUST 在 rerank 前按当前有效版本和时间语义过滤候选结果； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:43-45
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 过滤逻辑是否发生在昂贵召回与 rerank 前，并把权限、版本和时间语义定义为显式输入；由于权限粒度未定，必须把策略接口与默认行为写清楚。]；回归前需覆盖[回归时重放越权、跨部门和过期版本查询，验证结果永远不会泄漏到下游 rerank 或回答；确认权限策略调整后历史 trace 仍可解释。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；CONTRACT；OpenAPI/JSON Schema 校验；契约回归检查
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；schema/** 或 OpenAPI/契约文档（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:20; openspec/changes/build-enterprise-knowledge-platform/design.md:103-109; openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:36-45
- 备注：开放问题：权限模型粒度是文档、版本还是 chunk 仍待澄清。

### BEKP-03-04 实现多粒度检索单元与索引流程
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 3 / backend
- 工作内容：实现 section 级、chunk 级和 document 级的检索单元与索引流程，并让派生单元稳定引用共享文档与版本主键。该 issue 不负责最终排序策略。
- 结束的验收标准：检索引擎中心 SHALL 支持 section 级、chunk 级和 document 级召回； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:25-26; WHEN 某个问题既需要细粒度证据也需要更大范围上下文 → THEN 系统 MUST 能在同一次检索流程中召回相关 section、chunk 和 document； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:28-30; WHEN 下游模块消费某个文档 → THEN 下游模块 MUST 使用统一的文档和文档版本标识； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:21-23
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 派生检索单元是否清楚依附于 document 或 version 主记录，而不是复制主数据字段；确认不同粒度索引可以独立重建。]；回归前需覆盖[回归时验证重建 section、chunk 或 document 索引不会破坏主记录和其他粒度索引；确认版本回滚后各粒度都能切换到正确有效版本。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:21; openspec/changes/build-enterprise-knowledge-platform/design.md:36-46; openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:25-30; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:21-23
- 备注：Blocked by: BEKP-01-04, BEKP-02-01。

### BEKP-03-05 接入强 rerank 并输出排序元数据
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 3 / backend
- 工作内容：接入强 rerank 阶段，并输出可追踪的排序元数据与候选来源。该 issue 只定义 rerank 接口和审计元数据，不绑定最终模型厂商。
- 结束的验收标准：检索引擎中心 SHALL 在召回后执行强 rerank； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:25-26; WHEN 系统召回多个候选结果 → THEN 系统 MUST 执行强于简单词重叠排序的 rerank 阶段； ref: openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:32-34; 分阶段 pipeline 有利于独立调优和 trace 分析； ref: openspec/changes/build-enterprise-knowledge-platform/design.md:60-64
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review rerank 是否保留候选来源、输入特征和排序结果，确保后续 trace 与评估可解释；确认 provider 依赖通过接口隔离而不是散落在 pipeline 中。]；回归前需覆盖[回归时验证 rerank 组件不可用时系统可回落到基础召回而非整体失败；检查排序稳定性、性能基线和 trace 完整性。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:22; openspec/changes/build-enterprise-knowledge-platform/design.md:58-67; openspec/changes/build-enterprise-knowledge-platform/specs/retrieval-engine/spec.md:25-34
- 备注：Blocked by: BEKP-03-01。开放问题：强 rerank 的模型或厂商选择仍未定。

### BEKP-04-01 定义结构化答案信封
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 4 / backend
- 工作内容：定义包含模式、可回答标志、置信度、citations、拒答原因和 trace 引用的统一答案响应结构。该 issue 只做契约与序列化边界，不实现全部回答策略。
- 结束的验收标准：问答服务中心 SHALL 返回带 citations、置信度和可回答标志的结构化答案； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:3-4; WHEN 系统拥有足够证据支撑用户问题 → THEN 响应 MUST 包含答案文本、支撑引用、置信度信号和可支持回答标志； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:6-8; 问答服务中心 SHALL 通过统一服务契约支持只检索模式和检索加生成模式； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:25-26
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 答案信封是否为所有模式的强制契约，不允许不同模式偷偷增加或缺失核心字段；确认 trace 引用和 citation schema 对前端、运维、评估都是稳定接口。]；回归前需覆盖[回归时验证关闭生成能力后只检索模式仍复用同一信封；确认响应字段在后续 provider 切换或回滚时保持兼容。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；CONTRACT；OpenAPI/JSON Schema 校验；契约回归检查
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；schema/** 或 OpenAPI/契约文档（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:26; openspec/changes/build-enterprise-knowledge-platform/design.md:69-78; openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:3-30
- 备注：开放问题：置信度与拒答阈值如何校准仍未定。

### BEKP-04-02 实现只检索模式
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 4 / backend
- 工作内容：实现只检索模式，返回结构化证据结果而不生成综合答案文本，并保持与统一答案信封兼容。该 issue 不处理生成模型。
- 结束的验收标准：WHEN 调用方选择只检索模式 → THEN 响应 MUST 返回结构化证据结果而不生成综合答案文本，同时保留 citation 元数据； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:10-12; WHEN 调用方在只检索和检索加生成两种模式之间切换 → THEN 系统 MUST 保持同一查询身份和证据 trace，并返回符合模式的输出结构； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:28-30
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 只检索模式是否完全绕开生成链路并保留统一证据结构；确认模式切换不会引入新的 ID、trace 或 citation 格式。]；回归前需覆盖[回归时用同一查询在两种模式间切换，验证 query identity、citation 和 trace 一致；确认禁用生成能力时服务仍可稳定工作。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:27; openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:10-12; openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:28-30
- 备注：Blocked by: BEKP-03-01, BEKP-04-01。

### BEKP-04-03 实现检索加生成模式
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 4 / backend
- 工作内容：实现检索加生成模式，并保证生成结果建立在已检索证据之上。该 issue 不负责高级对话编排，只处理单次查询回答。
- 结束的验收标准：WHEN 系统拥有足够证据支撑用户问题 → THEN 响应 MUST 包含答案文本、支撑引用、置信度信号和可支持回答标志； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:6-8; 问答服务中心 SHALL 通过统一服务契约支持只检索模式和检索加生成模式； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:25-26; WHEN 调用方切换模式 → THEN 系统 MUST 保持同一查询身份和证据 trace； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:28-30
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 生成链路是否严格消费已检索证据并复用统一信封，而不是绕开检索单独提问模型；确认 citation 只来自真实证据。]；回归前需覆盖[回归时注入低证据和 provider 故障场景，验证系统会安全退化为拒答或只检索输出；确认生成链路关闭后不会破坏检索模式。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOE2E；mcp__playwright__browser_*；端到端联调脚本
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:28; openspec/changes/build-enterprise-knowledge-platform/design.md:69-78; openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:6-8; openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:25-30
- 备注：Blocked by: BEKP-03-01, BEKP-04-01。

### BEKP-04-04 实现拒答逻辑
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 4 / backend
- 工作内容：实现证据不足、证据冲突和越权场景下的拒答逻辑，并把拒答原因写入统一答案信封。该 issue 不解决阈值最终标定，但要把阈值接口留出来。
- 结束的验收标准：问答服务中心 SHALL 在证据不足、证据冲突或超出授权知识范围时拒绝生成答案； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:14-15; WHEN 检索到的证据不足以支撑可靠回答 → THEN 系统 MUST 返回拒答结果并且 MUST NOT 编造无依据内容； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:17-19; WHEN 用户问题超出当前授权知识范围或访问范围 → THEN 系统 MUST 明确指出无法基于授权证据回答； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:21-23
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 拒答策略是否覆盖低证据、证据冲突和越权三类场景，并把置信度与阈值作为显式配置；确认任何回答路径都不能绕过拒答判断。]；回归前需覆盖[回归时重放幻觉、冲突证据和越权问题，验证系统不会泄漏未授权知识也不会编造答案；阈值调整后需比较拒答率和引用正确率基线。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOE2E；mcp__playwright__browser_*；端到端联调脚本
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:29; openspec/changes/build-enterprise-knowledge-platform/design.md:124-129; openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:14-23
- 备注：开放问题：置信度阈值与权限模型都未最终确定。

### BEKP-04-05 实现 FAQ、制度条款与产品说明三类回答格式
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 4 / backend
- 工作内容：实现 FAQ 型、制度条款型和产品说明型三类回答格式，并保持统一答案信封。该 issue 只处理格式层，不改变证据选择和拒答底线。
- 结束的验收标准：问答服务中心 SHALL 支持 FAQ 型回答、制度条款型回答和产品说明型回答； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:32-33; WHEN 某个问题符合 FAQ 模式并存在规范答案 → THEN 系统 MUST 能返回规范答案并附带支撑来源； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:35-37; WHEN 用户询问制度、规则或条款要求 → THEN 系统 MUST 以条款证据为基础回答并保留对原文的可追踪引用； ref: openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:39-41
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 格式层是否建立在统一证据和信封之上，避免为不同回答类型分叉核心流程；确认产品说明型回答不会削弱 citation 和 refusal 约束。]；回归前需覆盖[回归时验证新增格式模板不会改变 citation、trace 和拒答行为；对 FAQ 与条款型问题做格式一致性检查。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:30; openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:32-41
- 备注：Blocked by: BEKP-04-01。产品说明型场景在 spec 中仅有要求语句，后续需要补充代表性测试样例。

### BEKP-05-01 实现文档与任务库存查询 API
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 5 / backend
- 工作内容：实现 collection、文档、版本、摄取任务、失败任务和索引状态的查询 API，并统一使用共享文档与版本标识。该 issue 不做人工操作。
- 结束的验收标准：管理与运维中心 SHALL 允许运维人员查看 collection、文档、版本、摄取任务、失败任务和索引状态； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:3-4; WHEN 运维人员进入文档管理视图 → THEN 控制台 MUST 展示文档及其版本和生命周期状态； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:6-8; WHEN 某次摄取或索引任务失败 → THEN 控制台 MUST 提供失败任务、失败原因和恢复上下文； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:10-12
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 查询 API 是否直接基于持久化领域对象，而不是从日志拼装视图；确认文档、版本和任务状态与共享模型字段对齐。]；回归前需覆盖[回归时在重新摄取、失败重试和版本切换后检查列表结果仍正确；验证不同环境库存不会混淆。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:34; openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:3-12; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:14-23
- 备注：Blocked by: BEKP-01-04, BEKP-02-02。

### BEKP-05-02 实现 trace、bad case 与评估历史查询 API
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 5 / backend
- 工作内容：实现 query traces、ingestion traces、bad cases 和评估历史的查询 API，支持按 trace 或运行记录回看问题。该 issue 不做人工干预动作。
- 结束的验收标准：管理与运维中心 SHALL 暴露 query traces、ingestion traces、bad cases 和评估历史； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:14-15; WHEN 运维人员排查一次有问题的回答 → THEN 控制台 MUST 提供对应的 query trace、检索证据和回答链路上下文； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:17-19; WHEN 运维人员查看系统质量变化 → THEN 控制台 MUST 展示历史评估运行和对应结果； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:21-23
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 查询接口是否围绕持久化 trace、bad case 和 evaluation run 设计，而不是事后拼接日志；确认 trace 关联键能串起检索、问答和评估。]；回归前需覆盖[回归时在多次评估后检查历史查询仍 append-only 且可回看；确认 bad case 与 trace 关联不会因回滚或重跑而丢失。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:35; openspec/changes/build-enterprise-knowledge-platform/design.md:80-89; openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:14-23
- 备注：Blocked by: BEKP-01-03, BEKP-06-01。

### BEKP-05-03 实现人工运维操作 API
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 5 / backend
- 工作内容：实现重建索引、重新摄取、下线文档和版本回滚等人工操作 API，并保留完整审计记录。该 issue 不实现最终前端界面，只提供安全可追踪的后端控制面。
- 结束的验收标准：管理与运维中心 SHALL 支持手工重建索引、重新摄取、下线文档和回滚文档版本； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:25-26; WHEN 运维人员触发某个文档或数据源的重新摄取 → THEN 系统 MUST 创建新的可追踪操作记录而不是直接覆盖历史任务； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:28-30; WHEN 运维人员选择回滚到较早的文档版本 → THEN 系统 MUST 将目标版本切换为当前有效版本并保留可审计的回滚记录； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:32-34
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 人工操作是否全部形成独立审计记录，并与环境隔离和共享主键一致；确认版本回滚是切换有效版本而不是破坏历史版本。]；回归前需覆盖[回归时执行重建索引、重新摄取和版本回滚，验证都可通过重建或再次切换安全回退；确认人工操作不会覆写历史任务或污染其他环境。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOE2E；mcp__playwright__browser_*；端到端联调脚本
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:36; openspec/changes/build-enterprise-knowledge-platform/design.md:120-122; openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:25-34
- 备注：高风险控制面。Blocked by: BEKP-02-02, BEKP-03-04。

### BEKP-05-04 实现环境确认与隔离机制
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 5 / infra
- 工作内容：为所有管理操作增加明确的环境隔离与环境确认机制，确保操作只作用于选定环境。该 issue 重点是操作安全，不涉及页面视觉设计。
- 结束的验收标准：管理与运维中心 SHALL 在视图和操作层面明确区分开发、测试和生产环境； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:36-37; WHEN 运维人员执行管理操作 → THEN 系统 MUST 明确展示当前目标环境并确保操作只作用于选定环境； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:39-41; WHEN 同一类流程分别在不同环境中执行 → THEN 配置、存储和索引目标 MUST 按环境隔离且不能相互污染； ref: openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:28-30
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 操作前环境确认是否是强制步骤，拒绝隐式默认环境或模糊别名；确认运维操作权限和环境上下文在 API 与审计记录中都清晰可见。]；回归前需覆盖[回归时模拟误选环境和跨环境切换，验证操作被正确阻断或限定；确认通过配置收紧生产保护时无需修改业务逻辑。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；MANUAL；人工验收清单；环境确认清单
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前配置/迁移无关的业务模块；未来 frontend/**
- 提交文件：backend/**/core/** 或配置目录（可新建）；tests/**（配置/迁移/隔离验证）；docs/**（人工验收说明、环境确认步骤）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:37; openspec/changes/build-enterprise-knowledge-platform/design.md:111-123; openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:36-41; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:28-30
- 备注：开放问题：运维操作权限模型仍待细化。

### BEKP-06-01 定义评估与 bad case 持久化模型
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 6 / backend
- 工作内容：定义评估数据集、评估运行记录、指标结果和 bad case 的持久化模型，明确 run、metric、case 的关系。该 issue 不实现具体评分逻辑。
- 结束的验收标准：评估与质量中心 SHALL 支持重复执行评估而不是一次性跑分； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:3-4; WHEN 团队在能力变更后重新执行评估 → THEN 系统 MUST 把每次评估结果作为独立历史记录保存； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:6-8; 评估与质量中心 SHALL 持久化 bad case 并支持基于 bad case 的回归验证； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:21-22
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review evaluation run、metric result 和 bad case 是否分别建模并保持 append-only，避免新跑分覆盖旧基线；确认模型可支持检索错误与生成错误的归因。]；回归前需覆盖[回归时多次重跑同一数据集，验证历史 run 不被覆盖；确认 provider、配置或版本变化都被记录为新 run，而不是覆盖旧结果。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；MIGRATION；DDL/Alembic 校验；rollback rehearsal
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；migrations/** 或 schema 变更脚本（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:41; openspec/changes/build-enterprise-knowledge-platform/design.md:80-89; openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:3-30
- 备注：开放问题：评估数据和 trace 使用哪类存储引擎仍待确定。

### BEKP-06-02 实现核心质量指标执行器
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 6 / backend
- 工作内容：实现 Recall@K、MRR、nDCG、命中率、拒答率和引用正确率的评估执行器，并输出运行结果摘要。该 issue 不负责 bad case 回放。
- 结束的验收标准：评估与质量中心 SHALL 至少计算 Recall@K、MRR、nDCG、命中率、拒答率和引用正确率； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:10-11; WHEN 一次评估运行完成针对检索质量的测试用例 → THEN 结果 MUST 包含 Recall@K、MRR、nDCG 和命中率； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:13-15; WHEN 一次评估运行完成针对回答生成质量的测试用例 → THEN 结果 MUST 包含拒答率、引用正确率和回答结果摘要； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:17-19
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 指标定义是否明确、可重复计算，并清楚区分检索质量与回答质量；确认缺失某一指标时的错误处理不会掩盖整次 run。]；回归前需覆盖[回归时比较能力变更前后的指标基线，验证 retrieval 与 answer 指标能分别定位退化；确认局部失败不会导致历史 run 丢失。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:42; openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:10-20
- 备注：Blocked by: BEKP-06-01, BEKP-07-02。

### BEKP-06-03 实现 bad case 沉淀与回归重放
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 6 / backend
- 工作内容：实现 bad case 沉淀、重放和新旧结果比较流程，支持标记改善、退化或未解决。该 issue 不设计运维 UI，只保证后端回放闭环。
- 结束的验收标准：评估与质量中心 SHALL 持久化 bad case 并支持基于 bad case 的回归验证； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:21-22; WHEN 运维人员或评估流程将某个失败问题标记为 bad case → THEN 系统 MUST 保存足够上下文使其后续可重放和比较； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:24-26; WHEN 新版本平台再次执行评估 → THEN 系统 MUST 能重跑历史 bad case 并报告其是否改善、退化或仍未解决； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:28-30
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review bad case 记录是否包含足够上下文重放同一证据链，而不是只保存问句文本；确认比较结果有明确状态定义。]；回归前需覆盖[回归时在平台改动后重放历史 bad case，验证改进或退化判断稳定且不覆盖原始 bad case；确认回放失败也会被持久化。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOE2E；mcp__playwright__browser_*；端到端联调脚本
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:43; openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:21-30; openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:14-23
- 备注：Blocked by: BEKP-05-02, BEKP-06-01。

### BEKP-06-04 实现检索错误与生成错误归因
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 6 / backend
- 工作内容：实现检索错误与生成错误的失败归因，并支持混合错误标记。该 issue 只做归因逻辑与结果结构，不负责策略修复。
- 结束的验收标准：评估与质量中心 SHALL 区分检索错误和生成错误； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:32-33; WHEN 某个案例在评估中失败 → THEN 系统 MUST 支持把该失败归因为检索问题、生成问题或混合问题； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:35-37
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 归因规则是否能解释为何判为 retrieval、generation 或 mixed，而不是黑盒打分；确认归因证据可供后续 review 使用。]；回归前需覆盖[回归时使用代表性失败样本校验误归因风险；确认 retrieval 或 answer 组件单独回滚后归因逻辑仍然成立。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:44; openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:32-37
- 备注：Blocked by: BEKP-06-02。

### BEKP-06-05 实现分桶分析
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 6 / backend
- 工作内容：实现按文档类型、部门和问题类型的分桶分析，并支持过滤与聚合指标结果。该 issue 不做最终报表样式。
- 结束的验收标准：评估与质量中心 SHALL 支持按文档类型、部门和问题类型进行分桶分析； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:32-33; WHEN 运维人员分析评估结果 → THEN 系统 MUST 支持按文档类型、部门和问题类型过滤或聚合指标结果； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:39-41
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 分桶维度是否直接复用共享元数据与问题类型，而不是硬编码一次性字段；确认聚合逻辑不会与原始 run 结果脱钩。]；回归前需覆盖[回归时新增文档类型或部门后验证分桶仍正确；确认过滤与聚合不会篡改原始指标历史。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOSERVER；pytest；FastAPI TestClient
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；与当前任务无关的 docs/** 改写；未来 frontend/** 或其他未在本任务中声明的界面文件
- 提交文件：backend/**（当前任务对应模块，可新建）；tests/**（当前任务验收与回归用例）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:45; openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:32-41; openspec/changes/build-enterprise-knowledge-platform/specs/platform-foundation/spec.md:14-19
- 备注：Blocked by: BEKP-01-04, BEKP-06-01。

### BEKP-07-01 定义一期验收标准
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 7 / both
- 工作内容：定义知识接入、检索、问答、运维和评估的一期验收标准，把分期目标固化为团队可协作维护的边界合同。该 issue 只定义标准，不直接实现功能。
- 结束的验收标准：实现顺序按关键依赖分阶段落地，先平台基础和知识接入，再检索，再问答，同时逐步补齐运维和评估能力； ref: openspec/changes/build-enterprise-knowledge-platform/design.md:91-98; 风险缓解要求每阶段有清晰验收项； ref: openspec/changes/build-enterprise-knowledge-platform/design.md:103-106; 一期验收标准需覆盖知识接入、检索、问答、运维和评估五个中心； ref: openspec/changes/build-enterprise-knowledge-platform/tasks.md:49
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 一期验收标准是否覆盖 goals 中承诺的能力，并明确排除非目标项如最终前端视觉、具体厂商选型和多 Agent 编排；确认标准可用于会后协作分工。]；回归前需覆盖[回归时在范围扩张后检查验收标准仍能作为 release gate 使用；确认标准包含环境隔离、trace 和回滚检查，而不是只看 happy path。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；CONTRACT；OpenAPI/JSON Schema 校验；契约回归检查；跨域联调检查
- 验收 SKILL：openspec-apply-change；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；超出当前 phase 的跨域重构；与当前 issue 无关的历史文档重写
- 提交文件：backend/**（当前任务相关模块）；tests/**（联调与回归验证）；docs/**（仅联调说明、运行说明、回滚说明）；schema/** 或 OpenAPI/契约文档（如需新建）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:49; openspec/changes/build-enterprise-knowledge-platform/design.md:7-19; openspec/changes/build-enterprise-knowledge-platform/design.md:91-118
- 备注：会议边界合同项。用于约束 7.2、7.3 的联调与回归。

### BEKP-07-02 准备种子文档集与代表性问题集
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P2 / Phase 7 / both
- 工作内容：准备首批种子文档集和代表性问题集，用于端到端验证与后续重复评估。该 issue 不做生产级全量数据导入。
- 结束的验收标准：评估与质量中心 SHALL 支持重复执行评估； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:3-4; WHEN 团队在能力变更后重新执行评估 → THEN 系统 MUST 把每次评估结果作为独立历史记录保存； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:6-8; WHEN 一次评估运行完成针对检索质量和回答质量的测试用例 → THEN 结果 MUST 包含核心检索指标和回答指标； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:13-19
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 种子集是否覆盖 FAQ、制度条款、产品说明、多部门和多文档类型场景，并能支撑拒答和越权验证；确认种子集与 bad case 集职责分离。]；回归前需覆盖[回归时重跑同一批样本，验证指标与 bad case 可复现；确认样本扩充不会覆盖历史评估记录。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOE2E；mcp__playwright__browser_*；端到端联调脚本；跨域联调检查
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；超出当前 phase 的跨域重构；与当前 issue 无关的历史文档重写
- 提交文件：backend/**（当前任务相关模块）；tests/**（联调与回归验证）；docs/**（仅联调说明、运行说明、回滚说明）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:50; openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:3-20; openspec/changes/build-enterprise-knowledge-platform/specs/answer-service/spec.md:32-41
- 备注：Blocked by: BEKP-07-01, BEKP-06-01。

### BEKP-07-03 完成首次跨域联调并沉淀后续 change
- 进度：开发=已完成；初审=已完成；回归=已完成；Git=已提交
- 优先级 / 阶段 / 领域：P1 / Phase 7 / both
- 工作内容：完成第一次跨域联调验证，覆盖摄取、检索、问答、运维和评估链路，并把发现的问题沉淀为后续 OpenSpec change。该 issue 是一期收口动作，不新增功能范围。
- 结束的验收标准：Migration Plan 要求按平台基础、接入、检索、问答、运维、评估顺序完成分阶段落地； ref: openspec/changes/build-enterprise-knowledge-platform/design.md:111-118; WHEN 团队在能力变更后重新执行评估 → THEN 系统 MUST 把每次评估结果作为独立历史记录保存； ref: openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:6-8; WHEN 运维人员排查一次有问题的回答 → THEN 控制台 MUST 提供 query trace、检索证据和回答链路上下文； ref: openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:17-19
- 交付标准：实现内容不得超出当前 issue 边界；提交前需覆盖初审要求[Review 首次联调是否真的贯通 ingest 到 eval 的全链路，并把缺口写成新的 change 或 issue 边界，而不是停留在口头结论；确认联调覆盖 happy path 之外的失败与拒答场景。]；回归前需覆盖[回归时在修复后再次跑同一联调集，比较指标、trace 和 bad case 变化；确认联调不会跨环境污染数据，并能支持按能力边界回滚。]。
- MCP / 工具集：functions.shell_command；functions.apply_patch；Import-Csv；AUTOE2E；mcp__playwright__browser_*；端到端联调脚本；跨域联调检查
- 验收 SKILL：openspec-apply-change；遇到阻塞或待澄清点时加用 openspec-explore；最终验收以 CSV 的 acceptance_criteria、review_initial_requirements、review_regression_requirements 为准
- 排除文件：.codex/**；openspec/changes/archive/**；无关 issues/*.csv（除当前基线 CSV 状态同步外）；本地密钥、.env*、缓存、导出物、二进制产物；超出当前 phase 的跨域重构；与当前 issue 无关的历史文档重写
- 提交文件：backend/**（当前任务相关模块）；tests/**（联调与回归验证）；docs/**（仅联调说明、运行说明、回滚说明）；2026-04-17_12-26-58-build-enterprise-knowledge-platform.csv（仅在同步 owner / state / 备注时提交）；issues/build-enterprise-knowledge-platform_plan.md（仅在同步执行计划时提交）
- 依据 refs：openspec/changes/build-enterprise-knowledge-platform/tasks.md:51; openspec/changes/build-enterprise-knowledge-platform/design.md:103-123; openspec/changes/build-enterprise-knowledge-platform/specs/evaluation-quality-center/spec.md:6-8; openspec/changes/build-enterprise-knowledge-platform/specs/operations-console/spec.md:17-19
- 备注：已通过 `tests/test_phase_one_cross_domain_integration.py` 完成首次跨域联调，验证 test 环境种子集的 ingest→retrieval→answer→operations→evaluation 链路，并确认 FAQ 检索修复后评估历史会追加独立运行记录。联调发现“评估 case 缺少 access/safety context，导致受限拒答仍需 answer 探针补充验证”，已沉淀为 `openspec/changes/add-evaluation-access-context`。
