## ADDED Requirements

### Requirement: 多策略检索
检索引擎中心 SHALL 在同一查询链路中支持关键词检索、语义检索、元数据过滤检索和结构化检索。

#### Scenario: 关键词导向查询
- **WHEN** 用户查询包含精确制度名、业务术语或标识符
- **THEN** 检索引擎 MUST 能通过关键词导向的检索返回相关结果

#### Scenario: 语义导向查询
- **WHEN** 用户问题更多是概念表达而不是文本精确匹配
- **THEN** 检索引擎 MUST 能返回语义相关的候选结果

### Requirement: 查询理解与标准化
检索引擎中心 SHALL 在召回前支持 query rewrite、同义词扩展、缩写展开和错别字纠正。

#### Scenario: 缩写展开
- **WHEN** 用户查询包含已知缩写
- **THEN** 系统 MUST 在保留原始查询 trace 的同时，把缩写扩展为规范表达参与检索

#### Scenario: 错别字纠正
- **WHEN** 查询中存在会显著影响召回的可纠正拼写错误
- **THEN** 系统 MUST 在召回前应用纠正或标准化变体

### Requirement: 多粒度召回与强 rerank
检索引擎中心 SHALL 支持 section 级、chunk 级和 document 级召回，并在召回后执行强 rerank。

#### Scenario: 混合粒度召回
- **WHEN** 某个问题既需要细粒度证据，也需要更大范围的文档上下文
- **THEN** 系统 MUST 能在同一次检索流程中召回相关的 section、chunk 和 document

#### Scenario: 召回后强排序
- **WHEN** 系统召回了多个候选结果
- **THEN** 系统 MUST 执行强于简单词重叠排序的 rerank 阶段

### Requirement: 前置策略与元数据过滤
检索引擎中心 SHALL 在检索前按部门、文档类型、版本、时间有效性和权限范围执行前置过滤。

#### Scenario: 部门范围限制
- **WHEN** 查询发生在受部门范围约束的上下文中
- **THEN** 系统 MUST 在最终返回结果前剔除超出部门范围的文档

#### Scenario: 时间与版本过滤
- **WHEN** 同一文档存在多个不同时期的版本
- **THEN** 系统 MUST 在 rerank 前按当前有效版本和时间语义过滤候选结果
