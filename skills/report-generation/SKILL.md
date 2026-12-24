---
name: report-generation
description: 专项测试统一入口。编写专项测试用例、专项测试方法、性能验证、选型对比及飞书专项报告，确认测试项、核算工作量、分析实测并生成四段式 Word 报告。明确要求 Excel 用例表时使用 testcase-iteration。
---

# 专项测试与报告

先读[团队公共规则](references/team-rules.md)和[专项报告规则](references/report-rules.md)。本技能随 v0.9.3 分发。记录入口路径、版本、渠道、提交和内容指纹，包内查 build-info.json，仓库查 Git 与未提交状态。未知时记录当前技能文件摘要，镜像可见不代表实际命中。

## 1. 确定交付物

涉及专项用例、对比或飞书交付时读[PIT-008](references/pitfalls/special-report.md)。“专项测试用例”按专项处理。常规 Excel 工作簿交给 testcase-iteration，明确要求自动化才交给 pytest-generation。同一任务要报告和 Excel 时分别核对。只在无法判断交付物时询问。对比总报告和版本测试总结报告不套此模板。

- 只要空模板时，直接复制[评审通过的空模板](assets/templates/专项测试报告模板_v2.0.docx)，保留全部可填控件。
- 编写方法或审查时，按当前阶段处理。已有确认不重复提问。用户只要方法草稿时可先交对话或 Markdown，顺序与 Word 一致。
- 飞书是交付渠道，保留 Word 结构。实际导入效果单独核验，不默认上传。
- 本技能只做执行准备和数据分析。实机调试须在目标项目单独授权。本知识库禁止连接设备、执行来源测试或 collection。

## 2. 资料与方法

按[内部收集步骤](internal/test-item-collection/INTERNAL.md)读收集方法、写法与验收项。逐条检查提测单、需求、规格和已有报告，给出覆盖清单。先确认测试项、目的、指标、适用对象与缺口，再为已确认项编写方法。新增资料只复查受影响部分。

先给出工作量、采集下限、工装及现场依赖。核对每个工况的可执行性、各机差异、异常和恢复条件。全量改抽测要列明未覆盖部分并确认。生成 Word 前展示拟写的概述和方法。无实测时允许先交付方法稿，实测与结论保持未执行或待确认。

## 3. 数据和交付

按[四段结构](references/report-structure.md)和[证据规则](references/result-writing.md)核对对象、工况、轮次、指标和判据。先在对话总结观察、证据缺口、分项结论及总体建议。确认后才回填，缺证据或缺判据保留待确认。临时试验不混入正式统计，用户明确不记录时停止记录。

在[填写脚本](internal/test-item-collection/scripts/fill_report_plan.py)所在目录运行，依赖 python-docx。先读[输入示例](internal/test-item-collection/assets/plan-example.json)、[多工况示例](internal/test-item-collection/assets/comparison-example.json)及证据规则。先检查再生成，保存到目标项目，已有文件自动另存。

```text
python fill_report_plan.py --plan plan.json --check
python fill_report_plan.py --plan plan.json --project-dir 目标项目 --receipt
python fill_report_plan.py --plan plan.json --verify 报告.docx --sha256 交接摘要
```

按[交付核对](references/generation-acceptance.md)复核最终 Word。列出已确认、待补、阻塞、抽测和未执行范围。同步唯一交接，核对实际路径、时间、阶段和摘要。模型负责资料语义与逐页排版，静态检查只覆盖可计算的部分。
