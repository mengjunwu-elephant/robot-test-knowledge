"""Fill a specialized-test report with confirmed items and test methods."""
import argparse
import json
import os
import re
from pathlib import Path

NAVY = None
HEADER_FILL = "1F4E79"
PLACEHOLDER_FILL = "FFF2CC"
LABEL_FILL = "D6E3F0"
PENDING_VALUES = {"", "待确认", "YYYY-MM-DD"}
PASS_FAIL_RE = re.compile(r"(通过|不通过|未通过|失败|部分通过)")
INCOMPARABLE_MARKERS = ("未统一", "无法直接比较", "不可比", "不能直接比较")


def load_docx():
    try:
        from docx import Document
        from docx.enum.table import WD_TABLE_ALIGNMENT
        from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn
        from docx.shared import Cm, Pt, RGBColor
    except ImportError as exc:
        raise SystemExit(
            "缺少依赖 python-docx。请先运行: python -m pip install python-docx"
        ) from exc
    return {
        "Document": Document,
        "WD_TABLE_ALIGNMENT": WD_TABLE_ALIGNMENT,
        "WD_ALIGN_PARAGRAPH": WD_ALIGN_PARAGRAPH,
        "WD_LINE_SPACING": WD_LINE_SPACING,
        "OxmlElement": OxmlElement,
        "qn": qn,
        "Cm": Cm,
        "Pt": Pt,
        "RGBColor": RGBColor,
    }


DOCX = None


def docx():
    global DOCX, NAVY
    if DOCX is None:
        DOCX = load_docx()
        NAVY = DOCX["RGBColor"](0x1F, 0x4E, 0x79)
    return DOCX


def set_run_font(run, size, bold=False, color=None, east_asia="微软雅黑"):
    api = docx()
    run.bold = bold
    run.font.size = api["Pt"](size)
    run.font.name = "Arial"
    run._element.rPr.rFonts.set(api["qn"]("w:eastAsia"), east_asia)
    if color is not None:
        run.font.color.rgb = color


def shade_cell(cell, fill):
    api = docx()
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    shd = api["OxmlElement"]("w:shd")
    shd.set(api["qn"]("w:fill"), fill)
    shd.set(api["qn"]("w:val"), "clear")
    tcPr.append(shd)


def set_cell_border(cell):
    api = docx()
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = api["OxmlElement"]("w:tcBorders")
    for edge in ("top", "left", "bottom", "right"):
        element = api["OxmlElement"](f"w:{edge}")
        element.set(api["qn"]("w:val"), "single")
        element.set(api["qn"]("w:sz"), "4")
        element.set(api["qn"]("w:space"), "0")
        element.set(api["qn"]("w:color"), "8FA4B8")
        tcBorders.append(element)
    tcPr.append(tcBorders)


def set_cell_text(cell, text, *, bold=False, size=10.5, fill=None, center=False, color=None):
    api = docx()
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.alignment = (
        api["WD_ALIGN_PARAGRAPH"].CENTER if center else api["WD_ALIGN_PARAGRAPH"].LEFT
    )
    paragraph.paragraph_format.space_before = api["Pt"](2)
    paragraph.paragraph_format.space_after = api["Pt"](2)
    run = paragraph.add_run("" if text is None else str(text))
    set_run_font(run, size, bold=bold, color=color)
    if fill:
        shade_cell(cell, fill)
    set_cell_border(cell)
    for p in cell.paragraphs:
        p.paragraph_format.line_spacing_rule = api["WD_LINE_SPACING"].SINGLE


def add_paragraph(doc, text, *, size=11, bold=False, space_before=6, space_after=6, color=None, center=False):
    api = docx()
    p = doc.add_paragraph()
    p.alignment = api["WD_ALIGN_PARAGRAPH"].CENTER if center else api["WD_ALIGN_PARAGRAPH"].LEFT
    p.paragraph_format.space_before = api["Pt"](space_before)
    p.paragraph_format.space_after = api["Pt"](space_after)
    p.paragraph_format.line_spacing = 1.15
    run = p.add_run(text)
    set_run_font(run, size, bold=bold, color=color)
    return p


def add_heading_styled(doc, text, level):
    size = 18 if level == 1 else 16
    return add_paragraph(doc, text, size=size, bold=True, space_before=14, space_after=8, color=NAVY)


def add_table(doc, headers, rows):
    api = docx()
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = api["WD_TABLE_ALIGNMENT"].CENTER
    table.autofit = True
    for i, header in enumerate(headers):
        set_cell_text(
            table.rows[0].cells[i],
            header,
            bold=True,
            size=10.5,
            fill=HEADER_FILL,
            center=True,
            color=api["RGBColor"](255, 255, 255),
        )
    for r, row in enumerate(rows, start=1):
        for c, value in enumerate(row):
            fill = PLACEHOLDER_FILL if str(value).startswith("【") else None
            set_cell_text(table.rows[r].cells[c], value, size=10.5, fill=fill)
    doc.add_paragraph()
    return table


