## ADDED Requirements

### Requirement: 访问上下文感知的评估 case
评估与质量中心 SHALL 允许评估数据集 case 显式声明访问 / safety 上下文，而不是默认所有 case 都在同一授权范围内执行。

#### Scenario: 受限拒答 case 入模
- **WHEN** 团队把一个“因部门或密级限制而应拒答”的问题加入评估数据集
- **THEN** 系统 MUST 能持久化该 case 的访问上下文，并在评估执行时使用它

#### Scenario: bad case replay 复用原始上下文
- **WHEN** 运维人员重放一个来自受限拒答 case 的 bad case
- **THEN** 系统 MUST 复用原始 case 的访问上下文，而不是退回默认 answer 请求
