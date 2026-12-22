import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/report-generation/internal/test-item-collection/scripts/fill_report_plan.py"
EXAMPLE = ROOT / "skills/report-generation/internal/test-item-collection/assets/plan-example.json"


def load_example():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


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
            self.assertIn("实测数据、截图日志、测试结果和结论待实测后填写。", text)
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
            self.assertIn("2.6 结论\n待确认", text)
            self.assertIn("未执行\n待确认", text)
            self.assertNotIn("2.6 结论\n通过", text)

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

    def test_unified_comparison_can_write_ranking(self):
        plan = load_example()
        plan["report_type"] = "多产品对比专项"
        plan["objects"] = "A、B"
        plan["value_method"] = "统一采集入口、取值阶段和统计口径"
        plan["overview"]["environment"]["对比条件"] = "同一场地、同一固件、同一取值窗口"
        plan["overall"] = {"comparison": "A 优于 B"}
        with tempfile.TemporaryDirectory() as tmp:
            text = document_text(run_fill(plan, tmp))
            self.assertIn("A 优于 B", text)
            self.assertNotIn("本轮暂不对比", text)


if __name__ == "__main__":
    unittest.main()
