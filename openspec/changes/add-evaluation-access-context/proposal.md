## Why

`BEKP-07-03` 的首次跨域联调表明，一期种子集里的受限拒答场景只能通过直接调用 `/api/v1/answer/retrieval-generation` 并显式传入 safety policy 来验证。当前评估数据集、评估执行器和 bad case replay 都不会持久化每个 case 的访问上下文，因此重复评估历史无法把“应拒答的受限问题”与“普通可回答问题”区分开。

## What Changes

- 为评估数据集 case 增加可选的访问 / safety 上下文字段，用于表达部门、密级和阈值约束。
- 让评估执行器与 bad case replay 在执行 retrieval-generation 请求时透传同一份上下文。
- 更新一期种子数据与联调用例，让受限拒答场景能够直接在评估运行中被验证，而不是依赖额外的人工探针。

## Capabilities

### Modified Capabilities

- `evaluation-quality-center`: 支持带访问上下文的评估 case、重复评估和 replay。

## Impact

- 让评估历史真实反映授权范围内的拒答能力变化。
- 减少一期联调对额外 answer 探针的依赖。
- 为后续修复受限拒答问题提供明确的 OpenSpec 边界。
