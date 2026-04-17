## ADDED Requirements

### Requirement: 运维对象全量可见
管理与运维中心 SHALL 允许运维人员查看 collection、文档、版本、摄取任务、失败任务和索引状态。

#### Scenario: 查看文档库存
- **WHEN** 运维人员进入文档管理视图
- **THEN** 控制台 MUST 展示文档及其版本和生命周期状态

#### Scenario: 查看失败任务
- **WHEN** 某次摄取或索引任务失败
- **THEN** 控制台 MUST 提供失败任务、失败原因和恢复上下文

### Requirement: trace 与 bad case 可观测
管理与运维中心 SHALL 暴露 query traces、ingestion traces、bad cases 和评估历史，支持问题排查和调优。

#### Scenario: 查询 trace 分析
- **WHEN** 运维人员排查一次有问题的回答
- **THEN** 控制台 MUST 提供对应的 query trace、检索证据和回答链路上下文

#### Scenario: 评估历史查看
- **WHEN** 运维人员查看系统质量变化
- **THEN** 控制台 MUST 展示历史评估运行和对应结果

### Requirement: 人工运维操作
管理与运维中心 SHALL 支持手工重建索引、重新摄取、下线文档和回滚文档版本。

#### Scenario: 手工重新摄取
- **WHEN** 运维人员触发某个文档或数据源的重新摄取
- **THEN** 系统 MUST 创建新的可追踪操作记录，而不是直接覆盖历史任务

#### Scenario: 版本回滚
- **WHEN** 运维人员选择回滚到较早的文档版本
- **THEN** 系统 MUST 将目标版本切换为当前有效版本，并保留可审计的回滚记录

### Requirement: 环境感知的运维隔离
管理与运维中心 SHALL 在视图和操作层面明确区分开发、测试和生产环境。

#### Scenario: 操作前环境确认
- **WHEN** 运维人员执行管理操作
- **THEN** 系统 MUST 明确展示当前目标环境，并确保操作只作用于选定环境
