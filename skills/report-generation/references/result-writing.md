# 结果、结论与输入约定

先核实本轮来源、对象、版本、工况、轮次、单位、指标、判据、异常和未验证范围。按测试项总结结果与拟定结论，提交总体结论和建议。用户确认后再写入，未确认的实测材料先留在对话或项目草案。禁止把历史、仿真、示例和未经确认的判断写成本轮实测结论。

## 使用 JSON 计划

- confirmed_items 仅列已确认项，pending_items 只进入范围说明。每项写 name、purpose、metrics、priority、preconditions、window、steps、expected、record。保留原始判据、来源和适用条件。缺预期填待确认。图表证据使用 figures 数组，每项为 path 与 caption。图片必须为计划目录内的 PNG 或 JPEG，标明工况。
- 可在计划层统一声明 results_confirmed、expected_confirmed、conclusion_confirmed、comparison_confirmed，也可在分项明确声明。分别表示实测资料允许回填、判据已确认、结论已确认、对照或排序已确认。只在真实确认后传 true。未确认数据先 --check，不写入 Word。单独有判据不能生成结论，未确认的结论显示待确认。
- 旧计划沿用 condition、data、object_data。单值可为数字、布尔、带单位读数或含 value 与 unit 的对象。定性观察需 period 为 current、observation_confirmed 为 true 及 evidence 可追溯。复杂判据还需 comparison_note 和 comparison_confirmed。result 只写可核实观察，不能夹带判定。
- 多工况使用 conditions 数组，每个元素有 condition 和按次排列的 rounds。每轮给唯一 round，填 data 或 object_data。对象名对应独立记录，含 data、evidence、version 等。旧列表中各对象明确标有不同 round 时按轮分组。测试项和工况的读数只放在实际记录层，不能与下层读数并列。工况改变判据时在该工况单独确认 expected_confirmed。缺轮次时按输入顺序编号，复测另编号，未辨明的重复记录不得用于判定。statistic 只接收已核对的同一对象统计值。禁止跨产品平均。
- period 取 current、history、unknown，evidence_kind 取 hardware、simulation、unknown。原计划仅在来源已核实后沿用缺省本轮真机语义。用 target_version 与 version 区分目标和实测。status 区分已执行、未执行、部分完成、阻塞和待确认。event 可标断连、中断、对照、超时或无效，保留原始读数与证据但不作完整轮次统计。
- 仅在 value_method 已说明、value_method_unified 为 true、对比条件明确、better 为 higher 或 lower、同项同轮同工况且同单位时允许比较。未统一填 false。overall.comparison 使用登记全名及“优于、劣于、等于”。多项或多轮用 comparison_item、comparison_condition、comparison_round、comparison_group 选定唯一记录。各机独立最高档使用 group 为 H 或 comparable 为 false，不能排名。保留未纳入对象。
- --check 接受 requirements、workload、resources 和 coverage，检查覆盖依据，估算纯采集下限。coverage.modes 为核对档数，sampled 为开流档数，attempts 按互斥类别列次数。--check 会列出尚未确认的抽测范围，生成时会阻止写入该范围。缩小范围先取得用户确认，再设置 scope_confirmed。附录支持 appendix.resources、records、measurement 和 terms。

实测数据先与判据逐对象比对，分项只在证据和确认完整时写通过或不通过。部分完成仅说明已有观察，缺项须单列。总数来自分项。保存后使用 --receipt 记录路径、摘要、时间、状态，用 --verify 及 --sha256 核对现存 Word，手工变更不得静默覆盖。
