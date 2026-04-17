## Context

一期联调已经证明 ingestion、retrieval、answer、operations 和 evaluation 可以按阶段串起来，但同时暴露出一个评估闭环缺口：评估 case 只能描述问题、期望答案和期望文档，无法表达“当前调用者只允许看到哪些部门 / 密级内容”这一访问上下文。结果是受限拒答类 case 只能在评估之外通过单独的 answer 请求来验证。

## Decisions

### Decision: 评估 case 持久化访问上下文

为评估数据集 case 增加可选的 safety / access context，至少覆盖：

- permitted departments
- permitted classifications
- retrieval / generation confidence thresholds

Rationale:

- 这些字段已经存在于问答入口，但没有进入评估模型。
- 一期种子集中的受限 payroll case 需要访问上下文才能表达“应该拒答”的语义。

### Decision: bad case replay 复用原始访问上下文

当 bad case 来源于带访问上下文的评估 case 时，replay 必须沿用原始上下文，而不是退回默认 answer request。

Rationale:

- replay 需要和原始失败语义等价，才能比较是否改善、退化或未解决。
- 如果 replay 丢失上下文，运维看到的比较结果会失真。

## Risks / Trade-offs

- 评估模型会比当前更复杂，需要额外 schema / model 迁移。
- 一期已有种子集和 bad case 数据需要补齐默认值，避免破坏现有测试数据。

## Migration Plan

1. 扩展评估数据集 case、执行请求和 bad case replay 的上下文字段。
2. 在执行器和 replay 中透传 safety / access context 到 answer request。
3. 更新一期种子集和联调用例，把受限拒答直接纳入评估历史。
