# 测试结果与结论写法

根据已提供的测试数据总结，不编造未出现的数值。日志、表格、截图或对话中的关键数值都可以作为数据来源。

## 先总结，再确认，再写入

先在对话中给出各测试项的测试结果、结论，以及总体结论与建议。使用者确认或修改后，再写入报告对应章节。

## 测试结果

用实测数据描述可核对的现象、数值、分布、异常和证据位置。有预期时同时写出对照结果：一致、偏离或无法对照。本节不直接写通过或失败。

## 结论

- 已执行且预期已确认：根据测试结果与预期的对照写结论。
- 缺数据或缺预期：可以描述已观察到的现象，但必须标待确认或未执行，不写通过或不通过。
- 部分完成：只评价已有数据覆盖的范围，并标明未覆盖部分。

## 总体结论与建议

汇总各测试项状态和已确认结论。未执行或待确认项单独列出。对比专项在取值方式未统一时，总体对比结论写“取值方式未统一，本轮暂不对比”。后续建议列出待补数据、待确认预期和下一轮验证重点。

## 计划字段

在单项或 object_data 的对象记录下填 period（current、history 或 unknown）、status、data、evidence。保留来源和轮次 round。data 允许数值、布尔值、带单位的单个读数或含 value 和 unit 的对象。只有单位、文件名或占位不能判定。定性观察需明确本轮、observation_confirmed 为 true 及可追溯的 evidence。旧计划只对可明确辨认的单值按旧约定处理，含混信息列待确认。

expected 为已确认预期，支持单阈值与明确的比较符、单位。用 expected_confirmed 和 conclusion_confirmed 标识确认，false 时不写判定。复杂或定性对照需同时写明 comparison_note、证据、expected_confirmed 和 comparison_confirmed 为 true。把结果与结论先交使用者确认。overall.summary 仅用于提取可核实的观察，判定取自各分项。

比较时 value_method_unified 必须为 true，明确 better 为 higher 或 lower。用“优于、劣于、等于”按方向提供排序。多项报告用 overall.comparison_item 指定唯一测试项。逐对象核对 round、window、method、condition、metric，差异不能缺省成可比。

跨技能合并时给出 evidence_kind，真机用 hardware，纯模拟用 simulation，来源不明用 unknown。给出目标版本 target_version 时逐项或逐对象提供实测 version，缺失或不同都保留原值、标明排除原因。目标不同的对象分别声明。历史、仿真和不明数据不能进入本轮真机结论。旧计划仍按其原有实测语义解析，模型须先核实来源。结论仍待用户确认时显式填写 conclusion_confirmed 为 false。重复对象的多轮记录先按轮次拆开，不取最后一条替代其余记录。
