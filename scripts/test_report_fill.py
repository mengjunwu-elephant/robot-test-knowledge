import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from docx import Document
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/report-generation/internal/test-item-collection/scripts/fill_report_plan.py"
EXAMPLE = ROOT / "skills/report-generation/internal/test-item-collection/assets/plan-example.json"
TEMPLATE = ROOT / "skills/report-generation/assets/templates/专项测试报告模板_v2.0.docx"


def load_example():
    plan = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    # Replay confirmed inputs explicitly; a bare draft has no approval flags.
    plan.update(results_confirmed=True, expected_confirmed=True,
                conclusion_confirmed=True, comparison_confirmed=True)
    return plan


def comparison_plan(objects="A、B"):
    plan = load_example()
    plan.update(
        report_type="多产品对比专项",
        objects=objects,
        value_method="峰值，统一采集窗口和统计口径",
        value_method_unified=True,
        better="higher",
        overall={"comparison": "A 优于 B"},
    )
    plan["overview"]["environment"]["对比条件"] = "同一场地、同一固件、同一取值窗口"
    return plan


def run_fill(plan, project_dir, output=None):
    plan_path = Path(project_dir) / "plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    command = [sys.executable, "-X", "utf8", str(SCRIPT), "--plan", str(plan_path), "--project-dir", str(project_dir)]
    if output is not None:
        command.extend(["--output", str(output)])
    completed = subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8")
    return Path(completed.stdout.strip())


def document_text(path):
    doc = Document(path)
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            parts.extend(cell.text for cell in row.cells)
    return "\n".join(parts)


