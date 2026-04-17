## ADDED Requirements

### Requirement: 可解释的答案契约
问答服务中心 SHALL 返回带 citations、置信度和可回答标志的结构化答案，而不是只返回原始 chunks。

#### Scenario: 可支持回答
- **WHEN** 系统拥有足够证据支撑用户问题
- **THEN** 响应 MUST 包含答案文本、支撑引用、置信度信号和“可支持回答”的标志

#### Scenario: 只检索模式
- **WHEN** 调用方选择只检索模式
- **THEN** 响应 MUST 返回结构化证据结果，而不生成综合答案文本，同时保留 citation 元数据

### Requirement: 证据不足时明确拒答
问答服务中心 SHALL 在证据不足、证据冲突或超出授权知识范围时拒绝生成答案。

#### Scenario: 证据不足拒答
- **WHEN** 检索到的证据不足以支撑可靠回答
- **THEN** 系统 MUST 返回拒答结果，并且 MUST NOT 编造无依据内容

#### Scenario: 越权或超范围拒答
- **WHEN** 用户问题超出当前授权知识范围或访问范围
- **THEN** 系统 MUST 明确指出无法基于授权证据回答

### Requirement: 双模式问答能力
问答服务中心 SHALL 通过统一服务契约支持只检索模式和检索+生成模式。

#### Scenario: 模式切换
- **WHEN** 调用方在只检索和检索+生成两种模式之间切换
- **THEN** 系统 MUST 保持同一查询身份和证据 trace，并返回符合模式的输出结构

### Requirement: 面向场景的回答形式
问答服务中心 SHALL 支持 FAQ 型回答、制度条款型回答和产品说明型回答。

#### Scenario: FAQ 型回答
- **WHEN** 某个问题符合 FAQ 模式并存在规范答案
- **THEN** 系统 MUST 能返回规范答案，并附带支撑来源

#### Scenario: 制度条款型回答
- **WHEN** 用户询问制度、规则或条款要求
- **THEN** 系统 MUST 以条款证据为基础回答，并保留对原文的可追踪引用
