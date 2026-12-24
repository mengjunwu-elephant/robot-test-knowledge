"""Offline regression for the four-section Word master, planning and receipts."""
import json
from pathlib import Path
import runpy
import tempfile
import unittest

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

ROOT = Path(__file__).resolve().parents[1]
INTERNAL = ROOT / "skills/report-generation/internal/test-item-collection"
api = runpy.run_path(str(INTERNAL / "scripts/fill_report_plan.py"))
renderer = api["load_renderer"]()


def example():
    return json.loads((INTERNAL / "assets/plan-example.json").read_text(encoding="utf8"))


def matrix(count=8):
    plan = example()
    plan.update(objects=["样机 A", "样机 B", "样机 C"], report_type="多产品对比专项", pending_items=[])
    sizes = [4, 3, 5, 6, 6, 6, 7, 7] if count == 8 else [1]*count
    plan["confirmed_items"] = [
        dict(plan["confirmed_items"][0], name=f"功能 {i}", priority=f"P{(i-1)%3+1}",
             conditions=[dict(condition=f"{i}-{j+1:02d}") for j in range(size)])
        for i, size in enumerate(sizes, 1)]
    return plan


def render(plan):
    report = api["describe"](plan)
    doc = renderer.render(report)
    with tempfile.TemporaryDirectory() as tmp:
        path = api["save_exclusive"](doc, Path(tmp)/"file.docx", renderer, report)
        return Document(path), report