def add_kv_table(doc, pairs):
    api = docx()
    table = doc.add_table(rows=len(pairs), cols=2)
    table.alignment = api["WD_TABLE_ALIGNMENT"].CENTER
    for i, (key, value) in enumerate(pairs):
        set_cell_text(table.rows[i].cells[0], key, bold=True, size=10.5, fill=LABEL_FILL)
        fill = PLACEHOLDER_FILL if str(value).startswith("【") or str(value) in PENDING_VALUES else None
        set_cell_text(table.rows[i].cells[1], value, size=10.5, fill=fill)
        table.rows[i].cells[0].width = api["Cm"](4.2)
        table.rows[i].cells[1].width = api["Cm"](12.3)
    doc.add_paragraph()
    return table


def placeholder(text):
    return f"【{text}】"


def filled(value):
    text = "" if value is None else str(value).strip()
    if not text or text in PENDING_VALUES:
        return False
    if text.startswith("【") and text.endswith("】"):
        return False
    if text.startswith("待实测") or text.startswith("待确认"):
        return False
    return True


def object_records(item):
    raw = item.get("object_data") or {}
    records = {}
    if isinstance(raw, dict):
        for name, value in raw.items():
            records[str(name)] = value if isinstance(value, dict) else {"data": value}
    elif isinstance(raw, list):
        for entry in raw:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name") or entry.get("object")
            if name:
                records[str(name)] = entry
    return records


def has_measured_data(item):
    if filled(item.get("data")):
        return True
    return any(filled(record.get("data")) for record in object_records(item).values())


def has_confirmed_expected(item):
    return filled(item.get("expected"))


def resolved_status(item):
    explicit = (item.get("status") or "").strip()
    if explicit in {"阻塞", "部分完成", "待确认", "未执行"}:
        return explicit
    if has_measured_data(item):
        return "已执行" if explicit in {"", "已执行"} else explicit
    if explicit == "已执行":
        return "未执行"
    return explicit or "未执行"


def can_write_verdict(item, status):
    return status in {"已执行", "部分完成"} and has_measured_data(item) and has_confirmed_expected(item)


def resolved_conclusion(item, status):
    conclusion = (item.get("conclusion") or "").strip()
    if can_write_verdict(item, status):
        return conclusion or "待确认"
    if conclusion:
        return "待确认"
    if status in {"未执行", "待确认", "阻塞"}:
        return f"{status}，不写结论"
    return "待确认"


def report_has_data(items):
    return any(has_measured_data(item) for item in items)


def items_support_overall_verdict(items):
    return bool(items) and all(can_write_verdict(item, resolved_status(item)) for item in items)


def resolved_overall_summary(plan, items):
    summary = ((plan.get("overall") or {}).get("summary") or "").strip()
    if not summary:
        return "未完成结果确认前，汇总表只登记范围和执行状态，不写通过或不通过。"
    if PASS_FAIL_RE.search(summary) and not items_support_overall_verdict(items):
        return "待确认"
    return summary


def is_comparison_report(plan):
    return (plan.get("report_type") or "").startswith("多产品")


def parse_objects(plan):
    raw = plan.get("objects") or ""
    return [part.strip() for part in re.split(r"[、,，/]", str(raw)) if part.strip()]


def comparison_object_coverage(plan):
    names = parse_objects(plan)
    items = plan.get("confirmed_items") or []
    has_split = any(item.get("object_data") for item in items)
    present = set()
    for item in items:
        for name, record in object_records(item).items():
            if filled(record.get("data")):
                present.add(name)
    ordered = [name for name in names if name in present]
    extras = [name for name in present if name not in names]
    with_data = ordered + extras
    missing = [name for name in names if name not in present]
    return with_data, missing, has_split


def comparison_condition(plan):
    env = ((plan.get("overview") or {}).get("environment") or {})
    value = (env.get("对比条件") or "").strip()
    if filled(value) and value != "不适用":
        return value
    return "待确认" if is_comparison_report(plan) else "不适用"


def comparison_conclusion(plan):
    if not is_comparison_report(plan):
        return "单对象专项，本节不适用。"
    value_method = (plan.get("value_method") or "").strip()
    if any(marker in value_method for marker in INCOMPARABLE_MARKERS):
        return "取值方式未统一，本轮暂不对比。"
    if not filled(value_method) or comparison_condition(plan) == "待确认":
        return "待确认"
    with_data, missing, has_split = comparison_object_coverage(plan)
    if not has_split or len(with_data) < 2:
        return "待确认"
    overall = plan.get("overall") or {}
    ranking = overall.get("comparison") or placeholder("待实测且取值方式统一后填写。未统一则写本轮暂不对比。")
    ranking = ranking.rstrip("。.") + "。"
    ranking += f"本轮对比对象：{'、'.join(with_data)}。"
    if missing:
        ranking += f"未纳入对比的对象：{'、'.join(missing)}。"
    return ranking