class ReportFillTests(unittest.TestCase):
    def test_review_samples_replayed_in_final_word(self):
        audit = ROOT / "docs/维护/v0.9.1框架与三项技能审查.json"
        cases = json.loads(audit.read_text(encoding="utf-8"))["docx"]["cases"]
        self.assertEqual(len(cases), 14)
        for sample in cases:
            key, fields = sample["id"], sample["input"]
            with self.subTest(key=key), tempfile.TemporaryDirectory() as tmp:
                compare = "object_data" in fields["item"]
                plan = comparison_plan() if compare else load_example()
                plan["pending_items"] = []
                plan["overall"] = fields["overall"]
                plan["confirmed_items"][0].update(fields["item"])
                if compare:
                    plan["better"] = "lower"
                doc = Document(run_fill(plan, tmp))
                paragraphs = [p.text for p in doc.paragraphs]
                verdict = doc.tables[-1].rows[-1].cells[-1].text
                if key in {"true_pos", "numeric_zero", "numeric_zero_string"}:
                    self.assertEqual(verdict, "通过")
                elif key in {"contradiction", "summary_control"}:
                    self.assertEqual(verdict, "不通过")
                    self.assertIn("通过 0 项，不通过 1 项。", "\n".join(paragraphs))
                else:
                    self.assertNotIn(verdict, ("通过", "不通过"))
                self.assertEqual(paragraphs[paragraphs.index("2.4 结论")+1], verdict)
                self.assertNotIn("本次专项测试全部通过", "\n".join(paragraphs))
                if compare:
                    self.assertEqual("A 优于 B" in "\n".join(paragraphs), key == "valid_compare")
                if key.startswith("numeric_zero"):
                    self.assertEqual(doc.tables[-2].cell(1, 1).text, "0")

    def test_check_numeric_contract_and_status(self):
        import runpy
        decision = runpy.run_path(str(SCRIPT))["decision"]
        item = dict(expected_confirmed=True,conclusion_confirmed=True,data="5 mm", expected="误差不超过 2 mm", conclusion="通过")
        for patch in [{}, {"data": "1 cm"}, {"expected_confirmed": False},
                      {"data": "2 mm", "period": "history"}, {"data": "2 mm", "status": "部分完成"},
                      {"data": {"unit":"mm","reading":[]}}, {"data": "test-004.csv"}]:
            self.assertNotEqual(decision({**item, **patch})[1], "通过")
        self.assertEqual(decision({**item, "data":"2 mm"})[1], "通过")
        self.assertEqual(decision({**item, "data": {"unit":"mm","value":0}})[1], "通过")
        self.assertEqual(decision({**item, "conclusion":"不通过"})[1], "不通过")

    def test_comparison_direction_period_and_units(self):
        import runpy
        check = runpy.run_path(str(SCRIPT))["comparison_conclusion"]
        plan = comparison_plan()
        item = plan["confirmed_items"][0]
        for bad in ({"status":"未执行"}, {"period":"history"}, {"round":"other"},
                    {"data":"5 mm"}, {"data":"7 ms"}, {"method":"different"}):
            item["object_data"] = {"A":{"data":"6 ms"}, "B":{"data":"4 ms", **bad}}
            self.assertEqual(check(plan), "待确认")
        item["object_data"] = {"A":"6 ms", "B":"4 ms"}
        plan.pop("better")
        self.assertEqual(check(plan), "待确认")

    def test_scope_excludes_history_simulation_and_wrong_version(self):
        import runpy
        api = runpy.run_path(str(SCRIPT))
        plan = comparison_plan()
        plan["target_version"] = "v2"
        item = plan["confirmed_items"][0]
        a = dict(data="6 ms", version="v2", evidence_kind="hardware")
        b = dict(data="4 ms", version="v2", evidence_kind="hardware")
        for patch,reason in [({"period":"history"},"历史参考"), ({"evidence_kind":"simulation"},"仅仿真"),
                             ({"version":"v1"},"版本不匹配"), ({"version":None},"版本不匹配")]:
            item["object_data"] = {"B":{**b,**patch}, "A":a}
            self.assertEqual(api["comparison_conclusion"](plan), "待确认")
            self.assertIn(reason,api["display_measurement"](api["object_records"](api["scoped_items"](plan)[0])["B"]))
            subject = dict(expected_confirmed=True,conclusion_confirmed=True,expected="≤ 7 ms",conclusion="通过",target_version="v2")
            self.assertEqual(api["decision"]({**subject,**a})[1],"通过")
            self.assertNotEqual(api["decision"]({**subject,**b,**patch})[1],"通过")
        item["object_data"] = {"A":a, "B":b}
        self.assertIn("A 优于 B",api["comparison_conclusion"](plan))
        self.assertEqual(api["comparison_conclusion"]({**plan,"comparison_confirmed":False}),"待确认")
        self.assertEqual(api["comparison_conclusion"]({**plan,"round":"待确认"}),"待确认")
        item["object_data"] = [{"name":"A",**a},{"name":"B",**b},{"name":"B",**b}]
        self.assertEqual(api["comparison_conclusion"](plan),"待确认")

    def test_simulated_observation_stays_visible_in_saved_word(self):
        plan = load_example()
        item = dict(data={"value":0,"unit":"mm"}, expected="≤2 mm", conclusion="通过")
        plan["confirmed_items"] = [dict(item,name="实测"),dict(item,name="模拟",evidence_kind="simulation")]
        with tempfile.TemporaryDirectory() as tmp:
            path=run_fill(plan,tmp)
            text=document_text(path)
            table=next(t for t in Document(path).tables if t.cell(0,0).text=="工况")
            self.assertEqual(table.cell(1,1).text,"0 mm")
            self.assertIn("0 mm（仅仿真，不计入本轮）",text)
            self.assertIn("通过 1 项，不通过 0 项",text)
            self.assertIn("待确认 1 项",text)

    def test_mixed_totals_preserve_known_failure(self):
        plan = load_example()
        plan["confirmed_items"] = [dict(name="失败项", data="5 mm", expected="误差不超过 2 mm", conclusion="不通过"),
                                   dict(name="未测",status="未执行"), dict(name="部分", status="部分完成")]
        plan["overall"] = {"summary":"本次专项测试全部通过。"}
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            for phrase in ["通过 0 项，不通过 1 项", "未执行 1 项", "部分完成 1 项", "范围外待确认 1 项"]:
                self.assertIn(phrase, text)
            self.assertNotIn("全部通过", text)

    def test_help_does_not_require_writing_report(self):
        completed = subprocess.run(
            [sys.executable, "-X", "utf8", str(SCRIPT), "--help"],
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertIn("--plan", completed.stdout)

    def test_example_plan_generates_pending_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = run_fill(load_example(), tmp)
            text = document_text(output)
            self.assertTrue(output.exists())
            self.assertIn("实测证据：待补充", text)
            self.assertIn("执行状态：未执行。", text)
            self.assertIn("未执行，不写结论", text)
            self.assertNotIn("已执行", text)

    def test_executed_item_keeps_status_and_pass_consistent(self):
        plan = load_example()
        item = plan["confirmed_items"][0]
        item.update(
            {
                "status": "已执行",
                "expected": "记录数大于等于 3",
                "data": "有效次数 4",
                "evidence": "run-004.csv",
                "result": "有效次数 4，达到 3 次要求",
                "conclusion": "通过",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertNotIn("结果待填", text)
            self.assertIn("执行状态：已执行。", text)
            self.assertIn("已执行", text)
            self.assertIn("通过", text)
            self.assertNotIn("执行状态：未执行。", text)

    def test_missing_data_rewrites_pass_to_pending(self):
        plan = load_example()
        plan["confirmed_items"][0]["conclusion"] = "通过"
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("执行状态：未执行。", text)
            self.assertIn("2.4 结论\n未执行，待确认", text)
            self.assertIn("P1\n未执行，待确认", text)
            self.assertNotIn("2.4 结论\n通过", text)

    def test_second_save_keeps_manual_evidence(self):
        plan = load_example()
        with tempfile.TemporaryDirectory() as tmp:
            first = run_fill(plan, tmp)
            doc = Document(first)
            doc.add_paragraph("手工补录证据：manual-note")
            doc.save(first)
            second = run_fill(plan, tmp)
            self.assertNotEqual(first, second)
            self.assertTrue(second.name.endswith(" (2).docx"))
            self.assertIn("手工补录证据：manual-note", document_text(first))
            self.assertNotIn("手工补录证据：manual-note", document_text(second))
            third = run_fill(plan, tmp)
            self.assertTrue(third.name.endswith(" (3).docx"))

    def test_specified_existing_output_saves_new_file(self):
        plan = load_example()
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "指定报告.docx"
            first = run_fill(plan, tmp, output=target)
            self.assertEqual(first, target)
            second = run_fill(plan, tmp, output=target)
            self.assertEqual(second.name, "指定报告 (2).docx")
            self.assertTrue(target.exists())

    def test_ununified_comparison_does_not_write_ranking(self):
        plan = load_example()
        plan["report_type"] = "多产品对比专项"
        plan["objects"] = "A、B"
        plan["value_method"] = "取值方式未统一"
        plan["overall"] = {"comparison": "A 优于 B"}
        plan["overview"]["environment"].pop("对比条件", None)
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("取值方式未统一，本轮暂不对比。", text)
            self.assertIn("待确认", text)
            self.assertNotIn("A 优于 B", text)
            self.assertNotIn("不适用", text)

    def test_overall_summary_cannot_pass_when_items_pending(self):
        plan = load_example()
        plan["confirmed_items"][0]["conclusion"] = "通过"
        plan["overall"] = {"summary": "所有测试项通过"}
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("待确认", text)
            self.assertNotIn("所有测试项通过", text)

    def test_pending_expected_with_note_cannot_pass(self):
        plan = load_example()
        item = plan["confirmed_items"][0]
        item.update(
            {
                "status": "已执行",
                "data": "有效次数 4",
                "expected": "待确认：规格未提供阈值",
                "conclusion": "通过",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertRegex(text, r"2\.4 结论\n(?:未执行，)?待确认")
            self.assertNotIn("2.4 结论\n通过", text)

    def test_explicit_unexecuted_keeps_historical_data(self):
        plan = load_example()
        item = plan["confirmed_items"][0]
        item.update(
            {
                "status": "未执行",
                "data": "历史参考值 4",
                "expected": "至少 3 次",
                "result": "历史测试结果：有效次数 4",
                "conclusion": "通过",
            }
        )
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("执行状态：未执行。", text)
            self.assertIn("历史参考值 4", text)
            self.assertIn("历史测试结果：有效次数 4", text)
            self.assertRegex(text, r"2\.4 结论\n(?:未执行，)?待确认")
            self.assertNotIn("执行状态：已执行。", text)
            self.assertNotIn("2.4 结论\n通过", text)

    def test_comparison_without_object_data_is_pending(self):
        plan = load_example()
        plan["report_type"] = "多产品对比专项"
        plan["objects"] = "A、B"
        plan.update(value_method_unified=True, better="higher")
        plan["value_method"] = "统一采集入口、取值阶段和统计口径"
        plan["overview"]["environment"]["对比条件"] = "同一场地、同一固件、同一取值窗口"
        plan["overall"] = {"comparison": "A 优于 B"}
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("对比结论：待确认", text)
            self.assertNotIn("A 优于 B", text)

    def test_incomparable_value_method_does_not_rank(self):
        plan = load_example()
        plan["report_type"] = "多产品对比专项"
        plan["objects"] = "A、B"
        plan["value_method"] = "A 使用原始值，B 使用滤波值，无法直接比较"
        plan["overview"]["environment"]["对比条件"] = "同一场地、同一固件、同一取值窗口"
        plan["confirmed_items"][0]["object_data"] = {
            "A": {"data": "有效次数 4"},
            "B": {"data": "有效次数 3"},
        }
        plan["overall"] = {"comparison": "A 优于 B"}
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("取值方式未统一，本轮暂不对比。", text)
            self.assertNotIn("A 优于 B", text)

    def test_unified_comparison_can_write_ranking(self):
        plan = load_example()
        plan["report_type"] = "多产品对比专项"
        plan["objects"] = "A、B"
        plan.update(value_method_unified=True, better="higher")
        plan["value_method"] = "统一采集入口、取值阶段和统计口径"
        plan["overview"]["environment"]["对比条件"] = "同一场地、同一固件、同一取值窗口"
        plan["confirmed_items"][0].update(
            {
                "status": "已执行",
                "expected": "记录数大于等于 3",
                "object_data": {
                    "A": {"data": "有效次数 5"},
                    "B": {"data": "有效次数 4"},
                },
            }
        )
        plan["overall"] = {"comparison": "A 优于 B"}
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("A 优于 B", text)
            self.assertIn("本轮对比对象：A、B。", text)
            self.assertNotIn("本轮暂不对比", text)

    def test_comparison_ranks_only_objects_with_data(self):
        plan = load_example()
        plan["report_type"] = "多产品对比专项"
        plan["objects"] = "A、B、C"
        plan.update(value_method_unified=True, better="higher")
        plan["value_method"] = "统一采集入口、取值阶段和统计口径"
        plan["overview"]["environment"]["对比条件"] = "同一场地、同一固件、同一取值窗口"
        plan["confirmed_items"][0]["object_data"] = {
            "A": {"data": "有效次数 4"},
            "B": {"data": "有效次数 5"},
        }
        plan["overall"] = {"comparison": "B 优于 A"}
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("B 优于 A", text)
            self.assertIn("本轮对比对象：A、B。", text)
            self.assertIn("未纳入对比的对象：C。", text)

    def test_measurement_placeholders_do_not_count_but_zero_does(self):
        for data, status, verdict in [
            ("未执行", "未执行", "待确认"),
            ("暂无数据", "未执行", "待确认"),
            ({"记录": []}, "未执行", "待确认"),
            ({"记录": ["未执行"]}, "未执行", "待确认"),
            (0, "已执行", "通过"),
            (False, "已执行", "通过"),
        ]:
            with self.subTest(data=data), tempfile.TemporaryDirectory() as tmp:
                plan = load_example()
                item = plan["confirmed_items"][0]
                item.update(data=data, expected=False if data is False else "异常次数为 0", conclusion="通过")
                text = document_text(run_fill(plan, tmp))
                self.assertIn(f"执行状态：{status}。", text)
                self.assertIn("2.4 结论\n" + ("未执行，" if status=="未执行" else "") + verdict, text)
                self.assertEqual("总体结论：通过 1 项" in text, status == "已执行")

    def test_missing_acceptance_standard_cannot_authorize_a_verdict(self):
        plan = load_example()
        plan["confirmed_items"][0].update(data="有效次数 4", expected="无验收标准", conclusion="通过")
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("执行状态：已执行。", text)
            self.assertRegex(text, r"2\.4 结论\n(?:未执行，)?待确认")

    def test_overall_verdict_uses_confirmed_item_conclusions(self):
        for conclusion, status, summary in [
            ("不通过", "已执行", "通过 0 项，不通过 1 项。"),
            ("通过", "已执行", "通过 1 项，不通过 0 项。"),
            ("通过（本轮指标已核实）", "已执行", "通过 1 项，不通过 0 项。"),
            ("", "已执行", "待确认"),
            ("待确认：待复核", "已执行", "待确认"),
            ("部分样本通过", "部分完成", "待确认"),
        ]:
            with self.subTest(conclusion=conclusion, status=status), tempfile.TemporaryDirectory() as tmp:
                plan = load_example()
                plan["pending_items"] = []
                plan["confirmed_items"][0].update(status=status, data="有效次数 1" if conclusion == "不通过" else "有效次数 4",
                            expected="至少 3 次", conclusion=conclusion)
                plan["overall"] = {"summary": "所有指标符合验收要求，平均耗时 6 ms。通过串口读取 4 次。"}
                text = document_text(run_fill(plan, tmp))
                self.assertIn(f"总体结论：{summary}\n平均耗时 6 ms。通过串口读取 4 次。", text)
                self.assertNotIn("所有指标符合验收要求", text)

    def test_overall_verdict_preserves_evidence_following_a_colon(self):
        plan = load_example()
        plan["overall"] = {"summary": "本轮结论为通过：有效次数 4。"}
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("总体结论：待确认", text)
            self.assertNotIn("有效次数 4。", text)  # no measurement in this item
            self.assertNotIn("本轮结论为通过", text)

    def test_comparison_excludes_historical_data_and_does_not_combine_test_items(self):
        plan = comparison_plan()
        item = plan["confirmed_items"][0]
        item.update(status="未执行", object_data={"A": "历史参考值 4", "B": "历史参考值 2"})
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("对比结论：待确认", text)
            self.assertIn("历史参考值 4", text)
            self.assertIn("历史参考值 2", text)
            self.assertNotIn("执行状态：已执行。", text)
            self.assertNotIn("A 优于 B", text)
        item.update(status="已执行", name="响应时间", object_data={"A": "10 ms"})
        plan["confirmed_items"].append(dict(item, name="有效次数", object_data={"B": "20 次"}))
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("对比结论：待确认", text)
            self.assertNotIn("A 优于 B", text)

    def test_comparison_requires_confirmed_measurement_method(self):
        plan = comparison_plan()
        plan["confirmed_items"][0]["object_data"] = {"A": "10 ms", "B": "5 ms"}
        plan.pop("value_method_unified")
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("对比结论：待确认", text)
            self.assertNotIn("A 优于 B", text)
        plan["value_method"] = "A 取峰值，B 取均值"
        for unified in [None, True]:
            with self.subTest(unified=unified), tempfile.TemporaryDirectory() as tmp:
                plan["value_method_unified"] = unified
                text = document_text(run_fill(plan, tmp))
                self.assertIn("取值方式未统一，本轮暂不对比。", text)
                self.assertNotIn("A 优于 B", text)
        plan["value_method"] = "两款样机均记录峰值"
        plan["value_method_unified"] = False
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("取值方式未统一，本轮暂不对比。", text)
            self.assertIn("下一轮统一采集入口", text)
        plan.update(value_method="A 取峰值，B 取峰值（同一窗口）", value_method_unified=True)
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("对比结论：A 优于 B。", text)

    def test_comparison_rejects_rankings_with_uncovered_or_undeclared_objects(self):
        plan = comparison_plan(["A", "B", "C"])
        plan["confirmed_items"][0]["object_data"] = {"A": "4 次", "B": "2 次", "D": "6 次"}
        for ranking in ["C 优于 A 优于 B", "D 优于 A", "A 优于 B。C 列首位", "A 优于 B，B 优于 A", "A 优于 B 优于 A"]:
            with self.subTest(ranking=ranking), tempfile.TemporaryDirectory() as tmp:
                plan["overall"]["comparison"] = ranking
                text = document_text(run_fill(plan, tmp))
                self.assertIn("对比结论：待确认", text)
                self.assertNotIn(ranking, text)
        plan["overall"]["comparison"] = "A 优于 B"
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("A 优于 B。本轮对比对象：A、B。未纳入对比的对象：C。", text)
        plan["confirmed_items"][0]["object_data"]["C"] = "1 次"
        plan["overall"]["comparison"] = "A 优于 B 优于 C。"
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("A 优于 B 优于 C。本轮对比对象：A、B、C。", text)

    def test_result_field_preserves_observations_and_removes_verdicts(self):
        plan = load_example()
        item = plan["confirmed_items"][0]
        item.update(result="该项通过。", comparison_note="结论：通过")
        with tempfile.TemporaryDirectory() as tmp:
            document = Document(run_fill(plan, tmp))
            self.assertFalse(any(p.text.startswith(("观察记录：", "对照说明：")) for p in document.paragraphs))
        item["result"] = "通过串口读取到 4 次，因此该项测试通过。失败次数为 0。"
        item["object_data"] = {"A": {"result": "测试通过（记录齐全）"}, "B": {"result": "不通过"}}
        with tempfile.TemporaryDirectory() as tmp:
            document = Document(run_fill(plan, tmp))
            observations = next(p.text for p in document.paragraphs if p.text.startswith("观察记录："))
            self.assertEqual(observations, "观察记录：" + "通过串口读取到 4 次，失败次数为 0。\nA：记录齐全")

    def test_generated_report_preserves_template_tables_by_report_type(self):
        plan = comparison_plan(["A", "B", "C"])
        plan["overview"]["object_preparation"] = {"A": {"采集入口及处理链路": "串口 UART1"}}
        plan["confirmed_items"][0].update(condition="1-01，静止", object_data={"A": 0, "B": "5 ms"})
        with tempfile.TemporaryDirectory() as tmp:
            document = Document(run_fill(plan, tmp))
            tables = {table.rows[0].cells[0].text: table for table in document.tables}
            self.assertIn("A：采集入口及处理链路 串口 UART1", "\n".join(p.text for p in document.paragraphs))
            measurements = tables["工况"]
            self.assertEqual([cell.text for cell in measurements.rows[0].cells], ["工况", "A", "B", "C"])
            self.assertEqual([cell.text for cell in measurements.rows[1].cells], ["1-01，静止", "0", "5 ms", "待确认"])
            self.assertNotIn("验证项", tables)
            self.assertEqual([c.text for c in tables["序号"].rows[0].cells], ["序号","测试项","优先级","测试结论"])
        with tempfile.TemporaryDirectory() as tmp:
            document = Document(run_fill(load_example(), tmp))
            tables = {table.rows[0].cells[0].text: table for table in document.tables}
            paragraphs = {paragraph.text for paragraph in document.paragraphs}
            self.assertNotIn("准备记录项目", tables)
            self.assertNotIn("3.2 对比结论", paragraphs)
            self.assertIn("3.2 后续建议", paragraphs)
            self.assertEqual([cell.text for cell in tables["工况"].rows[0].cells],
                             ["工况", "第 1 轮", "统计值"])

    def test_multiple_object_report_type_alias_keeps_comparison(self):
        plan = comparison_plan(["样机 A", "样机 B", "样机 C"])
        plan["report_type"] = "多对象对比专项"
        plan["better"] = "lower"
        plan["confirmed_items"][0]["object_data"] = {"样机 A": "3 mm", "样机 B": "8 mm", "样机 C": "未执行"}
        plan["overall"]["comparison"] = "样机 A 优于 样机 B"
        with tempfile.TemporaryDirectory() as tmp:
            path = run_fill(plan, tmp)
            text = document_text(path)
            self.assertIn("多对象对比专项", text)
            self.assertIn("对比结论：样机 A 优于 样机 B。", text)
            self.assertIn("未纳入对比的对象：样机 C。", text)
            document = Document(path)
            measurements = next(table for table in document.tables if table.cell(0, 0).text == "工况")
            self.assertEqual([cell.text for cell in measurements.rows[0].cells],
                             ["工况", "样机 A", "样机 B", "样机 C"])
            self.assertEqual(measurements.cell(1, 3).text, "未执行")

    def test_word_tables_repeat_headers_and_keep_rows_together(self):
        with tempfile.TemporaryDirectory() as tmp:
            report = run_fill(comparison_plan(), tmp)
            for path in (report, TEMPLATE):
                with self.subTest(path=path):
                    tables = Document(path).tables
                    self.assertGreater(len(tables), 1)
                    for index, table in enumerate(tables):
                        for row_index, row in enumerate(table.rows):
                            properties = row._tr.trPr
                            self.assertIsNotNone(properties)
                            self.assertIsNotNone(properties.find(qn("w:cantSplit")))
                            self.assertEqual(properties.find(qn("w:tblHeader")) is not None,
                                             row_index == 0)
                        if index > 0:
                            self.assertTrue(all(cell.paragraphs[0].paragraph_format.keep_with_next
                                                for cell in table.rows[0].cells))

    def test_concurrent_saves_create_independent_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "same.docx"

            def worker(index):
                plan = load_example()
                plan["overview"]["purpose"] = f"并发标识 {index}"
                plan_path = Path(tmp) / f"plan-{index}.json"
                plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
                completed = subprocess.run(
                    [
                        sys.executable,
                        "-X",
                        "utf8",
                        str(SCRIPT),
                        "--plan",
                        str(plan_path),
                        "--project-dir",
                        tmp,
                        "--output",
                        str(target),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                )
                return Path(completed.stdout.strip())

            with ThreadPoolExecutor(max_workers=8) as pool:
                outputs = list(pool.map(worker, range(8)))
            self.assertEqual(len(set(outputs)), 8)
            markers = []
            for path in outputs:
                self.assertTrue(path.exists())
                text = document_text(path)
                found = [f"并发标识 {index}" for index in range(8) if f"并发标识 {index}" in text]
                self.assertEqual(len(found), 1)
                markers.extend(found)
            self.assertEqual(sorted(markers), [f"并发标识 {index}" for index in range(8)])


if __name__ == "__main__":
    unittest.main()