class ReportMatrixTests(unittest.TestCase):
    def test_approved_master_only(self):
        master = renderer.master()
        self.assertEqual(len(renderer.tags(master.element)), 32)
        self.assertEqual(list(renderer.TEMPLATE.parent.glob("*.docx")), [renderer.TEMPLATE])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"broken.docx"
            master.tables[2]._tbl.getparent().remove(master.tables[2]._tbl)
            master.save(path)
            with self.assertRaisesRegex(ValueError, "模板"):
                renderer.master(path)

    def test_matrix_roundtrip(self):
        doc, report = render(matrix())
        self.assertEqual(len(doc.tables), 10)
        self.assertEqual(sum(len(t.rows)-1 for t in doc.tables[1:-1]), 44)
        self.assertEqual(sum(len(row.cells)-1 for t in doc.tables[1:-1] for row in t.rows[1:]), 132)
        self.assertEqual(sum(p.text.count("：待补充") for p in doc.paragraphs if p.text.startswith("实测证据")),24)
        self.assertEqual(len(doc.tables[-1].rows),9)
        self.assertFalse(renderer.tags(doc.element))
        self.assertEqual(doc.paragraphs[0].runs[0].font.size, Pt(26))
        self.assertEqual(str(doc.paragraphs[1].runs[0].font.color.rgb), "245BDB")
        self.assertEqual(doc.paragraphs[2].runs[0].font.size,Pt(16))
        self.assertEqual(doc.paragraphs[3].runs[0]._r.rPr.rFonts.get(qn("w:eastAsia")),"等线")
        self.assertFalse(any(r.is_external or r.reltype.endswith("/glossaryDocument") for r in doc.part.rels.values()))
        self.assertEqual(sum(p.text.endswith(" 实测数据") for p in doc.paragraphs), 8)
        self.assertNotIn("报告登记","\n".join(p.text for p in doc.paragraphs))

    def test_count_and_order(self):
        plan = matrix(11)
        plan["overview"]["scope"] = "共 9项测试"
        with self.assertRaisesRegex(ValueError, "9 项.*11 项"):
            api["describe"](plan)
        plan["overview"]["scope"] = "共 11 项测试"
        doc, model = render(plan)
        scope = next(p for p in doc.paragraphs if p.text.startswith("多产品对比专项"))
        scope.text = "共 9 项"
        with self.assertRaisesRegex(ValueError, "1.3"):
            renderer.verify(doc, model)
        scope.text = model["overview"]["scope"]
        t = doc.tables[-1]._tbl
        t[3].addprevious(t[4])
        with self.assertRaisesRegex(ValueError, "汇总第"):
            renderer.verify(doc, model)

    def test_modified_handover_and_measurements(self):
        doc, report = render(example())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"saved.docx"
            doc.save(path)
            before = api["receipt"](path,report)
            doc.tables[1].cell(1,1).text = "0 ms"
            doc.save(path)
            self.assertNotEqual(before["sha256"], api["receipt"](path,report)["sha256"])
            with self.assertRaisesRegex(ValueError, "工况"):
                renderer.verify(Document(path),report)

    def test_low_fps_and_resource_budget(self):
        plan = example()
        plan["workload"] = [dict(modes=154,repeats=3,seconds=10),dict(modes=2,repeats=3,seconds=10)]
        self.assertEqual(api["preflight"](plan)["minimum_seconds"],4680)
        plan["workload"] = [dict(modes=1,repeats=1,seconds=10,frames=30,fps=1)]
        plan["confirmed_items"][0].update(fixed_focus=True, requires_focus_adjustment=True)
        plan["requirements"][0]["coverage"]="缺失"
        result=api["preflight"](plan)
        self.assertEqual(result["minimum_seconds"],30)
        for marker in ("固焦","窗口不足","缺覆盖","expected"):
            self.assertIn(marker,str(result["gaps"]))

    def test_sampling_counts(self):
        c = dict(modes=175,sampled=12,attempts={"完整":30,"中断":12,"超时":1,"对照":1})
        plan = dict(coverage=c)
        with self.assertRaisesRegex(ValueError, "抽测"):
            api["coverage"](plan)
        c["scope_confirmed"] = True
        for fact in ("175 档","12 档","163 档","44 次","完整 30 次"):
            self.assertIn(fact,api["coverage"](plan))

    def test_single_multi_round_no_averaging(self):
        plan=example()
        plan.update(results_confirmed=True)
        item=plan["confirmed_items"][0]
        item["conditions"]=[{"condition":"工况一","rounds":[0,False,2,3]},{"condition":"工况二","rounds":[9]}]
        doc,_ = render(plan)
        self.assertEqual([c.text for c in doc.tables[1].rows[1].cells],["工况一","0","False","2","—"])
        self.assertEqual(doc.tables[2].cell(1,1).text,"3")
        self.assertEqual(len(doc.tables[2].rows),2)
        item["conditions"][0]["rounds"] = [{"round":2,"data":5},{"round":2,"data":7}]
        with self.assertRaisesRegex(ValueError,"重复轮次"):
            render(plan)

    def test_confirmation_gate(self):
        plan = example()
        item = plan["confirmed_items"][0]
        item.update(data=0, expected="≤ 2", conclusion="通过")
        with self.assertRaisesRegex(ValueError, "results_confirmed"):
            render(plan)
        plan.update(results_confirmed=True)
        for changes, verdict in [({}, "待确认"), (dict(expected_confirmed=True),"待确认"),
                                 (dict(conclusion_confirmed=True),"通过")]:
            plan.update(changes)
            doc,_ = render(plan)
            self.assertEqual(doc.tables[-1].cell(1,3).text,verdict)

    def test_interrupt_retry_keeps_evidence(self):
        plan=example()
        plan.update(results_confirmed=True,expected_confirmed=True,conclusion_confirmed=True)
        item=plan["confirmed_items"][0]
        item.update(expected="≥ 25 fps", conclusion="通过", rounds=[
            dict(round=1,data="4 fps",event="断连",evidence="old.log"),
            dict(round=2,data="0 fps",event="超时",evidence="timeout.log"),
            dict(round=3,data="30 fps",evidence="retry.log")])
        doc,_=render(plan)
        self.assertNotEqual(doc.tables[-1].cell(1,3).text, "通过")
        for key in ("old.log","timeout.log","retry.log","断连","超时"):
            self.assertIn(key,"\n".join(p.text for p in doc.paragraphs))

    def test_ranking_selects_one_round(self):
        plan=matrix(1)
        plan.update(results_confirmed=True,comparison_confirmed=True,value_method="同窗口",value_method_unified=True,
                    better="lower",overall={"comparison":"样机 A 优于 样机 B"})
        plan["overview"]["environment"]["对比条件"]="同一工况"
        case = plan["confirmed_items"][0]["conditions"][0]
        case.update(group="C",rounds=[dict(round=n,object_data={"样机 A":0,"样机 B":1}) for n in (1,2)])
        self.assertEqual(api["comparison_conclusion"](plan),"待确认")
        plan["overall"]["comparison_round"]=2
        self.assertIn("优于",api["comparison_conclusion"](plan))
        case["group"]="H"
        self.assertEqual(api["comparison_conclusion"](plan),"待确认")
        case.update(group="C",comparable=False)
        self.assertEqual(api["comparison_conclusion"](plan),"待确认")

    def test_history_and_interruption_cannot_be_overridden(self):
        plan = example()
        plan.update(results_confirmed=True, expected_confirmed=True, conclusion_confirmed=True)
        item = plan["confirmed_items"][0]
        item.update(conclusion="通过", expected="≤ 5 ms")
        for patch, reason in ((dict(period="history"),"历史参考"), (dict(event="中断"),"中断"),
                              (dict(evidence_kind="simulation"),"仅仿真"), (dict(valid=False),"有效性待确认")):
            with self.subTest(patch=patch):
                entry = dict(period="current",event="正常",valid=True,evidence_kind="hardware",data="1 ms")
                item["conditions"] = [dict(patch,condition="测试位置",rounds=[entry])]
                model = api["describe"](plan)["items"][0]
                self.assertNotEqual(model["summary"][-1], "通过")
                self.assertIn(reason,model["tables"][0][1][0][1])

    def test_legacy_rounds_keep_object_measurements(self):
        plan = matrix(1)
        plan.pop("report_type")
        plan.update(results_confirmed=True)
        case = plan["confirmed_items"][0]["conditions"][0]
        case["object_data"] = [dict(name=name,round=n,data=n+i,evidence=f"{n}-{i}.log")
                               for n in (1,2) for i,name in enumerate(plan["objects"])]
        doc,_ = render(plan)
        self.assertEqual([[c.text for c in r.cells[1:]] for r in doc.tables[1].rows[1:]],
                         [["1","2","3"],["2","3","4"]])
        self.assertTrue(any("2-2.log" in p.text for p in doc.paragraphs))
        case["object_data"][0]["results_confirmed"] = False
        with self.assertRaisesRegex(ValueError,"results_confirmed"):
            api["describe"](plan)

    def test_handwritten_method_and_environment_detected(self):
        doc,report = render(example())
        original = renderer.render(report)
        doc.tables[0].cell(1,1).text = "现场临时变更"
        with self.assertRaisesRegex(ValueError, "环境"):
            renderer.verify(doc,report,original)
        doc.paragraphs[3].text = "手工调整测试目的"
        with self.assertRaisesRegex(ValueError, "第 4 段"):
            renderer.verify(doc,report,original)

    def test_scope_preview_and_write_gate(self):
        plan = example()
        plan["coverage"]=dict(modes=175,sampled=12,attempts={"完整":30})
        preview=api["preflight"](plan)
        self.assertIn("163 档",preview["coverage"])
        self.assertIn("抽测范围待确认",str(preview["gaps"]))
        with self.assertRaisesRegex(ValueError,"抽测范围"):
            api["describe"](plan)

    def test_distinct_criterion_and_split_statistics(self):
        plan=example()
        plan.update(results_confirmed=True, expected_confirmed=True, conclusion_confirmed=True)
        item=plan["confirmed_items"][0]
        item.update(expected="≤ 1",conclusion="通过",conditions=[
            dict(condition="甲",rounds=[1],statistic="1"),
            dict(condition="乙",rounds=[2,2,2,2],expected="≤ 2",statistic="2")])
        doc,report=render(plan)
        self.assertEqual(doc.tables[1].rows[1].cells[-1].text,"1")
        self.assertEqual(doc.tables[2].rows[1].cells[-1].text,"2")
        self.assertIn("≤ 2",report["items"][0]["fields"]["window"])
        self.assertNotEqual(doc.tables[-1].cell(1,3).text,"通过")
        item["conditions"][1]["expected_confirmed"] = True
        self.assertEqual(api["describe"](plan)["items"][0]["summary"][-1],"通过")

    def test_empty_object_slots_and_mixed_layout(self):
        plan=matrix(1)
        item=plan["confirmed_items"][0]
        item["conditions"][0]["object_data"]=[dict(name=n,data=None) for n in plan["objects"]]
        self.assertEqual(api["describe"](plan)["items"][0]["decision"][0],"未执行")
        plan["results_confirmed"]=True
        item["data"]=0
        with self.assertRaisesRegex(ValueError,"归入对应工况"):
            api["describe"](plan)

    def test_four_objects_and_extra_table(self):
        plan=matrix(1)
        plan["objects"]=["设备"+str(i) for i in range(6)]
        doc,_=render(plan)
        self.assertEqual([len(t.columns) for t in doc.tables[1:-1]],[5,3])
        self.assertEqual(doc.tables[2].cell(0,2).text,"设备5")


if __name__ == "__main__":
    unittest.main()
