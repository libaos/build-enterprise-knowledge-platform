## ADDED Requirements

### Requirement: 多源知识接入
知识接入中心 SHALL 支持 PDF、Word、Markdown、HTML、FAQ 表和内部 Wiki 作为正式输入源。

#### Scenario: 接受受支持的数据源
- **WHEN** 运维人员注册一种受支持的输入源类型
- **THEN** 系统 MUST 接受该输入源并将其纳入摄取流程，而不要求修改对外 API 契约

#### Scenario: 拒绝不受支持的数据源
- **WHEN** 运维人员提交了超出支持范围的输入源类型
- **THEN** 系统 MUST 返回明确的 unsupported-source 错误

### Requirement: 多种摄取工作流
知识接入中心 SHALL 将手动上传、目录扫描、定时同步和增量更新作为正式摄取工作流支持。

#### Scenario: 手动上传异步入队
- **WHEN** 用户手动上传一份文档
- **THEN** 系统 MUST 创建异步摄取任务，而不是在请求线程内完成全部处理

#### Scenario: 增量同步
- **WHEN** 目录型或定时同步型输入源在上次成功摄取后发生变化
- **THEN** 系统 MUST 默认只处理新增或变更内容，而不是总是全量重建

### Requirement: 版本化文档生命周期元数据
知识接入中心 SHALL 为每个文档版本持久化版本号、生效时间、失效时间、所属部门、密级和 owner。

#### Scenario: 强制要求关键元数据
- **WHEN** 新文档版本被提交进入摄取流程
- **THEN** 系统 MUST 要求提供共享模型中定义的生命周期和归属元数据

#### Scenario: 时间驱动的激活状态
- **WHEN** 某个文档版本已过失效时间，或者被标记为非激活状态
- **THEN** 系统 MUST 将该版本视为不再参与检索和问答

### Requirement: 异步摄取任务管理
知识接入中心 SHALL 以异步方式执行摄取，并记录任务状态、重试次数、失败原因和去重结果。

#### Scenario: 任务状态可见
- **WHEN** 一次摄取请求被系统接受
- **THEN** 系统 MUST 产生一个可查询的任务记录，并呈现 queued、running、succeeded、failed、retried 等状态变化

#### Scenario: 失败后可重试
- **WHEN** 摄取任务由于解析、网络或下游索引异常失败
- **THEN** 系统 MUST 记录失败原因，并支持在保留历史记录的前提下执行重试

#### Scenario: 去重结果可追踪
- **WHEN** 新提交的文档版本根据去重策略判定为已有版本重复
- **THEN** 系统 MUST 避免生成重复的有效内容，并在任务记录中保留去重结果