def format_object_section(item, field, fallback):
    records = object_records(item)
    lines = []
    if filled(item.get(field)):
        lines.append(str(item.get(field)))
    for name, record in records.items():
        value = record.get(field)
        if filled(value):
            lines.append(f"{name}：{value}")
        elif field == "data":
            lines.append(f"{name}：待确认")
    if lines:
        return "\n".join(lines)
    return item.get(field) or placeholder(fallback)


def cover_note(items):
    if report_has_data(items):
        return "本报告已写入确认后的测试项、测试方法及已有实测结果。缺项保持待确认或未执行。"
    return "本报告已写入确认后的测试项、概述和测试方法。实测数据、截图日志、测试结果和结论待实测后填写。"


def build_document(plan):
    api = docx()
    doc = api["Document"]()
    section = doc.sections[0]
    section.page_width = api["Cm"](21.0)
    section.page_height = api["Cm"](29.7)
    section.left_margin = api["Cm"](2.2)
    section.right_margin = api["Cm"](2.2)
    section.top_margin = api["Cm"](2.0)
    section.bottom_margin = api["Cm"](2.0)

    normal = doc.styles["Normal"]
    normal.font.name = "Arial"
    normal.font.size = api["Pt"](11)
    normal._element.rPr.rFonts.set(api["qn"]("w:eastAsia"), "微软雅黑")

    module = plan.get("module") or "模块"
    special = plan.get("special_name") or "专项测试"
    items = plan.get("confirmed_items") or []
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
        cover_note(items),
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
            ["对比条件", comparison_condition(plan)],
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

    for index, item in enumerate(items, start=1):
        chapter = index + 1
        status = resolved_status(item)
        add_heading_styled(doc, f"{chapter}. 测试项{index}：{item.get('name') or '未命名测试项'}", 1)
        add_heading_styled(doc, f"{chapter}.1 测试目的", 2)
        add_paragraph(doc, item.get("purpose") or placeholder("测试目的待确认"))
        add_heading_styled(doc, f"{chapter}.2 测试方法", 2)

        def sentence(label, value):
            text = (value or "待确认").rstrip("。.")
            add_paragraph(doc, f"{label}：{text}。")

        sentence("优先级", item.get("priority"))
        add_paragraph(doc, f"执行状态：{status}。")
        sentence("前置条件", item.get("preconditions"))
        sentence("采集窗口", item.get("window"))
        sentence("预期结果 / 评定依据", item.get("expected"))
        sentence("记录指标", item.get("record") or item.get("metrics"))
        add_paragraph(doc, "测试步骤：")
        steps = item.get("steps") or ["待确认"]
        for step_no, step in enumerate(steps, start=1):
            add_paragraph(doc, f"{step_no}. {step}")
        add_heading_styled(doc, f"{chapter}.3 实测数据", 2)
        add_paragraph(doc, format_object_section(item, "data", "待实测后填写。不以单点代替全程。"))
        add_heading_styled(doc, f"{chapter}.4 实测截图日志", 2)
        add_paragraph(doc, format_object_section(item, "evidence", "待实测后填写证据位置。"))
        add_heading_styled(doc, f"{chapter}.5 测试结果", 2)
        add_paragraph(doc, format_object_section(item, "result", "待实测并对照预期后填写。本节不预写通过或失败。"))
        add_heading_styled(doc, f"{chapter}.6 结论", 2)
        add_paragraph(doc, resolved_conclusion(item, status))

    conclusion_no = len(items) + 2
    add_heading_styled(doc, f"{conclusion_no}. 总体结论与建议", 1)
    add_heading_styled(doc, f"{conclusion_no}.1 测试结论汇总", 2)
    overall = plan.get("overall") or {}
    add_paragraph(doc, resolved_overall_summary(plan, items))
    add_table(
        doc,
        ["序号", "测试项", "优先级", "执行状态", "测试结论"],
        [
            [
                str(i),
                item.get("name") or "",
                item.get("priority") or "待确认",
                resolved_status(item),
                resolved_conclusion(item, resolved_status(item)),
            ]
            for i, item in enumerate(items, start=1)
        ]
        or [["-", "无已确认测试项", "-", "未执行", "未执行，不写结论"]],
    )
    add_heading_styled(doc, f"{conclusion_no}.2 对比结论", 2)
    add_paragraph(doc, comparison_conclusion(plan))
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


def candidate_outputs(path):
    path = Path(path)
    yield path
    index = 2
    while True:
        yield path.with_name(f"{path.stem} ({index}){path.suffix}")
        index += 1


def save_exclusive(doc, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    for candidate in candidate_outputs(path):
        try:
            fd = os.open(str(candidate), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            continue
        os.close(fd)
        try:
            doc.save(candidate)
        except Exception:
            candidate.unlink(missing_ok=True)
            raise
        return candidate
    raise RuntimeError("unable to allocate report output path")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    parser.add_argument("--project-dir", type=Path, default=Path.cwd())
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    output = save_exclusive(
        build_document(plan),
        args.output or default_output(plan, args.project_dir),
    )
    print(output)


if __name__ == "__main__":
    main()
