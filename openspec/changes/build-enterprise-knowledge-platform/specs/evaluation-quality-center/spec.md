## ADDED Requirements

### Requirement: 持续评估流程
评估与质量中心 SHALL 支持重复执行评估，而不是只支持一次性 golden set 跑分。

#### Scenario: 重复执行评估
- **WHEN** 团队在摄取、检索、rerank 或问答能力变更后重新执行评估
- **THEN** 系统 MUST 把每次评估结果作为独立历史记录保存

### Requirement: 核心质量指标
评估与质量中心 SHALL 至少计算 Recall@K、MRR、nDCG、命中率、拒答率和引用正确率。

#### Scenario: 检索指标报告
- **WHEN** 一次评估运行完成针对检索质量的测试用例
- **THEN** 结果 MUST 包含 Recall@K、MRR、nDCG 和命中率等检索指标

#### Scenario: 回答指标报告
- **WHEN** 一次评估运行完成针对回答生成质量的测试用例
- **THEN** 结果 MUST 包含拒答率、引用正确率和回答结果摘要

### Requirement: bad case 持久化与回归闭环
评估与质量中心 SHALL 持久化 bad case，并支持基于 bad case 的回归验证。

#### Scenario: bad case 沉淀
- **WHEN** 运维人员或评估流程将某个失败问题标记为 bad case
- **THEN** 系统 MUST 保存足够的上下文，使其后续可重放和比较

#### Scenario: bad case 回归验证
- **WHEN** 新版本平台再次执行评估
- **THEN** 系统 MUST 能重跑历史 bad case，并报告其是否改善、退化或仍未解决

### Requirement: 错误归因与分桶分析
评估与质量中心 SHALL 区分检索错误和生成错误，并支持按文档类型、部门和问题类型进行分桶分析。

#### Scenario: 检索与生成错误归因
- **WHEN** 某个案例在评估中失败
- **THEN** 系统 MUST 支持把该失败归因为检索问题、生成问题或混合问题

#### Scenario: 分桶指标切片
- **WHEN** 运维人员分析评估结果
- **THEN** 系统 MUST 支持按文档类型、部门和问题类型过滤或聚合指标结果
