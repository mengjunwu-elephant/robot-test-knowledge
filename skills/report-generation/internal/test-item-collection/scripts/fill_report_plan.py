"""Fill a specialized-test report with confirmed items and test methods."""
import argparse
import json
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

NAVY = RGBColor(0x1F, 0x4E, 0x79)
HEADER_FILL = "1F4E79"
PLACEHOLDER_FILL = "FFF2CC"
LABEL_FILL = "D6E3F0"


def set_run_font(run, size, bold=False, color=None, east_asia="微软雅黑"):
    run.bold = bold
    run.font.size = Pt(size)
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(qn("w:eastAsia"), east_asia)
    if color is not None:
        run.font.color.rgb = color


def shade_cell(cell, fill):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill)
    shd.set(qn("w:val"), "clear")
    tcPr.append(shd)


def set_cell_border(cell):
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), "8FA4B8")
        tcBorders.append(element)
    tcPr.append(tcBorders)


def set_cell_text(cell, text, *, bold=False, size=10.5, fill=None, center=False, color=None):
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    paragraph.paragraph_format.space_before = Pt(2)
    paragraph.paragraph_format.space_after = Pt(2)
    run = paragraph.add_run("" if text is None else str(text))
    set_run_font(run, size, bold=bold, color=color)
    if fill:
        shade_cell(cell, fill)
    set_cell_border(cell)
    for p in cell.paragraphs:
        p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE


def add_paragraph(doc, text, *, size=11, bold=False, space_before=6, space_after=6, color=None, center=False):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER if center else WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(text)
    set_run_font(run, size, bold=bold, color=color)
    return p


def add_heading_styled(doc, text, level):
    size = 18 if level == 1 else 16
    return add_paragraph(doc, text, size=size, bold=True, space_before=14, space_after=8, color=NAVY)


def add_table(doc, headers, rows):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for i, header in enumerate(headers):
        set_cell_text(
            table.rows[0].cells[i],
            header,
            bold=True,
            size=10.5,
            fill=HEADER_FILL,
            center=True,
            color=RGBColor(255, 255, 255),
        )
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row):
            fill = PLACEHOLDER_FILL if str(value).startswith("【") else None
            set_cell_text(table.rows[r].cells[c], value, size=10.5, fill=fill)
    doc.add_paragraph()
    return table


def add_kv_table(doc, pairs):
    table = doc.add_table(rows=len(pairs), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, (key, value) in enumerate(pairs):
        set_cell_text(table.rows[i].cells[0], key, bold=True, size=10.5, fill=LABEL_FILL)
        fill = PLACEHOLDER_FILL if str(value).startswith("【") or str(value) in {"待确认", "YYYY-MM-DD"} else None
        set_cell_text(table.rows[i].cells[1], value, size=10.5, fill=fill)
        table.rows[i].cells[0].width = Cm(4.2)
        table.rows[i].cells[1].width = Cm(12.3)
    doc.add_paragraph()
    return table


def placeholder(text):
    return f"【{text}】"


def build_document(plan):
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = Pt(11)
    normal._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")

    module = plan.get("module") or "模块"
    special = plan.get("special_name") or "专项测试"
    add_paragraph(
        doc,
        f"软件测试报告 — {module}{special}",
        size=22,
        bold=True,
        space_before=0,
        space_after=10,
        color=NAVY,
        center=True,
    )
    add_paragraph(
        doc,
        "本报告已写入确认后的测试项、概述和测试方法。实测数据、截图日志、测试结果和结论待实测后填写。",
        size=10.5,
        space_before=0,
        space_after=12,
        center=True,
    )

    add_heading_styled(doc, "0. 报告登记", 1)
    add_kv_table(
        doc,
        [
            ("项目名称", plan.get("project_name") or "待确认"),
            ("专项名称", special),
            ("报告类型", plan.get("report_type") or "单对象专项"),
            ("被测对象", plan.get("objects") or module),
            ("型号与版本", plan.get("versions") or "待确认"),
            ("测试日期及场地", plan.get("date_place") or "待确认"),
            ("测试负责人", plan.get("owner") or "待确认"),
            ("预期依据", plan.get("expected_basis") or "待确认"),
            ("取值方式", plan.get("value_method") or "待确认"),
            ("编写日期", plan.get("write_date") or "待确认"),
        ],
    )

    overview = plan.get("overview") or {}
    env = overview.get("environment") or {}
    add_heading_styled(doc, "1. 测试概述", 1)
    add_heading_styled(doc, "1.1 测试目的", 2)
    add_paragraph(doc, overview.get("purpose") or placeholder("测试目的待确认"))
    add_heading_styled(doc, "1.2 测试环境", 2)
    add_table(
        doc,
        ["项目", "说明"],
        [
            ["测试场景", env.get("测试场景") or "待确认"],
            ["测试设备", env.get("测试设备") or "待确认"],
            ["对比条件", env.get("对比条件") or "不适用"],
            ["型号与版本", env.get("型号与版本") or plan.get("versions") or "待确认"],
            ["测试日期及房间", env.get("测试日期及房间") or plan.get("date_place") or "待确认"],
        ],
    )
    add_heading_styled(doc, "1.3 测试范围与优先级", 2)
    add_paragraph(doc, overview.get("scope") or placeholder("测试范围待确认"))
    pending = plan.get("pending_items") or []
    if pending:
        add_paragraph(doc, "待确认测试项（未编写测试方法）：", bold=True)
        add_table(
            doc,
            ["测试项", "测试目的", "关注指标", "状态"],
            [
                [
                    item.get("name") or "",
                    item.get("purpose") or "",
                    item.get("metrics") or "",
                    item.get("status") or "待确认",
                ]
                for item in pending
            ],
        )
    add_heading_styled(doc, "1.4 测试准备：坐标、安装与读取链路", 2)
    add_paragraph(doc, overview.get("preparation") or placeholder("测试准备待确认"))
    add_heading_styled(doc, "1.5 数据记录与评定原则", 2)
    add_paragraph(doc, overview.get("principles") or placeholder("评定原则待确认"))

    items = plan.get("confirmed_items") or []
    for index, item in enumerate(items, start=1):
        chapter = index + 1
        add_heading_styled(doc, f"{chapter}. 测试项{index}：{item.get('name') or '未命名测试项'}", 1)
        add_heading_styled(doc, f"{chapter}.1 测试目的", 2)
        add_paragraph(doc, item.get("purpose") or placeholder("测试目的待确认"))
        add_heading_styled(doc, f"{chapter}.2 测试方法", 2)
        def sentence(label, value):
            text = (value or "待确认").rstrip("。.")
            add_paragraph(doc, f"{label}：{text}。")

        sentence("优先级", item.get("priority"))
        add_paragraph(doc, "执行状态：未执行。")
        sentence("前置条件", item.get("preconditions"))
        sentence("采集窗口", item.get("window"))
        sentence("预期结果 / 评定依据", item.get("expected"))
        sentence("记录指标", item.get("record") or item.get("metrics"))
        add_paragraph(doc, "测试步骤：")
        steps = item.get("steps") or ["待确认"]
        for step_no, step in enumerate(steps, start=1):
            add_paragraph(doc, f"{step_no}. {step}")
        add_heading_styled(doc, f"{chapter}.3 实测数据", 2)
        add_paragraph(doc, item.get("data") or placeholder("待实测后填写。不以单点代替全程。"))
        add_heading_styled(doc, f"{chapter}.4 实测截图日志", 2)
        add_paragraph(doc, item.get("evidence") or placeholder("待实测后填写证据位置。"))
        add_heading_styled(doc, f"{chapter}.5 测试结果", 2)
        add_paragraph(doc, item.get("result") or placeholder("待实测并对照预期后填写。本节不预写通过或失败。"))
        add_heading_styled(doc, f"{chapter}.6 结论", 2)
        status = item.get("status") or ("已执行" if item.get("result") else "未执行")
        if item.get("conclusion"):
            add_paragraph(doc, item.get("conclusion"))
        elif status in {"未执行", "待确认"} or not item.get("result"):
            add_paragraph(doc, f"{status}，不写通过或不通过结论。")
        else:
            add_paragraph(doc, placeholder("待确认结论。"))

    conclusion_no = len(items) + 2
    add_heading_styled(doc, f"{conclusion_no}. 总体结论与建议", 1)
    add_heading_styled(doc, f"{conclusion_no}.1 测试结论汇总", 2)
    overall = plan.get("overall") or {}
    add_paragraph(doc, overall.get("summary") or "未完成结果确认前，汇总表只登记范围和执行状态，不写通过或不通过。")
    add_table(
        doc,
        ["序号", "测试项", "优先级", "执行状态", "测试结论"],
        [
            [
                str(i),
                item.get("name") or "",
                item.get("priority") or "待确认",
                item.get("status") or ("已执行" if item.get("result") else "未执行"),
                item.get("conclusion")
                or (
                    "未执行，不写结论"
                    if not item.get("result")
                    else "待确认"
                ),
            ]
            for i, item in enumerate(items, start=1)
        ]
        or [["-", "无已确认测试项", "-", "未执行", "未执行，不写结论"]],
    )
    add_heading_styled(doc, f"{conclusion_no}.2 对比结论", 2)
    if (plan.get("report_type") or "").startswith("多产品"):
        add_paragraph(doc, overall.get("comparison") or placeholder("待实测且取值方式统一后填写。未统一则写本轮暂不对比。"))
    else:
        add_paragraph(doc, "单对象专项，本节不适用。")
    add_heading_styled(doc, f"{conclusion_no}.3 后续建议", 2)
    if overall.get("suggestions"):
        add_paragraph(doc, overall.get("suggestions"))
    elif pending:
        add_paragraph(doc, "先确认待确认测试项，再补充对应测试方法。实测完成前不写结论。")
    else:
        add_paragraph(doc, "按已确认测试方法执行专项测试，实测完成前不写结论。")

    appendix_no = conclusion_no + 1
    add_heading_styled(doc, f"{appendix_no}. 附录", 1)
    add_heading_styled(doc, f"{appendix_no}.1 测试资源与逐次记录", 2)
    add_paragraph(doc, placeholder("待补充用例、日志、截图和统计表位置。"))
    add_heading_styled(doc, f"{appendix_no}.2 测量方法与术语说明", 2)
    add_paragraph(doc, placeholder("待补充本专项实际使用的误差、分位数、跳变和有效次数定义。"))
    add_heading_styled(doc, f"{appendix_no}.3 执行流程及比较规则", 2)
    add_paragraph(doc, placeholder("待补充采集顺序、复测轮次和取值方式。"))
    return doc


def default_output(plan, project_dir):
    module = plan.get("module") or "模块"
    special = plan.get("special_name") or "专项测试"
    return Path(project_dir) / f"软件测试报告 — {module}{special}.docx"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--project-dir", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    output = args.output or default_output(plan, args.project_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    build_document(plan).save(output)
    print(output)


if __name__ == "__main__":
    main()
